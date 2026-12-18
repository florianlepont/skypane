# SPDX-License-Identifier: AGPL-3.0-only
"""The Delete my account row of the Account page, its confirmation and the
page shown once the account is gone.

Pure markup: it takes what the deletion would erase (the caller's own
frames by name and whether they saved places) and reads nothing else. The
row is red with a chevron; the confirmation is a sheet on a phone and a
dialog on a desktop: a red trash icon, the question, one short line per
thing that goes, "This cannot be undone.", then Cancel and a red Delete.
The done page is the sign-in card with no button.
"""
from companion import i18n, layout
from companion.ui import groups as ui_groups, modal as ui_modal
from companion.ui.base import escape_html

DELETE_ROUTE = "/account/delete"
DELETED_ROUTE = "/account/deleted"
ACCOUNT_ROUTE = "/account"
DIALOG_ID = "dlg-account-delete"
TRASH_ICON = "icon-toast-trash"

ROW_LABEL = i18n.msg("account_delete.row", "Delete my account")
TITLE = i18n.msg("account_delete.title", "Delete your account?")
LINE_ACCOUNT = i18n.msg("account_delete.line_account", "Your account, your name and your e-mail")
LINE_OWNED = i18n.msg(
    "account_delete.line_owned", "%s becomes a free frame: its flights and settings are erased")
LINE_SHARED = i18n.msg("account_delete.line_shared", "You no longer manage %s")
LINE_PLACES = i18n.msg("account_delete.line_places", "Your saved places")
FINAL = i18n.msg("account_delete.final", "This cannot be undone.")
SUBMIT = i18n.msg("account_delete.submit", "Delete")
CANCEL = i18n.msg("account_delete.cancel", "Cancel")
DONE_TITLE = i18n.msg("account_delete.done_title", "Account deleted")
DONE_LINE = i18n.msg(
    "account_delete.done_line", "Your data is erased. Thank you for trying SkyPane.")
DONE_BACKUPS = i18n.msg(
    "account_delete.done_backups", "The server's backups erase themselves within 14 days.")
CONTINUE_TO = i18n.msg("account_delete.continue_to", "the deleted account page")
FLASH_FAILED = "account_delete_failed"
FLASH_FAILED_TEXT = i18n.msg(
    "account_delete.failed",
    "Your account could not be deleted. Nothing was changed, try again in a moment.")


def row_html():
    """The last card of the Account page: one red row that opens the
    confirmation."""
    return ui_groups.group(
        ui_groups.row(
            i18n.t(ROW_LABEL), href="#" + DIALOG_ID, extra_class="row--danger account-delete"),
        extra_class="account-delete-group")


def _line(text):
    return "<li>%s</li>" % escape_html(text)


def dialog_html(owned_names, shared_names, has_places):
    """The confirmation listing what goes: the account, each owned frame by
    name, each co-managed frame the person leaves, the places when there are
    any."""
    lines = [_line(i18n.t(LINE_ACCOUNT))]
    lines += [_line(i18n.t(LINE_OWNED) % name) for name in owned_names]
    lines += [_line(i18n.t(LINE_SHARED) % name) for name in shared_names]
    if has_places:
        lines.append(_line(i18n.t(LINE_PLACES)))
    body = (
        '<ul class="account-delete-list">%s</ul>'
        '<p class="text-label account-delete-final">%s</p>' % (
            "".join(lines), escape_html(i18n.t(FINAL))))
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(TITLE), DELETE_ROUTE, layout.csrf_field(), body,
        i18n.t(SUBMIT), i18n.t(CANCEL), ACCOUNT_ROUTE, destructive=True,
        confirm_only=True, return_on_close=True, variant="sheet",
        scrim_close=True, danger_icon=TRASH_ICON)


def done_page(ui_theme):
    """The whole "Account deleted" document: the sign-in card with the logo,
    the title, one line and the muted backup line; no button."""
    body = (
        layout.logo_mark_html(40)
        + '<h1 class="page-title">%s</h1>' % escape_html(i18n.t(DONE_TITLE))
        + '<p class="text-body">%s</p>' % escape_html(i18n.t(DONE_LINE))
        + '<p class="text-label account-deleted-backups">%s</p>' % escape_html(
            i18n.t(DONE_BACKUPS)))
    return layout.login_shell(body, ui_theme=ui_theme)
