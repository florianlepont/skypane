# SPDX-License-Identifier: AGPL-3.0-only
"""Change one's password from the Account page.

POST `/account/password` starts a step-up sign-in (`companion/step_up.py`);
once the person has typed their current password at Auth0, the step-up
asks Auth0 for a short-lived password-change ticket and sends the browser
to it. Auth0's page sets the new password and returns to
`/account/password/done`, which hands over to Account with "Password
changed".

Security invariants:
- The POST needs a signed-in person and the anti-forgery token; the ticket
  is for the caller's own stored identity, and only after the step-up
  proved it is them.
- The ticket link goes to the browser once, in the interstitial; it is never
  stored, logged or audited. The audit row names the action only.
- The done page is public and changes nothing: it only shows the toast.
"""
import os
import sqlite3

from companion import audit, auth0_management, fleet_moves, login_page, oidc, prefs
from companion import route_types, step_up
from companion.pages import account_password_page as page
from server import fleet_db

PURPOSE = "password"
ACTION_PASSWORD = "user.password_change"
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)


def _identity(state_dir, user_id):
    """The stored (iss, sub) of `user_id`, or (None, None)."""
    conn = fleet_db.connect(state_dir)
    try:
        row = fleet_db.get_user_account(conn, user_id)
    finally:
        conn.close()
    if row is None:
        return None, None
    return row["iss"], row["sub"]


def offered(h, principal):
    """Whether the Account page shows the Password row: sign-in through
    Auth0 is set up and the caller's account is linked to an identity."""
    if principal is None or principal.user_id is None:
        return False
    try:
        if h._auth0_config() is None:
            return False
        iss, sub = _identity(h.args.state_dir, principal.user_id)
    except (oidc.Auth0ConfigError,) + _STORE_ERRORS:
        return False
    return bool(iss and sub)


def _ticket_target(h, attempt, user_id):
    """The step-up action: the ticket link and its label, or None."""
    try:
        iss, sub = _identity(h.args.state_dir, user_id)
        cfg = h._auth0_config()
    except (oidc.Auth0ConfigError,) + _STORE_ERRORS:
        return None
    if cfg is None:
        return None
    result = auth0_management.password_ticket(
        os.environ, iss, sub, cfg.public_url + page.DONE_ROUTE)
    outcome = "ok" if result.ok else "failed"
    detail = None if result.ok else {"reason": result.reason}
    try:
        audit.record_standalone(h, ACTION_PASSWORD, "user", str(user_id), outcome, detail)
    except _STORE_ERRORS:
        pass
    if not result.ok:
        return None
    return result.link, page.CONTINUE_TO


step_up.register(PURPOSE, _ticket_target, page.FLASH_FAILED)


def handle_start(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    return step_up.start(h, h._principal(), PURPOSE)


def handle_done(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    target = fleet_moves.with_flash(page.ACCOUNT_ROUTE, page.FLASH_CHANGED)
    return h.send_html(200, login_page.interstitial_page(
        login_page.INTERSTITIAL_IN, target, login_page.CONTINUE_TARGET_ACCOUNT,
        h._pre_session_theme()))


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(page.PASSWORD_ROUTE), handle_start,
        route_types.SIGNED_IN, csrf=True),
    route_types.Route(
        "GET", route_types.Exact(page.DONE_ROUTE), handle_done, route_types.PUBLIC),
)
