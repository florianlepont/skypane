# SPDX-License-Identifier: AGPL-3.0-only
"""The Console components page: every Console variant in the real Console look.

Administrator-only reference next to the companion catalogue (`components_page`), which stays
as it is. The page is a Console page, so its shell carries the Console scope and every sample
is built from the real helpers under it; a sample holder (`sample`) adds spacing and nothing
else. The samples are fixed strings with no user data.
"""
from companion import frame_attention, frame_health, i18n
from companion.console import routes as console_routes
from companion.pages import (
    airline_table, diag_card, fleet_frames_list, health_page, retours_page, system_cards,
    system_list)
from companion.ui import (
    components as ui_components, console_only, entity_list, filter as ui_filter,
    groups as ui_groups)
from companion.ui.base import escape_html, icon_html
from server import feedback

COMPONENTS_CONSOLE_ROUTE = "/components/console"
PAGE_ID = "components-console"
_FAMILY_ID = "components-console-%s"

TITLE = i18n.msg("components.console_title", "Console components")
PURPOSE = i18n.msg(
    "components.console_purpose",
    "The components of the administrator Console in its own look, as they appear from 960 "
    "pixels wide; on a phone the same components take 44-pixel rows and controls. The "
    "companion components page next to it keeps the shared look.")
LINK_TEXT = i18n.msg("components.console_link", "Console components")


_ITEM_CURRENT = i18n.msg("components.console_item_current", "Current item")
_ITEM_OTHER = i18n.msg("components.console_item_other", "Another item")
_GROUP_STATE = i18n.msg("components.console_group_state", "State")
_GROUP_ACCESS = i18n.msg("components.console_group_access", "Access")
_GROUP_FRAMES = i18n.msg("components.console_group_frames", "Frames")
_ROW_LAST_REPORT = i18n.msg("components.console_row_last_report", "Last report")
_ROW_MEMORY = i18n.msg("components.console_row_memory", "Memory")
_ROW_WIFI = i18n.msg("components.console_row_wifi", "Wi-Fi signal")
_VALUE_LAST_REPORT = i18n.msg("components.console_value_last_report", "2 minutes ago")
_VALUE_MEMORY = i18n.msg("components.console_value_memory", "196 KB free")
_VALUE_WIFI = i18n.msg("components.console_value_wifi", "Strong")
_ROW_ACTION = i18n.msg("components.console_row_action", "Add co-manager")
_FRAME_KITCHEN = i18n.msg("components.console_frame_kitchen", "Kitchen frame")
_FRAME_STUDY = i18n.msg("components.console_frame_study", "Study frame")
_FRAME_DETAIL = i18n.msg("components.console_frame_detail", "Online · sample owner")
_FRAME_SEEN = i18n.msg("components.console_frame_seen", "2 min ago")
_FRAME_STATE_ONLINE = i18n.msg("components.console_frame_online", "Online")
_FRAME_STATE_LATE = i18n.msg("components.console_frame_late", "Late")
_COL_PERSON = i18n.msg("components.console_col_person", "Person")
_COL_ROLE = i18n.msg("components.console_col_role", "Role")
_COL_FRAMES = i18n.msg("components.console_col_frames", "Frames")
_COL_SEEN = i18n.msg("components.console_col_seen", "Last sign-in")
_TABLE_CAPTION = i18n.msg("components.console_table_caption", "Sample people")
_ROLE_ADMIN = i18n.msg("components.console_role_admin", "Administrator")
_ROLE_USER = i18n.msg("components.console_role_user", "User")
_TILE_SERVER = i18n.msg("components.console_tile_server", "Server")
_TILE_SOURCES = i18n.msg("components.console_tile_sources", "Data sources")
_TILE_SERVER_VALUE = i18n.msg("components.console_tile_server_value", "Running")
_TILE_SOURCES_VALUE = i18n.msg("components.console_tile_sources_value", "One source late")
_TILE_DETAIL = i18n.msg(
    "components.console_tile_detail", "The detail of the block opens below its line.")
