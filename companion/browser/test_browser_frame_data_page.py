# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the frame-data disclosure page: opened by a plain signed-in person at
320, 390 and 1440 px in English and French and both explicit themes, its six groups are visible,
nothing overflows the page, no row's text is cut off or leaves the viewport, and the page has
exactly one h1."""
import pytest

from companion import auth
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, _assert_no_page_overflow, _set_ui_theme, seed_state_dir)
from companion_app_server import session_cookie_for_state_dir

pytestmark = pytest.mark.browser

PAGE = "/frame-data"
VIEWPORTS = (
    ("320", {"width": 320, "height": 740}),
    ("390", {"width": 390, "height": 844}),
    ("1440", {"width": 1440, "height": 900}),
)
GROUPS = {
    "en": ["Sent at every wake", "Health report (frames with newer software)",
           "What is sent with your message", "Never sent",
           "Who can see it", "Copies and logs"],
    "fr": ["Envoyé à chaque réveil", "Rapport de santé (cadres avec un logiciel récent)",
           "Ce qui est envoyé avec votre message", "Jamais envoyé", "Qui peut le voir", "Copies et journaux"],
}
USER_EMAIL = "plain-user@example.test"


def _seed_frame(state_dir):
    seed_state_dir(state_dir)


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=_seed_frame, fake_providers=True)


def _open(new_context, server, viewport, lang, theme):
    context = new_context(viewport=viewport)
    pair = session_cookie_for_state_dir(server.state_dir, USER_EMAIL, "user")
    name, value = pair.split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": server.base_url(), "httpOnly": True,
         "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    page.goto(server.url(PAGE))
    page.locator("h1").wait_for(state="visible")
    _set_ui_theme(page, theme)
    return context, page


_CUT_OFF = """() => [...document.querySelectorAll('main .row__text')].flatMap(text => {
    const out = [];
    const box = text.getBoundingClientRect();
    if (box.left < -0.5 || box.right > window.innerWidth + 0.5) out.push('outside: ' + text.textContent.trim());
    for (const part of text.children) {
        if (part.scrollWidth > part.clientWidth + 1 || part.scrollHeight > part.clientHeight + 1)
            out.push('cut off: ' + part.textContent.trim());
    }
    return out;
})"""


_ICON_FACTS = """() => {
    const out = [];
    const width = window.innerWidth;
    for (const chip of document.querySelectorAll('main .row__chip')) {
        const box = chip.getBoundingClientRect();
        const text = chip.parentElement.querySelector('.row__text').getBoundingClientRect();
        const glyph = chip.querySelector('svg').getBoundingClientRect();
        if (box.width < 31.5 || box.height < 31.5) out.push('chip too small: ' + box.width);
        if (box.left < -0.5 || box.right > width + 0.5) out.push('chip outside');
        if (box.right > text.left + 0.5) out.push('chip overlaps text');
        if (glyph.left < box.left - 0.5 || glyph.right > box.right + 0.5) out.push('glyph clipped');
        if (glyph.width < 10 || glyph.height < 10) out.push('glyph missing');
    }
    for (const label of document.querySelectorAll('main h2.section-label--icon')) {
        const box = label.getBoundingClientRect();
        const glyph = label.querySelector('svg').getBoundingClientRect();
        if (glyph.width < 10 || glyph.left < box.left - 0.5 || glyph.right > box.right + 0.5)
            out.push('heading glyph: ' + label.textContent.trim());
        if (label.scrollWidth > label.clientWidth + 1) out.push('heading clipped: ' + label.textContent.trim());
    }
    return out;
}"""


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_page_fits_and_shows_every_group(new_context, server, viewport, lang, theme):
    context, page = _open(new_context, server, viewport, lang, theme)
    try:
        where = "frame-data %d/%s/%s" % (viewport["width"], lang, theme)
        assert page.locator("h1").count() == 1
        headings = page.locator("main section.group-block h2")
        assert headings.all_inner_texts() == GROUPS[lang]
        for index in range(headings.count()):
            assert headings.nth(index).is_visible(), (where, index)
        rows = page.locator("main li.row")
        assert rows.count() >= 25
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        assert page.evaluate(_CUT_OFF) == [], where
        assert page.evaluate(_ICON_FACTS) == [], where
        assert page.locator("main .row__chip svg").count() == rows.count()
        assert page.locator("main h2.section-label--icon svg").count() == 6
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_way_back_to_account_is_a_visible_link(new_context, server, lang):
    context, page = _open(new_context, server, VIEWPORTS[0][1], lang, "light")
    try:
        link = page.locator("main a.text-link[href='/account']")
        assert link.is_visible()
        assert link.bounding_box()["height"] >= 44
    finally:
        context.close()


def test_the_cut_off_probe_reports_a_clipped_label(new_context, server):
    context, page = _open(new_context, server, VIEWPORTS[0][1], "en", "light")
    try:
        assert page.evaluate(_CUT_OFF) == []
        page.evaluate(
            "() => { const label = document.querySelector('main .row__label');"
            " label.textContent = 'word '.repeat(80);"
            " label.style.cssText = 'display:block;white-space:nowrap;overflow:hidden;width:90px'; }")
        assert any(line.startswith("cut off") for line in page.evaluate(_CUT_OFF))
    finally:
        context.close()
