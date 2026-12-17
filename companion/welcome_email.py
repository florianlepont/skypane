# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's email step: GET and POST /welcome/address, reached with the
welcome cookie a frame's link left.

Security invariants:
- Both routes answer the refused-link page unless the welcome cookie still
  holds the token of a pending frame; the token is never read from the form.
- The address is looked up among active local users only. Nothing is
  created: an unknown address gets the "no invitation" message and claims
  nothing; a known one is sent to the normal sign-in with the address as a
  hint and the claim route as the next page. An account that has never
  signed in (no stored identity) first gets a short-lived Auth0
  password-change ticket, so the person chooses a password here; Auth0's
  "Back to" button then opens GET /welcome/signin (the application's login
  address at Auth0), which starts the same sign-in while the welcome cookie
  lasts and is the plain sign-in page otherwise. Only an invited, never-used account on a
  frame whose token is still unclaimed gets one, and the link goes to the
  browser once, in the hop page, never into a log or an audit row.
- Unknown addresses are throttled per frame token and per address; a
  locked caller gets the "too many tries" message whatever the address.
- The address goes into no log, audit row or address of this site except
  the sign-in start's `login_hint` (deleted by the companion Caddy log
  filter, like the identity provider's address in the redirect).
"""
import hashlib
import os
import re
import sqlite3
from urllib.parse import urlencode

from companion import audit, auth0_management, login_page, oidc, prefs, route_types
from companion import throttle, welcome
from companion.pages import account_password_page, welcome_email_page as page, welcome_page
from server import fleet_db, fleet_ops

SIGN_IN_ROUTE = "/login/auth0"
# Where Auth0 sends the person back after choosing a password.
RETURN_ROUTE = "/welcome/signin"
PLAIN_SIGN_IN_ROUTE = "/login"
CLAIM_ROUTE = "/welcome/claim"
# The wizard's next step after the claim (the frame is now the person's).
WIZARD_ROUTE = "/start"
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)
ACTION_FIRST_PASSWORD = "user.first_password"

LIMIT = 5
LOCKOUT_S = 300
TOKEN_THROTTLE = throttle.LockoutThrottle(limit=LIMIT, lockout_s=LOCKOUT_S)
ADDRESS_THROTTLE = throttle.LockoutThrottle(limit=LIMIT, lockout_s=LOCKOUT_S)


def _key(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _start(h):
    prefs.set_request_prefs(lang=h._lang_from_request())
    prefs.set_request_csrf("")
    # The default same-origin Referer policy stays: no-referrer would make
    # the browser post the form with "Origin: null", which the POST origin
    # check refuses. These addresses carry no secret.
    return welcome.cookie_token(h)


def handle_get(h, m):
    if _start(h) is None:
        return welcome.refused(h)
    return h.send_html(200, page.render(h._resolved_ui_theme()))


def _invited(h, address):
    """The active local user row of `address`, or None."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = fleet_db.get_user_by_email(conn, address)
    finally:
        conn.close()
    return row if row is not None and not row["disabled"] else None


def _hop(h, target, label):
    """A page whose meta refresh opens `target`, not a redirect: a redirect
    chain that follows this form's POST to another site is held to the CSP's
    `form-action 'self'`, so the browser would stop it without a word."""
    return h.send_html(200, login_page.interstitial_page(
        login_page.INTERSTITIAL_IN, target, label, h._resolved_ui_theme()))


def _first_password_link(h, row, address):
    """For an account that has never signed in, the link of a password-change
    ticket; None otherwise or on any failure."""
    if row["sub"]:
        return None
    try:
        cfg = h._auth0_config()
    except oidc.Auth0ConfigError:
        return None
    if cfg is None:
        return None
    result = auth0_management.first_password_ticket(os.environ, address, cfg.client_id)
    try:
        audit.record_standalone(
            h, ACTION_FIRST_PASSWORD, "user", str(row["id"]),
            "ok" if result.ok else "failed", None if result.ok else {"reason": result.reason})
    except _STORE_ERRORS:
        pass
    return result.link if result.ok else None


