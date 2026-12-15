# SPDX-License-Identifier: AGPL-3.0-only
"""The Name row of the Account page and its "Your name" dialog: the served
row and dialog, saving, clearing and refusing names, the anti-forgery token,
and an audit row that holds no name. Every assertion reads served pages,
audit rows and the database."""
import pytest

import fleet_console_support as fx
from companion import prefs
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import fleet_db


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    return server, seed, fx.user_cookie(server.state_dir, email=fx.OWNER_EMAIL)


def _user_id(server, email=fx.OWNER_EMAIL):
    conn = fleet_db.connect(server.state_dir)
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
    finally:
        conn.close()


def _names(server, email=fx.OWNER_EMAIL):
    conn = fleet_db.connect(server.state_dir)
    try:
        return fleet_db.get_user_names(conn, _user_id(server, email))
    finally:
        conn.close()


def _save(server, cookie, first, last, csrf=True):
    fields = {"first_name": first, "last_name": last}
    return http_request(
        server.url("/account/name"), method="POST", cookie=cookie,
        data=with_csrf(cookie if csrf else None, fields),
        extra_headers={"Origin": server.base_url()})


def _account(server, cookie, query=""):
    _s, _h, body = fx.get(server, cookie, "/account" + query)
    return parse_html(body)


def test_without_a_name_the_row_offers_to_add_one_and_the_dialog_is_empty(rig):
    server, _seed, cookie = rig
    page = _account(server, cookie)
    rows = page.select('section[aria-labelledby="account-identity"] li.row')
    assert "Name" in rows[0].text() and "Add" in rows[0].text()
    assert rows[0].select_one("a.row__main").attrs["href"] == "#dlg-account-name"
    dialog = page.select_one("dialog#dlg-account-name")
    assert dialog is not None and "open" not in dialog.attrs
    assert dialog.select_one("form").attrs["action"] == "/account/name"
    first = dialog.select_one('input[name="first_name"]')
    last = dialog.select_one('input[name="last_name"]')
    assert first.attrs["value"] == "" and last.attrs["value"] == ""
    assert first.attrs["autocomplete"] == "given-name" and last.attrs["autocomplete"] == "family-name"
    assert first.attrs["maxlength"] == "60" and last.attrs["maxlength"] == "60"


def test_saving_stores_the_trimmed_names_and_shows_them_on_the_row(rig):
    server, _seed, cookie = rig
    status, headers, _b = _save(server, cookie, "  Camille ", " Martin  ")
    assert status == 303 and headers["Location"] == "/account"
    assert _names(server) == ("Camille", "Martin")
    page = _account(server, cookie)
    row = page.select_one("li.account-name")
    assert "Camille Martin" in row.text()
    dialog = page.select_one("dialog#dlg-account-name")
    assert dialog.select_one('input[name="first_name"]').attrs["value"] == "Camille"
    assert dialog.select_one('input[name="last_name"]').attrs["value"] == "Martin"


def test_the_audit_row_names_the_action_but_never_the_names(rig):
    server, _seed, cookie = rig
    _save(server, cookie, "Camille", "Martin")
    (row,) = fx.audit_rows(server.state_dir, "user.names")
    assert row["outcome"] == "ok" and row["target_id"] == str(_user_id(server))
    assert "Camille" not in repr(row) and "Martin" not in repr(row)


def test_empty_fields_clear_the_names(rig):
    server, _seed, cookie = rig
    _save(server, cookie, "Camille", "Martin")
    _save(server, cookie, "", "  ")
    assert _names(server) == ("", "")
    assert "Add" in _account(server, cookie).select_one("li.account-name").text()


@pytest.mark.parametrize("first,last", [("x" * 61, "Martin"), ("Camille", "bell\x07"),
                                         ("tab\there", "")])
def test_a_refused_name_stores_nothing_and_reopens_the_dialog_without_the_typed_text(
        rig, first, last):
    server, _seed, cookie = rig
    _save(server, cookie, "Camille", "Martin")
    status, headers, _b = _save(server, cookie, first, last)
    assert status == 303 and headers["Location"] == "/account?name_error=invalid"
    assert _names(server) == ("Camille", "Martin")
    page = _account(server, cookie, "?name_error=invalid")
    dialog = page.select_one("dialog#dlg-account-name")
    assert "open" in dialog.attrs
    assert "At most 60 characters" in dialog.text()
    assert dialog.select_one('input[name="first_name"]').attrs["aria-invalid"] == "true"
    assert dialog.select_one('input[name="first_name"]').attrs["value"] == "Camille"


def test_the_save_needs_the_anti_forgery_token(rig):
    server, _seed, cookie = rig
    status, _h, _b = _save(server, cookie, "Camille", "Martin", csrf=False)
    assert status == 403
    assert _names(server) == ("", "")


def test_a_signed_out_save_changes_nothing(rig):
    server, _seed, _cookie = rig
    status, _h, _b = http_request(
        server.url("/account/name"), method="POST",
        data=with_csrf(None, {"first_name": "Camille", "last_name": "Martin"}),
        extra_headers={"Origin": server.base_url()})
    assert status in (302, 303, 401, 403)
    assert _names(server) == ("", "")


def test_each_person_only_changes_their_own_name(rig):
    server, _seed, cookie = rig
    other = fx.user_cookie(server.state_dir, email=fx.USER_EMAIL)
    _save(server, other, "Alex", "Dupont")
    assert _names(server, fx.USER_EMAIL) == ("Alex", "Dupont")
    assert _names(server) == ("", "")
    assert "Alex" not in _account(server, cookie).text()


def test_the_dialog_speaks_french(rig):
    server, _seed, cookie = rig
    _s, _h, body = fx.get(server, cookie + "; sp_ui_lang=fr", "/account")
    page = parse_html(body)
    assert "Ajouter" in page.select_one("li.account-name").text()
    dialog = page.select_one("dialog#dlg-account-name")
    assert "Votre nom" in dialog.text() and "Prénom" in dialog.text()
