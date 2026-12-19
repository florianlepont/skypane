# SPDX-License-Identifier: AGPL-3.0-only
"""The HTTP contract of the Reset a frame routes over a real in-process
companion: the verdict, the commit that replaces a stored secret and takes a
registered frame off its owner's account, the refusals, the field allow-lists,
the throttle that is consulted before the database is opened, the audit trail,
and the guarantee that no secret reaches storage or output. The preparation
routes and the reset routes cannot do each other's work."""
import hashlib
import json
import os
import sqlite3
import urllib.parse

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import prefs
from companion.console import prepare as console_prepare
from companion.console import reset as console_reset
from companion_app_server import DEFAULT_PUBLIC_URL, http_request, with_csrf
from server import device_dirs, fleet_db, fleet_ops, frame_profile, hardware

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
# The companion origin the test app server is configured with.
COMPANION_ORIGIN = DEFAULT_PUBLIC_URL
NEW_MAC = "02:00:00:00:00:01"
OLD_HASH = hashlib.sha256(b"fake-enrolment-secret-a").hexdigest()
NEW_HASH = hashlib.sha256(b"fake-enrolment-secret-b").hexdigest()
# Built from fragments so the exposure scan does not read it as a secret.
CANARY = "".join(["CANARY", "-", "zq", "7x", "-", "no", "where"])
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    prefs.set_request_prefs(lang="en")
    console_reset.THROTTLE.reset()
    console_prepare.THROTTLE.reset()
    yield
    console_reset.THROTTLE.reset()
    console_prepare.THROTTLE.reset()


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir), seed


def _check(server, cookie, **fields):
    form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_reset.CHECK_PATH, form)
    return status, headers, json.loads(body)


def _commit(server, cookie, **fields):
    form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG,
            "secret_sha256": NEW_HASH}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_reset.COMMIT_PATH, form)
    return status, headers, json.loads(body)


def _prepare_commit(server, cookie, mac, secret_hash=OLD_HASH, profile="plane"):
    status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, {
        "mac": mac, "hardware_type": LIVE, "release": TAG, "secret_sha256": secret_hash,
        "profile": profile})
    assert status == 200
    return json.loads(body)["label_id"]


def _logical(state_dir):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return list(fleet_db.dump_logical(conn))
    finally:
        conn.close()


