# SPDX-License-Identifier: AGPL-3.0-only
"""The Factory reset page (a frame reset over USB): markup only.

An administrator gives a frame that is already prepared or registered a new
secret in four steps, one shown at a time: the hardware type and release,
plugging the frame in and choosing its USB port, checking the address
read from the chip, typing it back and resetting, then the frame's self-test. The page drives the same
script as the Prepare a frame page (its mount carries `data-intent="reset"`),
so the steps, the notices and the finished panel are the same markup (the
self-test step is the preparation page's own, with two sentences reworded); only
the third step differs: it shows
the warning, the address the administrator came from when there is one, and the
field in which the chip's address is typed back before anything is written.

The markup carries no secret, hash, address or pre-filled value: the type, the
release and the expected address reach the script in the URL fragment of the
link that opened the page, which is never sent to the server. Nothing about a
network is typed on this page, the address every frame calls is server
configuration that is never rendered, and every dynamic value is escaped here.
"""
from companion import i18n
from companion.pages import prepare_calibration_step, prepare_page
from companion.ui import components as ui_components
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html

RESET_ROUTE = "/fleet/reset"
EXPECTED_ID = "prepare-expected"
CONFIRM_ID = "prepare-confirm"
WARNING_ID = "reset-warning"
INTENT = "reset"

TITLE = i18n.msg("admin_reset.title", "Factory reset")
PURPOSE = i18n.msg(
    "admin_reset.purpose",
    "Give a frame that is already prepared a new secret over USB, after "
    "typing its address back.")
_STEP_CHECK_TITLE = i18n.msg(
    "admin_reset.step_check", "Reset")
_TYPE_HELP = i18n.msg(
    "admin_reset.step_type_help",
    "Choose the hardware type of the frame to reset and the release to write to it.")
_PORT_HELP = i18n.msg(
    "admin_reset.port_help",
    "Unplug the live frame first: it must not be on the cable. Plug the frame "
    "to reset into this computer with a USB cable and press its Reset button, "
    "then choose its USB port. Nothing is written in this step.")
_CHECK_HELP = i18n.msg(
    "admin_reset.check_help",
    "The address is read from the chip. Type it back below to confirm that "
    "this is the frame you mean to reset. Nothing is written before you do.")
_EXPECTED_LABEL = i18n.msg("admin_reset.expected_label", "Frame to reset")
_NOTICE_TITLE = i18n.msg("admin_reset.notice_title", "It starts over from scratch")
_NOTICE_ITEMS = (
    i18n.msg("admin_reset.notice_secret", "A new secret is given to it."),
    i18n.msg("admin_reset.notice_settings", "Its settings are forgotten, network included."),
    i18n.msg(
        "admin_reset.notice_owner",
        "It leaves its owner's account, and the owner has to pair it again from a phone."),
)
_CONFIRM_LABEL = i18n.msg(
    "admin_reset.confirm_label", "Type the address read from the chip to confirm")
_CONFIRM_HELP = i18n.msg(
    "admin_reset.confirm_help",
    "Letters in any case, with or without colons or hyphens.")
_CONFIRM_MATCH = i18n.msg("admin_reset.confirm_match", "This address matches the frame.")
_RESET = i18n.msg("admin_reset.reset", "Reset this frame")
_NOSCRIPT = i18n.msg(
    "admin_reset.noscript",
    "Resetting a frame needs JavaScript and a desktop browser with Web "
    "Serial, such as Chrome or Edge. The steps are listed below, but they "
    "cannot be used in this browser as it is now.")
_DONE_TITLE = i18n.msg("admin_reset.done_title", "Frame reset")

# Wording of this flow that differs from the preparation page's; every other
# text the script shows is the preparation page's.
_SCRIPT_OVERRIDES = {
    "ready": i18n.msg(
        "admin_reset.ready",
        "Check the address, type it back, then reset the frame."),
    "stage_register": i18n.msg(
        "admin_reset.registering", "Replacing the frame's secret on the server…"),
    "sub_register": i18n.msg(
        "admin_reset.sub_register",
        "Everything written matches. The server is replacing the frame's secret."),
    "done": i18n.msg(
        "admin_reset.done",
        "Frame reset. It is waiting to be set up and paired again."),
    "failed_write": i18n.msg(
        "admin_reset.failed_write",
        "Writing to the frame failed. The frame's record on the server was not "
        "changed. Unplug the frame, plug it in again and try again."),
    "failed_write_region": i18n.msg(
        "admin_reset.failed_write_region",
        "Writing to the frame failed (%s). The frame's record on the server was "
        "not changed. Unplug the frame, plug it in again and try again."),
    "failed_verify": i18n.msg(
        "admin_reset.failed_verify",
        "The frame's memory does not match the file that was written (%s). The "
        "frame's record on the server was not changed. Try again."),
    "failed_commit": i18n.msg(
        "admin_reset.failed_commit",
        "The frame was written but its record could not be updated. Try "
        "again: it will get a new secret."),
    "failed_title": i18n.msg("admin_reset.failed_title", "Not reset"),
    "selftest_not_reported": i18n.msg(
        "admin_reset.selftest_not_reported",
        "No self-test result was received. The frame may have restarted, may not be "
        "fully connected, or its release may not report a self-test. It was reset "
        "all the same."),
    "selftest_wrong_frame": i18n.msg(
        "admin_reset.selftest_wrong_frame",
        "The frame on the cable is not the one that was just reset, so nothing was "
        "written. Plug that frame in again, or skip the self-test."),
    "refused_new": i18n.msg(
        "admin_reset.refused_new",
        "This frame is not registered, so there is nothing to reset. Nothing "
        "was written. To set up a new frame, use Prepare a frame."),
    "refused_type_mismatch": i18n.msg(
        "admin_reset.refused_type_mismatch",
        "This frame is registered under another hardware type. Nothing was "
        "written. Choose its hardware type and try again."),
    "refused_prefill_mismatch": i18n.msg(
        "admin_reset.refused_prefill_mismatch",
        "This is not the frame you came to reset: its address is not the one "
        "you came from. Nothing was written."),
}


