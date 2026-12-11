# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the page title and its spacing on phones: every page has exactly one <h1>
at every supported width (Home's is visually hidden: its visible title is the frame state headline),
and on a phone the title sits at most PHONE_TITLE_GAP_MAX below the
app bar, so the top of the page does not waste vertical space."""
import pytest

from companion import auth
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, VIEWPORT_PHONE, _assert_no_page_overflow, _login,
    seed_state_dir,
)
from companion.browser.test_browser_console_helpers import on_console_desktop

pytestmark = pytest.mark.browser

ROUTES = (
    "/", "/display", "/flights", "/airlines", "/fleet?frame={frame}&view=battery",
    "/fleet?frame={frame}&tab=settings", "/update")
# Distance from the bottom of the app bar (or of the space strip under it) to the top of the title: 16px bar margin + 16px
# content padding.
PHONE_TITLE_GAP_MAX = 32


def _seed_frame(state_dir):
    """The shared seed, written into the default frame's own directory."""
    seed_state_dir(state_dir)


def _title_state(page):
    return page.evaluate(
        """() => {
            const all = document.querySelectorAll('h1');
            const h1 = all[0];
            const box = h1.getBoundingClientRect();
            const bar = document.querySelector('.site-header').getBoundingClientRect();
            // A frame page on a phone opens with its chip row (the owner's layout): the title then
            // follows the row, and the row sits where a title would.
            // The Health and Versions pages open with the way back to the frame, which stands in
            // the same place.
            const chips = document.querySelector('.fleet-switch, .fleet-back');
            const chipBox = chips && getComputedStyle(chips).display !== 'none'
                ? chips.getBoundingClientRect() : null;
            const hidden = h1.classList.contains('visually-hidden');
            const shown = hidden ? document.querySelector('.home-state__title') : h1;
            const shownBox = shown.getBoundingClientRect();
            return {count: all.length, text: h1.textContent.trim(), hidden: hidden,
                    width: shownBox.width, height: shownBox.height,
                    clip: getComputedStyle(shown).clipPath,
                    gap: hidden ? 0 : box.top - (chipBox ? chipBox.bottom : bar.bottom),
                    chipGap: chipBox ? chipBox.top - bar.bottom : 0};
        }""")


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", [VIEWPORT_PHONE, VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP],
                         ids=["390", "360", "1280"])
def test_page_title_is_visible_on_every_page_and_close_to_the_app_bar(
        new_context, make_app_server, viewport, scheme, lang):
    """every page has its single non-empty h1 and shows its title at full size at 390, 360 and
    1280 (on Home it is the frame name in the hero); on a phone a visible h1 starts within
    PHONE_TITLE_GAP_MAX of the app bar; no page overflows sideways"""
    server = make_app_server(seed=_seed_frame, fake_providers=True)
    context = new_context(viewport=viewport, color_scheme=scheme)
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang,
                          "url": server.base_url()}])
    try:
        page = context.new_page()
        _login(page, server.base_url())
        phone = viewport["width"] < 960
        for template in ROUTES:
            route = template.format(frame=server.frame_id)
            page.goto(server.url(route))
            page.locator("main").wait_for(state="visible")
            # The page header enters with a short rise: measure once it has landed.
            page.wait_for_function(
                "() => document.readyState === 'complete' && document.getAnimations().every("
                "(a) => a.playState !== 'running' || a.effect.getComputedTiming().iterations"
                " === Infinity)", timeout=10000)
            state = _title_state(page)
            assert state["count"] == 1 and state["text"], (route, state)
            # The Console page title is 18px from 960px, so its line is a little under 20px tall.
            min_height = 16 if on_console_desktop(page) else 20
            assert state["width"] > 40 and state["height"] > min_height, (route, state)
            assert state["clip"] == "none", (route, state)
            assert state["hidden"] is False, (route, state)
            # Home's title sits in the hero, below its notification, not under the app bar.
            if phone and route != "/":
                assert 0 <= state["gap"] <= PHONE_TITLE_GAP_MAX, (route, state)
                assert 0 <= state["chipGap"] <= PHONE_TITLE_GAP_MAX, (route, state)
            assert not _assert_no_page_overflow(
                page, "title/%s" % route, viewport["width"]), route
    finally:
        context.close()
