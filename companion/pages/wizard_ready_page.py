# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's last page: "It's ready" with the frame's picture and "See my
frame", or, while the frame still installs an update, "One moment" with a
moving bar and the picture greyed, reloading itself until the update is
done.

Pure markup: the picture address comes from the server's frame preview
route, everything else is fixed text.
"""
from companion import i18n, layout
from companion.pages import wizard_shell

READY_ROUTE = "/start/ready"
STEP = 8
# How often the "One moment" page reloads, in seconds.
WAIT_REFRESH_S = 15

READY_TITLE = i18n.msg("wizard.ready_title", "It's ready")
READY_LINE = i18n.msg("wizard.ready_line", "The frame is showing its first picture.")
SEE_FRAME = i18n.msg("wizard.ready_see", "See my frame")
FINISH = i18n.msg("wizard.ready_finish", "Finish")
PICTURE_ALT = i18n.msg("wizard.ready_alt", "First picture")
WAIT_TITLE = i18n.msg("wizard.wait_title", "One moment")
WAIT_LINE = i18n.msg(
    "wizard.wait_line", "The frame is installing an update. Leave it switched on.")
WAIT_ROW = i18n.msg("wizard.wait_row", "Update")
WAIT_AFTER = i18n.msg("wizard.wait_after", "Your first picture shows right after.")
WAIT_ALT = i18n.msg("wizard.wait_alt", "First picture, after the update")


def _ready_card(picture_src, finish=False):
    escape = layout.escape_html
    return (
        '<section class="wizard-card"><form class="wizard-card__body" method="post" '
        'action="%s">%s<img class="wizard-picture" src="%s" alt="%s">'
        '<button type="submit" class="btn btn--primary">%s</button></form></section>'
    ) % (
        READY_ROUTE, layout.csrf_field(), escape(picture_src),
        escape(i18n.t(PICTURE_ALT)), escape(i18n.t(FINISH if finish else SEE_FRAME)))


def _wait_card(picture_src):
    escape = layout.escape_html
    return (
        '<section class="wizard-card"><div class="wizard-card__body">'
        '<p class="wizard-wait__row">%s</p>'
        '<div class="wizard-wait__bar" role="progressbar" aria-label="%s"><span></span></div>'
        '<img class="wizard-picture wizard-picture--waiting" src="%s" alt="%s">'
        '<p class="wizard-wait__after">%s</p></div></section>'
    ) % (
        escape(i18n.t(WAIT_ROW)), escape(i18n.t(WAIT_ROW)), escape(picture_src),
        escape(i18n.t(WAIT_ALT)), escape(i18n.t(WAIT_AFTER)))


def render(ui_theme, back_href, picture_src, updating=False, finish=False):
    """The whole page; `updating` shows "One moment" instead of "It's
    ready"; `finish` labels the button "Finish" (the person is on the
    frame's own network, and the button leads back to the frame)."""
    if updating:
        body = wizard_shell.page_head_html(i18n.t(WAIT_TITLE), i18n.t(WAIT_LINE)) + (
            _wait_card(picture_src))
        return wizard_shell.document(
            i18n.t(WAIT_TITLE), body, STEP, ui_theme, back_href, refresh_s=WAIT_REFRESH_S)
    body = wizard_shell.page_head_html(i18n.t(READY_TITLE), i18n.t(READY_LINE)) + (
        _ready_card(picture_src, finish))
    return wizard_shell.document(i18n.t(READY_TITLE), body, STEP, ui_theme, back_href)


def handoff(ui_theme, fin_url):
    """After "Finish": the same title and a link to the frame's own last
    page, which the page also opens by itself at once."""
    escape = layout.escape_html
    body = wizard_shell.page_head_html(i18n.t(READY_TITLE), i18n.t(READY_LINE)) + (
        '<a class="btn btn--primary" href="%s">%s</a>' % (
            escape(fin_url), escape(i18n.t(FINISH))))
    return wizard_shell.document(
        i18n.t(READY_TITLE), body, STEP, ui_theme, None, refresh_s=0, refresh_url=fin_url)
