# SPDX-License-Identifier: AGPL-3.0-only
"""The "Change Wi-Fi" action of one frame, in two places: the Wi-Fi group of
the companion's Frame settings (one row, no explanation until it is used;
once requested, what happens and when, an "En attente" pill and a Cancel
row) and the first row of the Console's Frame section (a key, one line and a
button; once requested, who asked and when, and a Cancel button).

A request only asks the frame to open its setup screen at its next check-in;
the network and its password are typed on the frame's own page and never
reach the site. A frame whose firmware cannot open that page shows the row
without an action and says why.

Markup only, over a `View`. Every value is escaped; the forms post to the
frame's own address with the anti-forgery token, so the page works with
scripts blocked.
"""
from typing import NamedTuple

from companion import i18n, prefs, static_files
from companion.ui import (
    components as ui_components, console_only, groups as ui_groups, modal as ui_modal)
from companion.ui.base import escape_html as _esc, icon_html

ROUTE = "/wifi-change"
CANCEL_ROUTE = "/wifi-change/cancel"
ACK_ROUTE = "/wifi-change/ack"
FROM_FIELD = "from"
FROM_CONSOLE = "console"

# The one-shot confirmation after a request is stored.
FLASH_REQUESTED = "wifi_change_requested"
FLASH_REQUESTED_TEXT = i18n.msg(
    "wifi_change.flash_requested",
    "Reconfiguration request sent — "
    "The frame will show its Wi-Fi screen at its next check-in.")

STATE_READY = "ready"
STATE_PENDING = "pending"
STATE_UNSUPPORTED = "unsupported"
# The frame has not said which version it runs yet: it says so at its next check-in.
STATE_UNREPORTED = "unreported"
_UNAVAILABLE_STATES = (STATE_UNSUPPORTED, STATE_UNREPORTED)
STATE_SETUP = "setup"
# How the last setup ended (server.wifi_setup_result): the network typed on
# the frame's page was refused, or the frame joined it.
STATE_REFUSED = "refused"
STATE_JOINED = "joined"

# Marks a row that waits for the frame; `fleet-anchors.js` refreshes such a row until
# the wait is over.
WAIT_ATTR = "data-wifi-wait"

_GROUP = i18n.msg("wifi_change.group", "Wi-Fi")
_ROW = i18n.msg("wifi_change.row", "Change Wi-Fi")
_CONFIRM_TITLE = i18n.msg("wifi_change.confirm_title", "Change Wi-Fi?")
_CONFIRM_WHEN_AT = i18n.msg("wifi_change.confirm_when_at", "On the frame, around %s")
_CONFIRM_WHEN = i18n.msg("wifi_change.confirm_when", "On the frame, at its next check-in")
_CONFIRM_STEPS = (
    i18n.msg("wifi_change.confirm_step_show", "At its next wake, the frame shows this code."),
    i18n.msg("wifi_change.confirm_step_scan", "Scan it with your phone."),
    i18n.msg("wifi_change.confirm_step_choose", "Choose the new network."))
_CONFIRM_NOTE = i18n.msg(
    "wifi_change.confirm_note", "If anything goes wrong, the frame keeps its old Wi-Fi.")
_CONFIRM_DISMISS = i18n.msg("wifi_change.confirm_dismiss", "Cancel")
_PREVIEW_ALT = i18n.msg("wifi_change.preview_alt", "The frame's Wi-Fi setup screen")
_PROGRESS_TITLE = i18n.msg("wifi_change.progress_title", "Changing Wi-Fi")
_PROGRESS_ASLEEP = i18n.msg(
    "wifi_change.progress_asleep", "The frame is asleep; it wakes soon.")
_PROGRESS_SCAN = i18n.msg("wifi_change.progress_scan", "Your turn: scan the frame's code.")
_STEP_SENT = i18n.msg("wifi_change.step_sent", "Request sent")
_STEP_WAKE = i18n.msg("wifi_change.step_wake", "Frame wakes up")
_STEP_CODE = i18n.msg("wifi_change.step_code", "Code on the frame")
_STEP_NETWORK = i18n.msg("wifi_change.step_network", "New network")
_AROUND = i18n.msg("wifi_change.around", "around %s")
_UNTIL = i18n.msg("wifi_change.until", "until %s")
_CANCEL = i18n.msg("wifi_change.cancel", "Cancel the request")
_UNSUPPORTED = i18n.msg(
    "wifi_change.unsupported", "This frame needs a firmware update first.")
