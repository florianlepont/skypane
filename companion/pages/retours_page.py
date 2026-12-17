# SPDX-License-Identifier: AGPL-3.0-only
"""The Console "Feedback" pages: the list of tester messages and one message
with the frame state it was sent with.

Both pages share the Fleet page's layout: a list column (a head with the
title and the ⋮ download menu, then the rows) and, from 1200px, a pane beside
it showing either a "Select a message" placeholder or the open message, on a
Fleet frame page's margins. Below 1200px the list page shows the list alone
and a message page the message alone.

Pure markup: it takes a `ListView` or a `DetailView` and reads nothing else.
Security invariants:
- The message, the sender's names and e-mail and the frame name are tester
  or account text: every one is escaped, the message sits in a pre-wrap
  block as plain text, and nothing in it is ever turned into a link.
- The stored frame state is parsed against a closed list of keys with a
  type check on each value; any other key is ignored, so no network or
  location row can exist.
- The list never shows the message itself, only who sent it, when and for
  which frame.
"""
import datetime
import json
from typing import NamedTuple, Optional
from urllib.parse import quote

from companion import i18n
from companion.ui import console_only, entity_list, filter as ui_filter, groups as ui_groups, time as ui_time
from companion.ui.base import escape_html as _esc
from companion.ui.base import icon_html
from companion.ui.base import lazy_ui_components as _ui
from server import feedback

FEEDBACK_ROUTE = "/console/feedback"
DETAIL_PREFIX = FEEDBACK_ROUTE + "/"
DONE_SUFFIX = "/done"
UNREAD_SUFFIX = "/unread"
REOPEN_SUFFIX = "/reopen"
FRAME_QUERY = "frame"
PAGE_QUERY = "page"
PAGE_SIZE = feedback.PAGE_SIZE
FLEET_FRAME_HREF = "/fleet?frame=%s"
# The feedback CSV download (companion/console/csv_export.py serves it).
# Outside FEEDBACK_ROUTE + "/": every path there is a message page.
FEEDBACK_CSV_ROUTE = "/console/export/feedback.csv"

TITLE = i18n.msg("retours.title", "Feedback")
UNREAD_HIDDEN = i18n.msg("retours.unread_hidden", ", %d unread")
DONE_TOAST = i18n.msg("retours.done_toast", "Marked as done")

_STATE_WORDS = {
    feedback.UNREAD: i18n.msg("retours.state_unread", "Unread"),
    feedback.READ: i18n.msg("retours.state_read", "Read"),
    feedback.DONE: i18n.msg("retours.state_done", "Done"),
}
_STATE_DOTS = {
    feedback.UNREAD: "retours-dot--unread",
    feedback.READ: "dot--hollow",
    feedback.DONE: "dot--ok",
}

_SELECT_TITLE = i18n.msg("retours.select_title", "Select a message")
_SELECT_HINT = i18n.msg("retours.select_hint", "Choose a message in the list to read it.")
_EMPTY_TITLE = i18n.msg("retours.empty_title", "No feedback yet")
_EMPTY_HINT = i18n.msg(
    "retours.empty_hint", "Feedback sent from a frame's Home will arrive here.")
_EMPTY_FILTER = i18n.msg("retours.empty_filter", "No feedback for this frame.")
_ALL_FRAMES = i18n.msg("retours.all_frames", "All frames")
_FRAME_FILTER = i18n.msg("retours.frame_filter", "Frame")
_UNAVAILABLE = i18n.msg(
    "retours.unavailable", "Feedback unavailable right now. Reload the page.")
_TODAY = i18n.msg("admin_lifecycle.day_today", "Today")
_YESTERDAY = i18n.msg("admin_lifecycle.day_yesterday", "Yesterday")
_OLDER = i18n.msg("admin_lifecycle.older", "Older")
_NEWER = i18n.msg("admin_lifecycle.newer", "Newer")
_PAGER_LABEL = i18n.msg("retours.pages", "Feedback pages")
_LIST_LABEL = i18n.msg("retours.list_label", "Feedback received")

