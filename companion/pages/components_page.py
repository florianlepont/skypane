# SPDX-License-Identifier: AGPL-3.0-only
"""The Components page: every shared UI component in every state, rendered
through the same Python helpers the pages use (never copied markup).

Admin-only reference. Each family lists the helpers it exercises
(`CATALOGUE`), so a helper that is not on the page cannot hide: the catalogue
test calls the page and checks that every listed helper ran, and that every
public helper of the component modules is either listed or named in `EXEMPT`
with the reason it is not a standalone component.

The page follows the reader's theme and language like any other page, so the
light/dark and English/French renders are the same markup.
"""
from typing import NamedTuple

import companion.layout  # noqa: F401  (loads the navigation before the component modules)
from companion import i18n
from companion.ui import components as ui_components, entity_list as ui_entity_list, filter as ui_filter, groups as ui_groups, modal as ui_modal, save_bar as ui_save_bar, segmented as ui_segmented
from companion.ui import base as ui_base
from companion import health_rows
from companion.pages import fleet_tiles, health_page
from companion.ui.base import escape_html

COMPONENTS_ROUTE = "/components"

TITLE = i18n.msg("components.title", "Components")
PURPOSE = i18n.msg(
    "components.purpose",
    "Every shared interface component in every state. The page follows the theme "
    "and language you have chosen: switch them in the More menu to see the others.")
LINK_TEXT = i18n.msg("components.link", "Interface components")
_INDEX_LABEL = i18n.msg("components.index_label", "Component families")
_HELPERS_LABEL = i18n.msg("components.helpers_label", "Helpers")
_TO_INDEX_LABEL = i18n.msg("components.to_index", "Back to the index")

_DEFAULT = i18n.msg("components.state_default", "Default")
_DISABLED = i18n.msg("components.state_disabled", "Disabled")
_LONG = i18n.msg("components.state_long_text", "Long text")
_ERROR = i18n.msg("components.state_error", "Error")
_EMPTY = i18n.msg("components.state_empty", "Empty")
_ON = i18n.msg("components.state_on", "On")
_OFF = i18n.msg("components.state_off", "Off")
_OPEN = i18n.msg("components.state_open", "Open")
_CLOSED = i18n.msg("components.state_closed", "Closed")

_SAVE = i18n.msg("components.sample_save", "Save changes")
_CANCEL = i18n.msg("components.sample_cancel", "Cancel")
_DELETE = i18n.msg("components.sample_delete", "Delete frame")
_LONG_LABEL = i18n.msg(
    "components.sample_long_label",
    "A deliberately long label that has to fit a phone without clipping")
_SAMPLE_NAME = i18n.msg("components.sample_name", "Frame name")
_SAMPLE_HELP = i18n.msg("components.sample_help", "Up to 40 characters.")
_SAMPLE_ERROR = i18n.msg("components.sample_error", "Enter a name of 1 to 40 characters.")
_SAMPLE_VALUE = i18n.msg("components.sample_value", "Kitchen frame")
_SAMPLE_LONG_VALUE = i18n.msg(
    "components.sample_long_value",
    "The frame in the kitchen next to the window, facing runway three")
_SAMPLE_SEARCH = i18n.msg("components.sample_search", "Search flights")
_SAMPLE_PLACEHOLDER = i18n.msg("components.sample_placeholder", "Callsign, airline or type")
_SAMPLE_CARD = i18n.msg("components.sample_card_title", "Frame settings")
_SAMPLE_ROW = i18n.msg("components.sample_row", "How often the frame connects to the server")
_SAMPLE_ROW_DETAIL = i18n.msg("components.sample_row_detail", "When the frame connects to the server to fetch the image")
_SAMPLE_VALUE_TEXT = i18n.msg("components.sample_row_value", "5 minutes")
_SAMPLE_TILE = i18n.msg("components.sample_tile", "Battery")
_SAMPLE_EMPTY_HEADING = i18n.msg("components.sample_empty_heading", "No flights yet")
_SAMPLE_EMPTY_BODY = i18n.msg(
    "components.sample_empty_body", "Flights appear here after the next poll cycle.")
_SAMPLE_FILTER_EMPTY = i18n.msg("components.sample_filter_empty", "No flight matches")
_SAMPLE_FILTER_EMPTY_BODY = i18n.msg(
    "components.sample_filter_empty_body", "Clear the search to see all 42 flights.")
_SAMPLE_TOAST_TITLE = i18n.msg("components.sample_toast_title", "Frame renamed")
_SAMPLE_TOAST_DETAIL = i18n.msg(
    "components.sample_toast_detail", "The new name shows everywhere.")
_SAMPLE_ACTION = i18n.msg("components.sample_toast_action", "Undo")
_SAMPLE_DIALOG = i18n.msg("components.sample_dialog_title", "Rename frame")
_SAMPLE_CONFIRM = i18n.msg("components.sample_confirm_title", "Delete this frame?")
_SAMPLE_CONFIRM_BODY = i18n.msg(
    "components.sample_confirm_body", "This cannot be undone.")
_SAMPLE_CONFIRM_DETAIL = i18n.msg(
    "components.sample_confirm_detail", "Nothing else is changed.")
_OPEN_DIALOG = i18n.msg("components.open_dialog", "Open the dialog")
_SAMPLE_CHOICE_TITLE = i18n.msg("components.sample_choice_title", "Unsaved changes")
_SAMPLE_CHOICE_TEXT = i18n.msg(
    "components.sample_choice_text", "You have changes that are not saved. What do you want to do?")
_CHOICE_PRIMARY = i18n.msg("components.sample_choice_primary", "Save and continue")
_CHOICE_SECONDARY = i18n.msg("components.sample_choice_secondary", "Discard")
_CHOICE_QUIET = i18n.msg("components.sample_choice_quiet", "Stay here")
_OPEN_CHOICE = i18n.msg("components.open_choice", "Open the three-way question")
_OPEN_CONFIRM = i18n.msg("components.open_confirm", "Open the confirmation")
_CLOSE = i18n.msg("components.close", "Close")
_SORT = i18n.msg("components.sample_sort", "Sort")
_SORT_NEWEST = i18n.msg("components.sample_sort_newest", "Newest first")
_SORT_OLDEST = i18n.msg("components.sample_sort_oldest", "Oldest first")
_SORT_AIRLINE = i18n.msg("components.sample_sort_airline", "Airline")
_ALL = i18n.msg("components.sample_all", "All")
_DEPARTURES = i18n.msg("components.sample_departures", "Departures")
_ARRIVALS = i18n.msg("components.sample_arrivals", "Arrivals")
_PAIRING = i18n.msg("components.sample_pairing", "Pairing")
_RELEASES = i18n.msg("components.sample_releases", "Releases")
_SAMPLE_ENTITY = i18n.msg("components.sample_entity", "Orly frame")
_SAMPLE_ENTITY_META = i18n.msg("components.sample_entity_meta", "owner@example.test")
_SAMPLE_ENTITY_LONG = i18n.msg(
    "components.sample_entity_long",
    "A frame with a very long name that should wrap inside its own row")
