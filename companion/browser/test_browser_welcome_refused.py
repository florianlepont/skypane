# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the page a refused welcome link answers with: the
sign-in card fits a 360px phone and a 1280px desktop without sideways
scrolling, in both themes and both languages, and its Sign in button is a
full tap target leading to the sign-in page."""
import pytest

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
TITLES = {"en": "This link no longer works", "fr": "Ce lien ne marche plus"}
MIN_TAP_PX = 44


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_the_refused_page_fits_and_leads_to_sign_in(
        app_server_in_process, new_context, viewport, scheme, lang):
    server = app_server_in_process
    context = new_context(viewport=viewport, color_scheme=scheme)
    try:
        context.add_cookies([{"name": "sp_ui_lang", "value": lang, "url": server.base_url()}])
        page = context.new_page()
        response = page.goto(server.base_url() + "/welcome?t=ZZZZZZZZZZZZZZZZZZZZZZZZZ2")
        assert response.status == 404
        assert page.locator("h1").inner_text() == TITLES[lang]
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        card = page.locator(".login-card").bounding_box()
        assert card["x"] >= 0 and card["x"] + card["width"] <= viewport["width"]
        button = page.locator("a.login-signin")
        assert button.bounding_box()["height"] >= MIN_TAP_PX - 1
        button.click()
        page.wait_for_url("**/login")
    finally:
        context.close()
