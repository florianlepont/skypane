# SPDX-License-Identifier: AGPL-3.0-only
"""The Fleet page's list of frames, the frame switch and the pages of a pending
or retired frame.

Pure markup built from the `FleetView` rows: the list shows live frames, then
pending and retired ones, each as a link to `/fleet?frame=<id>`; a pending or
retired frame opens its own page with only its useful action and never appears
on another frame's page. The switch is a bounded chip row (a phone) that starts
with "All frames". Every dynamic part is escaped.
"""
import datetime

from companion import frame_attention, frame_status, i18n
from companion.ui import console_only, entity_list
from companion.ui import (
    components as ui_components, filter as ui_filter, groups as ui_groups, modal as ui_modal,
    time as ui_time)
from companion.pages import fleet_page, pair_console_page, prepare_page
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html

FRAME_HREF_PREFIX = "/fleet?frame="
LIST_HREF = "/fleet"
SEARCH_FROM = 8
CHIP_LIMIT = 8
SEARCH_ID = "fleet-frame-search"
# The health CSV download (companion/console/csv_export.py serves it).
HEALTH_CSV_ROUTE = "/fleet/export/health.csv"

_FRAMES = i18n.msg("nav.fleet", "Fleet")
_MORE_ACTIONS = i18n.msg("admin_fleet.more_actions", "More actions")
_DOWNLOAD_HEALTH = i18n.msg("admin_fleet.download_health_csv", "Download health (CSV)")
_GROUP_ATTENTION = i18n.msg("admin_fleet.group_attention", "Needs attention")
_GROUP_LIVE = i18n.msg("admin_fleet.group_live", "Live")
_GROUP_PENDING = i18n.msg("admin_fleet.group_pending", "Waiting to be paired")
_GROUP_RETIRED = i18n.msg("admin_fleet.group_retired", "Retired")
_SEARCH = i18n.msg("admin_fleet.search_frames", "Search %d frames")
_ALL_FRAMES = i18n.msg("admin_fleet.all_frames_n", "All frames (%d)")
_NO_MATCH = i18n.msg("admin_fleet.no_frame_found", "No frame found")
_SWITCH_ARIA = i18n.msg("nav.frame_strip_aria", "Your frames")
_RETIRED_ON = i18n.msg("admin_fleet.retired_on", "Retired %s")
_BELONGED_TO = i18n.msg("admin_fleet.belonged_to", "Belonged to %s")
_CODE_SHOWN = i18n.msg("admin_fleet.code_shown_ago", "Code shown %s")
_PAIR_HEADING = i18n.msg("admin_fleet.pair_heading", "Pair")
_PAIR_ROW = i18n.msg("admin_fleet.pair_row", "Pair the frame")
_PAIR_DETAIL = i18n.msg("admin_fleet.pair_detail", "Choose its hardware and its owner.")
_REACTIVATE_ROW = i18n.msg("admin_fleet.reactivate_row", "Re-activate the frame")
_REACTIVATE_DETAIL = i18n.msg(
    "admin_fleet.reactivate_detail", "It will show its code at its next wake.")


# One message per attention reason: (singular, plural); a reason whose
# number is not a count has one message for both.
_REASON_UPDATE_FAILED = i18n.msg("admin_fleet.reason_update_failed", "Update failed")
_REASON_CRASH = i18n.msg("admin_fleet.reason_crash_one", "1 crash in 24 h")
_REASON_CRASHES = i18n.msg("admin_fleet.reason_crash_many", "%d crashes in 24 h")
_REASON_FAILED_WAKE = i18n.msg("admin_fleet.reason_failed_wake_one", "1 failed wake in 24 h")
_REASON_FAILED_WAKES = i18n.msg(
    "admin_fleet.reason_failed_wake_many", "%d failed wakes in 24 h")
_REASON_MISSED = i18n.msg("admin_fleet.reason_missed", "%d missed check-ins in a row")
_REASON_NO_CONTACT_HOUR = i18n.msg(
    "admin_fleet.reason_no_contact_hour", "No contact for 1 h")