_SECTION_MESSAGE = i18n.msg("retours.section_message", "Message")
_SECTION_STATE = i18n.msg("retours.section_state", "Frame state when sent")
_ROW_FRAME = i18n.msg("retours.row_frame", "Frame")
_ROW_SENT_BY = i18n.msg("retours.row_sent_by", "Sent by")
_ROW_BATTERY = i18n.msg("retours.row_battery", "Battery")
_ROW_LAST_CONTACT = i18n.msg("retours.row_last_contact", "Last contact")
_ROW_SOFTWARE = i18n.msg("retours.row_software", "Software version")
_ROW_PROBLEMS = i18n.msg("retours.row_problems", "Recent problems")
_BATTERY_VALUE = i18n.msg("retours.battery_value", "%d %%")
_PROBLEMS_NONE = i18n.msg("retours.problems_none", "None")
_CRASH_ONE = i18n.msg("retours.crash_one", "1 crash")
_CRASH_MANY = i18n.msg("retours.crash_many", "%d crashes")
_WAKE_ONE = i18n.msg("retours.failed_wake_one", "1 failed wake")
_WAKE_MANY = i18n.msg("retours.failed_wake_many", "%d failed wakes")
_IN_24H = i18n.msg("retours.in_24h", "%s in 24 h")
_UPDATE_FAILED = i18n.msg("retours.update_failed", "Update failed")

_MARK_DONE = i18n.msg("retours.mark_done", "Mark as done")
_MORE_ACTIONS = i18n.msg("retours.more_actions", "More actions")
_MARK_UNREAD = i18n.msg("retours.mark_unread", "Mark as unread")
_REOPEN = i18n.msg("retours.reopen", "Reopen feedback")
_OPEN_FRAME = i18n.msg("retours.open_frame", "Open the frame")
_DOWNLOAD_FEEDBACK = i18n.msg("retours.download_csv", "Download feedback (CSV)")
_SEP = " \u00b7 "


class ListView(NamedTuple):
    """One page of the list. `frames` are the (id, name) choices of the frame
    filter, `frame` the id in force (None for every frame), `now` epoch
    seconds; `failed` is True when the store could not be read."""
    rows: tuple
    total: int
    page: int
    frame: Optional[str]
    frames: tuple
    now: int
    failed: bool = False
    current_id: Optional[int] = None


class DetailView(NamedTuple):
    """One message (a `feedback.FeedbackRow`), whether its frame still exists,
    the list shown beside it from 1200px, and `now` in epoch seconds."""
    row: object
    frame_exists: bool
    listing: ListView
    now: int


def detail_path(feedback_id, suffix=""):
    return "%s%d%s" % (DETAIL_PREFIX, feedback_id, suffix)


def list_href(frame=None, page=1):
    """The list address with the non-default query values only."""
    params = []
    if frame:
        params.append("%s=%s" % (FRAME_QUERY, quote(frame, safe="")))
    if page > 1:
        params.append("%s=%d" % (PAGE_QUERY, page))
    return FEEDBACK_ROUTE + ("?" + "&".join(params) if params else "")


def sender_name(row):
    """"First Last", or the e-mail when the account has no name."""
    name = " ".join(part for part in (row.first_name.strip(), row.last_name.strip()) if part)
    return name or row.email


def frame_label(row):
    return row.frame_name or row.device_id


def _iso(epoch):
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat()


def state_html(status):
    """The state dot (decorative) and its word."""
    status = status if status in _STATE_WORDS else feedback.READ
    return '<span class="retours-state"><span class="dot %s" aria-hidden="true"></span>%s</span>' % (
        _STATE_DOTS[status], _esc(i18n.t(_STATE_WORDS[status])))


def _local(epoch):
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).astimezone(
        ui_time.display_zone())


