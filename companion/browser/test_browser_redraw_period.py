# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the image-refresh stepper in its own tile of a frame's
settings, next to the wake interval: a - button, a read-only field and a +
button over one list that still posts. Shown at 15 minutes by default (there is no off), stepped, saved and
shown again in English and French, driven by keyboard, named, fitting at 360 px
and on a desktop, drawn like the wake-interval stepper, and a plain list
without script."""
import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from server import device_config
from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _login, _no_js_page, _persist_without_js,
    seed_state_dir,
)

pytestmark = pytest.mark.browser

_SETTLED = animation_settle.SETTLED
BAR = "[data-dirty-bar]"
SELECT = "#redraw-period"  # the list that posts
VALUE = "#redraw-period-value"  # the stepper's field
TILE = ".fleet-tile:has(#wake-interval-m)"
IMAGE_TILE = ".fleet-tile:has(#redraw-period)"
WAKE_S = 600

TEXTS = {
    "en": {
        "label": "Image refresh", "default": "15 min", "one_hour": "1 h",
        "default_sentence": (
            "A new plane appears at most 15 min later; a settings change at most 10 min later."),
        "cost_sentence": (
            "A new plane appears at most 1 h later; a settings change at most 10 min later."),
        "wake_heading": "How often the frame connects to the server",
    },
    "fr": {
        "label": "Actualisation", "default": "15 min", "one_hour": "1 h",
        "default_sentence": (
            "Un nouvel avion apparaît au plus tard après 15 min ; un changement de "
            "réglage au plus tard après 10 min."),
        "cost_sentence": (
            "Un nouvel avion apparaît au plus tard après 1 h ; un changement de "
            "réglage au plus tard après 10 min."),
        "wake_heading": "Fréquence de connexion au serveur",
    },
}


def _plain(text):
    return " ".join(text.replace(" ", " ").split())


def _open(new_context, server, viewport, lang, redraw_s=None, debug_until_s=None):
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(
        server.state_dir, wake_interval_s=WAKE_S, redraw_interval_s=redraw_s,
        redraw_debug_until_s=debug_until_s)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?tab=settings&frame=" + seed.live_id)
    page.wait_for_function(_SETTLED, timeout=15000)
    page.locator(VALUE).wait_for(state="visible")
    return context, page


UNIT = IMAGE_TILE + " [data-choice-unit]"


def _field(page):
    """What the field itself holds: the number alone."""
    return page.locator(VALUE).input_value()


def _unit(page):
    return page.locator(UNIT).inner_text()


def _shown(page):
    """The choice as a person reads it: the field's number, then the unit after the field."""
    return _field(page) + " " + _unit(page)


def _posted(page):
    return page.locator(SELECT).input_value()


def _press(page, name, times=1):
    for _ in range(times):
        page.locator("[data-choice-step='%d']" % name).click()


def _hint(page):
    return _plain(page.locator("#redraw-period-hint").inner_text())


def _wake_texts(page):
    """The wake-interval tile's own text."""
    return page.locator(TILE).evaluate(
        """tile => {
            const own = [];
            for (const el of tile.querySelectorAll(
                    '.fleet-tile__label, .fleet-tile__value, .fleet-tile__meta,'
                    + ' #wake-interval-hint')) {
                own.push(el.innerText.replace(/\\s+/g, ' ').trim());
            }
            return own;
        }""")


