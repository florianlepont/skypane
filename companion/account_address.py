# SPDX-License-Identifier: AGPL-3.0-only
"""Change one's email address from the Account page.

POST `/account/address` checks the new address, then starts a step-up
sign-in (`companion/step_up.py`) carrying it in the server-side attempt.
Once the person has typed their password at Auth0, the step-up changes the
address at Auth0 (which mails a confirmation link to the new one), then
stores it on the SkyPane account and audits it in one transaction, and the
person lands on Account with "Address changed".

Security invariants:
- The POST needs a signed-in person and the anti-forgery token; it only ever
  changes the caller's own account, and only after the step-up proved it is
  them. The address is re-checked when the step-up comes back.
- Sign-in matches the stored (issuer, subject), never the address, so the
  person keeps signing in to the same account.
- Neither address appears in the audit row, a log or a page address: the
  typed address lives only in the server-side attempt.
- The old address is not warned: SkyPane has no mailer of its own and Auth0
  writes only to the new one.
"""
import os
import sqlite3

from companion import audit, auth0_management, fleet_moves, oidc, prefs, route_types, step_up
from companion import login_page
from companion.pages import account_address_page as page
from server import fleet_db

PURPOSE = "address"
ACTION_ADDRESS = "user.address_change"
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)


def _account(state_dir, user_id):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_db.get_user_account(conn, user_id)
    finally:
        conn.close()


def offered(h, principal):
    """Whether the Email row opens the sheet: sign-in through Auth0 is set up
    and the caller's account is linked to an identity."""
    if principal is None or principal.user_id is None:
        return False
    try:
        if h._auth0_config() is None:
            return False
        row = _account(h.args.state_dir, principal.user_id)
    except (oidc.Auth0ConfigError,) + _STORE_ERRORS:
        return False
    return row is not None and bool(row["iss"] and row["sub"])


def check(state_dir, user_id, typed):
    """(normalised address, None) when `typed` can become the address of
    `user_id`, else (None, one of the page's error codes)."""
    if not isinstance(typed, str) or len(typed) > page.MAX_CHARS:
        return None, page.ERROR_INVALID
    try:
        email = fleet_db.normalize_email(typed)
    except ValueError:
        return None, page.ERROR_INVALID
    conn = fleet_db.connect(state_dir)
    try:
        holder = fleet_db.get_user_id_by_normalized_email(conn, email)
    finally:
        conn.close()
    if holder == user_id:
        return None, page.ERROR_SAME
    if holder is not None:
        return None, page.ERROR_TAKEN
    return email, None


def _reopen(error):
    return "%s?%s=%s" % (page.ACCOUNT_ROUTE, page.REOPEN_ERROR, error)


def _audit_failed(h, user_id, reason):
    try:
        audit.record_standalone(
            h, ACTION_ADDRESS, "user", str(user_id), "failed", {"reason": reason})
    except _STORE_ERRORS:
        pass


def _store(h, user_id, email):
    """The new address on the account and its audit row, in one
    transaction; True when stored."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        with fleet_db.transaction(conn):
            if not fleet_db.set_user_email(conn, user_id, email):
                return False
            audit.record_in(h, conn, ACTION_ADDRESS, "user", str(user_id), "ok")
    finally:
        conn.close()
    return True


def _change(h, attempt, user_id):
    """The step-up action: (Account with its toast, label), or None."""
    try:
        email, error = check(h.args.state_dir, user_id, attempt.payload)
        row = _account(h.args.state_dir, user_id)
    except _STORE_ERRORS:
        return None
    if error is not None or row is None:
        _audit_failed(h, user_id, error or "unknown_user")
        return (_reopen(error), login_page.CONTINUE_TARGET_ACCOUNT) if error else None
    result = auth0_management.change_email(os.environ, row["iss"], row["sub"], email)
    if not result.ok:
        _audit_failed(h, user_id, result.reason)
        if result.reason == auth0_management.REASON_EXISTS:
            return _reopen(page.ERROR_TAKEN), login_page.CONTINUE_TARGET_ACCOUNT
        return None
    try:
        stored = _store(h, user_id, email)
    except _STORE_ERRORS + (ValueError,):
        stored = False
    if not stored:
        _audit_failed(h, user_id, "store_failed")
        return None
    target = fleet_moves.with_flash(page.ACCOUNT_ROUTE, page.FLASH_CHANGED)
    return target, login_page.CONTINUE_TARGET_ACCOUNT


step_up.register(PURPOSE, _change, page.FLASH_FAILED)


def handle_start(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = h._principal()
    if principal.user_id is None:
        return h.redirect(fleet_moves.with_flash(page.ACCOUNT_ROUTE, page.FLASH_FAILED))
    form = h.read_form()
    try:
        email, error = check(h.args.state_dir, principal.user_id, form.get(page.FIELD))
    except _STORE_ERRORS:
        return h.redirect(fleet_moves.with_flash(page.ACCOUNT_ROUTE, page.FLASH_FAILED))
    if error is not None:
        return h.redirect(_reopen(error))
    return step_up.start(h, principal, PURPOSE, payload=email)


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(page.ADDRESS_ROUTE), handle_start,
        route_types.SIGNED_IN, csrf=True),
)