_REASON_NO_CONTACT_HOURS = i18n.msg(
    "admin_fleet.reason_no_contact_hours", "No contact for %d h")
_REASON_NO_CONTACT = i18n.msg("admin_fleet.reason_no_contact_one", "No contact for 1 day")
_REASON_NO_CONTACTS = i18n.msg(
    "admin_fleet.reason_no_contact_many", "No contact for %d days")
_REASON_LOW_BATTERY = i18n.msg("admin_fleet.reason_low_battery", "Battery at %d%%")
_REASON_BATTERY_DROP = i18n.msg(
    "admin_fleet.reason_battery_drop", "Battery: −%d points a day")
# Not a message: the same in every language.
_REASON_MORE = "%s · +%d"
_REASON_MESSAGES = {
    frame_attention.UPDATE_FAILED: (_REASON_UPDATE_FAILED, _REASON_UPDATE_FAILED),
    frame_attention.CRASH: (_REASON_CRASH, _REASON_CRASHES),
    frame_attention.FAILED_WAKE: (_REASON_FAILED_WAKE, _REASON_FAILED_WAKES),
    frame_attention.NO_CONTACT: (_REASON_NO_CONTACT, _REASON_NO_CONTACTS),
    frame_attention.NO_CONTACT_HOURS: (_REASON_NO_CONTACT_HOUR, _REASON_NO_CONTACT_HOURS),
    frame_attention.MISSED: (_REASON_MISSED, _REASON_MISSED),
    frame_attention.LOW_BATTERY: (_REASON_LOW_BATTERY, _REASON_LOW_BATTERY),
    frame_attention.BATTERY_DROP: (_REASON_BATTERY_DROP, _REASON_BATTERY_DROP),
}


def reason_text(reason):
    """One attention reason in the request language."""
    one, many = _REASON_MESSAGES[reason.code]
    text = i18n.t(one if reason.n == 1 else many)
    return text % reason.n if "%d" in text else text


def attention_line(row):
    """The reason line of a frame in the attention group: its first reason,
    then " · +N" when it has more; "" for a frame with none."""
    if not row.attention:
        return ""
    first = reason_text(row.attention[0])
    more = len(row.attention) - 1
    return _REASON_MORE % (first, more) if more else first


def _attention_dot_html(row):
    """The dot of a frame in the attention group: red when the frame itself
    misbehaved (failed update, crash, failed wake) or its status is red
    (no contact), amber otherwise. Its
    word stays the frame's status word, so a frame reads the same word on
    every page; the reason is the row's visible caption."""
    # Imported on use, page_context first, as frame_status.status_dot_html does.
    import companion.page_context  # noqa: F401
    from companion.ui.components import status_dot
    word = _status_word(row)
    red = (row.attention[0].severity == frame_attention.SEVERITY_ERROR
           or frame_status.frame_status(row).dot_state == frame_status.STATUS_ERROR)
    state = frame_status.STATUS_ERROR if red else frame_status.STATUS_WARN
    markup = status_dot(state, word, title=word, visually_hide_label=True)
    return markup.replace(
        '<span class="dot ', '<span role="img" aria-label="%s" class="dot ' % _esc(word), 1)


def frame_href(frame_id):
    return FRAME_HREF_PREFIX + frame_id


def find_row(view, frame_id):
    """The row of `view` with id `frame_id`, whatever its kind, or None. The
    id comes from the request and is only compared, never used as a path."""
    return next((r for r in view.rows if r.frame_id == frame_id), None)


def live_rows(view):
    return [r for r in view.rows if r.kind == fleet_page.KIND_LIVE]


def _status_word(row):
    return i18n.t(frame_status.frame_status(row).word)


def _seen(row, view):
    from companion.ui import shell as ui_shell
    if row.kind != fleet_page.KIND_LIVE or row.last_seen is None:
        return ""
    return ui_shell.seen_text(row, view.now.timestamp())


