# SPDX-License-Identifier: AGPL-3.0-only
"""The Audit log page body: a read-only, newest-first table of platform
events with filter chips and pagination.

Pure markup: it takes an `AuditView` and reads nothing else. Each event is a
compact row (when, who, action, outcome) whose native <details> chevron
reveals target, source address, exact date, author and reason. From 960px
the Console adds a search field (a GET form, so the address carries the
text), a heading for each day, the target beside the action, and shows an
outcome only when it is not a success. Rows carry
display text only (actor, plain-language action label, target, outcome,
source address); the stored `detail` JSON is never rendered, and the audit
store cannot hold a code, guess or secret. A co-manager row also carries the
person's e-mail and a reason key picked from a fixed whitelist by the caller;
a reason outside the whitelist shows a generic label. Every value is
HTML-escaped.
The only form is the Console's search; nothing on the page changes anything.
"""
import datetime
import json
import urllib.parse
from typing import NamedTuple

from companion import frame_profile_text, i18n
from companion.pages import frame_calibration as calibration_page
from companion.ui import console_only, filter as ui_filter, time as ui_time
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html
from companion.ui.base import lazy_ui_components as _ui
from server import frame_profile

PAGE_SIZE = 50
CATEGORY_QUERY = "category"
PAGE_QUERY = "page"
SEARCH_QUERY = "q"
MAX_SEARCH_CHARS = 60

_COL_WHEN = i18n.msg("admin_lifecycle.when", "When")
_COL_WHO = i18n.msg("admin_lifecycle.who", "Who")
_COL_ACTION = i18n.msg("admin_lifecycle.action", "Action")
_COL_TARGET = i18n.msg("admin_lifecycle.target", "Target")
_COL_TARGET_ID = i18n.msg("admin_lifecycle.target_id", "Internal ID")
_COL_OUTCOME = i18n.msg("admin_lifecycle.outcome", "Outcome")
_COL_FROM = i18n.msg("admin_lifecycle.from", "From")
_COL_PERSON = i18n.msg("admin_lifecycle.audit_person", "Person")
_COL_REASON = i18n.msg("admin_lifecycle.audit_reason", "Reason")
_COL_EXACT = i18n.msg("admin_lifecycle.exact_date", "Exact date")
_COL_AUTHOR = i18n.msg("admin_lifecycle.author", "Author")

