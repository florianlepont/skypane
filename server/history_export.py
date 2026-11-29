#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Read a frame's whole battery history, hourly rows then raw rows, as
newline-delimited JSON with no row cap.

`list_export_frames()` lists the frames fleet.db knows (registered ones and
retired ones whose data is kept) with their history directory, taken from
fleet.db and never from request text. `select_frames()` narrows them to one
frame or one hardware type. `stream_lines()` opens each `history.db`
read-only and yields the lines in chunks, bounded by a date range.

Invariants:
- One read transaction per frame: a nightly roll-up committing mid-stream
  cannot move a reading from the raw part to the hourly part (or back), so
  each reading is counted exactly once.
- A line carries readings, the frame id, the hardware type and the `clean`
  flag only; never a MAC, an owner, a frame name, a token or a secret.
- `clean` is true for every reading of a frame that is not the live frame.
  For the live frame it is true at or after the recorded cut-off instant,
  false before it and null while no instant is recorded.
"""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import sys
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any, NamedTuple

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import device_dirs, fleet_db, hardware, history_db, sqlite_migrations  # noqa: E402

DEFAULT_CHUNK_ROWS = 2000

_HOURLY_BASE = (
    "hour_start", "row_count", "battery_count", "battery_min_mv",
    "battery_max_mv", "battery_sum_mv", "battery_last_mv", "last_ts",
    "fw_version",
)
_HOURLY_COLUMNS = _HOURLY_BASE + tuple(
    name + suffix for name in history_db.HOURLY_WAKE_COLUMNS
    for suffix in ("_n", "_sum", "_max"))
_RAW_COLUMNS = history_db.DEVICE_HEALTH_COLUMNS


class ExportFrame(NamedTuple):
    frame_id: str
    hardware_type: str
    state_dir: str
    live: bool
    hardware_label: str = ""
    name: str = ""  # for the console list; never written to a line
    retired: bool = False


class Selection(NamedTuple):
    """Which frames and which instants to read; `None` means no restriction.
    `since` is inclusive and `until` exclusive."""
    frame_id: str | None = None
    hardware_type: str | None = None
    since: datetime | None = None
    until: datetime | None = None


class _Bounds(NamedTuple):
    since_text: str | None
    until_text: str | None
    clean_text: str | None


def _stored_frame(conn: sqlite3.Connection, frame_id: str) -> tuple[str, str] | None:
    """(state path, hardware type) of a registered frame, else of a retired
    one whose data is kept, else None."""
    row = fleet_db.get_device(conn, frame_id)
    if row is not None:
        return str(row["state_path"]), str(row["hardware_type"])
    retired = conn.execute(
        "SELECT previous_state_path, hardware_type FROM pending_devices "
        "WHERE previous_device_id = ? AND status = ? ORDER BY retired_at DESC LIMIT 1",
        (frame_id, fleet_db.PENDING_STATUS_RETIRED)).fetchone()
    if retired is None or retired["previous_state_path"] is None:
        return None
    return str(retired["previous_state_path"]), str(retired["hardware_type"])


def resolve_frame(root: str, frame_id: str) -> ExportFrame | None:
    """The frame `frame_id` (already format-checked) with its history
    directory, or None when fleet.db does not know it or its stored path is
    not the canonical one for it. A retired frame stays readable while its
    data is kept. Raises sqlite3.Error when fleet.db is unreadable."""
    try:
        conn = fleet_db.connect_readonly(root)
    except fleet_db.FleetDbAbsent:
        return None
    try:
        conn.row_factory = sqlite3.Row
        stored = _stored_frame(conn, frame_id)
    finally:
        conn.close()
    if stored is None:
        return None
    state_path, hardware_type = stored
    if state_path != device_dirs.LIVE_STATE_PATH and state_path != device_dirs.state_path_for(frame_id):
        return None
    try:
        directory = device_dirs.resolve_state_dir(root, state_path)
    except ValueError:
        return None
    return ExportFrame(frame_id, hardware_type, directory,
                       state_path == device_dirs.LIVE_STATE_PATH)


def _label_for(hardware_type: str) -> str:
    profile = hardware.REGISTRY.get(hardware_type)
    return hardware_type if profile is None else profile.label


def _export_frame(
    root: str, frame_id: str, state_path: str, hardware_type: str,
    name: str, retired: bool,
) -> ExportFrame | None:
    """The frame for one stored row, or None when its id or path is not the
    canonical one or the directory cannot be resolved."""
    if device_dirs.DEVICE_ID_RE.match(frame_id) is None:
        return None
    live = state_path == device_dirs.LIVE_STATE_PATH
    if not live and state_path != device_dirs.state_path_for(frame_id):
        return None
    try:
        directory = device_dirs.resolve_state_dir(root, state_path)
    except ValueError:
        return None
    return ExportFrame(
        frame_id, hardware_type, directory, live,
        _label_for(hardware_type), name, retired)


def _retired_rows(conn: sqlite3.Connection, registered: set[str]) -> list[sqlite3.Row]:
    """The newest retired row of each frame id whose data is kept and that
    is not registered again."""
    rows = conn.execute(
        "SELECT previous_device_id, previous_state_path, previous_name, "
        "hardware_type FROM pending_devices "
        "WHERE status = ? AND previous_device_id IS NOT NULL "
        "AND previous_state_path IS NOT NULL "
        "ORDER BY retired_at DESC, id DESC",
        (fleet_db.PENDING_STATUS_RETIRED,)).fetchall()
    newest: dict[str, sqlite3.Row] = {}
    for row in rows:
        frame_id = str(row["previous_device_id"])
        if frame_id not in registered and frame_id not in newest:
            newest[frame_id] = row
    return list(newest.values())


def list_export_frames(root: str) -> list[ExportFrame]:
    """Every registered frame and every retired frame whose data is kept,
    ordered by frame id. An absent fleet.db gives an empty list; a frame
    whose stored path fails the canonical-path rule is left out. Raises
    sqlite3.Error when fleet.db is unreadable."""
    try:
        conn = fleet_db.connect_readonly(root)
    except fleet_db.FleetDbAbsent:
        return []
    try:
        conn.row_factory = sqlite3.Row
        devices = fleet_db.list_devices(conn)
        registered = {str(row["id"]) for row in devices}
        retired = _retired_rows(conn, registered)
    finally:
        conn.close()
    frames = [
        _export_frame(root, str(row["id"]), str(row["state_path"]),
                      str(row["hardware_type"]), str(row["name"] or ""), False)
        for row in devices]
    frames += [
        _export_frame(root, str(row["previous_device_id"]),
                      str(row["previous_state_path"]), str(row["hardware_type"]),
                      str(row["previous_name"] or ""), True)
        for row in retired]
    return sorted((f for f in frames if f is not None), key=lambda f: f.frame_id)


def select_frames(frames: Sequence[ExportFrame], selection: Selection) -> list[ExportFrame]:
    """The frames matching the selection: one id, else one hardware type,
    else all, in the given order."""
    if selection.frame_id is not None:
        return [f for f in frames if f.frame_id == selection.frame_id]
    if selection.hardware_type is not None:
        return [f for f in frames if f.hardware_type == selection.hardware_type]
    return list(frames)


def _open_read_only(state_dir: str) -> sqlite3.Connection | None:
    path = os.path.abspath(history_db.history_db_path(state_dir))
    if not os.path.exists(path):
        return None
    conn = sqlite3.connect(
        pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0,
        isolation_level=None)
    sqlite_migrations.set_busy_timeout(conn)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _tables_and_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    # `table` is one of two fixed names.
    return {str(row[1]) for row in conn.execute("PRAGMA table_info(" + table + ")")}


def _mean(total: Any, count: Any) -> float | None:
    if not count or total is None:
        return None
    return float(round(total / count, 1))


def _line(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")


def _clean_flag(frame: ExportFrame, stamp: Any, clean_text: str | None) -> bool | None:
    if not frame.live:
        return True
    if clean_text is None:
        return None
    return str(stamp) >= clean_text


def _hourly_line(frame: ExportFrame, values: dict[str, Any], clean: bool | None) -> bytes:
    payload: dict[str, Any] = {
        "kind": "hourly", "frame": frame.frame_id,
        "hardware_type": frame.hardware_type, "clean": clean,
        "ts": values["hour_start"],
        "row_count": values["row_count"], "battery_count": values["battery_count"],
        "battery_min_mv": values["battery_min_mv"],
        "battery_max_mv": values["battery_max_mv"],
        "battery_sum_mv": values["battery_sum_mv"],
        "battery_mean_mv": _mean(values["battery_sum_mv"], values["battery_count"]),
        "battery_last_mv": values["battery_last_mv"],
        "last_ts": values["last_ts"], "fw_version": values["fw_version"],
    }
    for name in history_db.HOURLY_WAKE_COLUMNS:
        payload[name + "_n"] = values[name + "_n"]
        payload[name + "_mean"] = _mean(values[name + "_sum"], values[name + "_n"])
        payload[name + "_max"] = values[name + "_max"]
    return _line(payload)


def _raw_line(frame: ExportFrame, values: dict[str, Any], clean: bool | None) -> bytes:
    payload: dict[str, Any] = {
        "kind": "raw", "frame": frame.frame_id,
        "hardware_type": frame.hardware_type, "clean": clean}
    payload.update({name: values[name] for name in _RAW_COLUMNS})
    return _line(payload)


def _select_list(present: set[str], wanted: Sequence[str]) -> str:
    """A column list reading NULL for a column the file does not have yet."""
    return ", ".join(name if name in present else "NULL" for name in wanted)


def _range_clause(column: str, bounds: _Bounds) -> tuple[str, tuple[str, ...]]:
    """` WHERE` clause (or empty) and its bound values for `column`; `since`
    is inclusive, `until` exclusive, both compared as stored text."""
    parts: list[str] = []
    params: list[str] = []
    if bounds.since_text is not None:
        parts.append(column + " >= ?")
        params.append(bounds.since_text)
    if bounds.until_text is not None:
        parts.append(column + " < ?")
        params.append(bounds.until_text)
    if not parts:
        return "", ()
    return " WHERE " + " AND ".join(parts), tuple(params)


def _drain(cursor: sqlite3.Cursor, names: Sequence[str], chunk_rows: int) -> Iterator[dict[str, Any]]:
    while True:
        rows = cursor.fetchmany(chunk_rows)
        if not rows:
            return
        for row in rows:
            yield dict(zip(names, row))


def _frame_lines(
    frame: ExportFrame, conn: sqlite3.Connection, chunk_rows: int, bounds: _Bounds
) -> Iterator[bytes]:
    hourly = _tables_and_columns(conn, "device_health_hourly")
    raw = _tables_and_columns(conn, "device_health")
    if hourly:
        where, params = _range_clause("hour_start", bounds)
        cursor = conn.execute(
            "SELECT " + _select_list(hourly, _HOURLY_COLUMNS)
            + " FROM device_health_hourly" + where + " ORDER BY hour_start", params)
        for values in _drain(cursor, _HOURLY_COLUMNS, chunk_rows):
            yield _hourly_line(
                frame, values, _clean_flag(frame, values["hour_start"], bounds.clean_text))
    if raw:
        where, params = _range_clause("ts", bounds)
        cursor = conn.execute(
            "SELECT " + _select_list(raw, _RAW_COLUMNS)
            + " FROM device_health" + where + " ORDER BY ts, id", params)
        for values in _drain(cursor, _RAW_COLUMNS, chunk_rows):
            yield _raw_line(
                frame, values, _clean_flag(frame, values["ts"], bounds.clean_text))


def _bounds_for(
    frame: ExportFrame, selection: Selection, clean_since: datetime | None
) -> _Bounds:
    """The text bounds for one frame. The live frame starts at the recorded
    cut-off unless the caller asked for an earlier or later `since`."""
    since = selection.since
    if since is None and frame.live:
        since = clean_since
    return _Bounds(
        None if since is None else history_db.utc_text(since),
        None if selection.until is None else history_db.utc_text(selection.until),
        history_db.utc_text(clean_since) if clean_since is not None and frame.live else None)


def _read_frame(
    frame: ExportFrame, chunk_rows: int, bounds: _Bounds
) -> Iterator[bytes]:
    """One frame's lines inside one read transaction (one WAL snapshot); a
    frame without a `history.db` yields nothing."""
    conn = _open_read_only(frame.state_dir)
    if conn is None:
        return
    try:
        conn.execute("BEGIN")
        yield from _frame_lines(frame, conn, chunk_rows, bounds)
        conn.execute("COMMIT")
    finally:
        conn.close()


def stream_lines(
    frames: Sequence[ExportFrame],
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
    *,
    selection: Selection | None = None,
    clean_since: datetime | None = None,
) -> Iterator[bytes]:
    """Every frame's hourly lines then raw lines, then one `end` line
    (`rows`, `frames`, `errors`), as byte chunks of up to `chunk_rows` lines.
    `selection.since` and `until` bound the readings; `clean_since` is the
    live frame's recorded cut-off. A frame whose history cannot be read
    contributes one `{"kind": "error", "frame": id}` line and the stream goes
    on with the next frame."""
    chosen = Selection() if selection is None else selection
    count = errors = 0
    pending: list[bytes] = []
    for frame in frames:
        bounds = _bounds_for(frame, chosen, clean_since)
        try:
            for line in _read_frame(frame, chunk_rows, bounds):
                count += 1
                pending.append(line)
                if len(pending) >= chunk_rows:
                    yield b"".join(pending)
                    pending = []
        except sqlite3.Error:
            errors += 1
            pending.append(_line({"kind": "error", "frame": frame.frame_id}))
    pending.append(_line({
        "kind": "end", "rows": count, "frames": len(frames), "errors": errors}))
    yield b"".join(pending)
