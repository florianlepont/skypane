# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of a frame's Frame settings page: an owner adds and
removes a co-manager through Access (the dialog reopens on the page), a
co-manager leaves through Leave this frame and lands on a valid Account page,
owned frames offer Name and Access while shared ones offer Leave, the rows and
dialogs meet the tap targets and fit at 360 and 1280px in both languages and
themes, and the same flows work through plain hash links with scripts blocked."""
import pytest

from co_manager_browser_support import (
    INVITED, LONG_CO, LONG_OWNER, MIN_TAP_PX, SUBPIXEL, Rig, _no_sideways_scroll, _open)
from companion.browser.test_browser_ux_helpers import UI_THEMES_EXPLICIT, VIEWPORT_MIN_SUPPORTED

pytestmark = pytest.mark.browser

LANGS = ("en", "fr")
VIEWPORTS = (VIEWPORT_MIN_SUPPORTED, {"width": 1280, "height": 900})
LABELS = {
    "en": {"title": "Frame settings", "name": "Name", "access": "Access",
           "leave": "Leave this frame", "confirm": "Leave this frame",
           "stay": "Stay on this frame"},
    "fr": {"title": "Réglages du cadre", "name": "Nom", "access": "Accès",
           "leave": "Quitter ce cadre", "confirm": "Quitter ce cadre",
           "stay": "Rester sur ce cadre"},
}


class SettingsRig(Rig):
    def __init__(self, server):
        super().__init__(server)
        self.slug = self.seed.owned_id.lower().replace("_", "-")
        self.settings = "/devices/%s/frame-settings" % self.seed.owned_id
        self.access = "#dlg-access-" + self.slug
        self.leave = "#dlg-leave-" + self.slug
        self.rename = "#dlg-rename-" + self.slug
        self.email = "#co-manager-%s-email" % self.slug

    def opener(self, page, dialog):
        return page.locator('li.row a.row__main[href="%s"]' % dialog)


@pytest.fixture
def srig(app_server_in_process):
    return SettingsRig(app_server_in_process)


def _open_settings(new_context, rig, who, lang="en", theme=None,
                   viewport=VIEWPORT_MIN_SUPPORTED, query="", **context_kwargs):
    return _open(
        new_context, rig, who, path=rig.settings + query, lang=lang, theme=theme,
        viewport=viewport, **context_kwargs)


def _wait_focus_on(page, selector):
    page.wait_for_function(
        "(sel) => document.activeElement === document.querySelector(sel)", arg=selector)


def test_an_owner_adds_a_co_manager_from_the_settings_and_the_dialog_reopens(
        new_context, srig):
    context, page = _open_settings(new_context, srig, "owner")
    try:
        srig.opener(page, srig.access).click()
        page.locator(srig.access + "[open]").wait_for(state="visible")
        page.fill(srig.email, INVITED)
        page.locator(srig.access + ' form[action$="/co-managers/add"] button').click()
        page.wait_for_url("**/frame-settings?access=*")
        page.locator(srig.access + "[open]").wait_for(state="visible")
        assert INVITED in srig.members()
        assert page.locator(
            srig.access + " ul.group > li.row", has_text=INVITED).count() == 1
        toast = page.locator('.toast-region--flash .toast[role="status"]')
        toast.wait_for(state="visible")
        assert "Co-manager added" in toast.inner_text()
        page.locator(srig.access + " a.modal__dismiss").click()
        page.wait_for_function(
            "(sel) => !document.querySelector(sel).open", arg=srig.access)
        assert _no_sideways_scroll(page)
    finally:
        context.close()


def test_an_owner_removes_a_co_manager_from_the_settings(new_context, srig):
    context, page = _open_settings(
        new_context, srig, "owner", query="?access=" + srig.seed.owned_id)
    try:
        page.locator(srig.access + "[open]").wait_for(state="visible")
        page.get_by_role("button", name="Remove %s from this frame" % LONG_CO).click()
        page.wait_for_url("**/frame-settings?access=*")
        page.locator(srig.access + "[open]").wait_for(state="visible")
        assert srig.members() == []
    finally:
        context.close()


def test_a_co_manager_leaves_and_lands_on_a_valid_account_page(new_context, srig):
    context, page = _open_settings(new_context, srig, "co")
    try:
        assert page.locator('li.row a.row__main[href="%s"]' % srig.access).count() == 0
        srig.opener(page, srig.leave).click()
        page.locator(srig.leave + "[open]").wait_for(state="visible")
        _wait_focus_on(page, srig.leave + " a.modal__dismiss")
        page.locator(srig.leave + ' button[type="submit"]').click()
        page.wait_for_url("**/account?flash=*")
        assert page.locator("h1").inner_text() == "Account"
        toast = page.locator('.toast-region--flash .toast[role="status"]')
        toast.wait_for(state="visible")
        assert "You left the frame" in toast.inner_text()
        assert page.locator("li.account-frame", has_text="Kitchen").count() == 0
        assert page.locator(".empty-state__heading").inner_text() == (
            "Your frames will appear here")
        assert srig.members() == []
    finally:
        context.close()


def test_stay_on_this_frame_closes_the_leave_dialog_and_keeps_access(new_context, srig):
    context, page = _open_settings(new_context, srig, "co")
    try:
        srig.opener(page, srig.leave).click()
        page.locator(srig.leave + "[open]").wait_for(state="visible")
        page.locator(srig.leave + " a.modal__dismiss").click()
        page.wait_for_function("(sel) => !document.querySelector(sel).open", arg=srig.leave)
        assert LONG_CO in srig.members()
    finally:
        context.close()


def test_escape_closes_the_leave_dialog_and_returns_focus_to_its_row(new_context, srig):
    context, page = _open_settings(new_context, srig, "co")
    try:
        srig.opener(page, srig.leave).click()
        page.locator(srig.leave + "[open]").wait_for(state="visible")
        page.keyboard.press("Escape")
        page.wait_for_function("(sel) => !document.querySelector(sel).open", arg=srig.leave)
        page.wait_for_function(
            "() => document.activeElement && document.activeElement.hasAttribute('data-modal-open')")
    finally:
        context.close()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("who", ["owner", "co"])
def test_the_rows_and_their_dialog_fit_and_meet_the_tap_targets(
        new_context, srig, who, lang, theme, viewport):
    labels = LABELS[lang]
    context, page = _open_settings(
        new_context, srig, who, lang=lang, theme=theme, viewport=viewport)
    try:
        assert page.locator("h1").inner_text().strip() == labels["title"]
        assert _no_sideways_scroll(page)
        opened = ["a.row__main[data-modal-open]"]
        openers = page.locator("li.row " + opened[0])
        assert openers.count() == (2 if who == "owner" else 1)
        rows = page.locator("li.row a.row__main")
        for index in range(rows.count()):
            box = rows.nth(index).bounding_box()
            assert box["height"] >= MIN_TAP_PX - SUBPIXEL, rows.nth(index).inner_text()
            assert box["x"] >= -SUBPIXEL and box["x"] + box["width"] <= viewport["width"] + SUBPIXEL
        if who == "owner":
            assert page.locator("li.row", has_text=labels["name"]).first.inner_text().count(
                "Kitchen") == 1
        action = page.locator(
            'li.row a.row__main[href="%s"]' % (srig.access if who == "owner" else srig.leave))
        action.click()
        dialog = page.locator(srig.access if who == "owner" else srig.leave)
        dialog.wait_for(state="visible")
        box = dialog.bounding_box()
        assert box["x"] >= -SUBPIXEL and box["x"] + box["width"] <= viewport["width"] + SUBPIXEL
        assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1")
        assert _no_sideways_scroll(page)
        selectors = ["a.modal__dismiss", "a.modal__close"]
        selectors += (
            ['form[action$="/co-managers/add"] button[type="submit"]',
             "form.co-manager__remove button"] if who == "owner"
            else ['button[type="submit"]'])
        for selector in selectors:
            target = dialog.locator(selector).first
            assert target.bounding_box()["height"] >= MIN_TAP_PX - SUBPIXEL, selector
            assert target.bounding_box()["width"] >= MIN_TAP_PX - SUBPIXEL, selector
        if who == "owner" and viewport["width"] == 360:
            long_owner = dialog.locator(".co-manager__email", has_text=LONG_OWNER)
            assert long_owner.get_attribute("title") == LONG_OWNER
            assert long_owner.evaluate("e => e.scrollWidth > e.clientWidth"), (
                "the long address is cut with an ellipsis, its title holds the whole")
        if who == "co":
            assert dialog.locator('button[type="submit"]').inner_text() == labels["confirm"]
            assert dialog.locator("a.modal__dismiss").inner_text() == labels["stay"]
    finally:
        context.close()


def test_the_owner_flow_works_through_hash_links_with_scripts_blocked(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner", java_script_enabled=False)
    try:
        srig.opener(page, srig.access).click()
        assert page.locator(srig.access).is_visible()
        page.fill(srig.email, INVITED)
        page.locator(srig.access + ' form[action$="/co-managers/add"] button').click()
        page.wait_for_url("**/frame-settings?access=*")
        assert INVITED in srig.members()
        assert page.locator(srig.access).is_visible()
        assert _no_sideways_scroll(page)
    finally:
        context.close()


def test_the_leave_flow_works_through_hash_links_with_scripts_blocked(new_context, srig):
    context, page = _open_settings(new_context, srig, "co", java_script_enabled=False)
    try:
        srig.opener(page, srig.leave).click()
        assert page.locator(srig.leave).is_visible()
        page.locator(srig.leave + ' button[type="submit"]').click()
        page.wait_for_url("**/account?flash=*")
        assert page.locator("li.account-frame", has_text="Kitchen").count() == 0
        assert srig.members() == []
    finally:
        context.close()
