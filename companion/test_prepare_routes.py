# SPDX-License-Identifier: AGPL-3.0-only
"""The HTTP contract of every frame-preparation route over a real in-process
companion: the answer for each outcome of the operation, the field
allow-lists, the throttles that are consulted before the database is opened,
and the guarantee that no secret reaches storage or output."""
import hashlib
import json
import pathlib
import sqlite3
import urllib.parse

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import prefs
from companion.console import prepare as console_prepare
from companion_app_server import DEFAULT_PUBLIC_URL, http_request, with_csrf
from server import fleet_db, fleet_ops, frame_profile, hardware

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
# The companion origin the test app server is configured with.
COMPANION_ORIGIN = DEFAULT_PUBLIC_URL
MAC = "02:00:00:00:00:01"
SECRET_HASH = hashlib.sha256(b"fake-enrolment-secret-a").hexdigest()
OTHER_HASH = hashlib.sha256(b"fake-enrolment-secret-b").hexdigest()
# Built from fragments so the exposure scan does not read it as a secret.
CANARY = "".join(["CANARY", "-", "zq", "7x", "-", "no", "where"])


@pytest.fixture(autouse=True)
def _english_and_fresh_throttle():
    prefs.set_request_prefs(lang="en")
    console_prepare.THROTTLE.reset()
    console_prepare.SELFTEST_THROTTLE.reset()
    yield
    console_prepare.THROTTLE.reset()
    console_prepare.SELFTEST_THROTTLE.reset()


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    files = built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir), files


def _check(server, cookie, **fields):
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_prepare.CHECK_PATH, form)
    return status, headers, json.loads(body)


def _commit(server, cookie, **fields):
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG, "secret_sha256": SECRET_HASH,
            "profile": "plane"}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, form)
    return status, headers, json.loads(body)


def _logical(state_dir):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return list(fleet_db.dump_logical(conn))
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


def _database_down(monkeypatch):
    """Make every prepare route's own database access fail the way an
    unreadable fleet.db does (the sign-in store shares the file, so the file
    itself cannot be broken while a session still has to be recognised).
    Returns the list of attempts."""
    attempts = []

    def unreadable(_h, _operation):
        attempts.append(1)
        raise sqlite3.DatabaseError("database disk image is malformed " + CANARY)

    monkeypatch.setattr(console_prepare, "in_fleet", unreadable)
    return attempts


def _second_admin(server):
    return fx.admin_cookie(server.state_dir, fx.SECOND_ADMIN_EMAIL)


# ---- the files route -------------------------------------------------------


def test_files_allow_list_serves_a_registered_hash_with_its_exact_bytes(rig):
    server, cookie, files = rig
    for name, data in files.items():
        digest = hashlib.sha256(data).hexdigest()
        status, headers, body = http_request(
            server.url(console_prepare.FILES_PREFIX + digest + console_prepare.FILES_SUFFIX),
            cookie=cookie)
        assert (status, body) == (200, data), name
        assert headers["Cache-Control"] == "no-store"


def test_files_allow_list_refuses_every_other_name_and_a_query_string(rig):
    server, cookie, files = rig
    digest = hashlib.sha256(files["bootloader"]).hexdigest()
    names = [
        "f" * 64 + ".bin", digest.upper() + ".bin", digest[:63] + ".bin",
        digest + "0.bin", "../" + digest + ".bin", "..%2f" + digest + ".bin",
        digest + ".bin?x=1", digest + ".bin?" + digest, digest + ".bin/", digest + ".BIN",
    ]
    for name in names:
        status, _headers, body = http_request(
            server.url(console_prepare.FILES_PREFIX + name), cookie=cookie)
        assert status == 404, name
        assert files["bootloader"] not in body


# ---- check -----------------------------------------------------------------


@pytest.mark.parametrize("mac, verdict, reset_allowed", [
    (MAC, "new", False),
    (fx.MAC_LIVE, "registered", True),
    (fx.MAC_OWNED, "registered", True),
    (fx.MAC_PENDING, "pending", True),
    (fx.MAC_RETIRED, "retired", False),
])
def test_verdict_http_names_the_frame_and_whether_a_reset_could_apply(
        rig, mac, verdict, reset_allowed):
    server, cookie, _files = rig
    status, headers, answer = _check(server, cookie, mac=mac)
    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert answer == {"verdict": verdict, "reset_allowed": reset_allowed, "api_base": API_BASE,
        "companion_origin": COMPANION_ORIGIN}


def test_verdict_http_offers_no_reset_for_a_registered_frame_of_another_type(rig):
    server, cookie, _files = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("UPDATE devices SET hardware_type = ? WHERE mac = ?",
                         (hardware.EVALUATION_KEY, fx.MAC_OWNED))
    finally:
        conn.close()
    assert _check(server, cookie, mac=fx.MAC_OWNED)[2]["reset_allowed"] is False


def test_verdict_http_never_writes_anything(rig):
    server, cookie, _files = rig
    before = _logical(server.state_dir)
    for mac in (MAC, fx.MAC_LIVE, fx.MAC_OWNED, fx.MAC_PENDING, fx.MAC_RETIRED):
        assert _check(server, cookie, mac=mac)[0] == 200
    assert _logical(server.state_dir) == before


def test_verdict_http_is_a_404_for_a_plain_user_and_a_redirect_for_anonymous(rig):
    server, _cookie, _files = rig
    user = fx.user_cookie(server.state_dir)
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG}
    assert fx.post(server, user, console_prepare.CHECK_PATH, form)[0] == 404
    status, _headers, _body = http_request(
        server.url(console_prepare.CHECK_PATH), "POST",
        data=urllib.parse.urlencode(form).encode())
    assert status in (303, 403)


