# SPDX-License-Identifier: AGPL-3.0-only
"""One-time e-mail codes through Auth0 Passwordless, against the loopback
fake: a code is mailed with the application's own credentials, the right
code yields the passwordless identity and a wrong one a short reason, that
identity is deleted through the Management API, only "email|..." subjects
are ever deleted, and no secret, address or code leaks into a result. No
real network is used.
"""
import pytest

from companion import auth0_management as mgmt
from fake_auth0 import FakeAuth0

WEB_ID = "web-client"
WEB_SECRET = "web-secret-placeholder"
EMAIL = "camille@example.test"


@pytest.fixture
def fake():
    server = FakeAuth0(WEB_ID, WEB_SECRET, "http://127.0.0.1/callback")
    server.start()
    server.enable_management(
        "mgmt-client-id", "mgmt-secret-placeholder-value", "test-db-connection",
        "con_testplaceholder1", scopes=("delete:users",))
    yield server
    server.stop()


def _client(fake, secret=WEB_SECRET):
    return mgmt.AppClient("http://" + fake.domain, WEB_ID, secret)


def test_a_code_is_mailed_with_the_application_credentials(fake):
    result = mgmt.send_email_code(_client(fake), " Camille@Example.test ")
    assert result.ok
    (start,) = fake.passwordless_starts
    assert start == {"client_id": WEB_ID, "client_secret": WEB_SECRET, "connection": "email",
                     "email": EMAIL, "send": "code"}
    assert len(fake.sent_codes[EMAIL]) == 6


def test_a_refused_start_is_a_short_reason(fake):
    fake.set_knob("passwordless_start_status", 400)
    assert mgmt.send_email_code(_client(fake), EMAIL) == mgmt.Result(False, "send_code_failed")
    fake.set_knob("passwordless_start_status", 429)
    assert mgmt.send_email_code(_client(fake), EMAIL).reason == "rate_limited"
    assert mgmt.send_email_code(_client(fake), "not an address").reason == "bad_email"


def test_the_right_code_names_the_passwordless_identity_which_is_then_deleted(fake):
    mgmt.send_email_code(_client(fake), EMAIL)
    code = fake.sent_codes[EMAIL]
    check = mgmt.verify_email_code(_client(fake), EMAIL, code)
    assert check.ok and check.sub == fake.passwordless_users[EMAIL]
    assert check.sub.startswith("email|")
    assert code not in repr(check) and check.sub not in repr(check)
    assert mgmt.delete_code_identity(fake.mgmt_env(), check.sub).ok
    assert fake.passwordless_users == {}


def test_a_wrong_or_reused_code_is_refused(fake):
    mgmt.send_email_code(_client(fake), EMAIL)
    code = fake.sent_codes[EMAIL]
    wrong = "%06d" % ((int(code) + 1) % 10 ** 6)
    assert mgmt.verify_email_code(_client(fake), EMAIL, wrong).reason == "wrong_code"
    assert mgmt.verify_email_code(_client(fake), EMAIL, code).ok
    assert mgmt.verify_email_code(_client(fake), EMAIL, code).reason == "wrong_code"
    assert mgmt.verify_email_code(_client(fake), EMAIL, "").reason == "wrong_code"


def test_a_wrong_client_secret_is_refused_like_a_wrong_code(fake):
    mgmt.send_email_code(_client(fake), EMAIL)
    check = mgmt.verify_email_code(_client(fake, "other"), EMAIL, fake.sent_codes[EMAIL])
    assert not check.ok and check.sub == ""


def test_only_a_passwordless_subject_is_ever_deleted(fake):
    for sub in ("auth0|camille", "google-oauth2|1", "", "email|has space"):
        assert mgmt.delete_code_identity(fake.mgmt_env(), sub).reason == "bad_identity"
    assert fake.calls_to("/oauth/token") == []


def test_an_unreachable_auth0_is_a_short_reason():
    client = mgmt.AppClient("http://127.0.0.1:9", WEB_ID, WEB_SECRET)
    assert mgmt.send_email_code(client, EMAIL).reason == "unreachable"
    assert mgmt.verify_email_code(client, EMAIL, "123456").reason == "unreachable"
