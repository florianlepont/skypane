# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the hardware-type selector on the fleet Versions page: at 360 and
1280 px, in both languages, one type's block shows under a selector whose segments are 44px
targets and fit the screen; a keyboard reaches and activates a segment; with scripts blocked a
segment is a plain link and an action on the shown type lands back on that type."""
import pytest

import release_policy_support as rps

from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_release_policy_helpers import (
    HIT_FLOOR, NEW, ROUTE, SIM, VIEWPORTS, open_page as _open, seed_rollout)
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _no_js_page)
from companion.test_device_helpers import start_fleet_app
from server import hardware

pytestmark = pytest.mark.browser

LEGACY = hardware.LEGACY_KEY
NAV = "nav.release-type-nav"


def _seed_two_types(fleet):
    """The rollout of the simulated type, plus a legacy type with a release and nothing
    promoted (so its block is the promote card and its segment carries a hint)."""
    seed_rollout(fleet)
    rps.publish(fleet.live.state_dir, "fw-v1.0.0", notes=["first"], hardware_type=LEGACY)


@pytest.fixture(scope="module")
def two_type_app(module_app_server_factory):
    return start_fleet_app(module_app_server_factory, seed_extra=_seed_two_types)


@pytest.fixture
def writable_app(make_app_server):
    return start_fleet_app(make_app_server, seed_extra=_seed_two_types)


def _shown(page):
    return page.locator(".release-policy:visible").evaluate_all(
        "nodes => nodes.map(n => n.getAttribute('data-type'))")


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_selector_fits_and_its_segments_are_44px_targets(
        new_context, two_type_app, viewport, lang):
    context, page = _open(new_context, two_type_app, viewport, lang)
    try:
        where = "type selector %d/%s" % (viewport["width"], lang)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        assert len(_shown(page)) == 1
        nav = page.locator(NAV)
        box = nav.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"] + 0.5, (where, box)
        links = nav.locator("a")
        assert links.count() == 2
        for index in range(2):
            link = links.nth(index).bounding_box()
            assert link["height"] >= tap_floor(page, HIT_FLOOR) - 0.5, (where, index, link)
            assert link["x"] >= box["x"] - 0.5
            assert link["x"] + link["width"] <= box["x"] + box["width"] + 0.5
        assert nav.locator("a[aria-current=page]").count() == 1
    finally:
        context.close()


def test_a_segment_switches_the_block_and_the_address_names_the_type(new_context, two_type_app):
    context, page = _open(new_context, two_type_app, VIEWPORT_MIN_SUPPORTED)
    try:
        other = page.locator(NAV + " a:not([aria-current=page])")
        other_type = other.get_attribute("data-type")
        shown_before = _shown(page)
        with page.expect_navigation():
            other.click()
        assert page.url.endswith("%s?type=%s" % (ROUTE, other_type))
        page.locator(".release-policy").first.wait_for(state="visible")
        assert _shown(page) == [other_type] and _shown(page) != shown_before
        assert page.locator(NAV + " a[aria-current=page]").get_attribute("data-type") == other_type
    finally:
        context.close()


def test_a_keyboard_reaches_a_segment_and_enter_switches_the_type(new_context, two_type_app):
    context, page = _open(new_context, two_type_app, VIEWPORT_MIN_SUPPORTED)
    try:
        other = page.locator(NAV + " a:not([aria-current=page])")
        other_type = other.get_attribute("data-type")
        other.focus()
        outline = other.evaluate("n => getComputedStyle(n).outlineStyle")
        assert outline != "none"
        with page.expect_navigation():
            page.keyboard.press("Enter")
        assert page.url.endswith("?type=%s" % other_type)
    finally:
        context.close()


def test_with_scripts_blocked_a_segment_is_a_link_and_an_action_stays_on_its_type(
        new_context, writable_app):
    with _no_js_page(
            new_context, writable_app.server.base_url(), "%s?type=%s" % (ROUTE, SIM),
            VIEWPORT_MIN_SUPPORTED, reduced_motion="reduce") as page:
        assert _shown(page) == [SIM]
        with page.expect_navigation():
            page.locator(NAV + " a[data-type=%s]" % LEGACY).click()
        assert page.url.endswith("?type=%s" % LEGACY) and _shown(page) == [LEGACY]
        with page.expect_navigation():
            page.locator(NAV + " a[data-type=%s]" % SIM).click()
        with page.expect_navigation():
            page.get_by_role("button", name="Pause", exact=True).click()
        assert page.url.endswith("?type=%s" % SIM)
        assert _shown(page) == [SIM]
        assert NEW in page.locator(".toast").first.inner_text()
        assert "Release paused" in page.locator(".toast").first.inner_text()


def test_a_type_with_nothing_promoted_is_hinted_in_the_selector(new_context, two_type_app):
    context, page = _open(new_context, two_type_app, VIEWPORT_MIN_SUPPORTED)
    try:
        hinted = page.locator(NAV + " a[data-type=%s]" % LEGACY)
        assert hinted.locator(".release-type-nav__dot").count() == 1
        assert "No promoted release" in hinted.text_content()
        assert page.locator(NAV + " a[data-type=%s] .release-type-nav__dot" % SIM).count() == 0
    finally:
        context.close()
