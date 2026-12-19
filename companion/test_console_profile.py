# SPDX-License-Identifier: AGPL-3.0-only
"""Changing a frame's profile from the Console over real HTTP against a real
fleet.db: the stored value, the toast, the one audit row, the refusals
(unknown value, extra or repeated field, unknown, malformed or retired frame,
a frame showing the calibration screen), the gates, a pending frame, and the
profile each Fleet row carries."""
import hashlib
import html
import json
import os
import time

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import auth, prefs
from companion.console import pairing as console_pairing
from companion_app_server import http_request, with_csrf
from frame_profile_support import set_frame_profile
from server import (
    device_config, device_dirs, fleet_db, frame_calibration, frame_profile, hardware,
    history_db)

SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}
WALL_MAC = "aa:bb:cc:00:00:11"
SECRET = "e" * 64


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    """The provisioned fleet plus a 7.3 inch frame ("Wall frame") that takes a
    window, so its calibration screen can be asked for. Yields (server, fleet,
    admin cookie, wall frame id)."""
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


def _post(server, cookie, frame_id, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/profile" % frame_id, form)


def _mac(server, frame_id):
    conn = fleet_db.connect(server.state_dir)
    try:
        row = fleet_db.get_device(conn, frame_id) or fleet_db.get_pending(conn, frame_id)
        return str(row["mac"])
    finally:
        conn.close()


def _stored(server, frame_id):
    """The raw stored profile row of the frame, or None."""
    conn = fleet_db.connect(server.state_dir)
    try:
        return fleet_db.meta_get(
            conn, frame_profile.PROFILE_META_PREFIX + _mac(server, frame_id))
    finally:
        conn.close()


def _profile_rows(server):
    return fx.audit_rows(server.state_dir, frame_profile.ACTION_PROFILE)


def _flash_cookie(headers):
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    return cookies[0] if cookies else None


def _flashed_page(server, cookie, headers, frame_id, lang="en"):
    flash = _flash_cookie(headers)
    assert flash is not None
    full = "%s; %s=%s; %s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang, flash)
    return html.unescape(fx.get(server, full, "/fleet?frame=%s" % frame_id)[2])


def _frame_dir(server, frame_id):
    return device_dirs.resolve_state_dir(server.state_dir, "devices/" + frame_id)


def _digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _start_calibration(server, frame_id, now=None):
    conn = fleet_db.connect(server.state_dir)
    try:
        assert frame_calibration.start_calibration(
            conn, _mac(server, frame_id), int(time.time()) if now is None else now)
    finally:
        conn.close()


def _finish_calibration(server, frame_id):
    conn = fleet_db.connect(server.state_dir)
    try:
        frame_calibration.finish_calibration(conn, _mac(server, frame_id))
    finally:
        conn.close()


# --- a change on a live frame -----------------------------------------------


def test_an_administrator_switches_a_live_frame_to_photo(rig):
    server, fleet, cookie, _wall = rig
    status, headers, _ = _post(server, cookie, fleet.live, profile="photo")
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s&tab=settings" % fleet.live
    assert _stored(server, fleet.live) == "photo"
    rows = _profile_rows(server)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "ok" and rows[0]["target_type"] == "device"
    assert rows[0]["target_id"] == fleet.live
    assert json.loads(rows[0]["detail"]) == {"old": None, "new": "photo"}
    page = _flashed_page(server, cookie, headers, fleet.live)
    assert "Profile changed" in page
    assert "Live frame now uses the Photo profile." in page


def test_the_toast_reads_in_french(rig):
    server, fleet, cookie, _wall = rig
    french = "%s; %s=fr" % (cookie, auth.UI_LANG_COOKIE_NAME)
    _status, headers, _ = _post(server, french, fleet.live, profile="both")
    page = _flashed_page(server, cookie, headers, fleet.live, lang="fr")
    assert "Profil modifié" in page
    assert "Live frame utilise maintenant le profil Les deux." in page


@pytest.mark.parametrize("stored", [None, "photo", "both"])
def test_posting_the_stored_value_writes_nothing_and_shows_no_toast(rig, stored):
    server, fleet, cookie, _wall = rig
    if stored is not None:
        set_frame_profile(server.state_dir, fleet.live, stored)
    status, headers, _ = _post(server, cookie, fleet.live, profile=stored or "plane")
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s&tab=settings" % fleet.live
    assert _flash_cookie(headers) is None
    assert _stored(server, fleet.live) == stored
    assert _profile_rows(server) == []


def test_each_effective_change_writes_one_audit_row_with_old_and_new(rig):
    server, fleet, cookie, _wall = rig
    for value in ("photo", "both", "plane"):
        assert _post(server, cookie, fleet.live, profile=value)[0] == 303
    details = [json.loads(row["detail"]) for row in _profile_rows(server)]
    assert details == [
        {"old": None, "new": "photo"}, {"old": "photo", "new": "both"},
        {"old": "both", "new": "plane"}]


def test_profile_change_keeps_settings(rig):
    server, fleet, cookie, _wall = rig
    frame_dir = _frame_dir(server, fleet.live)
    device_config.save_device_config(frame_dir, theme="band_blue", tracked_runway="06-24")
    fx.make_live_online(server.state_dir, "2026-12-19T10:00:00+00:00", fleet.live)
    config_path = device_config.device_config_path(frame_dir)
    history_path = os.path.join(frame_dir, history_db.HISTORY_DB_FILENAME)
    before = (_digest(config_path), _digest(history_path))
    for value in ("photo", "plane"):
        assert _post(server, cookie, fleet.live, profile=value)[0] == 303
    assert (_digest(config_path), _digest(history_path)) == before
    assert _stored(server, fleet.live) == "plane"
    assert len(_profile_rows(server)) == 2


# --- refusals -----------------------------------------------------------------


def _assert_failed(server, headers, frame_id, before):
    assert headers["Location"] == "/fleet"
    page = _flashed_page(server, fx.admin_cookie(server.state_dir), headers, frame_id)
    assert "Action failed" in page
    assert _stored(server, frame_id) == before
    rows = _profile_rows(server)
    assert [row["outcome"] for row in rows] == ["failed"]


@pytest.mark.parametrize("form", [
    {"profile": "x"}, {"profile": ""}, {}, {"profile": "photo", "extra": "1"},
    {"profile": "PHOTO"}])
def test_a_request_outside_the_closed_field_list_fails_and_stores_nothing(rig, form):
    server, fleet, cookie, _wall = rig
    status, headers, _ = _post(server, cookie, fleet.live, **form)
    assert status == 303
    _assert_failed(server, headers, fleet.live, None)


def test_a_repeated_profile_field_fails_and_stores_nothing(rig):
    server, fleet, cookie, _wall = rig
    body = with_csrf(cookie, {"profile": "photo"}) + b"&profile=both"
    status, headers, _ = http_request(
        server.url("/fleet/frames/%s/profile" % fleet.live), "POST", data=body,
        cookie=cookie)
    assert status == 303
    _assert_failed(server, headers, fleet.live, None)


@pytest.mark.parametrize("frame_id", ["d_ffffffff", "p_ffffffff", "x_1", "d_", "D_00000000"])
def test_an_unknown_or_malformed_frame_is_not_found(rig, frame_id):
    server, _fleet, cookie, _wall = rig
    status, headers, _ = _post(server, cookie, frame_id, profile="photo")
    assert status == 303 and headers["Location"] == "/fleet"
    page = html.unescape(fx.get(server, cookie + "; " + _flash_cookie(headers), "/fleet")[2])
    assert "Frame not found" in page
    assert _profile_rows(server) == []


def test_a_retired_frame_is_not_found_and_nothing_is_written(rig):
    server, fleet, cookie, _wall = rig
    status, headers, _ = _post(server, cookie, fleet.retired, profile="photo")
    assert status == 303 and headers["Location"] == "/fleet"
    page = html.unescape(fx.get(server, cookie + "; " + _flash_cookie(headers), "/fleet")[2])
    assert "Frame not found" in page
    assert _stored(server, fleet.retired) is None
    assert _profile_rows(server) == []


def test_only_an_administrator_with_the_token_can_change_a_profile(rig):
    server, fleet, cookie, wall = rig
    path = "/fleet/frames/%s/profile" % wall
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, "/fleet/frames/%s/profile" % fleet.a1,
                   {"profile": "photo"})[0] == 404
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.add_co_manager(conn, wall, fleet.b_id, fleet.admin_id)
    finally:
        conn.close()
    co_manager = fx.user_cookie(server.state_dir, pf.USER_B_EMAIL)
    assert fx.post(server, co_manager, path, {"profile": "photo"})[0] == 404
    status, headers, _ = http_request(server.url(path), "POST", data=b"profile=photo")
    assert status in (302, 303) and "/" in headers["Location"]
    assert http_request(server.url(path), "POST", data=b"profile=photo", cookie=cookie)[0] == 403
    assert http_request(
        server.url(path), "POST", data=b"csrf_token=wrong&profile=photo", cookie=cookie)[0] == 403
    assert _stored(server, wall) is None and _stored(server, fleet.a1) is None
    assert _profile_rows(server) == []


