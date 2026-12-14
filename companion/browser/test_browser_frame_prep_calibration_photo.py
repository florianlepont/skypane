# SPDX-License-Identifier: AGPL-3.0-only
"""The photo reader inside the calibration step of the Prepare a frame and Factory reset pages, in
a real Chromium: the administrator chooses a JPEG or PNG photo of the frame showing the
calibration screen, the four fields hold the proposed counts (editable, labelled an aid to check
against the rulers), and Save stores whatever the fields hold. The photo is read in the browser
and goes nowhere: every request of the page is watched.

The photos are synthetic (`calibration_photo_fixtures`): the repository holds no real photo. The
photo that is read carries a long text in a JPEG comment, so a request that carried the file, in
any form, would carry that text.

Claims proven here, on both pages unless said otherwise:

- a photo fills the four fields with the marks' margins and says it is an aid; Save stores them;
- a photo with its marks hidden, a HEIC file and a truncated JPEG each say why and leave the
  fields as they were;
- between choosing the file and Save the page only polls its own state routes (a GET, no body),
  the photo's bytes are in no request, and Save's body holds the label id, the action, the four
  numbers and the page's anti-forgery field, a few hundred bytes at most;
- the file input has no name and is empty after each choice;
- the reader is attached once per frame and detached when the step ends: after the step the block
  is hidden, and for the next frame it starts clean and reads once per choice;
- the step is in French on both pages, with its photo messages;
- the step fits a phone and a desktop window: no horizontal overflow, 44 px targets below the
  Console width, every field with a visible label.
"""
import functools
import urllib.parse

import pytest

import calibration_photo_fixtures as fixtures
import frame_prep_browser_support as fp
import frame_prep_calibration_support as cal
import skypane_frame_set as built
from companion import auth, i18n, prefs
from companion.i18n_fr import frame_calibration as french
from companion.pages import prepare_calibration_step as step_words
from server import frame_calibration, hardware

pytestmark = pytest.mark.browser

PHOTO_MARGINS = cal.PHOTO_MARGINS
EXPECTED = {side: str(count) for side, count in zip(cal.SIDES, PHOTO_MARGINS)}
TYPED = {"left": "11", "top": "22", "right": "33", "bottom": "44"}
CANARY = "PHOTO-CANARY-5d8e1c7a3b9f4026e1"
SECOND_MAC = "02:aa:bb:cc:dd:02"
MAX_BODY_BYTES = 400
SAVE_KEYS = {"label_id", "action", "left", "top", "right", "bottom", "csrf_token"}
PAGES = ("prepare", "reset")
BITMAP_COUNTER = """
window.__bitmaps = 0;
const original = window.createImageBitmap;
window.createImageBitmap = function (...args) { window.__bitmaps += 1; return original.apply(this, args); };
"""
# A photo's decoding that waits until the test lets it go, so a reading can be left unfinished.
BITMAP_GATE = """
const base = window.createImageBitmap;
window.createImageBitmap = function (...args) {
  return new Promise((resolve, reject) => {
    window.__release = () => base.apply(this, args).then(resolve, reject);
  });
};
"""
PHOTO = "#prepare-calibration-photo"
BLOCK = "[data-calibration-photo=prepare-calibration]"
STATUS = BLOCK + " [data-photo-status]"
ENGLISH = {
    "proposed": "Check each number against the rulers",
    "marks": "The four square marks were not found",
    "format": "This photo format cannot be read here: choose a JPEG or PNG photo",
    "failed": "The photo could not be opened",
}


@functools.cache
def _good_photo():
    return cal.with_comment(cal.good_photo(), CANARY)


@functools.cache
def _marks_hidden_photo():
    return fixtures.synthetic_photo((10, 120, 10, 10), scale=0.7).data


def _file(data, name="frame.jpg", mime="image/jpeg"):
    return {"name": name, "mimeType": mime, "buffer": data}


FILES = {
    "marks": lambda: _file(_marks_hidden_photo(), "frame.png", "image/png"),
    "format": lambda: _file(_good_photo(), "photo.heic", "image/heic"),
    "failed": lambda: _file(_good_photo()[:120], "photo.jpg"),
}


class Wire:
    """Every request the page makes from the moment it is created."""

    def __init__(self, page):
        self.requests = []
        page.on("request", lambda request: self.requests.append(request))

    def mark(self):
        return len(self.requests)

    def since(self, mark):
        return self.requests[mark:]