_CAPTION_PICTURE = i18n.msg("components.console_caption_picture", "Picture")
_CAPTION_EMPTY = i18n.msg("components.console_caption_empty", "No picture yet")
_CAPTION_INHERITED = i18n.msg("components.console_caption_inherited", "Inherited picture")
_CAPTION_SLOT = i18n.msg("components.console_caption_slot", "Add a picture")
_TOAST_TITLE = i18n.msg("components.console_toast_title", "Frame renamed")
_TOAST_DETAIL = i18n.msg("components.console_toast_detail", "The new name shows everywhere.")

_FAMILY_SIDEBAR = i18n.msg("components.console_family_sidebar", "Sidebar item")
_FAMILY_SIDEBAR_DESC = i18n.msg(
    "components.console_family_sidebar_desc",
    "A 30px item: the current one is a plain tint with semi-bold text.")
_FAMILY_ROWS = i18n.msg("components.console_family_rows", "Key-value rows")
_FAMILY_ROWS_DESC = i18n.msg(
    "components.console_family_rows_desc",
    "A small decorative icon, the label and its value, with no rule between rows; an action row has no icon.")
_FAMILY_LISTS = i18n.msg("components.console_family_lists", "List rows")
_FAMILY_LISTS_DESC = i18n.msg(
    "components.console_family_lists_desc", "A 36px line: state dot, name, caption and last seen.")
_FAMILY_TABLE = i18n.msg("components.console_family_table", "Table")
_FAMILY_TABLE_DESC = i18n.msg(
    "components.console_family_table_desc", "A plain header and 34px rows, no card.")
_FAMILY_DETAILS = i18n.msg("components.console_family_details", "Details rows")
_FAMILY_DETAILS_DESC = i18n.msg(
    "components.console_family_details_desc",
    "One native row per block: closed, or open when the block needs attention.")
_FAMILY_BACK = i18n.msg("components.console_family_back", "Back link")
_FAMILY_BACK_DESC = i18n.msg(
    "components.console_family_back_desc",
    "Shown here for the sample; on a frame screen it appears from 960 to 1199 pixels.")
_FAMILY_EDITOR = i18n.msg("components.console_family_editor", "Editor pictures")
_FAMILY_EDITOR_DESC = i18n.msg(
    "components.console_family_editor_desc",
    "A 44 by 26 pixel thumbnail, a dashed empty frame, a dimmed inherited picture and a dashed add slot.")
_CAPTION_AIRLINES = i18n.msg("components.console_caption_airlines", "Airlines · 43")
_CHIP_ALL = i18n.msg("components.console_chip_all", "All")
_CHIP_SEEN = i18n.msg("components.console_chip_seen", "Seen")
_CHIP_TODO = i18n.msg("components.console_chip_todo", "To illustrate")
_CHIP_UNSEEN = i18n.msg("components.console_chip_unseen", "Not seen yet")
_CHIP_UNIDENTIFIED = i18n.msg("components.console_chip_unidentified", "Unidentified")
_CHIPS_LEGEND = i18n.msg("components.console_chips_legend", "Sample filters")
_FAMILY_FILTERS = i18n.msg("components.console_family_filters", "Filter chips and More filters")
_FAMILY_FILTERS_DESC = i18n.msg(
    "components.console_family_filters_desc",
    "Chips with a count; the chips after the third leave the row for a More filters menu whose "
    "toggle takes the name of the filter in force.")
_FAMILY_TEXT_ACTIONS = i18n.msg("components.console_family_text_actions", "Text link actions")
_FAMILY_TEXT_ACTIONS_DESC = i18n.msg(
    "components.console_family_text_actions_desc",
    "Plain bold text with an underline on hover, no frame: Expand all at the right of a table's "
    "caption and Show the others under it.")
_FAMILY_TOAST = i18n.msg("components.console_family_toast", "Toast")
_FAMILY_TOAST_DESC = i18n.msg(
    "components.console_family_toast_desc", "Flat: no shadow, a hairline edge, a small radius.")
