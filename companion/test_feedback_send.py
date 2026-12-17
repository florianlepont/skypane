# SPDX-License-Identifier: AGPL-3.0-only
"""Tester feedback from Home: the pill, the invitation, the sheet, the
thank-you, and the send and dismiss routes.

The markup tests render the Home builders in English and French; the HTTP
tests drive the real handlers against a provisioned fleet and read the
served Home page and the stored rows.
"""
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import pytest

import health_seed
from companion import prefs
from companion.pages import home_feedback, home_pills
from companion_app_server import (
    InProcessAppServer, http_request, session_cookie_for_state_dir, with_csrf)
from companion_markup import parse_html
from provisioned_fleet import (
    ADMIN_EMAIL, FRAMELESS_EMAIL, NAME_A1, USER_A_EMAIL, USER_B_EMAIL, device_dir,
    provision_fleet)
from server import feedback, fleet_db

_LANGS = ("en", "fr")
_PILL = {"en": ("Feedback", "Give feedback"), "fr": ("Avis", "Donner mon avis")}


@pytest.fixture(params=_LANGS)
def lang(request):
    prefs.set_request_prefs(lang=request.param)
    yield request.param
    prefs.set_request_prefs(lang="en")


def test_markup_limit_matches_the_store():
    assert home_feedback.MAX_CHARS == feedback.MAX_MESSAGE_CHARS


def test_markup_pill_opens_the_sheet_with_a_short_word_and_no_chevron(lang):
    pill = parse_html(home_feedback.feedback_pill_html()).select_one("a")
    assert pill.attrs["class"].split() == [
        "home-pill", "home-pill--link", "home-pill--feedback"]
    assert pill.attrs["href"] == "#" + home_feedback.DIALOG_ID
    assert "data-modal-open" in pill.attrs
    word, label = _PILL[lang]
    assert pill.text().strip() == word
    assert pill.attrs["aria-label"] == label
    assert pill.select_one("use").attrs["href"] == "#icon-message"
    assert pill.select(".home-pill__chevron") == []


def _pill_texts(html):
    return [node.attrs.get("class", "") for node in parse_html(html).select(
        ".home-pills__row > *")]


def test_markup_pill_sits_after_place_and_before_battery(lang):
    cfg = {}
    battery = '<span class="home-pill home-pill--battery">B</span>'
    plain = home_pills.pills_html(cfg, None, "/detection", battery, settings_href="/fs")
    with_pill = home_pills.pills_html(
        cfg, None, "/detection", battery, settings_href="/fs",
        feedback_html=home_feedback.feedback_pill_html())
    assert home_pills.pills_html(
        cfg, None, "/detection", battery, settings_href="/fs", feedback_html="") == plain
    classes = _pill_texts(with_pill)
    order = [next(name for name in ("settings", "switch", "quiet", "place", "feedback", "battery")
                  if "home-pill--" + name in css) for css in classes]
    assert order == ["settings", "switch", "quiet", "place", "feedback", "battery"]


def test_markup_invitation_has_chip_action_and_a_posted_dismissal(lang):
    html = home_feedback.invitation_html(
        home_feedback.DIALOG_ID, "/devices/d_0000beef/feedback/dismiss")
    root = parse_html(html)
    toast = root.select_one(".home-invite")
    assert "toast--docked" in toast.attrs["class"] and "toast--info" in toast.attrs["class"]
    assert toast.select_one(".toast__icon use").attrs["href"] == "#icon-message"
    title = {"en": "How is your frame doing?", "fr": "Un avis sur votre cadre\u00a0?"}[lang]
    assert title in html
    assert toast.select_one(".toast__title").text() == title.replace("\u00a0", " ")
    action = toast.select_one(".home-invite__action")
    assert action.attrs["href"] == "#" + home_feedback.DIALOG_ID
    assert action.text() == _PILL[lang][1]
    form = toast.select_one("form")
    assert form.attrs["method"] == "post"
    assert form.attrs["action"] == "/devices/d_0000beef/feedback/dismiss"
    button = form.select_one("button")
    assert button.attrs["type"] == "submit"
    assert button.attrs["aria-label"] == {"en": "Dismiss", "fr": "Ignorer"}[lang]


