# SPDX-License-Identifier: AGPL-3.0-only
"""Save the signed-in person's first and last name from the Account page's
"Your name" dialog.

Security invariants:
- The route needs a signed-in person and the anti-forgery token; it only ever
  writes the caller's own account row (the user id comes from the session,
  never from the form).
- Each name is trimmed, at most 60 characters, without control characters;
  an empty field clears that name. A refused value stores nothing.
- The audit row names the action only: the names themselves are personal
  data and stay out of the audit log, as they stay out of the address of a
  refused save.
"""
import sqlite3

from companion import audit, prefs, route_types
from companion.pages import account_name_page as page
from server import fleet_db

ACTION_NAMES = "user.names"
_STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)


def store_names(h, user_id, first, last):
    """Store the names of `user_id` and audit it in one transaction; True when
    stored, ValueError for a refused name."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        with fleet_db.transaction(conn):
            if not fleet_db.set_user_names(conn, user_id, first, last):
                return False
            audit.record_in(h, conn, ACTION_NAMES, "user", str(user_id), "ok")
    finally:
        conn.close()
    return True


def _back(h, error=None):
    if error is None:
        return h.redirect(page.ACCOUNT_ROUTE)
    return h.redirect("%s?%s=%s" % (page.ACCOUNT_ROUTE, page.REOPEN_ERROR, error))


def handle_post(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = h._principal()
    if principal.user_id is None:
        return _back(h, page.ERROR_FAILED)
    form = h.read_form()
    first, last = form.get(page.FIRST_FIELD, ""), form.get(page.LAST_FIELD, "")
    if not isinstance(first, str) or not isinstance(last, str):
        return _back(h, page.ERROR_INVALID)
    try:
        stored = store_names(h, principal.user_id, first, last)
    except ValueError:
        return _back(h, page.ERROR_INVALID)
    except _STORE_ERRORS:
        stored = False
    return _back(h, None if stored else page.ERROR_FAILED)


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(page.NAME_ROUTE), handle_post,
        route_types.SIGNED_IN, csrf=True),
)
