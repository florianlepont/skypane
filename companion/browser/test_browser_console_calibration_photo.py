# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the photo input in the calibration dialog of a frame's Console
page: an administrator picks a photo of the frame showing the calibration screen, the four
fields hold the proposed counts (editable, labelled an aid to check against the rulers), and
Save stores whatever the fields hold. The photo is read in the browser and goes nowhere: the
tests watch every request the page makes.

The photos are synthetic (`calibration_photo_fixtures`): the repository holds no real photo.
"""
import base64
import urllib.parse

import pytest

import calibration_photo_fixtures as fixtures
from companion.browser.test_browser_console_calibration_helpers import (
    DIALOG_BOXES, LANGS, MID, SIDES, TYPE_WINDOW, VIEWPORTS, WIDE, calibration_rig, dialog_id as _dialog_id,
    fill as _fill, frame_path as _frame_path, open_dialog as _open_dialog, stored as _stored,
    field_values as _values)
from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, assert_touch_target, console_page)
from companion.i18n_fr import frame_calibration as french
from companion_markup import parse_html
from server import frame_window

pytestmark = pytest.mark.browser


@pytest.fixture
def rig(app_server_in_process):
    """A fresh server per test: the Console fleet plus one 7.3 inch frame that takes a window."""
    return calibration_rig(app_server_in_process)


PHOTO_MARGINS = (40, 20, 44, 6)
EXPECTED = {side: str(count) for side, count in zip(SIDES, PHOTO_MARGINS)}
# A white mat in a small, slightly blurred photo: the reader gets every number right but is
# unsure of the top one.
FLAGGED_TOP = dict(scale=0.7, blur=0.6, seed=1, tilt_y=-2.0, roll=1.0, noise=3.0)
# A photo the reader cannot read any ruler of.
# A small, noisy white-mat photo: whether the reader refuses it or reads it differs by
# platform, so a test over it asserts what holds either way.
NOISY_SMALL = dict(scale=0.5, seed=2, tilt_y=-2.0, roll=1.0, noise=3.0)
MAX_BODY_BYTES = 400
CHECK_ID = "%s-%s-photo-check"


def _photo_file(photo, name=None):
    suffix = "jpg" if photo.mime == fixtures.JPEG_MIME else "png"
    return {"name": name or "frame." + suffix, "mimeType": photo.mime, "buffer": photo.data}


# A reader module that reports a reading with one side that is not a number, to check the form's
# own guard without depending on what a real photo makes the reader compute.
NOT_A_NUMBER_READER = """
export const CONFIDENCE_THRESHOLD = 0.6;
export function readCalibration() {
  return {
    ok: true, residual: 0.1,
    margins: {left: 10, top: NaN, right: 10, bottom: 10},
    confidence: {left: 0.9, top: NaN, right: 0.9, bottom: 0.9},
  };
}
"""
# A reader module that read three sides and could not read the bottom one.
BOTTOM_UNREAD_READER = NOT_A_NUMBER_READER.replace(
    "top: NaN", "top: 31").replace("bottom: 10}", "bottom: null}").replace(
    "top: NaN, right: 0.9, bottom: 0.9", "top: 0.9, right: 0.9, bottom: 0")
READER_ROUTE = "**/static/frame-prep/calibration-photo.js"


def stubbed_new_context(new_context, body=NOT_A_NUMBER_READER):
    """`new_context` whose every context serves `body` as the photo reader."""
    def make(**options):
        context = new_context(**options)
        context.route(READER_ROUTE, lambda route: route.fulfill(
            status=200, content_type="text/javascript", body=body))
        return context
    return make


def _good_photo():
    return fixtures.synthetic_photo(
        PHOTO_MARGINS, scale=0.8, mat="black", jpeg_quality=90, seed=3)


class Wire:
    """Every request the page makes from the moment it is created: method, address, body."""

    def __init__(self, page):
        self.requests = []
        page.on("request", self._record)

    def _record(self, request):
        self.requests.append((request.method, request.url, request.post_data or ""))

    def mark(self):
        return len(self.requests)

    def since(self, mark):
        return self.requests[mark:]


def _french(key):
    return french.MESSAGES[key].replace("\u00a0", " ")


def _text(page, frame_id):
    return " ".join(_status(page, frame_id).inner_text().replace("\u00a0", " ").split())


def _photo_input(page, frame_id):
    return page.locator("#%s [data-calibration-photo] input[type=file]" % _dialog_id(frame_id))


def _status(page, frame_id):
    return page.locator("#%s [data-photo-status]" % _dialog_id(frame_id))


def _choose(page, frame_id, file):
    _photo_input(page, frame_id).set_input_files(file)


def _wait_for_status(page, frame_id, text=None):
    status = _status(page, frame_id)
    page.wait_for_function(
        "([selector, text]) => { const e = document.querySelector(selector);"
        " return e && e.textContent.trim() !== '' && (!text || e.textContent.includes(text)); }",
        arg=["#%s [data-photo-status]" % _dialog_id(frame_id), text], timeout=20000)
    return status.inner_text()


def _save(page, frame_id):
    page.locator("#%s button[type=submit]:not([formaction])" % _dialog_id(frame_id)).first.click()
    page.wait_for_url("**/fleet?frame=" + frame_id + "*")


_DROP = """([selector, name, mime, base64]) => {
  const block = document.querySelector(selector);
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const transfer = new DataTransfer();
  transfer.items.add(new File([bytes], name, {type: mime}));
  const fire = (type) => block.dispatchEvent(
    new DragEvent(type, {bubbles: true, cancelable: true, dataTransfer: transfer}));
  fire("dragenter");
  fire("dragover");
  const highlighted = block.hasAttribute("data-dragging");
  fire("drop");
  return [highlighted, block.hasAttribute("data-dragging")];
}"""


def test_a_photo_dropped_on_the_block_is_read_like_a_chosen_one(new_context, rig):
    wall = rig.seed.wall_id
    photo = _good_photo()
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        highlighted, after = page.evaluate(_DROP, [
            "#%s [data-calibration-photo]" % _dialog_id(wall), "frame.png", photo.mime,
            base64.b64encode(photo.data).decode("ascii")])
        assert highlighted is True and after is False
        text = _wait_for_status(page, wall)
        assert text.startswith("Filled in from the photo"), text
        assert _values(page, wall) == EXPECTED


def test_a_photo_chosen_in_the_dialog_fills_the_four_fields_and_labels_them_an_aid(
        new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        assert _values(page, wall) == TYPE_WINDOW
        _choose(page, wall, _photo_file(_good_photo()))
        text = _wait_for_status(page, wall)
        assert "Check each number against the rulers" in text, text
        assert text.startswith("Filled in from the photo"), text
        assert _values(page, wall) == {
            side: str(count) for side, count in zip(SIDES, PHOTO_MARGINS)}
        for side in SIDES:
            field = page.locator("#%s-%s" % (_dialog_id(wall), side))
            assert field.is_editable()
        assert _stored(rig.server) is None


def test_save_after_a_photo_stores_exactly_the_proposed_counts(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        _save(page, wall)
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "calibrated"
    assert _stored(rig.server) == frame_window.Margins(*PHOTO_MARGINS)


def test_the_page_makes_no_request_between_choosing_the_photo_and_saving(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        wire = Wire(page)
        _open_dialog(page, wall)
        before = wire.mark()
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        page.wait_for_timeout(300)
        assert wire.since(before) == []
        assert _photo_input(page, wall).input_value() == ""


# --- what the page says, and what it leaves alone -------------------------------------------

ENGLISH = {
    "marks": "The four square marks were not found",
    "tilted": "The photo is too slanted",
    "unreadable": "The rulers could not be read",
    "format": "This photo format cannot be read here: choose a JPEG or PNG photo",
    "failed": "The photo could not be opened",
}
FRENCH_KEY = {
    "marks": "frame_calibration.photo_marks",
    "tilted": "frame_calibration.photo_tilted",
    "unreadable": "frame_calibration.photo_unreadable",
    "format": "frame_calibration.photo_format",
    "failed": "frame_calibration.photo_failed",
}


def _photo_cases():
    """(id, file, message key) for every kind of photo that is refused or cannot be opened."""
    marks = fixtures.synthetic_photo((10, 120, 10, 10), scale=0.7)
    over_limit = fixtures.synthetic_photo((10, 105, 10, 10), scale=0.7)
    tilted = fixtures.synthetic_photo((10, 20, 10, 10), scale=0.7, mat="black", tilt_x=25.0)
    good = _good_photo()
    return [
        ("marks", _photo_file(marks), "marks"),
        ("over-limit", _photo_file(over_limit), "marks"),
        ("tilted", _photo_file(tilted), "tilted"),
        ("heic", {"name": "photo.heic", "mimeType": "image/heic", "buffer": good.data}, "format"),
        ("gif", {"name": "photo.gif", "mimeType": "image/gif", "buffer": good.data}, "format"),
        ("truncated", {"name": "photo.jpg", "mimeType": "image/jpeg",
                       "buffer": good.data[:120]}, "failed"),
        ("not-an-image", {"name": "photo.png", "mimeType": "image/png",
                          "buffer": b"this is not a picture"}, "failed"),
    ]


CASES = _photo_cases()
CASE_IDS = [case[0] for case in CASES]


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_a_photo_that_cannot_be_read_says_why_and_leaves_the_fields_as_they_were(
        new_context, rig, case):
    _, file, key = case
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _fill(page, wall, {"left": "11", "top": "22", "right": "33", "bottom": "44"})
        wire = Wire(page)
        _choose(page, wall, file)
        text = _wait_for_status(page, wall)
        assert ENGLISH[key] in text, text
        assert _values(page, wall) == {
            "left": "11", "top": "22", "right": "33", "bottom": "44"}
        assert page.locator("#%s [id$=-photo-check]" % _dialog_id(wall)).count() == 0
        assert [r for r in wire.requests if r[0] != "GET"] == []
    assert _stored(rig.server) is None


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_every_refusal_is_in_french_with_the_french_interface(new_context, rig, case):
    _, file, key = case
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang="fr") as page:
        _open_dialog(page, wall)
        _choose(page, wall, file)
        _wait_for_status(page, wall)
        assert _text(page, wall) == "%s %s" % (
            _french("frame_calibration.photo_title_refused"), _french(FRENCH_KEY[key]))
        assert _values(page, wall) == TYPE_WINDOW


@pytest.mark.parametrize("lang", LANGS)
def test_a_reading_with_a_side_that_is_not_a_number_is_refused_by_the_form(
        new_context, rig, lang):
    wall = rig.seed.wall_id
    expected = ENGLISH["unreadable"] if lang == "en" else _french(FRENCH_KEY["unreadable"])
    with console_page(
            stubbed_new_context(new_context), rig.server, _frame_path(wall), WIDE,
            lang=lang) as page:
        _open_dialog(page, wall)
        _fill(page, wall, {"left": "11", "top": "22", "right": "33", "bottom": "44"})
        wire = Wire(page)
        _choose(page, wall, _photo_file(_good_photo()))
        text = _wait_for_status(page, wall)
        assert expected in " ".join(text.replace("\u00a0", " ").split()), text
        assert _values(page, wall) == {
            "left": "11", "top": "22", "right": "33", "bottom": "44"}
        assert page.locator("#%s [id$=-photo-check]" % _dialog_id(wall)).count() == 0
        assert [r for r in wire.requests if r[0] != "GET"] == []
    assert _stored(rig.server) is None


def test_a_side_the_reader_could_not_read_is_left_empty_and_marked_to_check(new_context, rig):
    wall = rig.seed.wall_id
    dialog = _dialog_id(wall)
    with console_page(
            stubbed_new_context(new_context, BOTTOM_UNREAD_READER), rig.server,
            _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(_good_photo()))
        text = _wait_for_status(page, wall)
        assert text.startswith("Filled in from the photo"), text
        assert "Some sides could not be read" in text, text
        assert _values(page, wall) == {"left": "10", "top": "31", "right": "10", "bottom": ""}
        assert page.locator("#%s-bottom" % dialog).get_attribute("data-autofilled") is None
        assert page.locator("#%s-left" % dialog).get_attribute("data-autofilled") is not None
        assert page.locator("#" + CHECK_ID % (dialog, "bottom")).inner_text() == "To check"
        assert page.locator("#" + CHECK_ID % (dialog, "left")).count() == 0
        page.locator("#%s-bottom" % dialog).fill("2")
        _save(page, wall)
    assert _stored(rig.server) == frame_window.Margins(10, 31, 10, 2)


def test_a_noisy_small_photo_is_refused_or_read_into_counts_the_fields_accept(
        new_context, rig):
    wall = rig.seed.wall_id
    photo = fixtures.synthetic_photo(PHOTO_MARGINS, **NOISY_SMALL)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(photo))
        text = _wait_for_status(page, wall)
        if ENGLISH["unreadable"] in text:
            assert _values(page, wall) == TYPE_WINDOW
        else:
            for side in SIDES:
                field = page.locator("#%s-%s" % (_dialog_id(wall), side))
                if field.input_value() == "":
                    continue
                value = int(field.input_value())
                assert int(field.get_attribute("min")) <= value <= int(field.get_attribute("max"))


def test_a_format_that_cannot_be_read_is_not_decoded(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        page.evaluate(
            "() => { window.decodeCalls = 0; const real = window.createImageBitmap;"
            " window.createImageBitmap = (...args) => { window.decodeCalls += 1;"
            " return real(...args); }; }")
        _choose(page, wall, {
            "name": "photo.heic", "mimeType": "image/heic", "buffer": _good_photo().data})
        _wait_for_status(page, wall)
        assert page.evaluate("() => window.decodeCalls") == 0
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        assert page.evaluate("() => window.decodeCalls") == 1


def test_a_side_the_reader_was_unsure_of_is_marked_to_check_and_linked_to_its_message(
        new_context, rig):
    wall = rig.seed.wall_id
    dialog = _dialog_id(wall)
    photo = fixtures.synthetic_photo(PHOTO_MARGINS, **FLAGGED_TOP)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(photo))
        _wait_for_status(page, wall, "rulers")
        assert _values(page, wall) == EXPECTED
        for side in SIDES:
            field = page.locator("#%s-%s" % (dialog, side))
            note = page.locator("#" + CHECK_ID % (dialog, side))
            if side == "top":
                assert note.inner_text() == "To check"
                assert field.get_attribute("aria-describedby") == CHECK_ID % (dialog, side)
            else:
                assert note.count() == 0
                assert field.get_attribute("aria-describedby") is None
        # A later photo read with confidence on every side clears the mark.
        _choose(page, wall, _photo_file(_good_photo()))
        page.wait_for_function(
            "id => !document.getElementById(id)", arg=CHECK_ID % (dialog, "top"))
        assert page.locator("#%s [id$=-photo-check]" % dialog).count() == 0
        assert page.locator("#%s-top" % dialog).get_attribute("aria-describedby") is None


def test_a_flagged_side_is_said_in_french(new_context, rig):
    wall = rig.seed.wall_id
    dialog = _dialog_id(wall)
    photo = fixtures.synthetic_photo(PHOTO_MARGINS, **FLAGGED_TOP)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang="fr") as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(photo))
        _wait_for_status(page, wall)
        assert _text(page, wall) == "%s %s" % (
            _french("frame_calibration.photo_title_read"), _french("frame_calibration.photo_proposed"))
        note = page.locator("#" + CHECK_ID % (dialog, "top")).inner_text()
        assert note.replace("\u00a0", " ") == _french("frame_calibration.photo_check_side")


def test_the_photo_is_read_upright_whatever_orientation_tag_it_carries(new_context, rig):
    wall = rig.seed.wall_id
    turned = fixtures.synthetic_photo(
        PHOTO_MARGINS, scale=0.8, mat="black", orientation_tag=True, seed=3)
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(turned))
        _wait_for_status(page, wall, "rulers")
        assert _values(page, wall) == EXPECTED


def test_a_png_is_read_like_a_jpeg(new_context, rig):
    wall = rig.seed.wall_id
    png = fixtures.synthetic_photo(PHOTO_MARGINS, scale=0.8, mat="black", seed=3)
    assert png.mime == fixtures.PNG_MIME
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(png))
        _wait_for_status(page, wall, "rulers")
        assert _values(page, wall) == EXPECTED


def _post_fields(request):
    return urllib.parse.parse_qs(request[2], keep_blank_values=True)


def test_save_after_a_photo_posts_the_four_numbers_and_the_token_and_nothing_else(
        new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        wire = Wire(page)
        _open_dialog(page, wall)
        token = page.locator("#%s input[type=hidden]" % _dialog_id(wall)).first.get_attribute(
            "name")
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        _save(page, wall)
        posts = [r for r in wire.requests if r[0] != "GET"]
        assert len(posts) == 1, posts
        assert set(_post_fields(posts[0])) == {"left", "top", "right", "bottom", token}
        assert [r for r in wire.requests if len(r[2]) > MAX_BODY_BYTES] == []
        assert all(r[0] in ("GET", "POST") for r in wire.requests)
    assert _stored(rig.server) == frame_window.Margins(*PHOTO_MARGINS)


def test_the_file_input_carries_no_name_and_no_form_can_hold_the_photo(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        found = _photo_input(page, wall).evaluate(
            "e => ({name: e.getAttribute('name'), accept: e.accept, type: e.type,"
            " inForm: new FormData(e.form).has('')"
            " || [...new FormData(e.form).values()].some(v => v instanceof File)})")
        assert found == {"name": None, "accept": "image/jpeg,image/png", "type": "file",
                         "inForm": False}


def test_a_proposed_number_that_is_edited_before_saving_is_stored_as_edited(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        _fill(page, wall, {"left": "37", "top": "20", "right": "44", "bottom": "6"})
        _save(page, wall)
    assert _stored(rig.server) == frame_window.Margins(37, 20, 44, 6)


@pytest.mark.parametrize("lang", LANGS)
def test_the_proposed_label_says_aid_and_check_on_the_rulers_in_both_languages(
        new_context, rig, lang):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang=lang) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall)
        expected = {
            "en": "Filled in from the photo Check each number against the "
                  "rulers before saving.",
            "fr": "%s %s" % (_french("frame_calibration.photo_title_read"),
                             _french("frame_calibration.photo_proposed"))}[lang]
        assert _text(page, wall) == expected


# --- the served block, scripts off, and the Console look ------------------------------------

PHOTO_BLOCK = "[data-calibration-photo]"
MESSAGE_ATTRIBUTES = (
    "data-msg-proposed", "data-msg-check-side", "data-msg-marks", "data-msg-tilted",
    "data-msg-unreadable", "data-msg-format", "data-msg-failed")
FORM_MODULE = "calibration-photo-form.js"


def _served(page, path):
    return page.request.get(page.url.split("/fleet")[0] + path).text()


@pytest.mark.parametrize("lang", LANGS)
def test_the_served_page_holds_a_hidden_photo_block_with_every_message_in_the_page_language(
        new_context, rig, lang):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, lang=lang) as page:
        document = parse_html(_served(page, _frame_path(wall)))
    [block] = document.select(PHOTO_BLOCK)
    assert "hidden" in block.attrs
    for attribute in MESSAGE_ATTRIBUTES:
        assert block.attrs[attribute].strip(), attribute
    assert block.attrs["data-msg-marks"].replace("\u00a0", " ") == {
        "en": "The four square marks were not found: show the calibration screen and "
              "photograph the whole screen.",
        "fr": _french("frame_calibration.photo_marks")}[lang]
    [chooser] = block.select('input[type="file"]')
    assert "name" not in chooser.attrs
    assert chooser.attrs["accept"] == "image/jpeg,image/png"
    assert "hidden" in chooser.attrs
    assert block.select('button[type="button"]')
    assert not block.select('input[type="hidden"]')


def test_the_portrait_frame_has_no_photo_block_and_loads_no_photo_module(new_context, rig):
    portrait = rig.seed.owned_id
    with console_page(new_context, rig.server, _frame_path(portrait), WIDE) as page:
        document = parse_html(_served(page, _frame_path(portrait)))
        loaded = page.evaluate(
            "() => performance.getEntriesByType('resource').map(e => e.name)")
    assert document.select(PHOTO_BLOCK) == []
    assert [name for name in loaded if FORM_MODULE in name] == []


def test_the_window_frame_loads_the_photo_module_and_shows_the_block(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        loaded = page.evaluate(
            "() => performance.getEntriesByType('resource').map(e => e.name)")
        assert [name for name in loaded if FORM_MODULE in name]
        _open_dialog(page, wall)
        assert page.locator("#%s %s" % (_dialog_id(wall), PHOTO_BLOCK)).is_visible()


def test_without_script_the_photo_block_is_not_shown_and_typed_entry_saves(new_context, rig):
    wall = rig.seed.wall_id
    dialog = _dialog_id(wall)
    with console_page(
            new_context, rig.server, _frame_path(wall) + "#" + dialog, WIDE,
            java_script_enabled=False) as page:
        assert page.locator("#" + dialog).is_visible()
        assert not page.locator("#%s %s" % (dialog, PHOTO_BLOCK)).is_visible()
        assert page.locator("#%s [data-photo-choose]" % dialog).is_visible() is False
        _fill(page, wall, {"left": "40", "top": "20", "right": "44", "bottom": "6"})
        _save(page, wall)
        assert page.locator("li[data-frame-window]").get_attribute(
            "data-frame-window") == "calibrated"
    assert _stored(rig.server) == frame_window.Margins(40, 20, 44, 6)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_photo_block_sits_below_the_four_fields_inside_the_dialog(
        new_context, rig, viewport, lang):
    wall = rig.seed.wall_id
    dialog = _dialog_id(wall)
    with console_page(new_context, rig.server, _frame_path(wall), viewport, lang=lang) as page:
        _open_dialog(page, wall)
        boxes = page.evaluate(DIALOG_BOXES, dialog)
        found = page.evaluate(
            """id => {
              const dialog = document.getElementById(id);
              const rect = e => e.getBoundingClientRect();
              const block = dialog.querySelector('[data-calibration-photo]');
              const choose = block.querySelector('[data-photo-choose]');
              const lastField = dialog.querySelector('input[name=bottom]');
              return {block: rect(block).toJSON(), choose: rect(choose).toJSON(),
                      field: rect(lastField).toJSON(), dialog: rect(dialog).toJSON(),
                      chooseText: choose.textContent.trim()};
            }""", dialog)
    where = (viewport["width"], lang, boxes, found)
    assert not boxes["stray"], where
    assert boxes["scrollWidth"] <= boxes["clientWidth"] + 1, where
    assert boxes["scrolls"] or not boxes["tall"], where
    assert found["block"]["top"] >= found["field"]["bottom"], where
    assert found["block"]["left"] >= found["dialog"]["left"], where
    assert found["block"]["right"] <= found["dialog"]["right"], where
    assert abs(found["choose"]["height"] - CONTROL_PX) <= 0.5, where
    assert found["chooseText"] == {"en": "Choose a photo…", "fr": "Choisir une photo…"}[lang]


def test_the_choose_control_stays_reachable_by_scrolling_in_a_short_window(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), MID, lang="fr") as page:
        _open_dialog(page, wall)
        choose = page.locator("#%s [data-photo-choose]" % _dialog_id(wall))
        choose.scroll_into_view_if_needed()
        box = choose.bounding_box()
        assert box is not None and 0 <= box["y"] and box["y"] + box["height"] <= MID["height"], box


def test_touch_keeps_a_44px_hit_area_on_the_choose_control(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE, coarse=True) as page:
        _open_dialog(page, wall)
        choose = page.locator("#%s [data-photo-choose]" % _dialog_id(wall))
        choose.scroll_into_view_if_needed()
        assert_touch_target(page, choose, stacked=True)
