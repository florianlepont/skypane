# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's email step and the claim after sign-in: the email page needs
the welcome cookie, an unknown address claims nothing, a known one goes to
the sign-in with the address prefilled, and the sign-in that comes back makes
that person the owner of the frame in one audited step, once. Every assertion
reads served answers, the fake identity provider's hops and fleet.db."""
import hashlib
import html
import re
import urllib.parse

import pytest

from companion import prefs, sign_in, welcome, welcome_email
from companion_app_server import http_request, http_request_full, login_via_auth0, named_cookie
from companion_markup import parse_html
from server import fleet_db, hardware

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
MAC = "aa:bb:cc:dd:ee:01"
INVITED = "camille@example.test"
OTHER = "alex@example.test"
REFRESH_RE = re.compile(r'http-equiv="refresh" content="0;url=([^"]*)"')


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    prefs.set_request_prefs(lang="en")
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE,
                 welcome_email.TOKEN_THROTTLE, welcome_email.ADDRESS_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)
    yield


def _seed_pending(state_dir):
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


@pytest.fixture
def rig(auth0_rig):
    auth0_rig.pending = _seed_pending(auth0_rig.state_dir)
    auth0_rig.invite(INVITED, "user")
    auth0_rig.invite(OTHER, "user")
    return auth0_rig


def _welcome_cookie(server):
    _s, headers, _b = http_request_full(server.url("/welcome?t=" + TOKEN))
    return named_cookie(headers, "sp_welcome")


def _post_email(server, cookie, address):
    return http_request(
        server.url("/welcome/address"), method="POST", cookie=cookie,
        data=urllib.parse.urlencode({"email": address}).encode(),
        extra_headers={"Origin": server.base_url()})


def _sign_in_and_claim(rig, email, sub, cookie):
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


def _owned_by(rig, email):
    return rig.rows(
        "SELECT d.id FROM devices d JOIN users u ON u.id = d.owner_user_id "
        "WHERE u.email = ? AND d.mac = ?", (email, MAC))


def test_the_valid_link_opens_the_email_page_at_step_four(rig):
    cookie = _welcome_cookie(rig.server)
    status, headers, body = http_request(rig.server.url("/welcome/address"), cookie=cookie)
    assert status == 200 and headers["Referrer-Policy"] == "same-origin"
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Your email"
    assert page.select_one(".wizard-step-no").text() == "Step 4 of 8"
    assert len(page.select(".wizard-steps span.is-done")) == 4
    form = page.select_one("form")
    assert form.attrs["action"] == "/welcome/address" and form.attrs["method"] == "post"
    assert page.select_one('input[name="email"]').attrs["autocomplete"] == "email"
    assert page.select_one(".wizard-card__help a").attrs["href"] == "/frame-data"
    assert not page.select("nav")


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_without_the_welcome_cookie_the_email_step_is_refused(rig, method):
    status, headers, body = http_request(
        rig.server.url("/welcome/address"), method=method,
        data=b"email=camille%40example.test" if method == "POST" else None,
        extra_headers={"Origin": rig.server.base_url()})
    assert status == welcome.REFUSED_STATUS
    assert "This link no longer works" in body.decode("utf-8")


def test_an_unknown_address_claims_nothing_and_says_it_has_no_invitation(rig):
    cookie = _welcome_cookie(rig.server)
    status, _h, body = _post_email(rig.server, cookie, "nobody@example.test")
    assert status == 400
    page = parse_html(body.decode("utf-8"))
    assert "This address has no invitation" in page.select_one(".field-error").text()
    assert page.select_one('input[name="email"]').attrs["value"] == "nobody@example.test"
    assert rig.rows("SELECT COUNT(*) FROM pending_devices")[0][0] == 1
    assert rig.user_count() == 3  # the default owner and the two invited people


def test_a_disabled_account_counts_as_no_invitation(rig):
    conn = fleet_db.connect(rig.state_dir)
    conn.execute("UPDATE users SET disabled = 1 WHERE email = ?", (OTHER,))
    conn.commit()
    conn.close()
    status, _h, body = _post_email(rig.server, _welcome_cookie(rig.server), OTHER)
    assert status == 400 and b"no invitation" in body


