# SPDX-License-Identifier: AGPL-3.0-only
"""Delete my account needs a recent sign-in, over real HTTP against the
loopback fake Auth0: a session signed in long ago is sent through a forced
fresh sign-in first, and only the very same person who typed their password
again gets the account deleted; a session that has just signed in deletes
straight away. Every assertion reads served responses and the database."""
import re
import time
import urllib.parse

import pytest

from companion import prefs
from companion_app_server import (
    http_request_full, login_via_auth0, named_cookie, with_csrf)

EMAIL = "camille@example.test"
SUB = "auth0|camille"
_REFRESH_RE = re.compile(r'http-equiv="refresh" content="0;\s*url=([^"]+)"', re.I)


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(auth0_rig):
    auth0_rig.invite(EMAIL)
    signed = login_via_auth0(auth0_rig.server, auth0_rig.fake, sub=SUB, email=EMAIL)
    auth0_rig.cookie = signed.session_cookie
    return auth0_rig


def _age_sessions(rig, seconds):
    """Move every stored session's sign-in `seconds` into the past."""
    from server import fleet_db
    conn = fleet_db.connect(rig.state_dir)
    try:
        conn.execute("UPDATE sessions SET created_at = created_at - ?", (seconds,))
        conn.commit()
    finally:
        conn.close()


def _account_exists(rig):
    return bool(rig.rows("SELECT id FROM users WHERE email = ?", (EMAIL,)))


def _delete(rig):
    return http_request_full(
        rig.server.url("/account/delete"), method="POST", cookie=rig.cookie,
        data=with_csrf(rig.cookie, {}), extra_headers={"Origin": rig.server.base_url()})


def _step_up(rig, **identity):
    """POST the deletion, follow the authorize hop and answer the callback;
    returns (delete reply, callback reply)."""
    if identity:
        rig.fake.next_login(**identity)
    start = _delete(rig)
    attempt = named_cookie(start[1], "sp_oidc")
    authorize = http_request_full(start[1]["Location"])
    back = urllib.parse.urlsplit(authorize[1]["Location"])
    callback = http_request_full(
        rig.server.url(back.path + "?" + back.query), cookie=rig.cookie + "; " + attempt)
    return start, callback


def _refresh_target(body):
    match = _REFRESH_RE.search(body.decode("utf-8") if isinstance(body, bytes) else body)
    assert match, "no meta refresh"
    return match.group(1).replace("&amp;", "&")


def test_an_old_sign_in_is_sent_to_a_fresh_sign_in_and_nothing_is_deleted(rig):
    _age_sessions(rig, 3600)
    status, headers, _b = _delete(rig)
    assert status == 303
    location = urllib.parse.urlsplit(headers["Location"])
    assert location.netloc == rig.fake.domain
    query = urllib.parse.parse_qs(location.query)
    assert query["prompt"] == ["login"] and query["login_hint"] == [EMAIL]
    assert _account_exists(rig)


def test_the_fresh_sign_in_of_the_same_person_deletes_and_signs_out(rig):
    _age_sessions(rig, 3600)
    _start, callback = _step_up(rig, sub=SUB, email=EMAIL)
    assert callback[0] == 200
    assert _refresh_target(callback[2]) == "/account/deleted"
    assert "Signing you out" in callback[2].decode("utf-8")
    cleared = [c for c in callback[1].get_all("Set-Cookie") if c.startswith("sp_session=")]
    assert cleared and all("Max-Age=0" in c for c in cleared)
    assert not _account_exists(rig)
    assert rig.session_count() == 0
    assert rig.rows("SELECT outcome FROM audit_log WHERE action = 'user.delete'") == [("ok",)]


def test_another_person_signing_in_deletes_nothing(rig):
    _age_sessions(rig, 3600)
    rig.invite("other@example.test")
    _start, callback = _step_up(rig, sub="auth0|other", email="other@example.test")
    assert _refresh_target(callback[2]) == "/account?flash=account_delete_failed"
    assert _account_exists(rig)
    rows = rig.rows("SELECT outcome, detail FROM audit_log WHERE action = 'user.step_up'")
    assert rows == [("denied", '{"purpose": "account_delete", "reason": "other_person"}')]


def test_a_sign_in_that_skipped_the_password_deletes_nothing(rig):
    _age_sessions(rig, 3600)
    rig.fake.set_knob("claims", {"auth_time": int(time.time()) - 3600})
    _start, callback = _step_up(rig, sub=SUB, email=EMAIL)
    assert _refresh_target(callback[2]) == "/account?flash=account_delete_failed"
    assert _account_exists(rig)


def test_a_recent_sign_in_deletes_straight_away(rig):
    status, headers, _b = _delete(rig)
    assert status == 303 and headers["Location"] == "/account/deleted"
    assert not _account_exists(rig)
