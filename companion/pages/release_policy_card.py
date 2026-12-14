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
import urllib.parse
from typing import NamedTuple

from companion import i18n
from companion.pages import release_history_card, update_page
from companion.ui import (
    components as ui_components, console_only, groups as ui_groups, modal as ui_modal,
    segmented as ui_segmented, time as ui_time)
from companion.ui.base import PROMOTE_LABEL_SCRIPT_SRC, escape_html, escaped_message, icon_html
from server.firmware import offer as firmware_offer, versions

PAGE_ROUTE = "/console/versions"
# The scripts the page loads beyond the shared ones: promote-label.js names the
# chosen release on the Promote button.
PAGE_SCRIPTS = (PROMOTE_LABEL_SCRIPT_SRC,)
RECOMMEND_ROUTE = "/update/recommend"
CLEAR_ROUTE = "/update/recommend/clear"
PAUSE_ROUTE = "/update/pause"
RESUME_ROUTE = "/update/resume"
CRITICAL_ROUTE = "/update/critical"
RETRY_ROUTE = "/update/retry"

TYPE_FIELD = update_page.TYPE_FORM_FIELD
TYPE_QUERY = update_page.TYPE_QUERY_PARAM
VERSION_FIELD = "version"
CONFIRM_FIELD = "confirm"
FRAME_FIELD = "frame"
CRITICAL_FIELD = "critical"
CRITICAL_ON = "on"
CRITICAL_OFF = "off"

# The longest owner note shown or stored.
MAX_NOTE_CHARS = 300
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")

# Named like its navigation entry (companion/console/routes.RELEASE_POLICY_LABEL).
PAGE_TITLE = i18n.msg("nav.release_policy", "Release policy")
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

_ROLLOUT_LIVE = i18n.msg("release_policy.rollout_live", "Rollout in progress")
_ROLLOUT_DONE = i18n.msg("release_policy.rollout_done", "Rollout complete")
_ROLLOUT_PAUSED = i18n.msg("release_policy.rollout_paused", "Rollout paused")
_ROLLOUT_STOPPED = i18n.msg("release_policy.rollout_stopped", "Rollout stopped")
_ROLLOUT_UP = i18n.msg("release_policy.rollout_up", "%s frames up to date")
_ROLLOUT_NO_FRAMES = i18n.msg("release_policy.rollout_no_frames", "No frame of this type yet.")
_ROLLOUT_ARIA = i18n.msg(
    "release_policy.rollout_aria",
    "Rollout progress: %d up to date, %d in error, %d waiting")
_PILL_UP = i18n.msg("release_policy.pill_up", "%d up to date")
_PILL_WAITING = i18n.msg("release_policy.pill_waiting", "%d waiting")
_PILL_ERROR = i18n.msg("release_policy.pill_error", "%d in error")

_EMPTY_TITLE = i18n.msg("release_policy.empty_title", "No promoted release")
_EMPTY_DETAIL = i18n.msg(
    "release_policy.empty_detail", "Automatic frames get nothing until you promote one.")
_PROMOTE_LABEL = i18n.msg("release_policy.promote_label", "Version to roll out")
_PROMOTE_NAMED = i18n.msg("release_policy.promote_named", "Promote %s")
# Stands for the version in the button's wording template ("%s" would read as a
# catalogue mistake in the served page).
_VERSION_TOKEN = "#"
_CHOOSE_OTHER = i18n.msg("release_policy.choose_other", "Choose another version")
_PROMOTE_SELECTED = i18n.msg("release_policy.promote_selected", "Promote the selected version")
_NEWEST = i18n.msg("release_policy.newest", "Newest")
_FRAMES_RUNNING = i18n.msg("release_policy.frames_running", "Frames running it: %d of %d")
_NO_CANDIDATES = i18n.msg(
    "release_policy.no_candidates", "No release can be promoted yet.")
_EFFECT = i18n.msg(
    "release_policy.effect",
    "Frames behind the newest release. Install on their own: %d \u00b7 asked first: %d.")
_EFFECT_NONE = i18n.msg(
    "release_policy.effect_none", "No frame of this type is behind the newest release.")
_KEY_RELEASE = i18n.msg("release_policy.key_release", "Release")
_KEY_RELEASED = i18n.msg("release_policy.key_released", "Released")
_KEY_RUNNING = i18n.msg("release_policy.key_running", "Frames running it")
_VALUE_RUNNING = i18n.msg("release_policy.value_running", "%d of %d")
_KEY_EFFECT = i18n.msg("release_policy.key_effect", "Effect")
_CRITICAL_LABEL = i18n.msg("release_policy.critical_label", "Critical release")
_CRITICAL_DETAIL = i18n.msg(
    "release_policy.critical_detail",
    "Installs even on frames that ask first, never on a low battery or in quiet hours.")

