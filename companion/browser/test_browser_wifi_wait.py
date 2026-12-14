# SPDX-License-Identifier: AGPL-3.0-only
"""The Console's Change Wi-Fi row while it waits for the frame: it turns, and it follows the
frame without a reload, from its setup screen to back on a network."""
import datetime
import time

import pytest

import update_settings_support as uss
from companion.browser.test_browser_console_helpers import console_page
from server import history_db, wifi_setup_request

CAPABLE = "fw-v1.3.0"
PHONE = {"width": 390, "height": 844}
ROW = "li.wifi-change-option"


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    built.write_report({uss.OWNED_MAC: (CAPABLE, [])})
    yield built
    built.server.stop()


def _checked_in(rig, seconds_ago, battery_mv):
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds_ago)
    with history_db.open_db(rig.frame_dir) as conn:
        history_db.record_device_health(
            conn, moment.isoformat(), battery_mv=battery_mv, fw_version=CAPABLE)


def test_the_waiting_row_turns_and_updates_once_the_frame_is_back(new_context, rig):
    wifi_setup_request.request(rig.frame_dir, "admin@example.test")
    assert wifi_setup_request.take(rig.frame_dir, CAPABLE, now=time.time() - 120)
    _checked_in(rig, 121, 4000)
    path = "/fleet?frame=%s&tab=settings" % rig.device_id
    with console_page(new_context, rig.server, path, PHONE, lang="fr", reduced_motion="no-preference") as page:
        row = page.locator(ROW)
        assert row.get_attribute("data-wifi-wait") is not None
        assert page.locator(ROW + " .wifi-wait").evaluate(
            "el => getComputedStyle(el).animationName") == "skypane-spin"
        # The setup section is on screen: the page came back to Settings, not to its top.
        assert page.evaluate("() => window.scrollY") > 0
        _checked_in(rig, 5, 4010)
        page.wait_for_function(
            "s => !document.querySelector(s).hasAttribute('data-wifi-wait')", arg=ROW,
            timeout=25000)
        assert "Reconnecté à un réseau à" in row.text_content()
        assert page.locator(ROW + " .wifi-wait").count() == 0