def _rows(state_dir, table, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM %s WHERE mac = ?" % table, (mac,))]
    finally:
        conn.close()


def _count(state_dir, table, where="1 = 1"):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return conn.execute("SELECT COUNT(*) FROM %s WHERE %s" % (table, where)).fetchone()[0]
    finally:
        conn.close()


def _meta_keys(state_dir):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return sorted(row[0] for row in conn.execute("SELECT key FROM meta"))
    finally:
        conn.close()


def _stored_hashes(state_dir):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return sorted(
            (table, row["mac"], row["secret_sha256"])
            for table in ("devices", "pending_devices")
            for row in conn.execute("SELECT mac, secret_sha256 FROM %s" % table))
    finally:
        conn.close()


def _database_down(monkeypatch):
    """Make the routes' own database access fail the way an unreadable
    fleet.db does (the sign-in store shares the file, so the file itself
    cannot be broken while a session still has to be recognised). Returns the
    list of attempts."""
    attempts = []

    def unreadable(_h, _operation):
        attempts.append(1)
        raise sqlite3.DatabaseError("database disk image is malformed " + CANARY)

    monkeypatch.setattr(console_prepare, "in_fleet", unreadable)
    return attempts


def _second_admin(server):
    return fx.admin_cookie(server.state_dir, fx.SECOND_ADMIN_EMAIL)


def _claim(server, pending_id, owner_id):
    fx.issue_code(server.state_dir, pending_id)
    conn = fleet_db.connect(server.state_dir)
    try:
        return fleet_ops.claim_pairing_code(conn, server.state_dir, fx.FAKE_CODE, owner_id, ACTOR)
    finally:
        conn.close()


# ---- check -----------------------------------------------------------------


@pytest.mark.parametrize("mac, verdict, reset_allowed", [
    (fx.MAC_PENDING, "pending", True),
    (fx.MAC_OWNED, "registered", True),
    (NEW_MAC, "new", False),
    (fx.MAC_RETIRED, "retired", False),
    (fx.MAC_LIVE, "registered", True),
])
def test_reset_check_http_names_the_frame_and_whether_a_reset_applies(
        rig, mac, verdict, reset_allowed):
    server, cookie, _seed = rig
    status, headers, answer = _check(server, cookie, mac=mac)
    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert answer == {"verdict": verdict, "reset_allowed": reset_allowed, "api_base": API_BASE,
        "companion_origin": COMPANION_ORIGIN}


def test_reset_check_http_refuses_a_registered_frame_of_another_type(rig):
    server, cookie, _seed = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("UPDATE devices SET hardware_type = ? WHERE mac = ?",
                         (hardware.EVALUATION_KEY, fx.MAC_OWNED))
    finally:
        conn.close()
    status, _headers, answer = _check(server, cookie, mac=fx.MAC_OWNED)
    assert (status, answer["verdict"], answer["reset_allowed"]) == (200, "registered", False)


def test_reset_check_http_never_writes_anything(rig):
    server, cookie, _seed = rig
    before = _logical(server.state_dir)
    for mac in (NEW_MAC, fx.MAC_LIVE, fx.MAC_OWNED, fx.MAC_PENDING, fx.MAC_RETIRED):
        assert _check(server, cookie, mac=mac)[0] == 200
    assert _logical(server.state_dir) == before


def test_reset_check_http_is_a_404_for_a_plain_user_and_a_redirect_for_anonymous(rig):
    server, _cookie, _seed = rig
    user = fx.user_cookie(server.state_dir)
    form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG}
    assert fx.post(server, user, console_reset.CHECK_PATH, form)[0] == 404
    status, _headers, _body = http_request(
        server.url(console_reset.CHECK_PATH), "POST",
        data=urllib.parse.urlencode(form).encode())
    assert status in (303, 403)


# ---- commit ----------------------------------------------------------------


def test_reset_commit_http_over_a_pending_frame_replaces_its_row_and_keeps_its_label(rig):
    server, cookie, _seed = rig
    mac = NEW_MAC
    label = _prepare_commit(server, cookie, mac)
    old = _rows(server.state_dir, "pending_devices", mac)[0]
    old_directory = fleet_ops.pairing_dir(server.state_dir, old["id"])
    os.makedirs(old_directory)
    fx.issue_code(server.state_dir, old["id"])

    status, headers, answer = _commit(server, cookie, mac=mac)

    assert (status, headers["Cache-Control"]) == (200, "no-store")
    assert set(answer) == {"label_id", "state", "mode", "pack_mah", "frame_id"}
    assert answer["label_id"] == label
    assert answer["frame_id"] == _rows(server.state_dir, "pending_devices", mac)[0]["id"]
    assert (answer["state"], answer["mode"], answer["pack_mah"]) == (
        "waiting", "replace_pending", 10000)
    assert NEW_HASH not in json.dumps(answer)
    new = _rows(server.state_dir, "pending_devices", mac)
    assert [(row["secret_sha256"], row["status"], row["code_hash"]) for row in new] == [
        (NEW_HASH, "pending", None)]
    assert new[0]["id"] != old["id"]
    assert not os.path.exists(old_directory), "the old pairing directory is gone"
    assert _rows(server.state_dir, "devices", mac) == []