_POLICY_LABEL = i18n.msg("release_policy.policy_label", "Release policy")
_ROW_PROMOTED = i18n.msg("release_policy.row_promoted", "Promoted")
_ROW_BREAKER = i18n.msg("release_policy.row_breaker", "Breaker")
_BREAKER_VALUE = i18n.msg("release_policy.breaker_value", "%d h · %d/%d owners failed")
_PAUSE = i18n.msg("release_policy.pause", "Pause")
_CLEAR = i18n.msg("release_policy.clear", "Stop promotion")
_RESUME_CLEAR = i18n.msg("release_policy.resume_clear", "Resume and clear the failures")
_PAUSED_TITLE = i18n.msg("release_policy.paused_title", "%s is paused")
_PAUSED_DETAIL = i18n.msg(
    "release_policy.paused_detail",
    "No more offers, even for frames that already received it.")
_TRIP_TITLE = i18n.msg("release_policy.trip_title", "Paused automatically")
_TRIP_DETAIL = i18n.msg(
    "release_policy.trip_detail",
    "%d different owners had a frame fail within %d h of promotion.")
_PAUSED_LABEL = i18n.msg("release_policy.paused_label", "Paused releases")
_PAUSED_BY_ADMIN = i18n.msg("release_policy.paused_by_admin", "Paused by an administrator")
_PAUSED_BY_BREAKER = i18n.msg(
    "release_policy.paused_by_breaker", "Paused automatically after failures for %d owners")

_ERRORS_LABEL = i18n.msg("release_policy.errors_label", "Frames in error")
_RETRY = i18n.msg("release_policy.retry", "Retry")
_RETRY_NAMED = i18n.msg("release_policy.retry_named", "Retry %s")
_ERROR_DETAIL = i18n.msg("release_policy.error_detail", "%s · %d/%d attempts")
_ERROR_DETAIL_BARE = i18n.msg("release_policy.error_detail_bare", "%d/%d attempts")
_THIS_FRAME = i18n.msg("release_policy.this_frame", "This frame")
_ROW_INSTALLED = i18n.msg("release_policy.row_installed", "Installed version")
_ROW_LAST = i18n.msg("release_policy.row_last", "Last installation")
_ROW_ATTEMPTS = i18n.msg("release_policy.row_attempts", "Attempts")
_NOT_REPORTED = i18n.msg("release_policy.not_reported", "Not reported")
_RESULT_NONE = i18n.msg("release_policy.result_none", "None")
_RESULT_INSTALLED = i18n.msg("release_policy.result_installed", "Installed")
_RESULT_FAILED = i18n.msg("release_policy.result_failed", "Failed")
_RESULT_ROLLBACK = i18n.msg("release_policy.result_rollback", "Rolled back")
_DID_NOT_INSTALL = i18n.msg("release_policy.did_not_install", "%s did not install.")
_WAS_ROLLED_BACK = i18n.msg("release_policy.was_rolled_back", "%s was rolled back.")
_STAYS_ON = i18n.msg("release_policy.stays_on", "This frame stays on %s.")
_ATTEMPTS_ON = i18n.msg("release_policy.attempts_on", "on %s")
_FLEET_GROUP = i18n.msg("release_policy.fleet_group", "For all frames")
_FLEET_LINK = i18n.msg("release_policy.fleet_link", "Fleet release policy")
_FLEET_LINK_DETAIL = i18n.msg(
    "release_policy.fleet_link_detail", "Promote, pause and follow the rollout.")

# What a frame must have used up before it counts as in error.
_ATTEMPTS_USED_UP = versions.MAX_ATTEMPTS
_HOUR_S = 3600


def page_route(hardware_type=None):
    """The page's address, naming `hardware_type` as the type to show when one
    is given (an administrator's choice survives a link, a reload and the
    redirect after a POST)."""
    if not hardware_type:
        return PAGE_ROUTE
    return "%s?%s=%s" % (PAGE_ROUTE, TYPE_QUERY, urllib.parse.quote(hardware_type, safe=""))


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


def _confirm_page(
        heading, sentence, extra_html, detail_html, action, hidden_html, button, hardware_type):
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
        "btn btn--secondary", escape_html(page_route(hardware_type)), escaped_message(_CANCEL),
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
        RECOMMEND_ROUTE, hidden, i18n.t(_PROMOTE_BUTTON), hardware_type)


def confirm_resume_html(hardware_type, version, by_breaker):
    """The page that asks before a paused release is resumed; for a pause the
    breaker set it says that resuming clears the failure evidence."""
    detail = '<p class="text-label">%s</p>' % escaped_message(_RESUME_BREAKER) if by_breaker else ""
    hidden = _type_field(hardware_type) + _hidden(VERSION_FIELD, version)
    return _confirm_page(
        i18n.t(_RESUME_TITLE) % version, i18n.t(_RESUME_SENTENCE), "", detail,
        RESUME_ROUTE, hidden, i18n.t(_RESUME_BUTTON), hardware_type)


