# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Screen window row and its dialog on a frame's Console page: an
administrator types the four hidden-pixel counts and saves, a refused save reopens the dialog
with what was typed and each message by its field, and the row and dialog keep the flat
Console look at desktop widths, in French, and under a coarse pointer."""
import time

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


WINDOW_ROW = "li[data-frame-window]"
SCREEN_ROW = "li[data-frame-calibration]"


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

_DIALOG_BOXES = """id => {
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
    assert boxes["scrolls"] or not boxes["tall"], where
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
        if calibrated:
            assert_touch_target(
                page, page.locator("#%s button[formaction]" % dialog_id), stacked=True)


# --- the calibration screen row and dialog ----------------------------------------------------

PHONE = {"width": 390, "height": 844}
SHORT = {"width": 1000, "height": 800}
STANDARD_DIALOG_STRAY = {"form#.", "header#.modal__head"}
SCREEN_STATES = ("off", "requested", "showing")


def _screen_dialog_id(frame_id):
    return "dlg-frame-calibration-screen-" + frame_id.lower().replace("_", "-")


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


@pytest.mark.parametrize("state", SCREEN_STATES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_calibration_screen_row_keeps_the_row_look_in_every_state(
        new_context, rig, viewport, lang, state):
    wall = rig.seed.wall_id
    _screen_state(rig.server, state)
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        assert page.locator(SCREEN_ROW).get_attribute("data-frame-calibration") == state
        boxes = page.evaluate(_ROW_BOXES, SCREEN_ROW)
        assert not _assert_no_page_overflow(page, "frame-calibration/%s" % lang, viewport["width"])
    _assert_row_look(boxes, (viewport["width"], lang, state, boxes))
    assert boxes["buttonText"] == {
        "off": {"en": "Show…", "fr": "Afficher…"}, "requested": {"en": "Finish", "fr": "Terminer"},
        "showing": {"en": "Finish", "fr": "Terminer"}}[state][lang]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_show_dialog_fits_and_asking_for_the_screen_turns_the_row_into_finish(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    dialog_id = _screen_dialog_id(wall)
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        page.locator("%s a[data-modal-open]" % SCREEN_ROW).click()
        page.locator("#" + dialog_id).wait_for(state="visible")
        boxes = page.evaluate(_DIALOG_BOXES, dialog_id)
        lines = page.locator("#%s .modal__effect" % dialog_id).count()
        page.locator("#%s button[type=submit]" % dialog_id).first.click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        assert page.locator(SCREEN_ROW).get_attribute("data-frame-calibration") == "requested"
        page.locator("%s form button" % SCREEN_ROW).click()
        page.wait_for_url("**/fleet?frame=" + wall + "*")
        assert page.locator(SCREEN_ROW).get_attribute("data-frame-calibration") == "off"
    # The standard confirmation dialog's form and header are 8px wider inside than their box,
    # as on the reset dialog next to it; none of this dialog's own content may stray.
    assert set(boxes["stray"]) <= STANDARD_DIALOG_STRAY, boxes
    assert boxes["scrollWidth"] <= boxes["clientWidth"] + 1, boxes
    assert boxes["scrolls"] or not boxes["tall"], boxes
    assert lines == 4
    assert _mode(rig.server) == "off"


def test_the_screen_buttons_keep_a_44px_hit_area_under_touch(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, coarse=True) as page:
        assert_touch_target(page, page.locator("%s a[data-modal-open]" % SCREEN_ROW), stacked=True)
        page.locator("%s a[data-modal-open]" % SCREEN_ROW).click()
        dialog_id = _screen_dialog_id(wall)
        page.locator("#" + dialog_id).wait_for(state="visible")
        assert_touch_target(
            page, page.locator("#%s button[type=submit]" % dialog_id), stacked=True)
    _screen_state(rig.server, "requested")
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, coarse=True) as page:
        assert_touch_target(page, page.locator("%s form button" % SCREEN_ROW), stacked=True)


@pytest.mark.parametrize("viewport", (WIDE, SHORT, PHONE), ids=("1440", "1000x800", "390"))
def test_the_sample_screen_is_drawn_inside_the_window_dialog(new_context, rig, viewport):
    wall = rig.seed.wall_id
    _calibrate(rig.server, frame_window.Margins(40, 20, 44, 6))
    with console_page(new_context, rig.server, _frame_path(wall), viewport) as page:
        _open_dialog(page, wall)
        image = page.locator("#%s img" % _dialog_id(wall))
        image.wait_for(state="visible")
        page.wait_for_function(
            "id => document.querySelector('#' + id + ' img').complete", arg=_dialog_id(wall))
        found = page.evaluate(
            """id => { const d = document.getElementById(id), i = d.querySelector('img');
              const a = d.getBoundingClientRect(), b = i.getBoundingClientRect();
              return {natural: i.naturalWidth, left: b.left - a.left, right: a.right - b.right,
                      width: b.width, height: b.height}; }""", _dialog_id(wall))
    assert found["natural"] > 0, found
    assert found["left"] >= 0 and found["right"] >= 0, found
    assert abs(found["width"] / found["height"] - 716 / 454) < 0.02, found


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
