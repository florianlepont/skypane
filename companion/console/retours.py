# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for tester feedback: the list, one message, and the
Done, Unread and Reopen state changes.

Security invariants:
- Every route is administrator-only; a plain user gets the unknown-path 404.
- The state changes are CSRF POSTs. Opening a message marks it Read on a GET
  only (a HEAD changes nothing); that is idempotent and harmless.
- The id in the path is digits only, the `frame` query must match the
  device id shape and the page number is clamped to the last page; every
  value reaches SQL as a bound parameter.
"""
import sqlite3
import time
from urllib.parse import parse_qs, urlsplit

from companion import route_types
from companion.console import flash as console_flash
from companion.pages import retours_page as page
from server import device_dirs, feedback, fleet_db

FEEDBACK_ROUTE = page.FEEDBACK_ROUTE
DETAIL_PREFIX = page.DETAIL_PREFIX
DONE_SUFFIX = page.DONE_SUFFIX
UNREAD_SUFFIX = page.UNREAD_SUFFIX
REOPEN_SUFFIX = page.REOPEN_SUFFIX
FLASH_DONE = "feedback_done"
FEEDBACK_LABEL = page.TITLE
UNREAD_HIDDEN = page.UNREAD_HIDDEN

_STORAGE_ERRORS = (sqlite3.Error, OSError, fleet_db.FleetDbError)
_MAX_ID_DIGITS = 12
_MAX_PAGE_DIGITS = 9

console_flash.register_flash(FLASH_DONE, "success", page.DONE_TOAST)


def _now():
    return int(time.time())


def unread_count(state_dir):
    """How many kept messages are unread; 0 when the store cannot be read
    (a missing or older fleet.db included). Never creates or migrates it."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except _STORAGE_ERRORS:
        return 0
    try:
        return feedback.count_unread(conn, _now())
    except _STORAGE_ERRORS:
        return 0
    finally:
        conn.close()


def _query_value(h, name):
    values = parse_qs(urlsplit(h.path).query).get(name)
    return values[0] if values else ""


def _frame_filter(raw):
    return raw if raw and device_dirs.DEVICE_ID_RE.fullmatch(raw) else None


def _page_number(raw):
    text = raw.strip()
    if not (text.isascii() and text.isdigit()) or len(text) > _MAX_PAGE_DIGITS:
        return 1
    return max(1, int(text))


def _feedback_id(captured):
    """The id in the path, or None unless it is a plain positive number."""
    if not (captured.isascii() and captured.isdigit()) or len(captured) > _MAX_ID_DIGITS:
        return None
    value = int(captured)
    return value if value > 0 else None


def _read_list(conn, frame, requested_page, now, current_id=None):
    frames = tuple(feedback.frames_with_feedback(conn, now))
    total = feedback.list_page(conn, now, frame, 1, 1)[1]
    last_page = max(1, -(-total // page.PAGE_SIZE))
    number = min(requested_page, last_page)
    rows, total = feedback.list_page(conn, now, frame, number, page.PAGE_SIZE)
    return page.ListView(
        rows=tuple(rows), total=total, page=number, frame=frame, frames=frames, now=now,
        current_id=current_id)


def build_list_view(state_dir, frame, requested_page, now):
    """The `ListView` for a frame filter and a page; a page past the end falls
    back to the last page, a storage failure gives a view marked failed."""
    try:
        conn = fleet_db.connect(state_dir)
    except _STORAGE_ERRORS:
        return _failed_view(frame, now)
    try:
        return _read_list(conn, frame, requested_page, now)
    except _STORAGE_ERRORS:
        return _failed_view(frame, now)
    finally:
        conn.close()


def _failed_view(frame, now):
    return page.ListView(rows=(), total=0, page=1, frame=frame, frames=(), now=now, failed=True)


def handle_list(h, m):
    frame = _frame_filter(_query_value(h, page.FRAME_QUERY))
    number = _page_number(_query_value(h, page.PAGE_QUERY))
    return h._console_page(
        FEEDBACK_ROUTE, page.TITLE,
        lambda: page.render_list(build_list_view(h.args.state_dir, frame, number, _now())),
        action_html=page.list_actions_html)


def _unavailable(h):
    """The list page saying the feedback cannot be read right now (503)."""
    return h._console_page(
        FEEDBACK_ROUTE, page.TITLE,
        lambda: page.render_list(_failed_view(None, _now())), status=503)


def _load_detail(h, feedback_id, now):
    """The `DetailView`, or None for an unknown or expired id. A GET opens
    the message (Unread becomes Read) before it is read back."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        if h.command == "GET":
            feedback.mark_opened(conn, feedback_id, now)
        row = feedback.get(conn, feedback_id, now)
        if row is None:
            return None
        exists = fleet_db.get_device(conn, row.device_id) is not None
        listing = _read_list(conn, None, 1, now, current_id=feedback_id)
    finally:
        conn.close()
    return page.DetailView(row=row, frame_exists=exists, listing=listing, now=now)


def handle_detail(h, m):
    feedback_id = _feedback_id(m.captured)
    if feedback_id is None:
        return h.send_html(404, h._not_found_page())
    now = _now()
    try:
        view = _load_detail(h, feedback_id, now)
    except _STORAGE_ERRORS:
        return _unavailable(h)
    if view is None:
        return h.send_html(404, h._not_found_page())
    return h._console_page(
        FEEDBACK_ROUTE, page.TITLE, lambda: page.render_detail(view), omit_title=True)


def _change(h, m, move, flash_key=None, to_list=False):
    """Apply `move` (a `feedback` status move) to the message in the path and
    go back to it, or to the list with `to_list`; an unknown id is the
    Console 404."""
    feedback_id = _feedback_id(m.captured)
    if feedback_id is None:
        return h.send_html(404, h._not_found_page())
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            found = move(conn, feedback_id, _now())
        finally:
            conn.close()
    except _STORAGE_ERRORS:
        return _unavailable(h)
    if not found:
        return h.send_html(404, h._not_found_page())
    cookie = console_flash.queue_flash(flash_key) if flash_key else None
    target = FEEDBACK_ROUTE if to_list else page.detail_path(feedback_id)
    return h.redirect(target, set_cookie=cookie)


def handle_done(h, m):
    return _change(h, m, feedback.set_done, FLASH_DONE)


def handle_unread(h, m):
    # Back to the list: opening the message again would mark it Read at once.
    return _change(h, m, feedback.mark_unread, to_list=True)


def handle_reopen(h, m):
    return _change(h, m, feedback.reopen)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(FEEDBACK_ROUTE), handle_list, route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.PrefixSuffix(DETAIL_PREFIX, DONE_SUFFIX),
        handle_done, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(DETAIL_PREFIX, UNREAD_SUFFIX),
        handle_unread, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(DETAIL_PREFIX, REOPEN_SUFFIX),
        handle_reopen, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "GET", route_types.PrefixSuffix(DETAIL_PREFIX, ""), handle_detail,
        route_types.ADMIN_ONLY),
)