def script_messages():
    """The wording the script shows on this page: the preparation page's,
    with this flow's texts in place of the ones that differ."""
    return {
        **prepare_page.SCRIPT_TEXTS, **prepare_calibration_step.SCRIPT_TEXTS,
        **_SCRIPT_OVERRIDES}


def _notice_html():
    items = "".join(
        '<li><span class="reset-notice__dot" aria-hidden="true"></span>%s</li>' % _t(item)
        for item in _NOTICE_ITEMS)
    return (
        '<div class="reset-notice" id="%s"><p class="reset-notice__title">%s%s</p>'
        '<ul class="reset-notice__list">%s</ul></div>'
    ) % (WARNING_ID, icon_html("icon-warning", 18), _t(_NOTICE_TITLE), items)


def _expected_row_html():
    return (
        '<div class="modal__field" id="%s-row" hidden>'
        '<span id="%s-label">%s</span>'
        '<output id="%s" class="prepare-address mono" aria-labelledby="%s-label"></output>'
        "</div>") % (EXPECTED_ID, EXPECTED_ID, _t(_EXPECTED_LABEL), EXPECTED_ID, EXPECTED_ID)


def _confirm_field_html():
    return (
        '<div class="modal__field"><label for="%s">%s</label>'
        '<input type="text" id="%s" name="confirm" value="" disabled autocomplete="off" '
        'autocapitalize="off" spellcheck="false" maxlength="40" data-1p-ignore '
        'data-lpignore="true">'
        '<p class="text-label" id="%s-help">%s</p>'
        '<p class="text-label reset-match" id="%s-match" hidden>%s%s</p></div>'
    ) % (CONFIRM_ID, _t(_CONFIRM_LABEL), CONFIRM_ID, CONFIRM_ID, _t(_CONFIRM_HELP),
         CONFIRM_ID, icon_html("icon-check", 16), _t(_CONFIRM_MATCH))


def _check_step(view):
    reset = ui_components.button_html(
        i18n.t(_RESET), "danger", attrs=' id="%s" disabled' % prepare_page.GO_ID)
    return (
        '<p class="text-label">%s</p>%s%s%s%s%s'
        '<div class="pair-alert" id="%s" role="alert" hidden></div>%s'
    ) % (
        _t(_CHECK_HELP), prepare_page.facts_html(view), _expected_row_html(),
        _notice_html(), _confirm_field_html(), prepare_page.progress_html(),
        prepare_page.ALERT_ID,
        prepare_page.check_actions_html(reset))


def _card_html(view):
    steps = "".join((
        prepare_page.step_html(
            prepare_page.STEP_TYPE, prepare_page.type_step_html(view, _TYPE_HELP), True,
            collapsed_html=prepare_page.type_done_html()),
        prepare_page.step_html(
            prepare_page.STEP_PORT, prepare_page.port_step_html(_PORT_HELP), False,
            collapsed_html=prepare_page.port_done_html()),
        prepare_page.step_html(
            prepare_page.STEP_CHECK, _check_step(view), False, _STEP_CHECK_TITLE,
            collapsed_html=prepare_page.check_done_html()),
        prepare_page.selftest_step_html(),
        prepare_calibration_step.calibration_step_html()))
    listed = (
        (prepare_page.step_title(prepare_page.STEP_TYPE), _TYPE_HELP),
        (prepare_page.step_title(prepare_page.STEP_PORT), _PORT_HELP),
        (_STEP_CHECK_TITLE, _CHECK_HELP),
        (prepare_page.step_title(prepare_page.STEP_SELFTEST), prepare_page.SELFTEST_HELP),
        prepare_calibration_step.noscript_item())
    return prepare_page.shell_html(
        view, steps, prepare_page.done_html(_DONE_TITLE),
        prepare_page.script_config(view.urls, script_messages()), INTENT, _NOSCRIPT, listed)


def render(view):
    """The page body: the four steps. With no flashable release there is
    nothing to step through, so the page says so."""
    if not any(view.releases.values()):
        return '<p class="text-label">%s</p>' % _t(prepare_page.NO_RELEASE_MESSAGE)
    return _card_html(view)
