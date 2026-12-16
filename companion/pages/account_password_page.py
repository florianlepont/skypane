# SPDX-License-Identifier: AGPL-3.0-only
"""The Password row of the Account page and its "Change password" sheet.

Pure markup. The row reads "Password · Change ›" and opens a compact sheet
(a dialog on a desktop): one line saying Auth0 asks for the current password
first, then Cancel and Continue. Continue posts to the step-up start.
"""
from companion import i18n, layout
from companion.ui import groups as ui_groups, modal as ui_modal
from companion.ui.base import escape_html

PASSWORD_ROUTE = "/account/password"
DONE_ROUTE = "/account/password/done"
ACCOUNT_ROUTE = "/account"
DIALOG_ID = "dlg-account-password"

ROW_LABEL = i18n.msg("account_password.row", "Password")
ROW_VALUE = i18n.msg("account_password.change", "Change")
TITLE = i18n.msg("account_password.title", "Change your password")
LINE = i18n.msg(
    "account_password.line",
    "You type your current password again, then choose the new one.")
SUBMIT = i18n.msg("account_password.continue", "Continue")
CANCEL = i18n.msg("account_password.cancel", "Cancel")
CONTINUE_TO = i18n.msg("account_password.continue_to", "the password change")
FLASH_CHANGED = "password_changed"
FLASH_CHANGED_TEXT = i18n.msg("account_password.changed", "Password changed")
FLASH_FAILED = "password_change_failed"
FLASH_FAILED_TEXT = i18n.msg(
    "account_password.failed",
    "Your password could not be changed. Nothing was changed, try again in a moment.")


def row_html():
    """The Identity row that opens the sheet."""
    value = escape_html(i18n.t(ROW_VALUE))
    return ui_groups.row(
        i18n.t(ROW_LABEL), value_html="<span>%s</span>" % value, href="#" + DIALOG_ID,
        extra_class="account-password")


def dialog_html():
    body = '<p class="text-body">%s</p>' % escape_html(i18n.t(LINE))
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(TITLE), PASSWORD_ROUTE, layout.csrf_field(), body,
        i18n.t(SUBMIT), i18n.t(CANCEL), ACCOUNT_ROUTE, return_on_close=True,
        variant="compact-top", scrim_close=True)