# ---- commit ----------------------------------------------------------------


def test_commit_http_registers_the_frame_and_answers_label_state_and_pack(rig):
    server, cookie, _files = rig
    status, headers, answer = _commit(server, cookie)
    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert set(answer) == {"label_id", "state", "pack_mah", "frame_id"}
    assert (answer["state"], answer["pack_mah"]) == ("waiting", 10000)
    assert answer["frame_id"].startswith("p_")
    assert SECRET_HASH not in json.dumps(answer)
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        stored = conn.execute(
            "SELECT secret_sha256 FROM pending_devices WHERE mac = ?", (MAC,)).fetchone()
        record = fleet_ops.prepared_record(conn, answer["label_id"])
    finally:
        conn.close()
    assert stored["secret_sha256"] == SECRET_HASH
    assert record is not None and record.mac == MAC


def test_commit_http_for_the_same_mac_again_is_a_409_and_keeps_the_first_hash(rig):
    server, cookie, _files = rig
    assert _commit(server, cookie)[0] == 200
    status, _headers, answer = _commit(server, cookie, secret_sha256=OTHER_HASH)
    assert (status, answer) == (409, {"error": "refused", "reason": "already_registered"})
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        hashes = [r[0] for r in conn.execute(
            "SELECT secret_sha256 FROM pending_devices WHERE mac = ?", (MAC,))]
    finally:
        conn.close()
    assert hashes == [SECRET_HASH]


@pytest.mark.parametrize("note", ["lot A", "", "n" * 201])
def test_commit_http_refuses_a_note_field_and_stores_nothing(rig, note):
    server, cookie, _files = rig
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, note=note)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert not [k for k in _meta_keys(server.state_dir) if k.startswith("frame_")]


def test_commit_http_stores_a_record_with_no_note(rig):
    server, cookie, _files = rig
    status, _headers, answer = _commit(server, cookie)
    assert status == 200
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        record = json.loads(fleet_db.meta_get(conn, "frame_prep:" + MAC))
        assert fleet_ops.prepared_record(conn, answer["label_id"]) is not None
    finally:
        conn.close()
    assert "pack_note" not in record


@pytest.mark.parametrize("extra", [
    {"replace": "1"}, {"replace": "true"}, {"replace": ""}, {"replace": "0"},
    {"replace_registered": "1"}, {"mode": "replace_pending"},
])
def test_no_replace_on_prepare_a_replace_field_is_a_400_and_changes_nothing(rig, extra):
    server, cookie, _files = rig
    for mac in (MAC, fx.MAC_PENDING, fx.MAC_OWNED):
        before = _logical(server.state_dir)
        status, _headers, answer = _commit(
            server, cookie, mac=mac, secret_sha256=OTHER_HASH, **extra)
        assert (status, answer) == (400, {"error": "invalid_request"})
        assert _logical(server.state_dir) == before


@pytest.mark.parametrize("mac", [fx.MAC_PENDING, fx.MAC_OWNED])
@pytest.mark.parametrize("fields", [
    {}, {"secret_sha256": OTHER_HASH},
    {"release": TAG, "secret_sha256": "cd" * 32},
])
def test_no_replace_on_prepare_a_known_mac_is_only_refused(rig, mac, fields):
    server, cookie, _files = rig
    before = [line for line in _logical(server.state_dir) if "audit_log" not in line]
    status, _headers, answer = _commit(server, cookie, mac=mac, **fields)
    assert (status, answer) == (409, {"error": "refused", "reason": "already_registered"})
    after = [line for line in _logical(server.state_dir) if "audit_log" not in line]
    assert after == before
    denied = [row for row in fx.audit_rows(server.state_dir, fleet_ops.ACTION_PREPARE)
              if row["outcome"] == "denied"]
    assert denied and all("already_registered" in row["detail"] for row in denied)


def test_no_replace_on_prepare_no_request_sequence_changes_a_stored_hash(rig, monkeypatch):
    server, cookie, _files = rig
    monkeypatch.setattr(console_prepare, "THROTTLE", console_prepare.RefusalThrottle(
        session_limit=1000, session_lockout_s=1, global_limit=1000, global_lockout_s=1))
    before = sorted(_stored_hashes(server.state_dir))
    for mac in (fx.MAC_LIVE, fx.MAC_OWNED, fx.MAC_PENDING, fx.MAC_RETIRED):
        _check(server, cookie, mac=mac)
        for extra in ({}, {"replace": "1"}, {"note": "n"}):
            _commit(server, cookie, mac=mac, secret_sha256=OTHER_HASH, **extra)
    assert sorted(_stored_hashes(server.state_dir)) == before


def _stored_hashes(state_dir):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        for table in ("devices", "pending_devices"):
            for row in conn.execute("SELECT mac, secret_sha256 FROM %s" % table):
                yield table, row["mac"], row["secret_sha256"]
    finally:
        conn.close()


# ---- outcome to status -----------------------------------------------------


@pytest.mark.parametrize("mac, reason", [
    (fx.MAC_LIVE, "already_registered"), (fx.MAC_OWNED, "already_registered"),
    (fx.MAC_PENDING, "already_registered"),
    (fx.MAC_RETIRED, "retired"),
])
def test_status_mapping_a_known_frame_is_a_409_with_its_reason_word(rig, mac, reason):
    server, cookie, _files = rig
    status, _headers, answer = _commit(server, cookie, mac=mac)
    assert (status, answer) == (409, {"error": "refused", "reason": reason})