def _retired_day(row, now):
    """The day a retired frame was retired as "12 Oct" (the year is added when
    it is not the current one), on the request's clock (Paris by default); "" without a
    stored date."""
    if row.retired_at is None:
        return ""
    try:
        local = datetime.datetime.fromtimestamp(row.retired_at, ui_time.display_zone())
    except (OverflowError, OSError, ValueError):
        return ""
    day = "%d %s" % (local.day, ui_time.month_abbr(local.month))
    if local.year != now.astimezone(ui_time.display_zone()).year:
        day += " %d" % local.year
    return day


def _row_detail(row, view):
    """The second line of a row: status and owner for a live frame; for a
    retired frame its owner and retirement day; for a pending frame how long
    ago its code was shown. A row without the stored moment keeps the plain
    wording (Formerly owner, Waiting for pairing)."""
    owner = fleet_page.owner_line(row)
    if row.kind == fleet_page.KIND_LIVE:
        return "%s · %s" % (_status_word(row), owner) if row.owner_email else _status_word(row)
    if row.kind == fleet_page.KIND_PENDING and row.code_issued_at is not None:
        age = ui_time.relative_age_text(view.now.timestamp() - row.code_issued_at)
        return i18n.t(_CODE_SHOWN) % age
    day = _retired_day(row, view.now) if row.kind == fleet_page.KIND_RETIRED else ""
    if day:
        retired = i18n.t(_RETIRED_ON) % day
        return "%s · %s" % (row.owner_email, retired) if row.owner_email else retired
    return owner


def _row_detail_html(row, view):
    """`_row_detail` as markup. A live frame's status word (and its separator) sit in a
    `.fleet-frame-state` span carrying the status key, so the Console can clip the word of an
    Online frame (its dot already says it) while every other status stays visible and the
    whole sentence stays in the accessibility tree. The text is the same as `_row_detail`."""
    if row.kind == fleet_page.KIND_RETIRED and row.owner_email and _retired_day(row, view.now):
        retired = i18n.t(_RETIRED_ON) % _retired_day(row, view.now)
        return '<span class="fleet-frame-owner">%s · </span>%s' % (_esc(row.owner_email), _esc(retired))
    if row.kind != fleet_page.KIND_LIVE:
        return _esc(_row_detail(row, view))
    if row.attention:
        line = _esc(attention_line(row))
        return '<span class="fleet-frame-state" data-status="attention" title="%s">%s</span>' % (
            line, line)
    status = frame_status.frame_status(row)
    separator = '<span class="fleet-frame-separator"> · </span>' if row.owner_email else ""
    owner = (
        '<span class="fleet-frame-owner">%s</span>' % _esc(fleet_page.owner_line(row))
        if row.owner_email else "")
    return '<span class="fleet-frame-state" data-status="%s">%s%s</span>%s' % (
        _esc(status.key), _esc(i18n.t(status.word)), separator, owner)


def _row_item(row, view, selected_id, zebra=False):
    """One frame as a list row: status dot, name, owner and status word, the
    last-seen word and a chevron; the whole row is a link. `zebra` marks every
    second row of the whole list, across its groups, for the zebra tint."""
    name = fleet_page.display_name(row)
    current = row.frame_id == selected_id
    flagged = bool(row.attention)
    word = ("%s %s" % (_status_word(row), attention_line(row))) if flagged else _status_word(row)
    item = ui_groups.row(
        name, detail_html=_row_detail_html(row, view), value_html=_esc(_seen(row, view)),
        href=frame_href(row.frame_id),
        lead_html=_attention_dot_html(row) if flagged else frame_status.status_dot_html(row),
        extra_class="fleet-frame-row" + (" is-selected" if current else "") + (
            " fleet-frame-row--zebra" if zebra else "") + (
            " fleet-frame-row--attention" if flagged else ""),
        attrs='data-filter-text="%s"' % _esc(
            ("%s %s %s" % (name, row.owner_email or "", word)).lower()))
    if current:
        item = item.replace('<a class="row__main"', '<a class="row__main" aria-current="page"', 1)
    return item