def confirm_critical_html(hardware_type, version):
    """The page that asks before the promoted release is marked critical."""
    hidden = (
        _type_field(hardware_type) + _hidden(VERSION_FIELD, version)
        + _hidden(CRITICAL_FIELD, CRITICAL_ON))
    return _confirm_page(
        i18n.t(_CRITICAL_TITLE) % version, i18n.t(_CRITICAL_STAYS), "", "",
        CRITICAL_ROUTE, hidden, i18n.t(_CRITICAL_BUTTON), hardware_type)


class Candidate(NamedTuple):
    """A release that can be promoted: its version, when it was released
    (an ISO instant or None) and its owner note ("" when it has none)."""

    version: str
    released_at: str | None
    note: str


class Section(NamedTuple):
    """One hardware type's facts for the page: the promoted release, the paused
    releases, the breaker's count of owners with a failed frame on the promoted release, the
    `Candidate`s that can be promoted (newest first), one row per frame and the
    instant the ages are measured from."""

    hardware_type: str
    label: str
    recommended: dict | None
    paused: list
    breaker_owners: int
    candidates: list
    rows: list
    now: str = ""
    history: tuple = ()


def build_section(hardware_type, label, registry, view, rows, now="", history=()):
    """The `Section` of one type from its registry document, its update view,
    the per-frame rows of `firmware_frames.type_rows_for`, the current instant
    and its promotion history (`release_history.Promotion` values)."""
    policy = view.get("policy") or {}
    recommended = policy.get("recommended")
    paused = list(policy.get("paused") or [])
    floor = registry.get("floor_version", versions.FLOOR_VERSION)
    skip = {row.get("version") for row in paused}
    if recommended:
        skip.add(recommended["version"])
    candidates = [
        Candidate(release["version"], release.get("released_at"), owner_note(release))
        for release in view.get("releases") or []
        if not release.get("bench") and release["version"] not in skip
        and versions.at_or_above_floor(release["version"], floor)]
    evidence = (registry.get("policy") or {}).get("breaker") or {}
    seen = firmware_offer.breaker_owner_count(evidence.get(recommended["version"])) if recommended else 0
    return Section(
        hardware_type, label, recommended, paused, seen, candidates, list(rows), now, tuple(history))


class Progress(NamedTuple):
    up: int
    waiting: int
    error: int
    total: int


def progress(rows, version):
    """How many of the frames in `rows` run `version` or newer (up to date),
    have used up their attempts on it (in error) and the rest (waiting). A frame
    that has not reported a version is waiting. Derived from per-frame state
    only; nothing is staged."""
    up = error = 0
    for row in rows:
        running = row.get("running_version")
        if running and versions.at_or_above_floor(running, version):
            up += 1
        elif (row.get("attempts_used") or 0) >= _ATTEMPTS_USED_UP:
            error += 1
    return Progress(up, len(rows) - up - error, error, len(rows))


_LIVE, _DONE, _PAUSED, _STOPPED = "live", "done", "paused", "stopped"
# state -> (headline, tone class, icon)
_STATES = {
    _LIVE: (_ROLLOUT_LIVE, "neutral", "icon-upload"),
    _DONE: (_ROLLOUT_DONE, "ok", "icon-check"),
    _PAUSED: (_ROLLOUT_PAUSED, "warn", "icon-power"),
    _STOPPED: (_ROLLOUT_STOPPED, "error", "icon-warning"),
}


def _pause_of(section, version):
    return next((row for row in section.paused if row.get("version") == version), None)


def rollout_state(section, counts):
    """live, done (every frame up to date), paused (by an administrator) or
    stopped (by the breaker) for the promoted release of `section`."""
    pause = _pause_of(section, section.recommended["version"])
    if pause is not None:
        return _STOPPED if pause.get("by") == "breaker" else _PAUSED
    if counts.total and counts.up == counts.total:
        return _DONE
    return _LIVE


def _fill(template, piece_html):
    """`template` (a Message with one "%s") with the already-safe `piece_html`
    in its place and the rest escaped."""
    before, _sep, after = i18n.t(template).partition("%s")
    return escape_html(before) + piece_html + escape_html(after)


def _segment(kind, count):
    return '<span class="rollout-bar__seg rollout-bar__seg--%s" style="--seg: %d"></span>' % (
        kind, count) if count else ""


def _bar_html(counts):
    label = i18n.t(_ROLLOUT_ARIA) % (counts.up, counts.error, counts.waiting)
    return '<div class="rollout-bar" role="img" aria-label="%s">%s%s%s</div>' % (
        escape_html(label), _segment("ok", counts.up), _segment("error", counts.error),
        _segment("wait", counts.waiting))


