# SPDX-License-Identifier: AGPL-3.0-only
"""Copying a SkyPane account's first and last name onto its Auth0 user,
against the loopback fake: the profile fields sent, empty names left out,
nothing to do without a configuration or an identity, tenant and subject
checks, short failure reasons, and no name or subject in a result. Also the
Account "Your name" save copying the names over and auditing a failure
without them. No real network is used.
"""
import logging

import pytest

import fleet_console_support as fx
from companion import auth0_management as mgmt
from companion import prefs
from companion_app_server import http_request, with_csrf
from fake_auth0 import MGMT_TOKEN, FakeAuth0
from server import fleet_db

MGMT_ID = "mgmt-client-id"
MGMT_SECRET = "mgmt-secret-placeholder-value"
CONNECTION = "test-db-connection"
CONNECTION_ID = "con_testplaceholder1"
RESULT_URL = "https://companion.example.test/login"
SCOPES = ("create:users", "create:user_tickets", "update:users")


@pytest.fixture
def fake():
    server = FakeAuth0("web-client", "web-secret", "http://127.0.0.1/callback")
    server.start()
    server.enable_management(MGMT_ID, MGMT_SECRET, CONNECTION, CONNECTION_ID, scopes=SCOPES)
    yield server
    server.stop()


def _iss(fake):
    return "http://%s/" % fake.domain


def _existing_user(fake, email="named@example.test"):
    assert mgmt.create_invitation(
        fake.mgmt_env(), email, RESULT_URL, mgmt.FIRST_TICKET_TTL_SECONDS).ok
    return fake.mgmt.users[email]


@pytest.mark.parametrize("first,last,document", [
    ("Camille", "Martin", {"given_name": "Camille", "family_name": "Martin",
                           "name": "Camille Martin"}),
    ("Camille", "", {"given_name": "Camille", "name": "Camille"}),
    ("", "Martin", {"family_name": "Martin", "name": "Martin"}),
])
def test_the_names_reach_the_auth0_profile(fake, first, last, document):
    sub = _existing_user(fake)
    result = mgmt.set_names(fake.mgmt_env(), _iss(fake), sub, first, last)
    assert result.ok and result.reason == ""
    assert fake.mgmt.patched == document
    path, _body, _bearer = fake.mgmt.requests[-1]
    assert path == "/api/v2/users/" + sub.replace("|", "%7C")


@pytest.mark.parametrize("env,iss,sub,first", [
    ({}, "x", "auth0|x", "Camille"),
    (None, None, None, "Camille"),
    (None, "iss", "auth0|x", ""),
])
def test_nothing_to_copy_makes_no_call(fake, env, iss, sub, first):
    environ = fake.mgmt_env() if env is None else env
    assert mgmt.set_names(environ, iss and _iss(fake), sub, first, "").ok
    assert fake.mgmt.token_forms == []


def test_another_tenant_and_a_malformed_subject_are_refused(fake):
    other = mgmt.set_names(fake.mgmt_env(), "https://other.example.test/", "auth0|x", "A", "B")
    bad = mgmt.set_names(fake.mgmt_env(), _iss(fake), "auth0|with space", "A", "B")
    assert (other.reason, bad.reason) == (mgmt.REASON_OTHER_TENANT, mgmt.REASON_BAD_IDENTITY)
    assert fake.mgmt.token_forms == []


def test_a_missing_update_permission_is_named(fake):
    sub = _existing_user(fake)
    fake.mgmt.scopes = ("create:users", "create:user_tickets")
    result = mgmt.set_names(fake.mgmt_env(), _iss(fake), sub, "A", "B")
    assert (result.ok, result.reason) == (False, mgmt.REASON_FORBIDDEN)


@pytest.mark.parametrize("status,reason", [
    (429, mgmt.REASON_RATE_LIMITED), (500, mgmt.REASON_NAMES)])
def test_provider_errors_become_a_short_reason(fake, status, reason):
    fake.set_knob("mgmt_patch_status", status)
    result = mgmt.set_names(fake.mgmt_env(), _iss(fake), "auth0|x", "A", "B")
    assert (result.ok, result.reason) == (False, reason)


def test_no_name_or_subject_reaches_a_result_or_log(fake, caplog):
    caplog.set_level(logging.DEBUG)
    fake.set_knob("mgmt_patch_status", 500)
    result = mgmt.set_names(fake.mgmt_env(), _iss(fake), "auth0|secret-sub", "Camille", "Martin")
    text = repr(result) + caplog.text
    for value in ("Camille", "Martin", "auth0|secret-sub", MGMT_SECRET, MGMT_TOKEN):
        assert value not in text



@pytest.fixture
def rig(app_server_in_process, fake, monkeypatch):
    prefs.set_request_prefs(lang="en")
    for key, value in fake.mgmt_env().items():
        monkeypatch.setenv(key, value)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    sub = _existing_user(fake, fx.OWNER_EMAIL)
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute("UPDATE users SET iss = ?, sub = ? WHERE email = ?",
                     (_iss(fake), sub, fx.OWNER_EMAIL))
        conn.commit()
    finally:
        conn.close()
    return server, fx.user_cookie(server.state_dir, email=fx.OWNER_EMAIL)


def _save(server, cookie, first, last):
    return http_request(
        server.url("/account/name"), method="POST", cookie=cookie,
        data=with_csrf(cookie, {"first_name": first, "last_name": last}),
        extra_headers={"Origin": server.base_url()})


def test_saving_a_name_copies_it_to_auth0(rig, fake):
    server, cookie = rig
    status, headers, _b = _save(server, cookie, "  Camille ", "Martin")
    assert status == 303 and headers["Location"] == "/account"
    assert fake.mgmt.patched == {
        "given_name": "Camille", "family_name": "Martin", "name": "Camille Martin"}
    assert fx.audit_rows(server.state_dir, "user.names_sync") == []


def test_an_auth0_failure_keeps_the_name_and_is_audited_without_it(rig, fake):
    server, cookie = rig
    fake.set_knob("mgmt_patch_status", 500)
    status, headers, _b = _save(server, cookie, "Camille", "Martin")
    assert status == 303 and headers["Location"] == "/account"
    (row,) = fx.audit_rows(server.state_dir, "user.names_sync")
    assert row["outcome"] == "failed" and "names_failed" in row["detail"]
    assert "Camille" not in repr(row) and "Martin" not in repr(row)
