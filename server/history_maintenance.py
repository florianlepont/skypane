#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Roll a frame's old raw battery readings up into hourly rows.

`rollup_file()` folds the `device_health` rows older than the raw retention
horizon into one `device_health_hourly` row per UTC hour, then deletes
exactly the rows it folded. Both steps run in one transaction per batch, so
a reading is either still raw or already counted in its hour, never neither
and never both.

Invariants:
- The upsert is a merge: counts and sums add, minimum and maximum combine,
  the last reading is replaced only by a later one. A raw row that appears
  in an hour already rolled up (a straggler) is folded in by the next run,
  and a repeated run changes nothing.
- A row whose `ts` does not parse, or whose UTC hour is not strictly before
  the horizon, is never deleted.
- Batches are small and short: each one holds the write lock briefly and the
  loop pauses between them, so the device server's own writes (which wait up
  to the busy timeout) win the lock.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, NamedTuple

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import history_db  # noqa: E402

DEFAULT_BATCH_ROWS = 5000
# Pause between batches so a waiting writer takes the lock first.
_BATCH_PAUSE_S = 0.02
# SQLite allows at least 999 bound parameters; stay well below it.
_DELETE_CHUNK = 500

_HOURLY_TABLE = "device_health_hourly"
_WAKE = history_db.HOURLY_WAKE_COLUMNS

_SELECT_SQL = (
    "SELECT id, ts, battery_mv, fw_version, " + ", ".join(_WAKE)
    + " FROM device_health WHERE ts < :horizon AND (ts, id) > (:cursor_ts, :cursor_id)"
    " ORDER BY ts, id LIMIT :limit"
)


class RollupStats(NamedTuple):
    rows_rolled: int
    hours_written: int
    rows_left: int


class _Cursor(NamedTuple):
    ts: str
    row_id: int


class _Entry(NamedTuple):
    row: Any
    instant: datetime | None
    hour: str | None


class _HourAgg:
    """Everything one UTC hour of raw rows folds into."""

    def __init__(self) -> None:
        self.row_count = 0
        self.battery_count = 0
        self.battery_min: int | None = None
        self.battery_max: int | None = None
        self.battery_sum: int | None = None
        self.battery_last: int | None = None
        self.last_ts: str | None = None
        self.last_key: tuple[datetime, int] | None = None
        self.fw_version: str | None = None
        self.fw_key: tuple[datetime, int] | None = None
        self.wake: dict[str, list[int | None]] = {name: [0, None, None] for name in _WAKE}

    def add(self, entry: _Entry) -> None:
        row = entry.row
        instant = entry.instant
        assert instant is not None
        key = (instant, int(row["id"]))
        self.row_count += 1
        self._add_battery(row["battery_mv"], key, instant)
        if row["fw_version"] is not None and (self.fw_key is None or key > self.fw_key):
            self.fw_version = str(row["fw_version"])
            self.fw_key = key
        for name in _WAKE:
            value = row[name]
            if isinstance(value, int) and not isinstance(value, bool):
                _fold_wake(self.wake[name], value)

    def _add_battery(self, value: Any, key: tuple[datetime, int], instant: datetime) -> None:
        if not isinstance(value, int) or isinstance(value, bool):
            return
        self.battery_count += 1
        self.battery_min = value if self.battery_min is None else min(self.battery_min, value)
        self.battery_max = value if self.battery_max is None else max(self.battery_max, value)
        self.battery_sum = value if self.battery_sum is None else self.battery_sum + value
        if self.last_key is None or key > self.last_key:
            self.last_key = key
            self.battery_last = value
            self.last_ts = history_db.utc_text(instant)


def _fold_wake(slot: list[int | None], value: int) -> None:
    count, total, peak = slot
    slot[0] = (count or 0) + 1
    slot[1] = value if total is None else total + value
    slot[2] = value if peak is None else max(peak, value)