# --- a pending frame ------------------------------------------------------------


def test_pending_frame_profile_change(rig):
    server, fleet, cookie, _wall = rig
    status, headers, _ = _post(server, cookie, fleet.pending, profile="photo")
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s" % fleet.pending
    assert _stored(server, fleet.pending) == "photo"
    rows = _profile_rows(server)
    assert len(rows) == 1
    assert rows[0]["target_type"] == "pending" and rows[0]["target_id"] == fleet.pending
    page = _flashed_page(server, cookie, headers, fleet.pending)
    assert "Profile changed" in page
    assert "%s now uses the Photo profile." % _mac(server, fleet.pending) in page


# --- the calibration guard --------------------------------------------------------


def test_photo_refused_while_calibrating(rig):
    server, _fleet, cookie, wall = rig
    _start_calibration(server, wall)
    status, headers, _ = _post(server, cookie, wall, profile="photo")
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s&tab=settings" % wall
    page = _flashed_page(server, cookie, headers, wall)
    assert "Profile not changed" in page
    assert "Finish the calibration screen first, then change the profile." in page
    assert _stored(server, wall) is None
    assert _profile_rows(server) == []


def test_the_calibration_refusal_reads_in_french(rig):
    server, _fleet, cookie, wall = rig
    _start_calibration(server, wall)
    french = "%s; %s=fr" % (cookie, auth.UI_LANG_COOKIE_NAME)
    _status, headers, _ = _post(server, french, wall, profile="photo")
    page = _flashed_page(server, cookie, headers, wall, lang="fr")
    assert "Profil inchangé" in page
    assert "Terminez d’abord l’écran de calibrage, puis changez de profil." in page