def _day_label(day, today):
    date = "%d %s" % (day.day, ui_time.month_abbr(day.month))
    if day == today:
        return "%s · %s" % (i18n.t(_TODAY), date)
    if day == today - datetime.timedelta(days=1):
        return "%s · %s" % (i18n.t(_YESTERDAY), date)
    return date if day.year == today.year else "%s %d" % (date, day.year)


def _date_text(epoch):
    """"17 Dec 2026, 14:32" in the display zone."""
    moment = _local(epoch)
    return "%d %s %d, %s" % (
        moment.day, ui_time.month_abbr(moment.month), moment.year, moment.strftime("%H:%M"))


def row_html(row, now, zebra, current):
    """One message as a list row: the sender, then its state, frame and age."""
    unread = row.status == feedback.UNREAD
    caption = "%s%s%s%s%s" % (
        state_html(row.status), _SEP, _esc(frame_label(row)), _SEP,
        ui_time.relative_time_html(_iso(row.created_at), _iso(now), with_title=True))
    css = "retours-row" + (" retours-row--unread" if unread else "") + (
        " retours-row--zebra" if zebra else "") + (" retours-row--current" if current else "")
    html = ui_groups.row(
        label=sender_name(row), detail_html=caption, href=detail_path(row.id), extra_class=css)
    if current:
        html = html.replace('class="row__main"', 'class="row__main" aria-current="page"', 1)
    return html


def _rows_html(view):
    """The rows under a heading per local day; every second row of a day, its
    first included, carries the zebra tint."""
    today = _local(view.now).date()
    parts, day, index = [], None, 0
    for row in view.rows:
        row_day = _local(row.created_at).date()
        if row_day != day:
            day, index = row_day, 0
            parts.append('<li class="retours-day">%s</li>' % _esc(_day_label(day, today)))
        parts.append(row_html(row, view.now, index % 2 == 0, row.id == view.current_id))
        index += 1
    return '<ul class="group retours-list" aria-label="%s">%s</ul>' % (
        _esc(i18n.t(_LIST_LABEL)), "".join(parts))


def _pager_html(view):
    links = []
    if view.page * PAGE_SIZE < view.total:
        links.append('<a class="text-link" rel="next" href="%s">%s</a>' % (
            _esc(list_href(view.frame, view.page + 1)), _esc(i18n.t(_OLDER))))
    if view.page > 1:
        links.append('<a class="text-link" rel="prev" href="%s">%s</a>' % (
            _esc(list_href(view.frame, view.page - 1)), _esc(i18n.t(_NEWER))))
    if not links:
        return ""
    return '<nav class="retours-pager" aria-label="%s">%s</nav>' % (
        _esc(i18n.t(_PAGER_LABEL)), "".join(links))


def _frame_choice_text(view):
    for device_id, name in view.frames:
        if device_id == view.frame:
            return name or device_id
    return i18n.t(_ALL_FRAMES)


def _filter_html(view):
    """The frame filter, only when two frames or more have feedback: a menu of
    links from 960px, the native list over one "Frame / All frames ›" row
    below (a GET form, with a submit button for a browser without scripts)."""
    if len(view.frames) < 2:
        return ""
    choices = [(None, i18n.t(_ALL_FRAMES))] + [
        (device_id, name or device_id) for device_id, name in view.frames]
    items = "".join(
        '<a class="row-menu__item"%s href="%s">%s</a>' % (
            ' aria-current="true"' if device_id == view.frame else "",
            _esc(list_href(device_id)), _esc(text))
        for device_id, text in choices)
    current = _frame_choice_text(view)
    menu = (
        '<details class="row-menu retours-filter__menu"><summary class="filter-chip '
        'retours-filter__chip"><span class="filter-chip__box"><span class="filter-chip__text">'
        '%s</span></span></summary><div class="row-menu__panel">%s</div></details>') % (
        _esc(current), items)
    options = "".join(
        '<option value="%s"%s>%s</option>' % (
            _esc(device_id or ""), " selected" if device_id == view.frame else "", _esc(text))
        for device_id, text in choices)
    label = _esc(i18n.t(_FRAME_FILTER))
    pick = (
        '<form class="retours-filter__form" method="get" action="%s">'
        '<div class="filter-pick retours-filter__pick">'
        '<span class="filter-pick__label" aria-hidden="true">%s</span>'
        '<span class="filter-pick__value" aria-hidden="true">%s</span>'
        '<select class="filter-pick__select" name="%s" aria-label="%s" '
        'data-pick-submit>%s</select>%s</div>'
        '<noscript><button type="submit" class="btn btn--secondary retours-filter__submit">'
        '%s</button></noscript></form>') % (
        _esc(FEEDBACK_ROUTE), label, _esc(current), FRAME_QUERY, label, options,
        icon_html("icon-chevron-right", 16, "filter-pick__chevron"),
        _esc(i18n.t(ui_filter.SHOW_LABEL)))
    return '<div class="retours-filter">%s%s</div>' % (
        console_only.wrap_html("div", "retours-filter__desktop", menu), pick)


