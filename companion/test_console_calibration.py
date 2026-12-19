# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's calibration in the Console: the one row and the one dialog on the frame's page,
saving, refusing and clearing the four hidden-pixel counts, showing and finishing the
calibration screen, over real HTTP against a real fleet.db, the audit line, and the gates
(administrator only, anti-forgery token, closed field list).
"""
import html
import json
import os
import re
import time

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import auth, device_scope, prefs
from companion_app_server import http_request
from companion_markup import parse_html
from frame_profile_support import set_frame_profile
from server import device_config, device_dirs, fleet_db, frame_calibration, frame_window, hardware, poll_cycle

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
        cookie="%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang))
    assert status == 200
    return body.decode("utf-8")


def _flash_page(server, cookie, headers, frame_id):
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    return fx.get(server, cookie + "; " + cookies[0], "/fleet?frame=%s" % frame_id)[2]


def _window_dialog(page, frame_id):
    found = parse_html(page).find_all(
        tag="dialog", attrs={"id": "dlg-frame-window-" + frame_id.replace("_", "-")})
    return found[0] if found else None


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


def test_the_route_module_reads_the_anti_forgery_field_the_dispatcher_checks():
    from companion import routes
    from companion.console import calibration
    assert calibration.CSRF_FIELD == routes.CSRF_FIELD


# --- the row ----------------------------------------------------------------


def test_a_frame_without_margins_shows_the_type_window_and_prefills_it(rig):
    server, _fleet, cookie, wall = rig
    page = _frame_page(server, cookie, wall)
    row = _row(page)
    assert row.attrs["data-frame-window"] == "type"
    assert row.attrs["data-frame-calibration"] == "off"
    text = row.text()
    assert "Calibrate the screen" in text
    assert "Not calibrated: uses its type's window" in text
    assert "Calibrate…" in text and "Recalibrate" not in text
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
    assert "Calibrated: left 40, top 20, right 44, bottom 6" in row.text()
    assert "Recalibrate…" in row.text()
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
    assert "Back to the type" in _window_dialog(page, wall).text()


def test_a_calibrated_frame_offers_recalibrate_and_its_dialog_opens_on_the_saved_values(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    page = _frame_page(server, cookie, wall)
    row = _row(page)
    assert row.attrs["data-frame-window"] == "calibrated"
    assert "Recalibrate…" in row.text() and "Change…" not in row.text()
    assert row.select_one("a[data-modal-open]").attrs["aria-label"] == (
        "Recalibrate the screen of Wall frame")
    _start(server, cookie, wall)
    active = _frame_page(server, cookie, wall)
    assert _row(active).attrs["data-frame-calibration"] == "requested"
    assert "Calibrate…" in _row(active).text() and "Recalibrate" not in _row(active).text()
    assert {name: node.attrs["value"] for name, node in _fields(active).items()} == GOOD
    assert set(_submit_actions(_window_dialog(active, wall))) == {
        "Finish", "Back to the type's window"}


def test_saving_works_while_the_rulers_are_off(rig):
    server, _fleet, cookie, wall = rig
    assert _mode(server).state == frame_calibration.MODE_OFF
    status, _headers, _ = _save(server, cookie, wall, **GOOD)
    assert status == 303 and _stored(server) == M(40, 20, 44, 6)
    assert _mode(server).state == frame_calibration.MODE_OFF


def test_a_second_save_replaces_the_first_and_audits_old_and_new(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    _save(server, cookie, wall, left="10", top="11", right="12", bottom="13")
    assert _stored(server) == M(10, 11, 12, 13)
    rows = fx.audit_rows(server.state_dir, "frame.calibration")
    assert [json.loads(r["detail"]) for r in rows] == [
        {"old": None, "new": [40, 20, 44, 6]},
        {"old": [40, 20, 44, 6], "new": [10, 11, 12, 13]}]


# --- one stage, two places --------------------------------------------------


def _stage_shape(view):
    """The stage's markup with the ids and values that belong to one place removed: every
    descendant's tag and classes, the labels and the field attributes that are not ids."""
    nodes = [(n.tag, n.attrs.get("class", "")) for n in view._descendants()]
    labels = [n.text() for n in view.select("label")]
    fields = [(n.attrs["name"], n.attrs["min"], n.attrs["max"], n.attrs["type"])
              for n in view.select('input[type="number"]')]
    return nodes, labels, fields


