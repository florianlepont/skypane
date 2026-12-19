# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration routes of the preparation page over a real in-process companion and a
real fleet.db: what a label id answers about the frame's screen window and calibration
screen, starting and ending the screen, saving the four counts with one audit line, and
that no answer carries the frame's address, its secret or its pending id."""
import json
import os
import sqlite3
import time
import urllib.parse

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import prefs
from companion.console import prepare as console_prepare
from companion.console import prepare_calibration as route
from companion_app_server import http_request, with_csrf
from server import (
    device_config, device_dirs, fleet_db, fleet_ops, frame_calibration, frame_profile,
    frame_window, hardware, poll_cycle)

SECOND = hardware.EVALUATION_KEY
WHOLE = hardware.LEGACY_KEY
WHOLE_MAC = "02:00:00:00:00:08"
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
MAC = "02:00:00:00:00:07"
SECRET_HASH = "cd" * 32
UNKNOWN_LABEL = "00000000-0000-4000-8000-000000000000"
MIXED_LABEL = "abcdefab-abcd-4abc-8abc-abcdefabcdef"
GOOD = {"left": "40", "top": "20", "right": "44", "bottom": "6"}
M = frame_window.Margins


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    prefs.set_request_prefs(lang="en")
    console_prepare.THROTTLE.reset()
    route.THROTTLE.reset()
    yield
    console_prepare.THROTTLE.reset()
    route.THROTTLE.reset()


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    """A fleet with a release for the 7.3 inch type. Yields (server, admin cookie)."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    built.publish_with_frame_set(server.state_dir, TAG, SECOND, tmp_path / "second")
    built.publish_with_frame_set(server.state_dir, TAG, WHOLE, tmp_path / "whole")
    return server, fx.admin_cookie(server.state_dir)


def _prepare(server, cookie, mac=MAC, hardware_type=SECOND):
    """Commit a frame through the real preparation route; returns its label id."""
    form = {"mac": mac, "hardware_type": hardware_type, "release": TAG,
            "secret_sha256": SECRET_HASH, "profile": "plane"}
    status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, form)
    assert status == 200
    return json.loads(body)["label_id"]


def _get(server, cookie, label):
    status, headers, body = fx.get(server, cookie, route.CALIBRATION_PREFIX + label)
    return status, headers, json.loads(body)


def _post(server, cookie, label, action, **fields):
    form = {"label_id": label, "action": action}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, route.CALIBRATION_PATH, form)
    return status, headers, json.loads(body)


def _shown(server, mac=MAC):
    """What the device server does on the frame's first fetch of the screen."""
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.mark_shown(conn, mac, _now())
    finally:
        conn.close()


def _now():
    return int(time.time())


