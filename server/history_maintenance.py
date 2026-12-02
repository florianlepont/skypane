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

After a file's roll-up, `prune_diagnostics_file()` removes the diagnostic
data that outlived its retention: the diagnostic columns of old
`device_health` rows are set to NULL and old `device_events` rows are
deleted. It never deletes a `device_health` row, so no battery reading is
lost to it, and it does not depend on the roll-up's clean cut-off date, so it
also runs on the live frame's file while that roll-up is still gated. A row
whose `ts` is not an ISO date is left as it is.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, NamedTuple, TextIO

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import (  # noqa: E402
    device_dirs, diag_report, fleet_db, history_db, history_diag, sqlite_migrations,
)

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


def _row_hour(
    ts: Any, horizon: str, floor: datetime | None = None
) -> tuple[datetime | None, str | None]:
    """The parsed instant of `ts` and its UTC hour, the hour None when the
    reading must stay raw (unparseable, earlier than `floor`, or not strictly
    before `horizon`)."""
    instant = history_db.instant_or_none(ts)
    if instant is None or (floor is not None and instant < floor):
        return instant, None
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
    conn: sqlite3.Connection, horizon: str, cursor: _Cursor, batch_rows: int,
    floor: datetime | None = None,
) -> _BatchResult:
    """One transaction: read a batch, upsert its hours, delete its rows."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        rows = conn.execute(_SELECT_SQL, {
            "horizon": horizon, "cursor_ts": cursor.ts,
            "cursor_id": cursor.row_id, "limit": batch_rows}).fetchall()
        entries = [_Entry(row, *_row_hour(row["ts"], horizon, floor)) for row in rows]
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
    conn: sqlite3.Connection, horizon: str, batch_rows: int, deadline: float | None,
    floor: datetime | None = None,
) -> RollupStats:
    cursor = _Cursor("", -1)
    rolled = left = 0
    hours: set[str] = set()
    while True:
        result = _rollup_batch(conn, horizon, cursor, batch_rows, floor)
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


def effective_horizon(
    conn: sqlite3.Connection, now: datetime, horizon_cap: datetime | None = None
) -> str | None:
    """The horizon a run uses: `horizon_for`, lowered to the hour of
    `horizon_cap` when one is given. None when nothing can be rolled up."""
    horizon = horizon_for(conn, now.astimezone(timezone.utc))
    if horizon is None:
        return None
    if horizon_cap is not None:
        horizon = min(horizon, history_db.utc_hour_start(horizon_cap))
    return horizon


def rollup_file(
    state_dir: str,
    now: datetime,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    deadline: float | None = None,
    horizon_cap: datetime | None = None,
    clean_since: datetime | None = None,
) -> RollupStats:
    """Roll the raw readings of `<state_dir>/history.db` that are older than
    the retention horizon up into hourly rows, in batches of `batch_rows`.

    `horizon_cap` lowers the horizon (nothing at or after it is touched);
    `clean_since` raises the floor: a reading earlier than that instant is
    neither rolled up nor deleted, the rest of its hour is; `deadline` is a `time.monotonic()` instant after which no new batch
    starts. Creates the file and its schema when absent, like any writer."""
    conn = history_db.connect(state_dir)
    try:
        conn.isolation_level = None
        horizon = effective_horizon(conn, now, horizon_cap)
        if horizon is None:
            return RollupStats(0, 0, 0)
        return _run_batches(conn, horizon, max(1, batch_rows), deadline, clean_since)
    finally:
        conn.close()


class DiagPruneStats(NamedTuple):
    rows_cleared: int
    events_deleted: int


# A stored `ts` that starts like an ISO date; anything else cannot be dated
# and is never pruned.
_DIAG_DATED = "ts GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T*'"
# Column names come only from `diag_report.DIAG_COLUMNS`, never from input.
_DIAG_ANY_SET = " OR ".join(name + " IS NOT NULL" for name in diag_report.DIAG_COLUMNS)
_DIAG_ROW_CLEAR_SQL = (
    "UPDATE device_health SET "
    + ", ".join(name + " = NULL" for name in diag_report.DIAG_COLUMNS)
    + " WHERE id IN (SELECT id FROM device_health WHERE ts < :cutoff AND "
    + _DIAG_DATED + " AND (" + _DIAG_ANY_SET + ") LIMIT :n)")
_DIAG_EVENT_DELETE_SQL = (
    "DELETE FROM device_events WHERE id IN (SELECT id FROM device_events "
    "WHERE ts < :cutoff AND " + _DIAG_DATED + " LIMIT :n)")


def _diag_cutoff(now: datetime) -> str:
    return str(history_db.utc_text(
        now - timedelta(days=history_diag.DIAG_RETENTION_DAYS)))


def _diag_batch(conn: sqlite3.Connection, sql: str, cutoff: str, batch_rows: int) -> int:
    """One short transaction running `sql` for at most `batch_rows` rows;
    returns the rows it changed."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        changed = conn.execute(sql, {"cutoff": cutoff, "n": batch_rows}).rowcount
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return int(changed)