@pytest.mark.parametrize("kind", [LIVE + "x", "nope", hardware.SIM_CLONE_KEY, ""])
def test_status_mapping_an_unknown_hardware_type_is_a_400_on_both_routes(rig, kind):
    server, cookie, _files = rig
    for call in (_check, _commit):
        status, _headers, answer = call(server, cookie, hardware_type=kind)
        assert (status, answer) == (400, {"error": "invalid_request"})


@pytest.mark.parametrize("release", ["fw-v9.9.9", "bench-20261201", "../etc", TAG + "0", ""])
def test_status_mapping_an_unknown_or_bench_release_is_a_404_on_both_routes(rig, release):
    server, cookie, _files = rig
    for call in (_check, _commit):
        status, _headers, answer = call(server, cookie, release=release)
        assert (status, answer) == (404, {"error": "unavailable"})
    assert _count(server.state_dir, "pending_devices", "mac = '%s'" % MAC) == 0


@pytest.mark.parametrize("mac", ["", "not-a-mac", "02:00:00:00:00", "02-00-00-00-00-01x"])
def test_status_mapping_a_malformed_mac_is_a_400(rig, mac):
    server, cookie, _files = rig
    assert _check(server, cookie, mac=mac)[0] == 400
    assert _commit(server, cookie, mac=mac)[0] == 400


def test_status_mapping_an_unreadable_database_is_a_fixed_503_without_detail(rig, monkeypatch):
    server, cookie, _files = rig
    attempts = _database_down(monkeypatch)
    for call in (_check, _commit):
        status, headers, answer = call(server, cookie)
        assert (status, answer) == (503, {"error": "unavailable"})
        assert headers["Cache-Control"] == "no-store"
        assert CANARY not in json.dumps(answer)
    assert len(attempts) == 2


def test_status_mapping_a_failed_commit_leaves_nothing_registered(rig, monkeypatch):
    server, cookie, _files = rig

    def broken(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open " + CANARY)

    monkeypatch.setattr(fleet_ops, "prepare_commit", broken)
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie)
    assert (status, answer) == (503, {"error": "unavailable"})
    assert CANARY not in json.dumps(answer)
    assert _logical(server.state_dir) == before


def test_status_mapping_every_json_answer_is_never_cached(rig):
    server, cookie, _files = rig
    answers = [
        _check(server, cookie), _check(server, cookie, mac="x"),
        _check(server, cookie, release="fw-v9.9.9"), _commit(server, cookie, mac="x"),
        _commit(server, cookie, mac=fx.MAC_OWNED), _commit(server, cookie),
    ]
    assert [a[0] for a in answers] == [200, 400, 404, 400, 409, 200]
    assert all(a[1]["Cache-Control"] == "no-store" for a in answers)
    assert all(a[1]["Content-Type"] == "application/json; charset=utf-8" for a in answers)


# ---- allow-lists -----------------------------------------------------------

_DISALLOWED = [
    "secret", "enrol_secret", "provision_secret", "replace", "wifi_ssid", "wifi_pass",
    "ssid", "password", "ip", "gateway", "static_ip", "network", "api_base", "token",
    "device_token", "MAC", "Mac", "surprise", "", "note",
]


@pytest.mark.parametrize("name", _DISALLOWED)
def test_allow_list_check_rejects_a_field_outside_its_list(rig, name):
    server, cookie, _files = rig
    before = _logical(server.state_dir)
    status, _headers, answer = _check(server, cookie, **{name: CANARY})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert CANARY not in json.dumps(answer)
    assert _logical(server.state_dir) == before


@pytest.mark.parametrize("name", _DISALLOWED)
def test_allow_list_commit_rejects_a_field_outside_its_list(rig, name):
    server, cookie, _files = rig
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, **{name: CANARY})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert _count(server.state_dir, "pending_devices", "mac = '%s'" % MAC) == 0
    assert not [k for k in _meta_keys(server.state_dir) if k.startswith("frame_")]
    assert fx.audit_rows(server.state_dir, fleet_ops.ACTION_PREPARE) == []


def test_allow_list_check_does_not_accept_the_commit_only_fields(rig):
    server, cookie, _files = rig
    for name, value in (("secret_sha256", SECRET_HASH), ("note", "lot A")):
        assert _check(server, cookie, **{name: value})[0] == 400


@pytest.mark.parametrize("value", [
    "", "AB" * 32, "ab" * 31, "ab" * 33, "g" * 64, "ab" * 32 + "\n", " " + "ab" * 32,
    CANARY, "ab" * 32 + "&replace=1",
])
def test_allow_list_commit_needs_a_lowercase_sha256(rig, monkeypatch, value):
    server, cookie, _files = rig
    calls = []
    monkeypatch.setattr(fleet_ops, "prepare_commit", lambda *a, **k: calls.append(a))
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, secret_sha256=value)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert calls == []


CLAIM_HASH = "cd" * 32


def test_claim_commit_stores_the_claim_hash_on_the_pending_row(rig):
    server, cookie, _files = rig
    status, _headers, answer = _commit(server, cookie, claim_sha256=CLAIM_HASH)
    assert status == 200
    assert CLAIM_HASH not in json.dumps(answer)
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        stored = conn.execute(
            "SELECT claim_sha256 FROM pending_devices WHERE mac = ?", (MAC,)).fetchone()
    finally:
        conn.close()
    assert stored["claim_sha256"] == CLAIM_HASH