def _caption_html(text):
    return '<p class="retours-caption text-hint">%s</p>' % text


def _has_messages(view):
    """True when at least one message is kept (`frames` lists every frame
    with one, whatever the frame filter)."""
    return not view.failed and bool(view.frames)


def _placeholder_html(title_msg, hint_msg, tag="h1", extra_class=""):
    """The Fleet page's neutral pane: the message icon in a halo, a short
    heading and one muted line. `tag` is the heading's element: the pane's is
    the page's `<h1>` on a wide screen, the inline copy under the list title an
    `<h2>`."""
    return (
        '<div class="fleet-empty retours-empty%s"><div class="empty-state__halo '
        'fleet-empty__halo">%s</div><%s class="fleet-empty__title">%s</%s>'
        '<p class="fleet-empty__hint">%s</p></div>') % (
            " " + extra_class if extra_class else "", icon_html("icon-message", 28), tag,
            _esc(i18n.t(title_msg)), tag, _esc(i18n.t(hint_msg)))


def list_body_html(view):
    """The list column's body: the filter, the rows and the pager, or the
    caption or placeholder that stands in for them."""
    if view.failed:
        return _caption_html(_esc(i18n.t(_UNAVAILABLE)))
    if not view.rows:
        if view.frame:
            return _filter_html(view) + _caption_html('%s <a class="text-link" href="%s">%s</a>' % (
                _esc(i18n.t(_EMPTY_FILTER)), _esc(FEEDBACK_ROUTE), _esc(i18n.t(_ALL_FRAMES))))
        return _placeholder_html(_EMPTY_TITLE, _EMPTY_HINT, "h2", "retours-empty--inline")
    return _filter_html(view) + _rows_html(view) + _pager_html(view)


def _heading_html(landing):
    """The list's title. Beside a message it is an `<h2>`. On the list page a
    phone shows it as the page's `<h1>`; a wide screen shows the pane's heading
    as the `<h1>` and the list's title as an `<h2>`."""
    text = _esc(i18n.t(TITLE))
    if not landing:
        return '<h2 class="fleet-list__heading">%s</h2>' % text
    return (
        '<h1 class="fleet-list__heading fleet-list__heading--narrow">%s</h1>'
        '<h2 class="fleet-list__heading fleet-list__heading--wide">%s</h2>' % (text, text))


def list_column_html(view, landing):
    """The list column: a head with the title and, when a message is kept,
    the ⋮ download menu on the same line, then the body."""
    actions = list_actions_html() if _has_messages(view) else ""
    return (
        '<div class="fleet-list retours-listing"><div class="fleet-list__head">'
        '<div class="fleet-list__title">%s<div class="fleet-list__actions">%s</div></div></div>'
        '<div class="fleet-list__body">%s</div></div>') % (
            _heading_html(landing), actions, list_body_html(view))


