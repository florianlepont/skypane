# SPDX-License-Identifier: AGPL-3.0-only
"""The Factory reset page (a frame reset over USB): markup only.

An administrator gives a frame that is already prepared or registered a new
secret in three steps, one shown at a time: the hardware type and release,
plugging the frame in and choosing its USB port, then checking the address
read from the chip, typing it back and resetting. The page drives the same
script as the Prepare a frame page (its mount carries `data-intent="reset"`),
so the steps, the notices and the finished panel are the same markup; only the
third step differs: it shows
the warning, the address the administrator came from when there is one, and the
field in which the chip's address is typed back before anything is written.

The markup carries no secret, hash, address or pre-filled value: the type, the
release and the expected address reach the script in the URL fragment of the
link that opened the page, which is never sent to the server. Nothing about a
network is typed on this page, the address every frame calls is server
configuration that is never rendered, and every dynamic value is escaped here.
"""
from companion import i18n
from companion.pages import prepare_page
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
    "admin_reset.step_check", "Check, type the address and reset")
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
_EXPECTED_LABEL = i18n.msg("admin_reset.expected_label", "Address you came from")
_WARNING_TITLE = i18n.msg(
    "admin_reset.warning_title", "This erases the frame's settings")
_WARNING = i18n.msg(
    "admin_reset.warning",
    "The frame gets a new secret and loses its settings, including its "
    "network. It is also removed from its owner's account, so its owner has "
    "to set it up from a phone and pair it again.")
_CONFIRM_LABEL = i18n.msg(
    "admin_reset.confirm_label", "Type the address read from the chip")
_CONFIRM_HELP = i18n.msg(
    "admin_reset.confirm_help",
    "Letters in any case, with or without colons or hyphens.")
_RESET = i18n.msg("admin_reset.reset", "Reset this frame")
_NOSCRIPT = i18n.msg(
    "admin_reset.noscript",
    "Resetting a frame needs JavaScript and a desktop browser with Web "
    "Serial, such as Chrome or Edge. The steps are listed below, but they "
    "cannot be used in this browser as it is now.")
_DONE_TITLE = i18n.msg("admin_reset.done_title", "Frame reset")
_DONE_HINT = i18n.msg(
    "admin_reset.done_hint",
    "This frame has no network yet and is no longer on an account. Its owner "
    "sets it up from a phone and pairs it again.")

# Wording of this flow that differs from the preparation page's; every other
# text the script shows is the preparation page's.
_SCRIPT_OVERRIDES = {
    "ready": i18n.msg(
        "admin_reset.ready",
        "Check the address, type it back, then reset the frame."),
    "registering": i18n.msg(
        "admin_reset.registering", "Replacing the frame's secret on the server…"),
    "done": i18n.msg(
        "admin_reset.done",
        "Frame reset. It is waiting to be set up and paired again."),
    "failed_write": i18n.msg(
        "admin_reset.failed_write",
        "Writing to the frame failed. The frame's record on the server was not "
        "changed. Unplug the frame, plug it in again and try again."),
    "failed_verify": i18n.msg(
        "admin_reset.failed_verify",
        "The frame's memory does not match the file that was written (%s). The "
        "frame's record on the server was not changed. Try again."),
    "failed_commit": i18n.msg(
        "admin_reset.failed_commit",
        "The frame was written but its record could not be updated. Try "
        "again: it will get a new secret."),
    "failed_title": i18n.msg("admin_reset.failed_title", "Not reset"),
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
    return {**prepare_page.SCRIPT_TEXTS, **_SCRIPT_OVERRIDES}


def _warning_html():
    return (
        '<div class="pair-alert" id="%s">%s<div class="pair-alert__text">'
        '<p class="field-error pair-alert__title">%s</p><p class="text-label">%s</p>'
        "</div></div>"
    ) % (WARNING_ID, icon_html("icon-toast-error", 20, "pair-alert__icon"),
         _t(_WARNING_TITLE), _t(_WARNING))


def _expected_row_html():
    return (
        '<div class="modal__field" id="%s-row" hidden>'
        '<span id="%s-label">%s</span>'
        '<output id="%s" class="prepare-address mono" aria-labelledby="%s-label"></output>'
        "</div>") % (EXPECTED_ID, EXPECTED_ID, _t(_EXPECTED_LABEL), EXPECTED_ID, EXPECTED_ID)


def _confirm_field_html():
    control = (
        '<input type="text" id="%s" name="confirm" value="" disabled autocomplete="off" '
        'autocapitalize="off" spellcheck="false" maxlength="40" data-1p-ignore '
        'data-lpignore="true">' % CONFIRM_ID)
    return prepare_page.field_html(CONFIRM_ID, _CONFIRM_LABEL, control, _CONFIRM_HELP)


def _check_step(view):
    reset = ui_components.button_html(
        i18n.t(_RESET), "danger", attrs=' id="%s" disabled' % prepare_page.GO_ID)
    return (
        '<p class="text-label">%s</p>%s%s%s%s'
        '<div class="pair-alert" id="%s" role="alert" hidden></div>%s'
    ) % (
        _t(_CHECK_HELP), prepare_page.facts_html(view), _expected_row_html(),
        _warning_html(), _confirm_field_html(), prepare_page.ALERT_ID,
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
            prepare_page.STEP_CHECK, _check_step(view), False, _STEP_CHECK_TITLE)))
    listed = (
        (prepare_page.step_title(prepare_page.STEP_TYPE), _TYPE_HELP),
        (prepare_page.step_title(prepare_page.STEP_PORT), _PORT_HELP),
        (_STEP_CHECK_TITLE, _CHECK_HELP))
    return prepare_page.shell_html(
        view, steps, prepare_page.done_html(_DONE_TITLE, _DONE_HINT),
        prepare_page.script_config(view.urls, script_messages()), INTENT, _NOSCRIPT, listed)


def render(view):
    """The page body: the three steps. With no flashable release there is
    nothing to step through, so the page says so."""
    if not any(view.releases.values()):
        return '<p class="text-label">%s</p>' % _t(prepare_page.NO_RELEASE_MESSAGE)
    return _card_html(view)
