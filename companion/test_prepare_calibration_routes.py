# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration routes of the preparation page over a real in-process companion and a
real fleet.db: what a label id answers about the frame's screen window and calibration
screen, starting and ending the screen, saving the four counts with one audit line, and
that no answer carries the frame's address, its secret or its pending id."""
import json
import time
import urllib.parse

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import prefs
from companion.console import prepare as console_prepare
from companion.console import prepare_calibration as route
from companion_app_server import http_request, with_csrf
from server import fleet_db, frame_calibration, frame_window, hardware

SECOND = hardware.EVALUATION_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
MAC = "02:00:00:00:00:07"
SECRET_HASH = "cd" * 32
UNKNOWN_LABEL = "00000000-0000-4000-8000-000000000000"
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
    return server, fx.admin_cookie(server.state_dir)


def _prepare(server, cookie, mac=MAC, hardware_type=SECOND):
    """Commit a frame through the real preparation route; returns its label id."""
    form = {"mac": mac, "hardware_type": hardware_type, "release": TAG,
            "secret_sha256": SECRET_HASH}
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