def _split(mode, list_html, main_html):
    """The list and the main column side by side from 1200px, with the Fleet
    page's classes. Below 1200px "list" shows the list alone and any other
    mode the main column alone."""
    return (
        '<div class="fleet-split retours-split" data-fleet-mode="%s">'
        '<div class="fleet-split__list retours-split__list">%s</div>'
        '<div class="fleet-split__main retours-split__main">%s</div></div>') % (
            mode, list_html, main_html)


def list_actions_html():
    """The list head's ⋮ menu; its one item downloads every kept message
    as CSV, whatever the frame filter."""
    return entity_list.row_menu_html(
        i18n.t(_MORE_ACTIONS),
        ((i18n.t(_DOWNLOAD_FEEDBACK), FEEDBACK_CSV_ROUTE, False, "icon-download"),),
        extra_class="export-menu")


def render_list(view):
    """The list page: the list column and, from 1200px, the placeholder pane
    ("No feedback yet" when nothing is kept, "Select a message" otherwise)."""
    if not view.failed and not view.frame and not view.frames:
        pane = _placeholder_html(_EMPTY_TITLE, _EMPTY_HINT)
    else:
        pane = _placeholder_html(_SELECT_TITLE, _SELECT_HINT)
    return _split("list", list_column_html(view, landing=True), pane)


# ---- detail ---------------------------------------------------------------


def _int_value(state, key):
    value = state.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_state(state_json):
    """The known keys of a stored frame state, each typed; anything else in
    the text is ignored. An unreadable text reads as an empty state."""
    try:
        raw = json.loads(state_json or "{}")
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    version = raw.get("firmware_version")
    return {
        "battery_percent": _int_value(raw, "battery_percent"),
        "last_checkin_at": _int_value(raw, "last_checkin_at"),
        "firmware_version": version if isinstance(version, str) and version else None,
        "crashes_24h": _int_value(raw, "crashes_24h"),
        "failed_wakes_24h": _int_value(raw, "failed_wakes_24h"),
        "update_failed": raw.get("update_failed") is True,
    }


def _count_text(count, one, many):
    return i18n.t(one) if count == 1 else i18n.t(many) % count


def problems_text(state):
    """"None", "1 crash, 2 failed wakes in 24 h", "Update failed"...; None
    when nothing about problems was known when the message was sent."""
    crashes, wakes = state["crashes_24h"], state["failed_wakes_24h"]
    if crashes is None and wakes is None and not state["update_failed"]:
        return None
    counted = []
    if crashes:
        counted.append(_count_text(crashes, _CRASH_ONE, _CRASH_MANY))
    if wakes:
        counted.append(_count_text(wakes, _WAKE_ONE, _WAKE_MANY))
    parts = [i18n.t(_IN_24H) % ", ".join(counted)] if counted else []
    if state["update_failed"]:
        parts.append(i18n.t(_UPDATE_FAILED))
    return ", ".join(parts) if parts else i18n.t(_PROBLEMS_NONE)


def _sent_by_html(row):
    name = sender_name(row)
    if name == row.email:
        return _esc(name)
    return '<span class="retours-name">%s</span><span class="retours-email">%s</span>' % (
        _esc(name), _esc(row.email))


def _state_rows_html(view):
    row, state = view.row, parse_state(view.row.state_json)
    rows = [ui_groups.row(
        i18n.t(_ROW_FRAME), value_html=_esc(frame_label(row)),
        href=FLEET_FRAME_HREF % row.device_id if view.frame_exists else "")]
    rows.append(ui_groups.row(
        i18n.t(_ROW_SENT_BY), value_html='<span class="retours-sender">%s</span>' % (
            _sent_by_html(row)), extra_class="retours-row--sender"))
    if state["battery_percent"] is not None:
        rows.append(ui_groups.row(
            i18n.t(_ROW_BATTERY), value_html=_esc(i18n.t(_BATTERY_VALUE) % state["battery_percent"])))
    if state["last_checkin_at"] is not None:
        rows.append(ui_groups.row(i18n.t(_ROW_LAST_CONTACT), value_html=ui_time.relative_time_html(
            _iso(state["last_checkin_at"]), _iso(view.now), with_title=True)))
    if state["firmware_version"]:
        rows.append(ui_groups.row(
            i18n.t(_ROW_SOFTWARE), value_html=_esc(state["firmware_version"])))
    problems = problems_text(state)
    if problems:
        rows.append(ui_groups.row(i18n.t(_ROW_PROBLEMS), value_html=_esc(problems)))
    return ui_groups.group(
        "".join(rows), i18n.t(_SECTION_STATE), "retours-state-heading",
        extra_class="retours-section retours-facts")