_UNREPORTED = i18n.msg(
    "wifi_change.unreported", "Available after the frame's next check-in.")

_CONSOLE_DESC_AT = i18n.msg(
    "wifi_change.console_detail_at",
    "At the next check-in (around %s)")
_CONSOLE_DESC = i18n.msg(
    "wifi_change.console_detail", "At the next check-in")
_CONSOLE_PENDING_AT = i18n.msg(
    "wifi_change.console_pending_at",
    "Requested by %s at %s · setup screen around %s.")
_CONSOLE_PENDING = i18n.msg(
    "wifi_change.console_pending", "Requested by %s at %s · setup screen at the next check-in.")
_SETUP = i18n.msg(
    "wifi_change.setup_detail",
    "The setup screen is open on the frame. Waiting for it to come back on a network.")
_BACK = i18n.msg("wifi_change.back_detail", "Back on a network at %s.")
_REFUSED_TITLE = i18n.msg("wifi_change.refused_title", "Wrong password")
_REFUSED = i18n.msg("wifi_change.refused_detail", "At %s. The frame stayed on its previous Wi-Fi.")
_REFUSED_PILL = i18n.msg("wifi_change.refused_pill", "Refused")
_RETRY = i18n.msg("wifi_change.retry", "Retry the setup")
_ACK = i18n.msg("wifi_change.ack", "Got it")
_JOINED_TITLE = i18n.msg("wifi_change.joined_title", "Wi-Fi connected")
_JOINED = i18n.msg("wifi_change.joined_detail", "At %s. The frame now uses the new network.")
_JOINED_PILL = i18n.msg("wifi_change.joined_pill", "Connected")
_CONSOLE_REFUSED = i18n.msg(
    "wifi_change.console_refused", "Wrong password at %s. The frame stayed on its previous Wi-Fi.")
_CONSOLE_REASON = i18n.msg("wifi_change.console_reason", "Wi-Fi reason: %s")
_CONSOLE_JOINED = i18n.msg(
    "wifi_change.console_joined", "New Wi-Fi at %s. The frame now uses it.")
_CONSOLE_RETRY = i18n.msg("wifi_change.console_retry", "Retry")
_CONSOLE_ACK_DETAIL = i18n.msg(
    "wifi_change.console_ack_detail", "Removes the alert and the frame's band.")
_CONSOLE_ARIA = i18n.msg("wifi_change.console_aria", "Change Wi-Fi: %s")
_CONSOLE_CANCEL_ARIA = i18n.msg(
    "wifi_change.console_cancel_aria", "Cancel the request to change Wi-Fi: %s")


class View(NamedTuple):
    """One frame's Change Wi-Fi state for the page: `state` is one of the
    STATE_ values, `next_clock` the local time of the frame's next
    check-in ("" when unknown), and for a pending request who asked
    (`requested_by`, "" when unknown) and when (`requested_clock`). `back_clock` is
    the local time a frame came back on a network after its last setup screen, ""
    when that is not recent."""
    device_id: str
    state: str
    next_clock: str = ""
    requested_by: str = ""
    requested_clock: str = ""
    back_clock: str = ""
    # For STATE_REFUSED and STATE_JOINED: the local time the frame reported
    # it, and for a refusal the decoded Wi-Fi reason ("" when unknown).
    result_clock: str = ""
    reason: str = ""
    # The frame's panel lies on its side (wider than tall): picks the picture
    # of its setup screen. `setup_until_clock` is the local time its setup
    # screen closes, "" when it is not open.
    landscape: bool = False
    setup_until_clock: str = ""
    # The Frame settings page the confirmation returns to when dismissed.
    page_path: str = ""


def action_path(device_id, route):
    """`route` under the frame's own address."""
    return "/devices/%s%s" % (device_id, route)


def _form(view, route, inner_html, css, from_console=False):
    hidden = (
        '<input type="hidden" name="%s" value="%s">' % (FROM_FIELD, FROM_CONSOLE)
        if from_console else "")
    return '<form method="post" action="%s" class="%s">%s%s%s</form>' % (
        _esc(action_path(view.device_id, route)), css, ui_components.csrf_field(), hidden,
        inner_html)