def _group(label_msg, rows, view, selected_id, slug, first=0):
    """One group of the list; `first` is the list-wide position of its first row, so the
    zebra tint runs on across groups."""
    if not rows:
        return ""
    return ui_groups.group(
        "".join(_row_item(r, view, selected_id, (first + i) % 2 == 1)
                for i, r in enumerate(rows)),
        label="%s · %d" % (i18n.t(label_msg), len(rows)),
        label_id="fleet-list-" + slug, extra_class="fleet-list-group",
        attrs="data-filter-day-group")


def _heading_html(landing):
    """The list's title. Beside a frame it is an `<h2>`. On the landing view a
    phone shows it as the page's `<h1>`; a wide screen shows the neutral pane's
    heading as the `<h1>` and the list's title as an `<h2>`."""
    text = _t(_FRAMES)
    if not landing:
        return '<h2 class="fleet-list__heading">%s</h2>' % text
    return (
        '<h1 class="fleet-list__heading fleet-list__heading--narrow">%s</h1>'
        '<h2 class="fleet-list__heading fleet-list__heading--wide">%s</h2>' % (text, text))


def _export_menu_html():
    """The header's ⋮ menu; its one item downloads the health CSV."""
    return entity_list.row_menu_html(
        i18n.t(_MORE_ACTIONS),
        ((i18n.t(_DOWNLOAD_HEALTH), HEALTH_CSV_ROUTE, False, "icon-download"),),
        extra_class="export-menu")


def list_panel_html(view, selected_id="", landing=False):
    """The list of frames: a header (title, the primary Prepare a frame button,
    the ⋮ menu with the health download, search from `SEARCH_FROM` frames), then the
    Needs attention, Live, Waiting and Retired groups. `landing` is the view with no frame
    chosen. The list is an administrator's page: another signed-in person gets
    no Fleet page, and finds Add a frame on their own pages."""
    rows = view.rows
    prepare = '<a class="fleet-prepare-button" href="%s">%s<span>%s</span></a>' % (
        prepare_page.PREPARE_ROUTE, icon_html("icon-device", 20), _t(fleet_page.PREPARE_TITLE))
    search = ""
    empty = ""
    if len(rows) >= SEARCH_FROM:
        search = (
            '<div class="filter-bar fleet-search">%s</div>'
            % ui_filter.search_field_html(
                SEARCH_ID, i18n.t(_SEARCH) % len(rows), i18n.t(_SEARCH) % len(rows)))
        empty = ui_filter.filter_empty_html(
            i18n.t(_NO_MATCH), "", "", "data-filter-empty hidden")
    return (
        '<div class="fleet-list"><div class="fleet-list__head">'
        '<div class="fleet-list__title">%s<div class="fleet-list__actions">%s%s</div></div>%s'
        '</div><div class="fleet-list__body">%s%s</div></div>') % (
            _heading_html(landing), prepare, _export_menu_html(), search,
            _groups_html(view, selected_id), empty)


def _groups_html(view, selected_id):
    """The groups of the list: frames needing attention first, then the
    other live frames, the pending and the retired ones. A frame is in one
    group only, and the zebra tint runs on across groups."""
    kinds = {k: [r for r in view.rows if r.kind == k] for k in (
        fleet_page.KIND_LIVE, fleet_page.KIND_PENDING, fleet_page.KIND_RETIRED)}
    attention = [r for r in kinds[fleet_page.KIND_LIVE] if r.attention]
    live = [r for r in kinds[fleet_page.KIND_LIVE] if not r.attention]
    flagged, pending = len(attention), len(kinds[fleet_page.KIND_PENDING])
    return (
        _group(_GROUP_ATTENTION, fleet_page.sort_rows(attention), view, selected_id,
               "attention")
        + _group(_GROUP_LIVE, live, view, selected_id, "live", flagged)
        + _group(_GROUP_PENDING, kinds[fleet_page.KIND_PENDING], view, selected_id, "pending",
                 flagged + len(live))
        + _group(_GROUP_RETIRED, kinds[fleet_page.KIND_RETIRED], view, selected_id, "retired",
                 flagged + len(live) + pending))


