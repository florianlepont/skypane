# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the image-refresh list in its own tile of a
frame's settings, next to the wake interval: shown off by default, changed, saved and shown again in
English and French, reachable by keyboard, named, and fitting at 360 px and on
a desktop."""
import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from server import device_config
from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _login,
)

pytestmark = pytest.mark.browser

_SETTLED = animation_settle.SETTLED
BAR = "[data-dirty-bar]"
SELECT = "#redraw-period"
TILE = ".fleet-tile:has(#wake-interval-m)"
IMAGE_TILE = ".fleet-tile:has(#redraw-period)"
WAKE_S = 600

TEXTS = {
    "en": {
        "label": "Image refresh", "off": "Off", "one_hour": "1 h",
        "wake_sentence": "A plane reaches the frame at most 10 min later.",
        "cost_sentence": (
            "A new plane appears at most 1 h later; a settings change at most 10 min later."),
        "wake_heading": "Wake interval",
    },
    "fr": {
        "label": "Rafraîchissement de l’image", "off": "Désactivé", "one_hour": "1 h",
        "wake_sentence": "Un avion apparaît sur le cadre au plus 10 min plus tard.",
        "cost_sentence": (
            "Un nouvel avion apparaît au plus tard après 1 h ; un changement de "
            "réglage au plus tard après 10 min."),
        "wake_heading": "Intervalle de réveil",
    },
}


def _plain(text):
    return " ".join(text.replace(" ", " ").split())


def _open(new_context, server, viewport, lang, redraw_s=None):
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(
        server.state_dir, wake_interval_s=WAKE_S, redraw_interval_s=redraw_s)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?tab=settings&frame=" + seed.live_id)
    page.wait_for_function(_SETTLED, timeout=15000)
    page.locator(SELECT).wait_for(state="visible")
    return context, page


def _selected_label(page):
    return page.locator(SELECT).evaluate("el => el.options[el.selectedIndex].text")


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


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_list_is_off_by_default_and_shows_today_s_sentence(
        new_context, app_server_in_process, lang):
    texts = TEXTS[lang]
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        assert _selected_label(page) == texts["off"]
        assert _hint(page) == texts["wake_sentence"]
        assert page.locator("label[for='redraw-period']").inner_text() == texts["label"]
        assert page.get_by_label(texts["label"]).count() == 1
        options = page.locator(SELECT + " option")
        assert options.count() == 8
        # The control sits in the image-refresh tile, not in the wake-interval one.
        assert page.locator(IMAGE_TILE + " " + SELECT).count() == 1
        assert page.locator(TILE + " " + SELECT).count() == 0
        assert page.locator(BAR).is_hidden()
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
        page.locator(SELECT).select_option("3600")
        page.locator(BAR).wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        with page.expect_navigation():
            page.locator(BAR + " .dirty-bar__save").click()
        page.locator(SELECT).wait_for(state="visible")
        assert device_config.load_device_config(server.state_dir)["redraw_interval_s"] == 3600
        page.reload()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert _plain(_selected_label(page)) == texts["one_hour"]
        assert _hint(page) == texts["cost_sentence"]
        # The card's own text is the same with a period set as with none.
        assert _wake_texts(page) == before
        assert texts["wake_heading"] in before[0]
    finally:
        context.close()


def test_choosing_off_again_removes_the_saved_period(new_context, app_server_in_process):
    server = app_server_in_process
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, "en", redraw_s=7200)
    try:
        assert _selected_label(page) == "2 h"
        page.locator(SELECT).select_option("off")
        page.locator(BAR).wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        with page.expect_navigation():
            page.locator(BAR + " .dirty-bar__save").click()
        page.locator(SELECT).wait_for(state="visible")
        assert device_config.load_device_config(server.state_dir)["redraw_interval_s"] is None
        assert _selected_label(page) == "Off"
        assert _hint(page) == TEXTS["en"]["wake_sentence"]
    finally:
        context.close()


def test_cancel_puts_the_saved_choice_back(new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, "en", redraw_s=900)
    try:
        page.locator(SELECT).select_option("43200")
        page.locator(BAR).wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        page.locator(BAR + " .dirty-bar__cancel").click()
        page.locator(BAR).wait_for(state="hidden")
        page.wait_for_function(
            "() => document.querySelector('#redraw-period').value === '900'", timeout=10000)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_list_is_reachable_by_keyboard_and_picks_a_choice_by_typing(
        new_context, app_server_in_process, lang):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        page.locator("#wake-interval-m").focus()
        reached = False
        for _ in range(12):
            page.keyboard.press("Tab")
            if page.evaluate("() => document.activeElement && document.activeElement.id") == (
                    "redraw-period"):
                reached = True
                break
        assert reached, "the redraw list is not in the keyboard order after the minutes field"
        # Typing the start of a choice's name picks it on a closed list.
        page.keyboard.type("3")
        assert page.locator(SELECT).input_value() == "1800"
        page.locator(BAR).wait_for(state="visible")
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_list_and_its_sentence_fit_inside_their_tile(
        new_context, app_server_in_process, viewport, lang):
    context, page = _open(
        new_context, app_server_in_process, viewport, lang, redraw_s=10800)
    try:
        assert page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        ) <= 0
        card = page.locator(IMAGE_TILE).bounding_box()
        for target in (SELECT, "#redraw-period-hint", "label[for='redraw-period']"):
            box = page.locator(target).bounding_box()
            assert box["x"] >= card["x"] - 0.5, (target, box, card)
            assert box["x"] + box["width"] <= card["x"] + card["width"] + 0.5, (target, box, card)
        assert page.locator(SELECT).bounding_box()["height"] >= tap_floor(page, 44) - 0.5
    finally:
        context.close()
