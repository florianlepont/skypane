# SPDX-License-Identifier: AGPL-3.0-only
"""Shared steps of the welcome link and wizard tests: a pending frame with a
claim token, the welcome cookie, the sign-in that claims the frame and the
fleet.db reads that check it."""
__test__ = False

import hashlib
import html
import re

from companion import prefs, welcome, welcome_email
from companion_app_server import http_request_full, login_via_auth0, named_cookie
from server import fleet_db, hardware

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
MAC = "aa:bb:cc:dd:ee:01"
INVITED = "camille@example.test"
OTHER = "alex@example.test"
REFRESH_RE = re.compile(r'http-equiv="refresh" content="0;url=([^"]*)"')


def english_and_fresh_throttles():
    """English messages and every welcome throttle back to empty."""
    prefs.set_request_prefs(lang="en")
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE,
                 welcome_email.TOKEN_THROTTLE, welcome_email.ADDRESS_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)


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
