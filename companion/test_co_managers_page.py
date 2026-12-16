# SPDX-License-Identifier: AGPL-3.0-only
"""The Access group of Frame settings, the Leave dialog, the Fleet wiring, the
Frame settings page that hosts them and the Account "Shared" mark: group markup,
the view builder's guards, the return_to whitelist, and the leave toast.
Assertions read served HTML, never source."""
import html
import re

import pytest

import fleet_console_support as fx
from companion import device_scope, prefs
from companion.pages import co_managers_card as card
from companion_app_server import InProcessAppServer, http_request, served_stylesheet, with_csrf
from companion_markup import css_rules, declarations_for, parse_html
from server import fleet_db, hardware

OWNER = "owner@example.test"
CO_EMAIL = "co-manager@example.test"
OTHER_CO = "Zed.Second@example.test"
STRANGER_EMAIL = "stranger@example.test"
INVITED_EMAIL = "invited-only@example.test"
TOKEN = "csrf-token-value"
FRAME_ID = "d_0a1b2c3d"
PREFIX = "/devices/" + FRAME_ID


@pytest.fixture(autouse=True)
def _request_state():
    prefs.set_request_prefs(lang="en")
    prefs.set_request_csrf(TOKEN)
    device_scope.set_request_scope(None, ())
    yield
    prefs.set_request_prefs(lang="en")
    prefs.set_request_csrf("")
    device_scope.set_request_scope(None, ())


def _view(**overrides):
    values = dict(
        owner_email=OWNER, members=((7, CO_EMAIL, False),), candidates=(),
        viewer_user_id=1, is_admin_viewer=False)
    values.update(overrides)
    return card.CardView(**values)


def _tree(view, return_to=card.RETURN_FLEET):
    return parse_html(card.access_group_html(view, FRAME_ID, return_to, "Access"))


def _forms_to(tree, route):
    return [f for f in tree.select("form") if f.attrs["action"].endswith(route)]


def _rows(tree):
    return [row for row in tree.select("section.frame-access ul.group > li.row")
            if "row--form" not in row.attrs["class"] and "access-empty" not in row.attrs["class"]]


def _hidden(form):
    return {n.attrs["name"]: n.attrs.get("value") for n in form.select("input")}


# --- the Access group: owner ------------------------------------------------


def test_the_access_group_is_one_labelled_group_of_rows_with_no_dialog():
    tree = _tree(_view())
    assert not tree.select("dialog")
    (group,) = tree.select("section.group-block")
    assert group.attrs["aria-labelledby"] == card.ACCESS_LABEL_ID
    assert "frame-access" in group.attrs["class"]
    assert [h.text() for h in tree.select("h2.section-label")] == ["Access"]
    # One glass surface: the owner, the co-managers and the Add form are rows of it.
    assert len(tree.select("ul.group")) == 1
    assert tree.select_one(".row__form button").text() == "Add"
    for stale in (".data-card", ".data-cards", ".row--purpose", "[open]"):
        assert not tree.select(stale)


def test_the_owner_comes_first_then_the_co_managers_in_the_given_order():
    tree = _tree(_view(members=((8, OTHER_CO, False), (7, "alpha@example.test", False))))
    emails = [row.select_one("span.co-manager__email").text() for row in _rows(tree)]
    assert emails == [OWNER, OTHER_CO, "alpha@example.test"]
    assert "Owner" in _rows(tree)[0].text()


def test_every_co_manager_gets_a_remove_link_to_its_own_dialog_and_the_owner_none():
    tree = _tree(_view(members=((7, CO_EMAIL, False), (8, OTHER_CO, False))))
    rows = _rows(tree)
    assert not rows[0].select("a[data-modal-open]")
    assert not tree.select("form.co-manager__remove")
    for row, user_id, email in ((rows[1], 7, CO_EMAIL), (rows[2], 8, OTHER_CO)):
        link = row.select_one("a[data-modal-open]")
        assert link.attrs["href"] == "#" + card.remove_person_dialog_id(FRAME_ID, user_id)
        assert link.text() == "Remove"
        assert link.attrs["class"] == "btn btn--ghost co-manager__remove-btn"
        assert link.attrs["aria-label"] == "Remove %s from this frame" % email


def _remove_dialogs(view, return_to="/fleet", dismiss="/fleet?frame=x"):
    return parse_html(card.remove_dialogs_html(view, FRAME_ID, return_to, dismiss))


def test_each_remove_dialog_asks_with_the_address_and_posts_the_unchanged_form():
    tree = _remove_dialogs(_view(members=((7, CO_EMAIL, False), (8, OTHER_CO, False))))
    dialogs = tree.select("dialog")
    assert [d.attrs["id"] for d in dialogs] == [
        card.remove_person_dialog_id(FRAME_ID, 7), card.remove_person_dialog_id(FRAME_ID, 8)]
    for dialog, user_id, email in ((dialogs[0], "7", CO_EMAIL), (dialogs[1], "8", OTHER_CO)):
        assert "modal--confirm" in dialog.attrs["class"]
        assert dialog.select_one("h2.modal__title").text() == "Remove %s?" % email
        (form,) = dialog.select("form")
        assert form.attrs["method"] == "post"
        assert form.attrs["action"] == PREFIX + card.REMOVE_ROUTE
        assert _hidden(form) == {
            "csrf_token": TOKEN, "return_to": "/fleet", "user_id": user_id}
        box = dialog.select_one(".modal__box")
        assert box.text().strip() == "This person will lose access to this frame."
        assert box.select_one("svg")
        submit = form.select_one("button")
        assert submit.text() == "Remove" and "btn--danger" in submit.attrs["class"]
        cancel = form.select_one("a.modal__dismiss")
        assert cancel.text() == "Cancel" and cancel.attrs["href"] == "/fleet?frame=x"
        assert "autofocus" in cancel.attrs and "autofocus" not in submit.attrs


