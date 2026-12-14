# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the image-refresh stepper in its own tile of a frame's
settings, next to the wake interval: a - button, a read-only field and a +
button over one list that still posts. Shown at 15 minutes by default (there is no off), stepped, saved and
shown again in English and French, driven by keyboard, named, fitting at 360 px
and on a desktop, drawn like the wake-interval stepper, and a plain list
without script."""
import pytest

import fleet_console_support as fx
from server import device_config, device_dirs, fleet_db
from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_redraw_helpers import (
    BAR, IMAGE_TILE, SELECT, TILE, UNIT, VALUE, _SETTLED, _field, _hint, _open, _plain,
    _posted, _press, _save, _shown, _unit, _wake_texts)
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _no_js_page, _persist_without_js,
    seed_state_dir,
)

pytestmark = pytest.mark.browser

def _seeded_live_dir(server):
    """The directory of the seeded fleet's own "Orly frame", the one `_open` shows."""
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        row = fleet_db.get_device_by_mac(conn, fx.MAC_LIVE)
    finally:
        conn.close()
    return device_dirs.resolve_state_dir(
        server.state_dir, device_dirs.state_path_for(row["id"]))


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
        assert device_config.load_device_config(_seeded_live_dir(server))["redraw_interval_s"] == 3600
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
        assert device_config.load_device_config(_seeded_live_dir(server))["redraw_interval_s"] is None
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
  const shown = (el) => el.getClientRects().length > 0;
  const list = root.querySelector('.fleet-tile__ui > select');
  if (list && shown(list)) return {list: look(root.querySelector('[data-shown-value]')),
    stepper: [...root.querySelectorAll('.fleet-step')].filter(shown).length};
  const buttons = [...root.querySelectorAll('.fleet-step')];
  const field = root.querySelector('input.fleet-minutes');
  return {step: buttons.map(look), field: look(field)};
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_stepper_is_drawn_like_the_wake_interval_stepper(
        new_context, app_server_in_process, viewport, scheme):
    """From 960px both steppers are drawn alike; on a phone both are the same native list."""
    # A mid-list choice, so both buttons are enabled like the wake interval's.
    context, page = _open(new_context, app_server_in_process, viewport, "en", redraw_s=3600)
    try:
        page.emulate_media(color_scheme=scheme)
        page.wait_for_timeout(600)
        page.wait_for_function(_SETTLED, timeout=15000)
        wake = page.locator(TILE).evaluate(_LOOK)
        image = page.locator(IMAGE_TILE).evaluate(_LOOK)
        assert image == wake, (image, wake)
        assert ("list" in image) == (viewport["width"] < 960), image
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
        for target in (".fleet-stepper--choice", VALUE, SELECT, "#redraw-period-hint",
                       "label[for='redraw-period']"):
            if page.locator(target).is_hidden():
                continue  # the Console row hides the cost sentence
            box = page.locator(target).bounding_box()
            assert box["x"] >= card["x"] - 0.5, (target, box, card)
            assert box["x"] + box["width"] <= card["x"] + card["width"] + 0.5, (target, box, card)
        if viewport["width"] < 960:
            # A phone picks the period in its native list.
            assert page.locator(SELECT).bounding_box()["height"] >= 44 - 0.5
        else:
            field = page.locator(VALUE)
            assert field.evaluate("el => el.scrollWidth <= el.clientWidth")
            for button in page.locator("[data-choice-step]").all():
                assert button.bounding_box()["height"] >= tap_floor(page, 44) - 0.5
    finally:
        context.close()


_WIDEST_OPTION = """el => { const c = document.createElement('canvas').getContext('2d');
  const s = getComputedStyle(el); c.font = s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily;
  const room = el.getBoundingClientRect().width - parseFloat(s.paddingLeft)
    - parseFloat(s.paddingRight);
  return {room, widest: Math.max(...[...el.options].map((o) => c.measureText(o.text).width))}; }"""


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_longest_name_fits_the_field(new_context, app_server_in_process, lang):
    """The stepper's field from 960px shows every name whole."""
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        for _ in range(7):
            assert page.locator(VALUE).evaluate("el => el.scrollWidth <= el.clientWidth")
            _press(page, 1) if page.locator("[data-choice-step='1']").is_enabled() else None
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_longest_name_fits_the_phone_list(new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_MIN_SUPPORTED, lang)
    try:
        fit = page.locator(SELECT).evaluate(_WIDEST_OPTION)
        assert fit["widest"] <= fit["room"] + 0.5, fit
    finally:
        context.close()


def test_without_script_the_plain_list_is_shown_and_posts_the_choice(
        new_context, make_app_server):
    server = make_app_server(
        seed=seed_state_dir, fake_providers=True)
    base_url = server.base_url()
    route = "/fleet?frame=%s&tab=settings" % server.frame_id

    def read_back():
        return device_config.load_device_config(server.frame_dir).get("redraw_interval_s")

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
@pytest.mark.parametrize("viewport", [VIEWPORT_DESKTOP], ids=["1280"])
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
