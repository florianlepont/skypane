# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the sidebar's refresh counter: on a desktop the pages the background
refresh drives (Home, Flights, the Console Fleet) show one small line just above the sidebar's
foot line, "Updated N s ago" in English and "Actualisé il y a N s" in French, with a ring that
fills until the next check and starts over after it; a page with no refresh (Account) never
shows it, and neither does a phone."""
import pytest
from skypane_default_frame import frame_dir

import companion.test_view_pages_helpers as vp
from companion import auth
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, VIEWPORT_PHONE, _login

pytestmark = pytest.mark.browser

COUNTER = "[data-refresh-counter]"
ARC = "[data-refresh-counter-arc]"


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(
        seed=lambda state_dir: vp.seed_home_tile_variety(frame_dir(state_dir)),
        fake_providers=True)


def _open(new_context, server, path, viewport=VIEWPORT_DESKTOP, lang="en"):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.clock.install()
    page.goto(server.url(path))
    page.wait_for_load_state("networkidle")
    return context, page


def _offset(page):
    return float(page.locator(ARC).get_attribute("stroke-dashoffset"))


def _interval_ms(page):
    """The page's refresh interval: 10 s while its frame's fast window is armed or open (a visit
    to a frame page arms it, the sign-in landing on Home included), 30 s otherwise."""
    return page.evaluate(
        "() => { const el = document.querySelector('[data-fast-until]');"
        " return el && Number(el.getAttribute('data-fast-until')) > Date.now() ? 10000 : 30000; }")


@pytest.mark.parametrize("path", ["/", "/flights", "/fleet"])
def test_counter_counts_up_and_starts_over_after_a_check(new_context, server, path):
    """the counter shows its age, the ring fills as time passes with no CSS animation left
    running, and a check resets both"""
    context, page = _open(new_context, server, path)
    try:
        interval = _interval_ms(page)
        counter = page.locator(COUNTER)
        assert counter.is_visible()
        page.clock.run_for(6000)
        # The page's clock keeps running between the steps: a second more may have passed.
        assert counter.inner_text() in ("Updated 6 s ago", "Updated 7 s ago")
        assert counter.locator("b").inner_text() in ("6 s", "7 s")
        filled = 100 - _offset(page)
        expected = 6000 * 100.0 / interval
        assert expected - 5 <= filled <= expected + 5 + 100000.0 / interval, (filled, interval)
        # The ring is stepped by script: no animation keeps running on the page for it.
        assert page.evaluate(
            "document.querySelector('[data-refresh-counter]').getAnimations({subtree: true})"
            ".length") == 0
        page.clock.run_for(interval - 5000)
        page.wait_for_function(
            "() => !/Updating/.test(document.querySelector('[data-refresh-counter]').textContent)")
        page.clock.run_for(1000)
        assert counter.inner_text() in ("Updated 0 s ago", "Updated 1 s ago")
        assert _offset(page) >= 100 - 100 * 1500.0 / interval
    finally:
        context.close()


def test_counter_sits_just_above_the_foot_line(new_context, server):
    """on Home the counter ends a few pixels above the Sign out block's top line, and in the
    Console a few pixels above the last group's line"""
    for path, line in (("/", ".sidebar-footer"), ("/fleet", ".sidebar-nav > .nav-group:last-child")):
        context, page = _open(new_context, server, path)
        try:
            gap = page.evaluate(
                "([c, l]) => document.querySelector(l).getBoundingClientRect().top"
                " - document.querySelector(c).getBoundingClientRect().bottom", [COUNTER, line])
            assert 0 <= gap <= 24, (path, gap)
        finally:
            context.close()


def test_counter_speaks_french(new_context, server):
    """in French the line reads "Actualisé il y a N s\""""
    context, page = _open(new_context, server, "/", lang="fr")
    try:
        page.clock.run_for(5000)
        assert page.locator(COUNTER).inner_text() == "Actualisé il y a 5 s"
    finally:
        context.close()


def test_no_counter_without_refresh_or_on_a_phone(new_context, server):
    """Account, which no refresh drives, shows no counter; a phone never shows it either"""
    context, page = _open(new_context, server, "/account")
    try:
        assert not page.locator(COUNTER).first.is_visible()
    finally:
        context.close()
    context, page = _open(new_context, server, "/", viewport=VIEWPORT_PHONE)
    try:
        assert not page.locator(COUNTER).is_visible()
    finally:
        context.close()