def _hourly_columns() -> list[str]:
    columns = [
        "hour_start", "row_count", "battery_count", "battery_min_mv",
        "battery_max_mv", "battery_sum_mv", "battery_last_mv", "last_ts",
        "fw_version",
    ]
    for name in _WAKE:
        columns.extend((name + "_n", name + "_sum", name + "_max"))
    return columns


def _merge_assignments() -> list[str]:
    """`SET` clauses of the upsert. Names come from the fixed column lists,
    never from input. In a `DO UPDATE` every right-hand side reads the row as
    it was before the update."""
    def old(col: str) -> str:
        return _HOURLY_TABLE + "." + col

    def add(col: str) -> str:
        return (
            f"{col} = CASE WHEN {old(col)} IS NULL THEN excluded.{col} "
            f"WHEN excluded.{col} IS NULL THEN {old(col)} "
            f"ELSE {old(col)} + excluded.{col} END")

    def extreme(col: str, func: str) -> str:
        return (
            f"{col} = {func}(coalesce({old(col)}, excluded.{col}), "
            f"coalesce(excluded.{col}, {old(col)}))")

    def later(col: str) -> str:
        return (
            f"{col} = CASE WHEN excluded.last_ts IS NOT NULL AND ({old('last_ts')} IS NULL "
            f"OR excluded.last_ts > {old('last_ts')}) THEN excluded.{col} ELSE {old(col)} END")

    clauses = [
        f"row_count = {old('row_count')} + excluded.row_count",
        f"battery_count = {old('battery_count')} + excluded.battery_count",
        extreme("battery_min_mv", "min"), extreme("battery_max_mv", "max"),
        add("battery_sum_mv"), later("battery_last_mv"), later("last_ts"),
        f"fw_version = coalesce(excluded.fw_version, {old('fw_version')})",
    ]
    for name in _WAKE:
        clauses.append(f"{name}_n = {old(name + '_n')} + excluded.{name}_n")
        clauses.append(add(name + "_sum"))
        clauses.append(extreme(name + "_max", "max"))
    return clauses


_UPSERT_SQL = (
    "INSERT INTO " + _HOURLY_TABLE + " (" + ", ".join(_hourly_columns()) + ") VALUES ("
    + ", ".join("?" * len(_hourly_columns())) + ") ON CONFLICT(hour_start) DO UPDATE SET "
    + ", ".join(_merge_assignments())
)


def _hourly_params(hour: str, agg: _HourAgg) -> list[Any]:
    params: list[Any] = [
        hour, agg.row_count, agg.battery_count, agg.battery_min, agg.battery_max,
        agg.battery_sum, agg.battery_last, agg.last_ts, agg.fw_version,
    ]
    for name in _WAKE:
        params.extend(agg.wake[name])
    return params


def horizon_for(conn: sqlite3.Connection, now: datetime) -> str | None:
    """The first UTC hour (as `history_db.utc_text`) that stays raw: the
    retention window back from the earlier of `now` and the newest readable
    reading, so a frame that went quiet keeps its last window. None when no
    raw row has a parseable `ts`."""
    newest: datetime | None = None
    for (ts,) in conn.execute("SELECT ts FROM device_health ORDER BY ts DESC"):
        newest = history_db.instant_or_none(ts)
        if newest is not None:
            break
    if newest is None:
        return None
    reference = min(now, newest)
    return str(history_db.utc_hour_start(
        reference - timedelta(days=history_db.RAW_RETENTION_DAYS)))


def _row_hour(ts: Any, horizon: str) -> tuple[datetime | None, str | None]:
    """The parsed instant of `ts` and its UTC hour, the hour None when the
    reading must stay raw (unparseable, or not strictly before `horizon`)."""
    instant = history_db.instant_or_none(ts)
    if instant is None:
        return None, None
    try:
        hour = history_db.utc_hour_start(instant)
    except (OverflowError, ValueError):
        return None, None
    return instant, (hour if hour < horizon else None)