def _action_row(view, route, icon, label, css):
    """One plain row that posts `route`: an icon chip, the words, a chevron."""
    inner = (
        ui_groups.chip_html(icon)
        + '<span class="row__text"><span class="row__label">%s</span></span>' % _esc(label)
        + icon_html(ui_groups.CHEVRON_ICON_ID, ui_groups.CHEVRON_ICON_SIZE, "row__chevron"))
    button = '<button type="submit" class="row__main">%s</button>' % inner
    return '<li class="row row--action %s">%s</li>' % (
        css, _form(view, route, button, "wifi-change__form"))


CONFIRM_ID = "wifi-change-confirm"


def _confirm_row(icon, label, css):
    """A row that opens the confirmation; without script, its link shows it in place."""
    inner = (
        ui_groups.chip_html(icon)
        + '<span class="row__text"><span class="row__label">%s</span></span>' % _esc(label)
        + icon_html(ui_groups.CHEVRON_ICON_ID, ui_groups.CHEVRON_ICON_SIZE, "row__chevron"))
    return '<li class="row row--action %s">%s</li>' % (
        css, ui_modal.trigger_html(CONFIRM_ID, inner, "row__main"))


def _ready_row(view):
    return _confirm_row("icon-wireless", i18n.t(_ROW), "wifi-change__ask")


def _preview_html(view):
    src = static_files.wifi_setup_preview_route(view.landscape, prefs.current_lang())
    return (
        '<div class="wifi-preview wifi-preview--%s"><img src="%s" alt="%s" width="%d" '
        'height="%d"></div>' % (
            "landscape" if view.landscape else "portrait", _esc(src),
            _esc(i18n.t(_PREVIEW_ALT)),
            *(static_files.WIFI_SETUP_PREVIEW_CSS_SIZE[view.landscape])))


def _confirm_body(view):
    when = (i18n.t(_CONFIRM_WHEN_AT) % view.next_clock if view.next_clock
            else i18n.t(_CONFIRM_WHEN))
    steps = "".join(
        '<li><span class="wifi-confirm__num" aria-hidden="true">%d</span>%s</li>' % (
            n, _esc(i18n.t(text))) for n, text in enumerate(_CONFIRM_STEPS, 1))
    return (
        _preview_html(view)
        + '<p class="wifi-confirm__when"><span>%s</span></p>' % _esc(when)
        + '<ol class="wifi-confirm__steps">%s</ol>' % steps
        + '<p class="wifi-confirm__note">%s</p>' % _esc(i18n.t(_CONFIRM_NOTE)))


def confirm_dialog_html(view):
    """The confirmation a Change Wi-Fi row opens: the picture of the frame's
    setup screen, when it will show, three steps, then the request itself."""
    return ui_modal.dialog_html(
        CONFIRM_ID, i18n.t(_CONFIRM_TITLE), action_path(view.device_id, ROUTE),
        ui_components.csrf_field(), _confirm_body(view), i18n.t(_ROW),
        i18n.t(_CONFIRM_DISMISS), view.page_path,
        secondary_dismiss=True, focus_title=True)


def _result_status(title, detail, pill, tone, refused):
    label = ('<span class="wifi-change__refused">%s</span>' % _esc(title)
             if refused else _esc(title))
    return ui_groups.row(
        label_html=label, icon="icon-wireless", detail=detail,
        value_html=ui_components.pill_html(pill, tone=tone),
        extra_class="wifi-change__status wifi-change__status--%s" % (
            STATE_REFUSED if refused else STATE_JOINED))


def _refused_rows(view):
    return (
        _result_status(i18n.t(_REFUSED_TITLE), i18n.t(_REFUSED) % view.result_clock,
                       i18n.t(_REFUSED_PILL), "error", True)
        + _confirm_row("icon-refresh", i18n.t(_RETRY), "wifi-change__retry")
        + _action_row(view, ACK_ROUTE, "icon-check", i18n.t(_ACK), "wifi-change__ack"))


def _joined_rows(view):
    return (
        _result_status(i18n.t(_JOINED_TITLE), i18n.t(_JOINED) % view.result_clock,
                       i18n.t(_JOINED_PILL), "ok", False)
        + _ready_row(view))


def _wait_mark():
    return '<span class="wifi-wait" aria-hidden="true"></span>'


_CHECK_SVG = (
    '<svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true" fill="none" '
    'stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M5 12l5 5 9-10"/></svg>')


def _step(label, state, when=""):
    """One step of the progress: done (ticked), now (turning) or later (grey)."""
    mark = _CHECK_SVG if state == "done" else ""
    chip = '<span class="wifi-progress__when">%s</span>' % _esc(when) if when else ""
    return '<li class="wifi-progress__step wifi-progress__step--%s">' \
        '<span class="wifi-progress__dot">%s</span><span>%s</span>%s</li>' % (
            state, mark, _esc(label), chip)