def test_markup_sheet_has_one_field_caption_and_two_actions(lang):
    root = parse_html(home_feedback.feedback_dialog_html("/devices/d_0000beef/feedback", "/"))
    dialog = root.select_one("dialog")
    assert dialog.attrs["id"] == home_feedback.DIALOG_ID
    assert "modal--roomy" in dialog.attrs["class"]
    assert "open" not in dialog.attrs
    assert "data-scrim-close" not in dialog.attrs
    assert dialog.select_one(".modal__head--hero .feedback-hero") is not None
    fields = [node for node in dialog.select("input") + dialog.select("textarea")
              + dialog.select("select") if node.attrs.get("type") != "hidden"]
    assert [node.tag for node in fields] == ["textarea"]
    area = fields[0]
    assert area.attrs["name"] == "message"
    assert area.attrs["maxlength"] == "1000"
    assert area.attrs["rows"] == "5"
    assert "required" in area.attrs
    assert "aria-invalid" not in area.attrs
    label = dialog.select_one("label")
    assert label.attrs["for"] == area.attrs["id"]
    words = {
        "en": ("Give feedback", "Your message", "Send message", "Close without sending",
               "Your frame's state is attached.", "See what is attached"),
        "fr": ("Donner mon avis", "Votre message", "Envoyer le message", "Fermer sans envoyer",
               "L’état de votre cadre est joint.", "Voir ce qui est joint")}[lang]
    assert dialog.select_one(".modal__title").text() == words[0]
    assert label.text() == words[1]
    assert dialog.select_one("button").text() == words[2]
    assert dialog.select_one(".modal__dismiss").text() == words[3]
    caption = dialog.select_one(".feedback-field__caption")
    assert words[4] in caption.text()
    link = caption.select_one("a")
    assert link.attrs["href"] == "/frame-data" and link.text() == words[5]
    assert dialog.select(".field-error") == []


def test_markup_refused_sheet_opens_with_the_error_and_the_escaped_text(lang):
    root = parse_html(home_feedback.feedback_dialog_html(
        "/f", "/", error=home_feedback.ERROR_TOO_LONG, text="<b>bold</b> & more"))
    dialog = root.select_one("dialog")
    assert "open" in dialog.attrs
    area = dialog.select_one("textarea")
    error = dialog.select_one(".field-error")
    assert area.attrs["aria-invalid"] == "true"
    assert area.attrs["aria-describedby"] == error.attrs["id"]
    assert area.text() == "<b>bold</b> & more"
    assert dialog.select("b") == []
    assert error.text() == {
        "en": "Message too long (1000 characters at most).",
        "fr": "Message trop long (1000 caractères au plus)."}[lang]


def test_markup_thank_you_is_a_one_time_result(lang):
    root = parse_html(home_feedback.thank_you_html("/devices/d_0000beef/"))
    dialog = root.select_one("dialog")
    assert "open" in dialog.attrs and "data-modal-once" in dialog.attrs
    assert dialog.attrs["data-modal-return"] == "/devices/d_0000beef/"
    texts = {"en": ("Thank you", "Your message is sent.", "Close window"),
             "fr": ("Merci", "Votre message est envoyé.", "Fermer la fenêtre")}[lang]
    assert dialog.select_one(".modal__title").text() == texts[0]
    assert dialog.select_one(".modal__body").text() == texts[1]
    assert dialog.select_one(".modal__done").text() == texts[2]
    assert dialog.select_one(".feedback-hero__check") is not None


# --- the served Home page and the two routes ---------------------------------

_HOME_PILL = ".home-pill--feedback"
_INVITE = ".home-invite"
_ERRORS = {
    "empty": {"en": "Write a message before sending.",
              "fr": "Écrivez un message avant d’envoyer."},
    "too_long": {"en": "Message too long (1000 characters at most).",
                 "fr": "Message trop long (1000 caractères au plus)."},
    "rate": {"en": "Too many messages sent. Try again later.",
             "fr": "Trop de messages envoyés. Réessayez plus tard."},
    "failed": {"en": "Message not sent. Try again.", "fr": "Message non envoyé. Réessayez."},
}