_ONLINE = i18n.msg("components.sample_online", "Online")
_STALE = i18n.msg("components.sample_stale", "Not heard for a while")
_OFFLINE = i18n.msg("components.sample_offline", "Offline")
_COL_AIRLINE = i18n.msg("components.sample_col_airline", "Airline")
_COL_FLIGHTS = i18n.msg("components.sample_col_flights", "Flights")
_COL_LAST = i18n.msg("components.sample_col_last", "Last seen")
_MENU_RENAME = i18n.msg("components.sample_menu_rename", "Rename")
_MENU_REMOVE = i18n.msg("components.sample_menu_remove", "Remove")
_MENU_LABEL = i18n.msg("components.sample_menu_label", "Row actions")
_WAKE = i18n.msg("components.sample_wake", "How often the frame connects (seconds)")
_QUIET = i18n.msg("components.sample_quiet", "Enable quiet hours")
_SWITCH_LABEL = i18n.msg("components.sample_switch_label", "Screen")
_SWITCH_ON = i18n.msg("components.sample_switch_on", "Screen on")
_SWITCH_OFF = i18n.msg("components.sample_switch_off", "Screen off")
_THEME = i18n.msg("components.sample_theme", "Theme")
_KIND_FLIGHT = i18n.msg("components.sample_kind_flight", "Flight")
_KIND_AIRCRAFT = i18n.msg("components.sample_kind_aircraft", "Aircraft")
_KIND_AIRLINE = i18n.msg("components.sample_kind_airline", "Airline")
_KIND_AIRLINE_LONG = i18n.msg(
    "components.sample_kind_airline_long", "Airline and aircraft family")
_SAMPLE_PILL = i18n.msg("components.sample_pill", "Success")
_SAMPLE_TILE_NEUTRAL = i18n.msg("components.sample_tile_neutral", "Neutral")
_SAMPLE_TILE_OK = i18n.msg("components.sample_tile_ok", "Healthy")
_SAMPLE_TILE_WARN = i18n.msg("components.sample_tile_warn", "Needs attention")
_SAMPLE_TILE_ERROR = i18n.msg("components.sample_tile_error", "Failing")
_BANNER = i18n.msg(
    "components.sample_banner", "The frame has not reported for an hour")
_STATUS_VERDICT = i18n.msg("components.sample_status_verdict", "Reporting normally")
_STATUS_DETAIL = i18n.msg("components.sample_status_detail", "Last report two minutes ago")
_STATUS_LABEL = i18n.msg("components.sample_status_label", "Last contact")
_SECTION_HEADING = i18n.msg("components.sample_section_heading", "Display")
_SECTION_DESCRIPTION = i18n.msg(
    "components.sample_section_description", "What the frame shows and when.")
_HEADER_TITLE = i18n.msg("components.sample_header_title", "Flight history")
_HEADER_PURPOSE = i18n.msg(
    "components.sample_header_purpose", "Every plane the frame has shown, newest first.")
_UNSAVED = i18n.msg("components.sample_unsaved", "2 unsaved changes")
_M_STATE_SAVE_BAR_REVEALED = i18n.msg(
    "components.state_save_bar_revealed",
    "Form page bar: hidden until a field changes (type in the field)")

_M_STATE_LINK = i18n.msg("components.state_link", "Link")
_M_STATE_ICON = i18n.msg("components.state_icon", "Icon")
_M_STATE_ICON_LINK = i18n.msg("components.state_icon_link", "Icon link")
_M_STATE_TITLE_ACTION = i18n.msg("components.state_title_action", "Title with icon action")
_RENAME = i18n.msg("components.sample_rename", "Rename frame")
_M_STATE_QUICK_ON = i18n.msg("components.state_quick_on", "Quick switch, on")
_M_STATE_QUICK_OFF = i18n.msg("components.state_quick_off", "Quick switch, off")
_M_STATE_FORM_SWITCH = i18n.msg("components.state_form_switch", "Form field switch")
_M_STATE_BUTTONS = i18n.msg("components.state_buttons", "Buttons that post")
_M_STATE_LINKS = i18n.msg("components.state_links", "Links to pages")
_M_STATE_CHIPS = i18n.msg("components.state_chips", "Filter chips")
_M_STATE_CHIP_LINKS = i18n.msg("components.state_chip_links", "Filter chips as links")
_M_STATE_CHIPS_SCROLL = i18n.msg(
    "components.state_chips_scroll", "Filter chips on one scrolling row")
_M_STATE_CONTROLS = i18n.msg(
    "components.state_filter_controls", "Filter controls: search, sort, info and chips")
_M_SAMPLE_INFO = i18n.msg("components.sample_info", "About this list")
_M_SAMPLE_INFO_BODY = i18n.msg(
    "components.sample_info_body", "The info button opens a short explanation of the list.")
_M_SAMPLE_APPLY = i18n.msg("components.sample_apply", "Apply")
_M_STATE_NUMBER = i18n.msg("components.state_number", "Number")
_M_SAMPLE_NUMBER_HINT = i18n.msg("components.sample_number_hint", "Default")
_M_STATE_SEARCH = i18n.msg("components.state_search", "Search")
_M_STATE_SEARCH_VALUE = i18n.msg("components.state_search_value", "Search with a value")
_M_STATE_ROW_MENU = i18n.msg("components.state_row_menu", "Row actions menu")
_M_STATE_ROWS = i18n.msg("components.state_rows", "Group of rows")
_M_STATE_PANEL = i18n.msg("components.state_panel", "Panel")
_M_STATE_SECTION_LABEL = i18n.msg("components.state_section_label", "Section label")
_M_STATE_SECTION_INTRO = i18n.msg("components.state_section_intro", "Section introduction")
_M_STATE_TILES = i18n.msg("components.state_tiles", "Tiles by status")
_M_STATE_STATUS_ROWS = i18n.msg("components.state_status_rows", "Status rows")
_M_STATE_PAGE_SECTION = i18n.msg(
    "components.state_page_section", "Page section, by status")
_M_STATE_FLEET_TILES = i18n.msg("components.state_fleet_tiles", "Frame tiles, by status")
_M_STATE_FLEET_TILE_LINK = i18n.msg(
    "components.state_fleet_tile_link", "Frame tile that links to its details")
_M_STATE_FLEET_TILES_COMPACT = i18n.msg(
    "components.state_fleet_tiles_compact", "Compact tiles, as on the System page")
_M_STATE_LINK_CARD = i18n.msg("components.state_link_card", "Link card")
_M_STATE_LINK_CARD_PLAIN = i18n.msg("components.state_link_card_plain", "Link card, title only")
_SAMPLE_LINK_CARD_SUB = i18n.msg("components.sample_link_card_subtitle", "Fleet, users, audit")
_M_STATE_TABLE = i18n.msg("components.state_table", "Table")
_M_STATE_TABLE_LONG = i18n.msg("components.state_table_long", "Table, long text")
_M_STATE_TABLE_EMPTY = i18n.msg("components.state_table_empty", "Table, empty")
_M_STATE_PILL = i18n.msg("components.state_pill", "Pill")
_M_STATE_PILL_TONES = i18n.msg("components.state_pill_tones", "Pill, status tones")
_SAMPLE_PILL_INFO = i18n.msg("components.sample_pill_info", "Update available")
_SAMPLE_PILL_WARN = i18n.msg("components.sample_pill_warn", "Install failed")
_M_STATE_DOTS = i18n.msg("components.state_dots", "Status dots")
_M_STATE_DOTS_QUIET = i18n.msg(
    "components.state_dots_quiet", "Status dots without a live signal")
_SAMPLE_DOT_HELD = i18n.msg("components.sample_dot_held", "Resting")
_SAMPLE_DOT_WAITING = i18n.msg("components.sample_dot_waiting", "Waiting for pairing")
_M_STATE_CHARGING = i18n.msg("components.state_charging", "Charging pill")
_M_STATE_TOASTS = i18n.msg("components.state_toasts", "Toasts by tone")
_M_STATE_TOAST_ACTIONS = i18n.msg("components.state_toast_actions", "Toasts with an action")
_M_STATE_TOAST_OFFLINE = i18n.msg(
    "components.state_toast_offline", "List not updated (no connection)")
