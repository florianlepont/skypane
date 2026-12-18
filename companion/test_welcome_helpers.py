# SPDX-License-Identifier: AGPL-3.0-only
"""Shared steps of the welcome link and wizard tests: a pending frame with a
claim token, the welcome cookie, the sign-in that claims the frame and the
fleet.db reads that check it."""
__test__ = False

import hashlib
import html
import re
import urllib.parse

from companion import prefs, welcome, welcome_code, welcome_email
from companion.conftest import (
    MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION, MGMT_TEST_CONNECTION_ID)
from companion_app_server import http_request, http_request_full, login_via_auth0, named_cookie
from companion_markup import parse_html
from server import fleet_db, hardware

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
MAC = "aa:bb:cc:dd:ee:01"
INVITED = "camille@example.test"
OTHER = "alex@example.test"
REFRESH_RE = re.compile(r'http-equiv="refresh" content="0;url=([^"]*)"')


def english_and_fresh_throttles():
    """English messages, every welcome throttle back to empty and no
    pending e-mail code."""
    prefs.set_request_prefs(lang="en")
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE,
                 welcome_email.TOKEN_THROTTLE, welcome_email.ADDRESS_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)
    welcome_code.STORE.reset()


def seed_pending(state_dir):
    """A pending frame whose claim token is TOKEN; its pending id."""
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.register_pending(conn, MAC, "ab" * 32, hardware.LEGACY_KEY, None)
        pending = fleet_db.get_pending_by_mac(conn, MAC)["id"]
        fleet_db.set_pending_claim(
            conn, pending, hashlib.sha256(TOKEN.encode("ascii")).hexdigest())
        conn.commit()
    finally:
        conn.close()
    return pending


def seed_rig(auth0_rig):
    """The pending frame and the two invited people on `auth0_rig`."""
    auth0_rig.pending = seed_pending(auth0_rig.state_dir)
    auth0_rig.invite(INVITED, "user")
    auth0_rig.invite(OTHER, "user")
    return auth0_rig


def welcome_cookie(server):
    _s, headers, _b = http_request_full(server.url("/welcome?t=" + TOKEN))
    return named_cookie(headers, "sp_welcome")


def sign_in_and_claim(rig, email, sub, cookie):
    """Sign in through the fake with the welcome cookie, then follow the
    interstitial to the claim route; (status, headers, session cookie)."""
    result = login_via_auth0(
        rig.server, rig.fake, next_route=welcome_email.CLAIM_ROUTE, cookie=cookie,
        sub=sub, email=email)
    assert result.status == 200
    target = html.unescape(REFRESH_RE.search(result.body.decode("utf-8")).group(1))
    assert target.startswith(welcome_email.CLAIM_ROUTE)
    session = result.session_cookie
    status, headers, _b = http_request_full(
        rig.server.url(target), cookie="%s; %s" % (session, cookie))
    return status, headers, session


def owned_by(rig, email):
    return rig.rows(
        "SELECT d.id FROM devices d JOIN users u ON u.id = d.owner_user_id "
        "WHERE u.email = ? AND d.mac = ?", (email, MAC))


def post_form(server, cookie, path, fields):
    return http_request(
        server.url(path), method="POST", cookie=cookie,
        data=urllib.parse.urlencode(fields).encode(),
        extra_headers={"Origin": server.base_url()})


def post_email(server, cookie, address):
    return post_form(server, cookie, "/welcome/address", {"email": address})


def with_management(rig):
    """Turn the fake's Management API on (with user deletion) and give the
    invited person an Auth0 database user; the fake."""
    fake = rig.fake
    fake.enable_management(
        MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION,
        MGMT_TEST_CONNECTION_ID,
        scopes=("create:users", "create:user_tickets", "delete:users"))
    rig.server.apply_env(fake.mgmt_env())
    fake.mgmt.users[INVITED] = "auth0|camille"
    return fake


def hop_target(body):
    """Where a hop page's meta refresh and its link both go."""
    page = parse_html(body.decode("utf-8"))
    refresh = page.select_one('meta[http-equiv="refresh"]').attrs["content"]
    assert refresh.startswith("0;url=")
    location = refresh[len("0;url="):]
    assert page.select_one("a.login-card__link").attrs["href"] == location
    return location


def tickets(fake):
    return [body for path, body, _b in fake.mgmt.requests
            if path == "/api/v2/tickets/password-change"]
