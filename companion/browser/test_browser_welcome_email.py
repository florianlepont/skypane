# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the wizard's email page: it fits a 360px phone and a
1280px desktop without sideways scrolling in both themes and languages, the
step bar shows four parts done, the field and Continue are full tap targets,
and any address not yet signed in leads to the code page, which fits the
same way, keeps every control a full tap target and shows a wrong code's
error under the field."""
import hashlib

import pytest

from companion import welcome, welcome_code, welcome_email
from server import fleet_db, hardware

pytestmark = pytest.mark.browser

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
TITLES = {"en": "Your email", "fr": "Votre adresse mail"}
CODE_TITLES = {"en": "Your code", "fr": "Votre code"}
WRONG = {"en": "This code does not match", "fr": "Ce code ne correspond pas"}
_FITS = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"


@pytest.fixture
def server(app_server_in_process):
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE,
                 welcome_email.TOKEN_THROTTLE, welcome_email.ADDRESS_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)
    welcome_code.STORE.reset()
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
def test_the_email_and_code_pages_fit_and_a_wrong_code_shows_its_error(
        server, new_context, viewport, scheme, lang):
    context = new_context(viewport=viewport, color_scheme=scheme)
    try:
        context.add_cookies([{"name": "sp_ui_lang", "value": lang, "url": server.base_url()}])
        page = context.new_page()
        page.goto(server.base_url() + "/welcome?t=" + TOKEN)
        page.wait_for_url("**/welcome/address")
        assert page.locator("h1").inner_text() == TITLES[lang]
        assert page.locator(".wizard-steps span.is-done").count() == 4
        assert page.evaluate(_FITS)
        field = page.locator('input[name="email"]')
        button = page.locator("form button[type=submit]")
        footer_link = page.locator(".wizard-card__help a")
        for control in (field, button, footer_link):
            assert control.bounding_box()["height"] >= 44 - 1
        field.fill("nobody@example.test")
        button.click()
        page.wait_for_url("**/welcome/code")
        assert page.locator("h1").inner_text() == CODE_TITLES[lang]
        assert page.locator(".wizard-steps span.is-done").count() == 4
        assert page.evaluate(_FITS)
        code = page.locator('input[name="code"]')
        actions = (code, page.locator(".wizard-code__form button[type=submit]"),
                   page.locator(".wizard-code__links button"),
                   page.locator(".wizard-code__links a"))
        for control in actions:
            assert control.bounding_box()["height"] >= 44 - 1
        code.fill("123 456")
        page.locator(".wizard-code__form button[type=submit]").click()
        page.locator(".field-error").wait_for()
        assert WRONG[lang] in page.locator(".field-error").inner_text()
        assert page.evaluate(_FITS)
    finally:
        context.close()