_M_STATE_BANNER_ERROR = i18n.msg("components.state_banner_error", "Banner, error")
_M_STATE_BANNER_WARN = i18n.msg("components.state_banner_warn", "Banner, warning")
_M_STATE_FRAME_NOTICE = i18n.msg(
    "components.state_frame_notice", "Foreign-frame marker")
_SAMPLE_OWNER_EMAIL = "camille.durand@example.test"
_M_STATE_EMPTY_COMPACT = i18n.msg("components.state_empty_compact", "Compact, inside a card")
_M_STATE_EMPTY_SEARCH = i18n.msg("components.state_empty_search", "Search with no match")
_M_STATE_DIALOGS = i18n.msg("components.state_dialogs", "Dialogs (open them)")
_M_STATE_COMPACT_DIALOG = i18n.msg(
    "components.state_compact_dialog", "Short dialog (open it)")
_M_STATE_SAVE_BAR = i18n.msg("components.state_save_bar", "Save bar")
_M_STATE_SAVE_BAR_INLINE = i18n.msg(
    "components.state_save_bar_inline", "Save bar, inline in a card (phones)")
_M_STATE_HEADER_FULL = i18n.msg("components.state_header_full", "With purpose and action")
_M_FAMILY_HEADERS = i18n.msg("components.family_headers", "Page header")
_M_FAMILY_HEADERS_DESC = i18n.msg("components.family_headers_desc", "The title, the purpose line and the page's main action.")
_M_FAMILY_BUTTONS = i18n.msg("components.family_buttons", "Buttons")
_M_FAMILY_BUTTONS_DESC = i18n.msg("components.family_buttons_desc", "One button with four variants: primary for the page's main action, secondary for "
                        "everything else, ghost for a quiet action, danger for a destructive one.")
_M_FAMILY_SWITCHES = i18n.msg("components.family_switches", "Switches")
_M_FAMILY_SWITCHES_DESC = i18n.msg("components.family_switches_desc", "One switch: a button that flips at once, and the same drawing on a form checkbox.")
_M_FAMILY_SEGMENTED = i18n.msg("components.family_segmented", "Segmented controls and chips")
_M_FAMILY_SEGMENTED_DESC = i18n.msg("components.family_segmented_desc", "One track, one selected pill. Radios inside a form, buttons that post, links "
                        "between pages and filter chips all share it.")
_M_FAMILY_INPUTS = i18n.msg("components.family_inputs", "Inputs and search")
_M_FAMILY_INPUTS_DESC = i18n.msg("components.family_inputs_desc", "A labelled field runs the full width of its card; search is a field with an inline clear.")
_M_FAMILY_MENUS = i18n.msg("components.family_menus", "Menus and sort")
_M_FAMILY_MENUS_DESC = i18n.msg("components.family_menus_desc", "The sort menu and the row actions menu.")
_M_FAMILY_CARDS = i18n.msg("components.family_cards", "Cards, groups and tiles")
_M_FAMILY_CARDS_DESC = i18n.msg("components.family_cards_desc", "The surfaces pages are built from.")
_M_FAMILY_LISTS = i18n.msg("components.family_lists", "Lists and tables")
_M_FAMILY_LISTS_DESC = i18n.msg("components.family_lists_desc", "Entity rows with a status dot, and the data table.")
_M_FAMILY_BADGES = i18n.msg("components.family_badges", "Badges and status")
_M_FAMILY_BADGES_DESC = i18n.msg("components.family_badges_desc", "Pills, status dots and the charging pill.")
_M_FAMILY_MESSAGES = i18n.msg("components.family_messages", "Toasts and banners")
_M_FAMILY_MESSAGES_DESC = i18n.msg("components.family_messages_desc", "Shown docked here so they stay in the page; a real toast floats and fades.")
_M_FAMILY_EMPTY = i18n.msg("components.family_empty", "Empty states")
_M_FAMILY_EMPTY_DESC = i18n.msg("components.family_empty_desc", "What a list shows when there is nothing to list.")
_M_FAMILY_DIALOGS = i18n.msg("components.family_dialogs", "Dialogs and the save bar")
_M_FAMILY_DIALOGS_DESC = i18n.msg("components.family_dialogs_desc", "Open a dialog to see it; the save bar is shown in flow.")
_M_FAMILY_NAMES = i18n.msg("components.family_names", "Page names")
_M_FAMILY_MOTION = i18n.msg("components.family_motion", "Page opening and tab strips")
_M_FAMILY_MOTION_DESC = i18n.msg(
    "components.family_motion_desc",
    "Every page opens the same way and every tab strip moves the same way. Both are off "
    "under reduced motion.")
_M_STATE_OPENING = i18n.msg("components.state_opening", "Page opening")
_M_STATE_TAB_STRIP = i18n.msg("components.state_tab_strip", "Tab strip with its sliding thumb")
_M_STATE_TAB_CONTENT = i18n.msg("components.state_tab_content", "What a tab switch animates")
_OPENING_NOTE = i18n.msg(
    "components.sample_opening_note",
    "The header enters first, then the filters and the first blocks, one short step apart: "
    "a fade and a small rise. Lists, tables and the map never animate row by row.")
_TAB_CONTENT_NOTE = i18n.msg(
    "components.sample_tab_content_note",
    "A switch that loads another page replays the opening. A switch that changes the list in "
    "place fades the list once. \u201cLoad more\u201d brings its first new items in the same way.")
_M_FAMILY_NAMES_DESC = i18n.msg(
    "components.family_names_desc",
    "One name per page. The title, the document title, the sidebar and the headings use "
    "the full name; the phone tab bar shows a word of that name, never another word.")
_M_STATE_NAMES = i18n.msg("components.state_names", "Tab bar label and page name")
_M_STATE_SEARCH_STATUS = i18n.msg(
    "components.state_search_status", "Place search: pending, nothing found, failed")
_COL_TAB = i18n.msg("components.sample_col_tab", "Tab bar")
_COL_PAGE = i18n.msg("components.sample_col_page", "Page name")
_SEARCHING = i18n.msg("components.sample_searching", "Searching\u2026")
_NO_PLACE = i18n.msg("components.sample_no_place", "No place found")
_SEARCH_UNAVAILABLE = i18n.msg("components.sample_search_unavailable", "Search unavailable right now")
_VARIANT_LABELS = {
    "primary": i18n.msg("components.variant_primary", "Primary"),
    "secondary": i18n.msg("components.variant_secondary", "Secondary"),
    "ghost": i18n.msg("components.variant_ghost", "Ghost"),
    "danger": i18n.msg("components.variant_danger", "Destructive"),
}


# Family: its anchor slug, title, description, the helpers it renders (dotted
# `module.function` names of the component modules) and the builder returning
# its states.
Family = NamedTuple("Family", [
    ("slug", str), ("title", object), ("description", object), ("helpers", tuple),
    ("build", object)])

class State(NamedTuple):
    label: object
    html: str


def _t_raw(message):
    """The message as plain text, not HTML-escaped: the component helpers
    escape the labels they are given and the page escapes the rest with
    `_esc`, so escaping here too would show an entity instead of the
    character."""
    return i18n.t(message)


def _esc(value):
    return escape_html(value)


# --- Buttons ---------------------------------------------------------------

