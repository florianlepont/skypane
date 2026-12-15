# SPDX-License-Identifier: AGPL-3.0-only
"""The page a refused welcome link answers with: the sign-in card saying the
link no longer works, one line asking to scan the frame's code again, the
Sign in button and the Credits link.

One page for every refusal (an unknown, malformed or already claimed token,
or too many tries): it never tells which case it was. Pure markup: it reads
nothing but the request language.
"""
from companion import i18n, layout

TITLE = i18n.msg("welcome.refused_title", "This link no longer works")
LINE = i18n.msg("welcome.refused_line", "Scan the frame's code again.")
SIGN_IN = i18n.msg("common.sign_in", "Sign in")
CREDITS = i18n.msg("credits.credits", "Credits")
LOGIN_ROUTE = "/login"
CREDITS_ROUTE = "/credits"


def refused_page(ui_theme):
    """The whole refused-link document."""
    escape = layout.escape_html
    body = (
        layout.logo_mark_html(40)
        + '<h1 class="page-title">%s</h1>' % escape(i18n.t(TITLE))
        + '<p class="text-body">%s</p>' % escape(i18n.t(LINE))
        + '<a class="login-signin" href="%s">%s</a>' % (LOGIN_ROUTE, escape(i18n.t(SIGN_IN)))
        + '<a class="text-link login-card__link" href="%s">%s</a>' % (
            CREDITS_ROUTE, escape(i18n.t(CREDITS))))
    return layout.login_shell(body, ui_theme=ui_theme)