_FAMILY_ATTENTION = i18n.msg("components.console_family_attention", "Attention row")
_FAMILY_ATTENTION_DESC = i18n.msg(
    "components.console_family_attention_desc",
    "A frame in the Needs attention group: a red or amber dot and its first reason, then "
    "\u00b7 +N when it has more.")
_FAMILY_COUNTS = i18n.msg("components.console_family_counts", "Diagnostic count rows")
_FAMILY_COUNTS_DESC = i18n.msg(
    "components.console_family_counts_desc",
    "The counts over a period: amber for a warning, red for an error, muted for a value the "
    "frame did not report. The number always shows.")
_FAMILY_FEEDBACK_ROWS = i18n.msg("components.console_family_feedback_rows", "Feedback rows")
_FAMILY_FEEDBACK_ROWS_DESC = i18n.msg(
    "components.console_family_feedback_rows_desc",
    "One message per row under its day: the sender, then the state (Unread, Read, Done), the "
    "frame and the age. The text itself is never shown in the list.")
_FAMILY_FEEDBACK_ENTRY = i18n.msg(
    "components.console_family_feedback_entry", "Sidebar entry with a count")
_FAMILY_FEEDBACK_ENTRY_DESC = i18n.msg(
    "components.console_family_feedback_entry_desc",
    "A plain numeral at the right edge while messages are unread; hidden text says it.")
_FAMILY_DOWNLOAD = i18n.msg("components.console_family_download", "Download menu")
_FAMILY_DOWNLOAD_DESC = i18n.msg(
    "components.console_family_download_desc",
    "The \u22ee menu of a list header; a download item carries the download icon.")
_FRAME_HALL = i18n.msg("components.console_frame_hall", "Hall frame")
_FRAME_STATE_ATTENTION = i18n.msg("components.console_frame_attention", "Needs attention")
_GROUP_ATTENTION = i18n.msg("components.console_group_attention", "Needs attention · %d")
_GROUP_COUNTS = i18n.msg("components.console_group_counts", "Last 7 days")
_DAY_TODAY = i18n.msg("components.console_day_today", "Today")
_SENDER_ONE = i18n.msg("components.console_sender_one", "Sample Person")
_SENDER_TWO = i18n.msg("components.console_sender_two", "Another Person")
_SENDER_THREE = i18n.msg("components.console_sender_three", "Third Person")
_MORE_ACTIONS = i18n.msg("components.console_more_actions", "More actions")
_DOWNLOAD_ITEM = i18n.msg("components.console_download_item", "Download feedback (CSV)")
_UNREAD_SAMPLE = 3
# A fixed moment for the samples' ages; the page shows no real time.
_SAMPLE_NOW = 1_800_000_000


def sample(html):
    """A plain holder that spaces one sample. It carries no scope and no rule beyond spacing:
    the page's own shell is what puts the Console look on the sample."""
    return '<div class="console-sample">%s</div>' % html


def _t(message):
    return escape_html(i18n.t(message))


def _sidebar_item(label, current):
    """The sidebar's own item markup outside the sidebar. The current one is marked with
    `aria-current="true"` because the page's navigation already names the page it is on."""
    css = "sidebar-link sidebar-link--active" if current else "sidebar-link"
    return '<a class="%s" href="#%s"%s>%s%s</a>' % (
        css, _FAMILY_ID % "sidebar-item", ' aria-current="true"' if current else "",
        icon_html("icon-nav-health", extra_class="sidebar-link__icon"), _t(label))


def _sidebar_sample():
    return sample('<div class="console-sample__narrow">%s%s</div>' % (
        _sidebar_item(_ITEM_CURRENT, True), _sidebar_item(_ITEM_OTHER, False)))


def _row(label, value, icon_id):
    return ui_groups.row(
        i18n.t(label), value_html=_t(value), lead_html=console_only.row_icon_html(icon_id))