def _diag_in_batches(
    conn: sqlite3.Connection, sql: str, cutoff: str, batch_rows: int, deadline: float | None
) -> int:
    """Run `sql` batch by batch until a batch comes back short (nothing is
    left) or `deadline` has passed; no batch starts after the deadline."""
    total = 0
    while deadline is None or time.monotonic() < deadline:
        changed = _diag_batch(conn, sql, cutoff, batch_rows)
        total += changed
        if changed < batch_rows:
            break
        time.sleep(_BATCH_PAUSE_S)
    return total


def prune_diagnostics_file(
    state_dir: str,
    now: datetime,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    deadline: float | None = None,
) -> DiagPruneStats:
    """Clear the diagnostic columns of `<state_dir>/history.db` rows older
    than `history_diag.DIAG_RETENTION_DAYS` and delete the `device_events`
    rows older than that, in batches of `batch_rows`.

    A `device_health` row is never deleted and its other columns are never
    touched. `deadline` is a `time.monotonic()` instant after which no new
    batch starts. Creates and migrates the file like any writer, so a file
    from an earlier release reports zero."""
    conn = history_db.connect(state_dir)
    try:
        conn.isolation_level = None
        cutoff = _diag_cutoff(now)
        limit = max(1, batch_rows)
        cleared = _diag_in_batches(conn, _DIAG_ROW_CLEAR_SQL, cutoff, limit, deadline)
        deleted = _diag_in_batches(conn, _DIAG_EVENT_DELETE_SQL, cutoff, limit, deadline)
        return DiagPruneStats(cleared, deleted)
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}


def dry_run_diagnostics(label: str, state_dir: str, now: datetime) -> str:
    """The report line of what the diagnostics step would change in one file;
    opens it read-only and writes nothing. A column or table the file does not
    have yet counts as zero. Rows the roll-up is about to delete are counted
    too, since the roll-up has not run."""
    cutoff = _diag_cutoff(now)
    rows = events = 0
    conn = _open_read_only(state_dir)
    try:
        present = [
            name for name in diag_report.DIAG_COLUMNS
            if name in _table_columns(conn, "device_health")]
        if present:
            rows = conn.execute(
                "SELECT COUNT(*) FROM device_health WHERE ts < ? AND " + _DIAG_DATED
                + " AND (" + " OR ".join(name + " IS NOT NULL" for name in present) + ")",
                (cutoff,)).fetchone()[0]
        if _has_table(conn, "device_events"):
            events = conn.execute(
                "SELECT COUNT(*) FROM device_events WHERE ts < ? AND " + _DIAG_DATED,
                (cutoff,)).fetchone()[0]
    finally:
        conn.close()
    return f"{label} diagnostics would_clear_rows={rows} would_delete_events={events}"


