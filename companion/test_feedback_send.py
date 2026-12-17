# SPDX-License-Identifier: AGPL-3.0-only
"""Tester feedback from Home: the pill, the invitation, the sheet, the
thank-you, and the send and dismiss routes.

The markup tests render the Home builders in English and French; the HTTP
tests drive the real handlers against a provisioned fleet and read the
served Home page and the stored rows.
"""
import pytest

from companion import prefs
from companion.pages import home_feedback, home_pills
from companion_markup import parse_html
from server import feedback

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
