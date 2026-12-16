# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks that the background refresh brings a page level with a fresh load: after a
new reading or a new pass, two refresh ticks later the Console battery view shows the new level,
voltage and readings (its chart still answers a hover and keeps the chosen Voltage unit), Home's
statistics card shows the new day count without losing the Week choice, and the Flights filter
chips show the new counts. A focused radio (the Day/Week switch just tapped) does not hold the
refresh back."""
import datetime
import re

import pytest
from playwright.sync_api import Error as PlaywrightError
from skypane_default_frame import frame_dir

import companion.test_view_pages_helpers as vp
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, _login
from server import device_config, history_db, wake

pytestmark = pytest.mark.browser

# Two ticks of companion/static/freshness.js's AUTO_REFRESH_INTERVAL_MS, plus margin.
_TICK_MS = 31000


@pytest.fixture
def server(make_app_server):
    """A server seeded with five passes and eight battery readings five minutes apart."""
    def seed(state_dir):
        directory = frame_dir(state_dir)
        vp.seed_home_tile_variety(directory)
        now = datetime.datetime.now(datetime.timezone.utc)
        with history_db.open_db(directory) as conn:
            for index in range(8):
                when = now - datetime.timedelta(minutes=5 * (index + 1))
                history_db.record_device_health(
                    conn, when.isoformat(timespec="seconds"), battery_mv=3800 - index * 3)
    return make_app_server(seed=seed, fake_providers=True)


# The reactive window's end on the refresh pill (see freshness.js's data-fast-until).
_FAST_UNTIL_RE = re.compile(r' data-fast-until="[0-9]+"')


def _without_fast_window(route):
    """Serve the page without its reactive window, so freshness.js keeps its 30 s cadence: the
    visit itself arms the window, and its 10 s ticks would fall among the requests counted. A
    refresh still in flight when the test closes its context fails here; it is dropped, since an
    error raised in a route callback would surface in whichever test runs next."""
    try:
        response = route.fetch()
        route.fulfill(response=response, body=_FAST_UNTIL_RE.sub("", response.text()))
    except PlaywrightError:
        pass


def _open(new_context, server, path, slow_cadence=False):
    context = new_context(viewport=VIEWPORT_DESKTOP)
    page = context.new_page()
    _login(page, server.base_url())
    if slow_cadence:
        page.route(server.url(path), _without_fast_window)
    page.clock.install()
    page.goto(server.url(path))
    page.wait_for_load_state("networkidle")
    return context, page


def _two_ticks(page):
    for _ in range(2):
        page.clock.run_for(_TICK_MS)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)


def _record_pass(server, callsign):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    vp.seed_runway_events(frame_dir(server.state_dir), [{
        "ts": now, "hex": "4c0001", "callsign": callsign, "airline": "Air France",
        "origin": "ORY", "destination": "NCE", "confirmed_state": "departing",
        "corroborated": None}])


def test_console_battery_view_follows_a_new_reading(new_context, server):
    """a new reading reaches the open battery view: voltage, readings count and the latest row,
    with the Voltage unit the visitor chose still shown and the chart still answering a hover"""
    context, page = _open(
        new_context, server, "/fleet?frame=%s&view=battery" % server.frame_id)
    try:
        page.locator('.battery-unit__option[data-unit="mv"]').click()
        rows_before = page.locator(".data-table--readings tbody tr").count()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        with history_db.open_db(frame_dir(server.state_dir)) as conn:
            history_db.record_device_health(conn, now, battery_mv=3555)
        page.evaluate("() => document.activeElement && document.activeElement.blur()")
        page.mouse.move(0, 0)
        _two_ticks(page)
        assert "3555" in page.locator(".battery-volt").inner_text()
        assert page.locator(".data-table--readings tbody tr").count() == rows_before + 1
        assert page.locator('.battery-chart__view[data-unit="mv"]').is_visible()
        assert page.locator('.battery-unit__option[data-unit="mv"]').get_attribute(
            "aria-checked") == "true"
        point = page.locator('.battery-chart__view[data-unit="mv"] .sparkline-hit').last
        point.hover()
        assert "mV" in page.locator(".battery-readout__value").inner_text()
    finally:
        context.close()


def test_home_statistics_follow_a_new_pass(new_context, server):
    """a new pass updates the statistics card's numbers, and a Week choice made before stays"""
    context, page = _open(new_context, server, "/")
    try:
        day_before = int(page.locator(".home-stats__panel--day .home-stats__big").inner_text())
        page.locator('label[for="home-stats-week"]').click()
        _record_pass(server, "PROBE1")
        _two_ticks(page)
        day_after = int(page.locator(".home-stats__panel--day .home-stats__big").inner_text())
        assert day_after == day_before + 1
        assert page.locator("#home-stats-week").is_checked()
        assert page.evaluate("() => document.activeElement.id") == "home-stats-week"
        assert page.locator(".home-stats__panel--week").is_visible()
    finally:
        context.close()


def test_flights_chip_counts_follow_a_new_pass(new_context, server):
    """a new departure raises the All and Departures chip counts on the open Flights page"""
    context, page = _open(new_context, server, "/flights")
    try:
        counts = page.locator(".filter-chip__count")
        before = [int(text) for text in counts.all_inner_texts()]
        _record_pass(server, "PROBE2")
        _two_ticks(page)
        after = [int(text) for text in counts.all_inner_texts()]
        assert after[0] == before[0] + 1 and after[1] == before[1] + 1, (before, after)
    finally:
        context.close()


def test_home_asks_for_the_next_picture_when_the_ring_completes(new_context, make_app_server):
    """once the ring around the picture reaches its end (the frame's check-in), Home asks the
    server for the page a few seconds later instead of waiting for the next 30 s tick"""
    def seed(state_dir):
        directory = frame_dir(state_dir)
        vp.seed_home_tile_variety(directory)
        cycle_s = wake.effective_wake_interval_s(device_config.load_device_config(directory))
        # The last check-in a whole cycle ago but for 8 s: the ring ends 8 s after the seed.
        checked_in = (datetime.datetime.now(datetime.timezone.utc)
                      - datetime.timedelta(seconds=cycle_s - 8))
        with history_db.open_db(directory) as conn:
            history_db.record_device_health(
                conn, checked_in.isoformat(timespec="seconds"), battery_mv=3800)
    server = make_app_server(seed=seed, fake_providers=True)
    context, page = _open(new_context, server, "/", slow_cadence=True)
    try:
        assert page.locator("[data-fast-until]").count() == 0
        ring = page.locator("[data-cycle-ring]")
        ends = datetime.datetime.fromisoformat(ring.get_attribute("data-ring-next"))
        # Measured on the page's own clock: a busy browser's fake clock can trail the real one.
        wait_ms = int(ends.timestamp() * 1000) - page.evaluate("Date.now()")
        assert 0 < wait_ms < 15000, wait_ms
        home = page.url
        asked = []
        page.on("request", lambda r: asked.append(r.url) if r.url == home else None)
        page.clock.run_for(wait_ms + 1500)
        assert asked == [], "nothing is asked before the ring ends and its few seconds pass"
        # The ring's end is seen within a second and asked for 6 s later; its second ask (20 s)
        # and the regular 30 s tick both come after this window.
        page.clock.run_for(10000)
        page.wait_for_load_state("networkidle")
        assert len(asked) == 1, asked
    finally:
        page.unroute_all(behavior="ignoreErrors")
        context.close()