def _rows_sample():
    state = "".join((
        _row(_ROW_LAST_REPORT, _VALUE_LAST_REPORT, "icon-nav-history"),
        _row(_ROW_MEMORY, _VALUE_MEMORY, "icon-server"),
        _row(_ROW_WIFI, _VALUE_WIFI, "icon-radio")))
    access = ui_groups.row(
        i18n.t(_ROW_ACTION), href="#" + _FAMILY_ID % "key-value-rows")
    return sample(
        ui_groups.group(state, label=i18n.t(_GROUP_STATE), label_tag="h3")
        + ui_groups.group(access, label=i18n.t(_GROUP_ACCESS), label_tag="h3"))


def _frame_row(name, state, state_word, selected):
    row = ui_groups.row(
        i18n.t(name), detail=i18n.t(_FRAME_DETAIL), value_html=_t(_FRAME_SEEN),
        href="#" + _FAMILY_ID % "list-rows",
        lead_html=ui_components.status_dot(
            state, i18n.t(state_word), title=i18n.t(state_word), visually_hide_label=True),
        extra_class="fleet-frame-row" + (" is-selected" if selected else ""))
    return row.replace('<a class="row__main"', '<a class="row__main" aria-current="true"', 1) \
        if selected else row


def _lists_sample():
    rows = _frame_row(_FRAME_KITCHEN, "ok", _FRAME_STATE_ONLINE, True) + _frame_row(
        _FRAME_STUDY, "warn", _FRAME_STATE_LATE, False)
    return sample(ui_groups.group(rows, label=i18n.t(_GROUP_FRAMES), label_tag="h3"))


def _table_row(email, role, frames):
    return (
        '<tr class="users-row"><th scope="row" class="users-cell users-cell--user">'
        '<span class="users-avatar" aria-hidden="true">%s</span>'
        '<span class="users-who"><span class="users-email">%s</span></span></th>'
        '<td class="users-cell users-cell--role">%s</td>'
        '<td class="users-cell users-cell--frames">%d</td>'
        '<td class="users-cell users-cell--seen">%s</td></tr>'
    ) % (escape_html(email[0].upper()), escape_html(email), _t(role), frames, _t(_FRAME_SEEN))


def _table_sample():
    head = "".join(
        '<th scope="col" class="users-col users-col--%s">%s</th>' % (name, _t(label))
        for name, label in (("user", _COL_PERSON), ("role", _COL_ROLE),
                            ("frames", _COL_FRAMES), ("seen", _COL_SEEN)))
    body = _table_row("sample.admin@example.test", _ROLE_ADMIN, 2) + _table_row(
        "sample.user@example.test", _ROLE_USER, 1)
    return sample(
        '<div class="users-section"><table class="users-table"><caption class="visually-hidden">'
        '%s</caption><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
            _t(_TABLE_CAPTION), head, body))


def _card(key, text_message):
    """A topic card of the shape `system_list` expects (it removes the id in the row)."""
    return '<div class="sys-card"%s><p class="text-label">%s</p></div>' % (
        system_cards.CARD_ID_FORMAT % key, _t(text_message))


def _details_sample():
    tiles = (
        health_page.SystemTile(
            "sample-server", "ok", "icon-server", i18n.t(_TILE_SERVER),
            i18n.t(_TILE_SERVER_VALUE), ""),
        health_page.SystemTile(
            "sample-sources", "warn", "icon-radio", i18n.t(_TILE_SOURCES),
            i18n.t(_TILE_SOURCES_VALUE), ""))
    cards = [(tile.key, tile.label, _card(tile.key, _TILE_DETAIL)) for tile in tiles]
    return sample(system_list.list_html(tiles, cards))


def back_link_sample():
    """The Fleet back link with its `hidden` attribute removed, so the sample shows it."""
    return console_only.back_link_html().replace(" hidden", "", 1)


def _picture_row(caption, picture_html):
    return ui_groups.row(i18n.t(caption), lead_html=picture_html)


def _editor_sample():
    plane = icon_html("icon-plane", 16)
    placeholder = '<span class="airline-card__placeholder" aria-hidden="true"></span>'
    slot = '<span class="airlines-missing__slot" aria-hidden="true">%s</span>' % icon_html(
        "icon-picture-add", 16)
    rows = "".join((
        _picture_row(_CAPTION_PICTURE, console_only.wrap_html("span", "airlines-lead", plane)),
        _picture_row(_CAPTION_EMPTY, console_only.wrap_html(
            "span", "airlines-lead", placeholder)),
        _picture_row(_CAPTION_INHERITED, console_only.wrap_html(
            "span", "airlines-lead airlines-thumb--inherited", plane)),
        _picture_row(_CAPTION_SLOT, slot)))
    return sample(ui_groups.group(rows))


