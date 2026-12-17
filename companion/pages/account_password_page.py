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
    "account_password.line", "Confirm the current one, then choose the new one.")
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


# The sheet's illustration: a padlock on a patch of sky, its shackle lifting
# open and snapping shut, a cloud drifting by and a spark when it locks.
# Drawn in CSS (style.css "password-hero"); decorative, so hidden from
# assistive technology.
HERO_HTML = (
    '<div class="password-hero" aria-hidden="true">'
    '<span class="password-hero__cloud"></span>'
    '<span class="password-hero__cloud password-hero__cloud--low"></span>'
    '<svg class="password-hero__lock" viewBox="0 0 46 56" width="46" height="56" fill="none">'
    '<path class="password-hero__shackle" d="M12 24V15a11 11 0 0 1 22 0v9" '
    'stroke="currentColor" stroke-width="5" stroke-linecap="round"/>'
    '<g class="password-hero__body">'
    '<rect x="3" y="22" width="40" height="32" rx="9" fill="currentColor"/>'
    '<circle class="password-hero__hole" cx="23" cy="36" r="4.2"/>'
    '<rect class="password-hero__hole" x="21" y="37" width="4" height="8" rx="2"/></g></svg>'
    '<svg class="password-hero__spark" viewBox="0 0 12 12" width="12" height="12">'
    '<path d="M6 0l1.4 4.6L12 6l-4.6 1.4L6 12 4.6 7.4 0 6l4.6-1.4z"/></svg>'
    '</div>')


def dialog_html():
    body = '<p class="text-body">%s</p>' % escape_html(i18n.t(LINE))
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(TITLE), PASSWORD_ROUTE, layout.csrf_field(), body,
        i18n.t(SUBMIT), i18n.t(CANCEL), ACCOUNT_ROUTE, return_on_close=True,
        variant="sheet", scrim_close=True, hero_html=HERO_HTML)