def test_reset_commit_http_over_a_registered_frame_takes_it_off_its_owner(rig):
    server, cookie, seed = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_device_token(conn, fx.MAC_OWNED, "issued-" + "7" * 40)
        fleet_db.add_co_manager(conn, seed.owned_id, seed.user_id, seed.admin_id)
    finally:
        conn.close()
    directory = device_dirs.provision_device_dir(
        server.state_dir, seed.owned_id, *_size())

    status, _headers, answer = _commit(server, cookie, mac=fx.MAC_OWNED)

    assert status == 200
    assert (answer["state"], answer["mode"]) == ("waiting", "replace_registered")
    assert _rows(server.state_dir, "devices", fx.MAC_OWNED) == [], "the owner link is gone"
    assert _count(server.state_dir, "devices", "owner_user_id = %d" % seed.owner_id) == 0
    assert _count(server.state_dir, "device_co_managers") == 0
    pending = _rows(server.state_dir, "pending_devices", fx.MAC_OWNED)
    assert [(row["secret_sha256"], row["token"], row["status"]) for row in pending] == [
        (NEW_HASH, None, "pending")]
    assert os.path.isdir(directory), "the old device directory is not deleted"


def _size():
    profile = hardware.get_profile(LIVE)
    return profile.width, profile.height


def test_reset_commit_http_over_a_claimed_frame_keeps_its_label_and_frees_the_owner(rig):
    server, cookie, seed = rig
    mac = NEW_MAC
    label = _prepare_commit(server, cookie, mac)
    pending = _rows(server.state_dir, "pending_devices", mac)[0]
    _claim(server, pending["id"], seed.owner_id)
    assert _rows(server.state_dir, "devices", mac)[0]["owner_user_id"] == seed.owner_id

    status, _headers, answer = _commit(server, cookie, mac=mac)

    assert status == 200 and answer["label_id"] == label
    assert _rows(server.state_dir, "devices", mac) == []
    assert _rows(server.state_dir, "pending_devices", mac)[0]["secret_sha256"] == NEW_HASH


def test_reset_commit_http_stores_the_new_claim_hash_on_the_pending_row(rig):
    server, cookie, _seed = rig
    claim = "ef" * 32
    status, _headers, answer = _commit(server, cookie, mac=fx.MAC_OWNED, claim_sha256=claim)
    assert status == 200 and claim not in json.dumps(answer)
    assert _rows(server.state_dir, "pending_devices", fx.MAC_OWNED)[0]["claim_sha256"] == claim
    assert _commit(server, cookie, mac=fx.MAC_PENDING, claim_sha256="EF" * 32)[0] == 400


def test_reset_commit_http_replays_the_same_request_without_writing_again(rig):
    server, cookie, _seed = rig
    first = _commit(server, cookie, mac=fx.MAC_OWNED)
    before = _logical(server.state_dir)
    second = _commit(server, cookie, mac=fx.MAC_OWNED)
    assert first[0] == second[0] == 200 and first[2]["label_id"] == second[2]["label_id"]
    assert _logical(server.state_dir) == before


# ---- audit -----------------------------------------------------------------


def test_reset_audit_action_one_frame_reset_row_per_commit_and_never_a_prepare_row(rig):
    server, cookie, seed = rig
    assert _commit(server, cookie, mac=fx.MAC_PENDING)[0] == 200
    assert _commit(server, cookie, mac=fx.MAC_OWNED, secret_sha256=OLD_HASH)[0] == 200

    rows = fx.audit_rows(server.state_dir, fleet_ops.ACTION_RESET)
    assert [(row["outcome"], row["target_type"]) for row in rows] == [
        ("ok", "pending"), ("ok", "device")]
    assert fx.audit_rows(server.state_dir, fleet_ops.ACTION_PREPARE) == []
    pending_detail, registered_detail = (json.loads(row["detail"]) for row in rows)
    assert "detached" not in pending_detail
    assert registered_detail["detached"] is True
    assert registered_detail["previous_owner_user_id"] == seed.owner_id
    assert registered_detail["previous_device_id"] == seed.owned_id
    text = json.dumps([row["detail"] for row in rows])
    for forbidden in (NEW_HASH, OLD_HASH, fx.OWNER_EMAIL, "Kitchen", "secret_sha256"):
        assert forbidden not in text