def _save(page):
    page.locator(BAR).wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)
    with page.expect_navigation():
        page.locator(BAR + " .dirty-bar__save").click()
    page.locator(VALUE).wait_for(state="visible")


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_field_is_15_minutes_by_default_and_says_what_that_costs(
        new_context, app_server_in_process, lang):
    texts = TEXTS[lang]
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        assert _plain(_shown(page)) == texts["default"]
        assert _posted(page) == "900"
        assert _hint(page) == texts["default_sentence"]
        assert page.locator("label[for='redraw-period']").inner_text() == texts["label"]
        assert page.get_by_role("spinbutton", name=texts["label"]).count() == 1
        assert page.get_by_role("combobox", name=texts["label"]).count() == 0
        # An administrator also walks the two debugging periods below 15 minutes.
        assert page.locator(SELECT + " option").count() == 9
        assert page.locator(SELECT).is_hidden()
        # The control sits in the image-refresh tile, not in the wake-interval one.
        assert page.locator(IMAGE_TILE + " " + VALUE).count() == 1
        assert page.locator(TILE + " " + VALUE).count() == 0
        assert page.locator(BAR).is_hidden()
        assert page.locator("[data-choice-step='-1']").is_enabled()
        assert page.locator("[data-choice-step='1']").is_enabled()
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_buttons_walk_the_choices_in_order_and_stop_at_both_ends(
        new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        walked = []
        for _ in range(6):
            _press(page, 1)
            walked.append(_posted(page))
        assert walked == ["1800", "3600", "7200", "10800", "21600", "43200"]
        assert _plain(_shown(page)) == "12 h"
        assert page.locator("[data-choice-step='1']").is_disabled()
        # The focus is not lost when the pressed button disables itself.
        assert page.evaluate("() => document.activeElement.id") == "redraw-period-value"
        _press(page, -1, 6)
        assert _posted(page) == "900" and _plain(_shown(page)) == TEXTS[lang]["default"]
        _press(page, -1, 2)
        assert _posted(page) == "120"
        assert page.locator("[data-choice-step='-1']").is_disabled()
        assert page.locator("[data-choice-step='1']").is_enabled()
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_field_is_a_spinbutton_that_says_its_choice_and_announces_changes(
        new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        field = page.locator(VALUE)
        assert field.get_attribute("role") == "spinbutton"
        assert field.get_attribute("readonly") is not None
        assert [field.get_attribute("aria-valuemin"), field.get_attribute("aria-valuemax"),
                field.get_attribute("aria-valuenow")] == ["0", "8", "2"]
        assert _plain(field.get_attribute("aria-valuetext")) == TEXTS[lang]["default"]
        _press(page, 1, 2)
        assert field.get_attribute("aria-valuenow") == "4"
        assert _plain(field.get_attribute("aria-valuetext")) == "1 h"
        live = page.locator("[data-choice-live]")
        assert live.get_attribute("role") == "status"
        assert _plain(live.inner_text()) == "1 h" or _plain(live.text_content()) == "1 h"
        for button in page.locator("[data-choice-step]").all():
            assert button.get_attribute("aria-label")
    finally:
        context.close()


def test_the_keys_step_and_jump_like_a_spinbutton(new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, "en")
    try:
        page.locator(VALUE).focus()
        for key, expected in (
                ("ArrowUp", "1800"), ("ArrowUp", "3600"), ("ArrowDown", "1800"),
                ("End", "43200"), ("ArrowUp", "43200"), ("Home", "120"),
                ("ArrowDown", "120"), ("ArrowUp", "300"), ("ArrowUp", "900")):
            page.keyboard.press(key)
            assert _posted(page) == expected, key
        assert _shown(page) == "15 min"
        page.keyboard.press("ArrowUp")
        page.locator(BAR).wait_for(state="visible")
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_chosen_period_is_saved_and_shown_again_with_the_honest_sentence(
        new_context, app_server_in_process, lang):
    server = app_server_in_process
    texts = TEXTS[lang]
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, lang)
    try:
        before = _wake_texts(page)
        _press(page, 1, 2)
        _save(page)
        assert device_config.load_device_config(server.state_dir)["redraw_interval_s"] == 3600
        page.reload()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert _plain(_shown(page)) == texts["one_hour"]
        assert _hint(page) == texts["cost_sentence"]
        # The card's own text is the same with a period set as with none.
        assert _wake_texts(page) == before
        assert texts["wake_heading"] in before[0]
    finally:
        context.close()


def test_choosing_the_default_again_removes_the_saved_period(new_context, app_server_in_process):
    server = app_server_in_process
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, "en", redraw_s=7200)
    try:
        assert _shown(page) == "2 h"
        _press(page, -1, 3)
        assert _shown(page) == "15 min"
        _save(page)
        assert device_config.load_device_config(server.state_dir)["redraw_interval_s"] is None
        assert _shown(page) == "15 min"
        assert _hint(page) == TEXTS["en"]["default_sentence"]
    finally:
        context.close()


def test_cancel_puts_the_saved_choice_back(new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, "en", redraw_s=1800)
    try:
        _press(page, 1, 5)
        assert _shown(page) == "12 h"
        page.locator(BAR).wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        page.locator(BAR + " .dirty-bar__cancel").click()
        page.locator(BAR).wait_for(state="hidden")
        page.wait_for_function(
            "() => document.querySelector('#redraw-period').value === '1800'"
            " && document.querySelector('#redraw-period-value').value === '30'"
            " && !document.querySelector('[data-choice-step=\\'1\\']').disabled", timeout=10000)
        assert page.locator("[data-choice-step='-1']").is_enabled()
        assert page.locator("[data-choice-step='1']").is_enabled()
    finally:
        context.close()


def test_the_field_is_reached_by_keyboard_after_the_wake_interval_controls(
        new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, "en")
    try:
        page.locator("#wake-interval-m").focus()
        reached = False
        for _ in range(12):
            page.keyboard.press("Tab")
            if page.evaluate("() => document.activeElement && document.activeElement.id") == (
                    "redraw-period-value"):
                reached = True
                break
        assert reached, "the redraw field is not in the keyboard order after the minutes field"
    finally:
        context.close()