def test_the_prepare_step_and_the_dialog_share_the_schematic_and_the_stage(rig):
    from companion.pages import prepare_calibration_step
    server, _fleet, cookie, wall = rig
    dialog = _window_dialog(_frame_page(server, cookie, wall), wall)
    step = parse_html(prepare_calibration_step.calibration_step_html())
    in_dialog = dialog.select_one(".calibration-view")
    in_step = step.select_one(".calibration-view")
    assert (in_dialog.select_one(".calibration-schematic").text()
            == in_step.select_one(".calibration-schematic").text() == "LeftTopRightBottom")
    assert _stage_shape(in_dialog) == _stage_shape(in_step)
    assert [n.attrs["name"] for n in in_dialog.select('input[type="number"]')] == list(GOOD)
    assert in_dialog.select_one(".calibration-stage") is not None
    assert in_dialog.select_one("[data-calibration-photo]") is not None
    assert in_step.select_one("[data-calibration-photo]") is not None


# --- access -----------------------------------------------------------------


@pytest.mark.parametrize("action", ["calibration-save", "calibration-clear"])
def test_only_an_administrator_with_the_token_can_save_or_clear(rig, action):
    server, fleet, cookie, wall = rig
    path = "/fleet/frames/%s/%s" % (wall, action)
    before = _fleet_fingerprint(server)
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, path, GOOD)[0] == 404
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.add_co_manager(conn, wall, fleet.b_id, fleet.admin_id)
    finally:
        conn.close()
    co_manager = fx.user_cookie(server.state_dir, pf.USER_B_EMAIL)
    assert fx.post(server, co_manager, path, GOOD)[0] == 404
    status, headers, _ = http_request(server.url(path), "POST", data=b"")
    assert status in (302, 303) and "/" in headers["Location"]
    status, _h, _b = http_request(server.url(path), "POST", data=b"", cookie=cookie)
    assert status == 403
    wrong = ("csrf_token=wrong&" + "&".join("%s=%s" % kv for kv in GOOD.items())).encode()
    assert http_request(server.url(path), "POST", data=wrong, cookie=cookie)[0] == 403
    assert _fleet_fingerprint(server) == before


# --- refusals ---------------------------------------------------------------


def _dialog(page):
    return parse_html(page).select_one("dialog[open]")


def _error_texts(dialog):
    return {node.attrs["id"].rsplit("-", 2)[-2]: node.text() for node in dialog.select("p.field-error")}


def test_a_refused_field_comes_back_with_its_message_and_every_typed_value(rig):
    server, _fleet, cookie, wall = rig
    before = _fleet_fingerprint(server)
    status, _headers, page = _save(
        server, cookie, wall, left="201", top="abc", right="-1", bottom="1.5")
    assert status == 400
    dialog = _dialog(page)
    assert dialog is not None
    fields = {name: dialog.select_one('input[name="%s"]' % name) for name in GOOD}
    assert {name: node.attrs["value"] for name, node in fields.items()} == {
        "left": "201", "top": "abc", "right": "-1", "bottom": "1.5"}
    assert _error_texts(dialog) == {
        "left": "Left: type a whole number from 0 to 200.",
        "top": "Top: type a whole number from 0 to 200.",
        "right": "Right: type a whole number from 0 to 200.",
        "bottom": "Bottom: type a whole number from 0 to 200."}
    assert all(node.attrs.get("aria-invalid") == "true" for node in fields.values())
    assert "Show the rulers" in dialog.text()
    assert dialog.select_one(".calibration-stage") is not None
    assert _fleet_fingerprint(server) == before and _stored(server) is None


def test_only_the_refused_field_is_named(rig):
    server, _fleet, cookie, wall = rig
    status, _headers, page = _save(server, cookie, wall, **dict(GOOD, right="300"))
    assert status == 400
    dialog = _dialog(page)
    assert _error_texts(dialog) == {"right": "Right: type a whole number from 0 to 200."}
    assert dialog.select_one('input[name="left"]').attrs["value"] == "40"
    assert "aria-invalid" not in dialog.select_one('input[name="left"]').attrs


