# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's code page: every address that has not signed in yet gets the
same "Your code" page, a code is mailed only to an invited account that has
never signed in and is not an administrator, and the password link comes
only after the right code. Every assertion reads served answers, the fake
identity provider's records and fleet.db."""
import urllib.parse

import pytest

from companion import welcome, welcome_code, welcome_email
from companion.test_welcome_helpers import (
    INVITED, OTHER, english_and_fresh_throttles, hop_target, post_email, post_form,
    seed_rig, tickets, welcome_cookie, with_management)
from companion_app_server import http_request
from companion_markup import parse_html

ADMIN = "dominique@example.test"
UNKNOWN = "nobody@example.test"
WRONG_EN = "This code does not match. Check the latest e-mail."


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    english_and_fresh_throttles()
    yield
    welcome_code.STORE.reset()


@pytest.fixture
def rig(auth0_rig):
    seeded = seed_rig(auth0_rig)
    seeded.invite(ADMIN, "admin")
    with_management(seeded)
    return seeded


@pytest.fixture
def clock(monkeypatch):
    """The code store's clock, moved by hand."""
    now = {"t": 1000.0}
    monkeypatch.setattr(welcome_code.STORE, "clock", lambda: now["t"])
    return now


def _code_page(rig, cookie):
    status, _h, body = http_request(rig.server.url("/welcome/code"), cookie=cookie)
    assert status == 200
    return parse_html(body.decode("utf-8"))


def _post_code(rig, cookie, code):
    return post_form(rig.server, cookie, "/welcome/code", {"code": code})


def _starts(fake):
    return [body["email"] for body in fake.passwordless_starts]


def test_an_invited_address_gets_a_code_and_no_password_link_yet(rig):
    cookie = welcome_cookie(rig.server) + "; sp_ui_lang=fr"
    status, headers, _b = post_email(rig.server, cookie, " Camille@Example.test ")
    assert status == 303 and headers["Location"] == "/welcome/code"
    assert _starts(rig.fake) == [INVITED]
    (start,) = rig.fake.passwordless_starts
    assert start["connection"] == "email" and start["send"] == "code"
    assert start["client_id"] == rig.fake.client_id
    assert tickets(rig.fake) == []
    page = _code_page(rig, cookie)
    assert page.select_one("h1").text() == "Votre code"
    assert page.select_one(".wizard-head .text-body").text() == "Envoyé à %s." % INVITED
    assert page.select_one(".wizard-step-no").text() == "Étape 4 sur 10"
    assert page.select_one('label[for="welcome-code"]').text() == "Code à 6 chiffres"
    field = page.select_one('input[name="code"]')
    assert field.attrs["autocomplete"] == "one-time-code"
    assert field.attrs["inputmode"] == "numeric"
    assert page.select_one(".wizard-code__links button").text() == "Renvoyer le code"
    assert page.select_one(".wizard-code__links a").attrs["href"] == "/welcome/address"
    assert page.select_one(".wizard-card__help a").attrs["href"] == "/frame-data"


@pytest.mark.parametrize("address", [UNKNOWN, ADMIN])
def test_an_unknown_or_administrator_address_gets_the_same_page_and_no_code(rig, address):
    cookie = welcome_cookie(rig.server)
    status, headers, _b = post_email(rig.server, cookie, address)
    assert status == 303 and headers["Location"] == "/welcome/code"
    page = _code_page(rig, cookie)
    assert page.select_one("h1").text() == "Your code"
    assert page.select_one(".wizard-head .text-body").text() == "Sent to %s." % address
    assert rig.fake.passwordless_starts == [] and tickets(rig.fake) == []
    status, _h, body = _post_code(rig, cookie, "123456")
    assert status == 400 and WRONG_EN in body.decode("utf-8")
    assert tickets(rig.fake) == []


