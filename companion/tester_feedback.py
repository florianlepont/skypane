# SPDX-License-Identifier: AGPL-3.0-only
"""Tester feedback from Home: who may send, when the invitation shows, and the
two device-scoped POSTs that send a message and dismiss the invitation.

Security invariants:
- Only the frame's owner or one of its co-managers may send or dismiss; an
  administrator gets no bypass (another household's frame answers 404, like
  any unknown page). The frame id comes from the matched path.
- Both routes need the per-session anti-forgery token; dismissal is a POST,
  never a GET.
- The message is checked by server/feedback.py's rules and stored as typed
  text; a refusal re-renders Home in the POST response with the text in the
  textarea (escaped), never in an address or a log line.
- The frame state attached to a message is built here by
  companion/feedback_snapshot.py from an allow-list, never from the form.
"""
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from companion import device_scope, feedback_snapshot, frame_health, layout, prefs, route_types
from companion.pages import home_feedback, home_page
from server import feedback, fleet_db

FEEDBACK_ROUTE = home_feedback.SEND_ROUTE
DISMISS_ROUTE = home_feedback.DISMISS_ROUTE
# The invitation shows from this long after the frame's first check-in (a
# prepared or gifted frame can be registered long before it is delivered).
INVITE_AFTER = timedelta(days=7)
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)
# How much of a refused text is sent back into the sheet.
_ECHO_CAP = 2 * feedback.MAX_MESSAGE_CHARS

_REFUSALS = {
    feedback.EMPTY: (400, home_feedback.ERROR_EMPTY),
    feedback.TOO_LONG: (400, home_feedback.ERROR_TOO_LONG),
    feedback.INVALID: (400, home_feedback.ERROR_FAILED),
}


def _may_send(conn, device_id, user_id):
    row = fleet_db.get_device(conn, device_id)
    if row is None:
        return False
    if row["owner_user_id"] == user_id:
        return True
    return fleet_db.is_co_manager(conn, device_id, user_id)


def can_send(state_dir_root, device_id, user_id):
    """True when `user_id` owns or co-manages the frame `device_id`. A store
    that cannot be read answers False."""
    if not state_dir_root or user_id is None:
        return False
    try:
        conn = fleet_db.connect_readonly(state_dir_root)
    except _STORE_ERRORS:
        return False
    try:
        return _may_send(conn, device_id, user_id)
    except _STORE_ERRORS:
        return False
    finally:
        conn.close()


def _prompt_done(state_dir_root, device_id, user_id):
    try:
        conn = fleet_db.connect_readonly(state_dir_root)
    except _STORE_ERRORS:
        return True
    try:
        return feedback.prompt_done(conn, user_id, device_id)
    except _STORE_ERRORS:
        return True
    finally:
        conn.close()


def _invitation_due(device, now):
    first = frame_health.first_checkin(device.state_dir)
    return first is not None and now - first >= INVITE_AFTER


def home_feedback_state(ctx, device, principal, now=None):
    """What Home shows of the feedback feature to `principal` on `device`:
    the pill for its owner or a co-manager, the invitation from 7 days
    after the frame's first check-in until it is dismissed or answered,
    and the thank-you after a send."""
    if principal is None or device is None:
        return home_feedback.HomeFeedback()
    root = ctx.root_state_dir
    if not can_send(root, device.id, principal.user_id):
        return home_feedback.HomeFeedback()
    moment = now or datetime.now(timezone.utc)
    invite = (_invitation_due(device, moment)
              and not _prompt_done(root, device.id, principal.user_id))
    return home_feedback.HomeFeedback(
        show_pill=True, show_invitation=invite,
        sent=ctx.flash_key == home_feedback.FLASH_SENT)


def _home():
    return device_scope.scoped(layout.HOME_ROUTE)


def _refuse(h, device, status, error, text):
    """Home again, in this response, with the sheet open on `error` and the
    typed text kept."""
    ctx = h.page_context(device)
    body = home_page.render(
        ctx, place=h._detection_place(device),
        feedback=home_feedback.HomeFeedback(
            show_pill=True, error=error, text=text[:_ECHO_CAP]))
    return h.send_html(status, h._page_shell_for(layout.HOME_ROUTE, body, ctx))


def _store(h, principal, device, text):
    """Store the message with the frame's snapshot; None when stored, else
    (status, error key)."""
    state_json = feedback_snapshot.build_snapshot(device, datetime.now(timezone.utc))
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            feedback.add(
                conn, principal.user_id, device.id, device.name or "", text, state_json,
                int(time.time()))
        finally:
            conn.close()
    except feedback.RateLimited:
        return 429, home_feedback.ERROR_RATE_LIMITED
    except feedback.InvalidMessage as exc:
        return _REFUSALS.get(exc.error, (400, home_feedback.ERROR_FAILED))
    except _STORE_ERRORS:
        return 503, home_feedback.ERROR_FAILED
    return None


def _sender(h, m):
    principal = h._safe_principal()
    if principal is None or not can_send(h.args.state_dir, m.device.id, principal.user_id):
        return None
    return principal


def handle_send(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = _sender(h, m)
    if principal is None:
        return h.send_html(404, h._not_found_page())
    raw = h.read_form().get(home_feedback.MESSAGE_FIELD, "")
    text, error = feedback.check_message(raw)
    if text is None:
        status, key = _REFUSALS.get(error or feedback.INVALID, _REFUSALS[feedback.INVALID])
        return _refuse(h, m.device, status, key, raw)
    refused = _store(h, principal, m.device, text)
    if refused is not None:
        return _refuse(h, m.device, refused[0], refused[1], raw)
    return h.redirect("%s?flash=%s" % (_home(), home_feedback.FLASH_SENT))


def handle_dismiss(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = _sender(h, m)
    if principal is None:
        return h.send_html(404, h._not_found_page())
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            feedback.dismiss_prompt(conn, principal.user_id, m.device.id, int(time.time()))
        finally:
            conn.close()
    except _STORE_ERRORS:
        # Nothing stored: the invitation stays and can be dismissed again.
        pass
    return h.redirect(_home())


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(FEEDBACK_ROUTE), handle_send,
        route_types.OWNER_DEVICE, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(DISMISS_ROUTE), handle_dismiss,
        route_types.OWNER_DEVICE, csrf=True),
)