def _pills_html(counts):
    return '<div class="rollout-pills">%s %s %s</div>' % (
        ui_components.pill_html(i18n.t(_PILL_UP) % counts.up, "ok", dot_class="dot--ok"),
        ui_components.pill_html(i18n.t(_PILL_WAITING) % counts.waiting, dot_class="dot--off"),
        ui_components.pill_html(i18n.t(_PILL_ERROR) % counts.error, "warn", dot_class="dot--error"))


def rollout_card_html(section):
    """The card that opens a type's block: where the promoted release stands
    across the frames of the type, as `n/N` up to date, a segmented bar (up to
    date, in error, waiting) and the three counts. It moves only while the
    rollout is in progress and frames are waiting."""
    version = section.recommended["version"]
    counts = progress(section.rows, version)
    state = rollout_state(section, counts)
    headline, tone, icon = _STATES[state]
    live = state == _LIVE and counts.waiting > 0
    card_id = "rollout-%s" % escape_html(section.hardware_type)
    if counts.total:
        detail = '<p class="update-cta__detail">%s</p>%s%s' % (
            _fill(_ROLLOUT_UP, "<strong>%d/%d</strong>" % (counts.up, counts.total)),
            _bar_html(counts), _pills_html(counts))
    else:
        detail = '<p class="update-cta__detail">%s</p>' % escaped_message(_ROLLOUT_NO_FRAMES)
    return (
        '<section class="update-cta update-cta--rollout update-cta--%s%s" aria-labelledby="%s">'
        '<div class="update-cta__row"><div class="update-cta__text">'
        '<h2 class="update-cta__title" id="%s">%s<span>%s</span></h2>'
        '<p class="update-cta__detail"><span class="mono">%s</span></p>%s'
        "</div>%s</div></section>"
    ) % (
        tone, " rollout--live" if live else "", card_id, card_id, icon_html(icon, 22),
        escaped_message(headline), escape_html(version), detail,
        _rollout_actions_html(section) if state == _LIVE else "")


def _post_form(action, hardware_type, version, button_html, extra_hidden="", css=""):
    return (
        '<form method="post" action="%s"%s>%s%s%s%s%s</form>'
    ) % (action, ' class="%s"' % css if css else "", _type_field(hardware_type),
         _hidden(VERSION_FIELD, version) if version else "", extra_hidden,
         ui_components.csrf_field(), button_html)


def _button(label, variant="secondary"):
    return ui_components.button_html(i18n.t(label), variant, button_type="submit")


def _critical_row(section):
    rec = section.recommended
    on = rec["critical"]
    switch = ui_components.switch_button_html(
        on, ' aria-label="%s"' % escaped_message(_CRITICAL_LABEL))
    form = _post_form(
        CRITICAL_ROUTE, section.hardware_type, rec["version"], switch,
        _hidden(CRITICAL_FIELD, CRITICAL_OFF if on else CRITICAL_ON), "row__trailing")
    return ui_groups.row(
        i18n.t(_CRITICAL_LABEL), detail=i18n.t(_CRITICAL_DETAIL), trailing_html=form)


# The hours after promotion in which the breaker counts failures, and how many
# different owners of failing frames pause a release on their own.
_BREAKER_HOURS = firmware_offer.BREAKER_EARLY_WINDOW_S // _HOUR_S
_BREAKER_OWNERS = firmware_offer.BREAKER_DISTINCT_OWNERS


def _breaker_value(section):
    return i18n.t(_BREAKER_VALUE) % (_BREAKER_HOURS, section.breaker_owners, _BREAKER_OWNERS)


def _policy_rows(section):
    rec = section.recommended
    note = rec["summary"].get("en") or rec["summary"].get("fr") or ""
    rows = ui_groups.row(
        i18n.t(_ROW_PROMOTED), value_html='<span class="mono">%s</span>' % escape_html(rec["version"]))
    rows += ui_groups.row(
        i18n.t(_OWNER_NOTE), detail=note if note else i18n.t(_NO_NOTE))
    rows += _critical_row(section)
    rows += ui_groups.row(i18n.t(_ROW_BREAKER), value_html=escape_html(_breaker_value(section)))
    return rows


def _rollout_actions_html(section):
    """Pause and Stop, at the level of the rollout they act on; shown only while it is in progress."""
    return '<div class="update-actions update-actions--rollout">%s%s</div>' % (
        _post_form(PAUSE_ROUTE, section.hardware_type, section.recommended["version"],
                   _button(_PAUSE)),
        _post_form(CLEAR_ROUTE, section.hardware_type, "", _button(_CLEAR)))


def _actions_html(section, state):
    """Below the policy rows: Resume while paused, Stop once the rollout is complete; while it
    is in progress Pause and Stop sit on the rollout block instead."""
    rec = section.recommended
    pause = _pause_of(section, rec["version"])
    if pause is None:
        if state == _LIVE:
            return ""
        buttons = _post_form(CLEAR_ROUTE, section.hardware_type, "", _button(_CLEAR))
    else:
        label = _RESUME_CLEAR if pause.get("by") == "breaker" else _RESUME_BUTTON
        buttons = _post_form(
            RESUME_ROUTE, section.hardware_type, rec["version"], _button(label, "primary"))
    return '<div class="update-actions">%s</div>' % buttons


