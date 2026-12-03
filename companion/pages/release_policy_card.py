# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator's release policy on the fleet Versions page: the rollout
card, the promote form, the release policy rows with their actions, the paused
releases and the confirmation pages of the actions that ask first.

Pure markup over plain values. A page reads what the registry and the
per-frame update facts already say (`firmware_frames.type_rows_for` rows,
`update_view` policy and releases); it never holds a device address or a
token, and every action is a plain form that works with scripts blocked. The
owner note is the release's own first note: shown read-only, never typed.
"""
import re

from companion import i18n
from companion.pages import update_page
from companion.ui import components as ui_components, modal as ui_modal
from companion.ui.base import escape_html, escaped_message, icon_html
from server.firmware import versions

PAGE_ROUTE = "/console/versions"
RECOMMEND_ROUTE = "/update/recommend"
CLEAR_ROUTE = "/update/recommend/clear"
PAUSE_ROUTE = "/update/pause"
RESUME_ROUTE = "/update/resume"
CRITICAL_ROUTE = "/update/critical"

TYPE_FIELD = update_page.TYPE_FORM_FIELD
VERSION_FIELD = "version"
CONFIRM_FIELD = "confirm"
CRITICAL_FIELD = "critical"
CRITICAL_ON = "on"
CRITICAL_OFF = "off"

# The longest owner note shown or stored.
MAX_NOTE_CHARS = 300
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")

PAGE_TITLE = update_page.HISTORY_HEADING_TEXT
_FLEET_LABEL = i18n.msg("nav.fleet", "Fleet")
FLEET_ROUTE = "/fleet"

_NO_RELEASES_HEADING = update_page.EMPTY_RELEASES_HEADING_TEXT
_NO_RELEASES_BODY = update_page.EMPTY_RELEASES_BODY_TEXT

_CANCEL = update_page.CANCEL_BUTTON_TEXT
_OWNER_NOTE = i18n.msg("release_policy.owner_note", "Owner note")
_NO_NOTE = i18n.msg("release_policy.no_note", "The release has no note.")
_NOTE_HELP = i18n.msg(
    "release_policy.note_help",
    "Taken as is from the release message, whatever its language. It cannot be edited here.")

_PROMOTE_TITLE = i18n.msg("release_policy.promote_title", "Promote %s?")
_PROMOTE_SENTENCE = i18n.msg(
    "release_policy.promote_sentence",
    "Frames set to update automatically install it at their next allowed wake; "
    "the others are asked first.")
_COUNT_AUTO = i18n.msg("release_policy.count_auto", "Install on their own: %d")
_COUNT_ASK = i18n.msg("release_policy.count_ask", "Will be asked first: %d")
_PROMOTE_BUTTON = i18n.msg("release_policy.promote_button", "Promote")
_PROMOTE_LATER = i18n.msg(
    "release_policy.promote_later",
    "You can pause the release or cancel the promotion at any time.")
_CRITICAL_STAYS = i18n.msg(
    "release_policy.critical_stays",
    "It installs even on frames that ask first, but never on a low battery or in quiet hours.")
_MARKED_CRITICAL = i18n.msg("release_policy.marked_critical", "Marked critical")

_RESUME_TITLE = i18n.msg("release_policy.resume_title", "Resume %s?")
_RESUME_SENTENCE = i18n.msg(
    "release_policy.resume_sentence", "Frames can be offered this release again.")
_RESUME_BREAKER = i18n.msg(
    "release_policy.resume_breaker",
    "It paused itself after failures. Resuming clears that failure evidence and "
    "every frame's attempts on it, so it starts over.")
_RESUME_BUTTON = i18n.msg("release_policy.resume", "Resume")

_CRITICAL_TITLE = i18n.msg("release_policy.critical_title", "Mark %s as critical?")
_CRITICAL_BUTTON = i18n.msg("release_policy.critical_button", "Mark as critical")


def owner_note(release):
    """The owner note of a release: its first note (the tag or commit message)
    without a trailing draft tag, control characters removed and cut to
    MAX_NOTE_CHARS; "" when it has none. Read-only everywhere."""
    text = _CONTROL_CHARS.sub("", update_page.release_title(release or {}))
    return " ".join(text.split())[:MAX_NOTE_CHARS]


def install_counts(rows, version):
    """(on their own, asked first): the frames of `rows` that report a release
    older than `version`, split by their update mode. A frame that reports no
    version has nothing due and is not counted."""
    auto = ask = 0
    for row in rows:
        running = row.get("running_version")
        if not running or versions.at_or_above_floor(running, version):
            continue
        if row.get("mode") == "ask":
            ask += 1
        else:
            auto += 1
    return auto, ask


def _type_field(hardware_type):
    return '<input type="hidden" name="%s" value="%s">' % (TYPE_FIELD, escape_html(hardware_type))


def _hidden(name, value):
    return '<input type="hidden" name="%s" value="%s">' % (name, escape_html(value))


def _confirm_page(heading, sentence, extra_html, detail_html, action, hidden_html, button):
    """One card: the question in one sentence, what it changes, the detail
    behind a disclosure, then Cancel beside the confirming form."""
    return (
        '<section class="update-confirm" aria-labelledby="release-policy-confirm-title">'
        '<h1 class="update-confirm__title" id="release-policy-confirm-title">%s</h1>'
        '<p class="text-body">%s</p>%s%s'
        '<div class="update-confirm__actions"><a class="%s" href="%s">%s</a>'
        '<form method="post" action="%s">%s%s%s'
        '<button type="submit" class="btn btn--primary">%s</button></form></div></section>'
    ) % (
        escape_html(heading), escape_html(sentence), extra_html,
        ui_modal.more_html(detail_html) if detail_html else "",
        "btn btn--secondary", PAGE_ROUTE, escaped_message(_CANCEL),
        action, hidden_html, _hidden(CONFIRM_FIELD, "yes"), ui_components.csrf_field(),
        escape_html(button))


def _note_block_html(note):
    text = escape_html(note) if note else '<span class="text-label">%s</span>' % (
        escaped_message(_NO_NOTE))
    return (
        '<p class="text-label">%s</p><blockquote class="release-note">%s</blockquote>'
        '<p class="text-label">%s</p>' % (
            escaped_message(_OWNER_NOTE), text, escaped_message(_NOTE_HELP)))


def confirm_recommend_html(hardware_type, version, note, critical, counts):
    """The page that asks before a release is promoted: the release, how many
    frames install it on their own and how many are asked first, and behind a
    disclosure the owner note and the critical wording."""
    auto, ask = counts
    detail = _note_block_html(note)
    if critical:
        detail += '<p class="text-label">%s: %s</p>' % (
            escaped_message(_MARKED_CRITICAL), escaped_message(_CRITICAL_STAYS))
    detail += '<p class="text-label">%s</p>' % escaped_message(_PROMOTE_LATER)
    hidden = _type_field(hardware_type) + _hidden(VERSION_FIELD, version)
    if critical:
        hidden += _hidden(CRITICAL_FIELD, CRITICAL_ON)
    counts_html = '<p class="text-body"><span>%s</span><br><span>%s</span></p>' % (
        escape_html(i18n.t(_COUNT_AUTO) % auto), escape_html(i18n.t(_COUNT_ASK) % ask))
    return _confirm_page(
        i18n.t(_PROMOTE_TITLE) % version, i18n.t(_PROMOTE_SENTENCE), counts_html, detail,
        RECOMMEND_ROUTE, hidden, i18n.t(_PROMOTE_BUTTON))


def confirm_resume_html(hardware_type, version, by_breaker):
    """The page that asks before a paused release is resumed; for a pause the
    breaker set it says that resuming clears the failure evidence."""
    detail = '<p class="text-label">%s</p>' % escaped_message(_RESUME_BREAKER) if by_breaker else ""
    hidden = _type_field(hardware_type) + _hidden(VERSION_FIELD, version)
    return _confirm_page(
        i18n.t(_RESUME_TITLE) % version, i18n.t(_RESUME_SENTENCE), "", detail,
        RESUME_ROUTE, hidden, i18n.t(_RESUME_BUTTON))


def confirm_critical_html(hardware_type, version):
    """The page that asks before the promoted release is marked critical."""
    hidden = (
        _type_field(hardware_type) + _hidden(VERSION_FIELD, version)
        + _hidden(CRITICAL_FIELD, CRITICAL_ON))
    return _confirm_page(
        i18n.t(_CRITICAL_TITLE) % version, i18n.t(_CRITICAL_STAYS), "", "",
        CRITICAL_ROUTE, hidden, i18n.t(_CRITICAL_BUTTON))


def page_html(sections):
    """The fleet Versions page body under the page title: the way back to the
    Fleet page, then one block per hardware type."""
    back = '<a class="fleet-back" href="%s">%s<span>%s</span></a>' % (
        FLEET_ROUTE, icon_html("icon-chevron-left", 20), escaped_message(_FLEET_LABEL))
    if not sections:
        return back + ui_components.empty_state(
            i18n.t(_NO_RELEASES_HEADING), i18n.t(_NO_RELEASES_BODY), compact=True)
    return back
