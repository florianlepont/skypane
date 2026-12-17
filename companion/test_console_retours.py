# SPDX-License-Identifier: AGPL-3.0-only
"""The Console's tester feedback pages: the list, one message, the Done,
Unread and Reopen state changes, and who may reach them.

Every test drives the real handlers against a provisioned fleet and reads
the served HTML and the stored rows.
"""
import json
import time

import pytest

from companion_app_server import (
    InProcessAppServer, http_request, session_cookie_for_state_dir, with_csrf)
from companion_markup import flash_toast, parse_html, toast_title_detail
from provisioned_fleet import (
    ADMIN_EMAIL, NAME_A1, NAME_B1, USER_A_EMAIL, USER_B_EMAIL, provision_fleet)
from server import feedback, fleet_db

_LANGS = ("en", "fr")
_WORDS = {
    "en": {"unread": "Unread", "read": "Read", "done": "Done", "title": "Feedback",
           "empty": "No feedback yet", "empty_hint": "Feedback sent from a frame's Home will arrive here.",
           "select": "Select a message", "select_hint": "Choose a message in the list to read it.",
           "empty_filter": "No feedback for this frame.", "all": "All frames",
           "toast": "Marked as done", "state": "Frame state when sent",
           "rows": ("Frame", "Sent by", "Battery", "Last contact", "Software version",
                    "Recent problems"),
           "battery": "42 %", "problems": "1 crash, 2 failed wakes in 24 h",
           "unavailable": "Feedback unavailable right now. Reload the page.",
           "more": "More actions", "unread_item": "Mark as unread",
           "reopen": "Reopen feedback", "open": "Open the frame", "done_button": "Mark as done"},
    "fr": {"unread": "Non lu", "read": "Lu", "done": "Traité", "title": "Retours",
           "empty": "Aucun retour pour l’instant",
           "empty_hint": "Les avis envoyés depuis l’accueil d’un cadre arriveront ici.",
           "select": "Sélectionnez un retour",
           "select_hint": "Choisissez un message dans la liste pour le lire.",
           "empty_filter": "Aucun retour pour ce cadre.", "all": "Tous les cadres",
           "toast": "Marqué comme traité", "state": "État du cadre à l’envoi",
           "rows": ("Cadre", "Envoyé par", "Batterie", "Dernier contact",
                    "Version du logiciel", "Problèmes récents"),
           "battery": "42\u00a0%", "problems": "1 plantage, 2 réveils échoués sur 24 h",
           "unavailable": "Retours indisponibles pour le moment. Rechargez la page.",
           "more": "Plus d’actions", "unread_item": "Marquer comme non lu",
           "reopen": "Rouvrir le retour", "open": "Voir le cadre",
           "done_button": "Marquer comme traité"},
}
_FORBIDDEN_ROWS = ("wi-fi", "wifi", "ssid", "bssid", "network", "réseau", "ip ",
                   "address", "adresse", "place", "lieu", "location", "position")