def test_a_known_address_goes_to_the_sign_in_with_the_address_prefilled(rig):
    cookie = _welcome_cookie(rig.server)
    status, headers, _b = _post_email(rig.server, cookie, "  Camille@Example.test ")
    assert status == 303
    target = urllib.parse.urlsplit(headers["Location"])
    query = urllib.parse.parse_qs(target.query)
    assert target.path == "/login/auth0"
    assert query == {"next": ["/welcome/claim"], "login_hint": [INVITED]}
    _s, start_headers, _b = http_request(rig.server.url(headers["Location"]))
    authorize = urllib.parse.parse_qs(urllib.parse.urlsplit(start_headers["Location"]).query)
    assert authorize["login_hint"] == [INVITED]


def test_a_hint_that_is_not_an_address_never_reaches_the_identity_provider(rig):
    _s, headers, _b = http_request(rig.server.url("/login/auth0?login_hint=not+an+address"))
    assert "login_hint" not in headers["Location"]


def test_unknown_addresses_are_throttled_per_frame(rig):
    cookie = _welcome_cookie(rig.server)
    for n in range(welcome_email.LIMIT):
        assert _post_email(rig.server, cookie, "nobody%d@example.test" % n)[0] == 400
    status, _h, body = _post_email(rig.server, cookie, INVITED)
    assert status == 429 and b"Too many tries" in body


def test_signing_in_from_the_wizard_makes_the_person_the_owner_once(rig):
    cookie = _welcome_cookie(rig.server)
    status, headers, _session = _sign_in_and_claim(rig, INVITED, "auth0|camille", cookie)
    (device,) = _owned_by(rig, INVITED)
    assert status == 303 and headers["Location"] == "/devices/%s/" % device[0]
    assert named_cookie(headers, "sp_welcome") == "sp_welcome="
    assert rig.rows("SELECT COUNT(*) FROM pending_devices")[0][0] == 0
    (audit,) = rig.rows(
        "SELECT target_id, outcome, detail FROM audit_log WHERE action = 'pairing.claim'")
    assert audit[0] == device[0] and audit[1] == "ok" and '"via": "welcome"' in audit[2]
    assert TOKEN not in repr(rig.rows("SELECT * FROM audit_log"))


def test_two_people_on_one_token_only_the_first_owns_the_frame(rig):
    cookie = _welcome_cookie(rig.server)
    first, _h, _s = _sign_in_and_claim(rig, INVITED, "auth0|camille", cookie)
    second, headers, _s = _sign_in_and_claim(rig, OTHER, "auth0|alex", cookie)
    assert first == 303 and second == welcome.REFUSED_STATUS
    assert len(_owned_by(rig, INVITED)) == 1 and not _owned_by(rig, OTHER)
    assert named_cookie(headers, "sp_welcome") == "sp_welcome="


def test_the_claim_route_needs_a_session(rig):
    cookie = _welcome_cookie(rig.server)
    status, headers, _b = http_request(rig.server.url("/welcome/claim"), cookie=cookie)
    assert status == 303 and headers["Location"].startswith("/login")
    assert rig.rows("SELECT COUNT(*) FROM pending_devices")[0][0] == 1


def test_the_email_page_speaks_french(rig):
    cookie = _welcome_cookie(rig.server) + "; sp_ui_lang=fr"
    _s, _h, body = http_request(rig.server.url("/welcome/address"), cookie=cookie)
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Votre adresse mail"
    assert page.select_one(".wizard-step-no").text() == "Étape 4 sur 8"
    _s, _h, body = _post_email(rig.server, cookie, "nobody@example.test")
    assert "Cette adresse n’a pas d’invitation" in body.decode("utf-8")


def test_the_sign_in_and_the_email_step_agree_on_the_claim_route():
    assert sign_in.WIZARD_CLAIM_ROUTE == welcome_email.CLAIM_ROUTE
