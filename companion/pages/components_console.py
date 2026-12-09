# SPDX-License-Identifier: AGPL-3.0-only
"""The Console components page: every Console variant in the real Console look.

Administrator-only reference next to the companion catalogue (`components_page`), which stays
as it is. The page is a Console page, so its shell carries the Console scope and every sample
is built from the real helpers under it; a sample holder (`sample`) adds spacing and nothing
else. The samples are fixed strings with no user data. The wizard sample is four states in
one page whose Back, Continue and Finish are in-page links: no form, no query, nothing posted
and no step logic.
"""
from companion import i18n
from companion.pages import health_page, system_cards, system_list
from companion.pages.fleet_frames_list import (
    STEP_COUNT, STEP_FLASH, STEP_ONLINE, STEP_PAIR, STEP_PREPARE)
from companion.ui import components as ui_components, console_only, groups as ui_groups
from companion.ui.base import escape_html, icon_html

COMPONENTS_CONSOLE_ROUTE = "/components/console"
PAGE_ID = "components-console"
_FAMILY_ID = "components-console-%s"
_STATE_ID = "components-wizard-step-%d"
STEPS = (STEP_PREPARE, STEP_FLASH, STEP_PAIR, STEP_ONLINE)

TITLE = i18n.msg("components.console_title", "Console components")
PURPOSE = i18n.msg(
    "components.console_purpose",
    "The components of the administrator Console in its own look, as they appear from 960 "
    "pixels wide. The companion components page next to it keeps the shared look.")
LINK_TEXT = i18n.msg("components.console_link", "Console components")

_BACK = i18n.msg("components.console_back", "Back")
_CONTINUE = i18n.msg("components.console_continue", "Continue")
_FINISH = i18n.msg("components.console_finish", "Finish")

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
_FAMILY_TOAST = i18n.msg("components.console_family_toast", "Toast")
_FAMILY_TOAST_DESC = i18n.msg(
    "components.console_family_toast_desc", "Flat: no shadow, a hairline edge, a small radius.")
_FAMILY_WIZARD = i18n.msg("components.console_family_wizard", "Wizard")
_FAMILY_WIZARD_DESC = i18n.msg(
    "components.console_family_wizard_desc",
    "Four states, each with the progress of the four steps and the one current step. "
    "Back and Continue move between the states; the sample has no step logic.")

_WIZARD_PANELS = (
    (i18n.msg("components.console_wizard_1_title", "Prepare the frame"),
     i18n.msg("components.console_wizard_1_text", "Choose the software version for the new frame.")),
    (i18n.msg("components.console_wizard_2_title", "Flash the frame"),
     i18n.msg("components.console_wizard_2_text", "Write the software to the frame over USB.")),
    (i18n.msg("components.console_wizard_3_title", "Pair the frame"),
     i18n.msg("components.console_wizard_3_text", "Enter the code the frame shows on its screen.")),
    (i18n.msg("components.console_wizard_4_title", "Wait for the frame"),
     i18n.msg("components.console_wizard_4_text", "The frame reports in once it is online.")),
)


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


def _toast_sample():
    return sample(ui_components.toast_html(
        i18n.t(_TOAST_TITLE), i18n.t(_TOAST_DETAIL), role="", docked=True))


def _action(number, kind):
    """One in-page action of state `number`: Back to the state before, Continue to the one
    after, Finish to the top of the page."""
    if kind == "back":
        return ui_components.button_html(
            i18n.t(_BACK), "secondary", href="#" + _STATE_ID % (number - 1))
    target = "#" + _STATE_ID % (number + 1) if kind == "continue" else "#" + PAGE_ID
    label = _CONTINUE if kind == "continue" else _FINISH
    return ui_components.button_html(i18n.t(label), "primary", href=target)


def _state_html(number):
    """State `number` (1 to 4): the progress with that step current, its one panel and the
    actions that lead to its neighbours."""
    titles = [i18n.t(step) for step in STEPS]
    progress = console_only.wizard_progress_html(
        titles, number - 1, i18n.t(STEP_COUNT) % (number, len(STEPS)))
    heading, text = _WIZARD_PANELS[number - 1]
    actions = ("" if number == 1 else _action(number, "back")) + _action(
        number, "continue" if number < len(STEPS) else "finish")
    return (
        '<section class="console-wizard" id="%s">%s'
        '<div class="console-wizard__panel"><h3 class="text-heading">%s</h3><p>%s</p></div>'
        '<div class="console-wizard__actions">%s</div></section>'
    ) % (_STATE_ID % number, progress, _t(heading), _t(text), actions)


def wizard_states():
    """The four wizard states, in order."""
    return [_state_html(number) for number in range(1, len(STEPS) + 1)]


def _family(slug, title, description, body_html):
    label_id = (_FAMILY_ID % slug) + "-title"
    return (
        '<section class="console-family" id="%s" aria-labelledby="%s">%s'
        '<p class="text-hint">%s</p>%s</section>'
    ) % (_FAMILY_ID % slug, label_id,
         ui_groups.section_label(i18n.t(title), label_id), _t(description), body_html)


def render():
    """The page body: one section per Console variant, the wizard last."""
    families = (
        ("sidebar-item", _FAMILY_SIDEBAR, _FAMILY_SIDEBAR_DESC, _sidebar_sample()),
        ("key-value-rows", _FAMILY_ROWS, _FAMILY_ROWS_DESC, _rows_sample()),
        ("list-rows", _FAMILY_LISTS, _FAMILY_LISTS_DESC, _lists_sample()),
        ("table", _FAMILY_TABLE, _FAMILY_TABLE_DESC, _table_sample()),
        ("details-rows", _FAMILY_DETAILS, _FAMILY_DETAILS_DESC, _details_sample()),
        ("back-link", _FAMILY_BACK, _FAMILY_BACK_DESC, sample(back_link_sample())),
        ("editor-pictures", _FAMILY_EDITOR, _FAMILY_EDITOR_DESC, _editor_sample()),
        ("toast", _FAMILY_TOAST, _FAMILY_TOAST_DESC, _toast_sample()),
        ("wizard", _FAMILY_WIZARD, _FAMILY_WIZARD_DESC, sample("".join(wizard_states()))),
    )
    return '<div id="%s">%s</div>' % (
        PAGE_ID, "".join(_family(*family) for family in families))
