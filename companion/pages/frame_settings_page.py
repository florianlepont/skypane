# SPDX-License-Identifier: AGPL-3.0-only
"""The Frame settings page of one frame: the one place that groups what a
person can change about it. The Frame group holds the frame's name (Rename);
the Access group shows who can manage the frame right on the page, with a
Remove action for each co-manager and the Add control (owner or administrator
only); the Updates group holds the version with its last installation, the
Install automatically switch and the card of an update that waits for the
owner; a group links to what the frame reports; and the page ends, apart from
the cards, with the danger zone: Leave this frame for a co-manager and Remove
this frame for the owner, each a title, one line and an outline button that
opens a confirmation.

Pure markup over a `View` and the frame's update facts: it carries the frame's
own name and address only, no device id beyond the forms' own action
addresses, no token and no other frame's data. A person sees only the rows
their role may use. Rename, Leave and Remove this frame open the same dialogs
the Account page used to carry, with the same form, route and anti-forgery
token; the access forms are plain inline forms. Every action is a plain form
or a hash link, so the page works with scripts blocked.
"""
from typing import NamedTuple

from companion import i18n, layout
from companion.pages import (
    co_managers_card, frame_name_page, update_settings_page, wifi_change_card)
from companion.ui import components as ui_components, groups as ui_groups
from companion.ui.base import escape_html, icon_html

FRAME_SETTINGS_ROUTE = co_managers_card.FRAME_SETTINGS_ROUTE
ACCOUNT_ROUTE = "/account"
# The disclosure page's address: a page module does not import a route module.
FRAME_DATA_ROUTE = "/frame-data"

TITLE_TEXT = i18n.msg("frame_settings.title", "Frame settings")
PURPOSE_TEXT = i18n.msg("frame_settings.purpose", "Everything you can change about %s.")
_BACK_TEXT = i18n.msg("frame_data.back_to_account", "Back to Account")

_GROUP_FRAME = i18n.msg("frame_settings.group_frame", "Frame")
_ROW_NAME = i18n.msg("frame_settings.name", "Name")
_ROW_WINDOW = i18n.msg("frame_settings.window", "Screen window")
_WINDOW_CALIBRATED = i18n.msg(
    "frame_settings.window_calibrated", "Calibrated for this frame")
_WINDOW_TYPE = i18n.msg(
    "frame_settings.window_type", "Uses the window of its frame type")
# What the Screen window row says for each state of the view's `window`.
WINDOW_CALIBRATED = "calibrated"
WINDOW_TYPE = "type"
_GROUP_ACCESS = i18n.msg("frame_settings.access", "Access")
_LEAVE_TEXT = i18n.msg("co_managers.leave", "Leave this frame")
_REMOVE_FRAME_TEXT = i18n.msg("co_managers.remove_frame", "Remove this frame")
_GROUP_DATA = i18n.msg("frame_settings.group_data", "Your frame's data")
_FRAME_DATA_TEXT = i18n.msg("frame_settings.data_row", "What your frame reports")
_DANGER_LINE = i18n.msg(
    "frame_settings.danger_line", "It will no longer be linked to your account.")


class View(NamedTuple):
    """What the page shows about one frame for one person: the frame's id (its
    own forms act on it) and name, whether the person may rename it, the Manage
    Access group's view (None when they may not manage access) and whether they
    may leave it (a co-manager). `frame_window` is the state of the frame's screen window,
    `WINDOW_CALIBRATED` or `WINDOW_TYPE`, or "" for a frame type that draws on the whole
    screen (no row)."""
    device_id: str
    name: str
    can_rename: bool
    access: co_managers_card.CardView | None
    can_leave: bool
    frame_window: str = ""


def _opens(row_html):
    """`row_html` (a link row to a dialog's hash) turned into that dialog's
    opener, which works without script like every dialog trigger."""
    return row_html.replace('<a class="row__main"', '<a class="row__main" data-modal-open', 1)


def _name_row(view):
    value = '<span title="%s">%s</span>' % (escape_html(view.name), escape_html(view.name))
    if not view.can_rename:
        return ui_groups.row(i18n.t(_ROW_NAME), icon="icon-pencil", value_html=value)
    return _opens(ui_groups.row(
        i18n.t(_ROW_NAME), icon="icon-pencil", value_html=value,
        href=frame_name_page.opener_href(view.device_id),
        extra_class="frame-settings-name"))