@pytest.mark.parametrize("value", [
    "", "CD" * 32, "cd" * 31, "g" * 64, "cd" * 32 + "\n", "ABCDEFGHIJKLMNOPQRSTUVWXY2", CANARY])
def test_claim_commit_needs_a_lowercase_sha256_when_present(rig, monkeypatch, value):
    server, cookie, _files = rig
    calls = []
    monkeypatch.setattr(fleet_ops, "prepare_commit", lambda *a, **k: calls.append(a))
    before = _logical(server.state_dir)
    status, _headers, answer = _commit(server, cookie, claim_sha256=value)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _logical(server.state_dir) == before
    assert calls == []


def test_allow_list_a_request_missing_a_required_field_is_a_400(rig):
    server, cookie, _files = rig
    for name in ("mac", "hardware_type", "release"):
        form = {"mac": MAC, "hardware_type": LIVE, "release": TAG}
        del form[name]
        assert fx.post(server, cookie, console_prepare.CHECK_PATH, form)[0] == 400
        form["secret_sha256"] = SECRET_HASH
        assert fx.post(server, cookie, console_prepare.COMMIT_PATH, form)[0] == 400
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG}
    assert fx.post(server, cookie, console_prepare.COMMIT_PATH, form)[0] == 400
    assert _count(server.state_dir, "pending_devices", "mac = '%s'" % MAC) == 0


def test_allow_list_the_field_sets_are_the_public_constants(rig):
    assert console_prepare.CHECK_FIELDS == {"csrf_token", "mac", "hardware_type", "release"}
    assert console_prepare.COMMIT_FIELDS == console_prepare.CHECK_FIELDS | {
        "secret_sha256", "claim_sha256"}
    assert "claim_sha256" not in console_prepare.COMMIT_REQUIRED


# ---- throttle --------------------------------------------------------------


def _throttle(monkeypatch, session=3, overall=1000):
    monkeypatch.setattr(console_prepare, "THROTTLE", console_prepare.RefusalThrottle(
        session_limit=session, session_lockout_s=300, global_limit=overall,
        global_lockout_s=900))


def test_throttle_locks_a_session_before_the_database_is_opened(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch)
    for _ in range(3):
        assert _check(server, cookie, mac=fx.MAC_LIVE)[2]["verdict"] == "registered"
    attempts = _database_down(monkeypatch)
    # Another session reaches the broken database, so it is the lockout that
    # answered the first one.
    assert _check(server, _second_admin(server))[0] == 503
    assert len(attempts) == 1
    status, headers, answer = _check(server, cookie)
    assert status == 429
    assert answer == {"error": "throttled"}
    assert 1 <= int(headers["Retry-After"]) <= 300
    assert headers["Cache-Control"] == "no-store"
    assert _commit(server, cookie)[0] == 429
    assert len(attempts) == 1


def test_throttle_a_second_session_is_not_locked_by_the_first(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch)
    for _ in range(3):
        _check(server, cookie, mac=fx.MAC_LIVE)
    assert _check(server, cookie)[0] == 429
    assert _check(server, _second_admin(server))[0] == 200


def test_throttle_the_global_lockout_covers_every_session(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch, session=100, overall=4)
    other = _second_admin(server)
    for who in (cookie, other, cookie, other):
        _check(server, who, mac=fx.MAC_LIVE)
    assert _check(server, cookie)[0] == 429
    assert _check(server, other)[0] == 429


@pytest.mark.parametrize("attempt", [
    lambda s, c: _check(s, c, mac=fx.MAC_OWNED),
    lambda s, c: _check(s, c, mac="nope"),
    lambda s, c: _check(s, c, release="fw-v9.9.9"),
    lambda s, c: _commit(s, c, mac=fx.MAC_OWNED),
    lambda s, c: _commit(s, c, secret_sha256="nope"),
    lambda s, c: _commit(s, c, replace="1"),
], ids=["registered-verdict", "bad-mac", "unknown-release", "commit-409", "bad-hash",
        "replace-field"])
def test_throttle_counts_every_kind_of_refused_attempt(rig, monkeypatch, attempt):
    server, cookie, _files = rig
    _throttle(monkeypatch, session=2)
    attempt(server, cookie)
    attempt(server, cookie)
    assert _check(server, cookie)[0] == 429


def test_throttle_successful_batches_never_lock(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch, session=2, overall=2)
    for number in range(12):
        mac = "02:00:00:00:10:%02x" % number
        assert _check(server, cookie, mac=mac)[2]["verdict"] == "new"
        status, _headers, _answer = _commit(server, cookie, mac=mac)
        assert status == 200
    assert _count(server.state_dir, "pending_devices", "mac LIKE '02:00:00:00:10:%'") == 12


def test_throttle_a_database_error_is_not_a_refused_attempt(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch, session=2)
    _database_down(monkeypatch)
    for _ in range(4):
        assert _check(server, cookie)[0] == 503


def test_throttle_probing_cannot_grow_the_audit_table(rig, monkeypatch):
    server, cookie, _files = rig
    _throttle(monkeypatch, session=3)
    for _ in range(3):
        assert _commit(server, cookie, mac=fx.MAC_OWNED)[0] == 409
    audited = _count(server.state_dir, "audit_log")
    for _ in range(25):
        assert _commit(server, cookie, mac=fx.MAC_OWNED)[0] == 429
    assert _count(server.state_dir, "audit_log") == audited