def _hold_back_newest(entries: list[_Entry]) -> list[_Entry]:
    """Of a full batch spanning several hours, only the rows before the
    first row of its newest hour: that hour may continue in the next batch."""
    hours = {entry.hour for entry in entries if entry.hour is not None}
    if len(hours) < 2:
        return entries
    newest = max(hour for hour in hours if hour is not None)
    first = next(i for i, entry in enumerate(entries) if entry.hour == newest)
    return entries[:first] if first > 0 else entries


def _delete_ids(conn: sqlite3.Connection, ids: list[int]) -> None:
    for start in range(0, len(ids), _DELETE_CHUNK):
        chunk = ids[start:start + _DELETE_CHUNK]
        conn.execute(
            "DELETE FROM device_health WHERE id IN (%s)" % ",".join("?" * len(chunk)),
            chunk)


def _fold_entries(entries: list[_Entry]) -> tuple[dict[str, _HourAgg], list[int], int]:
    """The hourly aggregates of the rolled-up entries, their row ids, and the
    number of entries that stay raw."""
    hours: dict[str, _HourAgg] = {}
    ids: list[int] = []
    left = 0
    for entry in entries:
        if entry.hour is None:
            left += 1
            continue
        hours.setdefault(entry.hour, _HourAgg()).add(entry)
        ids.append(int(entry.row["id"]))
    return hours, ids, left


class _BatchResult(NamedTuple):
    rows_read: int
    rows_rolled: int
    rows_left: int
    hours: list[str]
    cursor: _Cursor | None


def _rollup_batch(
    conn: sqlite3.Connection, horizon: str, cursor: _Cursor, batch_rows: int
) -> _BatchResult:
    """One transaction: read a batch, upsert its hours, delete its rows."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute(_SELECT_SQL, {
            "horizon": horizon, "cursor_ts": cursor.ts,
            "cursor_id": cursor.row_id, "limit": batch_rows}).fetchall()
        entries = [_Entry(row, *_row_hour(row["ts"], horizon)) for row in rows]
        if len(rows) >= batch_rows:
            entries = _hold_back_newest(entries)
        hours, ids, left = _fold_entries(entries)
        for hour, agg in hours.items():
            conn.execute(_UPSERT_SQL, _hourly_params(hour, agg))
        _delete_ids(conn, ids)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    last = entries[-1].row if entries else None
    return _BatchResult(
        len(rows), len(ids), left, list(hours),
        None if last is None else _Cursor(str(last["ts"]), int(last["id"])))


def _run_batches(
    conn: sqlite3.Connection, horizon: str, batch_rows: int, deadline: float | None
) -> RollupStats:
    cursor = _Cursor("", -1)
    rolled = left = 0
    hours: set[str] = set()
    while True:
        result = _rollup_batch(conn, horizon, cursor, batch_rows)
        rolled += result.rows_rolled
        left += result.rows_left
        hours.update(result.hours)
        if result.cursor is None or result.rows_read < batch_rows:
            break
        cursor = result.cursor
        if deadline is not None and time.monotonic() >= deadline:
            break
        time.sleep(_BATCH_PAUSE_S)
    return RollupStats(rolled, len(hours), left)


def rollup_file(
    state_dir: str,
    now: datetime,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    deadline: float | None = None,
    horizon_cap: datetime | None = None,
) -> RollupStats:
    """Roll the raw readings of `<state_dir>/history.db` that are older than
    the retention horizon up into hourly rows, in batches of `batch_rows`.

    `horizon_cap` lowers the horizon (nothing at or after it is touched);
    `deadline` is a `time.monotonic()` instant after which no new batch
    starts. Creates the file and its schema when absent, like any writer."""
    conn = history_db.connect(state_dir)
    try:
        conn.isolation_level = None
        horizon = horizon_for(conn, now.astimezone(timezone.utc))
        if horizon is None:
            return RollupStats(0, 0, 0)
        if horizon_cap is not None:
            horizon = min(horizon, history_db.utc_hour_start(horizon_cap))
        return _run_batches(conn, horizon, max(1, batch_rows), deadline)
    finally:
        conn.close()
