# SPDX-License-Identifier: AGPL-3.0-only
"""Change my email address from the Account page, over real HTTP against the
loopback fake Auth0: the row and sheet, the address checks before the
sign-in, the forced fresh sign-in, the change at Auth0 and on the account,
the refusals (another person, an old sign-in, an address taken meanwhile,
an Auth0 failure) and the toast naming the new address."""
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
NEW = "camille.martin@example.test"
SUB = "auth0|camille"
SCOPES = ("create:users", "create:user_tickets", "update:users")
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
        MGMT_TEST_CONNECTION_ID, scopes=SCOPES)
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


def _start(rig, address=NEW):
    return http_request_full(
        rig.server.url("/account/address"), method="POST", cookie=rig.cookie,
        data=with_csrf(rig.cookie, {"email": address}),
        extra_headers={"Origin": rig.server.base_url()})


def _step_up(rig, address=NEW, **identity):
    """POST the start, follow the authorize hop and answer the callback;
    returns the callback reply."""
    rig.fake.next_login(**(identity or {"sub": SUB, "email": EMAIL}))
    start = _start(rig, address)
    attempt = named_cookie(start[1], "sp_oidc")
    authorize = http_request_full(start[1]["Location"])
    back = urllib.parse.urlsplit(authorize[1]["Location"])
    callback = http_request_full(
        rig.server.url(back.path + "?" + back.query), cookie=rig.cookie + "; " + attempt)
    rig.cookie = named_cookie(callback[1], "sp_session") or rig.cookie
    return callback


def _stored_email(rig):
    return rig.rows("SELECT email FROM users WHERE sub = ?", (SUB,))[0][0]


def _patches(rig):
    return [c for c in rig.fake.mgmt.requests if c[0].startswith("/api/v2/users/")]


def test_the_row_opens_the_sheet(rig):
    _s, _h, body = http_request(rig.server.url("/account"), cookie=rig.cookie)
    page = parse_html(body.decode("utf-8"))
    row = page.select_one("li.account-address")
    assert "Email" in row.text() and EMAIL in row.text()
    assert row.select_one("a").attrs["href"] == "#dlg-account-address"
    dialog = page.select_one("dialog#dlg-account-address")
    assert dialog.select_one("form").attrs["action"] == "/account/address"
    field = dialog.select_one("input#dlg-account-address-email")
    assert field.attrs["type"] == "email" and field.attrs["value"] == ""
    assert "confirm your password" in dialog.text()


@pytest.mark.parametrize("typed, error", [
    ("not-an-address", "invalid"), (EMAIL.upper(), "same"), ("x" * 250 + "@a.fr", "invalid")])
def test_a_refused_address_reopens_the_sheet_without_signing_in(rig, typed, error):
    start = _start(rig, typed)
    assert start[0] == 303
    assert start[1]["Location"] == "/account?address_error=" + error
    assert typed not in start[1]["Location"]
    _s, _h, body = http_request(rig.server.url(start[1]["Location"]), cookie=rig.cookie)
    dialog = parse_html(body.decode("utf-8")).select_one("dialog#dlg-account-address")
    assert "open" in dialog.attrs
    assert dialog.select_one("input#dlg-account-address-email").attrs["aria-invalid"] == "true"


def test_an_address_another_account_has_is_refused(rig):
    rig.invite("taken@example.test")
    start = _start(rig, "taken@example.test")
    assert start[1]["Location"] == "/account?address_error=taken"
    _s, _h, body = http_request(rig.server.url(start[1]["Location"]), cookie=rig.cookie)
    assert "Another account uses this address." in body.decode("utf-8")


def test_the_start_forces_a_fresh_sign_in_with_the_address_prefilled(rig):
    start = _start(rig)
    assert start[0] == 303
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(start[1]["Location"]).query)
    assert query["prompt"] == ["login"] and query["login_hint"] == [EMAIL]
    assert NEW not in start[1]["Location"]
    assert _stored_email(rig) == EMAIL


