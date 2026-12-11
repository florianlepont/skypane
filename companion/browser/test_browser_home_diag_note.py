# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the plain-language note on Home: at 320 and 390 px, in both
languages and both explicit themes, the note is visible between the title block and the flight
card, wraps without clipping or a horizontal scroll, keeps 4.5:1 contrast, and a healthy frame
shows nothing."""
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
from skypane_default_frame import frame_dir
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, _assert_no_page_overflow, _login, _set_ui_theme, seed_state_dir)

pytestmark = pytest.mark.browser

NOTE = ".home-diag"
VIEWPORTS = (
    ("320", {"width": 320, "height": 740}),
    ("390", {"width": 390, "height": 844}),
)
WCAG_AA_NORMAL_TEXT = 4.5
WIFI_HEADER = "v=1;wr=15;ch=6;hi=41234;hp=7340031"
SENTENCE = {
    "en": "Your frame had trouble joining your Wi-Fi network in the last few days.",
    "fr": "Votre cadre a eu du mal à rejoindre votre réseau Wi-Fi ces derniers jours.",
}


def _minute_ago():
    moment = datetime.now(timezone.utc) - timedelta(minutes=1)
    return moment.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _seed_with(header):
    def seed(state_dir):
        seed_state_dir(state_dir)
        diag_seed.seed_report(frame_dir(state_dir), _minute_ago(), header, battery_mv=3900)
    return seed


@pytest.fixture(scope="module")
def trouble(module_app_server_factory):
    return module_app_server_factory(seed=_seed_with(WIFI_HEADER), fake_providers=True)


@pytest.fixture(scope="module")
def healthy(module_app_server_factory):
    return module_app_server_factory(
        seed=_seed_with(diag_seed.HEALTHY_HEADER), fake_providers=True)


def _open(new_context, server, viewport, lang="en", theme="light"):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/"))
    page.locator(".home").wait_for(state="visible")
    _set_ui_theme(page, theme)
    return context, page


def _luminance(rgb):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (channel(v) for v in rgb[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ink_contrast(locator):
    """Contrast of an element's text from its computed colours: the text colour composited over
    the stack of backgrounds behind it, the page's own paint under them."""
    layers = locator.evaluate(
        """e => {
            const parse = c => {
                const n = (c.match(/[\\d.]+/g) || []).map(Number);
                // color-mix() resolves to color(srgb r g b / a) with channels in 0..1.
                return c.startsWith('color(') ? n.map((v, i) => (i < 3 ? v * 255 : v)) : n;
            };
            const out = [parse(getComputedStyle(e).color)];
            for (let n = e; n; n = n.parentElement) {
                const bg = parse(getComputedStyle(n).backgroundColor);
                if (bg.length === 3) bg.push(1);
                if (bg.length === 4 && bg[3] > 0) out.push(bg);
            }
            return out;
        }""")
    text, backgrounds = layers[0], layers[1:]
    surface = [255.0, 255.0, 255.0]
    for red, green, blue, alpha in reversed(backgrounds):
        surface = [alpha * c + (1 - alpha) * s for c, s in zip((red, green, blue), surface)]
    alpha = text[3] if len(text) == 4 else 1.0
    ink = [alpha * c + (1 - alpha) * s for c, s in zip(text[:3], surface)]
    light, dark = sorted((_luminance(ink), _luminance(surface)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_note_wraps_and_fits_a_phone(new_context, trouble, viewport, lang, theme):
    context, page = _open(new_context, trouble, viewport, lang, theme)
    try:
        where = "home note %d/%s/%s" % (viewport["width"], lang, theme)
        note = page.locator(NOTE)
        note.wait_for(state="visible")
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        assert note.locator(".toast__title").inner_text() == SENTENCE[lang]
        box = note.bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= viewport["width"] + 0.5, (where, box)
        # The sentence is longer than one line at a phone width: it wraps.
        title_height = note.locator(".toast__title").bounding_box()["height"]
        line = page.evaluate(
            "e => parseFloat(getComputedStyle(e).lineHeight)",
            note.locator(".toast__title").element_handle())
        assert title_height > line * 1.5, (where, title_height, line)
        clipped = page.evaluate(
            """sel => [...document.querySelectorAll(sel + ' *:not(.visually-hidden)')]
                .filter(e => e.scrollWidth > e.clientWidth + 1)
                .map(e => e.className + ': ' + e.textContent.trim())""",
            NOTE)
        assert not clipped, (where, clipped)
        for part in (".toast__title", ".home-notice__tip"):
            ratio = _ink_contrast(note.locator(part))
            assert ratio >= WCAG_AA_NORMAL_TEXT, (where, part, ratio)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_note_keeps_the_page_order(new_context, trouble, lang):
    context, page = _open(new_context, trouble, VIEWPORTS[0][1], lang)
    try:
        tops = page.evaluate(
            """() => ['section[aria-labelledby="home-frame-state"]', '.home-diag',
                      'section[aria-labelledby="home-flight"]']
                .map(s => document.querySelector(s).getBoundingClientRect().top)""")
        assert tops == sorted(tops) and len(set(tops)) == 3, tops
        gap = page.evaluate(
            """() => {
                const note = document.querySelector('.home-diag').getBoundingClientRect();
                const card = document.querySelector(
                    'section[aria-labelledby="home-flight"]').getBoundingClientRect();
                return card.top - note.bottom;
            }""")
        assert gap >= 8, gap
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_a_healthy_frame_shows_no_note(new_context, healthy, lang):
    context, page = _open(new_context, healthy, VIEWPORTS[0][1], lang)
    try:
        assert page.locator(NOTE).count() == 0
        assert not _assert_no_page_overflow(page, "healthy home", 320)
    finally:
        context.close()
