# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the System page's tiles: six equal tiles at least 44 px tall, nothing
overflowing at 320, 390 and 1440 px in English and French and both themes, the warning tile's
state spelled out, and a tile bringing its block into view."""
import datetime

import pytest

import fleet_console_support as fx
from companion import auth, health_signals
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_DESKTOP, _assert_no_page_overflow, _login, _set_ui_theme)
import metrics_seed
from companion.test_view_pages_helpers import seed_runway_events
from server import history_db

pytestmark = pytest.mark.browser

VIEWPORTS = [{"width": 320, "height": 700}, {"width": 390, "height": 844}, VIEWPORT_DESKTOP]


def _open(new_context, server, tmp_path, monkeypatch, viewport, lang, theme):
    fx.seed_fleet(server.state_dir)
    now = datetime.datetime.now(datetime.timezone.utc)
    events = [dict(
        ts=(now - datetime.timedelta(minutes=10 + 20 * i)).isoformat(), hex="39%04x" % i,
        callsign="AFR%03d" % i, aircraft_type="A320", confirmed_state="confirmed",
        corroborated=i % 4 != 0, route_source="adsb", airline="Air France",
        origin="LFPO", destination="LFPG") for i in range(20)]
    seed_runway_events(server.state_dir, events)
    metrics_seed.seed_events(server.state_dir, events)
    with history_db.open_db(server.state_dir) as conn:
        history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, now.isoformat())
    metrics_seed.seed_heartbeat(server.state_dir, server.state_dir, run=now.isoformat())
    stamp = (now - datetime.timedelta(hours=2)).strftime("%Y%m%dT%H%M%SZ")
    marker = tmp_path / "marker"
    marker.write_text("skypane-state-%s.tar.gz" % stamp)
    monkeypatch.setenv(health_signals.OFFBOX_MARKER_ENV_VAR, str(marker))
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?view=system")
    page.locator("main").wait_for(state="visible")
    _set_ui_theme(page, theme)
    return context, page


@pytest.mark.parametrize("scheme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["320", "390", "1440"])
def test_tiles_are_equal_reachable_and_fit(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, lang, scheme):
    context, page = _open(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, lang, scheme)
    where = "system/%d/%s/%s" % (viewport["width"], lang, scheme)
    try:
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        tiles = page.locator("main .fleet-tiles--system a.fleet-tile")
        assert tiles.count() == 6, where
        if viewport["width"] >= 960:
            # The Console draws one list row per tile in place of the tiles.
            assert not page.locator("main .fleet-tiles--system").is_visible(), where
            assert page.locator("main .system-list__row").count() == 6, where
        else:
            boxes = [tiles.nth(i).bounding_box() for i in range(6)]
            assert all(b["height"] >= 44 for b in boxes), where
            assert len({round(b["width"]) for b in boxes}) == 1, where
            assert len({round(b["height"]) for b in boxes}) == 1, where
            for i in range(6):
                assert boxes[i]["x"] >= 0 and boxes[i]["x"] + boxes[i]["width"] <= viewport["width"], where
        warn = page.locator("main .fleet-tile[data-state='warn']")
        assert warn.count() == 1 and warn.locator(".fleet-tile__icon .visually-hidden").inner_text().strip(), where
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS[1:], ids=["390", "1440"])
def test_a_tile_brings_its_block_into_view(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport):
    context, page = _open(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, "en", "light")
    try:
        if viewport["width"] >= 960:
            # The Console has a list row in place of the tile: its click opens the block.
            row = page.locator("main .system-list__row[data-topic='backup']")
            row.locator("summary").click()
            box = row.locator(".system-list__body").bounding_box()
        else:
            page.locator("main .fleet-tile[href='#system-topic-backup']").click()
            page.wait_for_timeout(600)
            box = page.locator("#system-topic-backup").bounding_box()
        assert 0 <= box["y"] < viewport["height"]
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["320", "390", "1440"])
def test_detail_cards_show_their_labels_and_right_aligned_values(
        app_server_in_process, new_context, tmp_path, monkeypatch, viewport):
    context, page = _open(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, "en", "light")
    labels = page.locator(".system-topic > .section-label")
    # Flight data, sources, identification, the two route topics and the backup.
    assert labels.count() == 6
    if viewport["width"] >= 960:
        # The Console shows the topics as the rows of its list, whose details open first.
        page.evaluate(
            "() => document.querySelectorAll('.system-list__row').forEach(r => { r.open = true; })")
        names = page.locator(".system-list__name")
        assert names.count() == 6
        for index in range(6):
            assert names.nth(index).is_visible()
        scope = ".system-list__body "
    else:
        for index in range(6):
            assert labels.nth(index).is_visible()
        scope = ""
    facts = page.locator(scope + ".sys-card__facts").first
    dt = facts.locator("dt").first.bounding_box()
    dd = facts.locator("dd").first.bounding_box()
    card = page.locator(scope + ".sys-card").first.bounding_box()
    assert dt["x"] < card["x"] + card["width"] / 2
    assert dd["x"] + dd["width"] > card["x"] + card["width"] - 40
    assert not _assert_no_page_overflow(
        page, "system cards at %d" % viewport["width"], viewport["width"])
    context.close()


@pytest.mark.parametrize("scheme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=["320", "390", "1440"])
def test_glyph_chips_carry_only_the_topic_glyph_and_the_hidden_state_word(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, lang, scheme):
    context, page = _open(
        new_context, app_server_in_process, tmp_path, monkeypatch, viewport, lang, scheme)
    where = "system-chip/%d/%s/%s" % (viewport["width"], lang, scheme)
    state_glyphs = {"#icon-check", "#icon-warning", "#icon-toast-error", "#icon-info"}
    try:
        # One chip per tile; one per card (the two route directories and the answered-by card
        # add three to the four of the other topics).
        for chip_selector, expected in (
                (".fleet-tiles--system .fleet-tile__icon", 6), (".system-topics .sys-card__icon", 7)):
            chips = page.locator(chip_selector)
            assert chips.count() == expected, where
            for i in range(expected):
                chip = chips.nth(i)
                assert chip.locator("svg").count() == 1, where
                assert chip.locator("svg use").get_attribute("href") not in state_glyphs, where
                assert chip.locator(".visually-hidden").inner_text().strip(), where
        assert not _assert_no_page_overflow(page, where, viewport["width"])
    finally:
        context.close()