def switch_html(view, selected_id=""):
    """The frame switch of a phone: "All frames" (the list), then the live
    frames, the one in view first, at most `CHIP_LIMIT`. Retired and pending
    frames are not here. Plain links, no script."""
    live = live_rows(view)
    chosen = [r for r in live if r.frame_id == selected_id] + [
        r for r in live if r.frame_id != selected_id]
    chips = [
        '<a class="fleet-chip fleet-chip--all" href="%s">%s</a>' % (
            LIST_HREF, _esc(i18n.t(_ALL_FRAMES) % len(view.rows)))]
    for row in chosen[:CHIP_LIMIT]:
        current = row.frame_id == selected_id
        chips.append(
            '<a class="fleet-chip" href="%s"%s>%s<span class="fleet-chip__name">%s'
            "</span></a>" % (
                _esc(frame_href(row.frame_id)),
                ' aria-current="page"' if current else "",
                frame_status.status_dot_html(row), _esc(fleet_page.display_name(row))))
    return '<nav class="fleet-switch" aria-label="%s">%s</nav>' % (
        _t(_SWITCH_ARIA), "".join(chips))


_IDS_LABEL = i18n.msg("admin_fleet.ids_frame", "Frame ID")
_IDS_ADDRESS = i18n.msg("admin_fleet.ids_address", "MAC address")
_IDS_LABEL_ID = i18n.msg("admin_fleet.ids_label", "Label ID")
_IDS_NO_LABEL = i18n.msg("admin_fleet.ids_label_none", "Not printed yet")
_IDS_COPY_ARIA = i18n.msg("admin_fleet.ids_copy_aria", "Copy: %s")
_IDS_COPIED = i18n.msg("admin_fleet.ids_copied", "Copied")
_IDS_PAIRING = i18n.msg("admin_fleet.ids_pairing", "Pairing ID")
_RETIRED_DAY = i18n.msg("admin_fleet.retired_day", "Retired on")
_OTHER_FACTS = i18n.msg("admin_fleet.other_facts", "Identity")
_STATE_HEADING = i18n.msg("admin_fleet.block_state", "State")
_HARDWARE = i18n.msg("admin_fleet.pending_hardware", "Hardware")
_SOFTWARE = i18n.msg("admin_fleet.tile_firmware", "Software")


def _id_row_html(label_msg, value, after=""):
    """One identifier as a row of the Identity section: its name on the left and
    its value on the right, which is the button that copies it.
    A value that does not exist yet says so and is a plain row."""
    name = i18n.t(label_msg)
    if not value:
        return ui_groups.row(
            name, extra_class="fleet-ids__row",
            trailing_html='<span class="fleet-ids__none">%s</span>' % _t(_IDS_NO_LABEL))
    trailing = (
        '<button type="button" class="fleet-ids__value" data-copy-value="%s" '
        'data-copied-text="%s" aria-label="%s">%s%s<span class="copy-btn__label"></span></button>'
        '<span class="visually-hidden" role="status" data-copy-feedback></span>' % (
            _esc(value), _t(_IDS_COPIED), _esc(i18n.t(_IDS_COPY_ARIA) % name), _esc(value),
            console_only.wrap_html(
                "span", "fleet-ids__copy", icon_html("icon-copy", console_only.ROW_ICON_SIZE))))
    return ui_groups.row(name, trailing_html=trailing + after, extra_class="fleet-ids__row")


def ids_rows_html(row):
    """The three numbers that name a live frame, for an administrator: the
    frame ID, the MAC address read from the chip and the label ID."""
    return (
        _id_row_html(_IDS_LABEL, row.frame_id) + _id_row_html(_IDS_ADDRESS, row.mac)
        + _id_row_html(_IDS_LABEL_ID, row.label_id))


def _seen_html(text, extra=""):
    """The detail after the status word; its dot separator is hidden where the
    detail takes its own line. `extra` is a modifier class."""
    return (' <span class="fleet-head__seen%s"><span class="fleet-head__dot" '
            'aria-hidden="true">·</span> %s</span>' % (extra, _esc(text)))