def test_reset_audit_action_a_refused_commit_appends_one_denied_row_with_the_reason_only(rig):
    server, cookie, _seed = rig
    assert _commit(server, cookie, mac=fx.MAC_RETIRED)[0] == 409
    rows = fx.audit_rows(server.state_dir, fleet_ops.ACTION_RESET)
    assert [(row["outcome"], json.loads(row["detail"])) for row in rows] == [
        ("denied", {"reason": "retired"})]
    assert NEW_HASH not in rows[0]["detail"]


# ---- refusals --------------------------------------------------------------


def test_reset_of_the_administrators_own_frame_is_an_ordinary_reset(rig):
    server, cookie, _seed = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_device_token(conn, fx.MAC_LIVE, "frame-device-token")
    finally:
        conn.close()
    assert _rows(server.state_dir, "devices", fx.MAC_LIVE)

    status, _headers, answer = _commit(server, cookie, mac=fx.MAC_LIVE)

    assert status == 200 and answer.get("verdict") != "refused"
    assert not _rows(server.state_dir, "devices", fx.MAC_LIVE)
    assert _rows(server.state_dir, "pending_devices", fx.MAC_LIVE)


def test_reset_refusals_an_unknown_frame_a_retired_frame_and_another_hardware_type(rig):
    server, cookie, _seed = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("UPDATE devices SET hardware_type = ? WHERE mac = ?",
                         (hardware.EVALUATION_KEY, fx.MAC_OWNED))
    finally:
        conn.close()
    before = _logical(server.state_dir)
    refused = [
        (NEW_MAC, "not_registered"), (fx.MAC_RETIRED, "retired"),
        (fx.MAC_OWNED, "type_mismatch")]
    for mac, reason in refused:
        status, _headers, answer = _commit(server, cookie, mac=mac)
        assert (status, answer) == (409, {"error": "refused", "reason": reason}), mac
    assert [line for line in _logical(server.state_dir) if "audit_log" not in line] == [
        line for line in before if "audit_log" not in line]
    assert _rows(server.state_dir, "pending_devices", NEW_MAC) == []
    assert _rows(server.state_dir, "devices", NEW_MAC) == []


@pytest.mark.parametrize("kind", [LIVE + "x", "nope", hardware.SIM_CLONE_KEY, ""])
def test_reset_refusals_an_unknown_hardware_type_is_a_400_on_both_routes(rig, kind):
    server, cookie, _seed = rig
    for call in (_check, _commit):
        status, _headers, answer = call(server, cookie, hardware_type=kind)
        assert (status, answer) == (400, {"error": "invalid_request"})


@pytest.mark.parametrize("release", ["fw-v9.9.9", "bench-20261201", "../etc", TAG + "0", ""])
def test_reset_refusals_an_unknown_or_bench_release_is_a_404_on_both_routes(rig, release):
    server, cookie, _seed = rig
    before = _stored_hashes(server.state_dir)
    for call in (_check, _commit):
        status, _headers, answer = call(server, cookie, release=release)
        assert (status, answer) == (404, {"error": "unavailable"})
    assert _stored_hashes(server.state_dir) == before


def test_reset_refusals_an_unreadable_database_is_a_fixed_503_without_detail(rig, monkeypatch):
    server, cookie, _seed = rig
    attempts = _database_down(monkeypatch)
    for call in (_check, _commit):
        status, headers, answer = call(server, cookie)
        assert (status, answer) == (503, {"error": "unavailable"})
        assert headers["Cache-Control"] == "no-store"
        assert CANARY not in json.dumps(answer)
    assert len(attempts) == 2


def test_reset_refusals_a_failed_commit_changes_nothing(rig, monkeypatch):
    server, cookie, _seed = rig

    def broken(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open " + CANARY)

    monkeypatch.setattr(fleet_ops, "prepare_commit", broken)
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, mac=fx.MAC_OWNED)
    assert (status, answer) == (503, {"error": "unavailable"})
    assert CANARY not in json.dumps(answer)
    assert _logical(server.state_dir) == before


