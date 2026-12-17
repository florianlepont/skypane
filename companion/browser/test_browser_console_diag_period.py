# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the Diagnostics period choice on a frame's Console page, at 390px and on
a desktop, in Light and Dark: the choice sits on the Diagnostics heading line, a crash three days
ago counts for the last 7 days and not for the last 24 hours, changing the choice reloads the page
with `period=` in its address and brings the section into view, and the choice keeps a 44px hit
area on a phone and 4.5:1 text."""
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import expect

import diag_seed
import fleet_console_support as fx
import health_seed
from ink_contrast import ink_contrast
from companion.browser.test_browser_console_helpers import (
    ConsoleRig, assert_touch_target, console_page)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import device_dirs, history_diag

pytestmark = pytest.mark.browser

PHONE = {"width": 390, "height": 844}
VIEWPORTS = (pytest.param(PHONE, id="390"), pytest.param(VIEWPORT_DESKTOP, id="desktop"))
THEMES = ("light", "dark")
BLOCK = "#fleet-section-diagnostics"
SELECT = BLOCK + " .diag-period select"
WCAG_AA_NORMAL_TEXT = 4.5


def _seed(state_dir, seeds):
    fleet = fx.seed_fleet(state_dir)
    seeds.append(fleet)
    frame = device_dirs.resolve_state_dir(state_dir, device_dirs.state_path_for(fleet.live_id))
    now = datetime.now(timezone.utc)
    # A period never starts before the first check-in, so the check-ins begin before the crash.
    health_seed.seed_epoch(frame, now - timedelta(days=6), 1800)
    health_seed.seed_checkins(
        frame, now - timedelta(days=5), now, 1800, diag_header=diag_seed.HEALTHY_HEADER)
    health_seed.seed_event(frame, now - timedelta(days=3), history_diag.EVENT_CRASH, "wifi")


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    """Five days of check-ins on the live frame and one crash three days ago."""
    seeds = []
    server = module_app_server_factory(
        seed=lambda state_dir: _seed(state_dir, seeds), fake_providers=True)
    return ConsoleRig(server, seeds[0])


def _crashes(page):
    row = page.locator(BLOCK + " li.diag-count").filter(has_text="Crashes")
    return row, row.locator(".row__value").inner_text().strip()


def _colour(locator):
    return locator.evaluate("e => getComputedStyle(e).color")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_period_choice_changes_the_counts(new_context, rig, viewport, theme):
    path = "/fleet?frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, viewport, theme=theme) as page:
        heading = page.locator(BLOCK + " > h2.section-label")
        choice = page.locator(SELECT)
        expect(choice).to_have_value("7d")
        # The choice is on the heading's line, at its right end.
        head, box = heading.bounding_box(), choice.bounding_box()
        assert box["y"] < head["y"] + head["height"] and box["y"] + box["height"] > head["y"]
        block = page.locator(BLOCK).bounding_box()
        assert box["x"] + box["width"] >= block["x"] + block["width"] - 24, (box, block)
        assert box["x"] > block["x"] + block["width"] / 2, (box, block)
        row, value = _crashes(page)
        assert value == "1"
        error = _colour(row.locator(".row__value"))
        assert _colour(row.locator(".console-row-icon")) == error

        choice.select_option("24h")
        page.wait_for_url("**period=24h#fleet-section-diagnostics")
        page.locator(BLOCK).wait_for(state="visible")
        expect(page.locator(SELECT)).to_have_value("24h")
        expect(page.locator(BLOCK + " > h2.section-label")).to_be_in_viewport()
        row, value = _crashes(page)
        assert value == "0"
        # A zero count keeps the muted icon of every other row.
        icon = _colour(row.locator(".console-row-icon"))
        muted = _colour(page.locator(BLOCK + " li.diag-count").filter(
            has_text="Redraws").locator(".console-row-icon"))
        assert icon == muted and icon != error


@pytest.mark.parametrize("theme", THEMES)
def test_the_choice_has_a_finger_sized_target_and_readable_text_on_a_phone(
        new_context, rig, theme):
    path = "/fleet?frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, PHONE, theme=theme) as page:
        choice = page.locator(SELECT)
        choice.scroll_into_view_if_needed()
        assert choice.bounding_box()["height"] >= 44 - 0.5
        assert_touch_target(page, choice)
        assert ink_contrast(choice) >= WCAG_AA_NORMAL_TEXT


@pytest.mark.parametrize("theme", THEMES)
def test_the_choice_text_is_readable_on_a_desktop(new_context, rig, theme):
    path = "/fleet?frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, VIEWPORT_DESKTOP, theme=theme) as page:
        assert ink_contrast(page.locator(SELECT)) >= WCAG_AA_NORMAL_TEXT