def _pause_notice_html(section):
    rec = section.recommended
    pause = _pause_of(section, rec["version"])
    if pause is None:
        return ""
    if pause.get("by") == "breaker":
        frames = pause.get("frames") or 0
        return ui_components.toast_html(
            i18n.t(_TRIP_TITLE), i18n.t(_TRIP_DETAIL) % (frames, _BREAKER_HOURS),
            tone="error", docked=True)
    return ui_components.toast_html(
        i18n.t(_PAUSED_TITLE) % rec["version"], i18n.t(_PAUSED_DETAIL),
        tone="warning", docked=True)


def policy_html(section):
    """The promoted release: the pause notice (when paused), the Release policy
    rows (the promoted release, its owner note, the critical switch, the
    breaker) and the actions, which depend on whether it is paused."""
    group = ui_groups.group(
        _policy_rows(section), i18n.t(_POLICY_LABEL),
        "release-policy-label-%s" % section.hardware_type, "release-policy-rows")
    state = rollout_state(section, progress(section.rows, section.recommended["version"]))
    return _pause_notice_html(section) + group + _actions_html(section, state)


def _when_html(candidate, now, released_template=None):
    """The date a release came out and, when the instant is known, its age."""
    when = ui_time.absolute_time_html(candidate.released_at)
    if released_template is not None:
        when = _fill(released_template, when)
    if now:
        when += " · " + ui_time.relative_time_html(
            candidate.released_at, now, fallback="", with_title=True)
    return when


def _frames_running_html(section, candidate):
    """How many of the type's frames run this release; "" with no frame."""
    if not section.rows:
        return ""
    running = sum(1 for row in section.rows if row.get("running_version") == candidate.version)
    return '<p class="text-hint promote-hero__facts">%s</p>' % escape_html(
        i18n.t(_FRAMES_RUNNING) % (running, len(section.rows)))


def _newest_pill():
    return ui_components.pill_html(i18n.t(_NEWEST), tone="ok")


def _tint(index):
    """The zebra class of the row at `index` of the card's rows (every second one)."""
    return " promote-tint" if index % 2 else ""


def _pair_html(key, value_html, tint="", extra_class=""):
    return (
        '<div class="promote-row%s%s"><span class="promote-row__key">%s</span>'
        '<span class="promote-row__value">%s</span></div>' % (
            extra_class, tint, escaped_message(key), value_html))


def _console_rows_html(section, candidate):
    """The release as key and value rows, the way the Console reads it: the version with
    its Newest mark, when it came out, how many frames run it and its owner note. Returns
    the markup (a Console-only block) and the number of rows."""
    rows = [(_KEY_RELEASE, '<span class="promote-row__version mono">%s</span> %s' % (
        escape_html(candidate.version), _newest_pill()))]
    if candidate.released_at:
        rows.append((_KEY_RELEASED, _when_html(candidate, section.now)))
    if section.rows:
        running = sum(1 for row in section.rows if row.get("running_version") == candidate.version)
        rows.append((_KEY_RUNNING, escape_html(i18n.t(_VALUE_RUNNING) % (running, len(section.rows)))))
    if candidate.note:
        rows.append((_OWNER_NOTE, escape_html(candidate.note)))
    html = "".join(_pair_html(key, value, _tint(index)) for index, (key, value) in enumerate(rows))
    return console_only.wrap_html("div", "promote-rows", html), len(rows)


def _hero_html(section, candidate):
    """The newest release, which leads the card: its Newest mark, its version
    large, when it came out, the frames that run it and its owner note."""
    when = (
        '<p class="text-hint promote-hero__facts">%s</p>' % _when_html(
            candidate, section.now, update_page.RELEASED_AGO_TEMPLATE)
        if candidate.released_at else "")
    note = (
        '<div class="promote-hero__note"><p class="text-hint promote-hero__note-label">%s</p>'
        '<blockquote class="release-note">%s</blockquote></div>' % (
            escaped_message(_OWNER_NOTE), escape_html(candidate.note))
        if candidate.note else "")
    return (
        '<div class="promote-hero"><p class="promote-hero__eyebrow">%s</p>'
        '<p class="promote-hero__version mono">%s</p>%s%s%s</div>'
    ) % (_newest_pill(), escape_html(candidate.version), when,
         _frames_running_html(section, candidate), note)


