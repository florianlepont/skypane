# SPDX-License-Identifier: AGPL-3.0-only
"""Change my password from the Account page, over real HTTP against the
loopback fake Auth0: the row and sheet, the forced fresh sign-in, the ticket
link sent to the browser, the refusals (another person, an old sign-in, an
Auth0 failure) and the done hand-over to Account."""
import re
import time
import urllib.parse

import pytest

from companion import prefs
from companion.conftest import (
    MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION, MGMT_TEST_CONNECTION_ID)
from companion_app_server import (
    http_request, http_request_full, login_via_auth0, named_cookie, with_csrf)
from companion_markup import parse_html

EMAIL = "camille@example.test"
SUB = "auth0|camille"
_REFRESH_RE = re.compile(r'http-equiv="refresh" content="0;\s*url=([^"]+)"', re.I)


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(auth0_rig):
    fake = auth0_rig.fake
    fake.enable_management(
        MGMT_TEST_CLIENT_ID, MGMT_TEST_CLIENT_SECRET, MGMT_TEST_CONNECTION,
        MGMT_TEST_CONNECTION_ID)
    auth0_rig.server.apply_env(fake.mgmt_env())
    auth0_rig.invite(EMAIL)
    fake.mgmt.users[EMAIL] = SUB
    signed = login_via_auth0(auth0_rig.server, fake, sub=SUB, email=EMAIL)
    auth0_rig.cookie = signed.session_cookie
    return auth0_rig


def _refresh_target(body):
    match = _REFRESH_RE.search(body.decode("utf-8") if isinstance(body, bytes) else body)
    assert match, "no meta refresh"
    return match.group(1).replace("&amp;", "&")


def _start(rig, cookie=None):
    cookie = cookie or rig.cookie
    return http_request_full(
        rig.server.url("/account/password"), method="POST", cookie=cookie,
        data=with_csrf(cookie, {}), extra_headers={"Origin": rig.server.base_url()})


def _step_up(rig, **identity):
    """POST the start, follow the authorize hop and answer the callback;
    returns (start reply, callback reply)."""
    if identity:
        rig.fake.next_login(**identity)
    start = _start(rig)
    attempt = named_cookie(start[1], "sp_oidc")
    authorize = http_request_full(start[1]["Location"])
    back = urllib.parse.urlsplit(authorize[1]["Location"])
    callback = http_request_full(
        rig.server.url(back.path + "?" + back.query), cookie=rig.cookie + "; " + attempt)
    return start, callback


def test_the_row_opens_the_sheet(rig):
    _s, _h, body = http_request(rig.server.url("/account"), cookie=rig.cookie)
    page = parse_html(body.decode("utf-8"))
    row = page.select_one("li.account-password")
    assert "Password" in row.text() and "Change" in row.text()
    assert row.select_one("a").attrs["href"] == "#dlg-account-password"
    dialog = page.select_one("dialog#dlg-account-password")
    assert dialog.select_one("form").attrs["action"] == "/account/password"
    assert "type your current password again" in dialog.text()


def test_the_start_forces_a_fresh_sign_in_with_the_address_prefilled(rig):
    start = _start(rig)
    assert start[0] == 303
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(start[1]["Location"]).query)
    assert query["prompt"] == ["login"] and query["login_hint"] == [EMAIL]


def test_a_fresh_sign_in_sends_the_browser_to_the_ticket(rig):
    _start_reply, callback = _step_up(rig, sub=SUB, email=EMAIL)
    assert callback[0] == 200
    target = _refresh_target(callback[2])
    assert target.startswith("http://%s/lo/reset?ticket=" % rig.fake.domain)
    assert named_cookie(callback[1], "sp_session")
    tickets = [c for c in rig.fake.mgmt.requests if c[0] == "/api/v2/tickets/password-change"]
    assert tickets[-1][1]["user_id"] == SUB
    assert tickets[-1][1]["result_url"] == rig.server.base_url() + "/account/password/done"
    assert tickets[-1][1]["ttl_sec"] == 600
    rows = rig.rows("SELECT outcome, detail FROM audit_log WHERE action = 'user.password_change'")
    assert rows == [("ok", None)]
    assert target not in repr(rig.rows("SELECT * FROM audit_log"))


def test_another_person_gets_no_ticket(rig):
    rig.invite("other@example.test")
    _start_reply, callback = _step_up(rig, sub="auth0|other", email="other@example.test")
    assert _refresh_target(callback[2]) == "/account?flash=password_change_failed"
    assert not [c for c in rig.fake.mgmt.requests
                if c[0] == "/api/v2/tickets/password-change"]
    rows = rig.rows("SELECT outcome, detail FROM audit_log WHERE action = 'user.step_up'")
    assert rows == [("denied", '{"purpose": "password", "reason": "other_person"}')]


def test_an_old_sign_in_gets_no_ticket(rig):
    rig.fake.set_knob("claims", {"auth_time": int(time.time()) - 3600})
    _start_reply, callback = _step_up(rig, sub=SUB, email=EMAIL)
    assert _refresh_target(callback[2]) == "/account?flash=password_change_failed"
    assert not [c for c in rig.fake.mgmt.requests
                if c[0] == "/api/v2/tickets/password-change"]


def test_an_auth0_failure_lands_on_account_with_the_failure(rig):
    rig.fake.set_knob("mgmt_ticket_status", 500)
    _start_reply, callback = _step_up(rig, sub=SUB, email=EMAIL)
    assert _refresh_target(callback[2]) == "/account?flash=password_change_failed"
    rows = rig.rows("SELECT outcome FROM audit_log WHERE action = 'user.password_change'")
    assert rows == [("failed",)]


def test_the_start_needs_the_anti_forgery_token(rig):
    status, _h, _b = http_request(
        rig.server.url("/account/password"), method="POST", cookie=rig.cookie,
        data=with_csrf(None, {}), extra_headers={"Origin": rig.server.base_url()})
    assert status == 403


def test_the_done_page_hands_over_to_account_with_the_toast(rig):
    status, _h, body = http_request(rig.server.url("/account/password/done"))
    assert status == 200
    target = _refresh_target(body)
    assert target == "/account?flash=password_changed"
    _s, _h, page = http_request(rig.server.url(target), cookie=rig.cookie)
    assert "Password changed" in page.decode("utf-8")


def test_the_row_speaks_french(rig):
    _s, _h, body = http_request(
        rig.server.url("/account"), cookie=rig.cookie + "; sp_ui_lang=fr")
    page = parse_html(body.decode("utf-8"))
    assert "Mot de passe" in page.select_one("li.account-password").text()
    assert "Changer le mot de passe" in page.select_one("dialog#dlg-account-password").text()
