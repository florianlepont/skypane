# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Your code" page: the address the code went to, an envelope
picture, the six-digit field, Continue, then "Send the code again" and "Use
another address", and the link to what the frame sends and who sees it.

Pure markup. The address is echoed only into the subtitle, escaped; the
typed code is never echoed back; the error is this module's fixed message.
"""
from companion import i18n, layout
from companion.pages import welcome_email_page, wizard_shell
from companion.ui import components as ui_components

CODE_ROUTE = "/welcome/code"
RESEND_ROUTE = "/welcome/code/resend"
CODE_FIELD = "code"
# Room for a pasted code with spaces; the server strips them.
MAX_CODE_CHARS = 12

TITLE = i18n.msg("wizard.code_title", "Your code")
SUBTITLE = i18n.msg("wizard.code_subtitle", "Sent to %s.")
LABEL = i18n.msg("wizard.code_label", "6-digit code")
CONTINUE = i18n.msg("wizard.code_continue", "Continue")
RESEND = i18n.msg("wizard.code_resend", "Send the code again")
OTHER_ADDRESS = i18n.msg("wizard.code_other_address", "Use another address")
WRONG = i18n.msg(
    "wizard.code_wrong", "This code does not match. Check the latest e-mail.")

_FIELD_ID = "welcome-code"
# A light envelope with its flap and a dark pill of six dots: the code that
# waits in the mailbox. Fixed colours, so it reads the same in both themes.
_ENVELOPE = (
    '<svg class="wizard-code__art" width="112" height="72" viewBox="0 0 112 72" '
    'aria-hidden="true" focusable="false"><defs><linearGradient id="wizard-code-env" '
    'x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#D6E4FA"/>'
    '<stop offset="1" stop-color="#EEF4FD"/></linearGradient></defs>'
    '<rect x="1" y="1" width="110" height="70" rx="10" fill="url(#wizard-code-env)" '
    'stroke="#C9D3E1" stroke-width="1"/>'
    '<path d="M5 8 L56 40 L107 8" fill="none" stroke="#7D8796" stroke-width="2.4" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    '<rect x="25" y="47" width="62" height="16" rx="8" fill="#1F2430"/>'
    + "".join('<circle cx="%.1f" cy="55" r="2.6" fill="#FFFFFF"/>' % (34 + 8.8 * k)
              for k in range(6))
    + "</svg>")


def _field_html(error):
    attrs = (
        ' class="wizard-code__input" maxlength="%d" required inputmode="numeric" '
        'autocomplete="one-time-code" autocapitalize="off" spellcheck="false"'
        % MAX_CODE_CHARS)
    error_html = ""
    if error is not None:
        error_id = _FIELD_ID + "-error"
        attrs += ' aria-invalid="true" aria-describedby="%s"' % error_id
        error_html = '<p class="field-error" id="%s" role="alert">%s</p>' % (
            error_id, layout.escape_html(i18n.t(error)))
    return ui_components.text_field_html(
        _FIELD_ID, CODE_FIELD, i18n.t(LABEL), "", "", error_html, attrs)


def _links_html():
    escape = layout.escape_html
    return (
        '<div class="wizard-code__links">'
        '<form method="post" action="%s"><button type="submit">%s</button></form>'
        '<a href="%s">%s</a></div>'
    ) % (RESEND_ROUTE, escape(i18n.t(RESEND)), welcome_email_page.EMAIL_ROUTE,
         escape(i18n.t(OTHER_ADDRESS)))


def render(ui_theme, address, error=None):
    """The whole page for a code sent to `address`; `error` is `WRONG` or
    None."""
    escape = layout.escape_html
    card = (
        '<section class="wizard-card"><div class="wizard-card__body">%s'
        '<form class="wizard-code__form" method="post" action="%s" novalidate>%s'
        '<button type="submit" class="btn btn--primary">%s</button></form>%s</div>'
        '%s</section>'
    ) % (_ENVELOPE, CODE_ROUTE, _field_html(error), escape(i18n.t(CONTINUE)),
         _links_html(), welcome_email_page.help_html())
    body = wizard_shell.page_head_html(i18n.t(TITLE), i18n.t(SUBTITLE) % address) + card
    return wizard_shell.document(i18n.t(TITLE), body, welcome_email_page.STEP, ui_theme)
