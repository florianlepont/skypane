# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Updates part of a frame's Frame settings page at
phone width with scripts blocked: reached from the gear on the frame's row on
Account, no sideways scroll in either language, 44px controls, the Install
automatically switch posts and comes back off with its toast, and Install on
the offered release comes back saying the update installs at the next wake.
There is no way to postpone.
"""
import json
import os

import pytest

import release_policy_support as rps
from co_manager_browser_support import MIN_TAP_PX, SUBPIXEL, Rig, _no_sideways_scroll, _open
from companion.browser.test_browser_ux_helpers import VIEWPORT_MIN_SUPPORTED
from companion import device_scope
from server import atomic_io, device_config, hardware
from server.firmware import registry as firmware_registry

pytestmark = pytest.mark.browser

LEGACY = hardware.LEGACY_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"
SUMMARY_EN = "Clearer Wi-Fi reading"


@pytest.fixture
def rig(app_server_in_process):
    built = Rig(app_server_in_process)
    state_dir = built.state_dir
    rps.publish(state_dir, OLD, notes=["first"], hardware_type=LEGACY)
    rps.publish(state_dir, NEW, notes=["second"], hardware_type=LEGACY)
    report = {"schema": 1, "next_seq": 5, "devices": {
        "aa:bb:cc:00:00:02": {"fw_version": OLD, "reported_at": rps.NOW, "events": []}}}
    path = firmware_registry.device_report_path(state_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    atomic_io.atomic_write(path, json.dumps(report))
    firmware_registry.set_recommended(
        state_dir, NEW, now=rps.NOW, hardware_type=LEGACY,
        summary_en=SUMMARY_EN, summary_fr="Lecture Wi-Fi plus claire")
    return built


def _page_path(rig):
    return "/devices/%s/frame-settings" % rig.seed.owned_id


def _open_blocked(new_context, rig, lang="en"):
    return _open(
        new_context, rig, "owner", path="/account", lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)


def _height(locator):
    return locator.bounding_box()["height"]


def test_the_owner_reaches_the_page_from_the_gear_on_account_and_sees_the_frames_version(
        new_context, rig):
    context, page = _open_blocked(new_context, rig)
    try:
        page.locator("li.account-frame", has_text="Kitchen").locator(
            "a.account-frame__action").click()
        page.wait_for_url("**/frame-settings")
        assert page.locator("h1").inner_text().strip() == "Frame settings"
        assert page.locator("main").inner_text().count(OLD) >= 1
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_page_fits_at_360px_and_every_control_is_44px(new_context, rig, lang):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig), lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        assert _no_sideways_scroll(page)
        assert _height(page.locator("button.switch")) >= MIN_TAP_PX - SUBPIXEL
        assert _height(page.locator(".update-cta button")) >= MIN_TAP_PX - SUBPIXEL
        assert page.locator(".update-cta .update-cta__note").inner_text() \
            == ("Clearer Wi-Fi reading" if lang == "en" else "Lecture Wi-Fi plus claire")
    finally:
        context.close()


def test_the_switch_posts_without_scripts_and_comes_back_off(new_context, rig):
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig),
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        assert page.locator("button.switch").get_attribute("aria-checked") == "true"
        page.locator("button.switch").click()
        page.wait_for_url("**/frame-settings?flash=update_mode_ask")
        assert page.locator("button.switch").get_attribute("aria-checked") == "false"
        assert "Automatic updates are off" in page.locator("main").inner_text()
        assert page.locator(".update-cta", has_text="Update available").count() == 1
    finally:
        context.close()


def test_install_without_scripts_accepts_the_offered_release(new_context, rig):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig),
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        page.locator(".update-cta button").click()
        page.wait_for_url("**/frame-settings?flash=update_accepted")
        card = page.locator(".update-cta").inner_text()
        assert "will install at the next wake" in " ".join(card.split())
        assert page.locator(".update-cta button").count() == 0
        texts = page.locator(
            ".update-cta, section[aria-labelledby='update-updates']").all_inner_texts()
        body = " ".join(texts).lower()
        assert "postpone" not in body and "later" not in body
        assert device_config.load_device_config(frame_dir)["update_accepted_version"] == NEW
    finally:
        context.close()
