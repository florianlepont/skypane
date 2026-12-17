# SPDX-License-Identifier: AGPL-3.0-only
"""Home's tester feedback markup: the Feedback pill, the one-time invitation,
the one-field sheet and the thank-you.

The pill and the invitation's action open the sheet through the shared
dialog anchor (no navigation, works with scripts blocked). The invitation's
cross is a POST form with the anti-forgery token, so a link can never change
state. The sheet asks for free text only: no rating, no photo, no title.
Every value interpolated here is escaped; the typed text comes back into the
textarea escaped, never as markup and never in an address.
"""
from typing import NamedTuple, Optional

import companion.i18n as i18n
import companion.layout as layout
import companion.ui.modal as ui_modal
from companion.layout import escape_html

DIALOG_ID = "dlg-feedback"
THANKS_DIALOG_ID = "dlg-feedback-thanks"
FIELD_ID = "feedback-message"
COUNTER_ID = "feedback-counter"
MESSAGE_FIELD = "message"
# The flash the send redirect carries: Home shows the thank-you for it.
FLASH_SENT = "feedback_sent"
# Device-scoped routes; companion/tester_feedback.py registers them.
SEND_ROUTE = "/feedback"
DISMISS_ROUTE = "/feedback/dismiss"
# Literal, like home_page's paths: the disclosure page of what is attached.
FRAME_DATA_PATH = "/frame-data"
# Same limit as server/feedback.py's MAX_MESSAGE_CHARS (a test compares them).
MAX_CHARS = 1000
# The counter shows from this many characters typed.
COUNTER_FROM = 900
# The token the counter script replaces with the number left: "#" rather
# than "%d", since the French render scan treats a stray "%d" as a bug.
COUNTER_TOKEN = "#"

ERROR_EMPTY = "empty"
ERROR_TOO_LONG = "too_long"
ERROR_RATE_LIMITED = "rate_limited"
ERROR_FAILED = "failed"

PILL_TEXT = i18n.msg("home_feedback.pill", "Feedback")
PILL_LABEL = i18n.msg("home_feedback.pill_label", "Give feedback")
INVITE_TITLE = i18n.msg("home_feedback.invite_title", "How is your frame doing?")
INVITE_ACTION = i18n.msg("home_feedback.invite_action", "Give feedback")
INVITE_DISMISS = i18n.msg("home_feedback.invite_dismiss", "Dismiss")
SHEET_TITLE = i18n.msg("home_feedback.sheet_title", "Give feedback")
FIELD_LABEL = i18n.msg("home_feedback.field_label", "Your message")
PLACEHOLDER = i18n.msg(
    "home_feedback.placeholder", "What works, what doesn’t, what you would like")
ATTACHED = i18n.msg("home_feedback.attached", "Your frame's state is attached.")
ATTACHED_LINK = i18n.msg("home_feedback.attached_link", "See what is attached")
COUNTER = i18n.msg("home_feedback.counter", "# left")
SEND = i18n.msg("home_feedback.send", "Send message")
CLOSE = i18n.msg("home_feedback.close", "Close without sending")
THANKS_TITLE = i18n.msg("home_feedback.thanks_title", "Thank you")
THANKS_BODY = i18n.msg("home_feedback.thanks_body", "Your message is sent.")
THANKS_CLOSE = i18n.msg("home_feedback.thanks_close", "Close window")

ERRORS = {
    ERROR_EMPTY: i18n.msg("home_feedback.error_empty", "Write a message before sending."),
    ERROR_TOO_LONG: i18n.msg(
        "home_feedback.error_too_long", "Message too long (1000 characters at most)."),
    ERROR_RATE_LIMITED: i18n.msg(
        "home_feedback.error_rate_limited", "Too many messages sent. Try again later."),
    ERROR_FAILED: i18n.msg("home_feedback.error_failed", "Message not sent. Try again."),
}


class HomeFeedback(NamedTuple):
    """What Home shows of the feedback feature for this person and frame.
    `error` is a key of ERRORS (the sheet re-renders open with it and
    `text`); `sent` shows the thank-you."""
    show_pill: bool = False
    show_invitation: bool = False
    error: Optional[str] = None
    text: str = ""
    sent: bool = False


# A speech bubble with three dots on the sky patch of the password sheet
# (style.css "password-hero"); the thank-you swaps the dots for a check mark
# and a small spark. Decorative, so hidden from assistive technology.
_BUBBLE_PATH = (
    "M10 3.2c4.3 0 7.3 2.6 7.3 6s-3 6-7.3 6c-.9 0-1.8-.1-2.6-.4L3.6 16.6l1-3.3"
    "C3.4 12.2 2.7 10.8 2.7 9.2c0-3.4 3-6 7.3-6z")
_DOTS = (
    '<circle class="password-hero__hole" cx="6.9" cy="9.3" r="1"/>'
    '<circle class="password-hero__hole" cx="10" cy="9.3" r="1"/>'
    '<circle class="password-hero__hole" cx="13.1" cy="9.3" r="1"/>')
_CHECK = '<path class="feedback-hero__check" d="M7.2 9.4l2 2 3.8-4"/>'
_SPARK = (
    '<svg class="feedback-hero__spark" viewBox="0 0 12 12" width="12" height="12">'
    '<path d="M6 0l1.4 4.6L12 6l-4.6 1.4L6 12 4.6 7.4 0 6l4.6-1.4z"/></svg>')


