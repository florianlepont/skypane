# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Calibrate the screen row and its one dialog on a frame's Console
page: an administrator types the four hidden-pixel counts and saves (with the rulers off or
asked for), a refused save reopens the dialog with what was typed and each message by its
field, Show the rulers and Finish turn the row's state, and the row and dialog keep the flat
Console look at desktop widths, in French, and under a coarse pointer."""
import time

import pytest

import fleet_console_support as fx
from companion.browser.test_browser_console_calibration_helpers import (
    DIALOG_BOXES, LANGS, REFUSED, SIDES, TYPE_WINDOW, TYPED, VIEWPORTS, WALL_MAC, WIDE,
    WINDOW_ROW, calibration_rig, dialog_id as _dialog_id, fill as _fill,
    frame_path as _frame_path, open_dialog as _open_dialog, stored as _stored,
    field_values as _values)
from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, assert_touch_target, console_page, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import _assert_no_page_overflow
from server import fleet_db, frame_calibration, frame_window

pytestmark = pytest.mark.browser


@pytest.fixture
def rig(app_server_in_process):
    """A fresh server per test: the Console fleet plus one 7.3 inch frame that takes a window."""
    return calibration_rig(app_server_in_process)



def test_saving_four_numbers_in_the_dialog_updates_the_row_and_the_stored_window(
        new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "type"
        _open_dialog(page, wall)
        assert _values(page, wall) == TYPE_WINDOW
        _fill(page, wall, TYPED)
        page.locator("#%s button[type=submit]:not([formaction])" % _dialog_id(wall)).first.click()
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
        page.locator("#%s button[type=submit]:not([formaction])" % dialog_id).first.click()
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

_ROW_BOXES = """selector => {
  const box = e => { if (!e) { return null; } const r = e.getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width,
            height: r.height}; };
  const row = document.querySelector(selector);
  const button = row.querySelector('a[data-modal-open], form button');
  const label = row.querySelector('.row__label'), detail = row.querySelector('.row__detail');
  const squeezed = [...row.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1);
  return {row: box(row), label: box(label), detail: box(detail), button: box(button),
          labelText: label.textContent.trim(), detailText: detail.textContent.trim(),
          buttonText: button ? button.textContent.trim() : '',
          buttonMinWidth: button ? getComputedStyle(button).minWidth : '',
          rootPx: parseFloat(getComputedStyle(document.documentElement).fontSize),
          squeezed: squeezed.map(e => e.className)};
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