def _ago(**delta):
    return datetime.now(timezone.utc) - timedelta(**delta)


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.add_co_manager(conn, self.fleet.a1, self.fleet.b_id, self.fleet.a_id)
        finally:
            conn.close()
        self.cookies = {
            "owner": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
            "co": session_cookie_for_state_dir(self.state_dir, USER_B_EMAIL, "user"),
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
            "other": session_cookie_for_state_dir(self.state_dir, FRAMELESS_EMAIL, "user"),
        }

    def set_up_days_ago(self, days, frame=None):
        """A frame whose first check-in was `days` ago and that checked in a
        minute ago, so no trouble notice shows."""
        health_seed.seed_rows(device_dir(self.state_dir, frame or self.fleet.a1), [
            {"ts": _ago(days=days)}, {"ts": _ago(minutes=1)}])

    def home_path(self, frame=None):
        return "/devices/%s/" % (frame or self.fleet.a1)

    def get(self, who, path=None, lang=None):
        extra = {"Accept-Language": lang} if lang else None
        status, _headers, body = http_request(
            self.server.url(path or self.home_path()), cookie=self.cookies[who],
            extra_headers=extra)
        assert status == 200
        return parse_html(body.decode("utf-8"))

    def post(self, who, route, form=None, csrf=True, lang=None, frame=None):
        cookie = self.cookies[who]
        data = with_csrf(cookie, form) if csrf else urlencode(form or {}).encode()
        headers = {"Origin": self.server.base_url()}
        if lang:
            headers["Accept-Language"] = lang
        status, headers_out, body = http_request(
            self.server.url("/devices/%s%s" % (frame or self.fleet.a1, route)),
            method="POST", data=data, cookie=cookie, extra_headers=headers)
        return status, headers_out, body.decode("utf-8")

    def send(self, who="owner", message="The picture is lovely.", **kwargs):
        return self.post(who, "/feedback", {"message": message}, **kwargs)

    def rows(self):
        conn = fleet_db.connect(self.state_dir)
        try:
            return [dict(row) for row in conn.execute(
                "SELECT user_id, device_id, frame_name, message, status FROM feedback"
                " ORDER BY id")]
        finally:
            conn.close()

    def stop(self):
        self.server.stop()


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    yield built
    built.stop()


def test_owner_sends_and_sees_the_thank_you_once(rig):
    status, headers, _body = rig.send()
    assert status == 303
    location = headers["Location"]
    assert location == rig.home_path() + "?flash=" + home_feedback.FLASH_SENT
    assert rig.rows() == [{
        "user_id": rig.fleet.a_id, "device_id": rig.fleet.a1, "frame_name": NAME_A1,
        "message": "The picture is lovely.", "status": feedback.UNREAD}]
    shown = rig.get("owner", location)
    thanks = shown.select_one("#" + home_feedback.THANKS_DIALOG_ID)
    assert thanks is not None and "data-modal-once" in thanks.attrs
    assert shown.select(".toast-region--flash") == []
    assert rig.get("owner").select("#" + home_feedback.THANKS_DIALOG_ID) == []
    assert rig.get("owner").select(_HOME_PILL)


def test_a_co_manager_may_send(rig):
    status, _headers, _body = rig.send("co")
    assert status == 303
    assert [row["user_id"] for row in rig.rows()] == [rig.fleet.b_id]
    assert rig.get("co").select(_HOME_PILL)


def test_an_administrator_on_another_households_frame_gets_nothing(rig):
    rig.set_up_days_ago(8)
    home = rig.get("admin")
    assert home.select(_HOME_PILL) == [] and home.select(_INVITE) == []
    assert home.select("#" + home_feedback.DIALOG_ID) == []
    for route in ("/feedback", "/feedback/dismiss"):
        status, _headers, _body = rig.post("admin", route, {"message": "Hello"})
        assert status == 404
    assert rig.rows() == []


def test_a_stranger_is_refused_and_nothing_is_stored(rig):
    status, _headers, _body = rig.send("other")
    assert status == 404
    assert rig.rows() == []


def test_a_post_without_the_token_is_refused(rig):
    status, _headers, _body = rig.send(csrf=False)
    assert status in (400, 403)
    assert rig.rows() == []


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("message,key", [("", "empty"), ("   \n ", "empty"),
                                         ("x" * 1001, "too_long")])