def live_clean_gate(root: str) -> tuple[bool, datetime | None]:
    """(allowed, instant) for the live frame's `history.db` at the state root.

    The live history is rolled up only once the owner has recorded the
    instant from which it is clean, and only from that instant on. (False, None) when
    no instant is recorded or fleet.db is absent, unreadable or newer than
    this code: the live file is then left alone for the night."""
    try:
        conn = fleet_db.connect_readonly(root)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return False, None
    try:
        since = fleet_db.live_battery_clean_since(conn)
    except sqlite3.Error:
        return False, None
    finally:
        conn.close()
    return since is not None, since


def _open_read_only(state_dir: str) -> sqlite3.Connection:
    """A read-only handle on `<state_dir>/history.db`: never creates, never
    migrates, cannot write."""
    path = os.path.abspath(history_db.history_db_path(state_dir))
    conn = sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _count_would_roll(
    conn: sqlite3.Connection, horizon: str, floor: datetime | None
) -> tuple[int, int]:
    """(complete hours, rows) a run would roll up and delete."""
    hours: set[str] = set()
    rows = 0
    for (ts,) in conn.execute("SELECT ts FROM device_health WHERE ts < ?", (horizon,)):
        hour = _row_hour(ts, horizon, floor)[1]
        if hour is not None:
            rows += 1
            hours.add(hour)
    return len(hours), rows


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def dry_run_file(
    label: str, state_dir: str, now: datetime, clean_since: datetime | None,
    would_roll: bool = True,
) -> str:
    """The report line for one file; opens it read-only and writes nothing.
    `would_roll` False reports the file's state but counts nothing to roll
    (the live file while its gate is closed)."""
    conn = _open_read_only(state_dir)
    try:
        auto_vacuum = conn.execute("PRAGMA auto_vacuum").fetchone()[0]
        freelist = conn.execute("PRAGMA freelist_count").fetchone()[0]
        horizon = effective_horizon(conn, now) if would_roll else None
        hours, rows = (0, 0) if horizon is None else _count_would_roll(conn, horizon, clean_since)
        hourly = "present" if _has_table(conn, _HOURLY_TABLE) else "would-be-created"
    finally:
        conn.close()
    size = os.path.getsize(history_db.history_db_path(state_dir))
    return (
        f"{label} auto_vacuum={auto_vacuum} freelist={freelist} bytes={size} "
        f"hourly_table={hourly} to_roll_hours={hours} to_delete_rows={rows}")


def _live_gate_line(allowed: bool, since: datetime | None) -> str:
    if allowed and since is not None:
        return "live gate: open, clean since " + fleet_db.format_clean_since(since)
    return "live gate: closed, no clean cut-off instant recorded"


_CONNECT_TIMEOUT_S = 5.0
# `auto_vacuum` values: 0 none, 2 incremental (1 full is never set here).
_AUTO_VACUUM_INCREMENTAL = 2
# Free pages returned per `incremental_vacuum` step.
_VACUUM_STEP_PAGES = 2000
# A full `VACUUM` rewrites the file beside the original, and the write-ahead
# log can add to it; refuse to start without this many times their size free.
_CONVERT_SPACE_FACTOR = 2.5
# The one-time conversion holds the write lock for the whole copy.
_CONVERT_BUSY_TIMEOUT_MS = 30000


class _Reclaim(NamedTuple):
    auto_vacuum: int
    converted: str  # "yes", "no" or "skipped-space"
    convert_seconds: float
    freed_pages: int
    checkpoint: str  # "ok" or "deferred"


def _open_writable(state_dir: str) -> sqlite3.Connection:
    """A plain writable handle for the maintenance pragmas: no schema work,
    autocommit, the shared busy timeout."""
    path = history_db.history_db_path(state_dir)
    conn = sqlite3.connect(path, timeout=_CONNECT_TIMEOUT_S, isolation_level=None)
    sqlite_migrations.set_busy_timeout(conn)
    return conn