def _progress_steps(view, setup):
    if setup:
        until = i18n.t(_UNTIL) % view.setup_until_clock if view.setup_until_clock else ""
        return (_step(i18n.t(_STEP_SENT), "done") + _step(i18n.t(_STEP_WAKE), "done")
                + _step(i18n.t(_STEP_CODE), "now", until)), _step(i18n.t(_STEP_NETWORK), "later")
    around = i18n.t(_AROUND) % view.next_clock if view.next_clock else ""
    return (_step(i18n.t(_STEP_SENT), "done") + _step(i18n.t(_STEP_WAKE), "now", around)
            + _step(i18n.t(_STEP_CODE), "later") + _step(i18n.t(_STEP_NETWORK), "later")), ""


def _progress_row(view, setup):
    """The Wi-Fi change under way: which step it is at, with a turning mark on it;
    on the frame's setup screen, a picture of that screen."""
    head = (
        '<div class="wifi-progress__head">%s<span class="row__text">'
        '<span class="row__label">%s</span><span class="row__detail">%s</span></span></div>' % (
            ui_groups.chip_html("icon-wireless"), _esc(i18n.t(_PROGRESS_TITLE)),
            _esc(i18n.t(_PROGRESS_SCAN if setup else _PROGRESS_ASLEEP))))
    steps, after = _progress_steps(view, setup)
    body = '<ol class="wifi-progress__steps">%s</ol>' % steps
    if setup:
        body += _preview_html(view) + '<ol class="wifi-progress__steps">%s</ol>' % after
    return '<li class="row wifi-change__status wifi-progress wifi-progress--%s" %s>%s%s</li>' % (
        STATE_SETUP if setup else STATE_PENDING, WAIT_ATTR, head, body)


def _pending_rows(view):
    cancel = (
        icon_html("icon-close", ui_groups.CHIP_ICON_SIZE, "wifi-change__cancel-icon")
        + '<span class="row__text"><span class="row__label">%s</span></span>' % _esc(
            i18n.t(_CANCEL)))
    button = '<button type="submit" class="row__main">%s</button>' % cancel
    return _progress_row(view, False) + (
        '<li class="row row--action wifi-change__cancel">%s</li>' % _form(
            view, CANCEL_ROUTE, button, "wifi-change__form"))


def _unavailable_text(view):
    """Why Change Wi-Fi cannot be asked yet: an update first, or the frame's
    next check-in when it has not reported its version."""
    return i18n.t(_UNREPORTED if view.state == STATE_UNREPORTED else _UNSUPPORTED)


def group_html(view):
    """The Wi-Fi group of Frame settings; "" without a view."""
    if view is None:
        return ""
    if view.state == STATE_PENDING:
        rows = _pending_rows(view)
    elif view.state == STATE_REFUSED:
        rows = _refused_rows(view)
    elif view.state == STATE_JOINED:
        rows = _joined_rows(view)
    elif view.state == STATE_SETUP:
        rows = _progress_row(view, True)
    elif view.state == STATE_READY:
        rows = _ready_row(view)
    else:
        rows = ui_groups.row(
            i18n.t(_ROW), icon="icon-wireless", detail=_unavailable_text(view),
            extra_class="wifi-change__unsupported")
    # The dialog is rendered in every supported state, even those with no
    # row opening it: the background refresh swaps the group and the dialog
    # separately and never adds a node, so a wait that ends in a refusal
    # still finds the dialog its "Change" row opens.
    dialog = confirm_dialog_html(view) if view.state not in _UNAVAILABLE_STATES else ""
    return ui_groups.group(
        rows, i18n.t(_GROUP), "frame-settings-wifi", extra_class="wifi-change") + dialog


def _console_detail(view):
    if view.state == STATE_PENDING:
        who = view.requested_by or "—"
        if view.next_clock:
            return i18n.t(_CONSOLE_PENDING_AT) % (who, view.requested_clock, view.next_clock)
        return i18n.t(_CONSOLE_PENDING) % (who, view.requested_clock)
    if view.state in _UNAVAILABLE_STATES:
        return _unavailable_text(view)
    if view.state == STATE_SETUP:
        return i18n.t(_SETUP)
    if view.state == STATE_REFUSED:
        return i18n.t(_CONSOLE_REFUSED) % view.result_clock
    if view.state == STATE_JOINED:
        return i18n.t(_CONSOLE_JOINED) % view.result_clock
    if view.back_clock:
        return i18n.t(_BACK) % view.back_clock
    if view.next_clock:
        return i18n.t(_CONSOLE_DESC_AT) % view.next_clock
    return i18n.t(_CONSOLE_DESC)