def test_the_right_code_opens_the_password_page_and_leaves_no_code_identity(rig):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    code = rig.fake.sent_codes[INVITED]
    status, _h, body = _post_code(rig, cookie, " %s %s " % (code[:3], code[3:]))
    assert status == 200
    location = hop_target(body)
    assert location.startswith("http://%s/lo/reset?ticket=" % rig.fake.domain)
    (ticket,) = tickets(rig.fake)
    assert ticket["email"] == INVITED and ticket["ttl_sec"] == 600
    assert ticket["client_id"] == rig.fake.client_id and "result_url" not in ticket
    assert rig.fake.passwordless_users == {}
    deleted = [path for path, _body, _b in rig.fake.mgmt.requests
               if path.startswith("/api/v2/users/email")]
    assert len(deleted) == 1
    outcomes = dict(rig.rows(
        "SELECT action, outcome FROM audit_log WHERE action LIKE 'user.%'"))
    assert outcomes == {"user.first_password": "ok", "user.code_identity_removed": "ok"}
    assert INVITED not in repr(rig.rows("SELECT * FROM audit_log"))
    assert code not in repr(rig.rows("SELECT * FROM audit_log"))
    # The code is spent: the page goes back to the email step.
    status, headers, _b = http_request(rig.server.url("/welcome/code"), cookie=cookie)
    assert status == 303 and headers["Location"] == "/welcome/address"


def test_a_refused_ticket_after_the_right_code_falls_back_to_the_sign_in(rig):
    rig.fake.set_knob("mgmt_ticket_status", 500)
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    _s, _h, body = _post_code(rig, cookie, rig.fake.sent_codes[INVITED])
    target = urllib.parse.urlsplit(hop_target(body))
    assert target.path == "/login/auth0"
    assert urllib.parse.parse_qs(target.query)["login_hint"] == [INVITED]
    (row,) = rig.rows("SELECT outcome FROM audit_log WHERE action = 'user.first_password'")
    assert row == ("failed",)


def test_a_failed_identity_cleanup_is_audited_and_the_password_page_still_opens(rig):
    rig.fake.set_knob("mgmt_delete_status", 500)
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    _s, _h, body = _post_code(rig, cookie, rig.fake.sent_codes[INVITED])
    assert "/lo/reset?ticket=" in hop_target(body)
    (row,) = rig.rows(
        "SELECT outcome FROM audit_log WHERE action = 'user.code_identity_removed'")
    assert row == ("failed",)


def test_a_wrong_code_shows_the_error_and_five_send_the_person_back(rig):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    right = rig.fake.sent_codes[INVITED]
    wrong = "%06d" % ((int(right) + 1) % 10 ** 6)
    for _n in range(welcome_code.MAX_ATTEMPTS - 1):
        status, _h, body = _post_code(rig, cookie, wrong)
        page = parse_html(body.decode("utf-8"))
        assert status == 400 and page.select_one(".field-error").text() == WRONG_EN
        assert page.select_one('input[name="code"]').attrs["aria-invalid"] == "true"
        assert page.select_one('input[name="code"]').attrs["value"] == ""
    status, headers, _b = _post_code(rig, cookie, wrong)
    assert status == 303 and headers["Location"] == "/welcome/address"
    assert tickets(rig.fake) == []
    status, headers, _b = http_request(rig.server.url("/welcome/code"), cookie=cookie)
    assert status == 303 and headers["Location"] == "/welcome/address"


def test_a_code_that_is_not_six_digits_is_wrong_without_asking_auth0(rig):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    before = len(rig.fake.calls_to("/oauth/token"))
    status, _h, body = _post_code(rig, cookie, "12ab56")
    assert status == 400 and WRONG_EN in body.decode("utf-8")
    assert len(rig.fake.calls_to("/oauth/token")) == before


def test_the_code_page_speaks_french_with_its_error(rig):
    cookie = welcome_cookie(rig.server) + "; sp_ui_lang=fr"
    post_email(rig.server, cookie, UNKNOWN)
    _s, _h, body = _post_code(rig, cookie, "000000")
    page = parse_html(body.decode("utf-8"))
    assert page.select_one(".field-error").text() == (
        "Ce code ne correspond pas. Vérifiez le dernier e-mail reçu.")
    assert page.select_one(".wizard-code__form button").text() == "Continuer"
    assert page.select_one(".wizard-code__links a").text() == "Changer d’adresse"


def test_an_expired_code_sends_the_person_back_to_the_email_step(rig, clock):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    code = rig.fake.sent_codes[INVITED]
    clock["t"] += welcome_code.TTL_S
    status, headers, _b = http_request(rig.server.url("/welcome/code"), cookie=cookie)
    assert status == 303 and headers["Location"] == "/welcome/address"
    status, headers, _b = _post_code(rig, cookie, code)
    assert status == 303 and headers["Location"] == "/welcome/address"
    assert tickets(rig.fake) == []


