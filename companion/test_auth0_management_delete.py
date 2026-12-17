# SPDX-License-Identifier: AGPL-3.0-only
"""Deleting the Auth0 user behind a deleted SkyPane account, against the
loopback fake: the user is gone, an unknown user counts as deleted, an
account that never signed in needs no call, another tenant and a malformed
subject are refused, failures become short reasons, and no secret, token or
subject leaks into a result or a log. No real network is used.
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
SCOPES = ("create:users", "create:user_tickets", "delete:users")


@pytest.fixture
def fake():
    server = FakeAuth0("web-client", "web-secret", "http://127.0.0.1/callback")
    server.start()
    server.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID, scopes=SCOPES)
    yield server
    server.stop()


def _iss(fake):
    return "http://%s/" % fake.domain


def _existing_user(fake, email="gone@example.test"):
    assert mgmt.create_invitation(
        fake.mgmt_env(), email, RESULT_URL, mgmt.FIRST_TICKET_TTL_SECONDS).ok
    return fake.mgmt.users[email]


def test_a_known_user_is_deleted(fake):
    sub = _existing_user(fake)
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), sub)
    assert result.ok and result.reason == ""
    assert sub not in fake.mgmt.users.values()
    path, _body, bearer = fake.mgmt.requests[-1]
    assert path == "/api/v2/users/" + sub.replace("|", "%7C")
    assert bearer == "Bearer " + MGMT_TOKEN


def test_an_unknown_user_counts_as_deleted(fake):
    assert mgmt.delete_user(fake.mgmt_env(), _iss(fake), "auth0|nobody").ok


def test_an_account_that_never_signed_in_needs_no_call(fake):
    assert mgmt.delete_user(fake.mgmt_env(), None, None).ok
    assert fake.mgmt.requests == [] and fake.mgmt.token_forms == []


def test_another_tenant_is_refused_before_any_call(fake):
    result = mgmt.delete_user(fake.mgmt_env(), "https://other.example.test/", "auth0|x")
    assert (result.ok, result.reason) == (False, mgmt.REASON_OTHER_TENANT)
    assert fake.mgmt.token_forms == []


@pytest.mark.parametrize("sub", ["", "auth0|with space", "a" * 257, "auth0|\x7f", None])
def test_a_malformed_subject_is_refused_before_any_call(fake, sub):
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), sub)
    assert (result.ok, result.reason) == (False, mgmt.REASON_BAD_IDENTITY)
    assert fake.mgmt.token_forms == []


def test_not_configured_makes_no_call(fake):
    result = mgmt.delete_user({}, _iss(fake), "auth0|x")
    assert (result.ok, result.reason) == (False, mgmt.REASON_NOT_CONFIGURED)


def test_a_missing_delete_permission_is_named(fake):
    fake.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID,
                           scopes=("create:users", "create:user_tickets"))
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), "auth0|x")
    assert (result.ok, result.reason) == (False, mgmt.REASON_FORBIDDEN)


@pytest.mark.parametrize("status,reason", [
    (429, mgmt.REASON_RATE_LIMITED), (500, mgmt.REASON_DELETE), (400, mgmt.REASON_DELETE)])
def test_provider_errors_become_a_short_reason(fake, status, reason):
    fake.set_knob("mgmt_delete_status", status)
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), "auth0|x")
    assert (result.ok, result.reason) == (False, reason)


def test_a_failed_token_stops_before_the_delete(fake):
    fake.set_knob("mgmt_token_status", 500)
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), "auth0|x")
    assert (result.ok, result.reason) == (False, mgmt.REASON_TOKEN)
    assert not any(path.startswith("/api/v2/users/") for path, _b, _t in fake.mgmt.requests)


def test_a_raising_transport_never_escapes(fake):
    def broken(_url, _headers):
        raise RuntimeError("boom")

    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), "auth0|x", delete=broken)
    assert (result.ok, result.reason) == (False, mgmt.REASON_UNREACHABLE)


def test_secret_token_and_subject_never_reach_logs_or_reprs(fake, caplog):
    caplog.set_level(logging.DEBUG)
    sub = _existing_user(fake)
    result = mgmt.delete_user(fake.mgmt_env(), _iss(fake), sub)
    text = repr(result) + caplog.text
    for secret in (MGMT_SECRET, MGMT_TOKEN, sub):
        assert secret not in text


# An invited person who never signed in: SkyPane has no Auth0 id for them,
# so the user their invitation created is found by address.

LOOKUP_SCOPES = SCOPES + ("read:users",)


@pytest.fixture
def lookup(fake):
    fake.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID,
                           scopes=LOOKUP_SCOPES)
    return fake


def test_an_invited_user_is_found_by_address_and_deleted(lookup):
    sub = _existing_user(lookup, "invited@example.test")
    result = mgmt.delete_invited_user(lookup.mgmt_env(), "Invited@Example.test")
    assert result.ok and result.reason == ""
    assert sub not in lookup.mgmt.users.values()
    paths = [path for path, _b, _t in lookup.mgmt.requests]
    assert paths[-2:] == ["/api/v2/users-by-email", "/api/v2/users/" + sub.replace("|", "%7C")]
    assert lookup.mgmt.requests[-2][1] == {"email": "invited@example.test"}


def test_a_user_of_another_connection_is_left_alone(lookup):
    other = {"user_id": "google-oauth2|123", "email": "same@example.test",
             "identities": [{"connection": "google-oauth2"}]}
    lookup.mgmt.other_users.append(other)
    assert mgmt.delete_invited_user(lookup.mgmt_env(), "same@example.test").ok
    assert not any(path.startswith("/api/v2/users/") for path, _b, _t in lookup.mgmt.requests)


def test_no_user_with_that_address_counts_as_deleted(lookup):
    assert mgmt.delete_invited_user(lookup.mgmt_env(), "nobody@example.test").ok


def test_without_a_configuration_there_is_nothing_to_delete(fake):
    assert mgmt.delete_invited_user({}, "invited@example.test").ok
    assert fake.mgmt.token_forms == []


def test_a_missing_read_permission_is_named(fake):
    _existing_user(fake, "invited@example.test")
    result = mgmt.delete_invited_user(fake.mgmt_env(), "invited@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_FORBIDDEN)
    assert "invited@example.test" in fake.mgmt.users


@pytest.mark.parametrize("status,reason", [
    (429, mgmt.REASON_RATE_LIMITED), (500, mgmt.REASON_LOOKUP)])
def test_lookup_errors_become_a_short_reason(lookup, status, reason):
    lookup.set_knob("mgmt_lookup_status", status)
    result = mgmt.delete_invited_user(lookup.mgmt_env(), "invited@example.test")
    assert (result.ok, result.reason) == (False, reason)


@pytest.mark.parametrize("body", ["{}", "not json", '[{"user_id": "x y"}]', "[1]"])
def test_a_malformed_lookup_answer_deletes_nothing(lookup, body):
    _existing_user(lookup, "invited@example.test")
    lookup.set_knob("mgmt_lookup_status", 200)
    lookup.set_knob("mgmt_lookup_body", body)
    result = mgmt.delete_invited_user(lookup.mgmt_env(), "invited@example.test")
    assert (result.ok, result.reason) == (False, mgmt.REASON_BAD_RESPONSE)
    assert "invited@example.test" in lookup.mgmt.users


def test_a_malformed_address_makes_no_call(lookup):
    result = mgmt.delete_invited_user(lookup.mgmt_env(), "not-an-address")
    assert (result.ok, result.reason) == (False, mgmt.REASON_BAD_EMAIL)
    assert lookup.mgmt.token_forms == []


def test_the_address_never_reaches_a_result_or_log(lookup, caplog):
    caplog.set_level(logging.DEBUG)
    lookup.set_knob("mgmt_lookup_status", 500)
    result = mgmt.delete_invited_user(lookup.mgmt_env(), "invited@example.test")
    assert "invited@example.test" not in repr(result) + caplog.text
