# SPDX-License-Identifier: AGPL-3.0-only
"""The Name row of the Account page and its "Your name" dialog: a first-name
field, a last-name field, Save and Cancel.

Pure markup: it takes the signed-in person's stored names and reads the
request's query only to reopen the dialog after a refused save. The names are
typed text, escaped into the inputs' values. A refused save never carries the
typed names in the address (they would land in access logs): the dialog
reopens on the stored names with the error.
"""
from urllib.parse import parse_qsl

from companion import i18n, layout, prefs
from companion.ui import components as ui_components, groups as ui_groups, modal as ui_modal, \
    save_bar as ui_save_bar
from companion.ui.base import escape_html
from server import fleet_db

NAME_ROUTE = "/account/name"
ACCOUNT_ROUTE = "/account"
FIRST_FIELD = "first_name"
LAST_FIELD = "last_name"
DIALOG_ID = "dlg-account-name"
MAX_CHARS = fleet_db.NAME_MAX_CHARS

REOPEN_ERROR = "name_error"
ERROR_INVALID = "invalid"
ERROR_FAILED = "failed"

ROW_LABEL = i18n.msg("account_name.row", "Name")
ROW_EMPTY = i18n.msg("account_name.add", "Add")
TITLE = i18n.msg("account_name.title", "Your name")
FIRST_LABEL = i18n.msg("account_name.first", "First name")
LAST_LABEL = i18n.msg("account_name.last", "Last name")
INVALID_TEXT = i18n.msg(
    "account_name.invalid", "At most 60 characters in each field.")
FAILED_TEXT = i18n.msg(
    "account_name.failed", "Your name could not be saved. Try again in a moment.")


def display_name(first, last):
    """The names as the row shows them: first then last, "" when both are
    empty."""
    return " ".join(part for part in (first, last) if part)


def row_html(first, last):
    """The Identity row that opens the dialog: "Name" and the stored name, or
    "Add" when there is none (both in the row's muted value ink)."""
    shown = display_name(first, last) or i18n.t(ROW_EMPTY)
    value = '<span title="%s">%s</span>' % (escape_html(shown), escape_html(shown))
    return ui_groups.row(
        i18n.t(ROW_LABEL), value_html=value, href="#" + DIALOG_ID, extra_class="account-name")


def _reopened_error():
    """The error message when this request comes back from a refused save,
    else None."""
    query = dict(parse_qsl(prefs.current_request_query() or "", keep_blank_values=True))
    error = query.get(REOPEN_ERROR)
    if error == ERROR_FAILED:
        return i18n.t(FAILED_TEXT)
    if error == ERROR_INVALID:
        return i18n.t(INVALID_TEXT)
    return None


def _field_html(field, label, value, autocomplete, error):
    slug = field.replace("_", "-")
    attrs, error_html = "", ""
    if error is not None:
        attrs = ' aria-invalid="true" aria-describedby="%s"' % escape_html(
            ui_modal.error_id(DIALOG_ID, slug))
        error_html = ui_modal.field_error_html(DIALOG_ID, slug, error)
    return ui_components.text_field_html(
        "%s-%s" % (DIALOG_ID, slug), field, label, value, "", error_html,
        ' maxlength="%d" autocomplete="%s" autocapitalize="words" spellcheck="false"%s' % (
            MAX_CHARS, autocomplete, attrs))


def dialog_html(first, last):
    """The "Your name" dialog filled with the stored names; a bottom sheet on a
    phone. It renders open, with the error under the first field, when the
    request comes back from a refused save."""
    error = _reopened_error()
    body = (
        _field_html(FIRST_FIELD, i18n.t(FIRST_LABEL), first, "given-name", error)
        + _field_html(LAST_FIELD, i18n.t(LAST_LABEL), last, "family-name", None))
    return ui_modal.dialog_html(
        DIALOG_ID, i18n.t(TITLE), NAME_ROUTE, layout.csrf_field(), body,
        i18n.t(ui_save_bar.SAVE_TEXT), i18n.t(ui_save_bar.CANCEL_TEXT), ACCOUNT_ROUTE,
        open_=error is not None, return_on_close=True, variant="compact-top",
        scrim_close=True)