def _answer(h, status, value, error):
    return h.send_html(status, page.render(h._resolved_ui_theme(), value, error))


def handle_post(h, m):
    token = _start(h)
    if token is None:
        return welcome.refused(h)
    raw = h.read_form().get(page.EMAIL_FIELD, "")
    typed = raw.strip()[:page.MAX_EMAIL_CHARS] if isinstance(raw, str) else ""
    if not _EMAIL_RE.fullmatch(typed):
        return _answer(h, 400, typed, page.INVALID)
    address = fleet_db.normalize_email(typed)
    keys = (_key(token), _key(address))
    if TOKEN_THROTTLE.locked_for(keys[0]) or ADDRESS_THROTTLE.locked_for(keys[1]):
        return _answer(h, 429, typed, page.THROTTLED)
    try:
        row = _invited(h, address)
    except _STORE_ERRORS:
        return _answer(h, 503, typed, page.UNAVAILABLE)
    if row is None:
        TOKEN_THROTTLE.record_failure(keys[0])
        ADDRESS_THROTTLE.record_failure(keys[1])
        return _answer(h, 400, typed, page.NOT_INVITED)
    sign_in = "%s?%s" % (SIGN_IN_ROUTE, urlencode({"next": CLAIM_ROUTE, "login_hint": address}))
    link = _first_password_link(h, row, address)
    if link:
        return _hop(h, link, account_password_page.CONTINUE_TO)
    return _hop(h, sign_in, login_page.CONTINUE_TARGET_SIGN_IN)


def handle_return(h, m):
    """GET /welcome/signin, where Auth0 sends a person who has just chosen
    a password: the sign-in that ends at the claim while the welcome cookie
    lasts, the plain sign-in page otherwise. The address is not known here,
    so the sign-in comes without a hint."""
    if _start(h) is None:
        return h.redirect(PLAIN_SIGN_IN_ROUTE)
    return h.redirect("%s?%s" % (SIGN_IN_ROUTE, urlencode({"next": CLAIM_ROUTE})))


def handle_claim(h, m):
    """GET /welcome/claim, where the sign-in from the email page lands: the
    signed-in person becomes the owner of the frame the welcome cookie
    opens, in one audited transaction. Any refusal (no cookie, a token
    already used, an inactive account) shows the refused-link page."""
    token = _start(h)
    principal = h._safe_principal()
    clear = welcome.clear_cookie_header()
    if token is None or principal is None or principal.user_id is None:
        return h.send_html(
            welcome.REFUSED_STATUS, welcome_page.refused_page(h._resolved_ui_theme()),
            set_cookies=[clear])
    conn = fleet_db.connect(h.args.state_dir)
    try:
        if welcome.is_resume_code(token):
            fleet_ops.claim_resume_code(
                conn, h.args.state_dir, token, principal.user_id, audit.actor_for(h))
        else:
            fleet_ops.claim_by_token(
                conn, h.args.state_dir, welcome.token_sha256(token), principal.user_id,
                audit.actor_for(h))
    except (fleet_ops.ClaimRefused, fleet_ops.OwnerUnavailable):
        return h.send_html(
            welcome.REFUSED_STATUS, welcome_page.refused_page(h._resolved_ui_theme()),
            set_cookies=[clear])
    finally:
        conn.close()
    return h.redirect(WIZARD_ROUTE, set_cookie=clear)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(page.EMAIL_ROUTE), handle_get, route_types.PUBLIC),
    route_types.Route(
        "POST", route_types.Exact(page.EMAIL_ROUTE), handle_post, route_types.PUBLIC),
    route_types.Route(
        "GET", route_types.Exact(RETURN_ROUTE), handle_return, route_types.PUBLIC),
    route_types.Route(
        "GET", route_types.Exact(CLAIM_ROUTE), handle_claim, route_types.SIGNED_IN),
)