def test_the_remove_dialog_is_french_in_french():
    prefs.set_request_prefs(lang="fr")
    dialog = _remove_dialogs(_view()).select_one("dialog")
    assert dialog.select_one("h2.modal__title").text() == "Retirer %s ?" % CO_EMAIL
    assert dialog.select_one(".modal__box").text().strip() == (
        "Cette personne n’aura plus accès à ce cadre.")
    assert dialog.select_one("button").text() == "Retirer"
    assert dialog.select_one("a.modal__dismiss").text() == "Annuler"


def test_a_frame_without_co_managers_has_no_remove_dialog():
    assert card.remove_dialogs_html(_view(members=()), FRAME_ID, "/fleet", "/fleet") == ""


def test_an_owner_types_an_email_in_a_required_bounded_field():
    tree = _tree(_view(), return_to=card.frame_settings_path(FRAME_ID))
    field = tree.select_one('input[type="email"]')
    assert field.attrs["name"] == "email"
    assert "required" in field.attrs
    assert field.attrs["maxlength"] == "254"
    assert field.attrs["autocomplete"] == "off"
    assert tree.select_one('label[for="%s"]' % field.attrs["id"]).text() == "E-mail address"
    help_id = field.attrs["aria-describedby"]
    assert "must already be invited" in tree.select_one("p#%s" % help_id).text()
    (form,) = _forms_to(tree, card.ADD_ROUTE)
    assert form.attrs["action"] == PREFIX + card.ADD_ROUTE
    assert _hidden(form)["return_to"] == card.frame_settings_path(FRAME_ID)
    assert form.select_one('button[type="submit"]').text() == "Add"
    assert not tree.select("select")


def test_an_owner_with_no_co_managers_sees_one_row_that_says_so_and_adds():
    tree = _tree(_view(members=()), return_to=card.frame_settings_path(FRAME_ID))
    assert len(_rows(tree)) == 1
    (row,) = tree.select("li.access-empty")
    assert row.select_one(".row__label").text() == "Co-managers"
    assert row.select_one(".row__detail").text() == (
        "None yet. An invited person can also manage this frame.")
    # The row is also the Add form: the typed address and an outline Add button.
    (form,) = _forms_to(tree, card.ADD_ROUTE)
    assert form.select_one(".row__text") is not None
    field = form.select_one('input[type="email"]')
    assert field.attrs["placeholder"] == "E-mail address"
    assert "aria-describedby" not in field.attrs
    button = form.select_one('button[type="submit"]')
    assert button.text() == "Add" and "btn--secondary" in button.attrs["class"]
    assert "No co-managers yet" not in tree.text()
    assert "must already be invited" not in tree.text()
    assert len(tree.select("li.row")) == 2


def test_with_co_managers_the_add_row_stays_a_separate_outline_button_row():
    tree = _tree(_view())
    assert not tree.select("li.access-empty")
    assert "Co-managers" not in tree.text()
    button = tree.select_one('.row__form button[type="submit"]')
    assert button.text() == "Add" and "btn--secondary" in button.attrs["class"]


# --- the Access group: administrator ----------------------------------------------


def test_an_admin_picks_from_the_eligible_people_with_the_email_as_the_value():
    tree = _tree(_view(is_admin_viewer=True, candidates=("a@example.test", "b@example.test")))
    select = tree.select_one("select")
    assert select.attrs["name"] == "email"
    assert "required" in select.attrs
    options = [(o.attrs["value"], o.text()) for o in select.select("option")]
    assert options == [
        ("", "Choose a person"), ("a@example.test", "a@example.test"),
        ("b@example.test", "b@example.test")]
    assert not tree.select('input[type="email"]')
    assert tree.select_one('label[for="%s"]' % select.attrs["id"]).text() == "Invited person"
    (form,) = _forms_to(tree, card.ADD_ROUTE)
    assert form.select_one('button[type="submit"]').text() == "Add"


def test_an_admin_with_nobody_left_to_add_sees_a_line_and_no_control():
    tree = _tree(_view(is_admin_viewer=True, candidates=()))
    assert "Everyone who is invited is already on this frame." in tree.text()
    assert not tree.select("select")
    assert not _forms_to(tree, card.ADD_ROUTE)


def test_an_admin_with_no_co_managers_gets_the_picker_in_the_same_row():
    tree = _tree(_view(members=(), is_admin_viewer=True, candidates=("a@example.test",)))
    (row,) = tree.select("li.access-empty")
    assert row.select_one(".row__label").text() == "Co-managers"
    assert row.select("select") and not tree.select('input[type="email"]')
    assert row.select_one('button[type="submit"]').text() == "Add"
    assert "Choose an invited person" not in tree.text()


def test_an_admin_with_no_co_managers_and_nobody_to_add_gets_the_line_and_the_note():
    tree = _tree(_view(members=(), is_admin_viewer=True, candidates=()))
    (row,) = tree.select("li.access-empty")
    assert "None yet." in row.text()
    assert "Everyone who is invited is already on this frame." in tree.text()
    assert not _forms_to(tree, card.ADD_ROUTE)


def test_the_disabled_pill_and_the_you_pill_show_on_the_right_rows():
    tree = _tree(_view(
        members=((7, CO_EMAIL, True), (8, OTHER_CO, False)), viewer_user_id=8))
    rows = _rows(tree)
    assert "Disabled" in rows[1].text() and "You" not in rows[1].text()
    assert "You" in rows[2].text() and "Disabled" not in rows[2].text()