def _window_row(view):
    """The read-only Screen window row: calibrated for this frame, or the type's window. No
    link, button or form: the window is changed from the Console. "" for a frame type that
    takes no window."""
    if view.frame_window not in (WINDOW_CALIBRATED, WINDOW_TYPE):
        return ""
    text = _WINDOW_CALIBRATED if view.frame_window == WINDOW_CALIBRATED else _WINDOW_TYPE
    return ui_groups.row(
        i18n.t(_ROW_WINDOW), icon="icon-nav-display", detail=i18n.t(text),
        extra_class="frame-settings-window", attrs='data-frame-window="%s"' % view.frame_window)


def _frame_group(view):
    return ui_groups.group(
        _name_row(view) + _window_row(view), i18n.t(_GROUP_FRAME), "frame-settings-frame",
        extra_class=update_settings_page.HINTS_CLASS)


def _access_group(view):
    """The Access group, for the owner or an administrator; "" for anyone else."""
    if view.access is None:
        return ""
    return co_managers_card.access_group_html(
        view.access, view.device_id, co_managers_card.frame_settings_path(view.device_id),
        i18n.t(_GROUP_ACCESS))


def _danger_section(label, line, dialog_id, extra_class):
    """One danger section: a red title, one muted line and an outline red
    button that opens the confirmation dialog `dialog_id` (a hash link, so it
    works without script)."""
    title_id = "%s-title" % extra_class
    button = ui_components.button_html(
        label, "danger", href="#" + dialog_id, attrs=" data-modal-open")
    return (
        '<section class="frame-danger %s" aria-labelledby="%s">'
        '<h2 class="frame-danger__title" id="%s">%s</h2>'
        '<p class="frame-danger__text text-hint">%s</p>%s</section>') % (
            extra_class, title_id, title_id, escape_html(label), escape_html(line), button)


def _danger_zone(view):
    """The danger zone at the page's end, outside the cards: Leave this frame
    (a co-manager) and Remove this frame (the frame's owner)."""
    html = ""
    line = i18n.t(_DANGER_LINE)
    if view.can_leave:
        html += _danger_section(
            i18n.t(_LEAVE_TEXT), line, co_managers_card.leave_dialog_id(view.device_id),
            "frame-settings-leave")
    if view.access is not None and view.access.can_remove_frame:
        html += _danger_section(
            i18n.t(_REMOVE_FRAME_TEXT), line,
            co_managers_card.remove_frame_dialog_id(view.device_id), "frame-settings-remove")
    return html


def _data_group():
    return ui_groups.group(
        ui_groups.row(
            i18n.t(_FRAME_DATA_TEXT), icon="icon-info", href=FRAME_DATA_ROUTE,
            extra_class="frame-settings-data"),
        i18n.t(_GROUP_DATA), "frame-settings-data", extra_class=update_settings_page.HINTS_CLASS)


def _dialogs_html(view):
    """The dialogs behind the rows, after the page's last group so the groups
    are siblings one after another."""
    path = co_managers_card.frame_settings_path(view.device_id)
    html = ""
    if view.can_rename:
        html += frame_name_page.dialog_html(view.device_id, view.name, path)
    if view.access is not None:
        html += co_managers_card.remove_dialogs_html(view.access, view.device_id, path, path)
    if view.can_leave:
        html += co_managers_card.leave_dialog_html(view.device_id, view.name, path)
    if view.access is not None and view.access.can_remove_frame:
        html += co_managers_card.remove_frame_dialog_html(view.device_id, view.name, path)
    return html


def _back_link_html():
    return (
        '<p class="credits-back credits-back--top"><a class="text-link" href="%s">%s%s</a></p>' % (
            escape_html(ACCOUNT_ROUTE), icon_html("icon-chevron-left", 20),
            escape_html(i18n.t(_BACK_TEXT))))


def render(view, facts, wifi=None):
    """The page body for one frame's `view` and update `facts`
    (`firmware_frames.frame_update_for`), with its Wi-Fi group when `wifi`
    (`wifi_change_card.View`) is given."""
    title = i18n.t(TITLE_TEXT)
    title_html = _back_link_html() + '<h1 class="page-title">%s</h1>' % escape_html(title)
    path = update_settings_page.frame_path
    return (
        layout.page_header(
            title, purpose=i18n.t(PURPOSE_TEXT) % view.name, title_html=title_html,
            purpose_hint=True)
        + update_settings_page.trouble_html(facts)
        + update_settings_page.card_html(
            facts, path(view.device_id, update_settings_page.ACCEPT_ROUTE),
            path(view.device_id, update_settings_page.CANCEL_ROUTE))
        + _frame_group(view)
        + wifi_change_card.group_html(wifi)
        + _access_group(view)
        + update_settings_page.updates_group_html(
            facts, path(view.device_id, update_settings_page.MODE_ROUTE))
        + _data_group()
        + _danger_zone(view)
        + _dialogs_html(view))
