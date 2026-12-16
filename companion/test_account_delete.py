# SPDX-License-Identifier: AGPL-3.0-only
"""Delete my account from the Account page: the served row and confirmation,
who is offered it, the POST (sign-in, anti-forgery token, what it erases),
the cleared session, the public done page and the Auth0 failure audit. Every
assertion reads served pages, audit rows and the database."""
import json
import os

import pytest

import fleet_console_support as fx
from companion import prefs
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import device_dirs, fleet_db


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    return server, seed, fx.user_cookie(server.state_dir, email=fx.OWNER_EMAIL)


def _account(server, cookie, lang=""):
    _s, _h, body = fx.get(server, cookie + lang, "/account")
    return parse_html(body)


def _delete(server, cookie, csrf=True):
    return http_request(
        server.url("/account/delete"), method="POST", cookie=cookie,
        data=with_csrf(cookie if csrf else None, {}),
        extra_headers={"Origin": server.base_url()})


def _db(server):
    return fleet_db.connect(server.state_dir)


def _user(server, email):
    conn = _db(server)
    try:
        return fleet_db.get_user_by_email(conn, email)
    finally:
        conn.close()


def _share_and_place(server, seed):
    """The owner co-manages the administrator's frame and saved one place."""
    conn = _db(server)
    try:
        fleet_db.add_co_manager(conn, seed.live_id, seed.owner_id, seed.admin_id)
        fleet_db.add_location(conn, "Home", 48.7, 2.4, "Europe/Paris", seed.owner_id)
    finally:
        conn.close()


def test_the_row_is_red_last_and_opens_the_confirmation(rig):
    server, _seed, cookie = rig
    page = _account(server, cookie)
    row = page.select_one("li.account-delete")
    assert row.text().strip() == "Delete my account"
    assert "row--danger" in row.attrs["class"]
    assert row.select_one("a").attrs["href"] == "#dlg-account-delete"
    dialog = page.select_one("dialog#dlg-account-delete")
    assert dialog.select_one("form").attrs["action"] == "/account/delete"
    assert dialog.select_one(".modal__danger-icon svg")
    assert dialog.select_one("button.btn--danger").text().strip() == "Delete"


def test_the_confirmation_lists_owned_and_shared_frames_and_places(rig):
    server, seed, cookie = rig
    lines = [li.text() for li in _account(server, cookie).select(".account-delete-list li")]
    assert lines == [
        "Your account, your name and your e-mail",
        "Kitchen becomes a free frame: its flights and settings are erased"]
    _share_and_place(server, seed)
    lines = [li.text() for li in _account(server, cookie).select(".account-delete-list li")]
    assert lines[2:] == ["You no longer manage Orly frame", "Your saved places"]


def test_an_administrator_gets_the_row_unless_they_are_the_only_one(rig):
    server, seed, _cookie = rig
    admin = fx.admin_cookie(server.state_dir)
    assert _account(server, admin).select("li.account-delete")
    conn = _db(server)
    try:
        conn.execute("DELETE FROM users WHERE id = ?", (seed.admin2_id,))
        conn.commit()
    finally:
        conn.close()
    page = _account(server, admin)
    assert not page.select("li.account-delete")
    assert not page.select("dialog#dlg-account-delete")


def test_deleting_erases_the_account_retires_its_frame_and_ends_the_session(rig):
    server, seed, cookie = rig
    _share_and_place(server, seed)
    frame_dir = device_dirs.resolve_state_dir(
        server.state_dir, device_dirs.state_path_for(seed.owned_id))
    with open(os.path.join(frame_dir, "config.json"), "w") as fh:
        json.dump({"x": 1}, fh)
    status, headers, _b = _delete(server, cookie)
    assert status == 303 and headers["Location"] == "/account/deleted"
    assert "Max-Age=0" in headers["Set-Cookie"] and "sp_session=" in headers["Set-Cookie"]
    assert _user(server, fx.OWNER_EMAIL) is None
    assert not os.path.exists(os.path.join(frame_dir, "config.json"))
    conn = _db(server)
    try:
        device = conn.execute(
            "SELECT owner_user_id FROM devices WHERE id = ?", (seed.owned_id,)).fetchone()
        places = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        shares = conn.execute("SELECT COUNT(*) FROM device_co_managers").fetchone()[0]
        audit = conn.execute("SELECT * FROM audit_log").fetchall()
    finally:
        conn.close()
    assert device is None or device["owner_user_id"] is None
    assert places == 0 and shares == 0
    assert all(fx.OWNER_EMAIL not in json.dumps(dict(row)) for row in audit)
    assert [r for r in audit if r["action"] == "user.delete"]
    after = http_request(server.url("/account"), cookie=cookie)
    assert after[0] in (302, 303) and after[1]["Location"].startswith("/login")