def test_a_new_code_goes_out_only_after_thirty_seconds(rig, clock):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, INVITED)
    clock["t"] += 10
    status, headers, _b = post_form(rig.server, cookie, "/welcome/code/resend", {})
    assert status == 303 and headers["Location"] == "/welcome/code"
    assert _starts(rig.fake) == [INVITED]
    clock["t"] += welcome_code.RESEND_AFTER_S
    status, headers, _b = post_form(rig.server, cookie, "/welcome/code/resend", {})
    assert status == 303 and headers["Location"] == "/welcome/code"
    assert _starts(rig.fake) == [INVITED, INVITED]


def test_resending_for_an_unknown_address_mails_nothing(rig, clock):
    cookie = welcome_cookie(rig.server)
    post_email(rig.server, cookie, UNKNOWN)
    clock["t"] += welcome_code.RESEND_AFTER_S + 1
    status, headers, _b = post_form(rig.server, cookie, "/welcome/code/resend", {})
    assert status == 303 and headers["Location"] == "/welcome/code"
    assert rig.fake.passwordless_starts == []


@pytest.mark.parametrize("method, path", [
    ("GET", "/welcome/code"), ("POST", "/welcome/code"), ("POST", "/welcome/code/resend")])
def test_without_the_welcome_cookie_the_code_routes_are_refused(rig, method, path):
    status, _h, body = http_request(
        rig.server.url(path), method=method, data=b"code=123456" if method == "POST" else None,
        extra_headers={"Origin": rig.server.base_url()})
    assert status == welcome.REFUSED_STATUS
    assert "This link no longer works" in body.decode("utf-8")


def test_without_an_address_the_code_page_goes_back_to_the_email_step(rig):
    status, headers, _b = http_request(
        rig.server.url("/welcome/code"), cookie=welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == "/welcome/address"


def test_no_address_or_code_ever_appears_in_a_location(rig, clock):
    cookie = welcome_cookie(rig.server)
    locations = []
    for address in (INVITED, OTHER, UNKNOWN, ADMIN):
        locations.append(post_email(rig.server, cookie, address)[1].get("Location", ""))
    clock["t"] += welcome_code.RESEND_AFTER_S + 1
    locations.append(post_form(rig.server, cookie, "/welcome/code/resend", {})[1]["Location"])
    post_email(rig.server, cookie, INVITED)
    for _n in range(welcome_code.MAX_ATTEMPTS):
        locations.append(_post_code(rig, cookie, "000000")[1].get("Location", ""))
    seen = " ".join(locations).lower()
    assert set(locations) <= {"", "/welcome/code", "/welcome/address"}
    for address in (INVITED, OTHER, UNKNOWN, ADMIN):
        assert address not in seen and urllib.parse.quote(address) not in seen


def test_spent_codes_count_towards_the_address_throttle(rig):
    cookie = welcome_cookie(rig.server)
    for _round in range(welcome_email.LIMIT):
        assert post_email(rig.server, cookie, INVITED)[0] == 303
        wrong = "%06d" % ((int(rig.fake.sent_codes[INVITED]) + 1) % 10 ** 6)
        for _n in range(welcome_code.MAX_ATTEMPTS):
            status = _post_code(rig, cookie, wrong)[0]
        assert status == 303
    status, _h, body = post_email(rig.server, cookie, INVITED)
    assert status == 429 and b"Too many tries" in body


def test_a_dedicated_code_application_mails_the_code_when_configured(rig, monkeypatch):
    monkeypatch.setenv(welcome_email.CODE_CLIENT_ID_ENV, "code-app-id")
    monkeypatch.setenv(welcome_email.CODE_CLIENT_SECRET_ENV, "code-app-secret-placeholder")
    cookie = welcome_cookie(rig.server)
    status, headers, _b = post_email(rig.server, cookie, INVITED)
    assert status == 303 and headers["Location"] == "/welcome/code"
    (start,) = rig.fake.passwordless_starts
    assert start["client_id"] == "code-app-id"
    assert start["client_secret"] == "code-app-secret-placeholder"
