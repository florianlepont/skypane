# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of Delete my account: the red row opens the
confirmation (a sheet on a phone, a dialog on a desktop) that fits the
narrowest supported phone, Cancel closes it and keeps the account, and
Delete lands on the public "Account deleted" page."""
import pytest

from co_manager_browser_support import Rig, _no_sideways_scroll, _open

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 390, "height": 844}, {"width": 360, "height": 640},
             {"width": 1440, "height": 900})


@pytest.fixture
def rig(app_server_in_process):
    return Rig(app_server_in_process)


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: "%dx%d" % (v["width"], v["height"]))
def test_delete_opens_the_confirmation_and_lands_on_the_done_page(rig, new_context, viewport):
    context, page = _open(new_context, rig, "owner", path="/account", lang="fr",
                          viewport=viewport)
    try:
        page.locator("li.account-delete a.row__main").click()
        dialog = page.locator("dialog#dlg-account-delete")
        dialog.wait_for(state="visible")
        assert _no_sideways_scroll(page)
        assert "C’est définitif." in dialog.inner_text()
        dialog.get_by_role("button", name="Supprimer").click()
        page.wait_for_url("**/account/deleted")
        assert page.locator("h1").inner_text() == "Compte supprimé"
        assert _no_sideways_scroll(page)
    finally:
        context.close()


def test_cancel_closes_the_confirmation_and_keeps_the_account(rig, new_context):
    context, page = _open(new_context, rig, "owner", path="/account", lang="en",
                          viewport={"width": 390, "height": 844})
    try:
        page.locator("li.account-delete a.row__main").click()
        dialog = page.locator("dialog#dlg-account-delete")
        dialog.wait_for(state="visible")
        dialog.get_by_role("link", name="Cancel").click()
        dialog.wait_for(state="hidden")
        page.reload()
        assert page.locator("li.account-delete").is_visible()
    finally:
        context.close()