def test_a_missing_field_is_refused_by_name(rig):
    server, _fleet, cookie, wall = rig
    status, _headers, page = _save(server, cookie, wall, left="40", top="20", right="44")
    assert status == 400
    assert list(_error_texts(_dialog(page))) == ["bottom"]
    assert _stored(server) is None


@pytest.mark.parametrize("values", [
    dict(GOOD, top="200", bottom="41"),
    dict(GOOD, top="140", bottom="101"),
])
def test_a_window_under_half_the_screen_is_refused_as_a_whole(rig, values):
    server, _fleet, cookie, wall = rig
    before = _fleet_fingerprint(server)
    status, _headers, page = _save(server, cookie, wall, **values)
    assert status == 400
    dialog = _dialog(page)
    assert _error_texts(dialog) == {
        "window": "The visible window would be smaller than half the screen: "
                  "hide fewer pixels."}
    assert dialog.select_one('input[name="top"]').attrs["value"] == values["top"]
    assert _fleet_fingerprint(server) == before


def test_the_refusals_read_in_french_with_the_french_interface(rig):
    server, _fleet, cookie, wall = rig
    french = "%s; %s=fr" % (cookie, auth.UI_LANG_COOKIE_NAME)
    status, _headers, page = _save_as(server, french, wall, dict(GOOD, top="abc"))
    assert status == 400
    assert _error_texts(_dialog(page)) == {
        "top": "Haut : saisissez un nombre entier de 0 à 200."}
    status, _headers, page = _save_as(server, french, wall, dict(GOOD, top="200", bottom="41"))
    assert "plus petite que la moitié de l’écran" in _dialog(page).text()
    assert "Enregistrer" in _dialog(page).text()


def _save_as(server, cookie, frame_id, form):
    return fx.post(server, cookie, "/fleet/frames/%s/calibration-save" % frame_id, form)


def test_the_row_and_dialog_read_in_french(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    page = _frame_page(server, cookie, wall, lang="fr")
    text = _row(page).text()
    assert "Calibrer l’écran" in text
    assert "Calibré : gauche 40, haut 20, droite 44, bas 6" in text.replace("\u00a0", " ")
    assert "Recalibrer…" in text
    dialog = _window_dialog(page, wall).text().replace("\u00a0", " ")
    assert "Calibrer l’écran de « Wall frame »" in dialog
    assert "Revenir à la fenêtre du type" in dialog
    assert "Règles non affichées" in dialog and "Afficher les règles" in dialog
    assert "Enregistrer" in dialog


@pytest.mark.parametrize("action", ["calibration-save", "calibration-clear"])
@pytest.mark.parametrize("extra", [{"owner": "1"}, {"hardware_type": "x"}, {"left_": "1"}])
def test_a_field_outside_the_closed_list_refuses_the_whole_request(rig, action, extra):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    before = _fleet_fingerprint(server)
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (wall, action), dict(GOOD, **extra))
    assert status == 303
    assert "Screen window not changed" in _flash_page(server, cookie, headers, wall)
    assert _fleet_fingerprint(server) == before
    assert _stored(server) == M(40, 20, 44, 6)


def test_a_repeated_field_refuses_the_whole_request(rig):
    server, _fleet, cookie, wall = rig
    body = fx.with_csrf(cookie, GOOD) + b"&left=1"
    status, _h, _b = http_request(
        server.url("/fleet/frames/%s/calibration-save" % wall), "POST", data=body, cookie=cookie)
    assert status == 303 and _stored(server) is None


# --- back to the type's window ----------------------------------------------


