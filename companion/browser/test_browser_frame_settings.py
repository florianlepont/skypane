# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of a frame's Frame settings page: an owner adds and
removes a co-manager in the Access group on the page itself (no dialog), a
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
    "en": {"title": "Frame settings", "name": "Name", "access": "Access", "access_group": "Access",
           "leave": "Leave this frame", "confirm": "Leave this frame",
           "stay": "Stay on this frame"},
    "fr": {"title": "Réglages du cadre", "name": "Nom", "access": "Accès", "access_group": "Accès",
           "leave": "Quitter ce cadre", "confirm": "Quitter ce cadre",
           "stay": "Rester sur ce cadre"},
}


class SettingsRig(Rig):
    def __init__(self, server):
        super().__init__(server)
        self.slug = self.seed.owned_id.lower().replace("_", "-")
        self.settings = "/devices/%s/frame-settings" % self.seed.owned_id
        self.group = 'section[aria-labelledby="frame-settings-access"]'
        self.remove = "#dlg-remove-frame-" + self.slug
        self.leave = "#dlg-leave-" + self.slug
        self.rename = "#dlg-rename-" + self.slug
        self.email = "#co-manager-%s-email" % self.slug

    def opener(self, page, dialog):
        return page.locator('a[data-modal-open][href="%s"]' % dialog)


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


def test_an_owner_adds_a_co_manager_from_the_access_group_on_the_page(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner")
    try:
        assert page.locator("dialog[open]").count() == 0
        page.fill(srig.email, INVITED)
        page.locator(srig.group + ' form[action$="/co-managers/add"] button').click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert INVITED in srig.members()
        assert page.locator(
            srig.group + " ul.group > li.row", has_text=INVITED).count() == 1
        toast = page.locator('.toast-region--flash .toast[role="status"]')
        toast.wait_for(state="visible")
        assert "Co-manager added" in toast.inner_text()
        assert page.locator("dialog[open]").count() == 0
        assert _no_sideways_scroll(page)
    finally:
        context.close()


def test_an_address_that_cannot_be_added_shows_the_error_toast_on_the_page(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner")
    try:
        page.fill(srig.email, "nobody-invited@example.test")
        page.locator(srig.group + ' form[action$="/co-managers/add"] button').click()
        page.wait_for_url("**/frame-settings?flash=*")
        toast = page.locator(".toast-region--flash .toast")
        toast.wait_for(state="visible")
        assert "can't be added" in toast.inner_text()
        assert srig.members() == [LONG_CO]
    finally:
        context.close()


def test_the_add_field_refuses_an_empty_or_malformed_address_before_sending(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner")
    try:
        field = page.locator(srig.email)
        assert field.get_attribute("required") is not None
        assert field.get_attribute("type") == "email"
        page.fill(srig.email, "not-an-address")
        page.locator(srig.group + ' form[action$="/co-managers/add"] button').click()
        assert "/frame-settings" in page.url and "flash=" not in page.url
        assert field.evaluate("el => !el.validity.valid")
        assert srig.members() == [LONG_CO]
    finally:
        context.close()


def test_an_owner_removes_a_co_manager_from_the_access_group(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner")
    try:
        page.get_by_role("link", name="Remove %s from this frame" % LONG_CO).click()
        page.locator("dialog.modal--confirm button.btn--danger:visible").click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert srig.members() == []
        assert "Co-manager removed" in page.locator(".toast-region--flash .toast").inner_text()
        assert page.locator(srig.group + " .co-manager__remove").count() == 0
    finally:
        context.close()


def test_a_co_manager_leaves_and_lands_on_a_valid_account_page(new_context, srig):
    context, page = _open_settings(new_context, srig, "co")
    try:
        assert page.locator(srig.group).count() == 0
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
        openers = page.locator("a[data-modal-open]")
        # Rename and the one co-manager's Remove, for an owner; Leave for a co-manager.
        assert openers.count() == (3 if who == "owner" else 1)
        rows = page.locator("li.row a.row__main, .frame-danger a.btn")
        for index in range(rows.count()):
            box = rows.nth(index).bounding_box()
            assert box["height"] >= MIN_TAP_PX - SUBPIXEL, rows.nth(index).inner_text()
            assert box["x"] >= -SUBPIXEL and box["x"] + box["width"] <= viewport["width"] + SUBPIXEL
        if who == "owner":
            assert page.locator("li.row", has_text=labels["name"]).first.inner_text().count(
                "Kitchen") == 1
            # The access items are on the page: every control is 44px and inside the viewport.
            group = page.locator(srig.group)
            assert group.locator("h2.section-label").inner_text() == labels["access_group"]
            for selector in (".co-manager__remove-btn", 'input[type="email"]',
                             'form[action$="/co-managers/add"] button[type="submit"]'):
                box = group.locator(selector).first.bounding_box()
                assert box["height"] >= MIN_TAP_PX - SUBPIXEL, selector
                assert box["x"] >= -SUBPIXEL
                assert box["x"] + box["width"] <= viewport["width"] + SUBPIXEL, selector
            if viewport["width"] == 360:
                long_owner = group.locator(".co-manager__email", has_text=LONG_OWNER)
                assert long_owner.get_attribute("title") == LONG_OWNER
                assert long_owner.evaluate("e => e.scrollWidth > e.clientWidth"), (
                    "the long address is cut with an ellipsis, its title holds the whole")
        action = page.locator(
            '.frame-danger a.btn[href="%s"]' % (srig.remove if who == "owner" else srig.leave))
        action.click()
        dialog = page.locator(srig.remove if who == "owner" else srig.leave)
        dialog.wait_for(state="visible")
        box = dialog.bounding_box()
        assert box["x"] >= -SUBPIXEL and box["x"] + box["width"] <= viewport["width"] + SUBPIXEL
        assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1")
        assert _no_sideways_scroll(page)
        for selector in ("a.modal__dismiss", 'button[type="submit"]'):
            target = dialog.locator(selector).first
            assert target.bounding_box()["height"] >= MIN_TAP_PX - SUBPIXEL, selector
            assert target.bounding_box()["width"] >= MIN_TAP_PX - SUBPIXEL, selector
        if who == "co":
            assert dialog.locator('button[type="submit"]').inner_text() == labels["confirm"]
            assert dialog.locator("a.modal__dismiss").inner_text() == labels["stay"]
    finally:
        context.close()


def test_the_owner_flow_works_with_scripts_blocked(new_context, srig):
    context, page = _open_settings(new_context, srig, "owner", java_script_enabled=False)
    try:
        assert page.locator(srig.group).is_visible()
        page.fill(srig.email, INVITED)
        page.locator(srig.group + ' form[action$="/co-managers/add"] button').click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert INVITED in srig.members()
        assert page.locator(srig.group + " li.row", has_text=INVITED).count() == 1
        page.get_by_role("link", name="Remove %s from this frame" % INVITED).click()
        page.locator("dialog.modal--confirm:target button.btn--danger").click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert INVITED not in srig.members()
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