def test_throttle_the_lockout_lifts_after_its_duration(rig, monkeypatch):
    server, cookie, _files = rig
    now = [1000.0]
    monkeypatch.setattr(console_prepare, "THROTTLE", console_prepare.RefusalThrottle(
        session_limit=2, session_lockout_s=300, global_limit=100, global_lockout_s=900,
        clock=lambda: now[0]))
    _check(server, cookie, mac=fx.MAC_LIVE)
    _check(server, cookie, mac=fx.MAC_LIVE)
    assert _check(server, cookie)[0] == 429
    now[0] += 301
    assert _check(server, cookie)[0] == 200


def test_throttle_the_default_limits_allow_a_few_mistakes(rig):
    server, cookie, _files = rig
    for _ in range(console_prepare.SESSION_LIMIT - 1):
        assert _check(server, cookie, mac=fx.MAC_LIVE)[0] == 200
    assert _check(server, cookie)[0] == 200


# ---- csrf and access -------------------------------------------------------


@pytest.mark.parametrize("path", [console_prepare.CHECK_PATH, console_prepare.COMMIT_PATH])
def test_csrf_and_access_a_post_without_a_valid_token_or_with_a_foreign_origin_does_nothing(
        rig, path):
    server, cookie, _files = rig
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG, "secret_sha256": SECRET_HASH}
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


@pytest.mark.parametrize("path", [console_prepare.CHECK_PATH, console_prepare.COMMIT_PATH])
def test_csrf_and_access_a_plain_user_gets_the_unknown_path_page(rig, path):
    server, _cookie, _files = rig
    user = fx.user_cookie(server.state_dir)
    unknown = fx.get(server, user, "/no-such-page-anywhere")
    status, _headers, body = fx.post(server, user, path, {"mac": MAC})
    assert status == 404 and body == unknown[2]
    assert _count(server.state_dir, "pending_devices", "mac = '%s'" % MAC) == 0


# ---- output ----------------------------------------------------------------


_SCANNED_DISALLOWED = (
    "secret", "enrol_secret", "replace", "wifi_ssid", "wifi_pass", "api_base", "note")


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
    assert _commit(server, cookie, mac=fx.MAC_OWNED, note=CANARY)[0] == 400


def test_no_secret_in_output_nothing_canary_shaped_is_stored_or_printed(
        make_app_server, tmp_path):
    def seed(state_dir):
        fx.seed_fleet(state_dir)
        built.publish_with_frame_set(state_dir, TAG, LIVE, tmp_path / "scratch")

    server = make_app_server(
        seed=seed, env_overrides={console_prepare.DEVICE_BASE_URL_ENV: API_BASE})
    _canary_requests(server)
    # An accepted commit shows the run was live.
    assert _commit(server, fx.admin_cookie(server.state_dir), mac="02:00:00:00:00:77")[0] == 200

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
    assert SECRET_HASH not in server.read_stdout()


# ---- the self-test audit line ----------------------------------------------

OK_WORDS = {"wifi": "ok", "battery": "ok", "display": "ok"}
CHECKS = ("wifi", "battery", "display")
UNKNOWN_LABEL = "00000000-0000-4000-8000-000000000000"
MIXED_LABEL = "abcdefab-abcd-4abc-8abc-abcdefabcdef"


def _selftest(server, cookie, label_id, **fields):
    form = {"label_id": label_id, **OK_WORDS}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_prepare.SELFTEST_PATH, form)
    return status, headers, json.loads(body)


def _selftest_rows(server):
    return fx.audit_rows(server.state_dir, fleet_ops.ACTION_SELFTEST)


def _prepared_label(server, cookie, mac=MAC):
    status, _headers, answer = _commit(server, cookie, mac=mac)
    assert status == 200
    return answer["label_id"]


def _everything_but_audit(state_dir):
    """Every row of every table except the audit log, and every file under the
    state root except the database files themselves, as one comparable value."""
    conn = fleet_db.connect_readonly(state_dir)
    try:
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name != 'audit_log' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        rows = {name: [tuple(r) for r in conn.execute("SELECT * FROM %s" % name)]
                for name in tables}
    finally:
        conn.close()
    files = {}
    for path in sorted(pathlib.Path(state_dir).rglob("*")):
        if path.is_file() and not path.name.startswith("fleet.db"):
            files[str(path)] = path.read_bytes()
    return rows, files