def test_reset_refusals_every_json_answer_is_never_cached(rig):
    server, cookie, _seed = rig
    answers = [
        _check(server, cookie), _check(server, cookie, mac="x"),
        _check(server, cookie, release="fw-v9.9.9"), _commit(server, cookie, mac="x"),
        _commit(server, cookie, mac=fx.MAC_RETIRED), _commit(server, cookie),
    ]
    assert [a[0] for a in answers] == [200, 400, 404, 400, 409, 200]
    assert all(a[1]["Cache-Control"] == "no-store" for a in answers)
    assert all(a[1]["Content-Type"] == "application/json; charset=utf-8" for a in answers)


# ---- the two sets of routes cannot do each other's work --------------------------


@pytest.mark.parametrize("extra", [{}, {"replace": "1"}, {"replace": "true"}, {"replace": ""}])
def test_prepare_cannot_reset_a_pending_or_registered_frame(rig, monkeypatch, extra):
    server, cookie, _seed = rig
    monkeypatch.setattr(
        console_prepare, "THROTTLE", console_prepare.RefusalThrottle(1000, 1, 1000, 1))
    before = _logical(server.state_dir)
    for mac in (fx.MAC_PENDING, fx.MAC_OWNED):
        status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, {
            "mac": mac, "hardware_type": LIVE, "release": TAG,
            "secret_sha256": NEW_HASH, "profile": "plane", **extra})
        answer = json.loads(body)
        if extra:
            assert (status, answer) == (400, {"error": "invalid_request"})
        else:
            assert (status, answer) == (
                409, {"error": "refused", "reason": "already_registered"})
    after = [line for line in _logical(server.state_dir) if "audit_log" not in line]
    assert after == [line for line in before if "audit_log" not in line]


def test_the_reset_commit_never_creates_a_frame_and_only_it_changes_a_stored_hash(rig):
    server, cookie, _seed = rig
    before = _stored_hashes(server.state_dir)
    status, _headers, answer = _commit(server, cookie, mac=NEW_MAC)
    assert (status, answer["reason"]) == (409, "not_registered")
    assert _stored_hashes(server.state_dir) == before

    assert _commit(server, cookie, mac=fx.MAC_PENDING)[0] == 200
    after = _stored_hashes(server.state_dir)
    assert after != before
    changed = [item for item in after if item not in before]
    assert changed == [("pending_devices", fx.MAC_PENDING, NEW_HASH)]


def test_reset_refusals_do_not_lock_the_preparation_routes_and_the_reverse(rig, monkeypatch):
    server, cookie, _seed = rig
    monkeypatch.setattr(
        console_reset, "THROTTLE", console_prepare.RefusalThrottle(2, 300, 1000, 900))
    for _ in range(2):
        assert _commit(server, cookie, mac=fx.MAC_RETIRED)[0] == 409
    assert _commit(server, cookie)[0] == 429
    status, _headers, _body = fx.post(server, cookie, console_prepare.CHECK_PATH, {
        "mac": NEW_MAC, "hardware_type": LIVE, "release": TAG})
    assert status == 200, "the preparation routes keep their own count"


# ---- allow-lists -----------------------------------------------------------

_DISALLOWED = [
    "secret", "enrol_secret", "provision_secret", "replace", "note", "wifi_ssid",
    "wifi_pass", "ssid", "password", "network", "api_base", "token", "device_token",
    "owner", "owner_user_id", "label_id", "MAC", "Mac", "surprise", "",
]


@pytest.mark.parametrize("name", _DISALLOWED)
def test_reset_allow_list_check_rejects_a_field_outside_its_list(rig, name):
    server, cookie, _seed = rig
    before = _logical(server.state_dir)
    status, _headers, answer = _check(server, cookie, **{name: CANARY})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert CANARY not in json.dumps(answer)
    assert _logical(server.state_dir) == before


