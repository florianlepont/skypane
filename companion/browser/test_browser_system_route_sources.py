# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the route directory cards on the System view: both directories and the
answered-by bar are visible without a tap, the bar has width, and nothing overflows at 360 and 1280 px in
English and French and both themes."""
import datetime

import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow,
    _login, _set_ui_theme)
import metrics_seed
from server import history_db

pytestmark = pytest.mark.browser

VIEWPORTS = [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP]
_SETTLED = animation_settle.SETTLED
VERDICTS = {
    "en": ("Reachable", "Not reachable"),
    "fr": ("Joignable", "Injoignable"),
}


def _ago(**delta):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**delta)).isoformat(
        timespec="seconds")


def _seed(server, with_counters):
    fx.seed_fleet(server.state_dir)
    # The System view reads the route counters of the frame it is opened for.
    with history_db.open_db(server.frame_dir) as conn:
        history_db.record_device_health(conn, _ago(minutes=2), battery_mv=4000)
    if with_counters:
        metrics_seed.seed_lookups(
            server.state_dir, _ago(hours=3), [("vrs", "found")] * 60 + [("vrs", "none")] * 2 + [("vrs", "failed")])
        metrics_seed.seed_lookups(server.state_dir, _ago(minutes=4), [("vrs", "found")])
        metrics_seed.seed_lookups(
            server.state_dir, _ago(hours=5), [("adsbdb", "found")] * 5 + [("adsbdb", "none")] * 2)
        metrics_seed.seed_lookups(server.state_dir, _ago(hours=3), [("adsbdb", "failed")] * 4)
        metrics_seed.seed_events(server.state_dir, [
            {"ts": _ago(hours=1), "route_directory": directory}
            for directory in ["vrs"] * 118 + ["adsbdb"] * 30])


def _route_cards(page, viewport):
    """The two directory cards and the answered-by card. Below 960px they are the topic
    groups; from 960px the Console shows them as the detail of its list rows, which are opened
    first."""
    if viewport["width"] < 960:
        return (page.locator("#system-card-route-directory-vrs"),
                page.locator("#system-card-route-directory-adsbdb"),
                page.locator("#system-card-route-answers"))
    page.evaluate("() => document.querySelectorAll('.system-list__row').forEach(r => { r.open = true; })")
    directories = page.locator('.system-list__row[data-topic="route-directories"] .sys-card')
    answers = page.locator('.system-list__row[data-topic="route-answers"] .sys-card')
    return directories.nth(0), directories.nth(1), answers


def _open(new_context, server, viewport, lang, theme, with_counters=True):
    _seed(server, with_counters)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?view=system")
    page.locator("main").wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)
    _set_ui_theme(page, theme)
    page.wait_for_function(_SETTLED, timeout=15000)
    return context, page


@pytest.mark.parametrize("scheme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["360", "1280"])
def test_the_route_cards_show_both_directories_and_overflow_nowhere(
        new_context, app_server_in_process, viewport, lang, scheme):
    context, page = _open(new_context, app_server_in_process, viewport, lang, scheme)
    where = "route-sources/%d/%s/%s" % (viewport["width"], lang, scheme)
    try:
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        reachable, down = VERDICTS[lang]
        vrs, adsbdb, answers = _route_cards(page, viewport)
        assert vrs.locator(".sys-card__value").inner_text() == reachable, where
        assert adsbdb.locator(".sys-card__value").inner_text() == down, where
        for card in (vrs, adsbdb):
            assert card.locator(".sys-card__facts").is_visible(), where
            assert card.locator(".sys-card__facts > div").count() == 4, where
        bar = answers.locator(".route-bar")
        box = bar.bounding_box()
        assert box["width"] > 100 and box["height"] >= 8, (where, box)
        segments = bar.locator(".route-bar__seg")
        first, second = segments.nth(0).bounding_box(), segments.nth(1).bounding_box()
        assert first["width"] > 2 * second["width"] > 0, (where, first, second)
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["360", "1280"])
def test_a_frame_with_no_counters_yet_says_so_without_overflow(
        new_context, app_server_in_process, viewport):
    context, page = _open(
        new_context, app_server_in_process, viewport, "en", "light", with_counters=False)
    try:
        assert not _assert_no_page_overflow(page, "route-sources-empty", viewport["width"])
        vrs, adsbdb, answers = _route_cards(page, viewport)
        for card in (vrs, adsbdb):
            assert card.locator(".sys-card__value").inner_text() == "No request yet"
        assert answers.locator(".route-bar").count() == 0
    finally:
        context.close()
