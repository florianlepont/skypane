# SPDX-License-Identifier: AGPL-3.0-only
"""Shared pieces of the Screen window browser tests: the Console fleet plus one 7.3 inch frame
that takes a window, and the small helpers that open the frame's page dialog, fill and read
its four fields and read what is stored."""
import pytest

import fleet_console_support as fx
from companion.browser.test_browser_console_helpers import ConsoleRig, seed_console
from console_release_support import SECOND_HARDWARE_ENV
from server import device_dirs, fleet_db, frame_calibration, frame_window, hardware

__test__ = False

WIDE = {"width": 1440, "height": 900}
MID = {"width": 1000, "height": 800}
VIEWPORTS = (pytest.param(WIDE, id="1440"), pytest.param(MID, id="1000"))
LANGS = ("en", "fr")
WALL_MAC = "aa:bb:cc:00:00:21"
SIDES = frame_window.Margins._fields
TYPED = {"left": "40", "top": "20", "right": "44", "bottom": "6"}
REFUSED = {"left": "40", "top": "200", "right": "44", "bottom": "41"}
TYPE_WINDOW = {"left": "48", "top": "30", "right": "50", "bottom": "2"}


def calibration_rig(server):
    """The Console fleet plus one 7.3 inch frame that takes a window, on a fresh in-process
    server (a save changes the frame). The ids are on `rig.seed`."""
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


WINDOW_ROW = "li[data-frame-window]"
SCREEN_ROW = "li[data-frame-calibration]"


def frame_path(frame_id):
    return "/fleet?frame=" + frame_id


def dialog_id(frame_id):
    return "dlg-frame-window-" + frame_id.lower().replace("_", "-")


def stored(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.margins_for(conn, WALL_MAC)
    finally:
        conn.close()


def open_dialog(page, frame_id):
    page.locator('li[data-frame-window] a[data-modal-open]').click()
    dialog = page.locator("#" + dialog_id(frame_id))
    dialog.wait_for(state="visible")
    return dialog


def fill(page, frame_id, values):
    for side in SIDES:
        page.locator("#%s-%s" % (dialog_id(frame_id), side)).fill(values[side])


def field_values(page, frame_id):
    return {
        side: page.locator("#%s-%s" % (dialog_id(frame_id), side)).input_value()
        for side in SIDES}


# The drawn boxes of a dialog and of its fields, to check that nothing strays out of it.
DIALOG_BOXES = """id => {
  const dialog = document.getElementById(id);
  const edge = dialog.getBoundingClientRect();
  // A dialog taller than the window scrolls inside itself (overflow-y auto): what it holds is
  // reached by scrolling, so vertically it is measured against the dialog's whole scroll extent.
  const scrolls = ['auto', 'scroll'].includes(getComputedStyle(dialog).overflowY);
  const top = edge.top - dialog.scrollTop;
  // scrollHeight is a rounded integer: one pixel of slack for the fractional edge.
  const bottom = scrolls ? top + dialog.scrollHeight + 1 : edge.bottom;
  const stray = [...dialog.querySelectorAll('*')].filter(e => {
    if (!e.getClientRects().length) { return false; }
    const r = e.getBoundingClientRect();
    return r.left < edge.left - 0.5 || r.right > edge.right + 0.5
      || r.top < top - 0.5 || r.bottom > bottom + 0.5 || e.scrollWidth > e.clientWidth + 1;
  }).map(e => e.tagName.toLowerCase() + '#' + e.id + '.' + e.className);
  const fields = [...dialog.querySelectorAll('input[type=number]')].map(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return {id: e.id, height: r.height, border: s.borderTopColor, borderWidth: s.borderTopWidth,
            label: e.labels[0].textContent.trim(), shadow: s.boxShadow, radius: s.borderTopLeftRadius};
  });
  return {stray, fields, scrollWidth: dialog.scrollWidth, clientWidth: dialog.clientWidth,
          width: edge.width, scrolls, tall: dialog.scrollHeight > dialog.clientHeight + 1};
}"""
