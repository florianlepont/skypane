# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the wizard's email page: it fits a 360px phone and a
1280px desktop without sideways scrolling in both themes and languages, the
step bar shows four parts done, the field and Continue are full tap targets,
and an unknown address comes back with the field's error."""
import hashlib

import pytest

from companion import welcome, welcome_email
from server import fleet_db, hardware

pytestmark = pytest.mark.browser

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
TITLES = {"en": "Your email", "fr": "Votre adresse mail"}
NOT_INVITED = {"en": "This address has no invitation",
               "fr": "Cette adresse n’a pas d’invitation"}


@pytest.fixture
def server(app_server_in_process):
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE,
                 welcome_email.TOKEN_THROTTLE, welcome_email.ADDRESS_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)
    conn = fleet_db.connect(app_server_in_process.state_dir)
    try:
        fleet_db.register_pending(
            conn, "aa:bb:cc:dd:ee:01", "ab" * 32, hardware.LEGACY_KEY, None)
        pending = fleet_db.get_pending_by_mac(conn, "aa:bb:cc:dd:ee:01")["id"]
        fleet_db.set_pending_claim(
            conn, pending, hashlib.sha256(TOKEN.encode("ascii")).hexdigest())
        conn.commit()
    finally:
        conn.close()
    return app_server_in_process


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_the_email_page_fits_and_refuses_an_unknown_address(
        server, new_context, viewport, scheme, lang):
    context = new_context(viewport=viewport, color_scheme=scheme)
    try:
        context.add_cookies([{"name": "sp_ui_lang", "value": lang, "url": server.base_url()}])
        page = context.new_page()
        page.goto(server.base_url() + "/welcome?t=" + TOKEN)
        page.wait_for_url("**/welcome/address")
        assert page.locator("h1").inner_text() == TITLES[lang]
        assert page.locator(".wizard-steps span.is-done").count() == 4
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        field = page.locator('input[name="email"]')
        button = page.locator("form button[type=submit]")
        for control in (field, button):
            assert control.bounding_box()["height"] >= 44 - 1
        field.fill("nobody@example.test")
        button.click()
        page.locator(".field-error").wait_for()
        assert NOT_INVITED[lang] in page.locator(".field-error").inner_text()
        assert field.input_value() == "nobody@example.test"
    finally:
        context.close()
