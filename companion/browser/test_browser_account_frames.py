# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the My frames card on Account: each frame row opens
the frame's Home and carries one 44px settings gear to that frame's Frame
settings page (named for the frame, no chevron, nothing overlapping), the same
for an owned and a shared frame, geometry and tap targets at 360 and 1280px in
both languages and themes, the gear working with scripts blocked, and no
administrator vocabulary on a user's page. The rename, access and leave
dialogs are exercised on the Frame settings page, in test_browser_frame_settings.py."""
import re

import pytest

from co_manager_browser_support import (
    MIN_TAP_PX, SUBPIXEL, Rig, _no_sideways_scroll, _open)
from companion.browser.test_browser_ux_helpers import UI_THEMES_EXPLICIT, VIEWPORT_MIN_SUPPORTED

pytestmark = pytest.mark.browser

LANGS = ("en", "fr")
VIEWPORTS = (VIEWPORT_MIN_SUPPORTED, {"width": 1280, "height": 900})
GEAR = {"en": "Frame settings: Kitchen", "fr": "Réglages du cadre\u00a0: Kitchen"}
# Words an ordinary user's page must never carry.
ADMIN_WORDS = re.compile(r"\b(Admin\w*|Console|Fleet|Releases?|Device)\b", re.IGNORECASE)


class AccountRig(Rig):
    def __init__(self, server):
        super().__init__(server)
        self.settings = "/devices/%s/frame-settings" % self.seed.owned_id

    def row(self, page):
        return page.locator("li.account-frame", has_text="Kitchen")


@pytest.fixture
def arig(app_server_in_process):
    return AccountRig(app_server_in_process)


def _open_account(new_context, rig, who, lang="en", theme=None,
                  viewport=VIEWPORT_MIN_SUPPORTED, query="", **context_kwargs):
    return _open(
        new_context, rig, who, path="/account" + query, lang=lang, theme=theme,
        viewport=viewport, **context_kwargs)


@pytest.mark.parametrize("who", ["owner", "co"])
def test_the_gear_opens_the_frames_settings_and_the_row_opens_its_home(
        new_context, arig, who):
    context, page = _open_account(new_context, arig, who)
    try:
        arig.row(page).get_by_role("link", name="Frame settings").click()
        page.wait_for_url("**/frame-settings")
        assert page.locator("h1").inner_text().strip() == "Frame settings"
        assert page.locator("main").inner_text().count("Kitchen") >= 1
        page.go_back()
        arig.row(page).locator("a.row__main").click()
        page.wait_for_url("**/devices/%s/" % arig.seed.owned_id)
    finally:
        context.close()


@pytest.mark.parametrize("who", ["owner", "co"])
def test_the_gear_works_with_scripts_blocked(new_context, arig, who):
    context, page = _open_account(new_context, arig, who, java_script_enabled=False)
    try:
        arig.row(page).locator("a.account-frame__action").click()
        page.wait_for_url("**/frame-settings")
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("who", ["owner", "co"])
def test_the_card_and_its_gear_fit_and_meet_the_tap_targets(
        new_context, arig, who, lang, theme, viewport):
    context, page = _open_account(
        new_context, arig, who, lang=lang, theme=theme, viewport=viewport)
    try:
        assert _no_sideways_scroll(page)
        row = arig.row(page)
        assert row.locator("a[data-modal-open]").count() == 0
        assert page.locator("dialog:not(#dlg-account-name):not(#dlg-account-delete)").count() == 0
        gear = row.locator("a.account-frame__action")
        assert gear.count() == 1
        assert gear.inner_text() == ""
        assert gear.get_attribute("aria-label") == GEAR[lang]
        assert gear.get_attribute("href") == arig.settings
        assert gear.locator("svg").count() == 1
        row_box, gear_box = row.bounding_box(), gear.bounding_box()
        assert gear_box["width"] >= MIN_TAP_PX - SUBPIXEL
        assert gear_box["height"] >= MIN_TAP_PX - SUBPIXEL
        assert row.locator(".account-frame__status").bounding_box()["y"] >= row_box["y"] - SUBPIXEL
        assert gear_box["x"] + gear_box["width"] <= row_box["x"] + row_box["width"] + SUBPIXEL
        assert row_box["x"] + row_box["width"] - (gear_box["x"] + gear_box["width"]) <= 24
        main_box = row.locator("a.row__main").bounding_box()
        assert main_box["width"] >= 120, "the name keeps room"
        assert main_box["x"] + main_box["width"] <= gear_box["x"] + SUBPIXEL, "no overlap"
        if who == "owner":
            assert row_box["height"] <= 100, "the gear adds no more than one line to the row"
        assert row.locator(".row__chevron").count() == 0
        assert not row.locator(".account-frame__line", has_text="XIAO").count()
        assert main_box["height"] > 0
        assert row.locator('.account-frame__status [role="img"]').count() == 1
        picture = row.locator(".account-frame__pic").bounding_box()
        name_box = row.locator(".row__label").bounding_box()
        assert picture["width"] >= 40 and picture["height"] >= 50
        assert picture["x"] + picture["width"] <= name_box["x"] + SUBPIXEL
        assert row.locator(".account-frame__status").inner_text().count("ago") <= 1
        assert "Seen" in row.locator(".account-frame__status").inner_text() or (
            "Not seen" in row.locator(".account-frame__status").inner_text()) or lang == "fr"
        card_box = page.locator('[aria-labelledby="account-frames"]').bounding_box()
        assert card_box["x"] >= -SUBPIXEL
        assert card_box["x"] + card_box["width"] <= viewport["width"] + SUBPIXEL
        assert page.locator("section[aria-labelledby='account-updates']").count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("who", ["owner", "co"])
def test_a_users_account_carries_no_administrator_vocabulary(new_context, arig, who):
    context, page = _open_account(new_context, arig, who)
    try:
        visible = page.locator("body").inner_text()
        assert not ADMIN_WORDS.search(visible), ADMIN_WORDS.search(visible).group(0)
        nav = page.locator("nav").all_inner_texts()
        assert not ADMIN_WORDS.search(" ".join(nav))
    finally:
        context.close()
