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

from companion import i18n
from companion.ui import components as ui_components, console_only, groups as ui_groups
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
_PENDING_TITLE = i18n.msg("wifi_change.pending_title", "Change requested")
_PENDING_AT = i18n.msg(
    "wifi_change.pending_detail_at",
    "The frame will show its setup screen at its next check-in, around %s. "
    "Then follow the steps on the frame.")
_PENDING = i18n.msg(
    "wifi_change.pending_detail",
    "The frame will show its setup screen at its next check-in. "
    "Then follow the steps on the frame.")
_PILL = i18n.msg("wifi_change.pill", "Pending")
_CANCEL = i18n.msg("wifi_change.cancel", "Cancel the request")
_UNSUPPORTED = i18n.msg(
    "wifi_change.unsupported", "This frame needs a firmware update first.")

_CONSOLE_DESC_AT = i18n.msg(
    "wifi_change.console_detail_at",
    "The frame opens its setup screen at its next check-in (around %s).")
_CONSOLE_DESC = i18n.msg(
    "wifi_change.console_detail", "The frame opens its setup screen at its next check-in.")
_CONSOLE_PENDING_AT = i18n.msg(
    "wifi_change.console_pending_at",
    "Requested by %s at %s · setup screen around %s.")
_CONSOLE_PENDING = i18n.msg(
    "wifi_change.console_pending", "Requested by %s at %s · setup screen at the next check-in.")
_SETUP_TITLE = i18n.msg("wifi_change.setup_title", "Waiting for the frame")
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


def _ready_row(view):
    return _action_row(view, ROUTE, "icon-wireless", i18n.t(_ROW), "wifi-change__ask")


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
        + _action_row(view, ROUTE, "icon-refresh", i18n.t(_RETRY), "wifi-change__retry")
        + _action_row(view, ACK_ROUTE, "icon-check", i18n.t(_ACK), "wifi-change__ack"))


def _joined_rows(view):
    return (
        _result_status(i18n.t(_JOINED_TITLE), i18n.t(_JOINED) % view.result_clock,
                       i18n.t(_JOINED_PILL), "ok", False)
        + _ready_row(view))


def _wait_mark():
    return '<span class="wifi-wait" aria-hidden="true"></span>'


def _setup_row():
    return ui_groups.row(
        i18n.t(_SETUP_TITLE), detail=i18n.t(_SETUP), value_html=_wait_mark(),
        extra_class="wifi-change__status", attrs=WAIT_ATTR)


def _pending_rows(view):
    detail = (
        i18n.t(_PENDING_AT) % view.next_clock if view.next_clock else i18n.t(_PENDING))
    status = ui_groups.row(
        i18n.t(_PENDING_TITLE), detail=detail,
        value_html=ui_components.pill_html(i18n.t(_PILL)), extra_class="wifi-change__status")
    cancel = '<button type="submit" class="row__main">%s</button>' % _esc(i18n.t(_CANCEL))
    return status + '<li class="row row--action wifi-change__cancel">%s</li>' % _form(
        view, CANCEL_ROUTE, cancel, "wifi-change__form")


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
        rows = _setup_row()
    elif view.state == STATE_READY:
        rows = _ready_row(view)
    else:
        rows = ui_groups.row(
            i18n.t(_ROW), icon="icon-wireless", detail=i18n.t(_UNSUPPORTED),
            extra_class="wifi-change__unsupported")
    return ui_groups.group(
        rows, i18n.t(_GROUP), "frame-settings-wifi", extra_class="wifi-change")


def _console_detail(view):
    if view.state == STATE_PENDING:
        who = view.requested_by or "—"
        if view.next_clock:
            return i18n.t(_CONSOLE_PENDING_AT) % (who, view.requested_clock, view.next_clock)
        return i18n.t(_CONSOLE_PENDING) % (who, view.requested_clock)
    if view.state == STATE_UNSUPPORTED:
        return i18n.t(_UNSUPPORTED)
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
    if waiting or view.back_clock or view.state in (STATE_REFUSED, STATE_JOINED):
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
