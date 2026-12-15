# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the wizard's "Your name" step: /start opens it for
the owner of a frame whose wizard is open, the page fits a 360px phone and a
1280px desktop in both themes and languages, Back leads to the email page
and Continue saves the names and moves on."""
import os

import pytest

from co_manager_browser_support import Rig, _no_sideways_scroll, _open
from server import device_dirs, fleet_db, wizard_state

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
TITLES = {"en": "Your name", "fr": "Votre nom"}
FIRST = {"en": "First name", "fr": "Prénom"}
LAST = {"en": "Last name", "fr": "Nom"}
CONTINUE = {"en": "Continue", "fr": "Continuer"}
BACK = {"en": "Back", "fr": "Retour"}


@pytest.fixture
def rig(app_server_in_process):
    rig = Rig(app_server_in_process)
    wizard_state.start(os.path.join(
        rig.state_dir, device_dirs.DEVICES_DIRNAME, rig.seed.owned_id))
    return rig


def _names(rig):
    conn = fleet_db.connect(rig.state_dir)
    try:
        return fleet_db.get_user_names(conn, rig.seed.owner_id)
    finally:
        conn.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_the_name_step_fits_and_saves(rig, new_context, viewport, scheme, lang):
    context, page = _open(new_context, rig, "owner", path="/start", lang=lang,
                          viewport=viewport, color_scheme=scheme)
    try:
        page.wait_for_url("**/start/name")
        assert page.locator("h1").inner_text() == TITLES[lang]
        assert page.locator(".wizard-steps span.is-done").count() == 5
        assert _no_sideways_scroll(page)
        back = page.get_by_role("link", name=BACK[lang])
        assert back.bounding_box()["height"] >= 44 - 1
        page.get_by_label(FIRST[lang]).fill("Camille")
        page.get_by_label(LAST[lang], exact=True).fill("Martin")
        button = page.get_by_role("button", name=CONTINUE[lang])
        assert button.bounding_box()["height"] >= 44 - 1
        button.click()
        page.wait_for_url("**/devices/%s/" % rig.seed.owned_id)
        assert _names(rig) == ("Camille", "Martin")
    finally:
        context.close()


def test_back_shows_the_address_and_continue_returns_to_the_name(rig, new_context):
    context, page = _open(new_context, rig, "owner", path="/start/name", lang="en",
                          viewport={"width": 390, "height": 844})
    try:
        page.get_by_role("link", name="Back").click()
        page.wait_for_url("**/start/address")
        field = page.get_by_label("Email")
        assert field.input_value().startswith("owner.") and field.get_attribute("readonly") is not None
        page.get_by_role("link", name="Continue").click()
        page.wait_for_url("**/start/name")
    finally:
        context.close()
