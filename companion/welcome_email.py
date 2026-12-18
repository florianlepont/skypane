# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's email step: GET and POST /welcome/address, then the code
page GET and POST /welcome/code and POST /welcome/code/resend, reached with
the welcome cookie a frame's link left.

Security invariants:
- Every route answers the refused-link page unless the welcome cookie still
  holds the token of a pending frame; the token is never read from the form.
- The address is looked up among active local users only, and nothing is
  created. An account that has signed in before goes to the normal sign-in
  with the address as a hint and the claim route as the next page.
- Every other address (unknown, disabled, an administrator, or an invited
  account that has never signed in) gets the same answer: the code page.
  Only an active, never-signed-in account that is not an administrator has
  a one-time code mailed to it (Auth0 Passwordless). For any other address
  no code exists, so every typed code is wrong; the page cannot tell the
  cases apart.
- The password link (a short-lived Auth0 password-change ticket) is issued
  only after the person typed the code mailed to that address, so only
  someone who reads mail there can choose the account's password. An
  administrator never gets one here. Auth0's "Back to" button then opens
  GET /welcome/signin (the application's login address at Auth0), which
  starts the same sign-in while the welcome cookie lasts and is the plain
  sign-in page otherwise. The link goes to the browser once, in the hop
  page, never into a log or an audit row.
- The passwordless identity that checking the code creates at Auth0 is
  deleted right away (best effort; a failure is audited, never shown).
- The pending code lives in this process only (`companion/welcome_code.py`),
  keyed by a hash of the welcome token: ten minutes, five wrong codes, one
  new code per 30 seconds.
- Unknown addresses and spent codes are throttled per frame token and per
  address; a locked caller gets the "too many tries" message whatever the
  address.
- The address and the code go into no log, audit row or address of this
  site except the sign-in start's `login_hint` (deleted by the companion
  Caddy log filter, like the identity provider's address in the redirect).
"""
import hashlib
import os
import re
import sqlite3
from urllib.parse import urlencode

from companion import audit, auth0_management, login_page, oidc, prefs, route_types
from companion import throttle, welcome, welcome_code
from companion.pages import account_password_page, welcome_code_page as code_page
from companion.pages import welcome_email_page as page, welcome_page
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
CODE_CLIENT_ID_ENV = "SKYPANE_AUTH0_CODE_CLIENT_ID"
CODE_CLIENT_SECRET_ENV = "SKYPANE_AUTH0_CODE_CLIENT_SECRET"
ACTION_CODE_IDENTITY = "user.code_identity_removed"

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


def _sign_in_link(address):
    return "%s?%s" % (SIGN_IN_ROUTE, urlencode({"next": CLAIM_ROUTE, "login_hint": address}))


def _app_client(h):
    """The application that mails and checks the codes, or None without
    Auth0. A dedicated Auth0 application named by CODE_CLIENT_ID_ENV and
    CODE_CLIENT_SECRET_ENV is used when both are set, so the e-mail code
    connection need not be enabled on the sign-in application (where Auth0
    would also offer it on the login page); otherwise the sign-in
    application's own credentials."""
    try:
        cfg = h._auth0_config()
    except oidc.Auth0ConfigError:
        return None
    if cfg is None:
        return None
    client_id = os.environ.get(CODE_CLIENT_ID_ENV, "").strip()
    secret = os.environ.get(CODE_CLIENT_SECRET_ENV, "").strip()
    if client_id and secret:
        return auth0_management.AppClient(cfg.base_url, client_id, secret)
    return auth0_management.AppClient(cfg.base_url, cfg.client_id, cfg.client_secret)


def _send_code(h, address):
    client = _app_client(h)
    if client is not None:
        auth0_management.send_email_code(client, address)


def _may_get_code(row):
    """Whether a code may be mailed for `row`: an active account that has
    never signed in and is not an administrator."""
    return row is not None and not row["sub"] and row["role"] != "admin"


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
    if row is not None and row["sub"]:
        return _hop(h, _sign_in_link(address), login_page.CONTINUE_TARGET_SIGN_IN)
    if row is None:
        TOKEN_THROTTLE.record_failure(keys[0])
        ADDRESS_THROTTLE.record_failure(keys[1])
    eligible = _may_get_code(row)
    welcome_code.STORE.begin(token, address, eligible)
    if eligible:
        _send_code(h, address)
    return h.redirect(code_page.CODE_ROUTE)


def handle_code_get(h, m):
    token = _start(h)
    if token is None:
        return welcome.refused(h)
    record = welcome_code.STORE.get(token)
    if record is None:
        return h.redirect(page.EMAIL_ROUTE)
    return h.send_html(200, code_page.render(h._resolved_ui_theme(), record.address))


def _check_code(h, record, code):
    """The Auth0 answer for `code`, or None when no code can match (none
    was mailed to this address, or the typed one is not six digits)."""
    client = _app_client(h) if record.eligible and code else None
    if client is None:
        return None
    return auth0_management.verify_email_code(client, record.address, code)


def _forget_code_identity(h, row, sub):
    result = auth0_management.delete_code_identity(os.environ, sub)
    try:
        audit.record_standalone(
            h, ACTION_CODE_IDENTITY, "user", str(row["id"]),
            "ok" if result.ok else "failed", None if result.ok else {"reason": result.reason})
    except _STORE_ERRORS:
        pass


def _wrong_code(h, token, record, status, error):
    """Count a wrong code: the page again with `error`, or back to the
    email page (throttled) once the record's last try is spent."""
    if welcome_code.STORE.wrong_code(token):
        return h.send_html(status, code_page.render(h._resolved_ui_theme(), record.address, error))
    TOKEN_THROTTLE.record_failure(_key(token))
    ADDRESS_THROTTLE.record_failure(_key(record.address))
    return h.redirect(page.EMAIL_ROUTE)


def handle_code_post(h, m):
    token = _start(h)
    if token is None:
        return welcome.refused(h)
    record = welcome_code.STORE.get(token)
    if record is None or ADDRESS_THROTTLE.locked_for(_key(record.address)):
        welcome_code.STORE.drop(token)
        return h.redirect(page.EMAIL_ROUTE)
    code = welcome_code.clean_code(h.read_form().get(code_page.CODE_FIELD, ""))
    check = _check_code(h, record, code)
    if check is not None and not check.ok and \
            check.reason != auth0_management.REASON_WRONG_CODE:
        return h.send_html(503, code_page.render(
            h._resolved_ui_theme(), record.address, page.UNAVAILABLE))
    if check is None or not check.ok:
        return _wrong_code(h, token, record, 400, code_page.WRONG)
    welcome_code.STORE.drop(token)
    try:
        row = _invited(h, record.address)
    except _STORE_ERRORS:
        row = None
    if row is not None:
        _forget_code_identity(h, row, check.sub)
    link = _first_password_link(h, row, record.address) if _may_get_code(row) else None
    if link:
        return _hop(h, link, account_password_page.CONTINUE_TO)
    return _hop(h, _sign_in_link(record.address), login_page.CONTINUE_TARGET_SIGN_IN)


def handle_code_resend(h, m):
    token = _start(h)
    if token is None:
        return welcome.refused(h)
    record = welcome_code.STORE.claim_resend(token)
    if record is not None and record.eligible:
        _send_code(h, record.address)
    return h.redirect(code_page.CODE_ROUTE)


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
        "GET", route_types.Exact(code_page.CODE_ROUTE), handle_code_get, route_types.PUBLIC),
    route_types.Route(
        "POST", route_types.Exact(code_page.CODE_ROUTE), handle_code_post, route_types.PUBLIC),
    route_types.Route(
        "POST", route_types.Exact(code_page.RESEND_ROUTE), handle_code_resend,
        route_types.PUBLIC),
    route_types.Route(
        "GET", route_types.Exact(RETURN_ROUTE), handle_return, route_types.PUBLIC),
    route_types.Route(
        "GET", route_types.Exact(CLAIM_ROUTE), handle_claim, route_types.SIGNED_IN),
)