def test_back_to_the_type_window_removes_the_margins_and_audits_old_and_new(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    status, headers, _ = _clear(server, cookie, wall, **GOOD)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s" % wall
    flashed = _flash_page(server, cookie, headers, wall)
    assert "Wall frame uses the window of its type again." in flashed
    assert _stored(server) is None
    rows = fx.audit_rows(server.state_dir, "frame.calibration")
    assert [json.loads(r["detail"]) for r in rows] == [
        {"old": None, "new": [40, 20, 44, 6]}, {"old": [40, 20, 44, 6], "new": None}]
    row = _row(flashed)
    assert row.attrs["data-frame-window"] == "type"
    assert "Not calibrated" in row.text()


def test_back_to_the_type_window_on_an_uncalibrated_frame_writes_nothing(rig):
    server, _fleet, cookie, wall = rig
    before = _fleet_fingerprint(server)
    status, _headers, _ = _clear(server, cookie, wall)
    assert status == 303 and _fleet_fingerprint(server) == before


# --- the 13.3 inch type -----------------------------------------------------


def test_the_portrait_type_shows_why_and_offers_nothing(rig):
    server, fleet, cookie, _wall = rig
    page = _frame_page(server, cookie, fleet.a1)
    row = _row(page)
    assert row.attrs["data-frame-window"] == "whole"
    assert ("This frame type draws on the whole screen: there is no window to calibrate."
            in row.text())
    assert "Calibrate…" not in row.text() and "Recalibrate…" not in row.text()
    assert "data-frame-calibration" not in row.attrs
    assert row.select("a[data-modal-open]") == []
    assert _window_dialog(page, fleet.a1) is None


@pytest.mark.parametrize("action", ["calibration-save", "calibration-clear"])
def test_the_portrait_type_is_refused_and_nothing_is_written(rig, action):
    server, fleet, cookie, _wall = rig
    before = _fleet_fingerprint(server)
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (fleet.a1, action), GOOD)
    assert status == 303
    assert "Nothing to calibrate" in _flash_page(server, cookie, headers, fleet.a1)
    assert _fleet_fingerprint(server) == before


@pytest.mark.parametrize("action", ["calibration-save", "calibration-clear"])
@pytest.mark.parametrize("frame_id", ["d_ffffffff", "p_00000001", "x", ".."])
def test_an_unknown_or_malformed_frame_leads_to_the_not_found_flash(rig, action, frame_id):
    server, _fleet, cookie, _wall = rig
    before = _fleet_fingerprint(server)
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (frame_id, action), GOOD)
    assert status in (303, 404)
    if status == 303:
        assert "Frame not found" in fx.get(
            server, cookie + "; " + headers["Set-Cookie"].split(";")[0], "/fleet")[2]
    assert _fleet_fingerprint(server) == before


# --- the audit page ---------------------------------------------------------