def _buttons():
    states = []
    for variant in ui_components.BUTTON_VARIANTS:
        states.append(State(
            _VARIANT_LABELS[variant],
            ui_components.button_html(_t_raw(_SAVE if variant != "danger" else _DELETE), variant)))
    states.append(State(
        _DISABLED, ui_components.button_html(
            _t_raw(_SAVE), "primary", attrs=" disabled")
        + ui_components.button_html(_t_raw(_CANCEL), "secondary", attrs=" disabled")))
    states.append(State(
        _M_STATE_LINK,
        ui_components.button_html(_t_raw(_CANCEL), "secondary", href=COMPONENTS_ROUTE)))
    states.append(State(
        _LONG, ui_components.button_html(_t_raw(_LONG_LABEL), "secondary")))
    states.append(State(
        _M_STATE_ICON,
        ui_components.icon_button_html("icon-close", _t_raw(_CLOSE))
        + ui_components.icon_button_html("icon-close", _t_raw(_CLOSE), "danger")))
    states.append(State(
        _M_STATE_ICON_LINK,
        ui_components.icon_link_html("icon-pencil", _t_raw(_RENAME), COMPONENTS_ROUTE)))
    return states


# --- Switches --------------------------------------------------------------

def _switches():
    label = ('<span id="components-switch-label">%s</span> '
             % _esc(_t_raw(_SWITCH_LABEL)))
    on_state = ui_components.quick_switch_state_html(
        "components-switch-on-state", _t_raw(_SWITCH_ON), _t_raw(_SWITCH_OFF), True)
    off_state = ui_components.quick_switch_state_html(
        "components-switch-off-state", _t_raw(_SWITCH_ON), _t_raw(_SWITCH_OFF), False)
    return [
        State(_ON, ui_components.switch_button_html(
            True, ' aria-label="%s"' % _esc(_t_raw(_SWITCH_LABEL)))),
        State(_OFF, ui_components.switch_button_html(
            False, ' aria-label="%s"' % _esc(_t_raw(_SWITCH_LABEL)))),
        State(_DISABLED, ui_components.switch_button_html(
            True, ' aria-label="%s" disabled' % _esc(_t_raw(_SWITCH_LABEL)))
            + ui_components.switch_button_html(
                False, ' aria-label="%s" disabled' % _esc(_t_raw(_SWITCH_LABEL)))),
        State(_M_STATE_QUICK_ON,
              label + on_state + ui_components.quick_switch_html(
                  "/quiet-hours", "/", True, "components-switch-label",
                  "components-switch-on-state")),
        State(_M_STATE_QUICK_OFF,
              label + off_state + ui_components.quick_switch_html(
                  "/quiet-hours", "/", False, "components-switch-label",
                  "components-switch-off-state")),
        State(_M_STATE_FORM_SWITCH,
              ui_components.form_switch_html("components-form-on", "components_on", _t_raw(_QUIET), True)
              + ui_components.form_switch_html("components-form-off", "components_off", _t_raw(_QUIET))),
    ]


# --- Segmented controls ------------------------------------------------------

def _segmented():
    radios = [
        ("components-kind-%s" % key, "components_kind", key, _t_raw(label), _t_raw(label), key == "flight")
        for key, label in (
            ("flight", _KIND_FLIGHT), ("aircraft", _KIND_AIRCRAFT), ("airline", _KIND_AIRLINE))]
    long_radios = [
        ("components-long-%s" % key, "components_long", key, _t_raw(label), _t_raw(label), key == "airline")
        for key, label in (
            ("flight", _KIND_FLIGHT), ("airline", _KIND_AIRLINE_LONG),
            ("aircraft", _KIND_AIRCRAFT))]
    buttons = [
        ("components_theme", key, _t_raw(label), key == "dark", "", "")
        for key, label in (("auto", _ALL), ("light", _DEPARTURES), ("dark", _ARRIVALS))]
    links = [
        ("#components-segmented", "<span>%s</span>" % _esc(_t_raw(label)), key == "departures", "")
        for key, label in (
            ("departures", _DEPARTURES), ("arrivals", _ARRIVALS), ("pairing", _PAIRING),
            ("releases", _RELEASES))]
    chips = [
        ("", _t_raw(_ALL)), ("departing", _t_raw(_DEPARTURES)), ("arriving", _t_raw(_ARRIVALS))]
    return [
        State(_DEFAULT, ui_segmented.segmented_radios_html(radios)),
        State(_LONG, ui_segmented.segmented_radios_html(long_radios)),
        State(_M_STATE_BUTTONS,
              ui_segmented.segmented_buttons_html(
                  'method="post" action="%s" aria-label="%s"' % (
                      COMPONENTS_ROUTE, _esc(_t_raw(_THEME))), buttons)),
        State(_M_STATE_LINKS,
              ui_segmented.segmented_links_html(links, _t_raw(_INDEX_LABEL))),
        State(_M_STATE_CHIPS,
              ui_filter.filter_bar_html(
                  "components-chips-search", _t_raw(_SAMPLE_SEARCH), _t_raw(_SAMPLE_PLACEHOLDER),
                  "%d of %d", 42, 42, _t_raw(_SAMPLE_FILTER_EMPTY), _t_raw(_SAMPLE_FILTER_EMPTY_BODY),
                  chips=chips, chips_legend=_t_raw(_INDEX_LABEL), search_in_bar=False)),
        # Its own form: the chip radios share one group name, so a second chip
        # row outside a form would uncheck the first one's selection.
        State(_M_STATE_CHIPS_SCROLL,
              '<form method="get" action="%s">%s</form>' % (
                  COMPONENTS_ROUTE, ui_filter.filter_bar_html(
                      "components-scroll-chips-search", _t_raw(_SAMPLE_SEARCH),
                      _t_raw(_SAMPLE_PLACEHOLDER), "%d of %d", 42, 42,
                      _t_raw(_SAMPLE_FILTER_EMPTY), _t_raw(_SAMPLE_FILTER_EMPTY_BODY),
                      chips=chips, chips_legend=_t_raw(_INDEX_LABEL), search_in_bar=False,
                      chips_scroll=True))),
        State(_M_STATE_CONTROLS, _filter_controls_sample()),
        State(_M_STATE_CHIP_LINKS,
              ui_filter.chip_links_html(
                  [("#components-segmented", _t_raw(label), index == 0)
                   for index, label in enumerate(
                       (_ALL, _PAIRING, _DEPARTURES, _ARRIVALS, _RELEASES, _SAMPLE_PILL))],
                  _t_raw(_INDEX_LABEL))),
    ]


def _filter_controls_sample():
    """The shared filter controls with the sample chips and a sort menu."""
    values = (("newest", _SORT_NEWEST), ("oldest", _SORT_OLDEST), ("airline", _SORT_AIRLINE))
    chips = [("", _t_raw(_ALL), 42), ("departing", _t_raw(_DEPARTURES), 25), ("arriving", _t_raw(_ARRIVALS), 17)]
    return ui_filter.controls_html(
        COMPONENTS_ROUTE,
        ui_filter.server_search_html(
            "components-controls-search", _t_raw(_SAMPLE_SEARCH), _t_raw(_SAMPLE_PLACEHOLDER),
            "q", "", COMPONENTS_ROUTE),
        ui_filter.sort_menu_html("components_controls_sort", values, "newest", _SORT),
        ui_filter.info_menu_html(
            _M_SAMPLE_INFO, "<p class=\"text-body\">%s</p>" % _esc(_t_raw(_M_SAMPLE_INFO_BODY))),
        ui_filter.chips_row_html(
            chips, _t_raw(_INDEX_LABEL), ("components_kind", "", "")),
        _t_raw(_M_SAMPLE_APPLY))


