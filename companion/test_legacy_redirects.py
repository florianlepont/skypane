# SPDX-License-Identifier: AGPL-3.0-only
"""The Settings address (the twin of the settings form's POST) lands on the Style page
for every signed-in role, the old History and Preview addresses are not found,
and a refusal shown to
a signed-in non-admin names the administrator-only case without telling it
apart from an unknown path."""
import html

import pytest

import fleet_console_support as fx
from companion import prefs
from companion_app_server import InProcessAppServer, http_request


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def fleet(tmp_path):
    # The seeded fleet is the only one: no extra default frame.
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    seed = fx.seed_fleet(server.state_dir)
    yield server, seed
    server.stop()


def _get(server, cookie, path):
    # The path is requested as written: an old bookmark carries no frame prefix.
    status, headers, body = http_request(server.base_url() + path, cookie=cookie)
    return status, headers.get("Location"), html.unescape(body.decode("utf-8"))


def test_old_bookmarks_reach_the_equivalent_page_for_every_signed_in_role(fleet):
    server, seed = fleet
    owner = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    admin = fx.admin_cookie(server.state_dir)
    # An owner is sent to their frame; an administrator to the same place as their own
    # Style page, never to the fleet's first frame when that is someone else's.
    status, location, _body = _get(server, owner, "/settings")
    assert (status, location) == (303, "/devices/%s/display" % seed.owned_id)
    status, location, _body = _get(server, admin, "/settings")
    assert (status, location) == _get(server, admin, "/display")[:2]
    assert location != "/devices/%s/display" % seed.owned_id


def test_the_removed_history_and_preview_addresses_are_not_found(fleet):
    server, seed = fleet
    owner = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    admin = fx.admin_cookie(server.state_dir)
    for cookie in (owner, admin):
        for path in ("/history", "/preview", "/devices/%s/history" % seed.owned_id,
                     "/display/screen", "/display/layout"):
            assert _get(server, cookie, path)[0] == 404, path


def test_a_person_without_a_frame_is_sent_to_the_account_page(fleet):
    server, _seed = fleet
    plain = fx.user_cookie(server.state_dir, fx.USER_EMAIL)
    status, location, _body = _get(server, plain, "/settings")
    assert (status, location) == (303, "/account")


def test_a_signed_out_visitor_is_sent_to_sign_in(fleet):
    server, _seed = fleet
    for path in ("/update", "/settings"):
        status, location, _body = _get(server, None, path)
        assert status == 303 and location.startswith("/login"), path


def test_a_non_admin_is_told_the_page_may_be_reserved_and_the_refusal_stays_uniform(fleet):
    server, seed = fleet
    owner = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    bodies = set()
    for path in ("/users", "/audit", "/fleet", "/no-such-page",
                 "/devices/%s/" % seed.live_id):
        status, _location, body = _get(server, owner, path)
        assert status == 404, path
        assert "This page doesn’t exist, or it is reserved for administrators." in body, path
        bodies.add(body)
    assert len(bodies) == 1, "a refusal must not reveal which kind it was"


def test_an_administrator_still_gets_the_plain_not_found_sentence(fleet):
    server, _seed = fleet
    admin = fx.admin_cookie(server.state_dir)
    _status, _location, body = _get(server, admin, "/no-such-page")
    assert "The page you requested doesn’t exist or may have moved." in body
    assert "reserved for administrators" not in body


def test_the_error_page_offers_a_visible_home_button(fleet):
    server, seed = fleet
    owner = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    _status, _location, body = _get(server, owner, "/users")
    assert 'class="error-home-button" href="/devices/%s/"' % seed.owned_id in body
    assert "Back to Home" in body


def test_the_reserved_message_is_in_french(fleet):
    server, _seed = fleet
    owner = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    status, _headers, body = http_request(
        server.base_url() + "/users", cookie=owner + "; sp_ui_lang=fr")
    assert status == 404
    assert "elle est réservée aux administrateurs." in body.decode("utf-8")
