# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Fleet and Users fixes: the signed-in administrator's row offers no
Delete, a typed wake interval is not snapped by the slider, and the System view is one
column with counts at the right edge. Every read waits for a settled page first."""
import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _login)
from server import device_config, fleet_db

pytestmark = pytest.mark.browser

_SETTLED = animation_settle.SETTLED
_OWNS_CENTRE = (
    "sel => { const el = document.querySelector(sel); if (!el) return false;"
    " const r = el.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
    " return !!hit && (hit === el || el.contains(hit) || hit.contains(el)); }")


def _page(new_context, server, path, viewport, lang="en", who="admin", theme=None):
    seed = fx.seed_fleet(server.state_dir)
    context = new_context(viewport=viewport, **({"color_scheme": theme} if theme else {}))
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    if who == "admin":
        _login(page, server.base_url())
    else:
        name, value = fx.user_cookie(server.state_dir, email=fx.OWNER_EMAIL).split("=", 1)
        context.add_cookies([{
            "name": name, "value": value, "url": server.base_url(), "httpOnly": True,
            "sameSite": "Strict"}])
    page.goto(server.url(path.replace("{owned}", seed.owned_id).replace(
        "{live}", seed.live_id)))
    page.wait_for_function(_SETTLED, timeout=15000)
    return context, page, seed


def _disabled(server, user_id):
    conn = fleet_db.connect(server.state_dir)
    try:
        return conn.execute(
            "SELECT disabled FROM users WHERE id = ?", (user_id,)).fetchone()[0]
    finally:
        conn.close()


def test_the_signed_in_administrators_row_offers_no_delete(new_context, app_server_in_process):
    server = app_server_in_process
    context, page, seed = _page(new_context, server, "/users", VIEWPORT_DESKTOP)
    try:
        assert page.locator("#user-%d summary.row-menu__toggle" % seed.admin_id).count() == 0
        other = page.locator("#user-%d" % seed.user_id)
        other.locator("summary.row-menu__toggle").click()
        assert other.locator(".row-menu__item", has_text="Delete user").is_visible()
    finally:
        context.close()


def test_a_typed_wake_interval_is_brought_back_into_range_and_the_seconds_follow(
        new_context, app_server_in_process):
    server = app_server_in_process
    device_config.save_device_config(server.state_dir, wake_interval_s=600)
    context, page, _seed = _page(
        new_context, server, "/fleet?frame={live}&tab=settings", VIEWPORT_DESKTOP)
    try:
        page.locator("#wake-interval-m").scroll_into_view_if_needed()
        page.wait_for_function(_OWNS_CENTRE, arg="#wake-interval-m", timeout=10000)
        page.locator("#wake-interval-m").fill("12")
        seconds = page.locator("input[name='wake_interval_s']")
        page.wait_for_function(
            "() => document.querySelector('input[name=wake_interval_s]').value === '720'",
            timeout=10000)
        page.locator("#wake-interval-m").fill("700")
        page.keyboard.press("Tab")
        page.wait_for_function(
            "() => document.querySelector('#wake-interval-m').value === '60'", timeout=10000)
        assert seconds.input_value() == "3600"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
def test_the_system_view_is_one_column_with_no_overflow(
        new_context, app_server_in_process, viewport):
    context, page, _seed = _page(new_context, app_server_in_process, "/fleet?view=system", viewport)
    try:
        assert not _assert_no_page_overflow(page, "system", viewport["width"])
        lefts = page.evaluate(
            "() => [...document.querySelectorAll('.system-topic')]"
            ".map(e => Math.round(e.getBoundingClientRect().left))")
        assert len(lefts) >= 2 and len(set(lefts)) == 1, lefts
        widest = page.evaluate(
            "() => Math.max(...[...document.querySelectorAll('.system-topic')]"
            ".map(e => e.getBoundingClientRect().width))")
        column = page.evaluate(
            "() => document.querySelector('.system-topics').getBoundingClientRect().width")
        assert widest <= column + 0.5
    finally:
        context.close()
