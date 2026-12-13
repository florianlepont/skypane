# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's screen window in the Console: the row and dialog on the frame's page, saving,
refusing and clearing the four hidden-pixel counts over real HTTP against a real fleet.db,
the audit line, and the gates (administrator only, anti-forgery token, closed field list).
"""
import json
import time

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import device_scope, prefs
from companion_app_server import http_request
from companion_markup import parse_html
from server import device_dirs, fleet_db, frame_calibration, frame_window, hardware

SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}
WALL_MAC = "aa:bb:cc:00:00:11"
SECRET = "e" * 64
M = frame_window.Margins
GOOD = {"left": "40", "top": "20", "right": "44", "bottom": "6"}


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    """The provisioned fleet plus one 7.3 inch frame ("Wall frame") that takes a window.
    Yields (server, fleet, admin cookie, wall frame id)."""
    server = app_server_in_process
    fleet = pf.provision_fleet(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        wall = fleet_db.add_device(
            conn, WALL_MAC, SECRET, hardware.EVALUATION_KEY, fleet.admin_id,
            name="Wall frame", state_path="auto", environ=SECOND_ON)
    finally:
        conn.close()
    device_dirs.provision_device_dir(server.state_dir, wall, 800, 480)
    return server, fleet, fx.admin_cookie(server.state_dir), wall


def _save(server, cookie, frame_id, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/calibration-save" % frame_id, form)


def _clear(server, cookie, frame_id, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/calibration-clear" % frame_id, form)


def _frame_page(server, cookie, frame_id, lang="en"):
    status, _headers, body = http_request(
        server.url("/fleet?frame=%s" % frame_id),
        cookie="%s; sp_lang=%s" % (cookie, lang) if lang != "en" else cookie)
    assert status == 200
    return body.decode("utf-8")


def _flash_page(server, cookie, headers, frame_id):
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    return fx.get(server, cookie + "; " + cookies[0], "/fleet?frame=%s" % frame_id)[2]


def _row(page):
    return parse_html(page).select_one("li[data-frame-window]")


def _fields(page):
    doc = parse_html(page)
    return {name: doc.select_one('dialog input[name="%s"]' % name)
            for name in ("left", "top", "right", "bottom")}


def _stored(server, mac=WALL_MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.margins_for(conn, mac)
    finally:
        conn.close()


def _fleet_fingerprint(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        return (
            [tuple(r) for r in conn.execute("SELECT key, value FROM meta ORDER BY key")],
            conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0])
    finally:
        conn.close()


# --- the row ----------------------------------------------------------------


def test_a_frame_without_margins_shows_the_type_window_and_prefills_it(rig):
    server, _fleet, cookie, wall = rig
    page = _frame_page(server, cookie, wall)
    row = _row(page)
    assert row.attrs["data-frame-window"] == "type"
    text = row.text()
    assert "Screen window" in text
    assert "Not calibrated: uses the visible window of its frame type." in text
    assert "Change…" in text
    fields = _fields(page)
    assert {name: node.attrs["value"] for name, node in fields.items()} == {
        "left": "48", "top": "30", "right": "50", "bottom": "2"}
    assert "Back to the type" not in page


# --- saving -----------------------------------------------------------------


def test_saving_valid_numbers_stores_them_audits_them_and_the_poll_reads_them(rig):
    server, _fleet, cookie, wall = rig
    status, headers, _ = _save(server, cookie, wall, **GOOD)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s" % wall
    flashed = _flash_page(server, cookie, headers, wall)
    assert "Screen window of Wall frame saved" in flashed
    assert _stored(server) == M(40, 20, 44, 6)
    rows = fx.audit_rows(server.state_dir, "frame.calibration")
    assert len(rows) == 1 and rows[0]["outcome"] == "ok"
    assert json.loads(rows[0]["detail"]) == {"old": None, "new": [40, 20, 44, 6]}
    assert rows[0]["target_id"] == wall
    row = _row(flashed)
    assert row.attrs["data-frame-window"] == "calibrated"
    assert ("Calibrated: hidden pixels left 40, top 20, right 44, bottom 6."
            in row.text())
    loaded = {d.id: d for d in device_scope.load_devices(server.state_dir)}
    assert loaded[wall].margins == M(40, 20, 44, 6)
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        windows = frame_calibration.fleet_windows(conn, int(time.time()))
    finally:
        conn.close()
    assert windows[WALL_MAC].margins == M(40, 20, 44, 6)


def test_the_dialog_is_prefilled_with_the_saved_numbers_and_offers_the_way_back(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    page = _frame_page(server, cookie, wall)
    assert {name: node.attrs["value"] for name, node in _fields(page).items()} == GOOD
    assert "Back to the type's window" in page or "Back to the type&#x27;s window" in page \
        or "Back to the type’s window" in page


def test_a_second_save_replaces_the_first_and_audits_old_and_new(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    _save(server, cookie, wall, left="10", top="11", right="12", bottom="13")
    assert _stored(server) == M(10, 11, 12, 13)
    rows = fx.audit_rows(server.state_dir, "frame.calibration")
    assert [json.loads(r["detail"]) for r in rows] == [
        {"old": None, "new": [40, 20, 44, 6]},
        {"old": [40, 20, 44, 6], "new": [10, 11, 12, 13]}]


# --- access -----------------------------------------------------------------


@pytest.mark.parametrize("action", ["calibration-save", "calibration-clear"])
def test_only_an_administrator_with_the_token_can_save_or_clear(rig, action):
    server, fleet, cookie, wall = rig
    path = "/fleet/frames/%s/%s" % (wall, action)
    before = _fleet_fingerprint(server)
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, path, GOOD)[0] == 404
    status, headers, _ = http_request(server.url(path), "POST", data=b"")
    assert status in (302, 303) and "/" in headers["Location"]
    status, _h, _b = http_request(server.url(path), "POST", data=b"", cookie=cookie)
    assert status == 403
    wrong = ("csrf_token=wrong&" + "&".join("%s=%s" % kv for kv in GOOD.items())).encode()
    assert http_request(server.url(path), "POST", data=wrong, cookie=cookie)[0] == 403
    assert _fleet_fingerprint(server) == before
