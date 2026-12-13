# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Screen window row and its dialog on a frame's Console page: an
administrator types the four hidden-pixel counts and saves, and a refused save reopens the dialog
with what was typed and each message by its field."""
import pytest

import fleet_console_support as fx
from companion.browser.test_browser_console_helpers import ConsoleRig, console_page, seed_console
from console_release_support import SECOND_HARDWARE_ENV
from server import device_dirs, fleet_db, frame_calibration, frame_window, hardware

pytestmark = pytest.mark.browser

WIDE = {"width": 1440, "height": 900}
WALL_MAC = "aa:bb:cc:00:00:21"
SIDES = frame_window.Margins._fields
TYPED = {"left": "40", "top": "20", "right": "44", "bottom": "6"}
REFUSED = {"left": "40", "top": "200", "right": "44", "bottom": "41"}
TYPE_WINDOW = {"left": "48", "top": "30", "right": "50", "bottom": "2"}


@pytest.fixture
def rig(app_server_in_process):
    """The Console fleet plus one 7.3 inch frame that takes a window, on a fresh server per
    test (a save changes the frame). The ids are on `rig.seed`."""
    server = app_server_in_process
    server.apply_env(SECOND_HARDWARE_ENV)
    seed = seed_console(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        seed.wall_id = fleet_db.add_device(
            conn, WALL_MAC, fx.SECRET_HASH, hardware.EVALUATION_KEY, seed.admin_id,
            name="Wall frame", state_path="auto", environ=SECOND_HARDWARE_ENV)
    finally:
        conn.close()
    device_dirs.provision_device_dir(server.state_dir, seed.wall_id, 800, 480)
    return ConsoleRig(server, seed)


def _frame_path(frame_id):
    return "/fleet?frame=" + frame_id


def _dialog_id(frame_id):
    return "dlg-frame-window-" + frame_id.lower().replace("_", "-")


def _stored(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.margins_for(conn, WALL_MAC)
    finally:
        conn.close()


def _open_dialog(page, frame_id):
    page.locator('li[data-frame-window] a[data-modal-open]').click()
    dialog = page.locator("#" + _dialog_id(frame_id))
    dialog.wait_for(state="visible")
    return dialog


def _fill(page, frame_id, values):
    for side in SIDES:
        page.locator("#%s-%s" % (_dialog_id(frame_id), side)).fill(values[side])


def _values(page, frame_id):
    return {
        side: page.locator("#%s-%s" % (_dialog_id(frame_id), side)).input_value()
        for side in SIDES}


def test_saving_four_numbers_in_the_dialog_updates_the_row_and_the_stored_window(
        new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "type"
        _open_dialog(page, wall)
        assert _values(page, wall) == TYPE_WINDOW
        _fill(page, wall, TYPED)
        page.locator("#%s button[type=submit]" % _dialog_id(wall)).first.click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "calibrated"
        text = row.inner_text()
        for count in TYPED.values():
            assert count in text, text
    assert _stored(rig.server) == frame_window.Margins(40, 20, 44, 6)


def test_a_refused_save_reopens_the_dialog_with_the_typed_values_and_the_message(
        new_context, rig):
    wall = rig.seed.wall_id
    dialog_id = _dialog_id(wall)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _fill(page, wall, REFUSED)
        page.locator("#%s button[type=submit]" % dialog_id).first.click()
        page.locator("#%s-window-error" % dialog_id).wait_for(state="visible")
        dialog = page.locator("#" + dialog_id)
        assert dialog.evaluate("d => d.open")
        assert _values(page, wall) == REFUSED
        message = page.locator("#%s-window-error" % dialog_id).inner_text()
        assert "half" in message, message
        assert page.locator("li[data-frame-window]").get_attribute(
            "data-frame-window") == "type"
    assert _stored(rig.server) is None

