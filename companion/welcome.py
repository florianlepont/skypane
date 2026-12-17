# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started entry from a frame: GET /c/<pairing code>, the QR
code and written-out address of the screen a frame prepared for the wizard
shows once it has joined Wi-Fi (GET /welcome?c=<code> is the same), or GET
/welcome?t=<claim token>, the Continue link of frames whose own page led
straight to the wizard.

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
- A code follows the same rules (query key `c`, or the path /c/<code>,
  which the companion's request log writes as /c/- and the Caddy log
  filter blanks too). It opens only a frame prepared for the wizard, is
  checked against the salted hash its screen stored, and expires with that
  screen.
"""
import hashlib
import re
import sqlite3
from urllib.parse import parse_qs

from companion import auth, prefs, route_types, throttle
from companion.pages import welcome_email_page, welcome_page
from server import fleet_db, fleet_ops
from server.pairing import code as pairing_code

WELCOME_ROUTE = "/welcome"
TOKEN_QUERY = "t"
CODE_QUERY = "c"
COOKIE_NAME = "sp_welcome"
COOKIE_MAX_AGE_S = 3600
# The short form of the code's address, written out on the frame's screen.
SHORT_PREFIX = "/c/"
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


def _query_value(query, key):
    values = parse_qs(query or "", keep_blank_values=True).get(key, [])
    return values[0] if len(values) == 1 else ""


def is_resume_code(value):
    """True when a kept welcome value is a resume code rather than a token."""
    return _TOKEN_RE.fullmatch(value) is None


def _token_opens(h, token):
    """True when the token opens a pending frame. Always hashes and looks up
    once, whatever the token looks like."""
    well_formed = _TOKEN_RE.fullmatch(token) is not None
    digest = token_sha256(token if well_formed else "-")
    try:
        conn = fleet_db.connect(h.args.state_dir)
    except _STORE_ERRORS:
        return False
    try:
        found = fleet_db.pending_id_for_claim(conn, digest)
    except _STORE_ERRORS:
        found = None
    finally:
        conn.close()
    return well_formed and found is not None


def _code_opens(h, code):
    """True when the code is the live code of a frame prepared for the
    wizard. The same salted comparison as the pairing code, read only."""
    try:
        conn = fleet_db.connect(h.args.state_dir)
    except _STORE_ERRORS:
        return False
    try:
        return fleet_ops.resume_code_opens(conn, code)
    except _STORE_ERRORS:
        return False
    finally:
        conn.close()


def _opens(h, value):
    if not is_resume_code(value):
        return _token_opens(h, value)
    return _code_opens(h, value)


def cookie_token(h):
    """The token or resume code kept by the welcome cookie when it still
    opens a pending frame, else None."""
    value = auth.parse_cookies(h.headers.get("Cookie")).get(COOKIE_NAME) or ""
    return value if _opens(h, value) else None


def clear_cookie_header():
    """The Set-Cookie value that ends the welcome cookie."""
    return "%s=; HttpOnly%s; SameSite=Lax; Path=/; Max-Age=0" % (
        COOKIE_NAME, auth.secure_cookie_flag())


def loggable_path(path):
    """`path` as the request log may write it: a short code address as
    /c/-, every other path unchanged."""
    return SHORT_PREFIX + "-" if path.startswith(SHORT_PREFIX) else path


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


def _admit(h, value, counted):
    """Keep a token or code that opens a pending frame in the welcome
    cookie and go on to the email page; refuse anything else. `counted`
    is False for a bare /welcome, where a refused claim lands."""
    prefs.set_request_prefs(lang=h._lang_from_request())
    prefs.set_request_csrf("")
    # Per request (the handler object serves one request): the token's
    # address never leaves as a Referer.
    h.referrer_policy = "no-referrer"
    key = _caller_key(h)
    locked = bool(CALLER_THROTTLE.locked_for(key) or GLOBAL_THROTTLE.locked_for(_GLOBAL_KEY))
    if locked or not _opens(h, value):
        return _refuse(h, key, locked or not counted)
    CALLER_THROTTLE.record_success(key)
    return h.redirect(NEXT_ROUTE, set_cookie=[cookie_header(value)])


def _code_value(raw):
    code = pairing_code.normalise_code(raw)
    # A malformed code still costs one lookup, with an impossible value.
    return code if code is not None else "-"


def handle_get(h, m):
    value = _query_value(m.query, TOKEN_QUERY) or _code_value(_query_value(m.query, CODE_QUERY))
    return _admit(h, value, bool(m.query))


def handle_short(h, m):
    """GET /c/<code>: the code's short address, as GET /welcome?c=<code>."""
    return _admit(h, _code_value(m.captured), True)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(WELCOME_ROUTE), handle_get, route_types.PUBLIC),
    route_types.Route(
        "GET", route_types.PrefixSuffix(SHORT_PREFIX, ""), handle_short, route_types.PUBLIC),
)