@pytest.fixture
def at_step(new_context, app_server_in_process, tmp_path, monkeypatch):
    """`at_step(kind, lang="en", width=None)` -> (rig, wire): a 7.3 inch frame prepared, or
    factory reset, on the page `kind` ("prepare" or "reset") with the simulated chip, the page
    waiting at the calibration step with its photo block shown."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    server = app_server_in_process
    make = fp.new_rig_factory(new_context, server, tmp_path)
    built.publish_with_frame_set(server.state_dir, cal.TAG, cal.SECOND, tmp_path / "second")

    def prepare_page(rig):
        page = rig.page
        fp.open_page(rig, proceed=False)
        page.select_option("#prepare-type", cal.SECOND)
        fp.wait_registered(page, "idle")
        fp.press_continue(page)
        assert fp.choose_port(rig, "ready") == "ready"
        assert fp.click_prepare_registered(rig) == "done"
        cal.to_calibration(page)

    def open_at(kind, lang="en", width=None, gated=False):
        prefs.set_request_prefs(lang=lang)
        if kind == "reset":
            cal.register_paired(server)
        rig = make(cal.MAC, flashMb=cal.flash_mb(server))
        rig.context.add_init_script(script=BITMAP_COUNTER)
        if gated:
            rig.context.add_init_script(script=BITMAP_GATE)
        rig.context.add_cookies([{
            "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
        if width is not None:
            rig.page.set_viewport_size({"width": width, "height": 900})
        wire = Wire(rig.page)
        if kind == "reset":
            cal.reset_to_calibration(rig)
        else:
            prepare_page(rig)
        rig.page.locator(BLOCK).wait_for(state="visible", timeout=cal.WAIT_MS)
        return rig, wire

    return open_at


def _values(page):
    return cal.field_values(page)


def _wait_status(page, text=None):
    page.wait_for_function(
        "(text) => { const e = document.querySelector('%s');"
        " return e && e.textContent.trim() !== '' && (!text || e.textContent.includes(text)); }"
        % STATUS, arg=text, timeout=cal.WAIT_MS)
    return " ".join(page.locator(STATUS).inner_text().replace(" ", " ").split())


# ---- the tracer path: the photo fills the fields and Save stores them ---------------------------


@pytest.mark.parametrize("kind", PAGES)
def test_a_photo_fills_the_four_fields_says_it_is_an_aid_and_save_stores_them(at_step, kind):
    rig, _wire = at_step(kind)
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")
    cal.fill(page, TYPED)

    page.locator(PHOTO).set_input_files(_file(_good_photo()))
    assert ENGLISH["proposed"] in _wait_status(page, ENGLISH["proposed"])

    assert _values(page) == EXPECTED
    assert page.locator(PHOTO).input_value() == "", "the chosen file is not kept in the input"
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)
    assert cal.stored(rig.server) == cal.M(*PHOTO_MARGINS)
    (line,) = cal.audit(rig.server)
    assert '"new": [40, 20, 44, 6]' in line["detail"]
    assert page.locator(BLOCK).is_hidden(), "the reader is detached when the step ends"


@pytest.mark.parametrize("name", sorted(FILES))
def test_a_photo_that_cannot_be_read_says_why_and_leaves_the_fields_as_they_were(at_step, name):
    rig, wire = at_step("prepare")
    page = rig.page
    cal.fill(page, TYPED)
    before = wire.mark()

    page.locator(PHOTO).set_input_files(FILES[name]())
    text = _wait_status(page)

    assert ENGLISH[name] in text, text
    assert _values(page) == TYPED
    assert page.locator("[id$=-photo-check]").count() == 0
    assert [r for r in wire.since(before) if r.method != "GET"] == []
    assert cal.stored(rig.server) is None


def test_a_refusal_says_the_same_on_the_reset_page(at_step):
    rig, _wire = at_step("reset")
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value !== ''")
    typed = _values(page)

    page.locator(PHOTO).set_input_files(FILES["format"]())

    assert ENGLISH["format"] in _wait_status(page)
    assert _values(page) == typed
    assert cal.stored(rig.server) is None


# ---- the photo goes nowhere -------------------------------------------------------------------


@pytest.mark.parametrize("kind", PAGES)
def test_no_request_carries_the_photo_and_save_posts_the_four_numbers_only(at_step, kind):
    rig, wire = at_step(kind)
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")
    file = _file(_good_photo())
    before = wire.mark()

    page.locator(PHOTO).set_input_files(file)
    _wait_status(page, ENGLISH["proposed"])
    page.wait_for_timeout(300)
    between = wire.since(before)
    with page.expect_request(
            lambda request: request.method == "POST" and "action=save" in (request.post_data or "")
    ) as sent:
        page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    # Until Save the page only polls the routes of its own state: a GET with no body.
    for request in between:
        path = urllib.parse.urlsplit(request.url).path
        assert request.method == "GET" and not request.post_data, (request.method, path)
        assert path.startswith("/fleet/prepare/"), path
    body = dict(urllib.parse.parse_qsl(sent.value.post_data))
    assert set(body) == SAVE_KEYS, sorted(body)
    assert body["action"] == "save"
    assert {side: body[side] for side in cal.SIDES} == EXPECTED
    for request in wire.requests:
        data = request.post_data_buffer or b""
        assert len(data) <= MAX_BODY_BYTES, (request.method, request.url, len(data))
        everything = data + request.url.encode("utf-8") + str(request.all_headers()).encode("utf-8")
        assert CANARY.encode("ascii") not in everything
        assert b"frame.jpg" not in data and b"image/jpeg" not in data
    assert rig.watch.page_errors == []


def test_the_file_input_has_no_name_and_no_form_around_it(at_step):
    rig, _wire = at_step("prepare")

    shape = rig.page.evaluate(
        "(selector) => { const input = document.querySelector(selector);"
        " return {name: input.getAttribute('name'), form: input.form === null,"
        " accept: input.accept}; }", PHOTO)

    assert shape == {"name": None, "form": True, "accept": "image/jpeg,image/png"}


# ---- one reader per frame ----------------------------------------------------------------------


def test_the_reader_is_detached_after_the_step_and_starts_clean_for_the_next_frame(at_step):
    rig, _wire = at_step("prepare")
    page = rig.page
    page.locator(PHOTO).set_input_files(_file(_good_photo()))
    _wait_status(page, ENGLISH["proposed"])
    assert page.evaluate("() => window.__bitmaps") == 1

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)
    assert page.locator(BLOCK).is_hidden()
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")
    page.evaluate("(mac) => window.__fakeChip.configure({mac})", SECOND_MAC)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare_registered(rig) == "done"
    cal.to_calibration(page)
    page.locator(BLOCK).wait_for(state="visible", timeout=cal.WAIT_MS)

    assert page.locator(STATUS).is_hidden() and page.locator(STATUS).inner_text() == ""
    assert _values(page) == cal.type_window_values(), "the step opens with its own numbers"
    page.locator(PHOTO).set_input_files(_file(_good_photo()))
    _wait_status(page, ENGLISH["proposed"])
    assert _values(page) == EXPECTED
    assert page.evaluate("() => window.__bitmaps") == 2, "one reading for one choice"


def test_a_photo_still_being_read_when_the_step_ends_fills_nothing(at_step):
    rig, _wire = at_step("prepare", gated=True)
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value !== ''")
    before = _values(page)
    page.locator(PHOTO).set_input_files(_file(_good_photo()))
    page.wait_for_function("() => typeof window.__release === 'function'")

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)
    page.evaluate("() => window.__release()")
    page.wait_for_function("() => window.__bitmaps === 1")
    page.wait_for_timeout(500)

    assert _values(page) == before != EXPECTED
    assert page.locator(STATUS).inner_text() == ""
    assert cal.stored(rig.server) is None


# ---- French ----------------------------------------------------------------------------------


def _plain(text):
    """`text` with every kind of space (the no-break ones French typography uses) as one space."""
    return " ".join(text.split())


@pytest.mark.parametrize("kind", PAGES)
def test_the_photo_messages_are_in_french_on_a_french_page(at_step, kind):
    rig, _wire = at_step(kind, lang="fr", width=390)
    page = rig.page
    words = french.MESSAGES

    page.locator(PHOTO).set_input_files(FILES["format"]())
    refusal = _plain(_wait_status(page))
    assert refusal == _plain("%s %s" % (
        words["frame_calibration.photo_title_refused"], words["frame_calibration.photo_format"]))
    assert refusal != ENGLISH["format"]
    assert page.locator("label[for=prepare-calibration-photo-choose]").inner_text() == (
        words["frame_calibration.photo"])

    page.locator(PHOTO).set_input_files(_file(_good_photo()))
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value === '40'",
        timeout=cal.WAIT_MS)
    assert _plain(page.locator(STATUS).inner_text()) == _plain("%s %s" % (
        words["frame_calibration.photo_title_read"], words["frame_calibration.photo_proposed"]))
    assert _no_overflow(page)


# ---- phone and desktop layout ------------------------------------------------------------------

_MEASURE_JS = """(selector) => {
  const step = document.querySelector(selector);
  const visible = (element) => element.getClientRects().length > 0
    && getComputedStyle(element).visibility !== "hidden";
  const shown = Array.from(step.querySelectorAll("*")).filter(visible);
  const boxes = shown.map((element) => element.getBoundingClientRect());
  const buttons = Array.from(step.querySelectorAll("button")).filter(visible);
  const fields = Array.from(step.querySelectorAll("input[type=number]")).filter(visible);
  const label = (field) => {
    const element = document.querySelector('label[for="' + field.id + '"]');
    return element && visible(element) ? element.textContent.trim() : "";
  };
  return {
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    left: Math.min(...boxes.map((box) => box.left)),
    right: Math.max(...boxes.map((box) => box.right)),
    buttons: buttons.map((button) => ({
      id: button.id, height: button.getBoundingClientRect().height,
      width: button.getBoundingClientRect().width})),
    fields: fields.map((field) => ({
      id: field.id, height: field.getBoundingClientRect().height, label: label(field)})),
    blocks: ["status", "photo", "fields"].map((name) => {
      const element = name === "photo" ? step.querySelector("[data-calibration-photo]")
        : document.getElementById("prepare-calibration-" + name);
      return {name, shown: element ? visible(element) : false};
    }),
  };
}"""
NARROW_TARGET_PX = 44
CONSOLE_FLOOR_PX = 960
CONSOLE_CONTROL_PX = 30


def _measure(page):
    return page.evaluate(_MEASURE_JS, cal.STEP)


def _no_overflow(page):
    measured = _measure(page)
    return (measured["scrollWidth"] <= measured["innerWidth"]
            and measured["left"] >= -0.5 and measured["right"] <= measured["innerWidth"] + 0.5)


@pytest.mark.parametrize("width", (390, 1440))
@pytest.mark.parametrize("kind", PAGES)
def test_the_step_fits_a_phone_and_a_desktop_window_with_big_enough_targets(
        at_step, kind, width):
    rig, _wire = at_step(kind, width=width)
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")

    measured = _measure(page)

    assert measured["scrollWidth"] <= measured["innerWidth"], measured
    assert measured["left"] >= -0.5 and measured["right"] <= measured["innerWidth"] + 0.5
    assert [block["name"] for block in measured["blocks"] if not block["shown"]] == []
    floor = NARROW_TARGET_PX if width < CONSOLE_FLOOR_PX else CONSOLE_CONTROL_PX
    ids = {button["id"] for button in measured["buttons"]}
    assert {"prepare-calibration-save", "prepare-calibration-skip",
            "prepare-calibration-photo-choose"} <= ids
    for button in measured["buttons"]:
        assert button["height"] >= floor, button
    assert [field["id"] for field in measured["fields"]] == [
        "prepare-calibration-" + side for side in cal.SIDES]
    for field in measured["fields"]:
        assert field["label"], field
        assert field["height"] >= floor, field


@pytest.mark.parametrize("kind", PAGES)
def test_the_whole_step_and_its_collapsed_line_fit_a_phone_in_french(at_step, kind):
    rig, _wire = at_step(kind, lang="fr", width=390)
    page = rig.page
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")
    assert _no_overflow(page)
    page.locator(PHOTO).set_input_files(FILES["marks"]())
    _wait_status(page)
    assert _no_overflow(page)
    for side in cal.SIDES:
        page.locator("#prepare-calibration-%s" % side).fill("500")
    page.click("#prepare-calibration-save")
    page.locator("#prepare-calibration-window-error, #prepare-calibration-left-error").first.wait_for(
        state="visible", timeout=cal.WAIT_MS)
    assert _no_overflow(page)
    cal.fill(page, {side: 10 for side in cal.SIDES})
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    prefs.set_request_prefs(lang="fr")
    saved = i18n.t(step_words.SCRIPT_TEXTS["calibration_saved"]) % (10, 10, 10, 10)
    assert page.locator("#prepare-calibration-summary").inner_text() == saved
    assert not saved.startswith("Calibrated")
    assert _no_overflow(page)
