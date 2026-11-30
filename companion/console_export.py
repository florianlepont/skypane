# SPDX-License-Identifier: AGPL-3.0-only
"""Administrator download of battery history.

`GET /fleet/export/battery-history` streams the hourly rows, then the raw
rows, then one `end` line of the selected frames as newline-delimited JSON
with no row cap (see `server/history_export.py` for the line format). The
selection is one frame (`frame=<id>`), one hardware type (`type=<key>`) or
the whole fleet (no parameter), optionally bounded by `since` (inclusive) and
`until` (exclusive) in `YYYY-MM-DDTHH:MM:SSZ` form. The live frame starts at
its recorded clean cut-off instant unless `since` is given.

Security invariants:
- One GET route, admin-only in the route table; a session grants it, there is
  no bearer-token twin (the token routes under `/api/export/` stay as they
  are).
- The parameters are an allow-list (`frame`, `type`, `since`, `until`, each
  at most once); `frame` and `type` are exclusive. Each value is checked
  against an anchored format or the hardware registry, and a frame is then
  looked up in fleet.db; the directory comes from the stored state path
  through `device_dirs.resolve_state_dir`, never from request text.
- Every refusal is decided before the 200 header; the body is written as it
  is read, never buffered whole.
- Each accepted read writes one audit row (scope only, never a reading)
  before the first byte of the body; when it cannot be written the answer is
  503 and nothing is sent.
"""
import re
import sqlite3
from urllib.parse import parse_qsl, urlsplit

from companion import audit, quiet_server, route_types
from server import device_dirs, fleet_db, hardware, history_export

BATTERY_HISTORY_EXPORT_ROUTE = "/fleet/export/battery-history"
ACTION_HISTORY_EXPORT = "device.history_export"

_ALLOWED_NAMES = frozenset({"frame", "type", "since", "until"})
_MAX_QUERY_FIELDS = 8
_INSTANT_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")
_PLAIN = "text/plain; charset=utf-8"
_NDJSON = "application/x-ndjson; charset=utf-8"

_BAD_REQUEST_BODY = (
    b"Use frame=<frame id> or type=<hardware type>, not both, and optionally\n"
    b"since= and until= as YYYY-MM-DDTHH:MM:SSZ, each at most once\n")
_UNKNOWN_FRAME_BODY = b"Unknown frame\n"
_UNAVAILABLE_BODY = b"History unavailable\n"
_STORAGE_ERRORS = (sqlite3.Error, OSError, fleet_db.FleetDbError)


def _send_plain(h, code, body):
    h.send_response(code)
    h.send_header("Content-Type", _PLAIN)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h._send_hardening_headers()
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _instant(text):
    """The aware UTC instant of a strict `YYYY-MM-DDTHH:MM:SSZ` text, or None."""
    if _INSTANT_RE.fullmatch(text) is None:
        return None
    return fleet_db.parse_clean_since(text)


def _parse_values(query):
    """The `name -> text` map of an allow-listed query with no repeated name,
    or None."""
    try:
        pairs = parse_qsl(query, keep_blank_values=True, max_num_fields=_MAX_QUERY_FIELDS)
    except ValueError:
        return None
    values = dict(pairs)
    if len(values) != len(pairs) or not set(values) <= _ALLOWED_NAMES:
        return None
    return values


def _check_scope(values):
    """Whether `frame` and `type` are each well-formed and not both given."""
    if "frame" in values and "type" in values:
        return False
    if "frame" in values and device_dirs.DEVICE_ID_RE.match(values["frame"]) is None:
        return False
    return "type" not in values or values["type"] in hardware.REGISTRY


def parse_selection(query):
    """The `history_export.Selection` for a raw query string, or None when it
    is malformed: an unknown or repeated name, `frame` with `type`, a frame
    id or hardware type of the wrong form, an instant that is not
    `YYYY-MM-DDTHH:MM:SSZ`, or `until` not after `since`."""
    values = _parse_values(query)
    if values is None or not _check_scope(values):
        return None
    instants = {}
    for name in ("since", "until"):
        if name in values:
            instants[name] = _instant(values[name])
            if instants[name] is None:
                return None
    since, until = instants.get("since"), instants.get("until")
    if since is not None and until is not None and until <= since:
        return None
    return history_export.Selection(
        values.get("frame"), values.get("type"), since, until)


def _scope_name(selection):
    return selection.frame_id or selection.hardware_type or "fleet"


def _send_stream_headers(h, selection):
    h.send_response(200)
    h.send_header("Content-Type", _NDJSON)
    h.send_header(
        "Content-Disposition",
        'attachment; filename="battery-history-%s.ndjson"' % _scope_name(selection))
    h.send_header("Cache-Control", "no-store")
    h.send_header("Connection", "close")
    h._send_hardening_headers()
    h.end_headers()


def _clean_cut_off(state_dir):
    """The live frame's recorded cut-off instant, or None."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except fleet_db.FleetDbAbsent:
        return None
    try:
        return fleet_db.live_battery_clean_since(conn)
    finally:
        conn.close()


def _instant_text(moment):
    return None if moment is None else fleet_db.format_clean_since(moment)


def _record_read(h, selection):
    """Write the audit row of one accepted read-out; raises on failure."""
    target_type, target_id = ("device", selection.frame_id) if selection.frame_id \
        else ("fleet", None)
    detail = {
        "frame": selection.frame_id, "type": selection.hardware_type,
        "since": _instant_text(selection.since),
        "until": _instant_text(selection.until)}
    conn = fleet_db.connect(h.args.state_dir, create=False)
    try:
        with fleet_db.transaction(conn):
            fleet_db.audit_append(
                conn, audit.actor_for(h), ACTION_HISTORY_EXPORT,
                target_type, target_id, "ok", detail)
    finally:
        conn.close()


def _chosen_frames(h, selection):
    """The frames to stream: None for an unknown frame, raises on storage errors."""
    frames = history_export.select_frames(
        history_export.list_export_frames(h.args.state_dir), selection)
    if selection.frame_id is not None and not frames:
        return None
    return frames


def _write_stream(h, frames, selection, clean_since):
    try:
        for chunk in history_export.stream_lines(
                frames, selection=selection, clean_since=clean_since):
            h.wfile.write(chunk)
    except quiet_server.CLIENT_ABORTS:
        return
    except _STORAGE_ERRORS:
        # Headers are gone: end the connection without the `end` line, which
        # tells the reader the download is incomplete.
        return


def handle_battery_history_get(h, m):
    selection = parse_selection(urlsplit(h.path).query)
    if selection is None:
        return _send_plain(h, 400, _BAD_REQUEST_BODY)
    try:
        frames = _chosen_frames(h, selection)
        clean_since = _clean_cut_off(h.args.state_dir)
        if frames is not None and h.command != "HEAD":
            _record_read(h, selection)
    except _STORAGE_ERRORS:
        return _send_plain(h, 503, _UNAVAILABLE_BODY)
    if frames is None:
        return _send_plain(h, 404, _UNKNOWN_FRAME_BODY)
    # The length is unknown up front, so the connection ends with the body.
    h.close_connection = True
    _send_stream_headers(h, selection)
    if h.command != "HEAD":
        _write_stream(h, frames, selection, clean_since)
    return None


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(BATTERY_HISTORY_EXPORT_ROUTE),
        handle_battery_history_get, route_types.ADMIN_ONLY),
)