def _auto_vacuum_mode(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA auto_vacuum").fetchone()[0])


def _file_footprint(state_dir: str) -> int:
    """Bytes of the main file plus its write-ahead log."""
    path = history_db.history_db_path(state_dir)
    total = 0
    for name in (path, path + "-wal"):
        try:
            total += os.path.getsize(name)
        except OSError:
            pass
    return total


def _convert_to_incremental(state_dir: str, conn: sqlite3.Connection) -> bool:
    """Switch a file to incremental auto-vacuum with one `VACUUM`. False
    (nothing done) when the disk lacks room for the rewrite. The mode is
    only taken from a fresh connection afterwards, never from the pragma
    just set, which reads back the pending value."""
    free = shutil.disk_usage(state_dir).free
    if free < _CONVERT_SPACE_FACTOR * _file_footprint(state_dir):
        return False
    conn.execute(f"PRAGMA busy_timeout={_CONVERT_BUSY_TIMEOUT_MS}")
    try:
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        conn.execute("VACUUM")
    finally:
        sqlite_migrations.set_busy_timeout(conn)
    check = _open_writable(state_dir)
    try:
        if _auto_vacuum_mode(check) != _AUTO_VACUUM_INCREMENTAL:
            raise sqlite3.DatabaseError("auto_vacuum was not applied")
    finally:
        check.close()
    return True


def _drain_freelist(conn: sqlite3.Connection, deadline: float, step: int) -> int:
    """Hand free pages back to the file system `step` at a time while any
    remain and time is left. Returns the pages freed. Each step's cursor is
    read to the end: SQLite frees one page per row fetched."""
    freed = 0
    while time.monotonic() < deadline:
        before = int(conn.execute("PRAGMA freelist_count").fetchone()[0])
        if before == 0:
            break
        conn.execute(f"PRAGMA incremental_vacuum({step})").fetchall()
        after = int(conn.execute("PRAGMA freelist_count").fetchone()[0])
        if after >= before:
            break
        freed += before - after
    return freed


def reclaim_file(state_dir: str, deadline: float) -> _Reclaim:
    """After the roll-up: convert a populated non-incremental file once, give
    the freed pages back, then truncate the write-ahead log. A checkpoint a
    reader holds up is reported as deferred, not as a failure."""
    conn = _open_writable(state_dir)
    try:
        mode = _auto_vacuum_mode(conn)
        converted, seconds = "no", 0.0
        if mode == 0:
            began = time.monotonic()
            converted = "yes" if _convert_to_incremental(state_dir, conn) else "skipped-space"
            seconds = time.monotonic() - began
            if converted == "yes":
                mode = _AUTO_VACUUM_INCREMENTAL
        freed = 0
        if mode == _AUTO_VACUUM_INCREMENTAL:
            freed = _drain_freelist(conn, deadline, _VACUUM_STEP_PAGES)
        busy = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
    finally:
        conn.close()
    return _Reclaim(mode, converted, seconds, freed, "deferred" if busy else "ok")


def _process_file(
    directory: str, now: datetime, deadline: float, since: datetime | None, batch_rows: int
) -> str:
    stats = rollup_file(directory, now, batch_rows, deadline, clean_since=since)
    reclaim = reclaim_file(directory, deadline)
    line = (
        f"rolled={stats.rows_rolled} hours={stats.hours_written} left={stats.rows_left} "
        f"auto_vacuum={reclaim.auto_vacuum} converted={reclaim.converted} "
        f"freed_pages={reclaim.freed_pages} checkpoint={reclaim.checkpoint}")
    if reclaim.converted == "yes":
        line += f" convert_seconds={reclaim.convert_seconds:.2f}"
    return line


class _Totals:
    def __init__(self) -> None:
        self.done = 0
        self.failed = 0
        self.skipped = 0


def _run_entry(
    label: str, directory: str, is_live: bool, gate: tuple[bool, datetime | None],
    args: "_RunArgs", totals: _Totals,
) -> str:
    """Roll one file up and report it. Returns how it was counted: "done",
    "failed" or "skipped"."""
    allowed, since = gate
    out = args.out
    if is_live and not allowed and not args.dry_run:
        print(f"{label} skipped: no clean cut-off instant recorded", file=out)
        totals.skipped += 1
        return "skipped"
    floor = since if is_live else None
    try:
        if args.dry_run:
            line = dry_run_file(label, directory, args.now, floor, allowed or not is_live)
        else:
            line = f"{label} " + _process_file(
                directory, args.now, args.deadline, floor, args.batch_rows)
    except (sqlite3.Error, OSError, ValueError) as exc:
        print(f"{label} failed: {type(exc).__name__}", file=out)
        totals.failed += 1
        return "failed"
    print(line, file=out)
    totals.done += 1
    return "done"


def _diagnostics_entry(
    label: str, directory: str, args: "_RunArgs", totals: _Totals, outcome: str
) -> None:
    """Prune (or, in a dry run, count) one file's diagnostic data and report
    it on its own line. Runs for every file after its roll-up, whatever the
    live gate allowed. A failure is reported by error class and the file is
    counted as failed once, even when its roll-up failed too."""
    try:
        if args.dry_run:
            line = dry_run_diagnostics(label, directory, args.now)
        else:
            stats = prune_diagnostics_file(directory, args.now, args.batch_rows, args.deadline)
            line = (f"{label} diagnostics cleared_rows={stats.rows_cleared} "
                    f"events_deleted={stats.events_deleted}")
    except (sqlite3.Error, OSError, ValueError) as exc:
        print(f"{label} diagnostics failed: {type(exc).__name__}", file=args.out)
        if outcome == "done":
            totals.done -= 1
        elif outcome == "skipped":
            totals.skipped -= 1
        if outcome != "failed":
            totals.failed += 1
        return
    print(line, file=args.out)


class _RunArgs(NamedTuple):
    now: datetime
    dry_run: bool
    deadline: float
    batch_rows: int
    out: TextIO


def run(
    root: str,
    now: datetime,
    dry_run: bool = False,
    max_seconds: int = 600,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    out: TextIO | None = None,
) -> int:
    """Bound every frame's history under `root`, one file at a time: roll
    its raw battery readings up, then clear the diagnostic data past its
    retention (a second line per file, also for a gated live file).

    The live frame's file at the root waits for the recorded clean cut-off
    instant; every `devices/<id>/history.db` runs from the first night. A
    file that fails is reported by label and error class and the others
    still run. Output lines carry labels and counts only. Returns 0, or 1
    when any file failed."""
    stream = sys.stdout if out is None else out
    start = time.monotonic()
    args = _RunArgs(now, dry_run, start + max_seconds, batch_rows, stream)
    print(f"history maintenance sqlite={sqlite3.sqlite_version} "
          f"free_bytes={shutil.disk_usage(root).free}", file=stream)
    gate = live_clean_gate(root)
    if dry_run:
        print("dry run: no file is changed", file=stream)
        print(_live_gate_line(*gate), file=stream)
    totals = _Totals()
    entries = device_dirs.history_state_dirs(root)
    for index, (label, directory) in enumerate(entries):
        if time.monotonic() >= args.deadline:
            left = ", ".join(name for name, _dir in entries[index:])
            print(f"time limit reached, left for the next run: {left}", file=stream)
            break
        outcome = _run_entry(label, directory, directory == root, gate, args, totals)
        _diagnostics_entry(label, directory, args, totals, outcome)
    print(f"done files={totals.done} failed={totals.failed} skipped={totals.skipped}",
          file=stream)
    return 1 if totals.failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Roll old raw battery readings up into hourly rows for every frame, and "
            "clear diagnostic data older than its retention."))
    parser.add_argument("--state-dir", required=True, help="the state root")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what a run would do; change no file")
    parser.add_argument("--max-seconds", type=int, default=600,
                        help="start no new file after this many seconds (default 600)")
    options = parser.parse_args(argv)
    if not os.path.isdir(options.state_dir):
        print("error: --state-dir is not a directory", file=sys.stderr)
        return 2
    return run(options.state_dir, datetime.now(timezone.utc),
               dry_run=options.dry_run, max_seconds=options.max_seconds)


if __name__ == "__main__":
    sys.exit(main())