def _state_line(row, view):
    """The dot, the status word and, for a frame that is not simply online,
    when it was last seen."""
    word = _status_word(row)
    seen = _seen(row, view)
    quiet = frame_status.frame_status(row).key == frame_status.KEY_UP_TO_DATE
    tail = "" if quiet or not seen else _seen_html(seen)
    if row.kind == fleet_page.KIND_RETIRED:
        tail = (_seen_html(i18n.t(_BELONGED_TO) % row.owner_email)
                if row.owner_email else _seen_html(fleet_page.owner_line(row)))
    return '<p class="fleet-head__state">%s<span>%s</span>%s</p>' % (
        frame_status.status_dot_html(row), _esc(word), tail)


def head_html(row, view):
    """The title block of the selected frame: its name, its state and, for a
    live frame, the two icon buttons (personal view, Rename)."""
    from companion.pages import frame_name_page
    name = fleet_page.display_name(row)
    buttons = ""
    if row.kind == fleet_page.KIND_LIVE:
        buttons = (
            '<div class="fleet-head__buttons">'
            '<a class="fleet-icon-button" href="/devices/%s/" title="%s" aria-label="%s">%s</a>'
            '<a class="fleet-icon-button" href="%s" title="%s" aria-label="%s" '
            'data-modal-open>%s</a></div>' % (
                _esc(row.frame_id), _t(fleet_page.ACTION_PERSONAL_VIEW),
                _esc(i18n.t(fleet_page.OPEN_PERSONAL_ARIA) % name),
                icon_html("icon-device", 20),
                _esc(frame_name_page.opener_href(row.frame_id)),
                _t(frame_name_page.ACTION_TEXT),
                _esc(i18n.t(frame_name_page.ACTION_ARIA) % name),
                icon_html("icon-pencil", 20)))
    dialog = ""
    if row.kind == fleet_page.KIND_LIVE:
        dialog = frame_name_page.dialog_html(
            row.frame_id, "" if row.name == row.frame_id else name, frame_href(row.frame_id))
    return (
        '<div class="fleet-head"><div class="fleet-head__text">'
        '<h1 class="fleet-head__title">%s</h1>%s</div>%s%s</div>') % (
            _esc(name), _state_line(row, view), buttons, dialog)


def title_head_html(title, sub="", action_html=""):
    """A title block with the page's one `<h1>` and, when given, one line of
    plain text under it: the System view, and a frame with no fleet row (the
    legacy single frame). `action_html` is a control for the end of the head
    (already-safe, and Console-only markup). `title` and `sub` are already-safe markup."""
    line = '<p class="fleet-head__sub">%s</p>' % sub if sub else ""
    return (
        '<div class="fleet-head"><div class="fleet-head__text">'
        '<h1 class="fleet-head__title">%s</h1>%s</div>%s</div>') % (title, line, action_html)


def plain_head_html(device):
    """The title block of a frame with no fleet row, named by its device."""
    return title_head_html(_esc(device.name))


def other_page_html(row, view):
    """The page of a pending or retired frame, laid out like a live frame's: its one useful
    action (Pair, or Re-activate) as a row that opens it, then a pending frame's State, the
    Tools and, last, the Identity."""
    if row.kind == fleet_page.KIND_RETIRED:
        heading = i18n.t(fleet_page.ACTION_REACTIVATE)
        action = ui_modal.trigger_html(
            fleet_page.slug("dlg-reactivate", row.frame_id), _esc(heading),
            "fleet-option__button")
        item = _action_row_html(_REACTIVATE_ROW, _REACTIVATE_DETAIL, action)
        state = ""
    else:
        heading = i18n.t(_PAIR_HEADING)
        action = '<a class="fleet-option__button" href="%s">%s</a>' % (
            pair_console_page.pair_href(row.frame_id), _t(fleet_page.PAIR_SUBMIT))
        item = _action_row_html(_PAIR_ROW, _PAIR_DETAIL, action)
        state = _pending_state_html(row) + _pending_settings_html(row)
    block = _section_html(item, heading, "action")
    sections = block + state + _other_options_html(row) + _other_facts_html(row, view)
    return head_html(row, view) + (
        '<div class="fleet-other fleet-frame"><div class="fleet-blocks">%s</div></div>%s' % (
            sections, _other_dialogs_html(row)))


