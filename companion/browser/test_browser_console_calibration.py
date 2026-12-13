# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Screen window row and its dialog on a frame's Console page: an
administrator types the four hidden-pixel counts and saves, a refused save reopens the dialog
with what was typed and each message by its field, and the row and dialog keep the flat
Console look at desktop widths, in French, and under a coarse pointer."""
import pytest

import fleet_console_support as fx
from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, ConsoleRig, assert_touch_target, console_page, resolve_in_scope, seed_console)
from companion.browser.test_browser_ux_helpers import _assert_no_page_overflow
from console_release_support import SECOND_HARDWARE_ENV
from server import device_dirs, fleet_db, frame_calibration, frame_window, hardware

pytestmark = pytest.mark.browser

WIDE = {"width": 1440, "height": 900}
MID = {"width": 1000, "height": 800}
VIEWPORTS = (pytest.param(WIDE, id="1440"), pytest.param(MID, id="1000"))
LANGS = ("en", "fr")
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


# --- the Console look -----------------------------------------------------------------------

_ROW_BOXES = """() => {
  const box = e => { if (!e) { return null; } const r = e.getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width,
            height: r.height}; };
  const row = document.querySelector('li[data-frame-window]');
  const button = row.querySelector('a[data-modal-open]');
  const label = row.querySelector('.row__label'), detail = row.querySelector('.row__detail');
  const squeezed = [...row.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1);
  return {row: box(row), label: box(label), detail: box(detail), button: box(button),
          labelText: label.textContent.trim(), detailText: detail.textContent.trim(),
          buttonText: button ? button.textContent.trim() : '',
          buttonMinWidth: button ? getComputedStyle(button).minWidth : '',
          rootPx: parseFloat(getComputedStyle(document.documentElement).fontSize),
          squeezed: squeezed.map(e => e.className)};
}"""

_DIALOG_BOXES = """id => {
  const dialog = document.getElementById(id);
  const edge = dialog.getBoundingClientRect();
  const stray = [...dialog.querySelectorAll('*')].filter(e => {
    if (!e.getClientRects().length) { return false; }
    const r = e.getBoundingClientRect();
    return r.left < edge.left - 0.5 || r.right > edge.right + 0.5
      || r.top < edge.top - 0.5 || r.bottom > edge.bottom + 0.5 || e.scrollWidth > e.clientWidth + 1;
  }).map(e => e.tagName.toLowerCase() + '#' + e.id + '.' + e.className);
  const fields = [...dialog.querySelectorAll('input[type=number]')].map(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return {id: e.id, height: r.height, border: s.borderTopColor, borderWidth: s.borderTopWidth,
            label: e.labels[0].textContent.trim(), shadow: s.boxShadow, radius: s.borderTopLeftRadius};
  });
  return {stray, fields, scrollWidth: dialog.scrollWidth, clientWidth: dialog.clientWidth,
          width: edge.width};
}"""


def _calibrate(server, margins):
    conn = fleet_db.connect(server.state_dir)
    try:
        frame_calibration.save_margins(conn, fx.ACTOR, WALL_MAC, margins)
    finally:
        conn.close()


def _strong_edge(page):
    [found] = resolve_in_scope(
        page, [{"kind": "color", "token": "--console-line-strong", "expected": "red"}])
    return found["actual"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_row_is_a_label_over_its_sentence_with_a_10rem_button_at_the_right(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        boxes = page.evaluate(_ROW_BOXES)
        assert not _assert_no_page_overflow(page, "frame-window/%s" % lang, viewport["width"])
    where = (viewport["width"], lang, boxes)
    assert abs(boxes["label"]["left"] - boxes["detail"]["left"]) <= 1, where
    assert boxes["detail"]["top"] >= boxes["label"]["bottom"] - 1, where
    button = boxes["button"]
    assert button["width"] >= 10 * boxes["rootPx"] - 0.5, where
    assert abs(button["height"] - CONTROL_PX) <= 0.5, where
    assert button["left"] >= boxes["detail"]["right"] - 1, where
    assert boxes["row"]["right"] - button["right"] <= 24, where
    assert button["top"] >= boxes["row"]["top"] - 1 and button["bottom"] <= boxes["row"]["bottom"] + 1
    assert not boxes["squeezed"], where


@pytest.mark.parametrize("calibrated", (False, True), ids=("type-window", "calibrated"))
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_dialog_fields_are_control_height_with_the_strong_edge_and_nothing_overflows(
        new_context, rig, viewport, lang, calibrated):
    wall = rig.seed.wall_id
    if calibrated:
        _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        _open_dialog(page, wall)
        boxes = page.evaluate(_DIALOG_BOXES, _dialog_id(wall))
        edge = _strong_edge(page)
        back = page.locator("#%s button[formaction]" % _dialog_id(wall)).count()
    where = (viewport["width"], lang, calibrated, boxes)
    assert [f["label"] for f in boxes["fields"]] == [
        {"en": ["Left", "Top", "Right", "Bottom"],
         "fr": ["Gauche", "Haut", "Droite", "Bas"]}[lang]][0], where
    for field in boxes["fields"]:
        assert abs(field["height"] - CONTROL_PX) <= 0.5, (field, where)
        assert field["border"] == edge and field["borderWidth"] != "0px", (field, where)
        assert field["shadow"] == "none", (field, where)
    assert boxes["scrollWidth"] <= boxes["clientWidth"] + 1, where
    assert not boxes["stray"], where
    assert back == (1 if calibrated else 0), where


def test_a_refusal_in_french_fits_the_dialog(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang="fr") as page:
        _open_dialog(page, wall)
        _fill(page, wall, REFUSED)
        page.locator("#%s button[type=submit]" % _dialog_id(wall)).first.click()
        page.locator("#%s-window-error" % _dialog_id(wall)).wait_for(state="visible")
        boxes = page.evaluate(_DIALOG_BOXES, _dialog_id(wall))
        assert page.locator("#%s-window-error" % _dialog_id(wall)).inner_text().strip()
    assert not boxes["stray"], boxes
    assert boxes["scrollWidth"] <= boxes["clientWidth"] + 1, boxes


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_portrait_frame_shows_the_whole_screen_sentence_in_the_row_style_without_a_button(
        new_context, rig, viewport):
    with console_page(
            new_context, rig.server, _frame_path(rig.seed.owned_id), viewport) as page:
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "whole"
        assert row.locator("a, button").count() == 0
        assert "whole screen" in row.inner_text()
        assert page.locator(".dashboard-shell--console").count() == 1
        assert row.evaluate("e => e.classList.contains('row')")
        assert page.locator("dialog[id^=dlg-frame-window]").count() == 0


@pytest.mark.parametrize("calibrated", (False, True), ids=("type-window", "calibrated"))
def test_touch_keeps_a_44px_hit_area_on_every_control_of_the_row_and_dialog(
        new_context, rig, calibrated):
    wall = rig.seed.wall_id
    if calibrated:
        _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    dialog_id = _dialog_id(wall)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, coarse=True) as page:
        assert_touch_target(page, page.locator("li[data-frame-window] a[data-modal-open]"),
                            stacked=True)
        _open_dialog(page, wall)
        for side in SIDES:
            assert_touch_target(page, page.locator("#%s-%s" % (dialog_id, side)), stacked=True)
        assert_touch_target(
            page, page.locator("#%s button[type=submit]:not([formaction])" % dialog_id),
            stacked=True)
        if calibrated:
            assert_touch_target(
                page, page.locator("#%s button[formaction]" % dialog_id), stacked=True)
