# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the phone bar of a frame that shows photos: two cells
(Home and Account for a user, Home and More for an administrator), each at
least 44px, filling the bar with no horizontal scroll at 390px and 320px."""
import re

import pytest

import frame_profile_support
from nav_spaces_support import admin_page, assert_bar, user_page
from companion.browser.test_browser_ux_helpers import VIEWPORT_PHONE, VIEWPORT_WIDTH_NARROW

pytestmark = pytest.mark.browser

_VIEWPORTS = (
    ("390", VIEWPORT_PHONE),
    ("320", {"width": VIEWPORT_WIDTH_NARROW, "height": VIEWPORT_PHONE["height"]}),
)
_CELL_TEXTS = (
    "() => [...document.querySelectorAll('.tab-bar > a, .tab-bar > details > summary')]"
    ".map(e => e.querySelector('.tab-bar__label').textContent.trim())")


@pytest.mark.parametrize("lang, labels", [("en", ["Home", "Account"]), ("fr", ["Accueil", "Compte"])])
@pytest.mark.parametrize("name, viewport", _VIEWPORTS)
def test_a_user_s_photo_frame_bar_has_two_full_cells(
        new_context, app_server_in_process, name, viewport, lang, labels):
    server = app_server_in_process
    context, page = user_page(new_context, server, viewport, lang=lang)
    frame_id = re.search(r"/devices/(d_[0-9a-f]+)/", page.url).group(1)
    frame_profile_support.set_frame_profile(server.state_dir, frame_id, "photo")
    page.reload()
    page.locator("main").wait_for(state="visible")
    assert page.evaluate(_CELL_TEXTS) == labels
    assert_bar(page, 2, "user photo frame at %s" % name)
    context.close()


@pytest.mark.parametrize("name, viewport", _VIEWPORTS)
def test_an_administrator_s_photo_frame_bar_has_home_and_more(
        new_context, app_server_in_process, name, viewport):
    server = app_server_in_process

    def photo_home(seed):
        frame_profile_support.set_frame_profile(server.state_dir, seed.live_id, "photo")
        return "/devices/%s/" % seed.live_id

    context, page = admin_page(new_context, server, photo_home, viewport)
    assert page.evaluate(_CELL_TEXTS)[0] == "Home"
    assert page.locator(".tab-bar > details.tab-bar__more").count() == 1
    assert_bar(page, 2, "admin photo frame at %s" % name)
    context.close()