def _choice_html(section, index, candidate):
    """One release of the list: a radio row of the form's `version` field with
    its version, its Newest mark, its date and age and its owner note. The
    newest is the one checked until another is chosen."""
    first = index == 0
    when = (
        '<span class="text-hint promote-opt__meta">%s</span>' % _when_html(candidate, section.now)
        if candidate.released_at else "")
    note = (
        '<span class="text-hint promote-opt__note">%s</span>' % escape_html(candidate.note)
        if candidate.note else "")
    return (
        '<li><label class="promote-opt">'
        '<input type="radio" class="promote-opt__radio%s" name="%s" value="%s"%s>'
        '<span class="promote-opt__text"><span class="promote-opt__head">'
        '<span class="promote-opt__version mono">%s</span>%s</span>%s%s</span></label></li>'
    ) % (
        " promote-opt__radio--newest" if first else "", VERSION_FIELD,
        escape_html(candidate.version), " checked" if first else "",
        escape_html(candidate.version), _newest_pill() if first else "", when, note)


def _choices_html(section, tint=""):
    """The secondary control: a closed disclosure holding every release that can
    be promoted, newest first, as radio rows of the same form. The browser
    submits the checked one, with or without a script."""
    items = "".join(
        _choice_html(section, index, candidate)
        for index, candidate in enumerate(section.candidates))
    return (
        '<details class="promote-more%s"><summary class="promote-more__summary">'
        '<span>%s</span>%s</summary><ul class="promote-list">%s</ul></details>'
    ) % (tint, escaped_message(_CHOOSE_OTHER),
         icon_html("icon-chevron-right", 16, "promote-more__chevron"), items)


def _promote_button_html(candidates):
    """The one primary button. With a choice, it names the newest release while
    that one is checked and reads "the selected version" once another is (a
    style rule on the checked radio swaps the two, with no script). With
    promote-label.js running, it names the exact checked release from its
    `data-promote-template`."""
    newest = i18n.t(_PROMOTE_NAMED) % candidates[0].version
    if len(candidates) < 2:
        return ui_components.button_html(newest, "primary", button_type="submit")
    label = (
        '<span class="promote-btn__named">%s</span><span class="promote-btn__other">%s</span>'
        % (escape_html(newest), escaped_message(_PROMOTE_SELECTED)))
    return '<button type="submit" class="btn btn--primary" data-promote-template="%s">%s</button>' % (
        escape_html(i18n.t(_PROMOTE_NAMED) % _VERSION_TOKEN), label)


def _critical_row_html(field_id, tint=""):
    """The critical release as a settings row: a warning-tinted badge, the title,
    the one-line hint and the switch (a native checkbox drawn as the app's
    switch) at the right. The whole row is the switch's label."""
    return (
        '<label class="settings-checkbox promote-critical%(tint)s" for="%(id)s">'
        '<span class="row__chip promote-critical__badge" aria-hidden="true">%(icon)s</span>'
        '<span class="promote-critical__text">'
        '<span class="promote-critical__title" id="%(id)s-title">%(title)s</span>'
        '<span class="text-hint" id="%(id)s-hint">%(hint)s</span></span>'
        '<input type="checkbox" id="%(id)s" name="%(name)s" value="%(on)s" '
        'aria-labelledby="%(id)s-title" aria-describedby="%(id)s-hint"></label>'
    ) % {
        "id": escape_html(field_id), "tint": tint, "icon": icon_html("icon-bolt", 18),
        "name": CRITICAL_FIELD,
        "on": CRITICAL_ON, "title": escaped_message(_CRITICAL_LABEL),
        "hint": escaped_message(_CRITICAL_DETAIL)}


def _effect_html(section, newest, tint=""):
    """What promoting the newest release does to the type's frames, as a row (Console
    only)."""
    auto, ask = install_counts(section.rows, newest.version)
    text = i18n.t(_EFFECT) % (auto, ask) if auto or ask else i18n.t(_EFFECT_NONE)
    return console_only.wrap_html(
        "div", "promote-effect promote-row" + tint,
        '<span class="promote-row__key">%s</span><span class="promote-row__value">%s</span>' % (
            escaped_message(_KEY_EFFECT), escape_html(text)))


def _promote_form_html(section):
    """The promote card's form: the newest release with its facts, the other
    releases behind a disclosure of radio rows, the critical switch and the one
    primary button. The note owners see is the release's own message, shown on
    the confirmation page, never typed here."""
    newest = section.candidates[0]
    many = len(section.candidates) > 1
    rows, count = _console_rows_html(section, newest)
    count += many
    body = (
        rows + _hero_html(section, newest)
        + (_choices_html(section, _tint(count - 1)) if many
           else _hidden(VERSION_FIELD, newest.version))
        + _critical_row_html("promote-%s-critical" % section.hardware_type, _tint(count))
        + _effect_html(section, newest, _tint(count + 1))
        + '<div class="update-actions promote-actions">%s</div>' % _promote_button_html(
            section.candidates))
    return _post_form(
        RECOMMEND_ROUTE, section.hardware_type, "", body, css="promote-form")


