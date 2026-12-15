# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Your name" page: first name, last name and Continue, with
the Back link to the email page.

Pure markup. The names are the person's stored names or what they just typed,
escaped into the inputs' values; the error is one of this module's fixed
messages.
"""
from companion import i18n, layout
from companion.pages import wizard_shell
from companion.ui import components as ui_components
from server import fleet_db

NAME_ROUTE = "/start/name"
FIRST_FIELD = "first_name"
LAST_FIELD = "last_name"
STEP = 5
MAX_CHARS = fleet_db.NAME_MAX_CHARS

TITLE = i18n.msg("wizard.name_title", "Your name")
SUBTITLE = i18n.msg("wizard.name_subtitle", "You can change it later in the settings.")
FIRST_LABEL = i18n.msg("wizard.name_first", "First name")
LAST_LABEL = i18n.msg("wizard.name_last", "Last name")
CONTINUE = i18n.msg("wizard.name_continue", "Continue")
MISSING = i18n.msg("wizard.name_missing", "Enter your first and last name.")
INVALID = i18n.msg("wizard.name_invalid", "At most 60 characters in each field.")
UNAVAILABLE = i18n.msg(
    "wizard.name_unavailable", "That did not work. Try again in a moment.")

_ERROR_ID = "wizard-name-error"


def _field(field_id, name, label, value, autocomplete, error):
    attrs = ' maxlength="%d" required autocomplete="%s"' % (MAX_CHARS, autocomplete)
    if error is not None:
        attrs += ' aria-invalid="true" aria-describedby="%s"' % _ERROR_ID
    return ui_components.text_field_html(field_id, name, label, value, "", "", attrs)


def render(ui_theme, back_href, first="", last="", error=None):
    """The whole page; `error` is one of this module's messages, or None."""
    escape = layout.escape_html
    error_html = "" if error is None else (
        '<p class="field-error" id="%s" role="alert">%s</p>' % (
            _ERROR_ID, escape(i18n.t(error))))
    card = (
        '<section class="wizard-card"><form class="wizard-card__body" method="post" '
        'action="%s" novalidate>%s%s%s%s<button type="submit" class="btn btn--primary">'
        '%s</button></form></section>'
    ) % (
        NAME_ROUTE, layout.csrf_field(),
        _field("wizard-first-name", FIRST_FIELD, i18n.t(FIRST_LABEL), first,
               "given-name", error),
        _field("wizard-last-name", LAST_FIELD, i18n.t(LAST_LABEL), last,
               "family-name", error),
        error_html, escape(i18n.t(CONTINUE)))
    body = wizard_shell.page_head_html(i18n.t(TITLE), i18n.t(SUBTITLE)) + card
    return wizard_shell.document(i18n.t(TITLE), body, STEP, ui_theme, back_href)
