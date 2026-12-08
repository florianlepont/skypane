# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console's System view from 960px: a compact list of expandable
rows (one per block, its state in words, a block that needs attention open on first view,
keyboard operable) in place of the tiles and the topic groups, which a phone keeps. Touch draws
the same boxes as a mouse and adds only invisible 44px hit areas."""
import datetime

import pytest

from companion.browser.test_browser_console_helpers import (
    assert_same_drawing, assert_touch_target, console_page, console_rig, drawn_rects)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import history_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
MID = {"width": 1000, "height": 800}
PHONE = {"width": 390, "height": 844}
THEMES = ("light", "dark")
SYSTEM = "/fleet?view=system"
LIST = ".system-list"
ROW = ".system-list__row"
SUMMARY = ROW + " > summary"
STATE_WORDS = ("Healthy", "Needs attention", "Problem", "Neutral")


def _ago(**delta):
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(**delta)).isoformat(timespec="seconds")


def _seed(state_dir):
    """A live pipeline and a route directory that failed, so System has a block that needs
    attention and blocks that do not."""
    now = datetime.datetime.now(datetime.timezone.utc)
    with history_db.open_db(state_dir) as conn:
        history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, now.isoformat())
        history_db.record_device_health(conn, _ago(minutes=2), battery_mv=4000)
        history_db.record_route_lookups(conn, _ago(hours=3), [("vrs", "found")] * 5)
        history_db.record_route_lookups(conn, _ago(hours=2), [("adsbdb", "failed")])
        history_db.record_runway_event(
            conn, ts=_ago(hours=1), callsign="AFR1000", route_directory="vrs")


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=_seed)


# --- System: the list of expandable rows ------------------------------------------------------


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_system_is_a_list_of_rows_in_place_of_the_tiles(new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, SYSTEM, viewport, theme=theme) as page:
        assert page.locator(LIST).is_visible()
        tiles = page.locator(".fleet-tiles--system .fleet-tile")
        assert page.locator(ROW).count() == tiles.count() >= 5
        assert not page.locator(".fleet-tiles--system").is_visible()
        assert not page.locator(".system-topics").is_visible()
        # A flat list: no card around it, no radius above the Console's, no shadow.
        style = page.locator(LIST).evaluate(
            "el => { const s = getComputedStyle(el); return {shadow: s.boxShadow,"
            " radius: s.borderTopLeftRadius, border: s.borderTopWidth}; }")
        assert style == {"shadow": "none", "radius": "0px", "border": "0px"}


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_a_closed_row_is_34px_with_a_hairline_a_14px_icon_and_a_named_state(
        new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, SYSTEM, viewport, theme=theme) as page:
        closed = page.locator(ROW + ":not([open]) > summary")
        assert closed.count() >= 1
        for index in range(closed.count()):
            summary = closed.nth(index)
            box = summary.bounding_box()
            assert abs(box["height"] - 34) <= 1, box
            icon = summary.locator(".system-list__icon svg").bounding_box()
            assert (round(icon["width"]), round(icon["height"])) == (14, 14), icon
            name = summary.locator(".system-list__name").inner_text().strip()
            word = summary.locator(".system-list__state").inner_text().strip()
            assert name and word in STATE_WORDS
            aria = summary.aria_snapshot()
            assert name in aria and word in aria, aria
        # A hairline above each row.
        borders = page.locator(ROW).evaluate_all(
            "rows => rows.map(r => getComputedStyle(r).borderTopWidth)")
        assert set(borders) == {"1px"}, borders


def test_the_notices_stay_visible_above_the_list(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        notices = page.locator(".sys-banner, .toast--section")
        list_top = page.locator(LIST).bounding_box()["y"]
        for index in range(notices.count()):
            assert notices.nth(index).is_visible()
            assert notices.nth(index).bounding_box()["y"] < list_top


def test_a_block_that_needs_attention_is_open_on_first_view_and_an_ok_one_is_closed(
        new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        states = page.locator(ROW).evaluate_all(
            "rows => rows.map(r => [r.dataset.state, r.open])")
        assert any(state in ("warn", "error") for state, _ in states), states
        assert any(state == "ok" for state, _ in states), states
        for state, is_open in states:
            assert is_open == (state in ("warn", "error")), states
        # The open row shows its detail; the body of a closed one is not rendered.
        opened = page.locator(ROW + "[open] .system-list__body").first
        assert opened.is_visible() and opened.inner_text().strip()
        assert not page.locator(ROW + ":not([open]) .system-list__body").first.is_visible()


def test_a_click_toggles_a_row(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        index = page.locator(ROW).evaluate_all("rows => rows.findIndex(r => !r.open)")
        assert index >= 0
        row = page.locator(ROW).nth(index)
        row.locator("summary").click()
        assert row.evaluate("el => el.open") is True
        row.locator("summary").click()
        assert row.evaluate("el => el.open") is False


@pytest.mark.parametrize("theme", THEMES)
def test_keyboard_reaches_a_summary_and_enter_and_space_toggle_it(new_context, rig, theme):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme=theme) as page:
        reached = False
        for _ in range(60):
            page.keyboard.press("Tab")
            if page.evaluate(
                    "() => document.activeElement && document.activeElement.matches("
                    "'.system-list__row > summary')"):
                reached = True
                break
        assert reached, "Tab never reached a summary of the System list"
        row = page.locator(ROW).filter(has=page.locator("summary:focus")).first
        was_open = row.evaluate("el => el.open")
        page.keyboard.press("Enter")
        assert row.evaluate("el => el.open") is (not was_open)
        page.keyboard.press("Space")
        assert row.evaluate("el => el.open") is was_open
        # The focus ring is drawn on the summary.
        ring = page.locator("summary:focus").evaluate(
            "el => { const s = getComputedStyle(el); return {outline: s.outlineStyle,"
            " width: parseFloat(s.outlineWidth), shadow: s.boxShadow}; }")
        assert (ring["outline"] != "none" and ring["width"] > 0) or ring["shadow"] != "none", ring


def test_a_phone_keeps_the_tiles_and_the_groups_and_shows_no_list(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, PHONE, theme="light") as page:
        assert not page.locator(LIST).is_visible()
        assert page.locator(".fleet-tiles--system").is_visible()
        assert page.locator(".system-topics").is_visible()
        assert page.locator(LIST).evaluate("el => el.getClientRects().length") == 0


# --- touch: the same drawing and invisible 44px hit areas -------------------------------------


def test_touch_draws_the_system_list_as_a_mouse_does_and_keeps_44px_targets(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as fine_page:
        fine = drawn_rects(fine_page, SUMMARY)
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light", coarse=True) as page:
        assert_same_drawing(fine, drawn_rects(page, SUMMARY))
        summaries = page.locator(SUMMARY)
        for index in range(summaries.count()):
            assert_touch_target(page, summaries.nth(index), stacked=True)
