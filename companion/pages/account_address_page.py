# SPDX-License-Identifier: AGPL-3.0-only
"""The Email row of the Account page and its "Change your email address"
sheet: one address field, a line saying the password is asked first, then
Cancel and Continue. Continue posts to the step-up start.

Pure markup. It reads the request's query only to reopen the sheet after a
refused address; the typed address is never carried in the page address (it
would land in access logs), so the sheet reopens empty with the error.
"""
from urllib.parse import parse_qsl

from companion import i18n, layout, prefs
from companion.ui import components as ui_components, groups as ui_groups, modal as ui_modal
from companion.ui.base import escape_html

ADDRESS_ROUTE = "/account/address"
ACCOUNT_ROUTE = "/account"
FIELD = "email"
DIALOG_ID = "dlg-account-address"
MAX_CHARS = 254

REOPEN_ERROR = "address_error"
ERROR_INVALID = "invalid"
ERROR_SAME = "same"
ERROR_TAKEN = "taken"

TITLE = i18n.msg("account_address.title", "Change your email address")
FIELD_LABEL = i18n.msg("account_address.field", "New address")
LINE = i18n.msg(
    "account_address.line",
    "You confirm your password, then you sign in with this address.")
SUBMIT = i18n.msg("account_address.continue", "Continue")
CANCEL = i18n.msg("account_address.cancel", "Cancel")
INVALID_TEXT = i18n.msg("account_address.invalid", "Type a valid email address.")
SAME_TEXT = i18n.msg("account_address.same", "This is already your address.")
TAKEN_TEXT = i18n.msg("account_address.taken", "Another account uses this address.")
FLASH_CHANGED = "address_changed"
FLASH_CHANGED_TEXT = i18n.msg(
    "account_address.changed",
    "Address changed — confirm it with the link sent to {address}.")
FLASH_FAILED = "address_change_failed"
FLASH_FAILED_TEXT = i18n.msg(
    "account_address.failed",
    "Your address could not be changed. Nothing was changed, try again in a moment.")

_ERRORS = {ERROR_INVALID: INVALID_TEXT, ERROR_SAME: SAME_TEXT, ERROR_TAKEN: TAKEN_TEXT}


def row_html(label, email):
    """The Identity row that opens the sheet: `label` and the current address
    (ellipsised, its full text as the tooltip)."""
    value = '<span title="%s">%s</span>' % (escape_html(email), escape_html(email))
    return ui_groups.row(
        label, value_html=value, href="#" + DIALOG_ID, extra_class="account-address")


def _reopened_error():
    query = dict(parse_qsl(prefs.current_request_query() or "", keep_blank_values=True))
    message = _ERRORS.get(query.get(REOPEN_ERROR, ""))
    return None if message is None else i18n.t(message)


def dialog_html():
    """The sheet (a dialog on a desktop); open with the error under the field
    when the request comes back from a refused address."""
    error = _reopened_error()
    attrs, error_html = "", ""
    if error is not None:
        attrs = ' aria-invalid="true" aria-describedby="%s"' % escape_html(
            ui_modal.error_id(DIALOG_ID, FIELD))
        error_html = ui_modal.field_error_html(DIALOG_ID, FIELD, error)
    field = ui_components.text_field_html(
        "%s-%s" % (DIALOG_ID, FIELD), FIELD, i18n.t(FIELD_LABEL), "", "", error_html,
        ' maxlength="%d" autocomplete="email" autocapitalize="none" spellcheck="false"'
        ' inputmode="email" required%s' % (MAX_CHARS, attrs), input_type="email")
    body = field + '<p class="text-body account-address__line">%s</p>' % escape_html(
        i18n.t(LINE))
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(TITLE), ADDRESS_ROUTE, layout.csrf_field(), body,
        i18n.t(SUBMIT), i18n.t(CANCEL), ACCOUNT_ROUTE, open_=error is not None,
        return_on_close=True, variant="compact-top", scrim_close=True)