_STATE = json.dumps({
    "battery_percent": 42, "crashes_24h": 1, "failed_wakes_24h": 2,
    "firmware_version": "1.4.0", "last_checkin_at": int(time.time()) - 720,
    "update_failed": False, "ssid": "HomeNet", "ip": "10.0.0.7"}, sort_keys=True)


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.set_user_names(conn, self.fleet.a_id, "Alice", "Martin")
        finally:
            conn.close()
        self.cookies = {
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
            "user": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
        }

    def add(self, who="a", frame=None, message="The picture is lovely.", ago=60,
            status=feedback.UNREAD, state=_STATE, frame_name=None):
        user_id = self.fleet.a_id if who == "a" else self.fleet.b_id
        device = frame or (self.fleet.a1 if who == "a" else self.fleet.b1)
        name = frame_name if frame_name is not None else (
            NAME_A1 if device == self.fleet.a1 else NAME_B1)
        conn = fleet_db.connect(self.state_dir)
        try:
            with fleet_db.transaction(conn):
                cursor = conn.execute(
                    "INSERT INTO feedback (user_id, device_id, frame_name, message, state_json,"
                    " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (user_id, device, name, message, state, status, int(time.time()) - ago))
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def status_of(self, feedback_id):
        conn = fleet_db.connect(self.state_dir)
        try:
            return conn.execute(
                "SELECT status FROM feedback WHERE id = ?", (feedback_id,)).fetchone()[0]
        finally:
            conn.close()

    def request(self, path, who="admin", method="GET", lang=None, cookie_extra=""):
        headers = {"Accept-Language": lang} if lang else {}
        cookie = self.cookies[who] if who else None
        if cookie_extra:
            cookie = "%s; %s" % (cookie, cookie_extra)
        return http_request(self.server.url(path), method=method, cookie=cookie,
                            extra_headers=headers)

    def page(self, path, who="admin", lang=None, cookie_extra=""):
        status, _headers, body = self.request(path, who, lang=lang, cookie_extra=cookie_extra)
        assert status == 200, (path, status)
        return parse_html(body.decode("utf-8")), body.decode("utf-8")

    def post(self, path, who="admin", csrf=True):
        cookie = self.cookies[who]
        data = with_csrf(cookie, {}) if csrf else b""
        return http_request(
            self.server.url(path), method="POST", data=data, cookie=cookie,
            extra_headers={"Origin": self.server.base_url()})


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    yield built
    built.server.stop()


def _rows(doc):
    return doc.select(".retours-list > .retours-row")


def _caption(row):
    return " ".join(row.select_one(".row__detail").text().split())


@pytest.mark.parametrize("lang", _LANGS)
def test_the_list_is_newest_first_with_states_and_no_message(rig, lang):
    words = _WORDS[lang]
    oldest = rig.add(message="first secret words", ago=7200, status=feedback.DONE)
    rig.add(who="b", message="second secret words", ago=3600, status=feedback.READ)
    rig.add(message="third secret words", ago=60)
    doc, body = rig.page("/console/feedback", lang=lang)
    rows = _rows(doc)
    assert [r.select_one(".row__label").text() for r in rows] == [
        "Alice Martin", USER_B_EMAIL, "Alice Martin"]
    assert "secret words" not in body
    assert "retours-row--unread" in rows[0].attrs["class"]
    assert "retours-row--unread" not in rows[1].attrs["class"]
    assert _caption(rows[0]).startswith(words["unread"] + " · " + NAME_A1 + " · ")
    assert _caption(rows[1]).startswith(words["read"] + " · " + NAME_B1)
    assert _caption(rows[2]).startswith(words["done"] + " · " + NAME_A1)
    assert rows[0].select_one(".retours-dot--unread").attrs["aria-hidden"] == "true"
    assert rows[1].select_one(".dot--hollow") is not None
    assert rows[2].select_one(".dot--ok") is not None
    assert rows[2].select_one("a").attrs["href"] == "/console/feedback/%d" % oldest
    assert doc.select(".retours-day")
    assert doc.select_one("h1").text() == {"en": "Feedback", "fr": "Retours"}[lang]


@pytest.mark.parametrize("lang", _LANGS)
def test_the_frame_filter_narrows_the_list_and_ignores_a_bad_id(rig, lang):
    rig.add(who="a")
    rig.add(who="b")
    doc, _ = rig.page("/console/feedback", lang=lang)
    select = doc.select_one(".retours-filter select")
    assert select.attrs["name"] == "frame"
    values = [o.attrs["value"] for o in select.select("option")]
    assert set(values) == {"", rig.fleet.a1, rig.fleet.b1}
    assert doc.select_one(".retours-filter__chip").text().strip() == _WORDS[lang]["all"]
    doc, _ = rig.page("/console/feedback?frame=" + rig.fleet.b1, lang=lang)
    assert [r.select_one(".row__label").text() for r in _rows(doc)] == [USER_B_EMAIL]
    assert doc.select_one(".retours-filter__chip").text().strip() == NAME_B1
    doc, _ = rig.page("/console/feedback?frame=..%2Fetc", lang=lang)
    assert len(_rows(doc)) == 2


def test_no_filter_with_one_frame(rig):
    rig.add()
    rig.add(ago=120)
    doc, _ = rig.page("/console/feedback")
    assert doc.select(".retours-filter") == []


def _placeholder(node):
    """The (icon, heading tag, title, hint) of a halo placeholder."""
    title = node.select_one(".fleet-empty__title")
    return (node.select_one(".fleet-empty__halo use").attrs["href"], title.tag,
            title.text(), node.select_one(".fleet-empty__hint").text())


@pytest.mark.parametrize("lang", _LANGS)
def test_the_list_page_is_a_fleet_split_with_the_menu_on_the_list_head(rig, lang):
    words = _WORDS[lang]
    rig.add(who="a")
    rig.add(who="b")
    doc, _ = rig.page("/console/feedback", lang=lang)
    split = doc.select("div.fleet-split.retours-split")
    assert len(split) == 1 and split[0].attrs["data-fleet-mode"] == "list"
    title = doc.select_one(".fleet-split__list .fleet-list__head .fleet-list__title")
    assert title.select_one("h1.fleet-list__heading--narrow").text() == words["title"]
    assert title.select_one("h2.fleet-list__heading--wide").text() == words["title"]
    menu = title.select_one(".fleet-list__actions details.export-menu")
    assert [a.attrs["href"] for a in menu.select("a")] == ["/console/export/feedback.csv"]
    assert len(doc.select("details.export-menu")) == 1
    assert doc.select(".page-header details.export-menu") == []
    body = doc.select_one(".fleet-split__list .fleet-list__body")
    assert body.select_one(".retours-filter") is not None
    assert len(body.select("ul.retours-list > li.retours-day")) >= 1
    assert len(body.select("ul.retours-list > .retours-row")) == 2
    pane = doc.select_one(".fleet-split__main .fleet-empty")
    assert _placeholder(pane) == ("#icon-message", "h1", words["select"], words["select_hint"])


@pytest.mark.parametrize("lang", _LANGS)
def test_a_message_page_keeps_the_split_on_frame_page_classes(rig, lang):
    words = _WORDS[lang]
    rig.add(who="b")
    feedback_id = rig.add(who="a", ago=30)
    doc, _ = rig.page("/console/feedback/%d" % feedback_id, lang=lang)
    split = doc.select_one("div.fleet-split.retours-split")
    assert split.attrs["data-fleet-mode"] == "message"
    title = doc.select_one(".fleet-split__list .fleet-list__title")
    assert [h.tag for h in title.select(".fleet-list__heading")] == ["h2"]
    assert title.select_one("h2").text() == words["title"]
    assert title.select_one(".fleet-list__actions details.export-menu") is not None
    current = doc.select_one(".fleet-split__list .retours-row--current a")
    assert current.attrs["aria-current"] == "page"
    assert current.attrs["href"] == "/console/feedback/%d" % feedback_id
    main = doc.select_one(".fleet-split__main")
    assert main.select_one(".retours-back").attrs["href"] == "/console/feedback"
    head = main.select_one("header.fleet-head")
    h1 = head.select_one(".fleet-head__text h1")
    assert {"fleet-head__title", "retours-head__title"} <= set(h1.attrs["class"].split())
    assert "page-header__title" not in h1.attrs["class"]
    blocks = main.select_one("div.fleet-blocks.retours-blocks")
    assert [s.attrs["aria-labelledby"] for s in blocks.select("section.retours-section")] == [
        "retours-message-heading", "retours-state-heading"]
    assert main.select(".fleet-empty") == []


@pytest.mark.parametrize("lang", _LANGS)
def test_the_empty_states(rig, lang):
    words = _WORDS[lang]
    doc, _ = rig.page("/console/feedback", lang=lang)
    assert doc.select("details.export-menu") == []
    assert doc.select_one(".fleet-list__title h1").text() == words["title"]
    inline = doc.select_one(".fleet-split__list .fleet-list__body .retours-empty--inline")
    assert _placeholder(inline) == ("#icon-message", "h2", words["empty"], words["empty_hint"])
    pane = doc.select_one(".fleet-split__main .fleet-empty")
    assert _placeholder(pane) == ("#icon-message", "h1", words["empty"], words["empty_hint"])
    assert doc.select(".retours-caption") == []
    assert _rows(doc) == []
    rig.add()
    doc, _ = rig.page("/console/feedback?frame=" + rig.fleet.b1, lang=lang)
    caption = doc.select_one(".retours-caption")
    assert words["empty_filter"] in caption.text()
    link = caption.select_one("a")
    assert link.text() == words["all"] and link.attrs["href"] == "/console/feedback"


def test_fifty_per_page_and_a_page_past_the_end_is_the_last(rig):
    for index in range(51):
        rig.add(ago=60 + index)
    doc, _ = rig.page("/console/feedback")
    assert len(_rows(doc)) == 50
    older = doc.select_one('.retours-pager a[rel="next"]')
    assert older.attrs["href"] == "/console/feedback?page=2"
    doc, _ = rig.page("/console/feedback?page=99")
    assert len(_rows(doc)) == 1
    assert doc.select_one('.retours-pager a[rel="prev"]') is not None


@pytest.mark.parametrize("lang", _LANGS)
def test_opening_a_message_marks_it_read_and_shows_its_frame_state(rig, lang):
    words = _WORDS[lang]
    feedback_id = rig.add(message="<script>alert(1)</script>\nline two")
    status, _h, _b = rig.request("/console/feedback/%d" % feedback_id, method="HEAD")
    assert status == 200
    assert rig.status_of(feedback_id) == feedback.UNREAD
    doc, body = rig.page("/console/feedback/%d" % feedback_id, lang=lang)
    assert rig.status_of(feedback_id) == feedback.READ
    main = doc.select_one(".retours-split__main")
    assert main.select_one("h1").text() == "Alice Martin"
    assert " ".join(main.select_one(".retours-head__caption").text().split()).startswith(
        words["read"] + " · " + NAME_A1 + " · ")
    assert "<script>alert(1)</script>" not in body
    assert main.select_one(".retours-message").text() == "<script>alert(1)</script> line two"
    assert "&lt;script&gt;alert(1)&lt;/script&gt;\nline two</div>" in body
    assert main.select_one(".retours-facts .section-label").text() == words["state"]
    labels = [r.select_one(".row__label").text() for r in main.select(".retours-facts .row")]
    assert tuple(labels) == words["rows"]
    values = [" ".join(r.select_one(".row__value").text().split())
              for r in main.select(".retours-facts .row")]
    assert values[0] == NAME_A1
    sender = main.select(".retours-facts .row")[1]
    assert sender.select_one(".retours-name").text() == "Alice Martin"
    assert sender.select_one(".retours-email").text() == USER_A_EMAIL
    assert values[2] == words["battery"].replace("\u00a0", " ")
    assert values[4] == "1.4.0" and values[5] == words["problems"]
    assert main.select(".retours-facts .row a")[0].attrs["href"] == "/fleet?frame=" + rig.fleet.a1
    for label in labels:
        assert not any(word in label.lower() for word in _FORBIDDEN_ROWS)
    assert "HomeNet" not in body and "10.0.0.7" not in body


def test_unknown_rows_are_hidden(rig):
    feedback_id = rig.add(state=json.dumps({"crashes_24h": 0, "failed_wakes_24h": 0}))
    doc, _ = rig.page("/console/feedback/%d" % feedback_id)
    rows = doc.select(".retours-facts .row")
    assert [r.select_one(".row__label").text() for r in rows] == [
        "Frame", "Sent by", "Recent problems"]
    assert rows[2].select_one(".row__value").text() == "None"


@pytest.mark.parametrize("lang", _LANGS)
def test_done_unread_and_reopen(rig, lang):
    words = _WORDS[lang]
    feedback_id = rig.add()
    rig.page("/console/feedback/%d" % feedback_id)
    status, headers, _b = rig.post("/console/feedback/%d/done" % feedback_id)
    assert status == 303 and headers["Location"] == "/console/feedback/%d" % feedback_id
    assert rig.status_of(feedback_id) == feedback.DONE
    flash = headers["Set-Cookie"].split(";", 1)[0]
    doc, body = rig.page(headers["Location"], lang=lang, cookie_extra=flash)
    assert toast_title_detail(flash_toast(body))[0] == words["toast"]
    caption = " ".join(doc.select_one(".retours-head__caption").text().split())
    assert caption.startswith(words["done"])
    assert doc.select(".retours-done") == []
    menu = doc.select_one(".retours-menu")
    assert menu.select_one("summary").attrs["aria-label"] == words["more"]
    assert [i.text().strip() for i in menu.select(".row-menu__item")] == [
        words["unread_item"], words["reopen"], words["open"]]
    status, _h, _b = rig.post("/console/feedback/%d/reopen" % feedback_id)
    assert status == 303 and rig.status_of(feedback_id) == feedback.READ
    doc, _ = rig.page("/console/feedback/%d" % feedback_id, lang=lang)
    assert doc.select_one(".retours-done button").text().strip() == words["done_button"]
    status, headers, _b = rig.post("/console/feedback/%d/unread" % feedback_id)
    assert status == 303 and rig.status_of(feedback_id) == feedback.UNREAD
    assert headers["Location"] == "/console/feedback"
    doc, _ = rig.page("/console/feedback", lang=lang)
    assert _caption(_rows(doc)[0]).startswith(words["unread"])


def test_a_state_change_needs_the_token(rig):
    feedback_id = rig.add()
    status, _h, _b = rig.post("/console/feedback/%d/done" % feedback_id, csrf=False)
    assert status in (400, 403)
    assert rig.status_of(feedback_id) == feedback.UNREAD


@pytest.mark.parametrize("path", [
    "/console/feedback/999", "/console/feedback/abc", "/console/feedback/0",
    "/console/feedback/1/2"])
def test_a_wrong_id_is_the_console_404(rig, path):
    rig.add()
    status, _h, _b = rig.request(path)
    assert status == 404


def test_a_state_change_on_an_unknown_id_is_404(rig):
    status, _h, _b = rig.post("/console/feedback/999/done")
    assert status == 404


def test_the_menu_has_no_frame_item_once_the_frame_is_gone(rig):
    feedback_id = rig.add(frame="d_0000abcd", frame_name="Gone frame")
    doc, _ = rig.page("/console/feedback/%d" % feedback_id)
    items = [i.text().strip() for i in doc.select(".retours-menu .row-menu__item")]
    assert items == ["Mark as unread"]
    assert doc.select(".retours-facts .row")[0].select("a") == []


@pytest.mark.parametrize("path,method", [
    ("/console/feedback", "GET"), ("/console/feedback/1", "GET"),
    ("/console/feedback/1/done", "POST"), ("/console/feedback/1/unread", "POST"),
    ("/console/feedback/1/reopen", "POST")])
def test_a_plain_user_gets_the_unknown_path_404_and_anonymous_signs_in(rig, path, method):
    feedback_id = rig.add()
    assert feedback_id == 1
    if method == "POST":
        status, _h, _b = rig.post(path, who="user")
    else:
        status, _h, _b = rig.request(path, who="user")
    assert status == 404
    assert rig.status_of(1) == feedback.UNREAD
    status, headers, _b = rig.request(path, who=None, method=method)
    assert status == 303 and headers["Location"].startswith("/login")


def test_a_storage_failure_says_so(rig, monkeypatch):
    def broken(*_args, **_kwargs):
        raise fleet_db.sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(feedback, "list_page", broken)
    doc, _ = rig.page("/console/feedback")
    assert doc.select_one(".retours-caption").text() == _WORDS["en"]["unavailable"]
    assert doc.select("details.export-menu") == []


# ---- navigation -------------------------------------------------------------

def _feedback_link(doc):
    links = [a for a in doc.select(".sidebar-nav a.sidebar-link")
             if a.attrs.get("href") == "/console/feedback"]
    assert len(links) == 1
    return links[0]


def _more_cell(doc):
    return doc.select_one(".tab-bar .tab-bar__more > summary")


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("path", ["/fleet", "/users", "/audit", "/console/feedback"])
def test_every_console_sidebar_counts_the_unread_feedback(rig, lang, path):
    for ago in (60, 120, 180):
        rig.add(ago=ago)
    rig.add(ago=240, status=feedback.READ)
    doc, _ = rig.page(path, lang=lang)
    link = _feedback_link(doc)
    assert link.select_one("use").attrs["href"] == "#icon-message"
    assert link.text().startswith({"en": "Feedback", "fr": "Retours"}[lang])
    count = link.select_one(".sidebar-link__count")
    assert count.text() == "3" and count.attrs["aria-hidden"] == "true"
    hidden = link.select_one(".visually-hidden").text()
    assert hidden == {"en": ", 3 unread", "fr": ", 3 non lus"}[lang]
    names = [a.attrs["href"] for a in doc.select(".sidebar-nav .nav-group--console a")]
    assert names.index("/console/feedback") == names.index("/users") + 1
    more = _more_cell(doc)
    assert "nav-notification--unread" in more.select_one(".dot").attrs["class"]
    assert more.select_one(".dot").attrs["aria-hidden"] == "true"
    assert more.select_one(".visually-hidden").text() == hidden
    row = [a for a in doc.select(".tab-bar__more-panel a") if a.attrs.get("href") == "/console/feedback"]
    assert len(row) == 1
    assert row[0].select_one(".tab-bar__count").text() == "3"
    assert row[0].select_one(".tab-bar__account-chevron") is not None


def test_no_count_without_unread_feedback(rig):
    rig.add(status=feedback.DONE)
    doc, _ = rig.page("/fleet")
    link = _feedback_link(doc)
    assert link.select(".sidebar-link__count") == [] and link.select(".visually-hidden") == []
    assert _more_cell(doc).select(".nav-notification--unread") == []


def test_the_phone_bar_keeps_its_five_cells(rig):
    rig.add()
    doc, _ = rig.page("/console/feedback")
    cells = doc.select(".tab-bar > a.tab-bar__link")
    assert [a.attrs["href"] for a in cells][:2] == ["/fleet", "/users"]
    assert len(cells) + len(doc.select(".tab-bar > details")) == 5


def test_a_message_page_marks_feedback_current(rig):
    feedback_id = rig.add()
    doc, _ = rig.page("/console/feedback/%d" % feedback_id)
    link = _feedback_link(doc)
    assert link.attrs.get("aria-current") == "page"
    assert link.select(".sidebar-link__count") == []


def test_a_personal_page_never_counts(rig, monkeypatch):
    from companion.console import retours
    rig.add()
    calls = []
    monkeypatch.setattr(retours, "unread_count", lambda state_dir: calls.append(state_dir) or 9)
    status, _h, body = rig.request("/devices/%s/" % rig.fleet.a1, who="user")
    assert status == 200 and calls == []
    assert b"sidebar-link__count" not in body
    rig.page("/fleet")
    assert calls