@pytest.mark.parametrize("name", _DISALLOWED)
def test_reset_allow_list_commit_rejects_a_field_outside_its_list(rig, name):
    server, cookie, _seed = rig
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, **{name: CANARY})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert not [k for k in _meta_keys(server.state_dir) if k.startswith("frame_")]
    assert fx.audit_rows(server.state_dir, fleet_ops.ACTION_RESET) == []


def test_reset_allow_list_check_does_not_accept_the_commit_only_field(rig):
    server, cookie, _seed = rig
    assert _check(server, cookie, secret_sha256=NEW_HASH)[0] == 400


@pytest.mark.parametrize("value", [
    "", "AB" * 32, "ab" * 31, "ab" * 33, "g" * 64, "ab" * 32 + "\n", " " + "ab" * 32,
    CANARY, "ab" * 32 + "&replace=1",
])
def test_reset_allow_list_commit_needs_a_lowercase_sha256(rig, monkeypatch, value):
    server, cookie, _seed = rig
    calls = []
    monkeypatch.setattr(fleet_ops, "prepare_commit", lambda *a, **k: calls.append(a))
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, secret_sha256=value)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert calls == []


def test_reset_allow_list_a_request_missing_a_required_field_is_a_400(rig):
    server, cookie, _seed = rig
    for name in ("mac", "hardware_type", "release"):
        form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG}
        del form[name]
        assert fx.post(server, cookie, console_reset.CHECK_PATH, form)[0] == 400
        form["secret_sha256"] = NEW_HASH
        assert fx.post(server, cookie, console_reset.COMMIT_PATH, form)[0] == 400
    form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG}
    assert fx.post(server, cookie, console_reset.COMMIT_PATH, form)[0] == 400


def test_reset_allow_list_the_field_sets_are_the_public_constants(rig):
    assert console_reset.CHECK_FIELDS == {"csrf_token", "mac", "hardware_type", "release"}
    assert console_reset.COMMIT_FIELDS == console_reset.CHECK_FIELDS | {
        "secret_sha256", "claim_sha256"}


# ---- throttle --------------------------------------------------------------


def _throttle(monkeypatch, session=3, overall=1000):
    monkeypatch.setattr(console_reset, "THROTTLE", console_prepare.RefusalThrottle(
        session_limit=session, session_lockout_s=300, global_limit=overall,
        global_lockout_s=900))


def test_reset_throttle_locks_a_session_before_the_database_is_opened(rig, monkeypatch):
    server, cookie, _seed = rig
    _throttle(monkeypatch)
    for _ in range(3):
        assert _check(server, cookie, mac=fx.MAC_RETIRED)[2]["verdict"] == "retired"
    attempts = _database_down(monkeypatch)
    # Another session reaches the broken database, so it is the lockout that
    # answered the first one.
    assert _check(server, _second_admin(server))[0] == 503
    assert len(attempts) == 1
    status, headers, answer = _check(server, cookie)
    assert (status, answer) == (429, {"error": "throttled"})
    assert 1 <= int(headers["Retry-After"]) <= 300
    assert headers["Cache-Control"] == "no-store"
    assert _commit(server, cookie)[0] == 429
    assert len(attempts) == 1


def test_reset_throttle_a_second_session_is_not_locked_by_the_first(rig, monkeypatch):
    server, cookie, _seed = rig
    _throttle(monkeypatch)
    for _ in range(3):
        _check(server, cookie, mac=fx.MAC_RETIRED)
    assert _check(server, cookie)[0] == 429
    assert _check(server, _second_admin(server))[0] == 200