def _post_item_html(feedback_id, suffix, icon_id, label):
    return (
        '<form method="post" action="%s" class="retours-menu__form">%s'
        '<button type="submit" class="row-menu__item">%s%s</button></form>' % (
            _esc(detail_path(feedback_id, suffix)), _ui().csrf_field(),
            icon_html(icon_id), _esc(i18n.t(label))))


def _menu_html(view):
    row = view.row
    items = ""
    if row.status in (feedback.READ, feedback.DONE):
        items += _post_item_html(row.id, UNREAD_SUFFIX, "icon-undo", _MARK_UNREAD)
    if row.status == feedback.DONE:
        items += _post_item_html(row.id, REOPEN_SUFFIX, "icon-undo", _REOPEN)
    if view.frame_exists:
        items += '<a class="row-menu__item" href="%s">%s%s</a>' % (
            _esc(FLEET_FRAME_HREF % row.device_id), icon_html("icon-device"),
            _esc(i18n.t(_OPEN_FRAME)))
    if not items:
        return ""
    return (
        '<details class="row-menu retours-menu"><summary class="row-menu__toggle" '
        'aria-label="%s" title="%s">%s</summary><div class="row-menu__panel">%s</div></details>' % (
            _esc(i18n.t(_MORE_ACTIONS)), _esc(i18n.t(_MORE_ACTIONS)),
            icon_html("icon-more-vertical", size=20), items))


def _done_html(row):
    if row.status == feedback.DONE:
        return ""
    return (
        '<form method="post" action="%s" class="retours-done">%s'
        '<button type="submit" class="btn btn--secondary retours-done__button">%s%s</button>'
        '</form>' % (
            _esc(detail_path(row.id, DONE_SUFFIX)), _ui().csrf_field(),
            icon_html("icon-check", 16), _esc(i18n.t(_MARK_DONE))))


def _detail_head_html(view):
    row = view.row
    caption = "%s%s%s%s%s" % (
        state_html(row.status), _SEP, _esc(frame_label(row)), _SEP,
        _esc(_date_text(row.created_at)))
    back = (
        '<a class="fleet-back retours-back" href="%s" data-compact-label="%s">%s<span>%s</span></a>'
        % (_esc(FEEDBACK_ROUTE), _esc(i18n.t(TITLE)), icon_html("icon-chevron-left", 16),
           _esc(i18n.t(TITLE))))
    return (
        '%s<header class="fleet-head retours-head"><div class="fleet-head__text retours-head__text">'
        '<h1 class="fleet-head__title retours-head__title">%s</h1>'
        '<p class="retours-head__caption">%s</p></div>'
        '<div class="retours-head__actions">%s%s</div></header>' % (
            back, _esc(sender_name(row)), caption, _done_html(row), _menu_html(view)))


def render_detail(view):
    """One message: the header, then the Message section and the frame state
    when sent; from 1200px the list column stays beside it with the message's
    row current."""
    message = (
        '<section class="group-block retours-section" aria-labelledby="retours-message-heading">'
        '%s<div class="retours-message">%s</div></section>' % (
            ui_groups.section_label(i18n.t(_SECTION_MESSAGE), "retours-message-heading"),
            _esc(view.row.message)))
    main = '%s<div class="fleet-blocks retours-blocks">%s%s</div>' % (
        _detail_head_html(view), message, _state_rows_html(view))
    return _split("message", list_column_html(view.listing, landing=False), main)
