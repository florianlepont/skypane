# SPDX-License-Identifier: AGPL-3.0-only
"""Let the signed-in person delete their own account from the Account page.

The Account page asks `offer` what the confirmation lists; the POST runs
`server.account_deletion.delete_account` for the caller, then deletes the
sign-in identity at Auth0, clears the session cookie and sends the browser
to the public "Account deleted" page.

Security invariants:
- The POST needs a signed-in person and the anti-forgery token; the account
  deleted is always the caller's own (the user id comes from the session,
  never from the form).
- The deletion runs straight away only when the session's sign-in is
  recent (`RECENT_SIGN_IN_S`); an older session first goes through a
  step-up sign-in (`companion/step_up.py`), and the account is deleted only
  once the very same person typed their password again at Auth0.
- The only active administrator is never offered the row, and the deletion
  refuses them anyway (`fleet_db.LastAdminError`): nothing changes and the
  Account page says so.
- The local deletion commits before Auth0 is called. An Auth0 failure cannot
  undo it: it is audited as `user.identity_delete` failed (reason only, never
  the address or the subject) and the person still lands on the done page.
- The done page is public and reads nothing: once the cookie is cleared the
  browser no longer has a session.
"""
import sqlite3
from typing import NamedTuple

from companion import audit, auth, fleet_moves, identity_delete, prefs, route_types, step_up
from companion.pages import account_delete_page as page
from server import account_deletion, fleet_db, fleet_ops, fleet_sessions

_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, fleet_ops.OpsError, OSError)
PURPOSE = "account_delete"
# How old, in seconds, a session's sign-in may be for the deletion to run
# without typing the password again.
RECENT_SIGN_IN_S = 600


class Offer(NamedTuple):
    """What the confirmation lists for the caller."""

    owned: tuple[str, ...]
    shared: tuple[str, ...]
    has_places: bool


def _frame_name(frame):
    return frame.name or frame.device_id


def _offer_in(conn, user_id, role):
    if role == route_types.ADMIN and fleet_db.count_active_admins(conn) <= 1:
        return None
    facts = account_deletion.preview(conn, user_id)
    return Offer(
        tuple(_frame_name(f) for f in facts.owned),
        tuple(_frame_name(f) for f in facts.co_managed), facts.places > 0)


def offer(h, principal):
    """The caller's `Offer`, or None when the row is not shown: no account
    row (an operator session), the only active administrator, or a store
    problem."""
    if principal is None or principal.user_id is None:
        return None
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            return _offer_in(conn, principal.user_id, principal.role)
        finally:
            conn.close()
    except _STORE_ERRORS:
        return None


def _failed(h):
    return h.redirect(fleet_moves.with_flash(page.ACCOUNT_ROUTE, page.FLASH_FAILED))


def _self_actor(h, conn, user_id):
    """The audit actor for the person deleting their own account. After a
    step-up the request still carries the replaced session cookie, so the
    actor is built from `user_id` rather than from that cookie."""
    actor = audit.actor_for(h)
    if actor.user_id == user_id:
        return actor
    account = fleet_db.get_user_account(conn, user_id)
    email = str(account["email"]) if account is not None else "unknown"
    return fleet_db.AuditActor(user_id, email, actor.source_ip)


def _delete_locally(h, user_id):
    conn = fleet_db.connect(h.args.state_dir)
    try:
        return account_deletion.delete_account(
            conn, h.args.state_dir, user_id, _self_actor(h, conn, user_id),
            account_deletion.VIA_SELF)
    finally:
        conn.close()


def _delete(h, user_id):
    """Delete `user_id` and its sign-in identity; False when nothing changed."""
    try:
        result = _delete_locally(h, user_id)
    except _STORE_ERRORS:
        return False
    identity_delete.delete_identity(h.args.state_dir, result)
    return True


def _signed_in_recently(h):
    """Whether this request's session was opened by a sign-in at most
    `RECENT_SIGN_IN_S` ago. A session is only ever created by a sign-in, so
    its creation time is the sign-in time."""
    token = h._raw_session_token()
    if not token:
        return False
    now = h._clock()
    record = fleet_sessions.lookup_session(
        h._fleet_conn(), auth.hash_session_token(token), now)
    return record is not None and 0 <= now - record.created_at <= RECENT_SIGN_IN_S


def _after_step_up(h, attempt, user_id):
    """The step-up action: the done page and its label, or None."""
    if not _delete(h, user_id):
        return None
    return page.DELETED_ROUTE, page.CONTINUE_TO


step_up.register(PURPOSE, _after_step_up, page.FLASH_FAILED, ends_session=True)


def handle_delete(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = h._principal()
    if principal is None or principal.user_id is None:
        return _failed(h)
    try:
        recent = _signed_in_recently(h)
    except _STORE_ERRORS:
        return _failed(h)
    if not recent:
        return step_up.start(h, principal, PURPOSE)
    if not _delete(h, principal.user_id):
        return _failed(h)
    return h.redirect(page.DELETED_ROUTE, set_cookie=auth.logout_set_cookie_header())


def handle_deleted(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    return h.send_html(200, page.done_page(h._pre_session_theme()))


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(page.DELETE_ROUTE), handle_delete,
        route_types.SIGNED_IN, csrf=True),
    route_types.Route(
        "GET", route_types.Exact(page.DELETED_ROUTE), handle_deleted, route_types.PUBLIC),
)