@pytest.mark.parametrize("attempt", [
    lambda s, c: _check(s, c, mac=fx.MAC_RETIRED),
    lambda s, c: _check(s, c, mac=NEW_MAC),
    lambda s, c: _check(s, c, mac="nope"),
    lambda s, c: _check(s, c, release="fw-v9.9.9"),
    lambda s, c: _commit(s, c, mac=fx.MAC_RETIRED),
    lambda s, c: _commit(s, c, secret_sha256="nope"),
    lambda s, c: _commit(s, c, replace="1"),
], ids=["retired-verdict", "unknown-verdict", "bad-mac", "unknown-release", "commit-409",
        "bad-hash", "replace-field"])
def test_reset_throttle_counts_every_kind_of_refused_attempt(rig, monkeypatch, attempt):
    server, cookie, _seed = rig
    _throttle(monkeypatch, session=2)
    attempt(server, cookie)
    attempt(server, cookie)
    assert _check(server, cookie)[0] == 429


def test_reset_throttle_resetting_several_frames_in_a_row_never_locks(rig, monkeypatch):
    server, cookie, _seed = rig
    _throttle(monkeypatch, session=2, overall=2)
    conn = fleet_db.connect(server.state_dir)
    try:
        macs = ["02:00:00:00:10:%02x" % number for number in range(10)]
        for mac in macs:
            fleet_ops.register_frame(conn, mac, OLD_HASH, LIVE, ACTOR)
    finally:
        conn.close()
    macs.append(fx.MAC_OWNED)
    for mac in macs:
        assert _check(server, cookie, mac=mac)[2]["reset_allowed"] is True
        assert _commit(server, cookie, mac=mac)[0] == 200
    assert _count(server.state_dir, "pending_devices", "secret_sha256 = '%s'" % NEW_HASH) == 11


def test_reset_throttle_a_database_error_is_not_a_refused_attempt(rig, monkeypatch):
    server, cookie, _seed = rig
    _throttle(monkeypatch, session=2)
    _database_down(monkeypatch)
    for _ in range(4):
        assert _check(server, cookie)[0] == 503


def test_reset_throttle_probing_cannot_grow_the_audit_table(rig, monkeypatch):
    server, cookie, _seed = rig
    _throttle(monkeypatch, session=3)
    for _ in range(3):
        assert _commit(server, cookie, mac=fx.MAC_RETIRED)[0] == 409
    audited = _count(server.state_dir, "audit_log")
    for _ in range(25):
        assert _commit(server, cookie, mac=fx.MAC_RETIRED)[0] == 429
    assert _count(server.state_dir, "audit_log") == audited


def test_reset_throttle_the_default_limits_allow_a_few_mistakes(rig):
    server, cookie, _seed = rig
    for _ in range(console_prepare.SESSION_LIMIT - 1):
        assert _check(server, cookie, mac=fx.MAC_RETIRED)[0] == 200
    assert _check(server, cookie)[0] == 200


# ---- csrf and access -------------------------------------------------------


@pytest.mark.parametrize("path", [console_reset.CHECK_PATH, console_reset.COMMIT_PATH])
def test_reset_csrf_a_post_without_a_valid_token_or_with_a_foreign_origin_does_nothing(
        rig, path):
    server, cookie, _seed = rig
    form = {"mac": fx.MAC_PENDING, "hardware_type": LIVE, "release": TAG,
            "secret_sha256": NEW_HASH}
    before = _logical(server.state_dir)
    plain = urllib.parse.urlencode(form).encode()
    wrong = urllib.parse.urlencode({**form, "csrf_token": "0" * 64}).encode()
    for body in (plain, wrong):
        status, _headers, answer = http_request(
            server.url(path), "POST", data=body, cookie=cookie)
        assert status == 403
        assert b"verdict" not in answer and b"label_id" not in answer
    status, _headers, _answer = http_request(
        server.url(path), "POST", data=with_csrf(cookie, form), cookie=cookie,
        extra_headers={"Origin": "https://evil.example.test"})
    assert status == 403
    assert _logical(server.state_dir) == before