def _filters_sample():
    chips = [("", i18n.t(_CHIP_ALL), 12), ("seen", i18n.t(_CHIP_SEEN), 7),
             ("todo", i18n.t(_CHIP_TODO), 3), ("unseen", i18n.t(_CHIP_UNSEEN), 5),
             ("unidentified", i18n.t(_CHIP_UNIDENTIFIED), 1)]
    return sample('<div class="filter-bar filter-bar--chips filter-bar--scroll-chips">%s</div>' % (
        ui_filter.chips_row_html(chips, i18n.t(_CHIPS_LEGEND), more_from=3)))


def _text_actions_sample():
    caption = ui_groups.section_label(
        i18n.t(_CAPTION_AIRLINES), _FAMILY_ID % "text-actions-caption")
    return sample(caption + airline_table.expand_all_html().replace(" hidden", "", 1)
                  + airline_table.show_others_html(35).replace(" hidden", "", 1))


def _toast_sample():
    return sample(ui_components.toast_html(
        i18n.t(_TOAST_TITLE), i18n.t(_TOAST_DETAIL), role="", docked=True))


class _SampleFrame:
    """The one field `fleet_frames_list.attention_line` reads."""

    def __init__(self, attention):
        self.attention = attention


def _attention_sample():
    reasons = [
        frame_attention.Reason(frame_attention.CRASH, 2, frame_attention.SEVERITY_ERROR),
        frame_attention.Reason(frame_attention.MISSED, 3, frame_attention.SEVERITY_WARN)]
    line = escape_html(fleet_frames_list.attention_line(_SampleFrame(reasons)))
    word = i18n.t(_FRAME_STATE_ATTENTION)
    row = ui_groups.row(
        i18n.t(_FRAME_HALL),
        detail_html='<span class="fleet-frame-state" data-status="attention" title="%s">%s</span>'
        % (line, line),
        value_html=_t(_FRAME_SEEN), href="#" + _FAMILY_ID % "attention-row",
        lead_html=ui_components.status_dot(
            "error", word, title=word, visually_hide_label=True),
        extra_class="fleet-frame-row fleet-frame-row--attention")
    return sample(ui_groups.group(
        row, label=i18n.t(_GROUP_ATTENTION) % 1, label_tag="h3", extra_class="fleet-list-group"))


def _counts_sample():
    summary = frame_health.PeriodSummary(
        state=frame_health.OK, checkins_received=352, checkins_expected=480,
        crashes=1, last_crash_stage="wifi", failed_wakes=2, wifi_failures=None,
        updates_ok=2, updates_failed=1, last_failed_version="1.4.0", redraws=6)
    return sample(ui_groups.group(
        diag_card.counts_items_html(summary), label=i18n.t(_GROUP_COUNTS), label_tag="h3"))


def _feedback_row(row_id, sender, status, zebra):
    first, last = i18n.t(sender).split(" ", 1)
    row = feedback.FeedbackRow(
        row_id, 0, "", i18n.t(_FRAME_KITCHEN), "", "{}", status,
        _SAMPLE_NOW - 600 * row_id, None, None, first, last, "")
    return retours_page.row_html(row, _SAMPLE_NOW, zebra, False).replace(
        retours_page.detail_path(row_id), "#" + _FAMILY_ID % "feedback-rows", 1)


def _feedback_rows_sample():
    rows = (
        '<li class="retours-day">%s</li>' % _t(_DAY_TODAY)
        + _feedback_row(1, _SENDER_ONE, feedback.UNREAD, True)
        + _feedback_row(2, _SENDER_TWO, feedback.READ, False)
        + _feedback_row(3, _SENDER_THREE, feedback.DONE, True))
    return sample('<ul class="group retours-list" aria-label="%s">%s</ul>' % (
        _t(console_routes.FEEDBACK_LABEL), rows))


