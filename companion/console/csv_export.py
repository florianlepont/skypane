# SPDX-License-Identifier: AGPL-3.0-only
"""Administrator CSV downloads: the health per frame per day and the tester
feedback.

`GET /fleet/export/health.csv` gives one row per frame per Paris day (see
`companion/health_csv.py`); `GET /console/export/feedback.csv` gives every
message still kept, whatever the list's frame filter. Both are UTF-8 without
a byte-order mark, comma-separated, CRLF line ends, ISO dates, numbers
unformatted, column names in English in every language.

Security invariants:
- Both routes are admin-only in the route table; a session grants them.
- Neither takes a parameter: any query string is refused with 400 before
  anything is read.
- The whole body is built in memory first (bounded: at most 90 days per
  frame, and the feedback store's daily cap and 12-month retention), then
  one audit row is written (scope and row count only, never a value), then
  the headers and the body. When the audit row cannot be written the answer
  is a plain 503 and no CSV byte is sent. A HEAD is answered with the same
  headers and writes no audit row.
- Every text cell that starts with = + - @ a tab or a carriage return is
  prefixed with an apostrophe, so a spreadsheet never reads it as a
  formula; numbers stay numeric.
"""
import csv
import datetime
import io
import sqlite3
import time
from urllib.parse import urlsplit

from companion import audit, health_csv, route_types
from companion.pages import fleet_frames_list, retours_page
from server import feedback, fleet_db

HEALTH_CSV_ROUTE = fleet_frames_list.HEALTH_CSV_ROUTE
FEEDBACK_CSV_ROUTE = retours_page.FEEDBACK_CSV_ROUTE
ACTION_HEALTH_EXPORT = "device.health_export"
ACTION_FEEDBACK_EXPORT = "device.feedback_export"

FEEDBACK_HEADER = (
    "id", "sent_at", "frame_id", "frame_name", "sender_first_name",
    "sender_last_name", "sender_email", "state", "message", "battery_percent",
    "last_checkin_at", "firmware_version", "recent_problems",
)

_CSV = "text/csv; charset=utf-8"
_PLAIN = "text/plain; charset=utf-8"
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
_BAD_REQUEST_BODY = b"This download takes no parameter\n"
_UNAVAILABLE_BODY = b"Download unavailable\n"
_STORAGE_ERRORS = (sqlite3.Error, OSError, fleet_db.FleetDbError)


def csv_text(value: object) -> object:
    """`value` safe for a spreadsheet cell: a text starting with a formula
    character gets a leading apostrophe; anything else is unchanged."""
    if isinstance(value, str) and value.startswith(_FORMULA_STARTS):
        return "'" + value
    return value


def _cell(value):
    return "" if value is None else csv_text(value)


def render(header, rows) -> bytes:
    """The CSV bytes of `header` then `rows`, CRLF line ends, no BOM."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_cell(value) for value in row])
    return buffer.getvalue().encode("utf-8")


def _iso(epoch):
    if epoch is None:
        return None
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat()


def recent_problems(state):
    """"crashes=N;failed_wakes=M;update_failed=0|1" from a parsed frame
    state; an unknown count is left empty."""
    def count(value):
        return "" if value is None else str(value)
    return "crashes=%s;failed_wakes=%s;update_failed=%d" % (
        count(state["crashes_24h"]), count(state["failed_wakes_24h"]),
        1 if state["update_failed"] else 0)


def feedback_row(row):
    """The CSV row of one `feedback.FeedbackRow`; the frame state goes
    through the same closed key list as the Console message page."""
    state = retours_page.parse_state(row.state_json)
    return (
        row.id, _iso(row.created_at), row.device_id, row.frame_name,
        row.first_name, row.last_name, row.email, row.status, row.message,
        state["battery_percent"], _iso(state["last_checkin_at"]),
        state["firmware_version"], recent_problems(state),
    )


def feedback_rows(state_dir, now):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return [feedback_row(row) for row in feedback.all_kept(conn, now)]
    finally:
        conn.close()


def _send_plain(h, code, body):
    h.send_response(code)
    h.send_header("Content-Type", _PLAIN)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h._send_hardening_headers()
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _record(h, action, scope, count):
    """Write the audit row of one download; raises on failure."""
    conn = fleet_db.connect(h.args.state_dir, create=False)
    try:
        with fleet_db.transaction(conn):
            fleet_db.audit_append(
                conn, audit.actor_for(h), action, "fleet", None, "ok",
                {"scope": scope, "rows": count})
    finally:
        conn.close()


def _send_csv(h, filename, body):
    h.send_response(200)
    h.send_header("Content-Type", _CSV)
    h.send_header("Content-Disposition", 'attachment; filename="%s"' % filename)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h._send_hardening_headers()
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _download(h, action, scope, prefix, header, read_rows):
    """Refuse a query, build the body, audit a GET, then send the file."""
    if urlsplit(h.path).query:
        return _send_plain(h, 400, _BAD_REQUEST_BODY)
    now = time.time()
    try:
        rows = read_rows(now)
        if h.command != "HEAD":
            _record(h, action, scope, len(rows))
    except _STORAGE_ERRORS:
        return _send_plain(h, 503, _UNAVAILABLE_BODY)
    day = datetime.datetime.fromtimestamp(now, health_csv.PARIS).date().isoformat()
    return _send_csv(h, "%s-%s.csv" % (prefix, day), render(header, rows))


def handle_health_get(h, m):
    def read(now):
        moment = datetime.datetime.fromtimestamp(now, datetime.timezone.utc)
        return health_csv.health_rows(h.args.state_dir, moment)
    return _download(
        h, ACTION_HEALTH_EXPORT, "health", "skypane-health", health_csv.HEADER, read)


def handle_feedback_get(h, m):
    def read(now):
        return feedback_rows(h.args.state_dir, int(now))
    return _download(
        h, ACTION_FEEDBACK_EXPORT, "feedback", "skypane-feedback", FEEDBACK_HEADER, read)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(HEALTH_CSV_ROUTE), handle_health_get,
        route_types.ADMIN_ONLY),
    route_types.Route(
        "GET", route_types.Exact(FEEDBACK_CSV_ROUTE), handle_feedback_get,
        route_types.ADMIN_ONLY),
)
