# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Frame name" page: one name field, filled with a default
built from the owner's first name, and Continue, with the Back link to the
"Your name" page.

Pure markup. The name is the frame's stored name or what was just typed,
escaped into the input's value; the error is one of this module's fixed
messages.
"""
from companion import i18n, layout
from companion.pages import frame_name_page, wizard_shell
from companion.ui import components as ui_components

FRAME_NAME_ROUTE = "/start/frame-name"
NAME_FIELD = "name"
STEP = 6
MAX_CHARS = frame_name_page.MAX_NAME_CHARS

TITLE = i18n.msg("wizard.frame_name_title", "Frame name")
SUBTITLE = i18n.msg("wizard.frame_name_subtitle", "You can change it later in the settings.")
LABEL = i18n.msg("wizard.frame_name_label", "Name")
CONTINUE = i18n.msg("wizard.frame_name_continue", "Continue")
DEFAULT = i18n.msg("wizard.frame_name_default", "%s's frame")
INVALID = i18n.msg("wizard.frame_name_invalid", "Enter a name of 1 to 40 characters.")
UNAVAILABLE = i18n.msg(
    "wizard.frame_name_unavailable", "That did not work. Try again in a moment.")

_ERROR_ID = "wizard-frame-name-error"


def default_name(first_name):
    """The name offered before the owner picks one: "<first name>'s frame",
    cut to the name limit; an empty string without a first name."""
    first = " ".join((first_name or "").split())
    if not first:
        return ""
    return (i18n.t(DEFAULT) % first)[:MAX_CHARS]


def render(ui_theme, back_href, name="", error=None):
    """The whole page; `error` is one of this module's messages, or None."""
    escape = layout.escape_html
    attrs = ' maxlength="%d" required autocomplete="off"' % MAX_CHARS
    error_html = ""
    if error is not None:
        attrs += ' aria-invalid="true" aria-describedby="%s"' % _ERROR_ID
        error_html = '<p class="field-error" id="%s" role="alert">%s</p>' % (
            _ERROR_ID, escape(i18n.t(error)))
    card = (
        '<section class="wizard-card"><form class="wizard-card__body" method="post" '
        'action="%s" novalidate>%s%s%s<button type="submit" class="btn btn--primary">'
        '%s</button></form></section>'
    ) % (
        FRAME_NAME_ROUTE, layout.csrf_field(),
        ui_components.text_field_html(
            "wizard-frame-name", NAME_FIELD, i18n.t(LABEL), name, "", "", attrs),
        error_html, escape(i18n.t(CONTINUE)))
    body = wizard_shell.page_head_html(i18n.t(TITLE), i18n.t(SUBTITLE)) + card
    return wizard_shell.document(i18n.t(TITLE), body, STEP, ui_theme, back_href)
