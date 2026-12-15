# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the Account page's Name row: tapping it opens the
"Your name" sheet on a phone (a dialog on a desktop), saving brings the
person back to the page with the name on the row, and the sheet fits the
narrowest supported phone without sideways scrolling."""
import pytest

from co_manager_browser_support import Rig, _no_sideways_scroll, _open

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 390, "height": 844}, {"width": 360, "height": 640},
             {"width": 1440, "height": 900})


@pytest.fixture
def rig(app_server_in_process):
    return Rig(app_server_in_process)


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: "%dx%d" % (v["width"], v["height"]))
def test_the_name_row_opens_the_sheet_and_saving_shows_the_name(rig, new_context, viewport):
    context, page = _open(new_context, rig, "owner", path="/account", lang="fr",
                          viewport=viewport)
    try:
        row = page.locator("li.account-name a.row__main")
        assert "Ajouter" in row.inner_text()
        row.click()
        dialog = page.locator("dialog#dlg-account-name")
        dialog.wait_for(state="visible")
        assert _no_sideways_scroll(page)
        dialog.get_by_label("Prénom").fill("Camille")
        dialog.get_by_label("Nom", exact=True).fill("Martin")
        dialog.get_by_role("button", name="Enregistrer").click()
        page.wait_for_url("**/account")
        page.locator("main").wait_for(state="visible")
        assert "Camille Martin" in page.locator("li.account-name").inner_text()
        assert not page.locator("dialog#dlg-account-name").is_visible()
    finally:
        context.close()


def test_cancel_closes_the_sheet_and_keeps_the_stored_name(rig, new_context):
    context, page = _open(new_context, rig, "owner", path="/account", lang="en",
                          viewport={"width": 390, "height": 844})
    try:
        page.locator("li.account-name a.row__main").click()
        dialog = page.locator("dialog#dlg-account-name")
        dialog.wait_for(state="visible")
        dialog.get_by_label("First name").fill("Someone")
        dialog.get_by_role("link", name="Cancel").click()
        dialog.wait_for(state="hidden")
        assert "Add" in page.locator("li.account-name").inner_text()
    finally:
        context.close()
