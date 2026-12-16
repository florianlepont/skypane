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
- The only active administrator is never offered the row, and the deletion
  refuses them anyway (`fleet_db.LastAdminError`): nothing changes and the
  Account page says so.
- The local deletion commits before Auth0 is called. An Auth0 failure cannot
  undo it: it is audited as `user.identity_delete` failed (reason only, never
  the address or the subject) and the person still lands on the done page.
- The done page is public and reads nothing: once the cookie is cleared the
  browser no longer has a session.
"""
import os
import sqlite3
from typing import NamedTuple

from companion import audit, auth, auth0_management, fleet_moves, prefs, route_types
from companion.pages import account_delete_page as page
from server import account_deletion, fleet_db, fleet_ops

ACTION_IDENTITY_DELETE = "user.identity_delete"
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, fleet_ops.OpsError, OSError)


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


def _delete_locally(h, user_id):
    conn = fleet_db.connect(h.args.state_dir)
    try:
        return account_deletion.delete_account(
            conn, h.args.state_dir, user_id, audit.actor_for(h), account_deletion.VIA_SELF)
    finally:
        conn.close()


def _delete_identity(h, result):
    """Delete the Auth0 user behind the deleted account; audit a failure."""
    outcome = auth0_management.delete_user(os.environ, result.iss, result.sub)
    if outcome.ok:
        return
    # The person is gone: the row names them as the redacted label, never by
    # address, and keeps no network address either.
    actor = fleet_db.AuditActor(None, fleet_db.DELETED_USER_LABEL % result.user_id, None)
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            with fleet_db.transaction(conn):
                fleet_db.audit_append(
                    conn, actor, ACTION_IDENTITY_DELETE, "user", str(result.user_id),
                    "failed", {"reason": outcome.reason})
        finally:
            conn.close()
    except _STORE_ERRORS:
        pass


def handle_delete(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = h._principal()
    if principal is None or principal.user_id is None:
        return _failed(h)
    try:
        result = _delete_locally(h, principal.user_id)
    except _STORE_ERRORS:
        return _failed(h)
    _delete_identity(h, result)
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
