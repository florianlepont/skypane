# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the fleet Versions page for an administrator: at 360 and 1280 px, in
both languages, the rollout card, the release policy rows and the Frames in error block fit
without sideways scrolling and every button and select is at least 44px tall; with scripts
blocked, Pause and Retry complete their POST and land back on the Versions page with the toast."""
import pytest

from companion.browser.test_browser_release_policy_helpers import (
    HIT_FLOOR, NEW, ROUTE, SIM, VIEWPORTS, open_page as _open, seed_rollout as _seed_rollout)
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _no_js_page)
from companion.browser.test_browser_console_helpers import tap_floor
from companion.test_device_helpers import start_fleet_app

pytestmark = pytest.mark.browser


def _page_path(server, route):
    """`route` as the path the server answers for a frame's page, for helpers that join a base
    address and a path themselves."""
    return server.url(route)[len(server.base_url()):]


@pytest.fixture(scope="module")
def rollout_app(module_app_server_factory):
    return start_fleet_app(module_app_server_factory, seed_extra=_seed_rollout)


@pytest.fixture
def writable_app(make_app_server):
    return start_fleet_app(make_app_server, seed_extra=_seed_rollout)


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_page_fits_the_screen_and_its_controls_are_44px(new_context, rollout_app, viewport, lang):
    context, page = _open(new_context, rollout_app, viewport, lang)
    try:
        where = "release policy %d/%s" % (viewport["width"], lang)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        for selector in (".update-cta--rollout", ".release-policy-errors", ".release-policy-rows"):
            box = page.locator(selector).first.bounding_box()
            assert box is not None, (where, selector)
            assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"] + 0.5, (
                where, selector, box)
        controls = page.locator("main button:visible, main select:visible")
        assert controls.count() >= 4
        for index in range(controls.count()):
            box = controls.nth(index).bounding_box()
            assert box["height"] >= tap_floor(page, HIT_FLOOR) - 0.5, (where, index, box)
    finally:
        context.close()


@pytest.mark.parametrize("lang,label", (("en", "Release policy"), ("fr", "Politique de version")))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_navigation_entry_is_visible_current_and_fits(
        new_context, rollout_app, viewport, lang, label):
    context, page = _open(new_context, rollout_app, viewport, lang)
    try:
        where = "release policy nav %d/%s" % (viewport["width"], lang)
        wide = viewport["width"] >= 960
        if not wide:
            page.locator("summary.tab-bar__link").click()
        scope = page.locator(".sidebar-nav" if wide else ".tab-bar__more-panel")
        link = scope.locator('a[href="%s"]' % ROUTE)
        assert link.inner_text().strip() == label, where
        assert link.get_attribute("aria-current") == "page", where
        box = link.bounding_box()
        assert box is not None and box["x"] >= 0, (where, box)
        assert box["x"] + box["width"] <= viewport["width"] + 0.5, (where, box)
        assert box["height"] >= tap_floor(page, HIT_FLOOR) - 0.5, (where, box)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
    finally:
        context.close()


def test_the_frames_in_error_row_names_the_frame_and_links_to_it(new_context, rollout_app):
    context, page = _open(new_context, rollout_app, VIEWPORT_MIN_SUPPORTED)
    try:
        rows = page.locator(".release-policy-errors li.row")
        assert rows.count() == 1
        assert rows.first.locator(".row__label").inner_text() == "sim-1"
        link = rows.first.locator("a.row__main")
        assert (link.get_attribute("href") or "").startswith("/fleet?frame=")
        assert link.get_attribute("href").endswith("&view=versions")
    finally:
        context.close()


def test_pause_completes_with_scripts_blocked_and_lands_on_the_versions_page(
        new_context, writable_app):
    with _no_js_page(
            new_context, writable_app.server.base_url(),
            _page_path(writable_app.server, ROUTE), VIEWPORT_MIN_SUPPORTED,
            reduced_motion="reduce") as page:
        with page.expect_navigation():
            page.get_by_role("button", name="Pause", exact=True).click()
        assert page.url.endswith("%s?type=%s" % (ROUTE, SIM))
        assert page.locator("h1").first.inner_text() == "Release policy"
        assert "Release paused" in page.locator(".toast").first.inner_text()
        assert NEW in page.locator(".toast").first.inner_text()


def test_retry_completes_with_scripts_blocked_and_the_frame_leaves_the_block(
        new_context, writable_app):
    with _no_js_page(
            new_context, writable_app.server.base_url(),
            _page_path(writable_app.server, ROUTE), VIEWPORT_MIN_SUPPORTED,
            reduced_motion="reduce") as page:
        with page.expect_navigation():
            page.get_by_role("button", name="Retry sim-1").click()
        assert page.url.endswith("%s?type=%s" % (ROUTE, SIM))
        assert page.locator("h1").first.inner_text() == "Release policy"
        assert "Attempts reset" in page.locator(".toast").first.inner_text()
        assert page.locator(".release-policy-errors").count() == 0


_ACTIONS = """() => {
  const box = e => { const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom}; };
  const card = document.querySelector('.update-cta--rollout');
  const names = [...document.querySelectorAll('.update-actions form')].map(f => ({
    action: f.getAttribute('action'), inCard: card.contains(f), box: box(f)}));
  return {card: box(card), forms: names, edge: getComputedStyle(card).borderTopWidth};
}"""


def test_pause_and_stop_sit_on_the_rollout_block_at_its_right(new_context, rollout_app):
    context, page = _open(new_context, rollout_app, {"width": 1280, "height": 900}, "en")
    try:
        found = page.evaluate(_ACTIONS)
    finally:
        context.close()
    in_card = [f for f in found["forms"] if f["inCard"]]
    assert [f["action"] for f in in_card] == ["/update/pause", "/update/recommend/clear"], found
    assert all(f["box"]["right"] <= found["card"]["right"] for f in in_card), found
    assert all(f["box"]["left"] > (found["card"]["left"] + found["card"]["right"]) / 2
               for f in in_card), found
    assert found["edge"] == "1px", found
    outside = [f for f in found["forms"] if not f["inCard"]]
    assert not any(f["action"] in ("/update/pause", "/update/recommend/clear") for f in outside), found
