# SPDX-License-Identifier: AGPL-3.0-only
"""Home's info panels in a browser: switching the screen off opens the
screen-off panel every time (no toast), the battery pill opens the battery
panel, "Got it" / "Close" closes it and hands the focus back, saving quiet
hours from Home opens the quiet-hours panel, the panels fit a phone and a wide
screen with no page overflow, and the illustrations move only when motion is
allowed."""
from datetime import datetime, timedelta, timezone

import pytest

from companion import auth, layout
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP,
    VIEWPORT_PHONE,
    _assert_no_page_overflow,
    _login,
    seed_state_dir,
)
from server import device_config, history_db
from skypane_default_frame import frame_dir

pytestmark = pytest.mark.browser

SCREEN_BUTTON = 'form[action$="/quick/display"] button[role="switch"]'


def _seed(state_dir, battery_mv=4000):
    seed_state_dir(state_dir)
    device_config.save_device_config(
        frame_dir(state_dir), display_enabled=True, quiet_hours_enabled=False,
        wake_interval_s=300)
    with history_db.open_db(frame_dir(state_dir)) as conn:
        history_db.record_device_health(
            conn, (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat(),
            battery_mv=battery_mv, fw_version="1.0.0", boot_reason="wake", rssi="-60")


def _open_home(new_context, server, lang="en", viewport=VIEWPORT_PHONE, **extra):
    base_url = server.base_url()
    context = new_context(viewport=viewport, **extra)
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base_url}])
    page = context.new_page()
    _login(page, base_url)
    page.goto(server.url(layout.HOME_ROUTE))
    page.locator("main").wait_for(state="visible")
    return context, page


def _running_animations(page, dialog_id):
    return page.evaluate(
        """id => document.getAnimations().filter(a => a.effect && a.effect.target
             && document.getElementById(id).contains(a.effect.target)
             && a.playState === 'running').length""", dialog_id)


@pytest.mark.parametrize("lang, done", (("en", "Got it"), ("fr", "Compris")))
@pytest.mark.parametrize("viewport", (VIEWPORT_PHONE, VIEWPORT_DESKTOP), ids=("390", "1280"))
def test_switching_the_screen_off_opens_its_panel_every_time(
        new_context, make_app_server, lang, done, viewport):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, lang, viewport)
    try:
        dialog = page.locator("#dlg-screen-off")
        for _round in range(2):
            page.locator(SCREEN_BUTTON).click()
            dialog.wait_for(state="visible", timeout=15000)
            assert page.locator(".toast-region--flash .toast").count() == 0
            overflow = _assert_no_page_overflow(page, "screen-off/" + lang, viewport["width"])
            assert not overflow, overflow
            box = dialog.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"]
            assert _running_animations(page, "dlg-screen-off") > 0
            dialog.get_by_role("link", name=done).click()
            dialog.wait_for(state="hidden")
            # Back on: no panel; then off again, which asks again.
            page.wait_for_function(
                "() => !document.querySelector('[data-quick-region][data-pending]')")
            page.locator(SCREEN_BUTTON).click()
            page.wait_for_function(
                "() => document.querySelector('%s').getAttribute('aria-checked') === 'true'"
                % SCREEN_BUTTON, timeout=15000)
            page.wait_for_function(
                "() => !document.querySelector('[data-quick-region][data-pending]')")
            assert not dialog.is_visible()
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_the_battery_pill_opens_the_battery_panel(new_context, make_app_server, scheme):
    server = make_app_server(seed=lambda d: _seed(d, battery_mv=3450), fake_providers=True)
    context, page = _open_home(new_context, server, color_scheme=scheme)
    try:
        page.locator(".home-battery-pill").click()
        dialog = page.locator("#dlg-battery")
        dialog.wait_for(state="visible")
        assert dialog.locator(".info-rhythm").count() == 1
        assert "without speeding up" in dialog.inner_text()
        dialog.get_by_role("link", name="Close").click()
        dialog.wait_for(state="hidden")
        assert page.evaluate(
            "() => document.activeElement === document.querySelector('.home-battery-pill')")
    finally:
        context.close()


def test_reduced_motion_keeps_the_illustrations_still(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, reduced_motion="reduce")
    try:
        page.locator(".home-battery-pill").click()
        page.locator("#dlg-battery").wait_for(state="visible")
        page.wait_for_timeout(300)
        assert _running_animations(page, "dlg-battery") == 0
    finally:
        context.close()


def test_saving_quiet_hours_on_home_opens_the_quiet_panel(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "fr")
    try:
        page.locator(".home-pill--quiet").click()
        quiet = page.locator("#dlg-quiet-hours")
        quiet.wait_for(state="visible")
        quiet.locator('[role="switch"]').first.click()
        quiet.locator('button[type="submit"]').click()
        panel = page.locator("#dlg-quiet-on")
        panel.wait_for(state="visible", timeout=15000)
        assert "au dos du cadre" in panel.inner_text()
        assert page.locator(".toast-region--flash .toast").count() == 0
        panel.get_by_role("link", name="Compris").click()
        panel.wait_for(state="hidden")
        # The address loses its flash through history.replaceState, which can land a
        # moment after the panel is hidden on a loaded runner: wait for it rather than
        # reading the address once.
        page.wait_for_url(lambda url: "flash=" not in url, timeout=5000)
    finally:
        context.close()
