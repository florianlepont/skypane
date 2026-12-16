# SPDX-License-Identifier: AGPL-3.0-only
"""Changing the address of the Auth0 user behind a SkyPane account, against
the loopback fake: the address changes and Auth0 is asked to send the
confirmation link, an address another Auth0 user has is named, another
tenant, a malformed subject or address are refused before any call, a
missing permission is named, and no address, subject or secret leaks into a
result or a log. No real network is used.
"""
import logging

import pytest

from companion import auth0_management as mgmt
from fake_auth0 import MGMT_TOKEN, FakeAuth0

MGMT_ID = "mgmt-client-id"
MGMT_SECRET = "mgmt-secret-placeholder-value"
CONNECTION = "test-db-connection"
CONNECTION_ID = "con_testplaceholder1"
RESULT_URL = "https://companion.example.test/login"
SCOPES = ("create:users", "create:user_tickets", "delete:users", "update:users")


@pytest.fixture
def fake():
    server = FakeAuth0("web-client", "web-secret", "http://127.0.0.1/callback")
    server.start()
    server.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID, scopes=SCOPES)
    yield server
    server.stop()


def _iss(fake):
    return "http://%s/" % fake.domain


def _existing_user(fake, email="old@example.test"):
    assert mgmt.create_invitation(
        fake.mgmt_env(), email, RESULT_URL, mgmt.FIRST_TICKET_TTL_SECONDS).ok
    return fake.mgmt.users[email]


def test_the_address_changes_and_a_confirmation_is_asked(fake):
    sub = _existing_user(fake)
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, " New@Example.test ")
    assert result.ok and result.reason == ""
    assert fake.mgmt.users == {"new@example.test": sub}
    assert fake.mgmt.patched == {
        "email": "new@example.test", "email_verified": False, "verify_email": True,
        "connection": CONNECTION}
    path, _body, bearer = fake.mgmt.requests[-1]
    assert path == "/api/v2/users/" + sub.replace("|", "%7C")
    assert bearer == "Bearer " + MGMT_TOKEN


def test_an_address_another_user_has_is_named(fake):
    sub = _existing_user(fake)
    _existing_user(fake, "taken@example.test")
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, "taken@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_EXISTS)
    assert fake.mgmt.users["old@example.test"] == sub


def test_another_tenant_is_refused_before_any_call(fake):
    result = mgmt.change_email(
        fake.mgmt_env(), "https://other.example.test/", "auth0|x", "a@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_OTHER_TENANT)
    assert fake.mgmt.token_forms == []


@pytest.mark.parametrize("sub", ["", "auth0|with space", "a" * 257, None])
def test_a_malformed_subject_is_refused_before_any_call(fake, sub):
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, "a@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_BAD_IDENTITY)
    assert fake.mgmt.token_forms == []


@pytest.mark.parametrize("address", ["", "not-an-address", None, "a@b"])
def test_a_malformed_address_is_refused_before_any_call(fake, address):
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), "auth0|x", address)
    assert (result.ok, result.reason) == (False, mgmt.REASON_BAD_EMAIL)
    assert fake.mgmt.token_forms == []


def test_not_configured_makes_no_call(fake):
    result = mgmt.change_email({}, _iss(fake), "auth0|x", "a@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_NOT_CONFIGURED)


def test_a_missing_update_permission_is_named(fake):
    fake.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID,
                           scopes=SCOPES[:3])
    sub = _existing_user(fake)
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, "new@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_FORBIDDEN)


def test_a_server_error_is_a_short_reason(fake):
    sub = _existing_user(fake)
    fake.set_knob("mgmt_patch_status", 500)
    result = mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, "new@example.test")
    assert not result.ok and result.reason
    assert "@" not in result.reason and sub not in result.reason


def test_nothing_secret_reaches_the_log(fake, caplog):
    sub = _existing_user(fake)
    with caplog.at_level(logging.DEBUG):
        mgmt.change_email(fake.mgmt_env(), _iss(fake), sub, "new@example.test")
    text = caplog.text
    for secret in (MGMT_SECRET, MGMT_TOKEN, "new@example.test", sub):
        assert secret not in text