def test_the_page_does_not_steal_focus_into_the_add_control():
    tree = _tree(_view())
    assert "autofocus" not in tree.select_one('input[type="email"]').attrs


# --- leave dialog -----------------------------------------------------------


def test_the_leave_dialog_is_confirm_only_destructive_and_posts_no_id():
    tree = parse_html(card.leave_dialog_html(FRAME_ID, "Kitchen"))
    assert tree.select_one("h2.modal__title").text() == "Leave this frame?"
    assert tree.select_one(".modal__subtitle").text() == "Kitchen"
    form = tree.select_one("form")
    assert form.attrs["action"] == PREFIX + card.LEAVE_ROUTE
    assert _hidden(form) == {"csrf_token": TOKEN}
    assert "You lose access to this frame" in form.text()
    assert "btn--danger" in form.select_one('button[type="submit"]').attrs["class"]
    assert form.select_one('button[type="submit"]').text() == "Leave this frame"
    keep = tree.select_one("a.modal__dismiss")
    assert keep.text() == "Stay on this frame"
    assert "autofocus" in keep.attrs
    assert keep.attrs["href"] == "/account"


# --- escaping, French --------------------------------------------------------


def test_every_address_is_escaped():
    nasty = 'a<b>&"c@example.test'
    raw = card.access_group_html(
        _view(owner_email=nasty, members=((7, nasty, False),),
              is_admin_viewer=True, candidates=(nasty,)),
        FRAME_ID, card.RETURN_FLEET, nasty)
    assert nasty not in raw
    assert "<b>" not in raw
    assert html.escape(nasty, quote=True) in raw
    tree = parse_html(raw)
    assert tree.select_one("span.co-manager__email").text() == nasty


def test_the_french_access_group_and_leave_dialog_use_the_french_catalogue():
    prefs.set_request_prefs(lang="fr")
    text = _tree(_view(is_admin_viewer=True, candidates=("a@example.test",))).text()
    for expected in (
            "Propriétaire", "Retirer", "Personne invitée", "Choisir une personne", "Ajouter"):
        assert expected in text
    assert "Owner" not in text and "Remove" not in text and "Add" not in text
    leave = parse_html(card.leave_dialog_html(FRAME_ID, "Kitchen")).text()
    assert "Quitter ce cadre" in leave
    assert "Rester sur ce cadre" in leave


# --- the return_to whitelist -----------------------------------------------


@pytest.mark.parametrize("value", ["/fleet", card.frame_settings_path(FRAME_ID)])
def test_only_fleet_and_the_frames_own_settings_page_are_accepted_as_return_targets(value):
    assert card.safe_return_to(value, FRAME_ID) == value


@pytest.mark.parametrize("value", [
    "https://evil.example/fleet", "//evil.example", "/users", "/fleet/", "/fleet?x=1",
    "/Fleet", " /fleet", "/fleet\r\nSet-Cookie: x=1", "", None, 5, ["/fleet"],
    "/account", card.frame_settings_path(FRAME_ID) + "?x=1",
    card.frame_settings_path(FRAME_ID) + "/", card.frame_settings_path("d_0a1b2c3e"),
    "/devices/%s/update-settings" % FRAME_ID])
def test_every_other_return_target_is_ignored(value):
    assert card.safe_return_to(value, FRAME_ID) is None


def test_the_frames_settings_page_is_not_a_return_target_without_a_frame():
    assert card.safe_return_to(card.frame_settings_path(FRAME_ID)) is None


# --- stylesheet ------------------------------------------------------------


def test_the_dialog_rules_use_existing_tokens_only(tmp_path):
    server = InProcessAppServer(str(tmp_path / "state"))
    try:
        css = served_stylesheet(server)
    finally:
        server.stop()
    rules = [rule for rule in css_rules(css)
             if any(sel.startswith(".co-manager__") for sel in rule.selectors)]
    selectors = {sel for rule in rules for sel in rule.selectors}
    assert {".co-manager__email", ".co-manager__remove"} <= selectors
    assert declarations_for(css, ".co-manager__email") == {
        "overflow-wrap": "anywhere", "min-width": "0"}
    for rule in rules:
        for _name, value in rule.declarations:
            assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", value)
            for token in re.findall(r"var\((--[a-z-]+)\)", value):
                assert re.fullmatch(
                    r"--(space-(xs|sm|md|lg)|radius-control|color-status-error"
                    r"|font-label-size|weight-semibold)", token), token


# --- over real HTTP ---------------------------------------------------------


class Rig:
    def __init__(self, server, seed, cookies):
        self.server = server
        self.seed = seed
        self.cookies = cookies
        self.path = "/devices/%s/" % seed.owned_id

    def get(self, who, path=None):
        status, headers, body = http_request(
            self.server.url(path or self.path), cookie=self.cookies[who])
        return status, headers, body.decode("utf-8", "replace")

    def post(self, who, route, form):
        cookie = self.cookies[who]
        status, headers, body = http_request(
            self.server.url("/devices/%s%s" % (self.seed.owned_id, route)),
            method="POST", cookie=cookie, data=with_csrf(cookie, form),
            extra_headers={"Origin": self.server.base_url()})
        return status, headers, body.decode("utf-8", "replace")

    def db(self, fn):
        conn = fleet_db.connect(self.server.state_dir)
        try:
            return fn(conn)
        finally:
            conn.close()

    def fleet(self, who="admin", query=""):
        status, _headers, body = self.get(who, "/fleet" + query)
        assert status == 200
        return parse_html(body), body

    def dialog(self, query=""):
        """The Access section of the owned frame (inline on the page; no dialog)."""
        tree, _body = self.fleet(query=query or "?frame=" + self.seed.owned_id)
        found = tree.select("section.fleet-block--access")
        return found[0] if found else None