def promote_card_html(section):
    """The empty state's docked note and the promote card; with no release that
    can be promoted the form gives way to a sentence."""
    notice = ui_components.toast_html(
        i18n.t(_EMPTY_TITLE), i18n.t(_EMPTY_DETAIL), tone="warning", docked=True)
    body = (
        _promote_form_html(section) if section.candidates
        else '<p class="text-label">%s</p>' % escaped_message(_NO_CANDIDATES))
    return notice + ui_groups.group_panel(
        body, i18n.t(_PROMOTE_LABEL), "promote-label-%s" % section.hardware_type, "promote")


def _paused_detail(row):
    if row.get("by") == "breaker":
        return i18n.t(_PAUSED_BY_BREAKER) % (row.get("frames") or 0)
    return i18n.t(_PAUSED_BY_ADMIN)


def paused_group_html(section):
    """One row per paused release other than the promoted one, each with its
    Resume (which asks first)."""
    promoted = section.recommended["version"] if section.recommended else None
    rows = ""
    for row in section.paused:
        if row.get("version") == promoted:
            continue
        label = _RESUME_CLEAR if row.get("by") == "breaker" else _RESUME_BUTTON
        form = _post_form(
            RESUME_ROUTE, section.hardware_type, row["version"], _button(label),
            css="row__trailing")
        rows += ui_groups.row(row["version"], detail=_paused_detail(row), trailing_html=form)
    if not rows:
        return ""
    return ui_groups.group(
        rows, i18n.t(_PAUSED_LABEL), "paused-label-%s" % section.hardware_type,
        "release-policy-paused")


def _frame_href(frame_id):
    return "/fleet?frame=%s&view=versions" % frame_id


def _retry_form(section, row, version):
    """The Retry of one frame: its companion id and the release its attempts
    ran out on, never an address."""
    button = ui_components.button_html(
        i18n.t(_RETRY), "secondary", button_type="submit",
        attrs=' aria-label="%s"' % escape_html(i18n.t(_RETRY_NAMED) % row["name"]))
    return _post_form(
        RETRY_ROUTE, section.hardware_type, version, button,
        _hidden(FRAME_FIELD, row["id"]), "row__trailing")


def _error_row(section, row):
    version = row["attempts_version"]
    running = row.get("running_version")
    counts = (row["attempts_used"], _ATTEMPTS_USED_UP)
    detail = (
        i18n.t(_ERROR_DETAIL) % ((running,) + counts) if running
        else i18n.t(_ERROR_DETAIL_BARE) % counts)
    return ui_groups.row(
        row["name"], detail=detail, href=_frame_href(row["id"]),
        trailing_html=_retry_form(section, row, version))


def _in_error(row):
    """A frame that used its attempts on a release it does not yet run."""
    version, running = row.get("attempts_version"), row.get("running_version")
    return bool(version) and not (running and versions.at_or_above_floor(running, version))


def errors_html(section):
    """The frames that used up their attempts, one row each: the frame's name
    linking to it, what it runs, its attempts, and Retry. Nothing when no
    frame is in error."""
    rows = "".join(_error_row(section, row) for row in section.rows if _in_error(row))
    if not rows:
        return ""
    return ui_groups.group(
        rows, i18n.t(_ERRORS_LABEL), "frames-error-label-%s" % section.hardware_type,
        "release-policy-errors")


def section_html(section):
    """One hardware type's block: the rollout card, then either the promote
    card (nothing promoted) or the policy rows and actions, then the other
    paused releases and the frames in error."""
    parts = []
    if section.recommended is None:
        parts.append(promote_card_html(section))
    else:
        parts.append(rollout_card_html(section))
        parts.append(policy_html(section))
    parts.append(paused_group_html(section))
    parts.append(errors_html(section))
    parts.append(release_history_card.history_html(section.hardware_type, section.history))
    return '<div class="release-policy" data-type="%s">%s</div>' % (
        escape_html(section.hardware_type), "".join(parts))


def selected_type(sections, requested):
    """The hardware type whose block the page shows: `requested` (the `type`
    of the address) when it names one of `sections`, otherwise the first type
    that has a frame, otherwise the first type; None with no section. Anything
    else a request sends falls back to that default and is never used again."""
    types = [section.hardware_type for section in sections]
    if requested in types:
        return requested
    return next((section.hardware_type for section in sections if section.rows),
                types[0] if types else None)


def _type_hint(section):
    """(words, dot class) for a type that needs the administrator's eye, or
    None: nothing is promoted, or the promoted release is paused (by an
    administrator or by the breaker)."""
    if section.recommended is None:
        return _EMPTY_TITLE, "dot--warn"
    pause = _pause_of(section, section.recommended["version"])
    if pause is None:
        return None
    if pause.get("by") == "breaker":
        return _ROLLOUT_STOPPED, "dot--error"
    return _ROLLOUT_PAUSED, "dot--warn"


