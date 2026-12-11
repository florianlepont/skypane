# SPDX-License-Identifier: AGPL-3.0-only
"""Browser walkthrough of the authenticated companion routes.

Opens the six authenticated routes at three viewport widths in both
languages and checks each has its primary content and no page overflow. It
also covers the keyboard focus of a display setting and of the data-review
disclosures, and the seeded warning and intentional-sleep status states.
"""
import pytest
from skypane_default_frame import frame_dir, seed_default_frame

from companion import auth, layout
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP,
    VIEWPORT_MIN_SUPPORTED,
    VIEWPORT_PHONE,
    _assert_no_page_overflow,
    _click_control,
    _login,
    _save_via_bar,
    _wait_for_bar,
    seed_state_dir,
    seed_two_releases,
)
from server import device_config, state_store


pytestmark = pytest.mark.browser


ROUTES = (
    ("home", layout.HOME_ROUTE),
    ("display", layout.DISPLAY_ROUTE),
    ("flights", layout.FLIGHTS_ROUTE),
    ("airlines", layout.AIRLINES_ROUTE),
    ("fleet", "/fleet"),
    ("system", "/fleet?view=system"),
)
VIEWPORTS = (
    ("1280", VIEWPORT_DESKTOP),
    ("390", VIEWPORT_PHONE),
    ("360", VIEWPORT_MIN_SUPPORTED),
)


def _seed_walkthrough_state(state_dir):
    seed_default_frame(state_dir)
    seed_state_dir(state_dir)
    seed_two_releases(frame_dir(state_dir))


def _seed_intentional_sleep_state(state_dir):
    _seed_walkthrough_state(state_dir)
    state_store.save_poll_state(frame_dir(state_dir), {"unresolved_prefixes": {}})
    device_config.save_device_config(
        frame_dir(state_dir),
        theme=device_config.THEME_IDS[0],
        tracked_runway=device_config.RUNWAY_IDS[0],
        wake_interval_s=300,
        quiet_hours_enabled=True,
        quiet_hours_start="00:00",
        quiet_hours_end="23:59",
        display_enabled=True,
    )


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=_seed_walkthrough_state, fake_providers=True)


def _open_authenticated_page(new_context, server, lang, viewport, route):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url(),
    }])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url(route))
    page.locator("main").wait_for(state="visible")
    return context, page


@pytest.mark.parametrize("route_name,route", ROUTES, ids=[item[0] for item in ROUTES])
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[item[0] for item in VIEWPORTS])
def test_authenticated_route_matrix_has_primary_content_and_no_page_overflow(
        new_context, server, route_name, route, lang, viewport_name, viewport):
    """Every authenticated route remains usable in both languages and three viewports."""
    context, page = _open_authenticated_page(
        new_context, server, lang, viewport, route)
    try:
        if page.evaluate("() => document.documentElement.lang") != lang:
            raise AssertionError("%s/%s: served document language did not resolve" % (route_name, lang))
        if page.url != server.url(route):
            raise AssertionError("%s/%s: authenticated navigation landed on %s" % (
                route_name, lang, page.url))
        if not page.locator("main h1").first.inner_text().strip():
            raise AssertionError("%s/%s: route rendered no primary heading" % (route_name, lang))
        active_routes = page.locator('a[aria-current="page"]').evaluate_all(
            "els => els.map(el => el.getAttribute('href'))")
        # The Fleet view marks Fleet current and the System view marks System current; a
        # Console page has no space switch whose Console segment would also be current.
        expected_active = server.url(route)[len(server.base_url()):]
        if expected_active not in active_routes:
            raise AssertionError("%s/%s: navigation exposes no active route" % (route_name, lang))
        overflow = _assert_no_page_overflow(
            page, "%s/%s/%s" % (route_name, lang, viewport_name), viewport["width"])
        if overflow:
            raise AssertionError(overflow)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_display_setting_saves_and_reports_a_keyboard_focusable_control(
        new_context, make_app_server, lang):
    """A real Display change confirms, persists, and leaves a focus witness."""
    server = make_app_server(seed=_seed_walkthrough_state, fake_providers=True)
    before = device_config.load_device_config(server.frame_dir)
    target = next(theme for theme in device_config.THEME_IDS if theme != before["theme"])
    context, page = _open_authenticated_page(
        new_context, server, lang, VIEWPORT_MIN_SUPPORTED, layout.DISPLAY_ROUTE)
    try:
        if page.locator('input[name="tracked_runway"]').count():
            raise AssertionError("%s: Display still renders the removed runway control" % lang)
        if page.locator(".detection-card").count():
            raise AssertionError("%s: Display still renders the Location card" % lang)
        if page.locator('input[name="quiet_hours_start"], .quiet-timezone-note').count():
            raise AssertionError("%s: Display still renders quiet-hours controls" % lang)
        selector = 'input[name="theme"][value="%s"]' % target
        _click_control(page, selector)
        page.wait_for_function(
            "sel => document.querySelector(sel).checked", arg=selector,
            timeout=10000)
        _wait_for_bar(page)
        _save_via_bar(page)
        after = device_config.load_device_config(server.frame_dir)
        if after["theme"] != target:
            raise AssertionError("%s: served save feedback did not persist the theme" % lang)
        if page.locator('.toast-region--flash .toast[role="status"]').count() != 1:
            raise AssertionError("%s: successful save did not render its served confirmation" % lang)
    finally:
        context.close()


@pytest.mark.parametrize("route", [layout.FLIGHTS_ROUTE, layout.AIRLINES_ROUTE])
def test_data_review_disclosures_open_from_the_keyboard(new_context, server, route):
    """The existing native disclosure controls remain keyboard-operable."""
    context, page = _open_authenticated_page(
        new_context, server, "en", VIEWPORT_PHONE, route)
    try:
        summary = page.locator("details summary").first
        summary.focus()
        summary.press("Enter")
        if not page.locator("details").first.evaluate("el => el.open"):
            raise AssertionError("%s: keyboard activation did not open the first disclosure" % route)
    finally:
        context.close()


def test_health_warning_and_intentional_sleep_are_seeded_as_separate_review_states(
        new_context, module_app_server_factory):
    """The walkthrough uses distinct fixtures before the owner judges either status state."""
    warning_server = module_app_server_factory(seed=_seed_walkthrough_state, fake_providers=True)
    sleep_server = module_app_server_factory(seed=_seed_intentional_sleep_state, fake_providers=True)
    contexts = []
    try:
        for label, served in (("warning", warning_server), ("scheduled-sleep", sleep_server)):
            context, page = _open_authenticated_page(
                new_context, served, "en", VIEWPORT_DESKTOP, "/fleet")
            contexts.append(context)
            if not page.locator("main").inner_text().strip():
                raise AssertionError("%s fixture rendered no Fleet content" % label)
        if device_config.load_device_config(sleep_server.frame_dir)["quiet_hours_start"] != "00:00":
            raise AssertionError("scheduled-sleep fixture did not retain its all-day quiet window")
    finally:
        for context in contexts:
            context.close()