_UNKNOWN_USER = i18n.msg("admin_lifecycle.audit_unknown_user", "Unknown user")
_REASON_OTHER = i18n.msg("admin_lifecycle.audit_reason_other", "Other reason")
_ADD_ACTION = "device.co_manager_add"
_REMOVE_ACTION = "device.co_manager_remove"
# (action, via) -> why the co-manager row exists; any other pair is "other".
REASON_LABELS = {
    (_ADD_ACTION, "owner"): i18n.msg(
        "admin_lifecycle.audit_reason_add_owner", "Added by the frame owner"),
    (_ADD_ACTION, "admin"): i18n.msg(
        "admin_lifecycle.audit_reason_add_admin", "Added by an administrator"),
    (_REMOVE_ACTION, "self"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_self", "Left the frame"),
    (_REMOVE_ACTION, "owner"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_owner", "Removed by the frame owner"),
    (_REMOVE_ACTION, "admin"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_admin", "Removed by an administrator"),
    (_REMOVE_ACTION, "reassign"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_reassign",
        "Frame reassigned to a new owner"),
    (_REMOVE_ACTION, "retire"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_retire", "Frame retired"),
    (_REMOVE_ACTION, "reset"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_reset", "Frame reset"),
    (_REMOVE_ACTION, "delete"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_delete", "Frame deleted"),
    (_REMOVE_ACTION, "user_deleted"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_user_deleted", "Person was deleted"),
    (_REMOVE_ACTION, "owner_disabled"): i18n.msg(
        "admin_lifecycle.audit_reason_remove_owner_disabled",
        "Frame owner was disabled"),
}

_ACTOR_SYSTEM = i18n.msg("admin_lifecycle.system", "System")
_ACTOR_FRAME = i18n.msg("admin_lifecycle.frame_actor", "Frame")

_OUTCOME_OK = i18n.msg("admin_lifecycle.outcome_success", "Success")
_OUTCOME_DENIED = i18n.msg("admin_lifecycle.outcome_refused", "Refused")
_OUTCOME_FAILED = i18n.msg("admin_lifecycle.outcome_failed", "Failed")
_OUTCOMES = {"ok": _OUTCOME_OK, "denied": _OUTCOME_DENIED, "failed": _OUTCOME_FAILED}

_ACTION_OTHER = i18n.msg("admin_lifecycle.action_other", "Other action")
SELFTEST_ACTION = "frame.selftest"
PREPARE_ACTION = "frame.prepare"
CALIBRATION_ACTION = calibration_page.ACTION
ACTION_LABELS = {
    "frame.register": i18n.msg("admin_lifecycle.action_frame_register", "Frame registered"),
    PREPARE_ACTION: i18n.msg("admin_prepare.action_frame_prepare", "Frame prepared"),
    "frame.reset": i18n.msg("admin_prepare.action_frame_reset", "Frame reset"),
    SELFTEST_ACTION: i18n.msg("admin_prepare.action_frame_selftest", "Frame self-test"),
    CALIBRATION_ACTION: calibration_page.ACTION_LABEL,
    frame_profile.ACTION_PROFILE: frame_profile_text.ACTION_CHANGED,
    "pairing.issue": i18n.msg("admin_lifecycle.action_pairing_issue", "Pairing code issued"),
    "pairing.claim": i18n.msg("admin_lifecycle.action_pairing_claim", "Pairing code claimed"),
    "device.reassign": i18n.msg("admin_lifecycle.action_device_reassign", "Frame reassigned"),
    "device.retire": i18n.msg("admin_lifecycle.action_device_retire", "Frame retired"),
    "device.reset_settings": i18n.msg(
        "admin_lifecycle.action_device_reset_settings", "Frame settings reset"),
    "device.delete_history": i18n.msg(
        "admin_lifecycle.action_device_delete_history", "Frame history deleted"),
    "device.rename": i18n.msg("admin_lifecycle.action_device_rename", "Frame renamed"),
    "device.reactivate": i18n.msg(
        "admin_lifecycle.action_device_reactivate", "Frame re-activated"),
    "device.co_manager_add": i18n.msg(
        "admin_lifecycle.action_device_co_manager_add", "Co-manager added"),
    "device.co_manager_remove": i18n.msg(
        "admin_lifecycle.action_device_co_manager_remove", "Co-manager removed"),
    "device.wifi_change_request": i18n.msg(
        "admin_lifecycle.action_device_wifi_change_request", "Wi-Fi change requested"),
    "device.wifi_change_cancel": i18n.msg(
        "admin_lifecycle.action_device_wifi_change_cancel", "Wi-Fi change cancelled"),
    "device.wifi_change_ack": i18n.msg(
        "admin_lifecycle.action_device_wifi_change_ack", "Refused Wi-Fi acknowledged"),
    "device.history_archive": i18n.msg(
        "admin_lifecycle.action_device_history_archive", "History archived"),
    "device.history_export": i18n.msg(
        "admin_lifecycle.action_device_history_export", "Battery history downloaded"),
    "device.health_export": i18n.msg(
        "admin_lifecycle.action_device_health_export", "Health downloaded (CSV)"),
    "device.feedback_export": i18n.msg(
        "admin_lifecycle.action_device_feedback_export", "Feedback downloaded (CSV)"),
    "device.battery_clean_since": i18n.msg(
        "admin_lifecycle.action_device_battery_clean_since", "Clean battery date recorded"),
    "user.invite": i18n.msg("admin_lifecycle.action_user_invite", "User invited"),
    "user.invitation": i18n.msg(
        "admin_lifecycle.action_user_invitation", "Invitation link"),
    "user.role": i18n.msg("admin_lifecycle.action_user_role", "Role changed"),
    "user.disable": i18n.msg("admin_lifecycle.action_user_disable", "User disabled"),
    "user.enable": i18n.msg("admin_lifecycle.action_user_enable", "User enabled"),
    "user.unlink": i18n.msg("admin_lifecycle.action_user_unlink", "Identity unlinked"),
    "user.delete": i18n.msg("admin_lifecycle.action_user_delete", "User deleted"),
    "user.names": i18n.msg("admin_lifecycle.action_user_names", "Name changed"),
    "location.add": i18n.msg("admin_lifecycle.action_location_add", "Location added"),
    "location.update": i18n.msg("admin_lifecycle.action_location_update", "Location updated"),
    "location.delete": i18n.msg("admin_lifecycle.action_location_delete", "Location deleted"),
    "airline.resolve": i18n.msg("admin_lifecycle.action_airline_resolve", "Airline named"),
    "airline.rename_manual": i18n.msg(
        "admin_lifecycle.action_airline_rename_manual", "Airline renamed"),
    "airline.artwork_delete": i18n.msg(
        "admin_lifecycle.action_airline_artwork_delete", "Airline artwork removed"),
    "airline.default_type": i18n.msg(
        "admin_lifecycle.action_airline_default_type", "Default aircraft type changed"),
    "release.install": i18n.msg(
        "admin_lifecycle.action_release_install", "Release install scheduled"),
    "release.cancel": i18n.msg(
        "admin_lifecycle.action_release_cancel", "Release install cancelled"),
    "release.recommend": i18n.msg(
        "release_policy.action_recommend", "Release promoted"),
    "release.recommend_clear": i18n.msg(
        "release_policy.action_recommend_clear", "Promotion stopped"),
    "release.pause": i18n.msg("release_policy.action_pause", "Release paused"),
    "release.resume": i18n.msg("release_policy.action_resume", "Release resumed"),
    "release.critical": i18n.msg(
        "release_policy.action_critical", "Release marked critical"),
    "release.retry": i18n.msg("release_policy.action_retry", "Frame retried"),
}

# What a self-test row shows behind its chevron: each check by name and the word it
# ended with. Both lists are closed; a stored value outside them is not shown.
_CHECK_NAMES = (
    ("wifi", i18n.msg("wifi_change.group", "Wi-Fi")),
    ("battery", i18n.msg("admin_prepare.check_battery", "Battery")),
    ("display", i18n.msg("admin_prepare.check_display", "Display")),
)
_CHECK_WORDS = {
    "ok": i18n.msg("admin_prepare.ck_ok", "Passed"),
    "failed": i18n.msg("admin_prepare.ck_fail", "Failed"),
    "confirmed": i18n.msg("admin_prepare.selftest_confirmed", "Confirmed"),
}

# (category key, label) in display order; keys are `fleet_db.AUDIT_CATEGORIES`.
CATEGORY_CHIPS = (
    ("all", i18n.msg("admin_lifecycle.chip_all", "All")),
    ("pairing", i18n.msg("admin_lifecycle.chip_pairing", "Pairing")),
    ("frames", i18n.msg("admin_lifecycle.chip_frames", "Frames")),
    ("users", i18n.msg("admin_lifecycle.chip_users", "Users")),
    ("locations", i18n.msg("admin_lifecycle.chip_locations", "Locations")),
    ("releases", i18n.msg("admin_lifecycle.chip_releases", "Releases")),
    ("failed", i18n.msg("admin_lifecycle.chip_failed", "Failed")),
)
_CHIPS_LABEL = i18n.msg("admin_lifecycle.filter_events", "Filter events")

_COUNT_MANY = i18n.msg("admin_lifecycle.n_events", "%d events")
_COUNT_ONE = i18n.msg("admin_lifecycle.one_event", "1 event")
_NO_TARGET = "-"
_COUNT_OF = i18n.msg("admin_lifecycle.n_events_of", "%d of %d events")
_COUNT_OF_ONE = i18n.msg("admin_lifecycle.one_event_of", "1 of %d events")
_SEARCH_LABEL = i18n.msg("admin_lifecycle.search_events", "Search events")
_SEARCH_PLACEHOLDER = i18n.msg(
    "admin_lifecycle.search_events_placeholder", "User, frame, action…")
_NO_MATCH_HEADING = i18n.msg("admin_lifecycle.no_event_matches_search", "No event matches “%s”")
_NO_MATCH_BODY = i18n.msg(
    "admin_lifecycle.no_event_matches_search_body",
    "Try another name, address or word, or clear the search.")
_CLEAR_SEARCH = i18n.msg("admin_lifecycle.clear_search", "Clear the search")

_EMPTY_HEADING = i18n.msg("admin_lifecycle.nothing_recorded_yet", "Nothing recorded yet")
_EMPTY_BODY = i18n.msg(
    "admin_lifecycle.actions_such_as_pairing_role_changes_and_releases",
    "Actions such as pairing, role changes and releases will appear here.")
_EMPTY_FILTER_HEADING = i18n.msg(
    "admin_lifecycle.no_events_match_this_filter", "No events match this filter")
_EMPTY_FILTER_BODY = i18n.msg(
    "admin_lifecycle.choose_all_to_see_every_event", "Choose All to see every event.")

_OLDER = i18n.msg("admin_lifecycle.older", "Older")
_NEWER = i18n.msg("admin_lifecycle.newer", "Newer")
_PAGER_LABEL = i18n.msg("admin_lifecycle.audit_pages", "Audit log pages")


class CoManagerNote(NamedTuple):
    """The person and reason of a co-manager row. `email` is the user's
    address or "" when the id is missing or unknown; `via` is the stored
    reason word, mapped through `REASON_LABELS` and never shown itself."""
    email: str
    via: str


class AuditEvent(NamedTuple):
    """One row as shown. `ts` is epoch seconds; `actor_label` and
    `actor_is_user` come from the audit row (`actor_is_user` is True when the
    row carries a user id); `target_primary` is a name, an email or "" and
    `target_id` the stored id or None."""
    ts: int
    actor_label: str
    actor_is_user: bool
    action: str
    target_primary: str
    target_id: str | None
    outcome: str
    source_ip: str | None
    note: CoManagerNote | None = None
    checks: tuple | None = None
    margins: tuple | None = None
    profiles: tuple | None = None


class AuditView(NamedTuple):
    """`total` counts the events the page lists across (those matching `query`
    when there is one); `overall` counts the category's events whether or not
    they match."""
    events: tuple
    category: str
    total: int
    page: int
    now: datetime.datetime
    query: str = ""
    overall: int = 0


def actor_text(event):
    """The Who text: a user's email, "System" for the CLI, "Frame" for a
    frame's own label."""
    if event.actor_is_user:
        return event.actor_label
    if event.actor_label == "cli":
        return i18n.t(_ACTOR_SYSTEM)
    if event.actor_label.startswith("frame:"):
        return i18n.t(_ACTOR_FRAME)
    return event.actor_label


def checks_from_detail(action, detail):
    """The (check, word) pairs of a self-test row's stored detail, in display
    order, or None for any other row and for a detail that is not exactly the
    three checks with one word each from the closed set. Nothing else stored
    in a detail is ever read."""
    if action != SELFTEST_ACTION:
        return None
    try:
        stored = json.loads(detail or "")
    except ValueError:
        return None
    names = tuple(name for name, _message in _CHECK_NAMES)
    if not isinstance(stored, dict) or set(stored) != set(names):
        return None
    if not all(isinstance(word, str) and word in _CHECK_WORDS for word in stored.values()):
        return None
    return tuple((name, stored[name]) for name in names)


def margins_from_detail(action, detail):
    """The (old, new) margins of a calibration row's stored detail, each None (the
    type's window) or four integers, or None for any other row and for a detail that
    is not exactly those two keys holding those values. Nothing else stored in a
    detail is ever read."""
    if action != CALIBRATION_ACTION:
        return None
    try:
        stored = json.loads(detail or "")
    except ValueError:
        return None
    if not isinstance(stored, dict) or set(stored) != {"old", "new"}:
        return None
    pair = tuple(_stored_margins(stored[key]) for key in ("old", "new"))
    return None if any(value is False for value in pair) else pair


def profiles_from_detail(action, detail):
    """The profile names a row records: (profile,) for a preparation that
    chose one, (old, new) for a profile change, None for any other row and
    for a preparation that chose none. Each value is normalised, so a null,
    missing or unknown value reads as plane and nothing else stored in a
    detail is ever shown."""
    if action not in (PREPARE_ACTION, frame_profile.ACTION_PROFILE):
        return None
    try:
        stored = json.loads(detail or "")
    except ValueError:
        stored = None
    if not isinstance(stored, dict):
        stored = {}
    if action == PREPARE_ACTION:
        if "profile" not in stored:
            return None
        return (frame_profile.normalise_profile(stored["profile"]),)
    return tuple(frame_profile.normalise_profile(stored.get(key)) for key in ("old", "new"))


def _stored_margins(value):
    """The four integers of a stored value, None for null, False for anything else."""
    if value is None:
        return None
    if not (isinstance(value, list) and len(value) == 4):
        return False
    for count in value:
        if isinstance(count, bool) or not isinstance(count, int) or not (
                0 <= count <= calibration_page.MAX_COUNT):
            return False
    return tuple(value)


def action_text(action):
    """The plain-language label; an unknown key gives a generic label, never
    the raw key."""
    return i18n.t(ACTION_LABELS.get(action, _ACTION_OTHER))


def target_text(event):
    """The target as one short text: its name or address, else its stored id,
    followed by the person of a co-manager row; "" when there is none."""
    parts = []
    if event.target_id is not None:
        parts.append(event.target_primary or event.target_id)
    texts = note_texts(event)
    if texts is not None and texts[0]:
        parts.append(texts[0])
    return " · ".join(parts)


def matches(event, needle):
    """Whether `needle` (already case-folded) is in what the row shows: who, the
    action, the target, its stored id, the person of a co-manager row, the source
    address or the outcome word."""
    texts = note_texts(event)
    haystack = " ".join(filter(None, (
        actor_text(event), action_text(event.action), event.target_primary,
        event.target_id, texts[0] if texts else "", event.source_ip or "",
        i18n.t(_OUTCOMES.get(event.outcome, _OUTCOME_FAILED)))))
    return needle in haystack.casefold()


def note_texts(event):
    """(person, reason) display texts of a co-manager row, or None."""
    if event.note is None:
        return None
    person = event.note.email or i18n.t(_UNKNOWN_USER)
    label = REASON_LABELS.get((event.action, event.note.via), _REASON_OTHER)
    return person, i18n.t(label)


def _when_html(event, now):
    seen = datetime.datetime.fromtimestamp(event.ts, datetime.timezone.utc)
    full = ui_time.local_clock_text(seen, now_parsed=now)
    clock = ui_time.local_clock_text(seen)
    # An older event reads "D Mon HH:MM"; the Console shows the day as a heading
    # and keeps the clock alone.
    date = full[:-len(clock)] if full != clock and full.endswith(clock) else ""
    return (
        '<span class="time-value">%s%s</span>'
        '<span class="time-value__age">%s</span>' % (
            '<span class="time-value__date">%s</span>' % _esc(date) if date else "",
            _esc(clock), ui_time.relative_time_html(seen.isoformat(), now.isoformat())))


def _exact_date_text(event):
    """"D Mon YYYY, HH:MM" in the request's zone (Europe/Paris by default), in
    the request's language."""
    local = datetime.datetime.fromtimestamp(event.ts, datetime.timezone.utc).astimezone(
        ui_time.display_zone())
    return "%d %s %d, %s" % (
        local.day, ui_time.month_abbr(local.month), local.year, local.strftime("%H:%M"))


def _target_html(event):
    if event.target_id is None:
        return '<span class="cell-primary">%s</span>' % _esc(_NO_TARGET)
    return '<span class="cell-primary">%s</span>' % _esc(
        event.target_primary or event.target_id)


def _target_id_item(event):
    """The target's stored id as an item of its own, labelled and secondary,
    only when the Target item shows a name or an address instead of it."""
    if event.target_id is None or not event.target_primary:
        return []
    return [_detail_item(
        _COL_TARGET_ID, '<span class="cell-secondary mono">%s</span>' % _esc(event.target_id),
        " audit-event__item--secondary")]


def _outcome_html(event):
    label = _OUTCOMES.get(event.outcome, _OUTCOME_FAILED)
    # Imported on use: this page loads while the navigation is still importing.
    from companion.ui import components as ui_components
    if event.outcome == "ok":
        return ui_components.pill_html(i18n.t(label), extra_class="audit-outcome--ok")
    return ui_components.pill_html(
        i18n.t(label), tone="warn", extra_class="audit-outcome--failed", dot_class="dot--error")


def _detail_item(label, value_html, extra_class=""):
    return '<div class="audit-event__item%s"><dt>%s</dt><dd>%s</dd></div>' % (
        extra_class, _t(label), value_html)


def _check_items(event):
    """One item for each check of a self-test row: its name and its word."""
    if event.checks is None:
        return []
    names = dict(_CHECK_NAMES)
    return [
        _detail_item(names[check], _esc(i18n.t(_CHECK_WORDS[word])), " audit-event__item--check")
        for check, word in event.checks]


def _margins_text(margins):
    if margins is None:
        return i18n.t(calibration_page.AUDIT_TYPE_WINDOW)
    return i18n.t(calibration_page.AUDIT_VALUES) % margins


def _margins_items(event):
    """The old and the new window of a calibration row, as plain numbers."""
    if event.margins is None:
        return []
    old, new = event.margins
    return [
        _detail_item(calibration_page.AUDIT_BEFORE, _esc(_margins_text(old)),
                     " audit-event__item--margins"),
        _detail_item(calibration_page.AUDIT_AFTER, _esc(_margins_text(new)),
                     " audit-event__item--margins")]


def _profile_items(event):
    """The profile a preparation chose, or the old and new profile of a
    change, by name."""
    if event.profiles is None:
        return []
    names = [frame_profile_text.name(profile) for profile in event.profiles]
    if len(names) == 1:
        text = names[0]
    else:
        text = i18n.t(frame_profile_text.AUDIT_CHANGE) % tuple(names)
    return [_detail_item(frame_profile_text.ROW_NAME, _esc(text), " audit-event__item--profile")]


def _detail_html(event):
    """The fields behind the chevron: target, source address, exact date,
    author and, for a co-manager row, the person and the reason."""
    items = [
        _detail_item(_COL_TARGET, _target_html(event)),
        *_target_id_item(event),
        _detail_item(_COL_FROM, '<span class="mono">%s</span>' % _esc(event.source_ip)
                     if event.source_ip else _esc(_NO_TARGET)),
        _detail_item(_COL_EXACT, _esc(_exact_date_text(event)), " audit-event__item--repeated"),
        _detail_item(_COL_AUTHOR, _esc(actor_text(event)), " audit-event__item--repeated"),
    ]
    texts = note_texts(event)
    if texts is not None:
        items.append(_detail_item(
            _COL_PERSON, '<span class="co-manager__email">%s</span>' % _esc(texts[0])))
        items.append(_detail_item(_COL_REASON, _esc(texts[1])))
    items.extend(_check_items(event))
    items.extend(_margins_items(event))
    items.extend(_profile_items(event))
    return '<dl class="audit-event__detail">%s</dl>' % "".join(items)


def _event_html(event, now, zebra=False):
    return (
        '<li class="audit-event"><details%s>'
        '<summary class="audit-event__row">'
        '<span class="audit-event__when">%s</span>'
        '<span class="audit-event__who">%s</span>'
        '<span class="audit-event__action">%s%s</span>'
        '<span class="audit-event__outcome">%s</span>%s</summary>%s</details></li>' % (
            ' class="audit-event__zebra"' if zebra else "", _when_html(event, now), _esc(actor_text(event)),
            _esc(action_text(event.action)), _target_beside_html(event), _outcome_html(event),
            icon_html("icon-chevron-right", size=16, extra_class="audit-event__chevron"),
            _detail_html(event)))


def _target_beside_html(event):
    """The target after the action, in the Console only: what the row is about is
    readable without opening it."""
    text = target_text(event)
    if not text:
        return ""
    return console_only.wrap_html("span", "audit-event__target", " · " + _esc(text))


def _local_day(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).astimezone(
        ui_time.display_zone()).date()


def _day_heading_html(day, today):
    return '<li class="audit-day" %s>%s</li>' % (
        console_only.CONSOLE_ONLY_ATTRS, _esc(ui_time.day_label(day, today)))


def _events_html(view):
    """The rows, with a heading before the first row of each local day (the
    Console shows the headings). Every second row of a day, its first included, is
    marked for the zebra tint."""
    today = view.now.astimezone(ui_time.display_zone()).date()
    parts, day, index = [], None, 0
    for event in view.events:
        event_day = _local_day(event.ts)
        if event_day != day:
            day, index = event_day, 0
            parts.append(_day_heading_html(day, today))
        parts.append(_event_html(event, view.now, zebra=index % 2 == 0))
        index += 1
    return "".join(parts)


def _table_html(view):
    heads = "".join(
        '<span class="audit-head__cell audit-head__cell--%s">%s</span>' % (name, _t(label))
        for name, label in (
            ("when", _COL_WHEN), ("who", _COL_WHO), ("action", _COL_ACTION),
            ("outcome", _COL_OUTCOME)))
    events = _events_html(view)
    return (
        '<ul class="audit-cards"><li class="audit-head" aria-hidden="true">%s</li>%s</ul>' % (
            heads, events))


def audit_href(category, page, query=""):
    """`/audit` with the non-default query values only."""
    from companion.console import routes as console_routes
    params = []
    if category != "all":
        params.append("%s=%s" % (CATEGORY_QUERY, category))
    if query:
        params.append("%s=%s" % (SEARCH_QUERY, urllib.parse.quote(query, safe="")))
    if page > 1:
        params.append("%s=%d" % (PAGE_QUERY, page))
    return console_routes.AUDIT_ROUTE + ("?" + "&".join(params) if params else "")


def _chips_html(view):
    chips = [(_esc(audit_href(key, 1, view.query)), i18n.t(label), key == view.category)
             for key, label in CATEGORY_CHIPS]
    return ui_filter.chip_links_html(
        chips, i18n.t(_CHIPS_LABEL), tabs="audit") + ui_filter.chip_links_pick_html(chips)


def _search_html(view):
    """The Console's search: a GET form of its own, carrying the chip in force, so
    the address holds both."""
    from companion.console import routes as console_routes
    carried = (
        '<input type="hidden" name="%s" value="%s">' % (CATEGORY_QUERY, _esc(view.category))
        if view.category != "all" else "")
    field = ui_filter.server_search_html(
        "audit-search", i18n.t(_SEARCH_LABEL), i18n.t(_SEARCH_PLACEHOLDER), SEARCH_QUERY,
        view.query, audit_href(view.category, 1))
    form = '<form class="audit-search" method="get" action="%s" role="search">%s%s</form>' % (
        _esc(console_routes.AUDIT_ROUTE), carried, field)
    return console_only.wrap_html("div", "audit-search-wrap", form)


def _count_html(view):
    if view.query:
        text = (i18n.t(_COUNT_OF_ONE) % view.overall if view.total == 1
                else i18n.t(_COUNT_OF) % (view.total, view.overall))
    else:
        text = i18n.t(_COUNT_ONE) if view.total == 1 else i18n.t(_COUNT_MANY) % view.total
    return '<p class="filter-bar__count" role="status">%s</p>' % _esc(text)


def _pager_html(view):
    links = []
    if view.page * PAGE_SIZE < view.total:
        links.append('<a class="text-link" rel="next" href="%s">%s</a>' % (
            _esc(audit_href(view.category, view.page + 1, view.query)), _t(_OLDER)))
    if view.page > 1:
        links.append('<a class="text-link" rel="prev" href="%s">%s</a>' % (
            _esc(audit_href(view.category, view.page - 1, view.query)), _t(_NEWER)))
    if not links:
        return ""
    return '<nav class="audit-pager" aria-label="%s">%s</nav>' % (
        _t(_PAGER_LABEL), "".join(links))


def _empty_search_html(view):
    heading = i18n.t(_NO_MATCH_HEADING) % view.query
    body = i18n.t(_NO_MATCH_BODY)
    clear = '<a class="text-link" href="%s">%s</a>' % (
        _esc(audit_href(view.category, 1)), _t(_CLEAR_SEARCH))
    return ui_filter.filter_empty_html(heading, body, clear, "")


def render(view):
    """The Audit log page body (the shell supplies header and sub-nav)."""
    parts = ['<div class="audit-toolbar">%s%s</div>' % (_chips_html(view), _search_html(view)),
             _count_html(view)]
    if not view.events:
        if view.query:
            parts.append(_empty_search_html(view))
        elif view.category == "all":
            parts.append(_ui().empty_state(
                i18n.t(_EMPTY_HEADING), i18n.t(_EMPTY_BODY), compact=True))
        else:
            parts.append(_ui().empty_state(
                i18n.t(_EMPTY_FILTER_HEADING), i18n.t(_EMPTY_FILTER_BODY)))
            parts[-1] = parts[-1].replace(
                'class="empty-state"', 'class="empty-state empty-state--filter"', 1)
    else:
        parts.append(_table_html(view))
        parts.append(_pager_html(view))
    return "".join(parts)