def test_a_fresh_sign_in_changes_the_address(rig):
    callback = _step_up(rig)
    assert callback[0] == 200
    assert _refresh_target(callback[2]) == "/account?flash=address_changed"
    assert rig.fake.mgmt.users == {NEW: SUB}
    assert rig.fake.mgmt.patched["verify_email"] is True
    assert _stored_email(rig) == NEW
    rows = rig.rows("SELECT outcome, detail FROM audit_log WHERE action = 'user.address_change'")
    assert rows == [("ok", None)]
    every_row = repr(rig.rows("SELECT * FROM audit_log"))
    assert NEW not in every_row and EMAIL not in every_row


def test_the_toast_names_the_new_address_and_the_row_shows_it(rig):
    _step_up(rig)
    _s, _h, body = http_request(
        rig.server.url("/account?flash=address_changed"), cookie=rig.cookie)
    text = body.decode("utf-8")
    assert "Address changed" in text
    assert "Confirm it with the link sent to %s." % NEW in text
    assert NEW in parse_html(text).select_one("li.account-address").text()


def test_the_person_still_signs_in_after_the_change(rig):
    _step_up(rig)
    again = login_via_auth0(rig.server, rig.fake, sub=SUB, email=NEW)
    assert again.session_cookie


def test_another_person_changes_nothing(rig):
    rig.invite("other@example.test")
    callback = _step_up(rig, sub="auth0|other", email="other@example.test")
    assert _refresh_target(callback[2]) == "/account?flash=address_change_failed"
    assert not _patches(rig) and _stored_email(rig) == EMAIL
    rows = rig.rows("SELECT outcome, detail FROM audit_log WHERE action = 'user.step_up'")
    assert rows == [("denied", '{"purpose": "address", "reason": "other_person"}')]


def test_an_old_sign_in_changes_nothing(rig):
    rig.fake.set_knob("claims", {"auth_time": int(time.time()) - 3600})
    callback = _step_up(rig)
    assert _refresh_target(callback[2]) == "/account?flash=address_change_failed"
    assert not _patches(rig) and _stored_email(rig) == EMAIL


def test_an_address_taken_meanwhile_reopens_the_sheet(rig):
    rig.fake.next_login(sub=SUB, email=EMAIL)
    start = _start(rig)
    rig.invite(NEW)
    attempt = named_cookie(start[1], "sp_oidc")
    back = urllib.parse.urlsplit(http_request_full(start[1]["Location"])[1]["Location"])
    callback = http_request_full(
        rig.server.url(back.path + "?" + back.query), cookie=rig.cookie + "; " + attempt)
    assert _refresh_target(callback[2]) == "/account?address_error=taken"
    assert not _patches(rig) and _stored_email(rig) == EMAIL


def test_an_address_another_auth0_user_has_reopens_the_sheet(rig):
    rig.fake.mgmt.users[NEW] = "auth0|someone-else"
    callback = _step_up(rig)
    assert _refresh_target(callback[2]) == "/account?address_error=taken"
    assert _stored_email(rig) == EMAIL


def test_an_auth0_failure_changes_nothing(rig):
    rig.fake.set_knob("mgmt_patch_status", 500)
    callback = _step_up(rig)
    assert _refresh_target(callback[2]) == "/account?flash=address_change_failed"
    assert _stored_email(rig) == EMAIL
    rows = rig.rows("SELECT outcome FROM audit_log WHERE action = 'user.address_change'")
    assert rows == [("failed",)]
    _s, _h, body = http_request(
        rig.server.url("/account?flash=address_change_failed"), cookie=rig.cookie)
    assert "Your address could not be changed." in body.decode("utf-8")


def test_the_start_needs_the_anti_forgery_token(rig):
    status, _h, _b = http_request(
        rig.server.url("/account/address"), method="POST", cookie=rig.cookie,
        data=with_csrf(None, {"email": NEW}), extra_headers={"Origin": rig.server.base_url()})
    assert status == 403


def test_the_sheet_speaks_french(rig):
    _s, _h, body = http_request(
        rig.server.url("/account"), cookie=rig.cookie + "; sp_ui_lang=fr")
    dialog = parse_html(body.decode("utf-8")).select_one("dialog#dlg-account-address")
    assert "Changer d’adresse mail" in dialog.text()
    assert "Nouvelle adresse" in dialog.text()
