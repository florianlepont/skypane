# SPDX-License-Identifier: AGPL-3.0-only
"""The battery history download on a frame's Battery page, served by the real
app: one link per frame, English and French, for a frame that never checked
in too, not served to a plain user, and absent from the System view."""
import re

import pytest

import fleet_console_support as fx
from companion import auth, prefs

ROUTE = "/fleet/export/battery-history"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def _page(server, cookie, query, lang="en"):
    status, _h, body = fx.get(
        server, cookie + "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang), "/fleet?" + query)
    return status, (body if isinstance(body, str) else body.decode("utf-8"))


@pytest.mark.parametrize("lang, text", [
    ("en", "Download the battery history"),
    ("fr", "Télécharger l’historique de batterie")])
def test_a_frames_battery_page_links_to_that_frames_download(app_server_in_process, lang, text):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    status, page = _page(
        server, fx.admin_cookie(server.state_dir), "frame=%s&view=battery" % seed.live_id, lang)
    assert status == 200
    links = re.findall(r'<a class="text-link" href="([^"]*battery-history[^"]*)">([^<]*)</a>', page)
    assert links == [("%s?frame=%s" % (ROUTE, seed.live_id), text)]


def test_the_battery_page_link_is_there_for_a_frame_that_never_checked_in(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    status, page = _page(
        server, fx.admin_cookie(server.state_dir), "frame=%s&view=battery" % seed.owned_id)
    assert status == 200
    assert "%s?frame=%s" % (ROUTE, seed.owned_id) in page


def test_a_plain_user_is_not_served_the_battery_page_or_its_link(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    cookie = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    status, page = _page(server, cookie, "frame=%s&view=battery" % seed.owned_id)
    # The Fleet console is not served to a plain user at all.
    assert status == 404
    assert ROUTE not in page


def test_the_system_view_offers_no_battery_history_download(app_server_in_process):
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    status, page = _page(server, fx.admin_cookie(server.state_dir), "view=system")
    assert status == 200
    assert "battery-history" not in page and ROUTE not in page
