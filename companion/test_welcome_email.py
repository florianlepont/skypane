# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's email step and the claim after sign-in: the email page needs
the welcome cookie, an unknown address claims nothing, a known one goes to
the sign-in with the address prefilled, and the sign-in that comes back makes
that person the owner of the frame in one audited step, once. Every assertion
reads served answers, the fake identity provider's hops and fleet.db."""
import urllib.parse

import pytest

from companion import sign_in, welcome, welcome_email
from companion.conftest import (
    MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION, MGMT_TEST_CONNECTION_ID)
from companion.test_welcome_helpers import (
    INVITED, OTHER, TOKEN, english_and_fresh_throttles, owned_by, seed_rig,
    sign_in_and_claim, welcome_cookie)
from companion_app_server import http_request, named_cookie
from companion_markup import parse_html
from server import fleet_db


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    english_and_fresh_throttles()
    yield


@pytest.fixture
def rig(auth0_rig):
    return seed_rig(auth0_rig)


def _post_email(server, cookie, address):
    return http_request(
        server.url("/welcome/address"), method="POST", cookie=cookie,
        data=urllib.parse.urlencode({"email": address}).encode(),
        extra_headers={"Origin": server.base_url()})


def test_the_valid_link_opens_the_email_page_at_step_four(rig):
    cookie = welcome_cookie(rig.server)
    status, headers, body = http_request(rig.server.url("/welcome/address"), cookie=cookie)
    assert status == 200 and headers["Referrer-Policy"] == "same-origin"
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Your email"
    assert page.select_one(".wizard-step-no").text() == "Step 4 of 9"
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
    cookie = welcome_cookie(rig.server)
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
    status, _h, body = _post_email(rig.server, welcome_cookie(rig.server), OTHER)
    assert status == 400 and b"no invitation" in body


def test_a_known_address_goes_to_the_sign_in_with_the_address_prefilled(rig):
    cookie = welcome_cookie(rig.server)
    status, _h, body = _post_email(rig.server, cookie, "  Camille@Example.test ")
    # A page that hops to the sign-in, never a redirect: the form's
    # `form-action 'self'` would also stop the redirect to the provider.
    assert status == 200
    page = parse_html(body.decode("utf-8"))
    refresh = page.select_one('meta[http-equiv="refresh"]').attrs["content"]
    assert refresh.startswith("0;url=")
    location = refresh[len("0;url="):]
    assert page.select_one("a.login-card__link").attrs["href"] == location
    target = urllib.parse.urlsplit(location)
    query = urllib.parse.parse_qs(target.query)
    assert target.path == "/login/auth0"
    assert query == {"next": ["/welcome/claim"], "login_hint": [INVITED]}
    _s, start_headers, _b = http_request(rig.server.url(location))
    authorize = urllib.parse.parse_qs(urllib.parse.urlsplit(start_headers["Location"]).query)
    assert authorize["login_hint"] == [INVITED]


def _with_management(rig):
    fake = rig.fake
    fake.enable_management(
        MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION,
        MGMT_TEST_CONNECTION_ID)
    rig.server.apply_env(fake.mgmt_env())
    fake.mgmt.users[INVITED] = "auth0|camille"
    return fake


def _hop_target(body):
    page = parse_html(body.decode("utf-8"))
    refresh = page.select_one('meta[http-equiv="refresh"]').attrs["content"]
    assert refresh.startswith("0;url=")
    location = refresh[len("0;url="):]
    assert page.select_one("a.login-card__link").attrs["href"] == location
    return location


def _tickets(fake):
    return [body for path, body, _b in fake.mgmt.requests
            if path == "/api/v2/tickets/password-change"]


def test_a_never_used_account_chooses_its_password_then_signs_in(rig):
    fake = _with_management(rig)
    status, _h, body = _post_email(rig.server, welcome_cookie(rig.server), INVITED)
    assert status == 200
    location = _hop_target(body)
    assert location.startswith("http://%s/lo/reset?ticket=" % fake.domain)
    (ticket,) = _tickets(fake)
    assert ticket["email"] == INVITED and ticket["connection_id"] == MGMT_TEST_CONNECTION_ID
    assert ticket["ttl_sec"] == 600 and "user_id" not in ticket
    # Auth0's New Universal Login ignores result_url and refuses it next to a
    # client_id; the client_id gives its "Back to" button.
    assert ticket["client_id"] == rig.fake.client_id and "result_url" not in ticket
    (row,) = rig.rows(
        "SELECT action, outcome, detail FROM audit_log WHERE action = 'user.first_password'")
    assert row[:2] == ("user.first_password", "ok") and INVITED not in str(row)
    assert "ticket" not in str(row)


