# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started entry from a frame: GET /welcome?t=<claim token>, the
link behind the Continue button of the page the frame serves once it has
joined Wi-Fi.

Security invariants:
- The token travels in the query (key `t`), which the companion's request log
  strips and the companion site's Caddy log filter deletes; every answer
  carries Referrer-Policy: no-referrer, and a valid token is answered with a
  redirect, so no page is ever shown at the token's address.
- Only the token's SHA-256 is compared with the store, and only against
  frames still pending (unclaimed). The token itself is never stored, logged,
  audited or put in a link or a page.
- Every refusal (empty, malformed, unknown or already claimed token, or too
  many refusals from one address or overall) gets the same status and the
  same page, after the same work (one hash, one lookup).
- Refusals are throttled per caller address and overall, like the pairing
  code; a locked caller is refused without a lookup's answer mattering.
- A valid token is kept in a short-lived HttpOnly, SameSite=Lax cookie for
  the sign-in that claims the frame; it is the cookie's only content.
"""
import hashlib
import re
import sqlite3
from urllib.parse import parse_qs

from companion import auth, prefs, route_types, throttle
from companion.pages import welcome_email_page, welcome_page
from server import fleet_db

WELCOME_ROUTE = "/welcome"
TOKEN_QUERY = "t"
COOKIE_NAME = "sp_welcome"
COOKIE_MAX_AGE_S = 3600
# Where a valid token goes next: the wizard's email page.
NEXT_ROUTE = welcome_email_page.EMAIL_ROUTE
REFUSED_STATUS = 404

_TOKEN_RE = re.compile(r"[A-Z2-7]{26}")
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)

CALLER_LIMIT = 10
CALLER_LOCKOUT_S = 300
GLOBAL_LIMIT = 50
GLOBAL_LOCKOUT_S = 900
_GLOBAL_KEY = "welcome-token"
CALLER_THROTTLE = throttle.LockoutThrottle(limit=CALLER_LIMIT, lockout_s=CALLER_LOCKOUT_S)
GLOBAL_THROTTLE = throttle.LockoutThrottle(limit=GLOBAL_LIMIT, lockout_s=GLOBAL_LOCKOUT_S)


def token_sha256(token):
    """The hex SHA-256 of the token text, as the preparation page sent it."""
    return hashlib.sha256(token.encode("ascii", "replace")).hexdigest()


def _caller_key(h):
    return auth.client_ip(h.client_address[0], h.headers.get("X-Forwarded-For"))


def _token_of(query):
    values = parse_qs(query or "", keep_blank_values=True).get(TOKEN_QUERY, [])
    return values[0] if len(values) == 1 else ""


def _pending_id(h, token):
    """The pending frame the token opens, or None. Always hashes and looks up
    once, whatever the token looks like."""
    well_formed = _TOKEN_RE.fullmatch(token) is not None
    digest = token_sha256(token if well_formed else "-")
    try:
        conn = fleet_db.connect(h.args.state_dir)
    except _STORE_ERRORS:
        return None
    try:
        found = fleet_db.pending_id_for_claim(conn, digest)
    except _STORE_ERRORS:
        found = None
    finally:
        conn.close()
    return found if well_formed else None


def cookie_token(h):
    """The token kept by the welcome cookie when it still opens a pending
    frame, else None."""
    token = auth.parse_cookies(h.headers.get("Cookie")).get(COOKIE_NAME) or ""
    return token if _pending_id(h, token) is not None else None


def clear_cookie_header():
    """The Set-Cookie value that ends the welcome cookie."""
    return "%s=; HttpOnly%s; SameSite=Lax; Path=/; Max-Age=0" % (
        COOKIE_NAME, auth.secure_cookie_flag())


def cookie_header(token):
    """The Set-Cookie value that keeps a valid token for the sign-in."""
    return "%s=%s; HttpOnly%s; SameSite=Lax; Path=/; Max-Age=%d" % (
        COOKIE_NAME, token, auth.secure_cookie_flag(), COOKIE_MAX_AGE_S)


def _refuse(h, key, uncounted):
    if not uncounted:
        CALLER_THROTTLE.record_failure(key)
        GLOBAL_THROTTLE.record_failure(_GLOBAL_KEY)
    return refused(h)


def refused(h):
    """The refused-link page, as every refusal answers it."""
    return h.send_html(REFUSED_STATUS, welcome_page.refused_page(h._resolved_ui_theme()))


def handle_get(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    prefs.set_request_csrf("")
    # Per request (the handler object serves one request): the token's
    # address never leaves as a Referer.
    h.referrer_policy = "no-referrer"
    key = _caller_key(h)
    locked = bool(CALLER_THROTTLE.locked_for(key) or GLOBAL_THROTTLE.locked_for(_GLOBAL_KEY))
    token = _token_of(m.query)
    pending = _pending_id(h, token)
    if locked or pending is None:
        # A bare /welcome (no token at all) is where a refused claim lands:
        # it shows the page without counting as a guess.
        return _refuse(h, key, locked or not m.query)
    CALLER_THROTTLE.record_success(key)
    return h.redirect(NEXT_ROUTE, set_cookie=cookie_header(token))


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(WELCOME_ROUTE), handle_get, route_types.PUBLIC),
)