def test_a_save_and_a_clear_show_on_the_audit_page_with_their_values(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    _clear(server, cookie, wall)
    page = fx.get(server, cookie, "/audit?category=frames")[2]
    rows = [row for row in re.findall(r'<li class="audit-event">.*?</li>', page, re.S)
            if "Frame calibration" in row]
    assert len(rows) == 2 and "Other action" not in page
    items = [[(html.unescape(label), html.unescape(value)) for label, value in re.findall(
        r'audit-event__item--margins"><dt>([^<]*)</dt><dd>([^<]*)</dd>', row)] for row in rows]
    assert items == [
        [("Before", "Left 40, top 20, right 44, bottom 6"), ("After", "Type's window")],
        [("Before", "Type's window"), ("After", "Left 40, top 20, right 44, bottom 6")]]
    assert "Wall frame" in rows[0]


# --- the calibration screen: show and finish --------------------------------


def _start(server, cookie, frame_id, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/calibration-start" % frame_id, form)


def _finish(server, cookie, frame_id, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/calibration-finish" % frame_id, form)


def _mode(server, mac=WALL_MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.calibration_mode(conn, mac, int(time.time()))
    finally:
        conn.close()


def _mark_shown(server, mac=WALL_MAC):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.mark_shown(conn, mac, int(time.time()))
    finally:
        conn.close()


def _banner(page, frame_id):
    return _window_dialog(page, frame_id).select_one(".calibration-banner")


def _submit_actions(dialog):
    """{label: formaction} of the dialog's submit buttons that post somewhere else."""
    return {button.text(): button.attrs["formaction"]
            for button in dialog.select("button[formaction]")}


def test_a_frame_whose_rulers_are_off_says_so_and_still_has_every_field(rig):
    server, _fleet, cookie, wall = rig
    page = _frame_page(server, cookie, wall)
    row = _row(page)
    assert row.attrs["data-frame-calibration"] == "off"
    assert "Finish" not in row.text()
    dialog = _window_dialog(page, wall)
    assert "Calibrate the screen of “Wall frame”" in dialog.text()
    banner = _banner(page, wall).text()
    assert "Rulers not shown." in banner
    assert "end by themselves after 30 min" in banner
    assert "Show the rulers" in banner and "Finish" not in banner
    assert set(_fields(page)) == set(GOOD) and all(_fields(page).values())
    assert dialog.select_one("[data-calibration-photo]") is not None
    assert dialog.select_one(".calibration-stage .calibration-schematic") is not None
    assert dialog.select_one("form").attrs["action"] == "/fleet/frames/%s/calibration-save" % wall
    assert _submit_actions(dialog) == {
        "Show the rulers": "/fleet/frames/%s/calibration-start" % wall}
    show = next(b for b in dialog.select("button[formaction]") if b.text() == "Show the rulers")
    assert "formnovalidate" in show.attrs
    assert dialog.select_one('input[name="csrf_token"]') is not None


def test_show_asks_for_the_screen_and_the_row_and_dialog_say_so(rig):
    server, _fleet, cookie, wall = rig
    status, headers, _ = _start(server, cookie, wall)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s#dlg-frame-window-%s" % (wall, wall.replace("_", "-"))
    flashed = _flash_page(server, cookie, headers, wall)
    assert "Calibration screen asked for" in flashed
    assert "Wall frame shows the calibration screen at its next wake." in flashed
    assert _mode(server).state == frame_calibration.MODE_REQUESTED
    row = _row(flashed)
    assert row.attrs["data-frame-calibration"] == "requested"
    assert "Rulers asked for: the frame shows them at its next wake." in row.text()
    assert "Calibrate…" in row.text()
    banner = _banner(flashed, wall)
    assert "Rulers asked for: the frame shows them at its next wake." in banner.text()
    assert banner.select_one(".calibration-status[data-waiting]") is not None
    assert _submit_actions(_window_dialog(flashed, wall)) == {
        "Finish": "/fleet/frames/%s/calibration-finish" % wall}
    assert set(_fields(flashed)) == set(GOOD)


def test_a_save_ends_the_rulers_and_a_refused_save_keeps_them(rig):
    server, _fleet, cookie, wall = rig
    _start(server, cookie, wall)
    _save(server, cookie, wall, left="999", top="20", right="44", bottom="6")
    assert _mode(server).state == frame_calibration.MODE_REQUESTED
    _save(server, cookie, wall, **GOOD)
    assert _stored(server) == M(40, 20, 44, 6)
    assert _mode(server).state == frame_calibration.MODE_OFF


def test_a_frame_that_fetched_the_screen_shows_the_time_left(rig):
    server, _fleet, cookie, wall = rig
    _start(server, cookie, wall)
    assert _mark_shown(server)
    page = _frame_page(server, cookie, wall)
    row = _row(page)
    assert row.attrs["data-frame-calibration"] == "showing"
    assert any(f"Rulers on the frame, ends in {n}m." in row.text() for n in (29, 30))
    assert "Finish" in _banner(page, wall).text()
    assert "Show the rulers" not in _window_dialog(page, wall).text()
    french = _frame_page(server, cookie, wall, lang="fr")
    assert "Règles sur le cadre, fin dans" in _row(french).text()
    assert "Terminer" in _banner(french, wall).text()


def test_finish_ends_the_record_and_leaves_the_margins_and_the_audit_alone(rig):
    server, _fleet, cookie, wall = rig
    _save(server, cookie, wall, **GOOD)
    audited = len(fx.audit_rows(server.state_dir, "frame.calibration"))
    total = _fleet_fingerprint(server)[1]
    _start(server, cookie, wall)
    _mark_shown(server)
    status, headers, _ = _finish(server, cookie, wall)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s#dlg-frame-window-%s" % (wall, wall.replace("_", "-"))
    flashed = _flash_page(server, cookie, headers, wall)
    assert "Wall frame goes back to its normal screen within a minute." in flashed
    assert _mode(server).state == frame_calibration.MODE_OFF
    assert _row(flashed).attrs["data-frame-calibration"] == "off"
    assert _stored(server) == M(40, 20, 44, 6)
    assert len(fx.audit_rows(server.state_dir, "frame.calibration")) == audited
    assert _fleet_fingerprint(server)[1] == total


@pytest.mark.parametrize("action", ["calibration-start", "calibration-finish"])
def test_only_an_administrator_with_the_token_can_show_or_finish(rig, action):
    server, fleet, cookie, wall = rig
    path = "/fleet/frames/%s/%s" % (wall, action)
    before = _fleet_fingerprint(server)
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, path, {})[0] == 404
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.add_co_manager(conn, wall, fleet.b_id, fleet.admin_id)
    finally:
        conn.close()
    co_manager = fx.user_cookie(server.state_dir, pf.USER_B_EMAIL)
    assert fx.post(server, co_manager, path, {})[0] == 404
    status, headers, _ = http_request(server.url(path), "POST", data=b"")
    assert status in (302, 303) and "/" in headers["Location"]
    assert http_request(server.url(path), "POST", data=b"", cookie=cookie)[0] == 403
    assert http_request(
        server.url(path), "POST", data=b"csrf_token=wrong", cookie=cookie)[0] == 403
    assert _fleet_fingerprint(server) == before


@pytest.mark.parametrize("action", ["calibration-start", "calibration-finish"])
def test_a_field_outside_the_list_on_the_start_or_finish_request_refuses_it(rig, action):
    server, _fleet, cookie, wall = rig
    _start(server, cookie, wall)
    before = _fleet_fingerprint(server)
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (wall, action), {"owner": "1"})
    assert status == 303
    assert "Screen window not changed" in _flash_page(server, cookie, headers, wall)
    assert _fleet_fingerprint(server) == before


@pytest.mark.parametrize("action", ["calibration-start", "calibration-finish"])
def test_the_numbers_the_dialog_posts_with_show_or_finish_are_ignored_not_saved(rig, action):
    server, _fleet, cookie, wall = rig
    _start(server, cookie, wall)
    audited = len(fx.audit_rows(server.state_dir, "frame.calibration"))
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (wall, action), dict(GOOD, left="abc"))
    assert status == 303
    assert "Screen window not changed" not in _flash_page(server, cookie, headers, wall)
    assert _stored(server) is None
    assert len(fx.audit_rows(server.state_dir, "frame.calibration")) == audited


# --- a frame the poll holds, the portrait type, an unknown frame ------------

_NOON_UTC = 1_790_510_400.0
HOLD_SENTENCES = {
    "display_off": (
        "The frame is switched off: switch it on to show the calibration screen.",
        "Le cadre est éteint\u00a0: allumez-le pour afficher l’écran de calibrage."),
    "quiet_hours": (
        "The frame is in quiet hours: try again after them.",
        "Le cadre est en heures calmes\u00a0: réessayez après."),
    "battery_empty": (
        "The frame's battery is empty: charge it first.",
        "La batterie du cadre est vide\u00a0: rechargez-la d’abord."),
}


def _hold(server, frame_id, kind, monkeypatch):
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    state_dir = device_dirs.resolve_state_dir(server.state_dir, "devices/" + frame_id)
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


@pytest.mark.parametrize("kind", sorted(HOLD_SENTENCES))
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_held_frame_is_refused_with_the_reason_and_nothing_is_stored(
        rig, monkeypatch, kind, lang):
    server, _fleet, cookie, wall = rig
    _hold(server, wall, kind, monkeypatch)
    before = _fleet_fingerprint(server)
    french = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    status, headers, _ = _start(server, french, wall)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s#dlg-frame-window-%s" % (wall, wall.replace("_", "-"))
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    page = fx.get(server, french + "; " + cookies[0], "/fleet?frame=%s" % wall)[2]
    assert html.unescape(HOLD_SENTENCES[kind][lang == "fr"]) in html.unescape(page)
    assert _mode(server).state == frame_calibration.MODE_OFF
    assert _fleet_fingerprint(server) == before


def test_a_frame_that_is_not_held_is_asked_for_the_screen(rig, monkeypatch):
    server, _fleet, cookie, wall = rig
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    assert _start(server, cookie, wall)[0] == 303
    assert _mode(server).state == frame_calibration.MODE_REQUESTED


def test_the_portrait_type_has_no_calibration_control_and_is_refused(rig):
    server, fleet, cookie, _wall = rig
    page = _frame_page(server, cookie, fleet.a1)
    assert _window_dialog(page, fleet.a1) is None
    assert "data-frame-calibration" not in page
    before = _fleet_fingerprint(server)
    for action in (_start, _finish):
        status, headers, _ = action(server, cookie, fleet.a1)
        assert status == 303
        assert "Nothing to calibrate" in _flash_page(server, cookie, headers, fleet.a1)
    assert _fleet_fingerprint(server) == before


@pytest.mark.parametrize("action", ["calibration-start", "calibration-finish"])
@pytest.mark.parametrize("frame_id", ["d_ffffffff", "p_00000001", "x", ".."])
def test_an_unknown_or_malformed_frame_is_not_asked_for_the_screen(rig, action, frame_id):
    server, _fleet, cookie, _wall = rig
    before = _fleet_fingerprint(server)
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/%s" % (frame_id, action), {})
    assert status in (303, 404)
    if status == 303:
        assert "Frame not found" in fx.get(
            server, cookie + "; " + headers["Set-Cookie"].split(";")[0], "/fleet")[2]
    assert _fleet_fingerprint(server) == before


# --- no sample picture in the dialog -------------------------------------------


def test_the_dialog_carries_no_sample_picture(rig):
    server, _fleet, cookie, wall = rig
    dialog = _window_dialog(_frame_page(server, cookie, wall), wall)
    assert dialog.select("img") == []
    assert "A sample screen" not in dialog.text()


# --- a frame that shows photos ---------------------------------------------------


PHOTO_REFUSAL = (
    "This frame shows photos: its screen cannot be calibrated for now.",
    "Ce cadre affiche des photos\u00a0: son écran ne peut pas être calibré pour l’instant.")


def _write_profile(server, frame_id, profile):
    set_frame_profile(server.state_dir, frame_id, profile)


def _choose_photos(server, frame_id):
    state_dir = device_dirs.resolve_state_dir(server.state_dir, "devices/" + frame_id)
    path = device_config.device_config_path(state_dir)
    with open(path, encoding="utf-8") as fh:
        stored = json.load(fh)
    stored["display_mode"] = "photo"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(stored, fh)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_photo_frame_is_refused_the_screen_and_nothing_is_stored(rig, monkeypatch, lang):
    server, _fleet, cookie, wall = rig
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    _write_profile(server, wall, "photo")
    before = _fleet_fingerprint(server)
    with_lang = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    status, headers, _ = _start(server, with_lang, wall)
    assert status == 303
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    page = fx.get(server, with_lang + "; " + cookies[0], "/fleet?frame=%s" % wall)[2]
    assert PHOTO_REFUSAL[lang == "fr"] in html.unescape(page)
    assert _mode(server).state == frame_calibration.MODE_OFF
    assert _fleet_fingerprint(server) == before


def test_a_both_frame_that_chose_photos_is_refused_the_screen(rig, monkeypatch):
    server, _fleet, cookie, wall = rig
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    _write_profile(server, wall, "both")
    _choose_photos(server, wall)
    status, headers, _ = _start(server, cookie, wall)
    assert status == 303
    assert PHOTO_REFUSAL[0] in html.unescape(_flash_page(server, cookie, headers, wall))
    assert _mode(server).state == frame_calibration.MODE_OFF


@pytest.mark.parametrize("profile", ["both", "plane"])
def test_a_both_or_plane_frame_drawing_planes_is_asked_for_the_screen(rig, monkeypatch, profile):
    server, _fleet, cookie, wall = rig
    monkeypatch.setattr(poll_cycle, "now_s", lambda: _NOON_UTC)
    _write_profile(server, wall, profile)
    assert _start(server, cookie, wall)[0] == 303
    assert _mode(server).state == frame_calibration.MODE_REQUESTED