def test_a_refused_message_reopens_the_sheet_with_its_text(rig, lang, message, key):
    status, headers, body = rig.send(message=message, lang=lang)
    assert status == 400
    assert "Location" not in headers
    dialog = parse_html(body).select_one("#" + home_feedback.DIALOG_ID)
    assert "open" in dialog.attrs
    assert dialog.select_one(".field-error").text() == _ERRORS[key][lang]
    assert dialog.select_one("textarea").text() == message.strip()
    assert rig.rows() == []


@pytest.mark.parametrize("lang", _LANGS)
def test_the_sixth_message_in_a_day_is_refused(rig, lang):
    conn = fleet_db.connect(rig.state_dir)
    try:
        for index in range(feedback.PER_DAY):
            feedback.add(conn, rig.fleet.a_id, rig.fleet.a1, NAME_A1, "note %d" % index,
                         "{}", int(time.time()) - 60)
    finally:
        conn.close()
    status, _headers, body = rig.send(message="One more", lang=lang)
    assert status == 429
    dialog = parse_html(body).select_one("#" + home_feedback.DIALOG_ID)
    assert dialog.select_one(".field-error").text() == _ERRORS["rate"][lang]
    assert dialog.select_one("textarea").text() == "One more"
    assert len(rig.rows()) == feedback.PER_DAY


@pytest.mark.parametrize("lang", _LANGS)
def test_a_storage_failure_keeps_the_text(rig, monkeypatch, lang):
    def broken(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(feedback, "add", broken)
    status, _headers, body = rig.send(message="Kept text", lang=lang)
    assert status == 503
    dialog = parse_html(body).select_one("#" + home_feedback.DIALOG_ID)
    assert dialog.select_one(".field-error").text() == _ERRORS["failed"][lang]
    assert dialog.select_one("textarea").text() == "Kept text"


def test_french_thank_you(rig):
    _status, headers, _body = rig.send(lang="fr")
    shown = rig.get("owner", headers["Location"], lang="fr")
    thanks = shown.select_one("#" + home_feedback.THANKS_DIALOG_ID)
    assert thanks.select_one(".modal__title").text() == "Merci"
    assert shown.select_one(_HOME_PILL).text().strip() == "Avis"


def test_the_invitation_shows_from_seven_days_after_the_first_check_in(rig):
    rig.set_up_days_ago(8)
    home = rig.get("owner")
    invite = home.select_one(_INVITE)
    assert invite is not None
    assert invite.select_one("form").attrs["action"] == rig.home_path() + "feedback/dismiss"
    assert rig.get("co").select(_INVITE)


def test_no_invitation_before_seven_days(rig):
    rig.set_up_days_ago(6.99)
    home = rig.get("owner")
    assert home.select(_INVITE) == []
    assert home.select(_HOME_PILL)


def test_no_invitation_for_a_frame_that_never_checked_in(rig):
    home = rig.get("owner")
    assert home.select(_INVITE) == []
    assert home.select(_HOME_PILL)


def test_a_trouble_notice_takes_the_invitations_place(rig):
    health_seed.seed_rows(device_dir(rig.state_dir, rig.fleet.a1), [{"ts": _ago(days=9)}])
    home = rig.get("owner")
    assert home.select(".home-notice")
    assert home.select(_INVITE) == []


def test_dismissing_ends_the_invitation_for_that_person_only(rig):
    rig.set_up_days_ago(8)
    for _ in range(2):
        status, headers, _body = rig.post("owner", "/feedback/dismiss")
        assert status == 303 and headers["Location"] == rig.home_path()
    assert rig.get("owner").select(_INVITE) == []
    assert rig.get("owner").select(_HOME_PILL)
    assert rig.get("co").select(_INVITE)


def test_sending_ends_the_invitation_and_keeps_the_pill(rig):
    rig.set_up_days_ago(8)
    rig.send()
    home = rig.get("owner")
    assert home.select(_INVITE) == []
    assert home.select(_HOME_PILL)


def test_a_dismissal_without_the_token_changes_nothing(rig):
    rig.set_up_days_ago(8)
    status, _headers, _body = rig.post("owner", "/feedback/dismiss", csrf=False)
    assert status in (400, 403)
    assert rig.get("owner").select(_INVITE)