def test_back_from_the_password_page_starts_the_sign_in_that_claims(rig):
    cookie = welcome_cookie(rig.server)
    status, headers, _b = http_request(rig.server.url("/welcome/signin"), cookie=cookie)
    assert status == 303
    target = urllib.parse.urlsplit(headers["Location"])
    assert target.path == "/login/auth0"
    assert urllib.parse.parse_qs(target.query) == {"next": ["/welcome/claim"]}
    status, headers, _b = http_request(rig.server.url("/welcome/signin"))
    assert status == 303 and headers["Location"] == "/login"


def test_an_account_that_signed_in_before_goes_straight_to_the_sign_in(rig):
    fake = _with_management(rig)
    rig.rows("UPDATE users SET iss = 'x', sub = 'auth0|camille' WHERE email = ?", (INVITED,))
    _s, _h, body = _post_email(rig.server, welcome_cookie(rig.server), INVITED)
    assert urllib.parse.urlsplit(_hop_target(body)).path == "/login/auth0"
    assert _tickets(fake) == []


def test_a_refused_ticket_falls_back_to_the_sign_in(rig):
    fake = _with_management(rig)
    fake.set_knob("mgmt_ticket_status", 500)
    _s, _h, body = _post_email(rig.server, welcome_cookie(rig.server), INVITED)
    assert urllib.parse.urlsplit(_hop_target(body)).path == "/login/auth0"
    (row,) = rig.rows(
        "SELECT outcome FROM audit_log WHERE action = 'user.first_password'")
    assert row == ("failed",)


def test_a_hint_that_is_not_an_address_never_reaches_the_identity_provider(rig):
    _s, headers, _b = http_request(rig.server.url("/login/auth0?login_hint=not+an+address"))
    assert "login_hint" not in headers["Location"]


def test_unknown_addresses_are_throttled_per_frame(rig):
    cookie = welcome_cookie(rig.server)
    for n in range(welcome_email.LIMIT):
        assert _post_email(rig.server, cookie, "nobody%d@example.test" % n)[0] == 400
    status, _h, body = _post_email(rig.server, cookie, INVITED)
    assert status == 429 and b"Too many tries" in body


def test_signing_in_from_the_wizard_makes_the_person_the_owner_once(rig):
    cookie = welcome_cookie(rig.server)
    status, headers, _session = sign_in_and_claim(rig, INVITED, "auth0|camille", cookie)
    (device,) = owned_by(rig, INVITED)
    assert status == 303 and headers["Location"] == welcome_email.WIZARD_ROUTE
    assert named_cookie(headers, "sp_welcome") == "sp_welcome="
    assert rig.rows("SELECT COUNT(*) FROM pending_devices")[0][0] == 0
    (audit,) = rig.rows(
        "SELECT target_id, outcome, detail FROM audit_log WHERE action = 'pairing.claim'")
    assert audit[0] == device[0] and audit[1] == "ok" and '"via": "welcome"' in audit[2]
    assert TOKEN not in repr(rig.rows("SELECT * FROM audit_log"))


def test_two_people_on_one_token_only_the_first_owns_the_frame(rig):
    cookie = welcome_cookie(rig.server)
    first, _h, _s = sign_in_and_claim(rig, INVITED, "auth0|camille", cookie)
    second, headers, _s = sign_in_and_claim(rig, OTHER, "auth0|alex", cookie)
    assert first == 303 and second == welcome.REFUSED_STATUS
    assert len(owned_by(rig, INVITED)) == 1 and not owned_by(rig, OTHER)
    assert named_cookie(headers, "sp_welcome") == "sp_welcome="


def test_the_claim_route_needs_a_session(rig):
    cookie = welcome_cookie(rig.server)
    status, headers, _b = http_request(rig.server.url("/welcome/claim"), cookie=cookie)
    assert status == 303 and headers["Location"].startswith("/login")
    assert rig.rows("SELECT COUNT(*) FROM pending_devices")[0][0] == 1


def test_the_email_page_speaks_french(rig):
    cookie = welcome_cookie(rig.server) + "; sp_ui_lang=fr"
    _s, _h, body = http_request(rig.server.url("/welcome/address"), cookie=cookie)
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Votre adresse mail"
    assert page.select_one(".wizard-step-no").text() == "Étape 4 sur 9"
    _s, _h, body = _post_email(rig.server, cookie, "nobody@example.test")
    assert "Cette adresse n’a pas d’invitation" in body.decode("utf-8")


def test_the_sign_in_and_the_email_step_agree_on_the_claim_route():
    assert sign_in.WIZARD_CLAIM_ROUTE == welcome_email.CLAIM_ROUTE