def _console_button(view, route, label, aria="", extra=""):
    aria_attr = ' aria-label="%s"' % _esc(aria) if aria else ""
    return _form(
        view, route,
        '<button class="fleet-option__button%s"%s>%s</button>' % (extra, aria_attr, _esc(label)),
        "fleet-option__form", from_console=True)


def _console_control(view, frame_name):
    aria = i18n.t(_CONSOLE_ARIA) % frame_name
    if view.state == STATE_SETUP:
        return ""
    if view.state == STATE_PENDING:
        return _console_button(
            view, CANCEL_ROUTE, i18n.t(_CANCEL), i18n.t(_CONSOLE_CANCEL_ARIA) % frame_name,
            " fleet-option__button--cancel")
    if view.state == STATE_REFUSED:
        # Under the sentence on a computer; on a phone the row itself
        # retries and the acknowledgement is a row of its own.
        return '<div class="wifi-change__actions">%s%s</div>' % (
            _console_button(view, ROUTE, i18n.t(_CONSOLE_RETRY)),
            _console_button(view, ACK_ROUTE, i18n.t(_ACK), extra=" wifi-change__ack-button"))
    if view.state in (STATE_READY, STATE_JOINED):
        return _console_button(view, ROUTE, i18n.t(_ROW), aria)
    return '<button class="fleet-option__button" disabled aria-label="%s">%s</button>' % (
        _esc(aria), _esc(i18n.t(_ROW)))


def _console_label(view):
    if view.state == STATE_REFUSED:
        pill = ui_components.pill_html(i18n.t(_REFUSED_PILL), tone="error")
    elif view.state == STATE_JOINED:
        pill = ui_components.pill_html(i18n.t(_JOINED_PILL), tone="ok")
    else:
        return _esc(i18n.t(_ROW))
    return '%s <span class="wifi-change__pill">%s</span>' % (_esc(i18n.t(_ROW)), pill)


def _console_ack_row(view):
    """The phone's own "Got it" row under a refusal."""
    return (
        '<li class="row fleet-option wifi-change-ack-option">%s<div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>'
        '<span class="row__detail">%s</span></span></div>%s</li>' % (
            console_only.row_icon_html("icon-check"), _esc(i18n.t(_ACK)),
            _esc(i18n.t(_CONSOLE_ACK_DETAIL)),
            _console_button(view, ACK_ROUTE, i18n.t(_ACK))))


def console_row_html(view, frame_name):
    """The Change Wi-Fi row of the Console's Settings section (and, under a
    refusal, the phone's acknowledgement row); "" without a view."""
    if view is None:
        return ""
    waiting = view.state in (STATE_PENDING, STATE_SETUP)
    refused = view.state == STATE_REFUSED
    # A state the row reports (a wait, the time the frame is back, how the last setup
    # ended) stays in view; the description of the action sits behind the row's "i"
    # button.
    detail = _esc(_console_detail(view))
    if refused and view.reason:
        detail += '<span class="wifi-change__reason">%s</span>' % _esc(
            i18n.t(_CONSOLE_REASON) % view.reason)
    # A refusal, a result or a reason the button is off is read in place.
    if (waiting or view.back_clock
            or view.state in (STATE_REFUSED, STATE_JOINED) + _UNAVAILABLE_STATES):
        tip, detail_html = "", '<span class="row__detail">%s</span>' % detail
    else:
        tip, detail_html = console_only.info_tip_html(
            i18n.t(_ROW), _console_detail(view)), ""
    classes = "row fleet-option wifi-change-option" + (
        " wifi-change-option--%s" % view.state if view.state in (STATE_REFUSED, STATE_JOINED)
        else "")
    row = (
        '<li class="%s"%s>%s<div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>%s'
        '%s</span></div>%s%s</li>' % (
            classes, " " + WAIT_ATTR if waiting else "",
            console_only.row_icon_html("icon-wireless"), _console_label(view), tip,
            detail_html, _wait_mark() if waiting else "", _console_control(view, frame_name)))
    return row + (_console_ack_row(view) if refused else "")