# --- Inputs ------------------------------------------------------------------

def _inputs():
    field = ui_components.text_field_html
    error = ui_modal.field_error_html("components", "name", _t_raw(_SAMPLE_ERROR))
    search = ui_filter.named_search_html(
        "components-title-search", _t_raw(_SAMPLE_SEARCH), _t_raw(_SAMPLE_PLACEHOLDER), "q", "", 60)
    search_form = ui_filter.server_search_html(
        "components-search-form-field", _t_raw(_SAMPLE_SEARCH),
        _t_raw(_SAMPLE_PLACEHOLDER), "q", _t_raw(_SAMPLE_VALUE), COMPONENTS_ROUTE)
    return [
        State(_DEFAULT, field(
            "components-name", "name", _t_raw(_SAMPLE_NAME), _t_raw(_SAMPLE_VALUE), _t_raw(_SAMPLE_HELP))),
        State(_LONG, field(
            "components-long", "long", _t_raw(_SAMPLE_NAME), _t_raw(_SAMPLE_LONG_VALUE), _t_raw(_SAMPLE_HELP))),
        State(_ERROR, field(
            "components-error", "error", _t_raw(_SAMPLE_NAME), "", "", error,
            ' aria-invalid="true" aria-describedby="%s"' % _esc(
                ui_modal.error_id("components", "name")))),
        State(_DISABLED, field(
            "components-disabled", "disabled", _t_raw(_SAMPLE_NAME), _t_raw(_SAMPLE_VALUE), "",
            input_attrs=" disabled")),
        State(_M_STATE_NUMBER, field(
            "components-number", "wake", _t_raw(_WAKE), "", "", input_type="number",
            input_attrs=' min="30" max="3600" placeholder="%s"' % _esc(
                _t_raw(_M_SAMPLE_NUMBER_HINT)))),
        State(_M_STATE_SEARCH,
              '<form class="filter-bar" method="get" action="%s">%s</form>' % (
                  COMPONENTS_ROUTE, search)),
        State(_M_STATE_SEARCH_VALUE,
              '<form class="filter-bar" method="get" action="%s">%s</form>' % (
                  COMPONENTS_ROUTE, search_form)),
    ]


# --- Menus and sort -----------------------------------------------------------

def _menus():
    values = ((("newest", _SORT_NEWEST), ("oldest", _SORT_OLDEST), ("airline", _SORT_AIRLINE)))
    closed = ui_filter.sort_menu_html("components_sort", values, "newest", _SORT)
    opened = ui_filter.sort_menu_html(
        "components_sort_open", values, "airline", _SORT).replace(
            "<details ", "<details open ", 1)
    menu = ui_entity_list.row_menu_html(
        _t_raw(_MENU_LABEL), [(_t_raw(_MENU_RENAME), COMPONENTS_ROUTE, False),
                          (_t_raw(_MENU_REMOVE), COMPONENTS_ROUTE, True)])
    return [
        State(_CLOSED, '<div class="components-menu-host">%s</div>' % closed),
        State(_OPEN, '<div class="components-menu-host components-menu-host--open">%s</div>' % opened),
        State(_M_STATE_ROW_MENU,
              '<div class="components-menu-host">%s</div>' % menu),
    ]


# --- Cards, groups and tiles --------------------------------------------------

_TILE_STATES = (
    ("ok", _SAMPLE_TILE_OK), ("warn", _SAMPLE_TILE_WARN), ("error", _SAMPLE_TILE_ERROR),
    ("off", _SAMPLE_TILE_NEUTRAL))


def _page_sections():
    """The page-level card plain and in each status, as the pages draw it."""
    return "".join(
        '<section class="%s"><h3 class="text-heading">%s</h3><p class="text-body">%s</p></section>'
        % (" ".join(filter(None, ("page-section", ui_components.card_status_class(
            "page-section", status)))), _esc(_t_raw(heading)), _esc(_t_raw(_SECTION_DESCRIPTION)))
        for status, heading in ((None, _SECTION_HEADING),) + _TILE_STATES[:3])


def _frame_tiles():
    """The frame page's State tiles in each status: the state shows in the
    tile's icon and its words, never in colour alone."""
    return '<ul class="fleet-tiles fleet-tiles--rows">%s</ul>' % "".join(
        fleet_tiles._tile(
            None, status, health_rows.STATE_ICON_IDS[status], _t_raw(_SAMPLE_TILE),
            _esc(_t_raw(value)), _esc(_t_raw(_STATUS_DETAIL)))
        for status, value in _TILE_STATES)


def _frame_tiles_linking():
    """A tile that links to the page holding its story (the Details mark), and
    the wide tile that spans the grid."""
    return '<ul class="fleet-tiles fleet-tiles--rows">%s%s</ul>' % (
        fleet_tiles._tile(
            COMPONENTS_ROUTE, "ok", "icon-battery", _t_raw(_SAMPLE_TILE),
            _esc(_t_raw(_SAMPLE_TILE_OK)), _esc(_t_raw(_STATUS_DETAIL))),
        fleet_tiles._tile(
            COMPONENTS_ROUTE, "warn", "icon-battery", _t_raw(_SAMPLE_TILE),
            _esc(_t_raw(_SAMPLE_TILE_WARN)), _esc(_t_raw(_STATUS_DETAIL)), wide=True))


def _frame_tiles_compact():
    """The System page's compact tiles: the border takes the colour of a topic
    that needs attention, and the state word stays in the headline."""
    return fleet_tiles.system_tiles_html([
        health_page.SystemTile(
            "components-%s" % status, status, health_rows.STATE_ICON_IDS[status],
            _t_raw(_SAMPLE_TILE), _t_raw(value), "")
        for status, value in _TILE_STATES])


