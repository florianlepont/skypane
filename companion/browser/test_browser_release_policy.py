# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the fleet Versions page for an administrator: at 360 and 1280 px, in
both languages, the rollout card, the release policy rows and the Frames in error block fit
without sideways scrolling and every button and select is at least 44px tall; with scripts
blocked, Pause and Retry complete their POST and land back on the Versions page with the toast."""
import json

import pytest

import release_policy_support as rps
from skypane_two_device_fleet import sim_hardware_env

from companion import auth
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _no_js_page,
)
from companion.browser.test_browser_console_helpers import tap_floor
from companion.test_device_helpers import start_fleet_app
from server import atomic_io, hardware
from server.firmware import registry as firmware_registry

pytestmark = pytest.mark.browser

SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.1.0"
NEW = "fw-v1.2.0"
PAUSED = "fw-v1.3.0"
ROUTE = "/console/versions"
HIT_FLOOR = 44
VIEWPORTS = (
    ("360", VIEWPORT_MIN_SUPPORTED),
    ("1280", VIEWPORT_DESKTOP),
)


def _seed_rollout(fleet):
    """The simulated type with a promoted release, a paused release and one frame
    (sim-1) that used its three attempts on the promoted release; sim-2 is waiting."""
    root = fleet.live.state_dir
    with sim_hardware_env():
        for version in (OLD, NEW, PAUSED):
            rps.publish(root, version, notes=["note of %s" % version], hardware_type=SIM)
        assert firmware_registry.set_recommended(
            root, NEW, now=rps.NOW, hardware_type=SIM, summary_en="note", summary_fr="note",
        ) == "recommended"
        assert firmware_registry.pause_release(
            root, PAUSED, now=rps.NOW, hardware_type=SIM) == "paused"
        devices = {
            mac: {"fw_version": OLD, "reported_at": rps.NOW, "events": [], "hardware_type": SIM}
            for mac in (fleet.dev_a.mac, fleet.dev_b.mac)}
        atomic_io.atomic_write(
            firmware_registry.device_report_path(root),
            json.dumps({"schema": 1, "next_seq": 40, "devices": devices}))
        path = firmware_registry.registry_path(root, SIM)
        with open(path) as fh:
            document = json.load(fh)
        document["policy"]["devices"].setdefault(NEW, {})[fleet.dev_a.mac] = {
            "attempts": 3, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
        atomic_io.atomic_write(path, json.dumps(document))


@pytest.fixture(scope="module")
def rollout_app(module_app_server_factory):
    return start_fleet_app(module_app_server_factory, seed_extra=_seed_rollout)


@pytest.fixture
def writable_app(make_app_server):
    return start_fleet_app(make_app_server, seed_extra=_seed_rollout)


def _open(new_context, app, viewport, lang="en"):
    from companion_app_server import session_cookie_for_state_dir
    context = new_context(viewport=viewport)
    base = app.server.base_url()
    name, value = session_cookie_for_state_dir(app.server.state_dir).split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}])
    page = context.new_page()
    page.goto(base + ROUTE)
    page.locator(".release-policy").first.wait_for(state="visible")
    return context, page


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
        assert box["height"] >= HIT_FLOOR - 0.5, (where, box)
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
            new_context, writable_app.server.base_url(), ROUTE, VIEWPORT_MIN_SUPPORTED,
            reduced_motion="reduce") as page:
        with page.expect_navigation():
            page.get_by_role("button", name="Pause", exact=True).click()
        assert page.url.endswith(ROUTE)
        assert page.locator("h1").first.inner_text() == "Release policy"
        assert "Release paused" in page.locator(".toast").first.inner_text()
        assert NEW in page.locator(".toast").first.inner_text()


def test_retry_completes_with_scripts_blocked_and_the_frame_leaves_the_block(
        new_context, writable_app):
    with _no_js_page(
            new_context, writable_app.server.base_url(), ROUTE, VIEWPORT_MIN_SUPPORTED,
            reduced_motion="reduce") as page:
        with page.expect_navigation():
            page.get_by_role("button", name="Retry sim-1").click()
        assert page.url.endswith(ROUTE)
        assert page.locator("h1").first.inner_text() == "Release policy"
        assert "Attempts reset" in page.locator(".toast").first.inner_text()
        assert page.locator(".release-policy-errors").count() == 0