def test_the_done_page_is_public_and_says_the_account_is_gone(rig):
    server, _seed, _cookie = rig
    status, _h, body = http_request(server.url("/account/deleted"))
    page = parse_html(body.decode("utf-8"))
    assert status == 200
    assert page.select_one("h1").text() == "Account deleted"
    assert "Your data is erased. Thank you for trying SkyPane." in page.text()
    assert "14 days" in page.text()
    assert not page.select("form") and not page.select("a.btn")


def test_the_delete_needs_the_anti_forgery_token(rig):
    server, _seed, cookie = rig
    status, _h, _b = _delete(server, cookie, csrf=False)
    assert status == 403
    assert _user(server, fx.OWNER_EMAIL) is not None


def test_a_signed_out_delete_changes_nothing(rig):
    server, _seed, _cookie = rig
    status, _h, _b = http_request(
        server.url("/account/delete"), method="POST", data=with_csrf(None, {}),
        extra_headers={"Origin": server.base_url()})
    assert status in (302, 303, 401, 403)
    assert _user(server, fx.OWNER_EMAIL) is not None


def test_each_person_only_deletes_their_own_account(rig):
    server, _seed, cookie = rig
    other = fx.user_cookie(server.state_dir, email=fx.USER_EMAIL)
    _delete(server, other)
    assert _user(server, fx.USER_EMAIL) is None
    assert _user(server, fx.OWNER_EMAIL) is not None
    assert _account(server, cookie).select("li.account-delete")


def test_the_only_administrator_is_refused_and_told(rig):
    server, seed, _cookie = rig
    conn = _db(server)
    try:
        conn.execute("DELETE FROM users WHERE id = ?", (seed.admin2_id,))
        conn.commit()
    finally:
        conn.close()
    admin = fx.admin_cookie(server.state_dir)
    status, headers, _b = _delete(server, admin)
    assert status == 303
    assert headers["Location"] == "/account?flash=account_delete_failed"
    assert _user(server, fx.ADMIN_EMAIL) is not None
    _s, _h, body = fx.get(server, admin, headers["Location"])
    assert "Your account could not be deleted." in body


def test_an_auth0_failure_is_audited_without_the_identity(rig):
    server, seed, cookie = rig
    conn = _db(server)
    try:
        conn.execute(
            "UPDATE users SET iss = ?, sub = ? WHERE id = ?",
            ("https://tenant.example.test/", "auth0|abc123", seed.owner_id))
        conn.commit()
    finally:
        conn.close()
    status, headers, _b = _delete(server, cookie)
    assert status == 303 and headers["Location"] == "/account/deleted"
    conn = _db(server)
    try:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE action = 'user.identity_delete'").fetchall()
    finally:
        conn.close()
    assert [r["outcome"] for r in rows] == ["failed"]
    assert "auth0|abc123" not in json.dumps([dict(r) for r in rows])
    assert fx.OWNER_EMAIL not in json.dumps([dict(r) for r in rows])


def test_the_row_dialog_and_done_page_speak_french(rig):
    server, _seed, cookie = rig
    page = _account(server, cookie, "; sp_ui_lang=fr")
    assert page.select_one("li.account-delete").text().strip() == "Supprimer mon compte"
    dialog = page.select_one("dialog#dlg-account-delete")
    assert "Supprimer votre compte ?" in dialog.text() and "C’est définitif." in dialog.text()
    _s, _h, body = http_request(
        server.url("/account/deleted"), cookie="sp_ui_lang=fr")
    assert "Compte supprimé" in body.decode("utf-8")