def _stored(server, mac=MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.margins_for(conn, mac)
    finally:
        conn.close()


def _pending_id(server, mac=MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        return str(fleet_db.get_pending_by_mac(conn, mac)["id"])
    finally:
        conn.close()


def _calibration_audit(server):
    return fx.audit_rows(server.state_dir, frame_calibration.ACTION_CALIBRATION)


def test_by_label_id_the_step_starts_the_screen_sees_it_shown_saves_and_ends_it(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    type_margins = list(frame_window.default_margins(hardware.REGISTRY[SECOND]))

    status, headers, answer = _get(server, cookie, label)
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert answer == {
        "takes_window": True, "mode": "off", "until": None, "margins": None,
        "type_margins": type_margins}

    status, _headers, answer = _post(server, cookie, label, "start")
    assert status == 200 and answer["mode"] == "requested"
    assert isinstance(answer["until"], int)
    assert _get(server, cookie, label)[2]["mode"] == "requested"

    assert _shown(server)
    answer = _get(server, cookie, label)[2]
    assert answer["mode"] == "showing" and isinstance(answer["until"], int)

    status, _headers, answer = _post(server, cookie, label, "save", **GOOD)
    assert status == 200
    assert answer == {"margins": [40, 20, 44, 6], "mode": "off"}
    assert _stored(server) == M(40, 20, 44, 6)

    (row,) = _calibration_audit(server)
    assert (row["target_type"], row["target_id"]) == ("pending", _pending_id(server))
    assert json.loads(row["detail"]) == {"old": None, "new": [40, 20, 44, 6]}

    after = _get(server, cookie, label)[2]
    assert after["margins"] == [40, 20, 44, 6] and after["mode"] == "off"
    assert after["until"] is None


def test_no_answer_carries_the_address_the_secret_or_the_pending_id(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    answers = [_get(server, cookie, label)]
    answers.append(_post(server, cookie, label, "start"))
    _shown(server)
    answers.append(_get(server, cookie, label))
    answers.append(_post(server, cookie, label, "save", **GOOD))
    answers.append(_post(server, cookie, label, "finish"))
    answers.append(_get(server, cookie, UNKNOWN_LABEL))
    answers.append(_post(server, cookie, label, "save", left="999", top="0", right="0",
                         bottom="0"))
    text = json.dumps([[status, dict(headers), body] for status, headers, body in answers])
    forbidden = [MAC, MAC.replace(":", ""), MAC.upper(), MAC.replace(":", "-"),
                 SECRET_HASH, _pending_id(server)]
    for needle in forbidden:
        assert needle.lower() not in text.lower(), needle


def test_a_plain_user_gets_the_access_gate_and_a_post_needs_the_token(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    user = fx.user_cookie(server.state_dir)
    unknown = fx.get(server, user, "/no-such-page-anywhere")
    status, _headers, body = fx.get(server, user, route.CALIBRATION_PREFIX + label)
    assert status == 404 and body == unknown[2]
    status, _headers, body = fx.post(
        server, user, route.CALIBRATION_PATH, {"label_id": label, "action": "start"})
    assert status == 404 and body == unknown[2]

    form = {"label_id": label, "action": "start"}
    plain = urllib.parse.urlencode(form).encode()
    wrong = urllib.parse.urlencode({**form, "csrf_token": "0" * 64}).encode()
    for data in (plain, wrong):
        status, _headers, _body = http_request(
            server.url(route.CALIBRATION_PATH), "POST", data=data, cookie=cookie)
        assert status == 403
    status, _headers, _body = http_request(
        server.url(route.CALIBRATION_PATH), "POST", data=with_csrf(cookie, form),
        cookie=cookie, extra_headers={"Origin": "https://evil.example.test"})
    assert status == 403
    conn = fleet_db.connect(server.state_dir)
    try:
        assert frame_calibration.calibration_mode(conn, MAC, _now()).state == "off"
    finally:
        conn.close()



# ---- refusals: every wrong request is a fixed answer and writes nothing -------------

_NOON_UTC = 1_790_510_400.0
CANARY = "".join(["CANARY", "-", "zq", "7x", "-", "no", "where"])
INVALID = {"error": "invalid_request"}
UNKNOWN = {"error": "unknown_frame"}


def _logical(server):
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        return list(fleet_db.dump_logical(conn))
    finally:
        conn.close()


def _raw_post(server, cookie, body):
    status, headers, answer = http_request(
        server.url(route.CALIBRATION_PATH), "POST", data=body, cookie=cookie)
    return status, headers, json.loads(answer)


def _claim(server, mac=MAC):
    """Pair the prepared frame the way the console does; returns its state directory."""
    conn = fleet_db.connect(server.state_dir)
    try:
        pending = fleet_db.get_pending_by_mac(conn, mac)
        owner = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()[0]
        fleet_ops.claim_pending(
            conn, server.state_dir, str(pending["id"]), owner,
            fleet_db.AuditActor(None, "test", None))
        row = fleet_db.get_device_by_mac(conn, mac)
        return device_dirs.resolve_state_dir(server.state_dir, str(row["state_path"]))
    finally:
        conn.close()


def test_an_unknown_label_is_a_fixed_404_on_get_and_post_and_writes_nothing(rig):
    server, cookie = rig
    _prepare(server, cookie)
    before = _logical(server)
    for action in ("start", "finish", "save"):
        fields = GOOD if action == "save" else {}
        assert _post(server, cookie, UNKNOWN_LABEL, action, **fields)[::2] == (404, UNKNOWN)
    assert _get(server, cookie, UNKNOWN_LABEL)[::2] == (404, UNKNOWN)
    assert _logical(server) == before


def test_a_label_whose_frame_is_gone_is_a_404(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("DELETE FROM pending_devices WHERE mac = ?", (MAC,))
    finally:
        conn.close()
    assert _get(server, cookie, label)[::2] == (404, UNKNOWN)
    assert _post(server, cookie, label, "start")[::2] == (404, UNKNOWN)


@pytest.mark.parametrize("label_id", [
    "", "x", "not-a-label", MIXED_LABEL.upper(), UNKNOWN_LABEL.replace("-", ""),
    "{" + UNKNOWN_LABEL + "}", " " + UNKNOWN_LABEL, UNKNOWN_LABEL + "\n", UNKNOWN_LABEL + "0",
    CANARY])
def test_a_label_that_is_not_a_canonical_uuid_is_a_400_on_post(rig, label_id):
    server, cookie = rig
    _prepare(server, cookie)
    before = _logical(server)
    assert _post(server, cookie, label_id, "start")[::2] == (400, INVALID)
    assert _logical(server) == before


@pytest.mark.parametrize("label_id", ["x", MIXED_LABEL.upper(), UNKNOWN_LABEL + "0", CANARY])
def test_a_label_that_is_not_a_canonical_uuid_is_a_400_on_get(rig, label_id):
    server, cookie = rig
    before = _logical(server)
    status, _headers, answer = _get(server, cookie, label_id)
    assert (status, answer) == (400, INVALID)
    assert CANARY not in json.dumps(answer)
    assert _logical(server) == before


@pytest.mark.parametrize("action", ["", "Start", "stop", "start ", "save;finish", CANARY])
def test_an_action_outside_the_three_is_a_400(rig, action):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    assert _post(server, cookie, label, action)[::2] == (400, INVALID)
    assert _logical(server) == before


@pytest.mark.parametrize("fields", [
    {"note": CANARY}, {"mac": MAC}, {"secret_sha256": SECRET_HASH}, {"width": "5"}])
@pytest.mark.parametrize("action", ["start", "finish", "save"])
def test_a_field_outside_the_lists_is_a_400_and_names_nothing(rig, action, fields):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    extra = GOOD if action == "save" else {}
    status, _headers, answer = _post(server, cookie, label, action, **extra, **fields)
    assert (status, answer) == (400, INVALID)
    assert _logical(server) == before


@pytest.mark.parametrize("action", ["start", "finish"])
def test_margins_sent_with_start_or_finish_are_a_400(rig, action):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    assert _post(server, cookie, label, action, left="40")[::2] == (400, INVALID)
    assert _post(server, cookie, label, action, **GOOD)[::2] == (400, INVALID)
    assert _logical(server) == before


@pytest.mark.parametrize("name", ["label_id", "action", "left"])
def test_a_repeated_field_name_is_a_400(rig, name):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    form = {"label_id": label, "action": "save", **GOOD}
    body = with_csrf(cookie, form) + b"&" + urllib.parse.urlencode({name: form[name]}).encode()
    assert _raw_post(server, cookie, body)[::2] == (400, INVALID)
    assert _logical(server) == before


def test_a_missing_label_or_action_is_a_400(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    for form in ({"action": "start"}, {"label_id": label}, {}):
        body = with_csrf(cookie, form)
        assert _raw_post(server, cookie, body)[::2] == (400, INVALID)


# ---- a type that takes no window ---------------------------------------------------


def test_a_whole_screen_frame_takes_no_window_and_start_and_save_are_refused(rig):
    server, cookie = rig
    label = _prepare(server, cookie, WHOLE_MAC, WHOLE)
    assert _get(server, cookie, label)[2] == {
        "takes_window": False, "mode": "off", "until": None, "margins": None,
        "type_margins": None}
    before = _logical(server)
    refused = {"error": "whole_screen"}
    assert _post(server, cookie, label, "start")[::2] == (409, refused)
    assert _post(server, cookie, label, "save", **GOOD)[::2] == (409, refused)
    assert _logical(server) == before
    assert _stored(server, WHOLE_MAC) is None
    status, _headers, answer = _post(server, cookie, label, "finish")
    assert (status, answer["mode"]) == (200, "off")


def test_a_whole_screen_frame_is_refused_as_such_even_when_the_poll_holds_it(rig, monkeypatch):
    server, cookie = rig
    label = _prepare(server, cookie, WHOLE_MAC, WHOLE)
    _hold(_claim(server, WHOLE_MAC), "display_off", monkeypatch)
    before = _logical(server)
    assert _post(server, cookie, label, "start")[::2] == (409, {"error": "whole_screen"})
    assert _logical(server) == before


# ---- the four counts ---------------------------------------------------------------


@pytest.mark.parametrize("sent, fields", [
    ({"left": "201"}, {"left": "range"}),
    ({"top": "-1"}, {"top": "range"}),
    ({"right": "9999999"}, {"right": "range"}),
    ({"left": "201", "bottom": "300"}, {"left": "range", "bottom": "range"}),
    ({"top": "200", "bottom": "41"}, {"window": "window_too_small"}),
    ({"top": "120", "bottom": "121"}, {"window": "window_too_small"}),
    ({"left": "4.5"}, {"left": "range"}),
    ({"left": ""}, {"left": "range"}),
    ({"left": "abc"}, {"left": "range"}),
    ({"left": "1e1"}, {"left": "range"}),
    ({"left": "\u0663"}, {"left": "range"}),
    ({"left": " "}, {"left": "range"}),
    ({"left": CANARY}, {"left": "range"}),
])
def test_a_save_that_is_out_of_range_is_a_400_with_the_field_and_the_code(rig, sent, fields):
    server, cookie = rig
    label = _prepare(server, cookie)
    _post(server, cookie, label, "start")
    before = _logical(server)
    status, _headers, answer = _post(server, cookie, label, "save", **{**GOOD, **sent})
    assert (status, answer) == (400, {"error": "invalid_fields", "fields": fields})
    assert CANARY not in json.dumps(answer)
    assert _logical(server) == before
    assert _stored(server) is None
    assert _get(server, cookie, label)[2]["mode"] == "requested"


def test_a_save_without_one_of_the_four_is_refused_by_name(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    form = {"label_id": label, "action": "save", "left": "40", "top": "20", "right": "44"}
    status, _headers, answer = _raw_post(server, cookie, with_csrf(cookie, form))
    assert (status, answer) == (
        400, {"error": "invalid_fields", "fields": {"bottom": "range"}})
    assert _logical(server) == before


def test_all_zero_is_a_valid_save_and_the_window_the_type_leaves_too(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    zero = dict.fromkeys(("left", "top", "right", "bottom"), "0")
    assert _post(server, cookie, label, "save", **zero)[2]["margins"] == [0, 0, 0, 0]
    assert _get(server, cookie, label)[2]["margins"] == [0, 0, 0, 0]


def test_a_second_save_audits_the_old_and_the_new_counts(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    _post(server, cookie, label, "save", **GOOD)
    _post(server, cookie, label, "save", **{**GOOD, "left": "10"})
    first, second = _calibration_audit(server)
    assert json.loads(second["detail"]) == {"old": [40, 20, 44, 6], "new": [10, 20, 44, 6]}
    assert json.loads(first["detail"])["old"] is None


# ---- a frame the poll holds ---------------------------------------------------------


def _hold(state_dir, kind, monkeypatch):
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    if kind == "battery_empty":
        with open(os.path.join(state_dir, "battery_state.json"), "w", encoding="utf-8") as fh:
            json.dump({"battery_mv": 3000}, fh)
    elif kind == "display_off":
        device_config.save_device_config(state_dir, display_enabled=False)
    else:
        device_config.save_device_config(
            state_dir, quiet_hours_enabled=True, quiet_hours_start="00:00",
            quiet_hours_end="23:59")
    assert poll_cycle.peek_hold(state_dir, _NOON_UTC) == kind


@pytest.mark.parametrize("kind, code", [
    ("display_off", "held_off"), ("quiet_hours", "held_quiet"),
    ("battery_empty", "held_battery")])
def test_a_registered_frame_the_poll_holds_is_refused_and_nothing_is_stored(
        rig, monkeypatch, kind, code):
    server, cookie = rig
    label = _prepare(server, cookie)
    state_dir = _claim(server)
    _hold(state_dir, kind, monkeypatch)
    before = _logical(server)
    assert _post(server, cookie, label, "start")[::2] == (409, {"error": code})
    assert _logical(server) == before
    assert _get(server, cookie, label)[2]["mode"] == "off"


def test_a_registered_frame_that_is_not_held_starts_and_a_held_one_may_still_save(
        rig, monkeypatch):
    server, cookie = rig
    label = _prepare(server, cookie)
    state_dir = _claim(server)
    assert _post(server, cookie, label, "start")[2]["mode"] == "requested"
    _hold(state_dir, "display_off", monkeypatch)
    assert _post(server, cookie, label, "save", **GOOD)[::2] == (
        200, {"margins": [40, 20, 44, 6], "mode": "off"})
    assert _post(server, cookie, label, "finish")[2] == {"mode": "off", "until": None}


def test_a_pending_frame_is_never_held(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    assert _post(server, cookie, label, "start")[2]["mode"] == "requested"


def _write_profile(server, profile, mac=MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            frame_profile.write_profile(conn, mac, profile)
    finally:
        conn.close()


def test_a_pending_photo_frame_is_refused_and_nothing_is_stored(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    _write_profile(server, "photo")
    before = _logical(server)
    assert _post(server, cookie, label, "start")[::2] == (409, {"error": "held_photo"})
    assert _logical(server) == before
    assert _get(server, cookie, label)[2]["mode"] == "off"


def test_a_registered_both_frame_is_refused_only_once_it_chose_photos(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    state_dir = _claim(server)
    _write_profile(server, "both")
    path = device_config.device_config_path(state_dir)
    with open(path, encoding="utf-8") as fh:
        stored = json.load(fh)
    stored["display_mode"] = "photo"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(stored, fh)
    assert _post(server, cookie, label, "start")[::2] == (409, {"error": "held_photo"})
    stored.pop("display_mode")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(stored, fh)
    assert _post(server, cookie, label, "start")[2]["mode"] == "requested"


# ---- finish and skip write nothing ---------------------------------------------------


def test_finish_ends_the_screen_with_no_audit_line_and_leaves_the_counts(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    _post(server, cookie, label, "save", **GOOD)
    assert len(_calibration_audit(server)) == 1
    _post(server, cookie, label, "start")
    _shown(server)
    status, _headers, answer = _post(server, cookie, label, "finish")
    assert (status, answer) == (200, {"mode": "off", "until": None})
    assert len(_calibration_audit(server)) == 1
    assert _stored(server) == M(40, 20, 44, 6)
    assert _get(server, cookie, label)[2]["mode"] == "off"


def test_finish_with_no_screen_in_progress_answers_off_and_writes_nothing(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    before = _logical(server)
    assert _post(server, cookie, label, "finish")[::2] == (200, {"mode": "off", "until": None})
    assert _logical(server) == before


def test_start_again_while_the_screen_is_up_changes_nothing(rig):
    server, cookie = rig
    label = _prepare(server, cookie)
    first = _post(server, cookie, label, "start")[2]
    _shown(server)
    assert _post(server, cookie, label, "start")[2]["mode"] == "showing"
    assert first["mode"] == "requested"


# ---- throttle, a database that is down, never cached ------------------------------------


def _database_down(monkeypatch):
    attempts = []

    def unreadable(_h, _operation):
        attempts.append(1)
        raise sqlite3.DatabaseError("database disk image is malformed " + CANARY)

    monkeypatch.setattr(console_prepare, "in_fleet", unreadable)
    return attempts


def _small_throttle(monkeypatch, session=3):
    monkeypatch.setattr(route, "THROTTLE", console_prepare.RefusalThrottle(
        session_limit=session, session_lockout_s=300, global_limit=1000, global_lockout_s=900))


def test_repeated_refusals_lock_the_session_before_the_database_is_opened(rig, monkeypatch):
    server, cookie = rig
    _small_throttle(monkeypatch)
    for _ in range(3):
        assert _get(server, cookie, UNKNOWN_LABEL)[0] == 404
    attempts = _database_down(monkeypatch)
    other = fx.admin_cookie(server.state_dir, fx.SECOND_ADMIN_EMAIL)
    assert _get(server, other, UNKNOWN_LABEL)[0] == 503
    assert len(attempts) == 1
    status, headers, answer = _get(server, cookie, UNKNOWN_LABEL)
    assert (status, answer) == (429, {"error": "throttled"})
    assert 1 <= int(headers["Retry-After"]) <= 300
    assert _post(server, cookie, UNKNOWN_LABEL, "start")[0] == 429
    assert len(attempts) == 1


def test_the_two_calibration_routes_count_apart_from_the_preparation_routes(rig, monkeypatch):
    server, cookie = rig
    _small_throttle(monkeypatch)
    for _ in range(3):
        assert _get(server, cookie, UNKNOWN_LABEL)[0] == 404
    assert _get(server, cookie, UNKNOWN_LABEL)[0] == 429
    form = {"mac": MAC, "hardware_type": SECOND, "release": TAG}
    assert fx.post(server, cookie, console_prepare.CHECK_PATH, form)[0] == 200


def test_a_good_request_is_never_counted(rig, monkeypatch):
    server, cookie = rig
    _small_throttle(monkeypatch, session=2)
    label = _prepare(server, cookie)
    for _ in range(6):
        assert _get(server, cookie, label)[0] == 200


def test_an_unreadable_database_is_the_fixed_503_with_no_detail(rig, monkeypatch):
    server, cookie = rig
    label = _prepare(server, cookie)
    _database_down(monkeypatch)
    for answer in (_get(server, cookie, label), _post(server, cookie, label, "start"),
                   _post(server, cookie, label, "save", **GOOD)):
        assert answer[::2] == (503, {"error": "unavailable"})
        assert CANARY not in json.dumps(answer[2])


def test_every_answer_is_marked_never_to_be_cached(rig, monkeypatch):
    server, cookie = rig
    label = _prepare(server, cookie)
    whole = _prepare(server, cookie, WHOLE_MAC, WHOLE)
    answers = [
        _get(server, cookie, label), _get(server, cookie, UNKNOWN_LABEL),
        _get(server, cookie, "x"), _post(server, cookie, label, "start"),
        _post(server, cookie, label, "finish"), _post(server, cookie, label, "save", **GOOD),
        _post(server, cookie, label, "save", left="999", top="0", right="0", bottom="0"),
        _post(server, cookie, whole, "start"), _post(server, cookie, label, "stop")]
    _small_throttle(monkeypatch, session=1)
    _get(server, cookie, UNKNOWN_LABEL)
    answers.append(_get(server, cookie, UNKNOWN_LABEL))
    assert [a[0] for a in answers[-1:]] == [429]
    for status, headers, _answer in answers:
        assert headers["Cache-Control"] == "no-store", status