@pytest.fixture
def rig(tmp_path):
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir)
    seed = fx.seed_fleet(state_dir)
    cookies = {
        "owner": fx.user_cookie(state_dir, email=fx.OWNER_EMAIL),
        "co": fx.user_cookie(state_dir, email=CO_EMAIL),
        "stranger": fx.user_cookie(state_dir, email=STRANGER_EMAIL),
        "admin": fx.admin_cookie(state_dir),
    }
    built = Rig(server, seed, cookies)

    def seed_people(conn):
        built.co_id = fleet_db.get_user_by_email(conn, CO_EMAIL)["id"]
        fleet_db.add_co_manager(conn, seed.owned_id, built.co_id, None)
        fleet_db.add_user(conn, INVITED_EMAIL, "user")
    built.db(seed_people)
    yield built
    server.stop()


def test_fleet_shows_the_access_section_inline_not_behind_a_menu_or_dialog(rig):
    tree, _body = rig.fleet(query="?frame=" + rig.seed.owned_id)
    assert [a.attrs["aria-label"] for a in tree.select("div.fleet-head a.fleet-icon-button")] == [
        "Open the personal view of Kitchen", "Rename Kitchen"]
    assert not tree.select("dialog#dlg-access-%s" % rig.seed.owned_id.replace("_", "-"))
    section = tree.select("section.fleet-block--access")[0]
    emails = [n.text() for n in section.select("span.co-manager__email")]
    assert emails == [fx.OWNER_EMAIL, CO_EMAIL]


def test_the_admin_add_dialog_offers_the_invited_people_and_the_section_the_remove_forms(rig):
    tree, _body = rig.fleet(query="?frame=" + rig.seed.owned_id)
    add_dialog = tree.select_one("dialog#" + card.add_dialog_id(rig.seed.owned_id))
    options = [o.attrs["value"] for o in add_dialog.select("select option")]
    assert INVITED_EMAIL in options
    (add_form,) = _forms_to(add_dialog, card.ADD_ROUTE)
    assert _hidden(add_form)["return_to"] == "/fleet"
    section = tree.select("section.fleet-block--access")[0]
    # The section itself holds one row that opens the dialog, not a form.
    assert not section.select("select")
    assert section.select_one('a[data-modal-open][href="#%s"]' % add_dialog.attrs["id"])
    assert not _forms_to(section, card.REMOVE_ROUTE)
    remove_dialog = tree.select_one(
        "dialog#" + card.remove_person_dialog_id(rig.seed.owned_id, rig.co_id))
    (remove,) = _forms_to(remove_dialog, card.REMOVE_ROUTE)
    assert remove.attrs["action"] == "/devices/%s%s" % (rig.seed.owned_id, card.REMOVE_ROUTE)


def test_access_query_selects_the_frame_and_its_access_tab_without_a_dialog(rig):
    tree, _body = rig.fleet(query="?access=" + rig.seed.owned_id)
    assert tree.select_one("div.fleet-blocks").attrs["data-fleet-focus"] == "access"
    assert not [d for d in tree.select("dialog") if "open" in d.attrs]
    section = tree.select("section.fleet-block--access")[0]
    assert fx.OWNER_EMAIL in section.text()


def test_an_unknown_access_value_opens_nothing_and_is_not_echoed(rig):
    probe = "zz_<script>x"
    tree, body = rig.fleet(query="?access=" + probe.replace("<", "%3C").replace(">", "%3E"))
    assert not [d for d in tree.select("dialog") if "open" in d.attrs]
    assert probe not in body


def test_neither_an_owner_nor_a_co_manager_can_open_fleet(rig):
    for who in ("owner", "co", "stranger"):
        assert rig.get(who, "/fleet")[0] in (403, 404)


def test_the_invited_list_never_reaches_a_non_admin_through_the_frame_pages(rig):
    for who in ("owner", "co"):
        _status, _headers, body = rig.get(who)
        assert INVITED_EMAIL not in html.unescape(body)
        assert "co-manager__" not in body


def test_home_carries_no_co_managers_card_for_anyone(rig):
    for who in ("owner", "co", "admin"):
        status, _headers, body = rig.get(who)
        assert status == 200
        assert "home-co-managers" not in body
        assert "Co-managers" not in html.unescape(body)
    status, _headers, body = rig.get("stranger")
    assert status == 404
    assert CO_EMAIL not in body


def test_a_disabled_co_manager_keeps_the_row_with_a_pill(rig):
    other = rig.db(lambda c: fleet_db.add_user(c, OTHER_CO.lower(), "user"))
    rig.db(lambda c: fleet_db.add_co_manager(c, rig.seed.owned_id, other, None))
    rig.db(lambda c: fleet_db.set_user_disabled(c, OTHER_CO.lower(), True))
    disabled = [r for r in rig.dialog().select("ul.group > li.row") if OTHER_CO.lower() in r.text()]
    assert "Disabled" in disabled[0].text()


def test_a_role_change_keeps_the_co_manager_row(rig):
    def co_rows():
        return [n.text() for n in rig.dialog().select("span.co-manager__email")]

    for role in ("admin", "user"):
        rig.db(lambda c, role=role: c.execute(
            "UPDATE users SET role = ? WHERE id = ?", (role, rig.co_id)))
        assert CO_EMAIL in co_rows()


