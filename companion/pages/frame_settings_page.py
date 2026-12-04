# SPDX-License-Identifier: AGPL-3.0-only
"""The Frame settings page of one frame: the one place that groups what a
person can change about it. The Frame group holds the frame's name (Rename),
who can manage it (Manage access) and, for a co-manager, Leave this frame; the
Updates group holds the version, the Install automatically switch and the
card of an update that waits for the owner; a last group links to what the
frame reports.

Pure markup over a `View` and the frame's update facts: it carries the frame's
own name and address only, no device id beyond the forms' own action
addresses, no token and no other frame's data. Each row opens the same dialog
the Account page used to carry, with the same form, route and anti-forgery
token; the page only moves the entry point. A person sees only the rows their
role may use, and every action is a plain form or a hash link, so the page
works with scripts blocked.
"""
from typing import NamedTuple

from companion import i18n, layout
from companion.pages import co_managers_card, frame_name_page, update_settings_page
from companion.ui import groups as ui_groups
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
_ROW_ACCESS = i18n.msg("frame_settings.access", "Access")
_ACCESS_DETAIL = i18n.msg(
    "frame_settings.access_detail", "Who can manage this frame")
_LEAVE_TEXT = i18n.msg("co_managers.leave", "Leave this frame")
_GROUP_DATA = i18n.msg("frame_settings.group_data", "Your frame's data")
_FRAME_DATA_TEXT = i18n.msg("frame_settings.data_row", "What your frame reports")
_FRAME_DATA_DETAIL = i18n.msg(
    "frame_settings.data_detail", "What it sends, how long it is kept, who sees it")


class View(NamedTuple):
    """What the page shows about one frame for one person: the frame's id (its
    own forms act on it) and name, whether the person may rename it, the Manage
    access dialog's view (None when they may not manage access), whether they
    may leave it (a co-manager) and the id of the frame whose Manage access
    dialog renders open after a change."""
    device_id: str
    name: str
    can_rename: bool
    access: co_managers_card.CardView | None
    can_leave: bool
    open_access: str = ""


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


def _access_row(view):
    return _opens(ui_groups.row(
        i18n.t(_ROW_ACCESS), icon="icon-key", detail=i18n.t(_ACCESS_DETAIL),
        href="#" + co_managers_card.access_dialog_id(view.device_id),
        extra_class="frame-settings-access"))


def _frame_group(view):
    rows = _name_row(view) + (_access_row(view) if view.access is not None else "")
    return ui_groups.group(
        rows, i18n.t(_GROUP_FRAME), "frame-settings-frame",
        extra_class=update_settings_page.HINTS_CLASS)


def _leave_group(view):
    if not view.can_leave:
        return ""
    row = _opens(ui_groups.row(
        i18n.t(_LEAVE_TEXT), icon="icon-sign-out",
        href="#" + co_managers_card.leave_dialog_id(view.device_id), chevron=False,
        extra_class="row--danger frame-settings-leave"))
    return ui_groups.group(row, extra_class="frame-settings-leave-group")


def _data_group():
    return ui_groups.group(
        ui_groups.row(
            i18n.t(_FRAME_DATA_TEXT), detail=i18n.t(_FRAME_DATA_DETAIL),
            icon="icon-info", href=FRAME_DATA_ROUTE, extra_class="frame-settings-data"),
        i18n.t(_GROUP_DATA), "frame-settings-data", extra_class=update_settings_page.HINTS_CLASS)


def _dialogs_html(view):
    """The dialogs behind the rows, after the page's last group so the groups
    are siblings one after another."""
    html = ""
    if view.can_rename:
        html += frame_name_page.dialog_html(
            view.device_id, view.name, co_managers_card.frame_settings_path(view.device_id))
    if view.access is not None:
        html += co_managers_card.manage_access_dialog_html(
            view.access, view.device_id, view.name,
            co_managers_card.frame_settings_path(view.device_id),
            open_=view.device_id == view.open_access)
    if view.can_leave:
        html += co_managers_card.leave_dialog_html(
            view.device_id, view.name, co_managers_card.frame_settings_path(view.device_id))
    return html


def _back_link_html():
    return (
        '<p class="credits-back credits-back--top"><a class="text-link" href="%s">%s%s</a></p>' % (
            escape_html(ACCOUNT_ROUTE), icon_html("icon-chevron-left", 20),
            escape_html(i18n.t(_BACK_TEXT))))


def render(view, facts):
    """The page body for one frame's `view` and update `facts`
    (`firmware_frames.frame_update_for`)."""
    title = i18n.t(TITLE_TEXT)
    title_html = _back_link_html() + '<h1 class="page-title">%s</h1>' % escape_html(title)
    path = update_settings_page.frame_path
    return (
        layout.page_header(
            title, purpose=i18n.t(PURPOSE_TEXT) % view.name, title_html=title_html,
            purpose_hint=True)
        + update_settings_page.trouble_html(facts)
        + update_settings_page.card_html(
            facts, path(view.device_id, update_settings_page.ACCEPT_ROUTE))
        + _frame_group(view)
        + update_settings_page.updates_group_html(
            facts, path(view.device_id, update_settings_page.MODE_ROUTE))
        + _data_group()
        + _leave_group(view)
        + _dialogs_html(view))