def _cards():
    rows = (
        ui_groups.row(_t_raw(_SAMPLE_ROW), detail=_t_raw(_SAMPLE_ROW_DETAIL), icon="icon-device",
                      value_html=_esc(_t_raw(_SAMPLE_VALUE_TEXT)), href=COMPONENTS_ROUTE)
        + ui_groups.row(_t_raw(_SAMPLE_ROW), value_html=_esc(_t_raw(_SAMPLE_VALUE_TEXT)))
        + ui_groups.row(
            _t_raw(_LONG_LABEL), detail=_t_raw(_SAMPLE_ROW_DETAIL),
            trailing_html=ui_components.switch_button_html(
                True, ' aria-label="%s"' % _esc(_t_raw(_SWITCH_LABEL)))))
    tiles = "".join(
        ui_components.stat_tile(_t_raw(_SAMPLE_TILE), _esc(_t_raw(body)), status=status)
        for status, body in (
            (None, _SAMPLE_TILE_NEUTRAL), ("ok", _SAMPLE_TILE_OK),
            ("warn", _SAMPLE_TILE_WARN), ("error", _SAMPLE_TILE_ERROR)))
    status_rows = "".join(
        ui_components.status_row(_t_raw(_STATUS_LABEL), _t_raw(_STATUS_VERDICT), _t_raw(_STATUS_DETAIL), state)
        for state in ("ok", "warn", "error"))
    return [
        State(_M_STATE_ROWS,
              ui_groups.group(rows, _t_raw(_SAMPLE_CARD), "components-group-label")),
        State(_M_STATE_PANEL,
              ui_groups.group_panel(
                  "<p class=\"text-body\">%s</p>" % _esc(_t_raw(_SAMPLE_ROW_DETAIL)),
                  _t_raw(_SAMPLE_CARD), "components-panel-label")),
        State(_M_STATE_SECTION_LABEL,
              ui_groups.section_label(_t_raw(_SECTION_HEADING)) + ui_groups.chip_html("icon-device")),
        State(_M_STATE_SECTION_INTRO,
              ui_components.section_intro_html(
                  "components-intro", _t_raw(_SECTION_HEADING), _t_raw(_SECTION_DESCRIPTION))),
        State(_M_STATE_TILES,
              '<div class="components-tiles">%s</div>' % tiles),
        State(_M_STATE_STATUS_ROWS, status_rows),
        State(_M_STATE_PAGE_SECTION, _page_sections()),
        State(_M_STATE_FLEET_TILES, _frame_tiles()),
        State(_M_STATE_FLEET_TILE_LINK, _frame_tiles_linking()),
        State(_M_STATE_FLEET_TILES_COMPACT, _frame_tiles_compact()),
        State(_M_STATE_LINK_CARD,
              ui_components.link_card_html(
                  COMPONENTS_ROUTE, "icon-shield", _t_raw(_SAMPLE_CARD),
                  _t_raw(_SAMPLE_LINK_CARD_SUB))
              + ui_components.link_card_html(
                  COMPONENTS_ROUTE, "icon-shield", _t_raw(_LONG_LABEL),
                  _t_raw(_SAMPLE_LONG_VALUE))),
        State(_M_STATE_LINK_CARD_PLAIN,
              ui_components.link_card_html(COMPONENTS_ROUTE, "icon-device", _t_raw(_SAMPLE_CARD))),
    ]


# --- Lists and tables ----------------------------------------------------------

def _lists():
    dot = ui_components.status_dot
    rows = (
        ui_entity_list.entity_row_html(
            dot("ok", _t_raw(_ONLINE), visually_hide_label=True), _t_raw(_SAMPLE_ENTITY),
            _t_raw(_SAMPLE_ENTITY_META), ui_components.pill_html(_t_raw(_SAMPLE_PILL)),
            ui_entity_list.row_menu_html(
                _t_raw(_MENU_LABEL), [(_t_raw(_MENU_RENAME), COMPONENTS_ROUTE, False)]),
            href=COMPONENTS_ROUTE)
        + ui_entity_list.entity_row_html(
            dot("warn", _t_raw(_STALE), visually_hide_label=True), _t_raw(_SAMPLE_ENTITY_LONG),
            _t_raw(_SAMPLE_ENTITY_META), "", ""))
    table = ui_components.data_table(
        [_t_raw(_COL_AIRLINE), _t_raw(_COL_FLIGHTS), _t_raw(_COL_LAST)],
        [["Air France", "12", "10:42"], ["Transavia France", "7", "09:15"]],
        mono_columns=(1,))
    long_table = ui_components.data_table(
        [_t_raw(_COL_AIRLINE), _t_raw(_COL_FLIGHTS), _t_raw(_COL_LAST)],
        [[_t_raw(_SAMPLE_ENTITY_LONG), "1204", "10:42"]], mono_columns=(1,))
    return [
        State(_DEFAULT, ui_entity_list.entity_list_html(
            rows, ui_entity_list.count_line_html("2 frames"))),
        State(_M_STATE_TABLE, table),
        State(_M_STATE_TABLE_LONG, long_table),
        State(_M_STATE_TABLE_EMPTY,
              ui_components.data_table([_t_raw(_COL_AIRLINE)], [])),
        State(_M_STATE_SEARCH_STATUS, _search_status_html()),
    ]


def _search_status_html():
    """The last row of the Location search's suggestion list, in its three
    states, in the markup the page script builds."""
    def row(kind, spinner, message):
        return (
            '<li class="place-results__status text-label" role="presentation" data-status="%s">'
            '%s%s</li>') % (
                kind, '<span class="place-loading__spinner" aria-hidden="true"></span>'
                if spinner else "", _esc(_t_raw(message)))
    return '<ul class="place-results__list">%s%s%s</ul>' % (
        row("searching", True, _SEARCHING), row("none", False, _NO_PLACE),
        row("failed", False, _SEARCH_UNAVAILABLE))


def _motion():
    """The shared page opening and the shared tab strip, as the pages use them."""
    links = [
        ("#components-motion", "<span>%s</span>" % _esc(_t_raw(label)), index == 0, "")
        for index, label in enumerate((_DEPARTURES, _ARRIVALS, _RELEASES))]
    return [
        State(_M_STATE_OPENING, '<p class="text-body">%s</p>' % _esc(_t_raw(_OPENING_NOTE))),
        State(_M_STATE_TAB_STRIP, ui_segmented.segmented_links_html(
            links, _t_raw(_INDEX_LABEL), nav_attrs=' data-tabs="components-motion"')),
        State(_M_STATE_TAB_CONTENT, '<p class="text-body">%s</p>' % _esc(_t_raw(_TAB_CONTENT_NOTE))),
    ]


def _names():
    """Every personal and frame-tool page with the label its phone tab shows
    (the full name when it fits) beside its page name, in the current language."""
    rows = []
    for _group, entries in ui_base.NAV_GROUPS:
        for route, label in entries:
            rows.append([_t_raw(label), _t_raw(label)])
    return [State(_M_STATE_NAMES, ui_components.data_table(
        [_t_raw(_COL_TAB), _t_raw(_COL_PAGE)], rows))]


# --- Badges and pills --------------------------------------------------------------

def _badges():
    dots = "".join(
        '<p class="text-body">%s</p>' % ui_components.status_dot(state, _t_raw(label))
        for state, label in (("ok", _ONLINE), ("warn", _STALE), ("error", _OFFLINE)))
    quiet_dots = "".join(
        '<p class="text-body">%s</p>' % ui_components.status_dot(state, _t_raw(label))
        for state, label in (("off", _SAMPLE_DOT_HELD), ("hollow", _SAMPLE_DOT_WAITING)))
    return [
        State(_M_STATE_PILL,
              ui_components.pill_html(_t_raw(_SAMPLE_PILL))),
        State(_M_STATE_PILL_TONES, "".join(
            ui_components.pill_html(_t_raw(label), tone=tone)
            for tone, label in (
                ("ok", _SAMPLE_PILL), ("info", _SAMPLE_PILL_INFO),
                ("warn", _SAMPLE_PILL_WARN)))),
        State(_M_STATE_DOTS, dots),
        State(_M_STATE_DOTS_QUIET, quiet_dots),
        State(_M_STATE_CHARGING,
              ui_components.battery_charging_pill_html()),
    ]


# --- Messages -----------------------------------------------------------------------

