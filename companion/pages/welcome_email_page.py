# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Your email" page: the address of the person's invitation,
Continue, and the link to what the frame sends and who sees it.

Pure markup. The typed address is echoed only into the field's value,
escaped; the error is one of this module's fixed messages.
"""
from companion import i18n, layout
from companion.pages import wizard_shell
from companion.ui import components as ui_components

EMAIL_ROUTE = "/welcome/address"
EMAIL_FIELD = "email"
STEP = 4
MAX_EMAIL_CHARS = 254
FRAME_DATA_ROUTE = "/frame-data"

TITLE = i18n.msg("wizard.email_title", "Your email")
SUBTITLE = i18n.msg("wizard.email_subtitle", "The one of your SkyPane invitation.")
LABEL = i18n.msg("wizard.email_label", "Email")
CONTINUE = i18n.msg("wizard.email_continue", "Continue")
FRAME_DATA = i18n.msg("wizard.email_frame_data", "What the frame sends and who sees it")
NOT_INVITED = i18n.msg(
    "wizard.email_not_invited",
    "This address has no invitation. Check it or ask for an invitation.")
INVALID = i18n.msg("wizard.email_invalid", "Enter an email address.")
UNAVAILABLE = i18n.msg(
    "wizard.email_unavailable", "That did not work. Try again in a moment.")
THROTTLED = i18n.msg(
    "wizard.email_throttled", "Too many tries. Try again in a few minutes.")

_FIELD_ID = "welcome-email"
_INFO_ICON = (
    '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" '
    'stroke-width="1.6" aria-hidden="true" focusable="false"><circle cx="10" cy="10" '
    'r="7.5"></circle><path d="M10 9v5M10 6.5v.1" stroke-linecap="round"></path></svg>')


def _field_html(value, error, readonly=False):
    attrs = (
        ' maxlength="%d" required autocomplete="email" inputmode="email" '
        'autocapitalize="off" spellcheck="false"' % MAX_EMAIL_CHARS)
    if readonly:
        attrs += " readonly"
    error_html = ""
    if error is not None:
        error_id = _FIELD_ID + "-error"
        attrs += ' aria-invalid="true" aria-describedby="%s"' % error_id
        error_html = '<p class="field-error" id="%s" role="alert">%s</p>' % (
            error_id, layout.escape_html(i18n.t(error)))
    return ui_components.text_field_html(
        _FIELD_ID, EMAIL_FIELD, i18n.t(LABEL), value, "", error_html, attrs,
        input_type="email")


def _help_html():
    return '<p class="wizard-card__help">%s<a href="%s">%s</a></p>' % (
        _INFO_ICON, FRAME_DATA_ROUTE, layout.escape_html(i18n.t(FRAME_DATA)))


def render(ui_theme, value="", error=None):
    """The whole page; `error` is one of this module's messages, or None."""
    escape = layout.escape_html
    card = (
        '<section class="wizard-card"><form class="wizard-card__body" method="post" '
        'action="%s" novalidate>%s<button type="submit" class="btn btn--primary">%s'
        '</button></form>%s</section>'
    ) % (EMAIL_ROUTE, _field_html(value, error), escape(i18n.t(CONTINUE)), _help_html())
    body = wizard_shell.page_head_html(i18n.t(TITLE), i18n.t(SUBTITLE)) + card
    return wizard_shell.document(i18n.t(TITLE), body, STEP, ui_theme)


def render_signed_in(ui_theme, address, next_href):
    """The same page once the person is signed in and the frame is theirs
    (reached with Back from the next step): their address, read only, and
    Continue as a link to the next step."""
    escape = layout.escape_html
    card = (
        '<section class="wizard-card"><div class="wizard-card__body">%s'
        '<a class="btn btn--primary" href="%s">%s</a></div>%s</section>'
    ) % (_field_html(address, None, readonly=True), escape(next_href),
         escape(i18n.t(CONTINUE)), _help_html())
    body = wizard_shell.page_head_html(i18n.t(TITLE), i18n.t(SUBTITLE)) + card
    return wizard_shell.document(i18n.t(TITLE), body, STEP, ui_theme)
