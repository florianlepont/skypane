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


def _ready_row(view):
    inner = (
        ui_groups.chip_html("icon-radio")
        + '<span class="row__text"><span class="row__label">%s</span></span>' % _esc(
            i18n.t(_ROW))
        + icon_html(ui_groups.CHEVRON_ICON_ID, ui_groups.CHEVRON_ICON_SIZE, "row__chevron"))
    button = '<button type="submit" class="row__main">%s</button>' % inner
    return '<li class="row row--action wifi-change__ask">%s</li>' % _form(
        view, ROUTE, button, "wifi-change__form")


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
    elif view.state == STATE_SETUP:
        rows = _setup_row()
    elif view.state == STATE_READY:
        rows = _ready_row(view)
    else:
        rows = ui_groups.row(
            i18n.t(_ROW), icon="icon-radio", detail=i18n.t(_UNSUPPORTED),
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
    if view.back_clock:
        return i18n.t(_BACK) % view.back_clock
    if view.next_clock:
        return i18n.t(_CONSOLE_DESC_AT) % view.next_clock
    return i18n.t(_CONSOLE_DESC)


def console_row_html(view, frame_name):
    """The first row of the Console's Frame section; "" without a view."""
    if view is None:
        return ""
    aria = _esc(i18n.t(_CONSOLE_ARIA) % frame_name)
    waiting = view.state in (STATE_PENDING, STATE_SETUP)
    if view.state == STATE_SETUP:
        control = ""
    elif view.state == STATE_PENDING:
        control = _form(
            view, CANCEL_ROUTE,
            '<button class="fleet-option__button fleet-option__button--cancel" aria-label="%s">'
            '%s</button>' % (
                _esc(i18n.t(_CONSOLE_CANCEL_ARIA) % frame_name), _esc(i18n.t(_CANCEL))),
            "fleet-option__form", from_console=True)
    elif view.state == STATE_READY:
        control = _form(
            view, ROUTE,
            '<button class="fleet-option__button" aria-label="%s">%s</button>' % (
                aria, _esc(i18n.t(_ROW))),
            "fleet-option__form", from_console=True)
    else:
        control = '<button class="fleet-option__button" disabled aria-label="%s">%s</button>' % (
            aria, _esc(i18n.t(_ROW)))
    # A state the row reports (a wait, the time the frame is back) stays in view; the
    # description of the action sits behind the row's "i" button.
    detail = _console_detail(view)
    if waiting or view.back_clock:
        tip, detail_html = "", '<span class="row__detail">%s</span>' % _esc(detail)
    else:
        tip, detail_html = console_only.info_tip_html(i18n.t(_ROW), detail), ""
    return (
        '<li class="row fleet-option wifi-change-option"%s>%s<div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>%s'
        '%s</span></div>%s%s</li>' % (
            " " + WAIT_ATTR if waiting else "",
            console_only.row_icon_html("icon-radio"), _esc(i18n.t(_ROW)), tip,
            detail_html, _wait_mark() if waiting else "", control))