def _messages():
    toast = ui_components.toast_html
    tones = "".join(
        toast(_t_raw(_SAMPLE_TOAST_TITLE), _t_raw(_SAMPLE_TOAST_DETAIL), tone=tone, role="", docked=True)
        for tone in ui_components.TOAST_TONES)
    link_action = toast(
        _t_raw(_SAMPLE_TOAST_TITLE), _t_raw(_SAMPLE_TOAST_DETAIL), role="", docked=True,
        action_html=ui_components.toast_link_action_html(COMPONENTS_ROUTE, _t_raw(_SAMPLE_ACTION)))
    post_action = toast(
        _t_raw(_SAMPLE_TOAST_TITLE), _t_raw(_SAMPLE_TOAST_DETAIL), role="", docked=True,
        action_html=ui_components.toast_post_action_html(
            COMPONENTS_ROUTE, (("components", "1"),), _t_raw(_SAMPLE_ACTION)))
    # What a server-answered list shows when its request gets no answer: the
    # toast its hidden template holds, shown docked here.
    offline_title, offline_detail = ui_components.split_toast_message(
        _t_raw(ui_filter.LIST_OFFLINE_TEXT))
    offline = toast(
        offline_title, offline_detail, tone=ui_components.TOAST_TONE_ERROR, role="", docked=True)
    return [
        State(_M_STATE_TOASTS, tones),
        State(_M_STATE_TOAST_ACTIONS, link_action + post_action),
        State(_M_STATE_TOAST_OFFLINE, offline + ui_filter.list_offline_template_html()),
        State(_M_STATE_BANNER_ERROR,
              ui_components.anomaly_banner(_t_raw(_BANNER))),
        State(_M_STATE_BANNER_WARN,
              ui_components.anomaly_banner(_t_raw(_BANNER), "warn")),
        State(_M_STATE_FRAME_NOTICE,
              ui_components.frame_notice_markup(_SAMPLE_OWNER_EMAIL, COMPONENTS_ROUTE)),
    ]


# --- Empty states ---------------------------------------------------------------------

def _empty_states():
    return [
        State(_EMPTY, ui_components.empty_state(
            _t_raw(_SAMPLE_EMPTY_HEADING), _t_raw(_SAMPLE_EMPTY_BODY))),
        State(_M_STATE_EMPTY_COMPACT,
              ui_components.empty_state(
                  _t_raw(_SAMPLE_EMPTY_HEADING), _t_raw(_SAMPLE_EMPTY_BODY), compact=True)),
        State(_M_STATE_EMPTY_SEARCH,
              ui_filter.filter_empty_html(
                  _t_raw(_SAMPLE_FILTER_EMPTY), _t_raw(_SAMPLE_FILTER_EMPTY_BODY),
                  ui_components.button_html(
                      _t_raw(ui_filter.FILTER_CLEAR_TEXT), "secondary", href=COMPONENTS_ROUTE),
                  "")),
    ]


# --- Dialogs and the save bar -----------------------------------------------------------

def _dialogs():
    field = ui_components.text_field_html(
        "components-dialog-name", "name", _t_raw(_SAMPLE_NAME), _t_raw(_SAMPLE_VALUE), _t_raw(_SAMPLE_HELP))
    dialog = ui_modal.dialog_html(
        "components-dialog", _t_raw(_SAMPLE_DIALOG), COMPONENTS_ROUTE, ui_components.csrf_field(),
        field, _t_raw(_SAVE), _t_raw(_CANCEL), COMPONENTS_ROUTE)
    confirm = ui_modal.dialog_html(
        "components-confirm", _t_raw(_SAMPLE_CONFIRM), COMPONENTS_ROUTE, ui_components.csrf_field(),
        '<p class="text-body">%s</p>%s%s' % (
            _esc(_t_raw(_SAMPLE_CONFIRM_BODY)),
            ui_modal.effects_html(((_t_raw(_SAMPLE_CONFIRM_BODY), False),)),
            ui_modal.more_html('<p class="text-body">%s</p>' % _esc(_t_raw(_SAMPLE_CONFIRM_DETAIL)))),
        _t_raw(_DELETE), _t_raw(_CANCEL),
        COMPONENTS_ROUTE, destructive=True, confirm_only=True)
    sections = ui_modal.sections_dialog_html(
        "components-sections", _t_raw(_SAMPLE_DIALOG), "", "<p class=\"text-body\">%s</p>" % _esc(
            _t_raw(_SAMPLE_CONFIRM_BODY)), _t_raw(_CLOSE), COMPONENTS_ROUTE)
    choice = ui_modal.choice_dialog_html(
        "components-choice", _t_raw(_SAMPLE_CHOICE_TITLE), _t_raw(_SAMPLE_CHOICE_TEXT),
        _t_raw(_CHOICE_PRIMARY), _t_raw(_CHOICE_SECONDARY), _t_raw(_CHOICE_QUIET), "components-choice")
    compact = ui_modal.dialog_html(
        "components-compact", _t_raw(_SAMPLE_DIALOG), COMPONENTS_ROUTE, ui_components.csrf_field(),
        ui_components.text_field_html(
            "components-compact-name", "name", _t_raw(_SAMPLE_NAME), _t_raw(_SAMPLE_VALUE), ""),
        _t_raw(_SAVE), _t_raw(_CANCEL), COMPONENTS_ROUTE, variant="compact")
    triggers = (
        ui_modal.trigger_html(
            "components-dialog", _esc(_t_raw(_OPEN_DIALOG)), "btn btn--secondary")
        + ui_modal.trigger_html(
            "components-confirm", _esc(_t_raw(_OPEN_CONFIRM)), "btn btn--danger")
        + ui_modal.trigger_html(
            "components-choice", _esc(_t_raw(_OPEN_CHOICE)), "btn btn--secondary")
        + ui_modal.trigger_html(
            "components-sections", _esc(_t_raw(_SAMPLE_DIALOG)), "btn btn--ghost"))
    leave = ui_save_bar.leave_dialog_html()
    bar = ui_save_bar.save_bar_html(
        "components-bar-form", cancel_href=COMPONENTS_ROUTE, title=_t_raw(_UNSAVED))
    inline_bar = ui_save_bar.save_bar_html(
        "components-bar-form", cancel_href=COMPONENTS_ROUTE, title=_t_raw(_UNSAVED), inline=True)
    revealed_bar = ui_save_bar.save_bar_html(
        "components-page-bar-form", cancel_href=COMPONENTS_ROUTE, title=_t_raw(_UNSAVED),
        reveal_on_change=True)
    revealed = (
        '<form id="components-page-bar-form" method="post" action="%s" class="components-page-bar">'
        '%s%s</form><div class="components-save-bar">%s</div>' % (
            COMPONENTS_ROUTE, ui_components.csrf_field(),
            ui_components.text_field_html(
                "components-page-bar-field", "sample", _t_raw(_SAMPLE_VALUE), "", "",
                "", ' autocomplete="off"'),
            revealed_bar))
    return [
        State(_M_STATE_SAVE_BAR_REVEALED, revealed),
        State(_M_STATE_DIALOGS,
              '<div class="components-triggers">%s</div>%s%s%s%s%s' % (
                  triggers, dialog, confirm, choice, sections, leave)),
        State(_M_STATE_COMPACT_DIALOG,
              '<div class="components-triggers">%s</div>%s' % (
                  ui_modal.trigger_html(
                      "components-compact", _esc(_t_raw(_OPEN_DIALOG)), "btn btn--secondary"),
                  compact)),
        State(_M_STATE_SAVE_BAR,
              '<div class="components-save-bar">%s</div>' % bar),
        State(_M_STATE_SAVE_BAR_INLINE,
              '<div class="components-save-bar components-save-bar--inline">'
              '<p class="text-body">%s</p>%s</div>' % (_esc(_t_raw(_SAMPLE_VALUE)), inline_bar)),
    ]


# --- Page header --------------------------------------------------------------------------

