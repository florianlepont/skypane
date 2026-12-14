# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof that the wake interval and the image refresh of a frame's settings are two
separate settings, each in its own tile with its own heading, caption and hint, at 360, 768 and
1280 px (a phone, a tablet and the Console), in English and French."""
import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from server import device_config
from companion.browser.test_browser_ux_helpers import _login

pytestmark = pytest.mark.browser

_SETTLED = animation_settle.SETTLED
WAKE_TILE = ".fleet-tile:has(#wake-interval-m)"
IMAGE_TILE = ".fleet-tile:has(#redraw-period)"
SELECT = "#redraw-period-value"
WIDTHS = [(360, "360"), (768, "768"), (1280, "1280")]

TEXTS = {
    "en": {
        "wake": "How often the frame connects to the server", "image": "Image refresh",
        "image_caption": "Choose how long a picture is kept before it is redrawn. "
                         "The frame still connects to the server as often as set above.",
    },
    "fr": {
        "wake": "Fréquence de connexion au serveur", "image": "Actualisation",
        "image_caption": "Choisissez au bout de combien de temps l’image est redessinée. "
                         "Le cadre se connecte toujours au serveur à la fréquence réglée plus haut.",
    },
}


def _plain(text):
    return " ".join(text.replace(" ", " ").split())


def _open(new_context, server, width, lang, redraw_s=None):
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(
        server.state_dir, wake_interval_s=600, redraw_interval_s=redraw_s)
    context = new_context(viewport={"width": width, "height": 900})
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/fleet?tab=settings&frame=" + seed.live_id))
    page.wait_for_function(_SETTLED, timeout=15000)
    page.locator(IMAGE_TILE).wait_for(state="visible")
    return context, page


def _box(page, selector):
    return page.locator(selector).first.bounding_box()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("width,name", WIDTHS, ids=[w[1] for w in WIDTHS])
def test_the_wake_interval_and_the_image_refresh_are_two_tiles(
        new_context, app_server_in_process, width, name, lang):
    texts = TEXTS[lang]
    context, page = _open(new_context, app_server_in_process, width, lang)
    try:
        assert page.locator(WAKE_TILE).count() == 1
        assert page.locator(IMAGE_TILE).count() == 1
        # Two different elements: neither holds the other's control.
        assert page.locator(WAKE_TILE + " " + SELECT).count() == 0
        assert page.locator(IMAGE_TILE + " #wake-interval-m").count() == 0
        assert page.evaluate(
            "([a, b]) => document.querySelector(a) !== document.querySelector(b)",
            [WAKE_TILE, IMAGE_TILE])
        assert page.locator(WAKE_TILE + " .fleet-tile__label").inner_text().strip() == texts["wake"]
        assert page.locator(IMAGE_TILE + " .fleet-tile__label").inner_text().strip() == texts["image"]
        # The control is named by the tile's own heading: the stepper's field, or on a phone the
        # native list that stands in for the stepper.
        role = "spinbutton" if width >= 960 else "combobox"
        assert page.get_by_role(role, name=texts["image"]).count() == 1
        assert page.locator(IMAGE_TILE + " .fleet-tile__icon svg").count() == 1
        caption = page.locator(IMAGE_TILE + " .fleet-tile__meta").inner_text()
        assert _plain(caption) == texts["image_caption"]
        # Each tile carries its own sentence.
        assert page.locator(WAKE_TILE + " #wake-interval-hint").count() == 1
        assert page.locator(IMAGE_TILE + " #redraw-period-hint").count() == 1
        assert page.locator(WAKE_TILE + " #redraw-period-hint").count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("width,name", WIDTHS, ids=[w[1] for w in WIDTHS])
def test_the_two_tiles_are_stacked_whole_and_drawn_alike(
        new_context, app_server_in_process, width, name, lang):
    context, page = _open(new_context, app_server_in_process, width, lang, redraw_s=10800)
    try:
        assert page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        ) <= 0
        wake, image = _box(page, WAKE_TILE), _box(page, IMAGE_TILE)
        # The image refresh is the next block under the wake interval and does not overlap it.
        assert image["y"] >= wake["y"] + wake["height"] - 0.5, (wake, image)
        assert abs(image["x"] - wake["x"]) <= 0.5 and abs(image["width"] - wake["width"]) <= 0.5
        for tile, controls in ((WAKE_TILE, ("#wake-interval-m",)),
                               (IMAGE_TILE, (SELECT, "#redraw-period-hint"))):
            outer = _box(page, tile)
            for target in controls:
                # The Console's one-line rows hide the cost sentence.
                if page.locator(tile + " " + target).is_hidden():
                    continue
                box = _box(page, tile + " " + target)
                assert box["x"] >= outer["x"] - 0.5, (target, box, outer)
                assert box["x"] + box["width"] <= outer["x"] + outer["width"] + 0.5, (target, box, outer)
                assert box["y"] >= outer["y"] - 0.5, (target, box, outer)
                assert box["y"] + box["height"] <= outer["y"] + outer["height"] + 0.5, (target, box, outer)
        style = """sel => { const s = getComputedStyle(document.querySelector(sel));
            return [s.paddingTop, s.paddingLeft, s.borderRadius, s.backgroundColor,
                    s.boxShadow, s.borderTopWidth, s.display]; }"""
        assert page.evaluate(style, WAKE_TILE) == page.evaluate(style, IMAGE_TILE)
        head = """sel => { const el = document.querySelector(sel + ' .fleet-tile__label');
            const s = getComputedStyle(el);
            return [s.fontSize, s.fontWeight, s.color]; }"""
        assert page.evaluate(head, WAKE_TILE) == page.evaluate(head, IMAGE_TILE)
    finally:
        context.close()


@pytest.mark.parametrize("width,name", WIDTHS, ids=[w[1] for w in WIDTHS])
def test_the_wake_tile_no_longer_holds_the_image_refresh_controls(
        new_context, app_server_in_process, width, name):
    context, page = _open(new_context, app_server_in_process, width, "en")
    try:
        assert page.locator(WAKE_TILE + " label[for='redraw-period']").count() == 0
        # The phone's own list of wake intervals is the only list in the wake tile.
        assert page.locator(WAKE_TILE + " select:not([data-minutes-menu])").count() == 0
        # The wake tile keeps its stepper and its range sentence, with no preset shortcuts.
        assert page.locator(WAKE_TILE + " .fleet-stepper").count() == 1
        assert page.locator(WAKE_TILE + " .fleet-presets").count() == 0
        assert _plain(page.locator(WAKE_TILE + " #wake-interval-hint").text_content()).startswith(
            "1 to 60 min")
    finally:
        context.close()


def test_the_image_refresh_follows_the_wake_interval_in_the_keyboard_order(
        new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, 1280, "en")
    try:
        page.locator("#wake-interval-m").focus()
        reached = False
        for _ in range(12):
            page.keyboard.press("Tab")
            if page.evaluate("() => document.activeElement && document.activeElement.id") == (
                    "redraw-period-value"):
                reached = True
                break
        assert reached
    finally:
        context.close()