def _choose_photo_mode(server, frame_id):
    """Write display_mode photo into the frame's configuration, as a Both
    frame's owner choosing photos will."""
    path = device_config.device_config_path(_frame_dir(server, frame_id))
    with open(path, encoding="utf-8") as fh:
        stored = json.load(fh)
    stored["display_mode"] = "photo"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(stored, fh)


def test_both_is_refused_while_calibrating_when_the_frame_chose_photos(rig):
    server, _fleet, cookie, wall = rig
    _choose_photo_mode(server, wall)
    _start_calibration(server, wall)
    _status, headers, _ = _post(server, cookie, wall, profile="both")
    assert "Profile not changed" in _flashed_page(server, cookie, headers, wall)
    assert _stored(server, wall) is None


def test_both_and_plane_are_allowed_while_calibrating_a_plane_screen(rig):
    server, _fleet, cookie, wall = rig
    _start_calibration(server, wall)
    assert _post(server, cookie, wall, profile="both")[0] == 303
    assert _stored(server, wall) == "both"
    set_frame_profile(server.state_dir, wall, "photo")
    _status, headers, _ = _post(server, cookie, wall, profile="plane")
    assert "Profile changed" in _flashed_page(server, cookie, headers, wall)
    assert _stored(server, wall) == "plane"


def test_photo_is_allowed_once_the_calibration_screen_ends(rig):
    server, _fleet, cookie, wall = rig
    _start_calibration(server, wall)
    _finish_calibration(server, wall)
    assert _post(server, cookie, wall, profile="photo")[0] == 303
    assert _stored(server, wall) == "photo"
    set_frame_profile(server.state_dir, wall, "plane")
    long_ago = int(time.time()) - 10 * frame_calibration.CALIBRATION_LIMIT_S
    _start_calibration(server, wall, now=long_ago)
    assert _post(server, cookie, wall, profile="photo")[0] == 303
    assert _stored(server, wall) == "photo"


# --- the profile on every Fleet row -----------------------------------------------


def test_every_live_and_pending_row_carries_its_profile(rig):
    server, fleet, _cookie, wall = rig
    set_frame_profile(server.state_dir, fleet.live, "photo")
    set_frame_profile(server.state_dir, fleet.pending, "both")
    rows = {row.frame_id: row for row in console_pairing.build_view(server.state_dir).rows}
    assert rows[fleet.live].frame_profile == "photo"
    assert rows[fleet.pending].frame_profile == "both"
    assert rows[wall].frame_profile == "plane"
    assert rows[fleet.a1].frame_profile == "plane"
    assert rows[fleet.retired].frame_profile == "plane"