_LOOK = """root => {
  const look = (el) => { const s = getComputedStyle(el); const r = el.getBoundingClientRect();
    return [s.fontSize, s.fontWeight, s.borderRadius, s.borderTopWidth, s.color,
            s.backgroundColor, Math.round(r.height)]; };
  const buttons = [...root.querySelectorAll('.fleet-step')];
  const field = root.querySelector('input.fleet-minutes');
  return {step: buttons.map(look), field: look(field)};
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_stepper_is_drawn_like_the_wake_interval_stepper(
        new_context, app_server_in_process, viewport, scheme):
    # A mid-list choice, so both buttons are enabled like the wake interval's.
    context, page = _open(new_context, app_server_in_process, viewport, "en", redraw_s=3600)
    try:
        page.emulate_media(color_scheme=scheme)
        page.wait_for_timeout(600)
        page.wait_for_function(_SETTLED, timeout=15000)
        wake = page.locator(TILE).evaluate(_LOOK)
        image = page.locator(IMAGE_TILE).evaluate(_LOOK)
        assert image["step"] == wake["step"], (image, wake)
        assert image["field"] == wake["field"], (image, wake)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_stepper_and_its_sentence_fit_inside_their_tile(
        new_context, app_server_in_process, viewport, lang):
    context, page = _open(
        new_context, app_server_in_process, viewport, lang, redraw_s=10800)
    try:
        assert page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        ) <= 0
        card = page.locator(IMAGE_TILE).bounding_box()
        for target in (".fleet-stepper--choice", VALUE, "#redraw-period-hint",
                       "label[for='redraw-period']"):
            if viewport["width"] >= 960 and page.locator(target).is_hidden():
                continue  # the Console row hides the cost sentence
            box = page.locator(target).bounding_box()
            assert box["x"] >= card["x"] - 0.5, (target, box, card)
            assert box["x"] + box["width"] <= card["x"] + card["width"] + 0.5, (target, box, card)
        field = page.locator(VALUE)
        assert field.evaluate("el => el.scrollWidth <= el.clientWidth")
        for button in page.locator("[data-choice-step]").all():
            assert button.bounding_box()["height"] >= tap_floor(page, 44) - 0.5
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_longest_name_fits_the_field(new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_MIN_SUPPORTED, lang)
    try:
        for _ in range(7):
            assert page.locator(VALUE).evaluate("el => el.scrollWidth <= el.clientWidth")
            _press(page, 1) if page.locator("[data-choice-step='1']").is_enabled() else None
    finally:
        context.close()


def test_without_script_the_plain_list_is_shown_and_posts_the_choice(
        new_context, make_app_server):
    server = make_app_server(seed=seed_state_dir, fake_providers=True)
    base_url = server.base_url()
    route = "/fleet?frame=live&tab=settings"

    def read_back():
        return device_config.load_device_config(server.tmpdir).get("redraw_interval_s")

    with _no_js_page(new_context, base_url, route, viewport=VIEWPORT_MIN_SUPPORTED) as page:
        assert page.locator(SELECT).is_visible()
        assert page.locator(".fleet-stepper--choice").is_hidden()
    result = _persist_without_js(
        new_context, base_url, route, "redraw_interval_s", "7200", read_back,
        viewport=VIEWPORT_MIN_SUPPORTED, shows_back=False)
    assert str(result["stored"]) == "7200", result


_NUMBERS = ["15", "30", "1", "2", "3", "6", "12"]
_UNITS = {"en": ["min", "min", "h", "h", "h", "h", "h"], "fr": ["min", "min", "h", "h", "h", "h", "h"]}


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_field_holds_only_the_number_and_the_unit_follows_it_outside_the_field(
        new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        for index in range(7):
            assert _field(page) == _NUMBERS[index]
            assert _unit(page) == _UNITS[lang][index]
            assert page.locator(VALUE).get_attribute("aria-valuenow") == str(index + 2)
            full = page.locator(VALUE).get_attribute("aria-valuetext")
            assert _plain(full) == _NUMBERS[index] + " " + _UNITS[lang][index]
            field_box = page.locator(VALUE).bounding_box()
            unit_box = page.locator(UNIT).bounding_box()
            assert unit_box["x"] >= field_box["x"] + field_box["width"] - 0.5
            assert page.locator(VALUE).evaluate("el => el.scrollWidth <= el.clientWidth")
            if index < 6:
                _press(page, 1)
        assert page.locator("[data-choice-live]").inner_text() == page.locator(
            VALUE).get_attribute("aria-valuetext")
    finally:
        context.close()


_UNIT_LOOK = """root => { const u = root.querySelector('.fleet-unit'); const s = getComputedStyle(u);
  const f = root.querySelector('input.fleet-minutes').getBoundingClientRect();
  const r = u.getBoundingClientRect();
  return {size: s.fontSize, color: s.color, weight: s.fontWeight, gap: Math.round(r.left - f.right),
          width: Math.round(f.width), height: Math.round(f.height)}; }"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_unit_and_the_field_are_drawn_like_the_wake_intervals(
        new_context, app_server_in_process, viewport, scheme):
    context, page = _open(new_context, app_server_in_process, viewport, "en", redraw_s=3600)
    try:
        page.emulate_media(color_scheme=scheme)
        page.wait_for_timeout(600)
        page.wait_for_function(_SETTLED, timeout=15000)
        wake = page.locator(TILE).evaluate(_UNIT_LOOK)
        image = page.locator(IMAGE_TILE).evaluate(_UNIT_LOOK)
        assert image == wake, (image, wake)
    finally:
        context.close()
