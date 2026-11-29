#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Read a frame's whole battery history, hourly rows then raw rows, as
newline-delimited JSON with no row cap.

`resolve_frame()` maps a frame id to its history directory through fleet.db
(never from request text). `stream_lines()` opens each `history.db`
read-only and yields the lines in chunks.

Invariants:
- One read transaction per frame: a nightly roll-up committing mid-stream
  cannot move a reading from the raw part to the hourly part (or back), so
  each reading is counted exactly once.
- A line carries readings and the frame id and hardware type only; never a
  MAC, an owner, a frame name, a token or a secret.
"""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import sys
from collections.abc import Iterator, Sequence
from typing import Any, NamedTuple

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import device_dirs, fleet_db, history_db, sqlite_migrations  # noqa: E402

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
    return round(total / count, 1)


def _line(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")


def _hourly_line(frame: ExportFrame, values: dict[str, Any]) -> bytes:
    payload: dict[str, Any] = {
        "kind": "hourly", "frame": frame.frame_id,
        "hardware_type": frame.hardware_type, "ts": values["hour_start"],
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


def _raw_line(frame: ExportFrame, values: dict[str, Any]) -> bytes:
    payload: dict[str, Any] = {
        "kind": "raw", "frame": frame.frame_id, "hardware_type": frame.hardware_type}
    payload.update({name: values[name] for name in _RAW_COLUMNS})
    return _line(payload)


def _select_list(present: set[str], wanted: Sequence[str]) -> str:
    """A column list reading NULL for a column the file does not have yet."""
    return ", ".join(name if name in present else "NULL" for name in wanted)


def _drain(cursor: sqlite3.Cursor, names: Sequence[str], chunk_rows: int) -> Iterator[dict[str, Any]]:
    while True:
        rows = cursor.fetchmany(chunk_rows)
        if not rows:
            return
        for row in rows:
            yield dict(zip(names, row))


def _frame_lines(
    frame: ExportFrame, conn: sqlite3.Connection, chunk_rows: int
) -> Iterator[bytes]:
    hourly = _tables_and_columns(conn, "device_health_hourly")
    raw = _tables_and_columns(conn, "device_health")
    if hourly:
        cursor = conn.execute(
            "SELECT " + _select_list(hourly, _HOURLY_COLUMNS)
            + " FROM device_health_hourly ORDER BY hour_start")
        for values in _drain(cursor, _HOURLY_COLUMNS, chunk_rows):
            yield _hourly_line(frame, values)
    if raw:
        cursor = conn.execute(
            "SELECT " + _select_list(raw, _RAW_COLUMNS)
            + " FROM device_health ORDER BY ts, id")
        for values in _drain(cursor, _RAW_COLUMNS, chunk_rows):
            yield _raw_line(frame, values)


def stream_lines(
    frames: Sequence[ExportFrame], chunk_rows: int = DEFAULT_CHUNK_ROWS
) -> Iterator[bytes]:
    """Every frame's hourly lines then raw lines, then one `end` line with
    the number of data lines, as byte chunks of up to `chunk_rows` lines.
    Each frame is read inside one transaction (one WAL snapshot). A frame
    without a `history.db` contributes nothing; `sqlite3.Error` propagates
    when a file cannot be read."""
    count = 0
    pending: list[bytes] = []
    for frame in frames:
        conn = _open_read_only(frame.state_dir)
        if conn is None:
            continue
        try:
            conn.execute("BEGIN")
            for line in _frame_lines(frame, conn, chunk_rows):
                count += 1
                pending.append(line)
                if len(pending) >= chunk_rows:
                    yield b"".join(pending)
                    pending = []
            conn.execute("COMMIT")
        finally:
            conn.close()
    pending.append(_line({"kind": "end", "rows": count}))
    yield b"".join(pending)