def _action_row_html(label_msg, detail_msg, button_html):
    return (
        '<li class="row fleet-option fleet-option--main"><div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>'
        '<span class="row__detail">%s</span></span></div>%s</li>') % (
            _t(label_msg), _t(detail_msg), button_html)


def _section_html(rows, heading, slug):
    """One section of a pending or retired frame's page, drawn as a live frame's."""
    return ui_groups.group(
        rows, label=heading, label_id="fleet-other-" + slug,
        extra_class="fleet-block fleet-block--" + slug).replace(
            '<ul class="group">', '<ul class="group fleet-group">', 1)


def _value_row(label_msg, value_html):
    return ui_groups.row(
        i18n.t(label_msg), extra_class="fleet-ids__row",
        trailing_html='<span class="fleet-ids__none">%s</span>' % value_html)


def _pending_state_html(row):
    """The State section of a pending frame, between its Identity and Pair
    frame: the hardware, the release and pack its preparation recorded (rows
    left out when it was not prepared from the console) and its first
    contact with a status dot."""
    rows = _value_row(_HARDWARE, _esc(prepare_page.type_short_name(row.hardware_type, row.hardware)))
    if row.release:
        rows += _value_row(_SOFTWARE, _esc(prepare_page.version_text(row.release)))
    if row.pack_mah:
        rows += _value_row(prepare_page.DONE_PACK, _esc(prepare_page.pack_text(row.pack_mah)))
    rows += _value_row(prepare_page.CONTACT_LABEL, (
        '<i class="dot %s fleet-contact__dot" aria-hidden="true"></i>'
        '<span data-contact="%s">%s</span>') % (
            prepare_page.contact_dot_class(row.contact), _esc(row.contact or "waiting"),
            _esc(prepare_page.contact_text(row.contact, row.fw_version))))
    return _section_html(rows, i18n.t(_STATE_HEADING), "state")


def _other_options_html(row):
    """The Tools section of a pending or retired frame: the label and the USB factory reset,
    like a live frame's Tools section."""
    from companion.pages import fleet_options
    return _section_html(
        fleet_options.pending_rows_html(row), i18n.t(fleet_options.HEADING), "options")


def _pending_settings_html(row):
    """The Settings section of a pending frame: its Profile row alone, the same tiles and
    form a live frame's Settings section starts with."""
    from companion.console import fleet_view
    from companion.pages import frame_profile_row
    return fleet_view.settings_section_html(
        frame_profile_row.row_html(row, ui_components.csrf_field()))


def _other_dialogs_html(row):
    """The dialogs of the Profile row (a pending frame) and of the Tools section, after the
    page so the page reads on."""
    from companion.pages import fleet_options, frame_profile_row
    profile = ""
    if row.kind == fleet_page.KIND_PENDING:
        profile = frame_profile_row.dialogs_html(row, ui_components.csrf_field())
    return profile + fleet_options.pending_dialogs_html(row)


def _other_facts_html(row, view):
    """The Identity section that ends a pending or retired frame's page: the identifiers in
    the order of a live frame's (the ID, the MAC address, the label ID: a pending frame's
    pairing ID, a retired frame's former frame ID), then, for a retired frame, its retirement
    day."""
    if row.kind == fleet_page.KIND_RETIRED:
        rows = (_id_row_html(_IDS_LABEL, row.mono_id) + _id_row_html(_IDS_ADDRESS, row.mac)
                + _id_row_html(_IDS_LABEL_ID, row.label_id))
        day = _retired_day(row, view.now)
        if day:
            rows += ui_groups.row(
                i18n.t(_RETIRED_DAY), extra_class="fleet-ids__row",
                trailing_html='<span class="fleet-ids__none">%s</span>' % _esc(day))
    else:
        rows = (_id_row_html(_IDS_PAIRING, row.frame_id) + _id_row_html(_IDS_ADDRESS, row.mac)
                + _id_row_html(_IDS_LABEL_ID, row.label_id))
    if not rows:
        return ""
    return _section_html(rows, i18n.t(_OTHER_FACTS), "ids")
