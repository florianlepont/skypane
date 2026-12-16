# SPDX-License-Identifier: AGPL-3.0-only
"""The Change Wi-Fi block of Frame settings follows the frame without a reload: the background
refresh swaps it (the group and its dialog) on each 30 s tick, and never while its
confirmation dialog is open. The page's key on <body> is its own, not Account's, though the
navigation still marks Account."""
import datetime

import pytest

import update_settings_support as uss
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import history_db, wifi_setup_request

pytestmark = pytest.mark.browser

CAPABLE = "fw-v1.3.0"
GROUP = 'section[aria-labelledby="frame-settings-wifi"]'
# One 30 s tick of companion/static/freshness.js, plus margin.
_TICK_MS = 31000


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    built.write_report({uss.OWNED_MAC: (CAPABLE, [])})
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=30)
    with history_db.open_db(built.frame_dir) as conn:
        history_db.record_device_health(
            conn, moment.isoformat(), battery_mv=4000, fw_version=CAPABLE)
    yield built
    built.server.stop()


def _open(new_context, rig):
    context = new_context(viewport=VIEWPORT_DESKTOP)
    base = rig.server.base_url()
    name, value = rig.cookies["owner"].split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"}])
    page = context.new_page()
    page.clock.install()
    page.goto(base + rig.path("/frame-settings"))
    page.wait_for_load_state("networkidle")
    return context, page


def test_a_request_made_elsewhere_shows_after_one_tick(new_context, rig):
    context, page = _open(new_context, rig)
    try:
        assert page.evaluate("document.body.dataset.refreshPage") == "frame-settings"
        assert page.locator('.sidebar-nav [aria-current="page"]').count() == 1
        before = page.locator(GROUP).inner_text()

        # Someone else (here the administrator) asks the frame to change network.
        wifi_setup_request.request(rig.frame_dir, "admin@example.test")
        page.clock.run_for(_TICK_MS)
        page.wait_for_function(
            "a => document.querySelector(a.sel).innerText !== a.was",
            arg={"sel": GROUP, "was": before}, timeout=10000)
        assert page.locator(GROUP + " li[data-wifi-wait]").count() == 1
    finally:
        context.close()


def test_an_open_confirmation_is_never_swapped(new_context, rig):
    context, page = _open(new_context, rig)
    try:
        page.evaluate("document.querySelector('#wifi-change-confirm').showModal()")
        page.evaluate("document.querySelector('#wifi-change-confirm').dataset.mark = 'kept'")
        wifi_setup_request.request(rig.frame_dir, "admin@example.test")
        page.clock.run_for(_TICK_MS)
        page.wait_for_load_state("networkidle")
        assert page.evaluate(
            "document.querySelector('#wifi-change-confirm').dataset.mark") == "kept"
    finally:
        context.close()