def test_selftest_records_one_line_with_three_words_for_the_frame(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    status, headers, answer = _selftest(server, cookie, label)
    assert (status, answer) == (200, {"recorded": True})
    assert headers["Cache-Control"] == "no-store"
    rows = _selftest_rows(server)
    assert len(rows) == 1
    row = rows[0]
    assert row["action"] == "frame.selftest" and row["outcome"] == "ok"
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        pending = fleet_db.get_pending_by_mac(conn, MAC)
    finally:
        conn.close()
    assert (row["target_type"], row["target_id"]) == ("pending", str(pending["id"]))
    assert json.loads(row["detail"]) == OK_WORDS
    assert set(json.loads(row["detail"])) == {"wifi", "battery", "display"}


def test_selftest_the_line_names_a_paired_frame_by_its_device_id(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    conn = fleet_db.connect(server.state_dir)
    try:
        pending = fleet_db.get_pending_by_mac(conn, MAC)
        owner = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()[0]
        claimed = fleet_ops.claim_pending(
            conn, server.state_dir, str(pending["id"]), owner,
            fleet_db.AuditActor(None, "test", None))
    finally:
        conn.close()
    assert _selftest(server, cookie, label)[0] == 200
    (row,) = _selftest_rows(server)
    assert (row["target_type"], row["target_id"]) == ("device", claimed.device_id)


def test_selftest_a_label_minted_for_a_frame_that_was_not_prepared_here_is_a_404(rig):
    server, cookie, _files = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        device = fleet_db.get_device_by_mac(conn, fx.MAC_LIVE)
        label_id = fleet_ops.label_for_device(conn, str(device["id"]))
    finally:
        conn.close()
    status, _headers, answer = _selftest(server, cookie, label_id)
    assert (status, answer) == (404, {"error": "unavailable"})
    assert _selftest_rows(server) == []


@pytest.mark.parametrize("words, outcome", [
    (dict(wifi="ok", battery="ok", display="ok"), "ok"),
    (dict(wifi="failed", battery="ok", display="ok"), "failed"),
    (dict(wifi="ok", battery="failed", display="ok"), "failed"),
    (dict(wifi="ok", battery="ok", display="failed"), "failed"),
    (dict(wifi="ok", battery="confirmed", display="ok"), "failed"),
    (dict(wifi="confirmed", battery="ok", display="confirmed"), "failed"),
    (dict(wifi="confirmed", battery="confirmed", display="confirmed"), "failed"),
    (dict(wifi="failed", battery="confirmed", display="ok"), "failed"),
])
def test_selftest_the_outcome_is_ok_only_when_every_word_is_ok(rig, words, outcome):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    assert _selftest(server, cookie, label, **words)[0] == 200
    (row,) = _selftest_rows(server)
    assert row["outcome"] == outcome
    assert json.loads(row["detail"]) == words


def test_selftest_continue_anyway_stores_the_ok_words_as_ok(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    _selftest(server, cookie, label, wifi="ok", battery="confirmed", display="ok")
    (row,) = _selftest_rows(server)
    assert row["outcome"] == "failed"
    assert json.loads(row["detail"]) == {"wifi": "ok", "battery": "confirmed", "display": "ok"}


@pytest.mark.parametrize("field", CHECKS)
@pytest.mark.parametrize("word", [
    "unknown", "skipped", "lost", "not_reported", "passed", "OK", "ok ", " ok", "ok\n",
    "", "okok", "denied", "1", CANARY, "ok&battery=failed"])
def test_selftest_a_word_outside_the_closed_set_is_a_400_and_writes_nothing(rig, field, word):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    before = _everything_but_audit(server.state_dir)
    status, _headers, answer = _selftest(server, cookie, label, **{field: word})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _selftest_rows(server) == []
    assert _everything_but_audit(server.state_dir) == before


@pytest.mark.parametrize("name", ["label_id", "wifi", "battery", "display"])
def test_selftest_a_missing_field_is_a_400_and_writes_nothing(rig, name):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    form = {"label_id": label, **OK_WORDS}
    del form[name]
    status, _headers, answer = fx.post(server, cookie, console_prepare.SELFTEST_PATH, form)
    assert (status, json.loads(answer)) == (400, {"error": "invalid_request"})
    assert _selftest_rows(server) == []


@pytest.mark.parametrize("name", [
    "network", "ssid", "wifi_ssid", "count", "networks", "rssi", "signal", "voltage",
    "battery_mv", "mv", "secret", "secret_sha256", "pairing_code", "code", "console",
    "text", "mac", "outcome", "detail", "note", "unknown", "Wifi", "WIFI", "Label_id", ""])
def test_selftest_a_field_beyond_the_five_is_a_400_and_writes_nothing(rig, name):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    before = _everything_but_audit(server.state_dir)
    status, _headers, answer = _selftest(server, cookie, label, **{name: CANARY})
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert CANARY not in json.dumps(answer)
    assert _selftest_rows(server) == []
    assert _everything_but_audit(server.state_dir) == before
    assert CANARY.encode() not in pathlib.Path(
        fleet_db.fleet_db_path(server.state_dir)).read_bytes()


@pytest.mark.parametrize("name", ["label_id", "wifi", "battery", "display"])
def test_selftest_a_repeated_field_is_a_400_and_writes_nothing(rig, name):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    form = {"label_id": label, **OK_WORDS}
    pairs = list(form.items()) + [(name, form[name])]
    data = with_csrf(cookie, dict(pairs))
    data = data + b"&" + urllib.parse.urlencode({name: form[name]}).encode()
    status, _headers, body = http_request(
        server.url(console_prepare.SELFTEST_PATH), "POST", data=data, cookie=cookie)
    assert (status, json.loads(body)) == (400, {"error": "invalid_request"})
    assert _selftest_rows(server) == []


@pytest.mark.parametrize("label_id", [
    "", "x", "not-a-label", MIXED_LABEL.upper(), MIXED_LABEL.replace("-", ""),
    "{" + UNKNOWN_LABEL + "}", "urn:uuid:" + UNKNOWN_LABEL, " " + UNKNOWN_LABEL,
    UNKNOWN_LABEL + "\n", UNKNOWN_LABEL + "0", CANARY])
def test_selftest_a_label_that_is_not_a_canonical_uuid_is_a_400(rig, label_id):
    server, cookie, _files = rig
    before = _everything_but_audit(server.state_dir)
    status, _headers, answer = _selftest(server, cookie, label_id)
    assert (status, answer) == (400, {"error": "invalid_request"})
    assert _selftest_rows(server) == []
    assert _everything_but_audit(server.state_dir) == before


def test_selftest_a_well_formed_label_that_points_to_no_frame_is_a_404(rig):
    server, cookie, _files = rig
    _prepared_label(server, cookie)
    status, _headers, answer = _selftest(server, cookie, UNKNOWN_LABEL)
    assert (status, answer) == (404, {"error": "unavailable"})
    assert _selftest_rows(server) == []


def test_selftest_a_label_whose_frame_is_gone_is_a_404(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("DELETE FROM pending_devices WHERE mac = ?", (MAC,))
    finally:
        conn.close()
    assert _selftest(server, cookie, label)[0] == 404
    assert _selftest_rows(server) == []


def test_selftest_changes_nothing_but_the_audit_table(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    before = _everything_but_audit(server.state_dir)
    audited = _count(server.state_dir, "audit_log")
    for words in (OK_WORDS, dict(wifi="ok", battery="confirmed", display="failed")):
        assert _selftest(server, cookie, label, **words)[0] == 200
    assert _everything_but_audit(server.state_dir) == before
    assert _count(server.state_dir, "audit_log") == audited + 2


def test_selftest_the_line_holds_no_secret_hash_code_network_or_number(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    status, _headers, answer = _selftest(server, cookie, label, battery="confirmed")
    assert status == 200
    (row,) = _selftest_rows(server)
    stored = json.dumps(row, sort_keys=True)
    assert SECRET_HASH not in stored and SECRET_HASH not in json.dumps(answer)
    assert not any(ch.isdigit() for ch in row["detail"])
    assert row["detail"] == json.dumps(
        {"battery": "confirmed", "display": "ok", "wifi": "ok"}, sort_keys=True)


def test_selftest_nothing_canary_shaped_is_stored_or_printed(make_app_server, tmp_path):
    def seed(state_dir):
        fx.seed_fleet(state_dir)
        built.publish_with_frame_set(state_dir, TAG, LIVE, tmp_path / "scratch")

    server = make_app_server(
        seed=seed, env_overrides={console_prepare.DEVICE_BASE_URL_ENV: API_BASE})
    cookie = fx.admin_cookie(server.state_dir)
    label = _prepared_label(server, cookie)
    refused = 0
    for name in ("voltage", "ssid", "count", "signal", "secret", "code", "wifi"):
        if refused % 6 == 0:
            cookie = fx.admin_cookie(server.state_dir)
        assert _selftest(server, cookie, label, **{name: CANARY})[0] == 400
        refused += 1
    assert _selftest(server, cookie, CANARY)[0] == 400
    assert _selftest(server, cookie, label, battery="failed")[0] == 200

    stored = b""
    for suffix in ("", "-wal", "-shm"):
        try:
            stored += pathlib.Path(fleet_db.fleet_db_path(server.state_dir) + suffix).read_bytes()
        except FileNotFoundError:
            continue
    assert CANARY.encode() not in stored
    assert CANARY not in server.read_stdout()
    assert SECRET_HASH not in server.read_stdout()


def test_selftest_an_unreadable_database_is_a_fixed_503_and_not_a_refusal(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    attempts = _database_down(monkeypatch)
    monkeypatch.setattr(console_prepare, "SELFTEST_THROTTLE", console_prepare.RefusalThrottle(
        session_limit=2, session_lockout_s=300, global_limit=100, global_lockout_s=900))
    for _ in range(4):
        status, headers, answer = _selftest(server, cookie, label)
        assert (status, answer) == (503, {"error": "unavailable"})
        assert headers["Cache-Control"] == "no-store"
    assert len(attempts) == 4


def _selftest_throttle(monkeypatch, session=3, overall=1000, clock=None):
    kwargs = {} if clock is None else {"clock": clock}
    monkeypatch.setattr(console_prepare, "SELFTEST_THROTTLE", console_prepare.RefusalThrottle(
        session_limit=session, session_lockout_s=300, global_limit=overall,
        global_lockout_s=900, **kwargs))


def test_selftest_a_flood_of_refused_posts_is_limited_with_a_wait(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    _selftest_throttle(monkeypatch)
    for _ in range(3):
        assert _selftest(server, cookie, label, wifi="nope")[0] == 400
    status, headers, answer = _selftest(server, cookie, label)
    assert (status, answer) == (429, {"error": "throttled"})
    assert 1 <= int(headers["Retry-After"]) <= 300
    assert _selftest_rows(server) == []
    # Another session is not locked by the first.
    other = _second_admin(server)
    assert _selftest(server, other, label)[0] == 200


def test_selftest_the_global_lockout_covers_every_session(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    _selftest_throttle(monkeypatch, session=100, overall=3)
    other = _second_admin(server)
    for who in (cookie, other, cookie):
        assert _selftest(server, who, label, wifi="nope")[0] == 400
    assert _selftest(server, cookie, label)[0] == 429
    assert _selftest(server, other, label)[0] == 429


def test_selftest_the_lockout_lifts_after_its_duration(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    now = [1000.0]
    _selftest_throttle(monkeypatch, session=2, clock=lambda: now[0])
    for _ in range(2):
        _selftest(server, cookie, label, wifi="nope")
    assert _selftest(server, cookie, label)[0] == 429
    now[0] += 301
    assert _selftest(server, cookie, label)[0] == 200


def test_selftest_its_flood_is_counted_apart_from_the_preparation_throttle(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    _selftest_throttle(monkeypatch, session=2)
    for _ in range(2):
        _selftest(server, cookie, label, wifi="nope")
    assert _selftest(server, cookie, label)[0] == 429
    assert _check(server, cookie)[0] == 200
    assert _commit(server, cookie, mac="02:00:00:00:00:02")[0] == 200
    console_prepare.SELFTEST_THROTTLE.reset()
    _throttle(monkeypatch, session=2)
    for _ in range(2):
        _check(server, cookie, mac=fx.MAC_LIVE)
    assert _check(server, cookie)[0] == 429
    assert _selftest(server, cookie, label)[0] == 200


def test_selftest_probing_cannot_grow_the_audit_table(rig, monkeypatch):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    _selftest_throttle(monkeypatch, session=3)
    for _ in range(3):
        assert _selftest(server, cookie, UNKNOWN_LABEL)[0] == 404
    audited = _count(server.state_dir, "audit_log")
    for _ in range(25):
        assert _selftest(server, cookie, label)[0] == 429
    assert _count(server.state_dir, "audit_log") == audited


def test_selftest_a_post_without_a_valid_token_or_with_a_foreign_origin_does_nothing(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    form = {"label_id": label, **OK_WORDS}
    plain = urllib.parse.urlencode(form).encode()
    wrong = urllib.parse.urlencode({**form, "csrf_token": "0" * 64}).encode()
    for body in (plain, wrong):
        status, _headers, answer = http_request(
            server.url(console_prepare.SELFTEST_PATH), "POST", data=body, cookie=cookie)
        assert status == 403
        assert b"recorded" not in answer
    status, _headers, _answer = http_request(
        server.url(console_prepare.SELFTEST_PATH), "POST", data=with_csrf(cookie, form),
        cookie=cookie, extra_headers={"Origin": "https://evil.example.test"})
    assert status == 403
    assert _selftest_rows(server) == []


def test_selftest_a_plain_user_gets_the_unknown_path_page(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    user = fx.user_cookie(server.state_dir)
    unknown = fx.get(server, user, "/no-such-page-anywhere")
    status, _headers, body = fx.post(
        server, user, console_prepare.SELFTEST_PATH, {"label_id": label, **OK_WORDS})
    assert status == 404 and body == unknown[2]
    assert _selftest_rows(server) == []


def test_selftest_without_a_session_is_sent_to_sign_in_and_writes_nothing(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    status, headers, _body = http_request(
        server.url(console_prepare.SELFTEST_PATH), "POST",
        data=urllib.parse.urlencode({"label_id": label, **OK_WORDS}).encode())
    assert status in (302, 303) and "/login" in headers["Location"]
    assert _selftest_rows(server) == []


def test_selftest_the_field_sets_are_the_public_constants():
    assert console_prepare.SELFTEST_REQUIRED == {"label_id", "wifi", "battery", "display"}
    assert console_prepare.SELFTEST_FIELDS == console_prepare.SELFTEST_REQUIRED | {"csrf_token"}


def test_selftest_the_operation_refuses_a_word_outside_the_set_for_every_field(rig):
    server, cookie, _files = rig
    label = _prepared_label(server, cookie)
    actor = fleet_db.AuditActor(None, "test", None)
    conn = fleet_db.connect(server.state_dir)
    try:
        for field in CHECKS:
            for word in ("unknown", "skipped", "", "OK", None, 1):
                words = dict(OK_WORDS, **{field: word})
                with pytest.raises(ValueError):
                    fleet_ops.record_selftest(conn, actor, label, **words)
        with pytest.raises(ValueError):
            fleet_ops.record_selftest(conn, actor, "not-a-label", **OK_WORDS)
        assert fleet_ops.record_selftest(conn, actor, UNKNOWN_LABEL, **OK_WORDS) is False
        assert fleet_ops.record_selftest(conn, actor, label, **OK_WORDS) is True
    finally:
        conn.close()
    assert len(_selftest_rows(server)) == 1


# ---- the frame's profile -----------------------------------------------------


def _profile_of(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return frame_profile.profile_of(conn, mac)
    finally:
        conn.close()


def _profile_row(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return fleet_db.meta_get(conn, frame_profile.PROFILE_META_PREFIX + mac)
    finally:
        conn.close()


@pytest.mark.parametrize("profile", [None, "", "x", "Plane", "photo "])
def test_profile_a_commit_without_a_known_profile_is_refused_and_writes_nothing(
        rig, profile):
    server, cookie, _files = rig
    before = _logical(server.state_dir)
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG, "secret_sha256": SECRET_HASH}
    if profile is not None:
        form["profile"] = profile
    status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, form)
    assert (status, json.loads(body)) == (400, {"error": "profile"})
    after = [line for line in _logical(server.state_dir) if "audit_log" not in line]
    assert after == [line for line in before if "audit_log" not in line]
    assert _count(server.state_dir, "pending_devices", "mac = '%s'" % MAC) == 0
    assert fx.audit_rows(server.state_dir, "frame.prepare") == []


@pytest.mark.parametrize("profile", ["photo", "plane", "both"])
def test_profile_a_commit_stores_the_chosen_profile_and_names_it_in_activity(rig, profile):
    server, cookie, _files = rig
    status, _headers, _answer = _commit(server, cookie, profile=profile)
    assert status == 200
    assert _profile_row(server.state_dir, MAC) == profile
    assert _profile_of(server.state_dir, MAC) == profile
    (row,) = fx.audit_rows(server.state_dir, "frame.prepare")
    assert json.loads(row["detail"])["profile"] == profile