@pytest.mark.parametrize("path", [console_reset.CHECK_PATH, console_reset.COMMIT_PATH])
def test_reset_access_users_owners_and_co_managers_get_the_unknown_path_page(rig, path):
    server, _cookie, seed = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.add_co_manager(conn, seed.owned_id, seed.user_id, seed.admin_id)
    finally:
        conn.close()
    cookies = [fx.user_cookie(server.state_dir, email)
               for email in (fx.USER_EMAIL, fx.OWNER_EMAIL)]
    before = _logical(server.state_dir)
    for cookie in cookies:
        unknown = fx.get(server, cookie, "/no-such-page-anywhere")
        status, _headers, body = fx.post(server, cookie, path, {"mac": fx.MAC_PENDING})
        assert status == 404 and body == unknown[2]
    assert _logical(server.state_dir) == before


# ---- output ----------------------------------------------------------------

_SCANNED_DISALLOWED = (
    "secret", "enrol_secret", "replace", "note", "wifi_ssid", "wifi_pass", "api_base")


def _canary_requests(server):
    """Refused requests with the canary in every allowed and a set of
    disallowed fields, on fresh sessions so the throttle never cuts the run
    short."""
    allowed = ("mac", "hardware_type", "release", "secret_sha256")
    refused = 0
    cookie = None
    for name in allowed + _SCANNED_DISALLOWED:
        for call in (_check, _commit):
            if refused % 6 == 0:
                cookie = fx.admin_cookie(server.state_dir)
            status = call(server, cookie, **{name: CANARY})[0]
            assert status in (400, 404)
            refused += 1


def test_reset_no_secret_in_output_nothing_canary_shaped_is_stored_or_printed(
        make_app_server, tmp_path):
    def seed(state_dir):
        fx.seed_fleet(state_dir)
        built.publish_with_frame_set(state_dir, TAG, LIVE, tmp_path / "scratch")

    server = make_app_server(
        seed=seed, env_overrides={console_prepare.DEVICE_BASE_URL_ENV: API_BASE})
    _canary_requests(server)
    # Accepted resets show the run was live.
    cookie = fx.admin_cookie(server.state_dir)
    assert _commit(server, cookie, mac=fx.MAC_PENDING)[0] == 200
    assert _commit(server, cookie, mac=fx.MAC_OWNED)[0] == 200

    fleet_path = fleet_db.fleet_db_path(server.state_dir)
    stored = b""
    for suffix in ("", "-wal", "-shm"):
        try:
            with open(fleet_path + suffix, "rb") as handle:
                stored += handle.read()
        except FileNotFoundError:
            continue
    assert CANARY.encode() not in stored
    assert CANARY not in server.read_stdout()


# ---- the frame's profile -----------------------------------------------------


def _profile_of(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return frame_profile.profile_of(conn, mac)
    finally:
        conn.close()


def test_reset_profile_a_reset_keeps_the_stored_profile(rig):
    server, cookie, _seed = rig
    _prepare_commit(server, cookie, NEW_MAC, profile="photo")
    status, _headers, answer = _commit(server, cookie, mac=NEW_MAC)
    assert (status, answer["mode"]) == (200, "replace_pending")
    assert _profile_of(server.state_dir, NEW_MAC) == "photo"
    (row,) = fx.audit_rows(server.state_dir, "frame.reset")
    assert "profile" not in json.loads(row["detail"])


@pytest.mark.parametrize("profile", ["photo", "plane", "both", ""])
def test_reset_profile_a_posted_profile_is_refused_like_any_unknown_field(rig, profile):
    server, cookie, _seed = rig
    _prepare_commit(server, cookie, NEW_MAC, profile="both")
    before = [line for line in _logical(server.state_dir) if "audit_log" not in line]
    status, _headers, answer = _commit(server, cookie, mac=NEW_MAC, profile=profile)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert [line for line in _logical(server.state_dir) if "audit_log" not in line] == before
    assert _profile_of(server.state_dir, NEW_MAC) == "both"