def _type_link(section, selected):
    """One segment of the selector: the type's label, a status dot with its
    words (read out, not only coloured) when the type needs attention."""
    hint = _type_hint(section)
    inner = escape_html(section.label)
    title = section.label
    if hint is not None:
        words, dot = hint
        inner += (
            '<i class="dot %s release-type-nav__dot" aria-hidden="true"></i>'
            '<span class="visually-hidden">, %s</span>') % (dot, escaped_message(words))
        title = "%s: %s" % (section.label, i18n.t(words))
    return (
        escape_html(page_route(section.hardware_type)), "<span>%s</span>" % inner,
        section.hardware_type == selected,
        ' data-type="%s" title="%s"' % (escape_html(section.hardware_type), escape_html(title)))


def type_selector_html(sections, selected):
    """The hardware-type switch: the app's segmented strip of plain links, one
    per type, the shown one marked current. Links, so it works without script
    and every choice is an address."""
    return ui_segmented.segmented_links_html(
        [_type_link(section, selected) for section in sections],
        i18n.t(update_page.TYPE_CHOOSER_LABEL_TEXT), "release-type-nav",
        nav_attrs=' data-tabs="release-type"')


def page_html(sections, requested=None):
    """The fleet Versions page body under the page title: the way back to the
    Fleet page, then the block of one hardware type with, above it, the
    switch between types when there are several. `requested` is the raw `type`
    of the address."""
    back = '<a class="fleet-back fleet-back--policy" href="%s">%s<span>%s</span></a>' % (
        FLEET_ROUTE, icon_html("icon-chevron-left", 20), escaped_message(_FLEET_LABEL))
    if not sections:
        return back + ui_components.empty_state(
            i18n.t(_NO_RELEASES_HEADING), i18n.t(_NO_RELEASES_BODY), compact=True)
    selected = selected_type(sections, requested)
    shown = next(section for section in sections if section.hardware_type == selected)
    selector = type_selector_html(sections, selected) if len(sections) > 1 else ""
    return back + '<div class="release-policy-page">%s%s</div>' % (selector, section_html(shown))


# result kind -> (word, pill tone, status dot)
_RESULT_PILLS = {
    "installed": (_RESULT_INSTALLED, "ok", "dot--ok"),
    "failed": (_RESULT_FAILED, "warn", "dot--error"),
    "rollback": (_RESULT_ROLLBACK, "warn", "dot--error"),
}
_RESULT_SENTENCES = {"failed": _DID_NOT_INSTALL, "rollback": _WAS_ROLLED_BACK}


def _last_result_row(facts):
    """The Last installation row: how it ended, the version it concerned and,
    for a failure or a rollback, that the frame stays on the version it runs."""
    result = facts.get("last_result")
    if not result:
        return ui_groups.row(i18n.t(_ROW_LAST), value_html=escaped_message(_RESULT_NONE))
    word, tone, dot = _RESULT_PILLS[result["kind"]]
    detail = result["version"]
    sentence = _RESULT_SENTENCES.get(result["kind"])
    if sentence is not None:
        detail = i18n.t(sentence) % result["version"]
        if facts.get("running_version"):
            detail += " " + i18n.t(_STAYS_ON) % facts["running_version"]
    return ui_groups.row(
        i18n.t(_ROW_LAST), detail=detail,
        value_html=ui_components.pill_html(i18n.t(word), tone, dot_class=dot))


def _attempts_row(facts):
    if not facts.get("attempts_used"):
        return ""
    version = facts.get("attempts_version") or facts.get("target_version")
    return ui_groups.row(
        i18n.t(_ROW_ATTEMPTS), detail=i18n.t(_ATTEMPTS_ON) % version if version else "",
        value_html="%d/%d" % (facts["attempts_used"], _ATTEMPTS_USED_UP))


def frame_facts_html(facts):
    """What one frame's own Versions view says about that frame: its installed
    version, how its last installation ended and the attempts it used on the
    release it is due for. `facts` is `firmware_frames.frame_update_for`; a
    frame with nothing to report (no version, no result, no attempts) gets
    nothing."""
    running = facts.get("running_version")
    if not (running or facts.get("last_result") or facts.get("attempts_used")):
        return ""
    installed = (
        '<span class="mono">%s</span>' % escape_html(running) if running
        else escaped_message(_NOT_REPORTED))
    rows = ui_groups.row(i18n.t(_ROW_INSTALLED), value_html=installed)
    rows += _last_result_row(facts) + _attempts_row(facts)
    return ui_groups.group(rows, i18n.t(_THIS_FRAME), "frame-facts-label", "frame-facts")


def fleet_link_html(hardware_type=None):
    """The group that leads an administrator from one frame's view to the fleet
    page, where releases are promoted and paused, opened on the frame's type."""
    link = ui_groups.row(
        i18n.t(_FLEET_LINK), detail=i18n.t(_FLEET_LINK_DETAIL),
        href=page_route(hardware_type))
    return ui_groups.group(link, i18n.t(_FLEET_GROUP), "frame-fleet-link-label")