def test_adding_with_a_fleet_return_goes_back_to_the_frame_with_the_dialog_closed(rig):
    status, headers, _body = rig.post(
        "admin", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": "/fleet"})
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s&tab=access" % rig.seed.owned_id
    assert "sp_flash=" in headers["Set-Cookie"]
    cookie = rig.cookies["admin"] + "; " + headers["Set-Cookie"].split(";")[0]
    status, _headers, body = http_request(
        rig.server.url(headers["Location"]), cookie=cookie)
    text = html.unescape(body.decode("utf-8"))
    assert status == 200
    assert "Co-manager added" in text
    tree = parse_html(body.decode("utf-8"))
    assert tree.select("dialog[open]") == []
    inline = tree.select_one("section.fleet-block .co-manager__email")
    assert inline is not None
    assert INVITED_EMAIL in [
        n.text() for n in tree.select("section.fleet-block span.co-manager__email")]


def test_a_refused_add_and_a_removal_return_to_fleet_too(rig):
    _s, headers, _b = rig.post(
        "admin", card.ADD_ROUTE, {"email": "nobody@example.test", "return_to": "/fleet"})
    assert headers["Location"] == "/fleet?frame=%s&tab=access" % rig.seed.owned_id
    assert "nobody@example.test" not in str(headers)
    _s, headers, _b = rig.post(
        "admin", card.REMOVE_ROUTE, {"user_id": str(rig.co_id), "return_to": "/fleet"})
    assert headers["Location"] == "/fleet?frame=%s&tab=access" % rig.seed.owned_id
    assert rig.dialog().select("span.co-manager__email")[-1].text() == fx.OWNER_EMAIL


def test_the_frame_settings_return_uses_the_flash_query(rig):
    status, headers, _body = rig.post(
        "owner", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": _settings_path(rig)})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (_settings_path(rig), card.FLASH_ADDED)


def test_the_account_is_no_longer_a_return_target(rig):
    status, headers, _body = rig.post(
        "owner", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": "/account"})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (rig.path, card.FLASH_ADDED)


@pytest.mark.parametrize("target", [
    "https://evil.example/", "//evil.example/", "/users", "/fleet/x", "javascript:alert(1)"])
def test_an_unlisted_return_target_falls_back_to_the_frame_home(rig, target):
    status, headers, _body = rig.post(
        "admin", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": target})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (rig.path, card.FLASH_ADDED)
    assert "Set-Cookie" not in headers


def test_adding_without_a_return_target_keeps_the_home_toast(rig):
    status, headers, _body = rig.post("owner", card.ADD_ROUTE, {"email": INVITED_EMAIL})
    assert status == 303
    assert headers["Location"].endswith("?flash=" + card.FLASH_ADDED)
    status, _headers, body = rig.get("owner", headers["Location"])
    assert status == 200
    assert "Co-manager added" in html.unescape(body)


def test_a_co_manager_cannot_use_the_forms_whatever_the_return_target(rig):
    status, _headers, _body = rig.post(
        "co", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": "/fleet"})
    assert status in (403, 404)
    assert rig.db(lambda c: fleet_db.get_user_by_email(c, INVITED_EMAIL)) is not None
    assert [m for m in rig.dialog().select("span.co-manager__email")
            if m.text() == INVITED_EMAIL] == []


def test_a_french_request_renders_the_access_section_in_french(rig):
    status, _headers, body = http_request(
        rig.server.url("/fleet?frame=" + rig.seed.owned_id), cookie=rig.cookies["admin"],
        extra_headers={"Accept-Language": "fr"})
    text = html.unescape(body.decode("utf-8"))
    assert status == 200
    assert "Accès" in text and "Réattribuer" in text


_REMOVED_ACCESS_TEXT = {
    "en": (
        "People who can change this frame's settings alongside the owner",
        "No co-managers yet", "Choose an invited person to let them manage this frame too",
        "Add someone by e-mail address", "The person must already be invited"),
    "fr": (
        "Les personnes qui peuvent modifier les réglages de ce cadre",
        "Aucun cogestionnaire pour l’instant", "Choisissez une personne invitée",
        "Ajoutez quelqu’un par adresse e-mail", "La personne doit déjà être invitée")}


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_access_section_carries_the_people_and_the_actions_only(rig, lang):
    """the introduction, the empty-state text and the helper line are gone; the owner (with
    Reassign), one Add control remain; the Tools section holds the frame options"""
    status, _headers, body = http_request(
        rig.server.url("/fleet?frame=" + rig.seed.owned_id), cookie=rig.cookies["admin"],
        extra_headers={"Accept-Language": lang})
    assert status == 200
    tree = parse_html(body.decode("utf-8"))
    section = html.unescape(tree.select("section.fleet-block--access")[0].text())
    for removed in _REMOVED_ACCESS_TEXT[lang]:
        assert removed not in section, removed
    assert fx.OWNER_EMAIL in section
    assert len(tree.select("section.fleet-block--access .access-add")) == 1
    assert not tree.select(".fleet-retire")
    assert len(tree.select("section.fleet-block--access .row-action")) == 1
    # The owned frame never checked in, so it has no Delete history row.
    assert len(tree.select("section.fleet-block--options .fleet-option")) == 5
    # Calibrate states its mode in words; the four other tools keep their line behind an "i".
    assert len(tree.select("section.fleet-block--options .fleet-option .row__detail")) == 1
    assert len(tree.select("section.fleet-block--options .fleet-option details.console-tip")) == 4
    for removed in _REMOVED_ACCESS_TEXT[lang]:
        assert removed not in html.unescape(body.decode("utf-8")), removed


def _check_in(rig, frame_id, age_hours):
    import datetime
    from server import history_db
    state_dir = device_scope.find_device(rig.server.state_dir, frame_id).state_dir
    stamp = (datetime.datetime.now(datetime.timezone.utc)
             - datetime.timedelta(hours=age_hours)).isoformat(timespec="seconds")
    with history_db.open_db(state_dir) as conn:
        history_db.record_device_health(conn, stamp, 3900)


def _fleet_word(rig, name):
    tree, _body = rig.fleet()
    row = [r for r in tree.select("li.fleet-frame-row") if name in r.text()][0]
    return row.select_one('[role="img"]').attrs["aria-label"]


def _home_word(rig, path):
    _status, _headers, home = rig.get("admin", path)
    return parse_html(home).select_one(".home-state__dot").attrs["aria-label"]


def test_a_frame_late_by_its_own_wake_interval_reads_the_same_word_on_home_and_fleet(rig):
    # Late means three wake intervals without a check-in, counted from the
    # frame's own configured interval.
    from server import device_config
    frame = device_scope.find_device(rig.server.state_dir, rig.seed.live_id)
    device_config.save_device_config(frame.state_dir, wake_interval_s=1800)
    _check_in(rig, rig.seed.live_id, 3.5)
    word = _home_word(rig, "/devices/%s/" % rig.seed.live_id)
    assert word == "No contact"
    assert _fleet_word(rig, "Orly frame") == word


def test_a_silent_paired_frame_reads_the_same_word_on_home_and_fleet(rig):
    _check_in(rig, rig.seed.owned_id, 3.5)
    word = _home_word(rig, rig.path)
    assert word == "No contact"
    assert _fleet_word(rig, "Kitchen") == word


def test_a_battery_empty_frame_reads_the_same_word_on_home_and_fleet(rig):
    _check_in(rig, rig.seed.owned_id, 0.1)
    state_dir = device_scope.find_device(rig.server.state_dir, rig.seed.owned_id).state_dir
    from companion import wake
    from server import state_store
    state = state_store.load_poll_state(state_dir)
    state[wake.BATTERY_CRITICAL_STATE_KEY] = True
    state_store.save_poll_state(state_dir, state)
    word = _home_word(rig, rig.path)
    assert word == "Low battery"
    assert _fleet_word(rig, "Kitchen") == word


# --- the Account page ------------------------------------------------------


def _account(rig, who, query="", language=None):
    extra = {"Accept-Language": language} if language else None
    status, _headers, body = http_request(
        rig.server.url("/account" + query), cookie=rig.cookies[who], extra_headers=extra)
    assert status == 200
    return body.decode("utf-8")


def _settings(rig, who, query="", language=None):
    """The Frame settings page of the seeded frame."""
    extra = {"Accept-Language": language} if language else None
    status, _headers, body = http_request(
        rig.server.url(card.frame_settings_path(rig.seed.owned_id) + query),
        cookie=rig.cookies[who], extra_headers=extra)
    assert status == 200
    return body.decode("utf-8")


def _settings_path(rig):
    return card.frame_settings_path(rig.seed.owned_id)


def _frame_names(body):
    return [_label_name(n) for n in parse_html(body).select("li.account-frame .row__label")]


def _label_name(label):
    """A frame row's name without its Owner or Co-manager pill."""
    pill = label.select_one(".account-frame__role")
    return label.text().replace(pill.text(), "").strip() if pill else label.text()


def _row_of(tree, name):
    return [r for r in tree.select("li.account-frame") if name in r.text()][0]


def _leave_id(rig):
    return "dlg-leave-%s" % rig.seed.owned_id.replace("_", "-")


def _access_group(tree):
    """The Access group of a Frame settings page, or None."""
    found = tree.select('section[aria-labelledby="%s"]' % card.ACCESS_LABEL_ID)
    return found[0] if found else None


def _remove_id(rig):
    return "dlg-remove-frame-%s" % rig.seed.owned_id.replace("_", "-")


def _role_row_text(tree):
    (group,) = tree.select('section[aria-labelledby="account-identity"]')
    return [r.text() for r in group.select("li.row") if r.select_one(".row__label").text() in (
        "Role", "Rôle")][0]


def test_account_marks_each_frame_owner_or_co_manager_and_the_role_row_counts_shared_ones(rig):
    co = parse_html(_account(rig, "co"))
    assert co.select_one("li.account-frame .account-frame__role").text() == "Co-manager"
    assert "Co-manager of 1 frame" in _role_row_text(co)
    assert "User" in _role_row_text(co)
    owner = parse_html(_account(rig, "owner"))
    assert owner.select_one("li.account-frame .account-frame__role").text() == "Owner"
    assert "Co-manager" not in _role_row_text(owner)


def test_the_french_account_marks_and_counts_in_french(rig):
    co = parse_html(_account(rig, "co", language="fr"))
    assert co.select_one(".account-frame__role").text() == "Cogestionnaire"
    assert "Cogestionnaire de 1 cadre" in _role_row_text(co)
    owner = parse_html(_account(rig, "owner", language="fr"))
    assert owner.select_one(".account-frame__role").text() == "Propriétaire"


def test_the_role_row_counts_several_shared_frames_with_the_plural(rig):
    from companion.pages import account_page
    frames = tuple(
        account_page.FrameSummary("F%d" % i, "hw", "/devices/x%d/" % i, "x%d" % i, shared=True)
        for i in (1, 2))
    tree = parse_html(account_page.render(
        account_page.Identity("a@example.test", account_page.ROLE_USER), frames=frames))
    assert "Co-manager of 2 frames" in _role_row_text(tree)


def test_a_co_managed_frame_says_who_shared_it_and_offers_only_its_settings_gear(rig):
    tree = parse_html(_account(rig, "co"))
    (row,) = tree.select("li.account-frame")
    assert "Shared by %s" % fx.OWNER_EMAIL in row.text()
    assert row.select_one("a.row__main").attrs["href"] == rig.path
    (action,) = row.select("a.account-frame__action")
    assert action.attrs["href"] == _settings_path(rig)
    frame_dialogs = [
        d for d in tree.select("dialog")
        if d.attrs.get("id") not in ("dlg-account-name", "dlg-account-delete")]
    assert not frame_dialogs and "Manage access" not in tree.text()


def test_a_co_manager_leaves_from_the_frame_settings_not_manage_access(rig):
    tree = parse_html(_settings(rig, "co"))
    (opener,) = tree.select("a[data-modal-open]")
    assert opener.attrs["href"] == "#" + _leave_id(rig)
    assert "Leave this frame" in opener.text()
    assert tree.select_one("dialog#" + _leave_id(rig)) is not None
    assert _access_group(tree) is None
    assert not [d for d in tree.select("dialog") if d.attrs["id"].startswith("dlg-rename-")]
    assert "Manage access" not in tree.text()
    (name_row,) = [r for r in tree.select("li.row") if r.select_one(".row__label").text() == "Name"]
    assert "Kitchen" in name_row.text() and not name_row.select("a")


def test_the_leave_dialog_posts_to_the_frame_and_stays_on_its_settings_when_cancelled(rig):
    dialog = parse_html(_settings(rig, "co")).select_one("dialog#" + _leave_id(rig))
    form = dialog.select_one("form")
    assert form.attrs["action"] == "/devices/%s%s" % (rig.seed.owned_id, card.LEAVE_ROUTE)
    dismiss = dialog.select_one("a.modal__dismiss")
    assert dismiss.attrs["href"] == _settings_path(rig) and dismiss.text() == "Stay on this frame"


def test_an_owner_sees_the_access_items_on_the_page_and_renames_from_a_dialog(rig):
    tree = parse_html(_settings(rig, "owner"))
    assert "Shared by" not in tree.text()
    openers = [a for a in tree.select("a.row__main") if "data-modal-open" in a.attrs]
    (rename,) = [a for a in openers if a.attrs["href"].startswith("#dlg-rename-")]
    assert "Name" in rename.text()
    # The access items sit on the page itself: no Manage access dialog, no Access link row.
    assert not [d for d in tree.select("dialog") if "access" in d.attrs["id"]]
    assert not [a for a in tree.select("a.row__main") if a.text().startswith("Access")]
    group = _access_group(tree)
    assert group.select_one("h2.section-label").text() == "Access"
    assert [n.text() for n in group.select("span.co-manager__email")] == [
        fx.OWNER_EMAIL, CO_EMAIL]
    assert group.select_one('input[type="email"][name="email"]') is not None
    assert not tree.select("dialog#" + _leave_id(rig))
    forms = [f.attrs["action"] for f in group.select("form")]
    assert forms and all(
        a.startswith("/devices/%s/co-managers/" % rig.seed.owned_id) for a in forms)
    returns = {i.attrs["value"] for i in group.select('input[name="return_to"]')}
    assert returns == {_settings_path(rig)}
    assert all(f.select_one('input[name="csrf_token"]') for f in group.select("form"))


def test_an_owner_removes_the_frame_from_the_danger_zone_and_a_confirmation(rig):
    tree = parse_html(_settings(rig, "owner"))
    (zone,) = tree.select("section.frame-settings-remove")
    assert zone.select_one("h2").text() == "Remove this frame"
    assert zone.select_one("p").text() == "It will no longer be linked to your account."
    # The zone sits outside every card: no row, no group.
    assert not zone.select("li.row") and not zone.select("ul.group")
    button = zone.select_one("a.btn.btn--danger")
    assert button.text() == "Remove this frame"
    assert button.attrs["href"] == "#" + _remove_id(rig)
    assert "data-modal-open" in button.attrs
    dialog = tree.select_one("dialog#" + _remove_id(rig))
    assert dialog.select_one("form").attrs["action"].endswith(card.REMOVE_FRAME_ROUTE)
    assert dialog.select_one("a.modal__dismiss").attrs["href"] == _settings_path(rig)
    # Neither a co-manager nor the Access group offers it.
    assert not parse_html(_settings(rig, "co")).select(".frame-settings-remove")
    assert not _access_group(tree).select('a[href="#%s"]' % _remove_id(rig))


def test_the_access_query_changes_nothing_on_the_page_and_is_not_echoed(rig):
    plain = _settings(rig, "owner")
    other = _settings(rig, "owner", "?access=d_not_mine")
    assert not parse_html(other).select("dialog[open]")
    assert "d_not_mine" not in other
    assert [n.text() for n in _access_group(parse_html(other)).select("span.co-manager__email")] \
        == [n.text() for n in _access_group(parse_html(plain)).select("span.co-manager__email")]


def test_a_co_manager_never_gets_the_access_group_even_when_asking_for_it(rig):
    tree = parse_html(_settings(rig, "co", "?access=" + rig.seed.owned_id))
    assert _access_group(tree) is None
    assert not tree.select("dialog[open]")
    body = _settings(rig, "co", "?access=" + rig.seed.owned_id)
    assert "co-manager__email" not in body and fx.OWNER_EMAIL not in body
    assert INVITED_EMAIL not in body


def test_an_admin_sees_leave_on_a_co_managed_frame_and_rename_and_access_on_frames_they_manage(rig):
    admin_id = rig.db(lambda c: fleet_db.get_user_by_email(c, fx.ADMIN_EMAIL)["id"])
    rig.db(lambda c: fleet_db.add_co_manager(c, rig.seed.owned_id, admin_id, None))
    account = parse_html(_account(rig, "admin"))
    assert len(account.select("li.account-frame a.account-frame__action")) == 2
    assert not account.select("a[data-modal-open]")
    kitchen = parse_html(_settings(rig, "admin"))
    assert [a.attrs["href"].split("-")[1] for a in kitchen.select("a[data-modal-open]")] == [
        "rename", "remove", "remove", "leave"]
    assert _access_group(kitchen) is not None
    own = rig.seed.live_id
    status, _headers, body = http_request(
        rig.server.url(card.frame_settings_path(own)), cookie=rig.cookies["admin"])
    assert status == 200
    own_tree = parse_html(body.decode("utf-8"))
    assert [a.attrs["href"].split("-")[1] for a in own_tree.select("a[data-modal-open]")][0] \
        == "rename"
    assert _access_group(own_tree) is not None


def test_adding_from_the_settings_returns_to_them_with_a_toast_and_the_person_listed(rig):
    cookie = rig.cookies["owner"]
    status, headers, _body = rig.post(
        "owner", card.ADD_ROUTE, {"email": INVITED_EMAIL, "return_to": _settings_path(rig)})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (_settings_path(rig), card.FLASH_ADDED)
    status, _headers, body = http_request(rig.server.url(headers["Location"]), cookie=cookie)
    text = html.unescape(body.decode("utf-8"))
    tree = parse_html(text)
    assert "Co-manager added" in tree.select_one("div.toast-region--flash").text()
    assert INVITED_EMAIL in [n.text() for n in _access_group(tree).select("span.co-manager__email")]
    assert not tree.select("dialog[open]")


def test_removing_from_the_settings_returns_to_them_with_the_person_gone(rig):
    status, headers, _body = rig.post(
        "owner", card.REMOVE_ROUTE, {"user_id": str(rig.co_id), "return_to": _settings_path(rig)})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (_settings_path(rig), card.FLASH_REMOVED)
    status, _headers, body = http_request(
        rig.server.url(headers["Location"]), cookie=rig.cookies["owner"])
    tree = parse_html(html.unescape(body.decode("utf-8")))
    assert "Co-manager removed" in tree.select_one("div.toast-region--flash").text()
    assert [n.text() for n in _access_group(tree).select("span.co-manager__email")] == [
        fx.OWNER_EMAIL]


def test_a_refused_address_shows_its_error_toast_on_the_settings_page(rig):
    status, headers, _body = rig.post(
        "owner", card.ADD_ROUTE, {"email": "nobody-invited@example.test",
                                  "return_to": _settings_path(rig)})
    assert status == 303
    assert headers["Location"] == "%s?flash=%s" % (_settings_path(rig), card.FLASH_ADD_REFUSED)
    _status, _headers, body = http_request(
        rig.server.url(headers["Location"]), cookie=rig.cookies["owner"])
    assert "can't be added" in html.unescape(body.decode("utf-8"))


def test_a_return_to_another_frames_settings_page_is_ignored(rig):
    status, headers, _body = rig.post(
        "owner", card.ADD_ROUTE,
        {"email": INVITED_EMAIL, "return_to": card.frame_settings_path(rig.seed.live_id)})
    assert status == 303
    assert headers["Location"].startswith("/devices/%s/?flash=" % rig.seed.owned_id)


def test_an_admin_lists_only_the_frames_they_own_or_co_manage(rig):
    before = _frame_names(_account(rig, "admin"))
    assert "Kitchen" not in before
    assert len(before) == 1
    admin_id = rig.db(lambda c: fleet_db.get_user_by_email(c, fx.ADMIN_EMAIL)["id"])
    rig.db(lambda c: fleet_db.add_co_manager(c, rig.seed.owned_id, admin_id, None))
    after = _frame_names(_account(rig, "admin"))
    assert sorted(after) == sorted(before + ["Kitchen"])
    tree = parse_html(_account(rig, "admin"))
    assert "Shared by" in _row_of(tree, "Kitchen").text()


def test_a_user_with_no_frames_sees_the_unchanged_empty_state(rig):
    body = html.unescape(_account(rig, "stranger"))
    assert "Your frames will appear here" in body
    assert "Shared" not in body


def test_frames_stay_ordered_by_name(rig):
    other = rig.db(lambda c: fleet_db.add_device(
        c, "aa:bb:cc:00:00:09", fx.SECRET_HASH, hardware.LEGACY_KEY, rig.co_id,
        name="Attic window", state_path="auto"))
    assert other
    assert _frame_names(_account(rig, "co")) == ["Attic window", "Kitchen"]


def test_only_the_co_manager_flashes_render_a_toast_on_account(rig):
    body = html.unescape(_account(rig, "co", "?flash=" + card.FLASH_LEFT))
    toast = parse_html(body).select_one("div.toast-region--flash div.toast")
    assert toast.attrs["role"] == "status"
    assert "You left the frame" in toast.text()
    for key in (
            card.FLASH_ADDED, card.FLASH_REMOVED, card.FLASH_ADD_REFUSED,
            card.FLASH_FAILED, card.FLASH_LEAVE_NOOP):
        assert parse_html(_account(rig, "co", "?flash=" + key)).select("div.toast-region--flash")
    for key in ("unknown_key", "saved"):
        assert not parse_html(_account(rig, "co", "?flash=" + key)).select("div.toast-region--flash")


def test_the_leave_toast_is_french_for_a_french_request(rig):
    body = html.unescape(_account(rig, "co", "?flash=" + card.FLASH_LEFT, "fr"))
    assert "Vous avez quitté le cadre" in body
    assert "Partagé par" in body
    assert "Réglages du cadre" in body


def test_leaving_lands_on_account_with_the_toast_and_the_frame_gone(rig):
    status, headers, _body = rig.post("co", card.LEAVE_ROUTE, {})
    assert status == 303
    assert headers["Location"] == "/account?flash=" + card.FLASH_LEFT
    status, _headers, body = http_request(
        rig.server.url(headers["Location"]), cookie=rig.cookies["co"])
    text = html.unescape(body.decode("utf-8"))
    assert status == 200
    assert "You left the frame" in text
    assert "Kitchen" not in _frame_names(text)