def _feedback_entry_sample():
    """The Feedback sidebar entry with its unread numeral, as the sidebar draws it."""
    hidden = escape_html(i18n.t(console_routes.FEEDBACK_UNREAD_HIDDEN) % _UNREAD_SAMPLE)
    link = (
        '<a class="sidebar-link" href="#%s">%s%s<span class="sidebar-link__count" '
        'aria-hidden="true">%d</span><span class="visually-hidden">%s</span></a>') % (
        _FAMILY_ID % "feedback-entry",
        icon_html("icon-message", extra_class="sidebar-link__icon"),
        _t(console_routes.FEEDBACK_LABEL), _UNREAD_SAMPLE, hidden)
    return sample('<div class="console-sample__narrow">%s</div>' % link)


def _download_sample():
    menu = entity_list.row_menu_html(
        i18n.t(_MORE_ACTIONS),
        ((i18n.t(_DOWNLOAD_ITEM), "#" + _FAMILY_ID % "download-menu", False, "icon-download"),),
        extra_class="export-menu")
    # In a page header, as the Feedback list draws it: the header gives the menu's 44px hit
    # area the room it has on the real page.
    header = ui_components.page_header(
        "", title_html='<h3 class="page-title">%s</h3>' % _t(console_routes.FEEDBACK_LABEL),
        action_html=menu)
    return sample(header.replace(ui_components.FLASH_SLOT_MARKER, ""))


def _family(slug, title, description, body_html):
    label_id = (_FAMILY_ID % slug) + "-title"
    return (
        '<section class="console-family" id="%s" aria-labelledby="%s">%s'
        '<p class="text-hint">%s</p>%s</section>'
    ) % (_FAMILY_ID % slug, label_id,
         ui_groups.section_label(i18n.t(title), label_id), _t(description), body_html)


def render():
    """The page body: one section per Console variant."""
    families = (
        ("sidebar-item", _FAMILY_SIDEBAR, _FAMILY_SIDEBAR_DESC, _sidebar_sample()),
        ("key-value-rows", _FAMILY_ROWS, _FAMILY_ROWS_DESC, _rows_sample()),
        ("list-rows", _FAMILY_LISTS, _FAMILY_LISTS_DESC, _lists_sample()),
        ("table", _FAMILY_TABLE, _FAMILY_TABLE_DESC, _table_sample()),
        ("details-rows", _FAMILY_DETAILS, _FAMILY_DETAILS_DESC, _details_sample()),
        ("back-link", _FAMILY_BACK, _FAMILY_BACK_DESC, sample(back_link_sample())),
        ("editor-pictures", _FAMILY_EDITOR, _FAMILY_EDITOR_DESC, _editor_sample()),
        ("filters", _FAMILY_FILTERS, _FAMILY_FILTERS_DESC, _filters_sample()),
        ("text-actions", _FAMILY_TEXT_ACTIONS, _FAMILY_TEXT_ACTIONS_DESC,
         _text_actions_sample()),
        ("toast", _FAMILY_TOAST, _FAMILY_TOAST_DESC, _toast_sample()),
        ("attention-row", _FAMILY_ATTENTION, _FAMILY_ATTENTION_DESC, _attention_sample()),
        ("diagnostic-counts", _FAMILY_COUNTS, _FAMILY_COUNTS_DESC, _counts_sample()),
        ("feedback-rows", _FAMILY_FEEDBACK_ROWS, _FAMILY_FEEDBACK_ROWS_DESC,
         _feedback_rows_sample()),
        ("feedback-entry", _FAMILY_FEEDBACK_ENTRY, _FAMILY_FEEDBACK_ENTRY_DESC,
         _feedback_entry_sample()),
        ("download-menu", _FAMILY_DOWNLOAD, _FAMILY_DOWNLOAD_DESC, _download_sample()),
    )
    return '<div id="%s">%s</div>' % (
        PAGE_ID, "".join(_family(*family) for family in families))