def _hero_html(inner, extra=""):
    return (
        '<div class="password-hero feedback-hero" aria-hidden="true">'
        '<span class="password-hero__cloud"></span>'
        '<span class="password-hero__cloud password-hero__cloud--low"></span>'
        '<svg class="feedback-hero__bubble" viewBox="0 0 20 20" width="48" height="48">'
        '<path d="%s" fill="currentColor"/>%s</svg>%s</div>' % (_BUBBLE_PATH, inner, extra))


def feedback_pill_html():
    """The compact Feedback pill: the bubble and a short word, no chevron;
    it opens the sheet. Its accessible name is the full action."""
    return ui_modal.trigger_html(
        DIALOG_ID,
        '%s<span class="home-pill__text">%s</span>' % (
            layout.icon_html("icon-message", 20), escape_html(i18n.t(PILL_TEXT))),
        extra_class="home-pill home-pill--link home-pill--feedback",
        aria_label=i18n.t(PILL_LABEL))


def invitation_html(trigger_dialog_id, dismiss_action):
    """The one-time invitation: a docked information toast with the bubble
    in a round chip, one line of title, the action that opens the sheet
    under it and a 44px cross that POSTs the dismissal to `dismiss_action`."""
    action = ui_modal.trigger_html(
        trigger_dialog_id, escape_html(i18n.t(INVITE_ACTION)),
        extra_class="home-invite__action")
    dismiss = (
        '<form class="home-invite__dismiss-form" method="post" action="%s">%s'
        '<button type="submit" class="toast__dismiss home-invite__dismiss" aria-label="%s">'
        '%s</button></form>'
    ) % (escape_html(dismiss_action), layout.csrf_field(),
         escape_html(i18n.t(INVITE_DISMISS)), layout.icon_html("icon-close", 18))
    return layout.toast_html(
        i18n.t(INVITE_TITLE), tone=layout.TOAST_TONE_INFO, role="", docked=True,
        extra_html=action, action_html=dismiss, glyph="icon-message",
        extra_class="home-invite")


def _field_html(error, text):
    """The label row (with the counter the script fills), the textarea, its
    error and the caption that says the frame's state is attached."""
    attrs, error_html = "", ""
    if error in ERRORS:
        attrs = ' aria-invalid="true" aria-describedby="%s"' % escape_html(
            ui_modal.error_id(DIALOG_ID, MESSAGE_FIELD))
        error_html = ui_modal.field_error_html(DIALOG_ID, MESSAGE_FIELD, i18n.t(ERRORS[error]))
    return (
        '<div class="modal__field feedback-field">'
        '<div class="feedback-field__head"><label for="%(id)s">%(label)s</label>'
        '<span class="feedback-field__counter" id="%(counter)s" data-char-counter-text="%(left)s"'
        ' hidden></span></div>'
        '<textarea id="%(id)s" name="%(name)s" rows="5" maxlength="%(max)d" required'
        ' placeholder="%(placeholder)s" data-char-counter="%(counter)s"'
        ' data-char-counter-from="%(from)d" data-msg-missing="%(missing)s"%(attrs)s>'
        '%(text)s</textarea>%(error)s'
        '<p class="feedback-field__caption">%(attached)s <a href="%(data)s">%(link)s</a></p>'
        '</div>'
    ) % {
        "id": FIELD_ID, "label": escape_html(i18n.t(FIELD_LABEL)), "counter": COUNTER_ID,
        "left": escape_html(i18n.t(COUNTER)), "name": MESSAGE_FIELD, "max": MAX_CHARS,
        "placeholder": escape_html(i18n.t(PLACEHOLDER)), "from": COUNTER_FROM,
        "missing": escape_html(i18n.t(ERRORS[ERROR_EMPTY])), "attrs": attrs,
        "text": escape_html(text), "error": error_html,
        "attached": escape_html(i18n.t(ATTACHED)), "data": FRAME_DATA_PATH,
        "link": escape_html(i18n.t(ATTACHED_LINK)),
    }


def feedback_dialog_html(action, dismiss_href, error=None, text=""):
    """The feedback sheet posting to `action`; Close without sending goes to
    `dismiss_href`. With `error` it renders open on the field's error with
    `text` kept. A tap outside does not close it, so typed text is not lost."""
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(SHEET_TITLE), action, layout.csrf_field(),
        _field_html(error, text), i18n.t(SEND), i18n.t(CLOSE), dismiss_href,
        open_=error in ERRORS, focus_id=FIELD_ID, secondary_dismiss=True,
        variant="sheet", scrim_close=False,
        hero_html=_hero_html(_DOTS))


def thank_you_html(dismiss_href):
    """The thank-you shown once after a send; closing it puts `dismiss_href`
    (Home without the flash) in the address bar so a reload does not show
    it again."""
    return ui_modal.result_dialog_html(
        THANKS_DIALOG_ID, i18n.t(THANKS_TITLE),
        '<p class="text-body">%s</p>' % escape_html(i18n.t(THANKS_BODY)),
        i18n.t(THANKS_CLOSE), dismiss_href, once=True,
        hero_html=_hero_html(_CHECK, _SPARK))
