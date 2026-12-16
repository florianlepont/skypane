# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the Account page's Email row against the loopback
fake Auth0: the row opens the "Change your email address" sheet on a phone
(a dialog on a desktop) that fits the narrowest supported phone, the
browser refuses an empty field and takes an address, and Cancel closes it."""
import pytest

from co_manager_browser_support import _no_sideways_scroll
from companion.conftest import (
    MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION, MGMT_TEST_CONNECTION_ID)
from companion_app_server import login_via_auth0

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 390, "height": 844}, {"width": 360, "height": 640},
             {"width": 1440, "height": 900})


@pytest.fixture
def signed_in(auth0_rig):
    fake = auth0_rig.fake
    fake.enable_management(
        MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION,
        MGMT_TEST_CONNECTION_ID)
    auth0_rig.server.apply_env(fake.mgmt_env())
    auth0_rig.invite("camille@example.test")
    login = login_via_auth0(
        auth0_rig.server, fake, sub="auth0|camille", email="camille@example.test")
    return auth0_rig.server, login.session_cookie


def _open(new_context, server, cookie, viewport, lang):
    context = new_context(viewport=viewport)
    name, value = cookie.split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": server.base_url()},
        {"name": "sp_ui_lang", "value": lang, "url": server.base_url()}])
    page = context.new_page()
    page.goto(server.url("/account"))
    page.locator("main").wait_for(state="visible")
    return context, page


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: "%dx%d" % (v["width"], v["height"]))
def test_the_row_opens_the_sheet_that_fits_and_cancel_closes_it(
        signed_in, new_context, viewport):
    server, cookie = signed_in
    context, page = _open(new_context, server, cookie, viewport, "fr")
    try:
        page.locator("li.account-address a.row__main").click()
        dialog = page.locator("dialog#dlg-account-address")
        dialog.wait_for(state="visible")
        assert "Changer d’adresse mail" in dialog.inner_text()
        assert _no_sideways_scroll(page)
        field = dialog.locator("input#dlg-account-address-email")
        assert field.evaluate("el => el.validity.valueMissing")
        field.fill("camille.martin@example.test")
        assert field.evaluate("el => el.checkValidity()")
        dialog.get_by_role("link", name="Annuler").click()
        dialog.wait_for(state="hidden")
    finally:
        context.close()
