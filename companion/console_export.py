# SPDX-License-Identifier: AGPL-3.0-only
"""Administrator download of a frame's whole battery history.

`GET /fleet/export/battery-history?frame=<id>` streams the frame's hourly
rows, then its raw rows, then one `end` line, as newline-delimited JSON with
no row cap (see `server/history_export.py` for the line format).

Security invariants:
- One GET route, admin-only in the route table; a session grants it, there is
  no bearer-token twin (the token routes under `/api/export/` stay as they
  are).
- `frame` is the only parameter. It is checked against the strict frame id
  format, then looked up in fleet.db; the directory comes from the stored
  state path through `device_dirs.resolve_state_dir`, never from request
  text.
- Every refusal is decided before the 200 header; the body is written as it
  is read, never buffered whole.
"""
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from companion import quiet_server, route_types
from server import device_dirs, history_export

BATTERY_HISTORY_EXPORT_ROUTE = "/fleet/export/battery-history"

_FRAME_PARAMETER = "frame"
_MAX_QUERY_FIELDS = 8
_PLAIN = "text/plain; charset=utf-8"
_NDJSON = "application/x-ndjson; charset=utf-8"

_BAD_REQUEST_BODY = b"Use exactly one parameter, frame=<frame id>\n"
_UNKNOWN_FRAME_BODY = b"Unknown frame\n"
_UNAVAILABLE_BODY = b"History unavailable\n"


def _send_plain(h, code, body):
    h.send_response(code)
    h.send_header("Content-Type", _PLAIN)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h._send_hardening_headers()
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _requested_frame(h):
    """The frame id of the query, or None unless the query is exactly one
    well-formed `frame` parameter."""
    try:
        pairs = parse_qsl(
            urlsplit(h.path).query, keep_blank_values=True,
            max_num_fields=_MAX_QUERY_FIELDS)
    except ValueError:
        return None
    if len(pairs) != 1 or pairs[0][0] != _FRAME_PARAMETER:
        return None
    if device_dirs.DEVICE_ID_RE.match(pairs[0][1]) is None:
        return None
    return pairs[0][1]


def _send_stream_headers(h, frame_id):
    h.send_response(200)
    h.send_header("Content-Type", _NDJSON)
    h.send_header(
        "Content-Disposition",
        'attachment; filename="battery-history-%s.ndjson"' % frame_id)
    h.send_header("Cache-Control", "no-store")
    h.send_header("Connection", "close")
    h._send_hardening_headers()
    h.end_headers()


def handle_battery_history_get(h, m):
    frame_id = _requested_frame(h)
    if frame_id is None:
        return _send_plain(h, 400, _BAD_REQUEST_BODY)
    try:
        frame = history_export.resolve_frame(h.args.state_dir, frame_id)
    except (sqlite3.Error, OSError):
        return _send_plain(h, 503, _UNAVAILABLE_BODY)
    if frame is None:
        return _send_plain(h, 404, _UNKNOWN_FRAME_BODY)
    # The length is unknown up front, so the connection ends with the body.
    h.close_connection = True
    _send_stream_headers(h, frame_id)
    if h.command == "HEAD":
        return None
    try:
        for chunk in history_export.stream_lines([frame]):
            h.wfile.write(chunk)
    except quiet_server.CLIENT_ABORTS:
        return None
    except (sqlite3.Error, OSError):
        # Headers are gone: end the connection without the `end` line, which
        # tells the reader the download is incomplete.
        return None
    return None


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(BATTERY_HISTORY_EXPORT_ROUTE),
        handle_battery_history_get, route_types.ADMIN_ONLY),
)