def _assert_row_look(boxes, where):
    """A Frame section row: a label over its sentence, a 10rem control-height button at the
    right inside the row, nothing squeezed."""
    assert abs(boxes["label"]["left"] - boxes["detail"]["left"]) <= 1, where
    assert boxes["detail"]["top"] >= boxes["label"]["bottom"] - 1, where
    button = boxes["button"]
    assert button["width"] >= 10 * boxes["rootPx"] - 0.5, where
    assert abs(button["height"] - CONTROL_PX) <= 0.5, where
    assert button["left"] >= boxes["detail"]["right"] - 1, where
    assert boxes["row"]["right"] - button["right"] <= 24, where
    assert button["top"] >= boxes["row"]["top"] - 1 and button["bottom"] <= boxes["row"]["bottom"] + 1
    assert not boxes["squeezed"], where


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_row_is_a_label_over_its_sentence_with_a_10rem_button_at_the_right(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        boxes = page.evaluate(_ROW_BOXES, WINDOW_ROW)
        assert not _assert_no_page_overflow(page, "frame-window/%s" % lang, viewport["width"])
    _assert_row_look(boxes, (viewport["width"], lang, boxes))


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
        boxes = page.evaluate(DIALOG_BOXES, _dialog_id(wall))
        edge = _strong_edge(page)
        extra = page.locator("#%s button[formaction]" % _dialog_id(wall)).count()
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
    assert boxes["scrolls"] or not boxes["tall"], where
    # Show the rulers always; Back to the type's window only for a calibrated frame.
    assert extra == (2 if calibrated else 1), where


def test_a_refusal_in_french_fits_the_dialog(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang="fr") as page:
        _open_dialog(page, wall)
        _fill(page, wall, REFUSED)
        page.locator("#%s button[type=submit]:not([formaction])" % _dialog_id(wall)).first.click()
        page.locator("#%s-window-error" % _dialog_id(wall)).wait_for(state="visible")
        boxes = page.evaluate(DIALOG_BOXES, _dialog_id(wall))
        assert page.locator("#%s-window-error" % _dialog_id(wall)).inner_text().strip()
    assert not boxes["stray"], boxes
    assert boxes["scrolls"] or not boxes["tall"], boxes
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
        for button in page.locator("#%s button[formaction]" % dialog_id).all():
            assert_touch_target(page, button, stacked=True)


# --- the rulers: the row's states and the dialog's Show and Finish ----------------------------

PHONE = {"width": 390, "height": 844}
SHORT = {"width": 1000, "height": 800}
SCREEN_STATES = ("off", "requested", "showing")
ROW_BUTTON = {"en": "Calibrate…", "fr": "Calibrer…"}


def _screen_state(server, state):
    """Put the frame's calibration-screen record in `state`, as the Console and the device
    server would."""
    conn = fleet_db.connect(server.state_dir)
    try:
        now = int(time.time())
        if state != "off":
            frame_calibration.start_calibration(conn, WALL_MAC, now)
        if state == "showing":
            frame_calibration.mark_shown(conn, WALL_MAC, now)
    finally:
        conn.close()


def _mode(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        return frame_calibration.calibration_mode(conn, WALL_MAC, int(time.time())).state
    finally:
        conn.close()


def _banner_button(page, dialog_id):
    return page.locator("#%s .calibration-banner button" % dialog_id)


@pytest.mark.parametrize("state", SCREEN_STATES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_row_keeps_the_row_look_in_every_state_of_the_rulers(
        new_context, rig, viewport, lang, state):
    wall = rig.seed.wall_id
    _screen_state(rig.server, state)
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        assert page.locator(WINDOW_ROW).count() == 1
        assert page.locator(WINDOW_ROW).get_attribute("data-frame-calibration") == state
        boxes = page.evaluate(_ROW_BOXES, WINDOW_ROW)
        assert not _assert_no_page_overflow(page, "frame-calibration/%s" % lang, viewport["width"])
    _assert_row_look(boxes, (viewport["width"], lang, state, boxes))
    assert boxes["buttonText"] == ROW_BUTTON[lang]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_show_the_rulers_and_finish_turn_the_row_and_the_dialog_without_the_numbers(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    dialog_id = _dialog_id(wall)
    show = {"en": "Show the rulers", "fr": "Afficher les règles"}[lang]
    finish = {"en": "Finish", "fr": "Terminer"}[lang]
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        _open_dialog(page, wall)
        assert _banner_button(page, dialog_id).inner_text().strip() == show
        boxes = page.evaluate(DIALOG_BOXES, dialog_id)
        # Show does not need valid numbers and does not store them.
        _fill(page, wall, {side: "" for side in SIDES})
        _banner_button(page, dialog_id).click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        assert page.locator(WINDOW_ROW).get_attribute("data-frame-calibration") == "requested"
        assert _mode(rig.server) == "requested"
        # The dialog is still open: the cycle goes on without pressing Calibrate again.
        assert page.locator("#" + dialog_id).evaluate("d => d.open")
        assert _banner_button(page, dialog_id).inner_text().strip() == finish
        assert _values(page, wall) == TYPE_WINDOW
        _banner_button(page, dialog_id).click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        assert page.locator("#" + dialog_id).evaluate("d => d.open")
        assert page.locator(WINDOW_ROW).get_attribute("data-frame-calibration") == "off"
    assert not boxes["stray"], boxes
    assert boxes["scrollWidth"] <= boxes["clientWidth"] + 1, boxes
    assert boxes["scrolls"] or not boxes["tall"], boxes
    assert _mode(rig.server) == "off" and _stored(rig.server) is None


def test_saving_with_the_rulers_on_stores_the_numbers_and_ends_the_screen_row_state(
        new_context, rig):
    wall = rig.seed.wall_id
    _screen_state(rig.server, "requested")
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _fill(page, wall, TYPED)
        page.locator("#%s button[type=submit]:not([formaction])" % _dialog_id(wall)).first.click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        assert page.locator(WINDOW_ROW).get_attribute("data-frame-window") == "calibrated"
        assert page.locator(WINDOW_ROW + " a[data-modal-open]").first.inner_text().strip() == (
            "Recalibrate…")
        assert page.locator(WINDOW_ROW).get_attribute("data-frame-calibration") == "off"
    assert _stored(rig.server) == frame_window.Margins(40, 20, 44, 6)
    assert _mode(rig.server) == "off"


def test_a_calibrated_frame_offers_recalibrate_and_opens_on_its_saved_values(new_context, rig):
    wall = rig.seed.wall_id
    _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        assert page.locator(WINDOW_ROW + " a[data-modal-open]").inner_text().strip() == (
            "Recalibrate…")
        _open_dialog(page, wall)
        assert _values(page, wall) == TYPED
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang="fr") as page:
        assert page.locator(WINDOW_ROW + " a[data-modal-open]").inner_text().strip() == (
            "Recalibrer…")


def test_the_buttons_keep_a_44px_hit_area_under_touch_in_every_state_of_the_rulers(
        new_context, rig):
    wall = rig.seed.wall_id
    for state in ("off", "requested"):
        _screen_state(rig.server, state)
        with console_page(new_context, rig.server, _frame_path(wall), WIDE, coarse=True) as page:
            assert_touch_target(
                page, page.locator("%s a[data-modal-open]" % WINDOW_ROW), stacked=True)
            _open_dialog(page, wall)
            assert_touch_target(
                page, _banner_button(page, _dialog_id(wall)), stacked=True)


@pytest.mark.parametrize("viewport", (WIDE, SHORT, PHONE), ids=("1440", "1000x800", "390"))
def test_the_frame_picture_is_drawn_inside_the_window_dialog(new_context, rig, viewport):
    wall = rig.seed.wall_id
    _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(new_context, rig.server, _frame_path(wall), viewport) as page:
        _open_dialog(page, wall)
        assert page.locator("#%s img" % _dialog_id(wall)).count() == 0
        picture = page.locator("#%s .calibration-schematic__screen" % _dialog_id(wall))
        picture.wait_for(state="visible")
        found = page.evaluate(
            """id => { const d = document.getElementById(id);
              const a = d.getBoundingClientRect();
              const b = d.querySelector('.calibration-schematic__screen').getBoundingClientRect();
              return {left: b.left - a.left, right: a.right - b.right, width: b.width}; }""",
            _dialog_id(wall))
    assert found["left"] >= 0 and found["right"] >= 0 and found["width"] > 0, found


def test_every_control_of_the_window_dialog_is_reachable_in_a_short_window(new_context, rig):
    wall = rig.seed.wall_id
    _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(new_context, rig.server, _frame_path(wall), SHORT, lang="fr") as page:
        _open_dialog(page, wall)
        for selector in ("button[type=submit]:not([formaction])", "button[formaction]",
                         "a.modal__dismiss, button.modal__dismiss"):
            control = page.locator("#%s %s" % (_dialog_id(wall), selector)).first
            control.scroll_into_view_if_needed()
            box = control.bounding_box()
            assert box is not None and 0 <= box["y"] and box["y"] + box["height"] <= SHORT["height"], (
                selector, box)


# --- the read-only row on the personal Frame settings page ------------------------------------


@pytest.mark.parametrize("viewport", ({"width": 360, "height": 844}, {"width": 1280, "height": 900}),
                         ids=("360", "1280"))
@pytest.mark.parametrize("lang", LANGS)
def test_the_personal_frame_settings_page_shows_the_window_row_with_nothing_to_press(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(
            new_context, rig.server, "/devices/%s/frame-settings" % wall, viewport,
            lang=lang) as page:
        row = page.locator("li[data-frame-window]")
        assert row.count() == 1
        found = row.evaluate(
            """e => { const r = e.getBoundingClientRect(), g = e.closest('section').getBoundingClientRect();
              return {left: r.left - g.left, right: g.right - r.right, height: r.height,
                      controls: e.querySelectorAll('a, button, input, select, form').length,
                      clipped: [...e.querySelectorAll('*')].filter(
                          x => x.scrollWidth > x.clientWidth + 1).length,
                      text: e.innerText}; }""")
        assert not _assert_no_page_overflow(page, "frame-settings/%s" % lang, viewport["width"])
    assert found["left"] >= 0 and found["right"] >= 0 and not found["controls"], found
    assert not found["clipped"], found
    expected = {"en": "Calibrated for this frame", "fr": "Calibrée pour ce cadre"}[lang]
    assert expected in found["text"], found