def _headers():
    return [
        State(_DEFAULT, ui_components.page_header(_t_raw(_HEADER_TITLE)).replace(
            ui_components.FLASH_SLOT_MARKER, "")),
        State(_M_STATE_HEADER_FULL,
              ui_components.page_header(
                  _t_raw(_HEADER_TITLE), _t_raw(_HEADER_PURPOSE),
                  action_html=ui_components.button_html(_t_raw(_SAVE), "primary")).replace(
                      ui_components.FLASH_SLOT_MARKER, "")),
        State(_M_STATE_TITLE_ACTION,
              ui_components.title_action_html(
                  _t_raw(_SAMPLE_VALUE),
                  ui_components.icon_link_html(
                      "icon-pencil", _t_raw(_RENAME), COMPONENTS_ROUTE))),
    ]


CATALOGUE = (
    Family("headers", _M_FAMILY_HEADERS,
           _M_FAMILY_HEADERS_DESC,
           ("ui_components.page_header", "ui_components.title_action_html"), _headers),
    Family("buttons", _M_FAMILY_BUTTONS,
           _M_FAMILY_BUTTONS_DESC,
           ("ui_components.button_html", "ui_components.icon_button_html",
            "ui_components.icon_link_html"), _buttons),
    Family("switches", _M_FAMILY_SWITCHES,
           _M_FAMILY_SWITCHES_DESC,
           ("ui_components.switch_button_html", "ui_components.quick_switch_html",
            "ui_components.quick_switch_state_html", "ui_components.form_switch_html"), _switches),
    Family("segmented", _M_FAMILY_SEGMENTED,
           _M_FAMILY_SEGMENTED_DESC,
           ("ui_segmented.segmented_radios_html", "ui_segmented.segmented_buttons_html",
            "ui_segmented.segmented_links_html", "ui_filter.filter_bar_html",
            "ui_filter.chip_links_html", "ui_filter.controls_html", "ui_filter.chips_row_html",
            "ui_filter.info_menu_html"), _segmented),
    Family("inputs", _M_FAMILY_INPUTS,
           _M_FAMILY_INPUTS_DESC,
           ("ui_components.text_field_html", "ui_modal.field_error_html",
            "ui_filter.named_search_html", "ui_filter.server_search_html"), _inputs),
    Family("menus", _M_FAMILY_MENUS,
           _M_FAMILY_MENUS_DESC,
           ("ui_filter.sort_menu_html", "ui_entity_list.row_menu_html"), _menus),
    Family("cards", _M_FAMILY_CARDS,
           _M_FAMILY_CARDS_DESC,
           ("ui_groups.group", "ui_groups.group_panel", "ui_groups.row", "ui_groups.section_label",
            "ui_groups.chip_html", "ui_components.section_intro_html",
            "ui_components.stat_tile", "ui_components.status_row",
            "ui_components.link_card_html"), _cards),
    Family("lists", _M_FAMILY_LISTS,
           _M_FAMILY_LISTS_DESC,
           ("ui_entity_list.entity_list_html", "ui_entity_list.count_line_html",
            "ui_entity_list.entity_row_html", "ui_components.data_table"), _lists),
    Family("badges", _M_FAMILY_BADGES,
           _M_FAMILY_BADGES_DESC,
           ("ui_components.pill_html", "ui_components.status_dot",
            "ui_components.battery_charging_pill_html"), _badges),
    Family("messages", _M_FAMILY_MESSAGES,
           _M_FAMILY_MESSAGES_DESC,
           ("ui_components.toast_html", "ui_components.toast_link_action_html",
            "ui_components.toast_post_action_html", "ui_filter.list_offline_template_html",
            "ui_components.anomaly_banner", "ui_components.frame_notice_markup"), _messages),
    Family("empty", _M_FAMILY_EMPTY,
           _M_FAMILY_EMPTY_DESC,
           ("ui_components.empty_state", "ui_filter.filter_empty_html"), _empty_states),
    Family("dialogs", _M_FAMILY_DIALOGS,
           _M_FAMILY_DIALOGS_DESC,
           ("ui_modal.dialog_html", "ui_modal.choice_dialog_html", "ui_modal.sections_dialog_html",
            "ui_modal.more_html", "ui_modal.effects_html", "ui_modal.trigger_html", "ui_save_bar.save_bar_html",
            "ui_save_bar.leave_dialog_html"), _dialogs),
    Family("motion", _M_FAMILY_MOTION, _M_FAMILY_MOTION_DESC, (), _motion),
    Family("names", _M_FAMILY_NAMES, _M_FAMILY_NAMES_DESC, (), _names),
)

# Public helpers of the component modules that are not standalone components,
# with the reason: the catalogue test requires every other public helper to be
# listed in a family above.
EXEMPT = {
    "ui_components.card_status_class": "returns a CSS class name for a status, no markup",
    "ui_filter.chip_links_pick_html": "the Console phone's stand-in for chip_links_html above",
    "ui_components.csrf_field": "a hidden form field, used inside the dialogs above",
    "ui_components.flash_banner": "floats over the page by design; its toast is shown docked",
    "ui_components.frame_strip_html": "needs a live frame context; built from the switches above",
    "ui_components.split_toast_message": "a text splitter for toast copy",
    "ui_components.toast_dismiss_button_html": "a part of toast_html",
    "ui_components.toast_dismiss_html": "a part of toast_html",
    "ui_components.toast_icon_html": "a part of toast_html",
    "ui_components.toast_text_html": "a part of toast_html",
    "ui_filter.count_line_html": "the count line Flights and Airlines write under the filter controls above, from the live numbers of their own list",
    "ui_filter.search_field_html": "the search field of the filter bar above, used on its own by the Fleet list",
    "ui_modal.error_id": "an id builder for field_error_html",
    "ui_modal.result_dialog_html": "the outcome dialog of the Users invitation (built on the compact variant of dialog_html); it carries a one-time link, so it is shown only by the page that makes one",
    "ui_modal.validated_slug": "a slug check used by the dialog helpers",
}

COMPONENT_MODULES = (
    "ui_components", "ui_entity_list", "ui_filter", "ui_groups", "ui_modal", "ui_save_bar",
    "ui_segmented")


def catalogued_helpers():
    """Every dotted helper name the catalogue renders."""
    return {helper for family in CATALOGUE for helper in family.helpers}


def _state_html(state):
    return (
        '<div class="components-state"><p class="components-state__label text-label">%s</p>'
        '<div class="components-state__sample">%s</div></div>'
    ) % (_esc(_t_raw(state.label)), state.html)


def _family_html(family):
    helpers = " ".join("<code>%s</code>" % _esc(name) for name in family.helpers)
    return (
        '<section class="components-family" id="components-%s" aria-labelledby="components-%s-title">'
        '<h2 class="text-heading" id="components-%s-title">%s</h2>'
        '<p class="text-label section-caption">%s</p>'
        '<p class="components-helpers text-label"><span>%s</span> %s</p>%s'
        '<p class="components-family__top"><a class="text-link" href="#components-index">%s</a></p>'
        "</section>"
    ) % (
        family.slug, family.slug, family.slug, _esc(_t_raw(family.title)),
        _esc(_t_raw(family.description)), _esc(_t_raw(_HELPERS_LABEL)), helpers,
        "".join(_state_html(state) for state in family.build()), _esc(_t_raw(_TO_INDEX_LABEL)))


def render():
    """The page body: an index of anchors and one section per family."""
    index = "".join(
        '<li><a class="components-index__link" href="#components-%s">%s</a></li>' % (
            family.slug, _esc(_t_raw(family.title)))
        for family in CATALOGUE)
    return (
        '<nav class="components-index" id="components-index" aria-label="%s"><ul>%s</ul></nav>' % (
            _esc(_t_raw(_INDEX_LABEL)), index)
        + "".join(_family_html(family) for family in CATALOGUE))
