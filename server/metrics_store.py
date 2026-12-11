# SPDX-License-Identifier: AGPL-3.0-only
"""Server-level counters, kept in one database at the state root.

`metrics.db` describes the service, not a frame: how the route directories
answered, how flights were identified, whether the position sources agreed
and which airline prefixes nobody could name. The poll adds to it once per
frame cycle (`record_cycle`); the Console System view is its only reader.
It also keeps the poll's heartbeat: when each frame's cycle last ran, last
detected an aircraft, and whether it saw every position source fail. A frame
is only a hash there; no frame id, device address or position is stored.

Every write is one short transaction of additive statements: counters are
hourly buckets raised with `n = n + excluded.n`, and the "last" rows only
move to a newer timestamp. Two cycles that overlap (the timer run and a
manual run, or two frames of one run) therefore neither lose nor double an
update, and no lock is held across network I/O. Size depends on hours and
keys, never on traffic: buckets older than `RETENTION_DAYS` are deleted by
the write path, at most once a day.

A fault of this store (locked, full, corrupt, unwritable root) is caught,
logged in one line and skipped: it never fails a poll cycle.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

import server.history_db as history_db
import server.plane.enrich as enrich
import server.sqlite_migrations as sqlite_migrations

METRICS_DB_FILENAME = "metrics.db"
SCHEMA_VERSION = 2

# Counter buckets older than this are deleted; the System view's longest
# window is 30 days.
RETENTION_DAYS = 35

# A write waits at most this long for another writer.
WRITE_BUSY_TIMEOUT_MS = 1000

_PRUNED_META_KEY = "last_prune"

# When the poll first wrote here; the back-fill of older frame data stops at it,
# so a row is never counted both by the poll and by the back-fill.
FIRST_WRITE_META_KEY = "first_write"

METRICS_POLICY = sqlite_migrations.Policy(
    locking="idempotent", newer="keep", error=sqlite3.Error, label="metrics.db")


def metrics_db_path(root: str) -> str:
    return os.path.join(root, METRICS_DB_FILENAME)


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS route_requests ("
        "hour TEXT NOT NULL, directory TEXT NOT NULL, outcome TEXT NOT NULL, "
        "n INTEGER NOT NULL, PRIMARY KEY (hour, directory, outcome))")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS identifications ("
        "hour TEXT NOT NULL, route_source TEXT NOT NULL, "
        "route_directory TEXT NOT NULL, corroborated TEXT NOT NULL, "
        "n INTEGER NOT NULL, "
        "PRIMARY KEY (hour, route_source, route_directory, corroborated))")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS directory_state ("
        "directory TEXT PRIMARY KEY, last_ts TEXT NOT NULL, "
        "last_outcome TEXT NOT NULL, last_answer_ts TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS unresolved_prefixes ("
        "prefix TEXT PRIMARY KEY, count INTEGER NOT NULL, "
        "first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, "
        "example_callsign TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS meta ("
        "key TEXT PRIMARY KEY, value TEXT NOT NULL)")


def _create_heartbeat(conn: sqlite3.Connection) -> None:
    # One row per frame, keyed by a hash of its state directory: the newest
    # cycle, the newest cycle that detected an aircraft and whether the latest
    # one found every position source failing.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS heartbeat ("
        "frame TEXT PRIMARY KEY, last_run TEXT NOT NULL, "
        "last_detection TEXT, source_fault INTEGER NOT NULL)")


_STEPS = (
    sqlite_migrations.Step(1, "create tables", _create_tables),
    sqlite_migrations.Step(2, "create heartbeat", _create_heartbeat),
)

# Frames whose newest cycle is older than this, measured from the newest cycle
# of any frame, no longer count towards a source fault (a removed frame must
# not hold one up).
HEARTBEAT_FAULT_WINDOW = timedelta(minutes=10)


def connect(root: str) -> sqlite3.Connection:
    """Open (creating if needed) `<root>/metrics.db` ready for writing.
    The caller closes it. Autocommit mode: transactions are explicit."""
    os.makedirs(root, exist_ok=True)
    path = metrics_db_path(root)
    conn = sqlite3.connect(
        path, timeout=WRITE_BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=%d" % WRITE_BUSY_TIMEOUT_MS)
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        if str(mode).lower() != "wal":
            sqlite_migrations.enable_wal(conn)
        sqlite_migrations.apply_steps(conn, _STEPS, METRICS_POLICY)
        os.chmod(path, 0o600)
    except BaseException:
        conn.close()
        raise
    return conn


def _hour_of(now_iso: str) -> str | None:
    moment = history_db.instant_or_none(now_iso)
    return None if moment is None else history_db.utc_hour_start(moment)


def _add_requests(conn: sqlite3.Connection, hour: str, now_iso: str, lookups: Sequence[object]) -> None:
    valid = [
        (item[0], item[1]) for item in lookups
        if isinstance(item, (tuple, list)) and len(item) == 2
        and item[0] in history_db.ROUTE_DIRECTORIES
        and item[1] in history_db.ROUTE_LOOKUP_OUTCOMES]
    for directory, outcome in valid:
        conn.execute(
            "INSERT INTO route_requests (hour, directory, outcome, n) VALUES (?, ?, ?, 1) "
            "ON CONFLICT (hour, directory, outcome) DO UPDATE SET n = n + 1",
            (hour, directory, outcome))
    for directory in dict.fromkeys(directory for directory, _ in valid):
        outcomes = [outcome for d, outcome in valid if d == directory]
        answered = now_iso if any(o != "failed" for o in outcomes) else None
        upsert_directory_state(conn, directory, now_iso, outcomes[-1], answered)


def upsert_directory_state(
    conn: sqlite3.Connection, directory: str, ts: str, outcome: str, answered_ts: str | None,
) -> None:
    """Move a directory's last request and last answer forward; an older
    `ts` never overwrites a newer one."""
    conn.execute(
        "INSERT INTO directory_state (directory, last_ts, last_outcome, last_answer_ts) "
        "VALUES (?, ?, ?, ?) ON CONFLICT (directory) DO UPDATE SET "
        "last_outcome = CASE WHEN excluded.last_ts >= last_ts "
        "THEN excluded.last_outcome ELSE last_outcome END, "
        "last_answer_ts = CASE WHEN excluded.last_answer_ts IS NOT NULL "
        "AND (last_answer_ts IS NULL OR excluded.last_answer_ts > last_answer_ts) "
        "THEN excluded.last_answer_ts ELSE last_answer_ts END, "
        "last_ts = MAX(last_ts, excluded.last_ts)",
        (directory, ts, outcome, answered_ts))


def _add_identification(conn: sqlite3.Connection, hour: str, ident: dict[str, object]) -> None:
    conn.execute(
        "INSERT INTO identifications "
        "(hour, route_source, route_directory, corroborated, n) VALUES (?, ?, ?, ?, 1) "
        "ON CONFLICT (hour, route_source, route_directory, corroborated) "
        "DO UPDATE SET n = n + 1",
        (hour, str(ident.get("route_source") or ""),
         str(ident.get("route_directory") or ""), str(ident.get("corroborated"))))


def _note_unresolved(conn: sqlite3.Connection, now_iso: str, prefix: str, example: str) -> None:
    conn.execute(
        "INSERT INTO unresolved_prefixes "
        "(prefix, count, first_seen, last_seen, example_callsign) VALUES (?, 1, ?, ?, ?) "
        "ON CONFLICT (prefix) DO UPDATE SET count = count + 1, "
        "last_seen = MAX(last_seen, excluded.last_seen), "
        "example_callsign = excluded.example_callsign",
        (prefix, now_iso, now_iso, example[:enrich.UNRESOLVED_EXAMPLE_MAX_LEN]))
    excess = conn.execute("SELECT COUNT(*) FROM unresolved_prefixes").fetchone()[0] \
        - enrich.UNRESOLVED_PREFIX_MAX_ENTRIES
    if excess > 0:
        conn.execute(
            "DELETE FROM unresolved_prefixes WHERE prefix IN ("
            "SELECT prefix FROM unresolved_prefixes "
            "ORDER BY count ASC, last_seen ASC, prefix ASC LIMIT ?)", (excess,))


def frame_key(state_dir: str) -> str:
    """The heartbeat key of a frame: a hash of its state directory."""
    return hashlib.sha256(os.path.abspath(state_dir).encode()).hexdigest()[:16]


def _beat(conn: sqlite3.Connection, frame: str, now_iso: str, detected: bool, source_fault: bool) -> None:
    conn.execute(
        "INSERT INTO heartbeat (frame, last_run, last_detection, source_fault) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (frame) DO UPDATE SET "
        "source_fault = CASE WHEN excluded.last_run >= last_run "
        "THEN excluded.source_fault ELSE source_fault END, "
        "last_detection = CASE WHEN excluded.last_detection IS NULL THEN last_detection "
        "WHEN last_detection IS NULL OR excluded.last_detection > last_detection "
        "THEN excluded.last_detection ELSE last_detection END, "
        "last_run = MAX(last_run, excluded.last_run)",
        (frame, now_iso, now_iso if detected else None, int(source_fault)))


def _prune_once_a_day(conn: sqlite3.Connection, now: datetime) -> None:
    today = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_PRUNED_META_KEY,)).fetchone()
    if row is not None and row["value"] >= today:
        return
    cutoff = history_db.utc_text(now - timedelta(days=RETENTION_DAYS))
    conn.execute("DELETE FROM route_requests WHERE hour < ?", (cutoff,))
    conn.execute("DELETE FROM identifications WHERE hour < ?", (cutoff,))
    conn.execute("DELETE FROM heartbeat WHERE last_run < ?", (cutoff,))
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (_PRUNED_META_KEY, today))


def _write(
    conn: sqlite3.Connection, now_iso: str, hour: str, lookups: Sequence[object],
    identification: dict[str, object] | None, unresolved: tuple[str, str] | None,
    resolved_prefix: str | None, beat: tuple[str, bool, bool] | None,
) -> None:
    moment = history_db.instant_or_none(now_iso)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)", (FIRST_WRITE_META_KEY, now_iso))
        if beat is not None:
            _beat(conn, beat[0], now_iso, beat[1], beat[2])
        if lookups:
            _add_requests(conn, hour, now_iso, lookups)
        if identification is not None:
            _add_identification(conn, hour, identification)
        if resolved_prefix:
            conn.execute("DELETE FROM unresolved_prefixes WHERE prefix = ?", (resolved_prefix,))
        if unresolved is not None:
            _note_unresolved(conn, now_iso, unresolved[0], unresolved[1])
        if moment is not None:
            _prune_once_a_day(conn, moment)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def record_cycle(
    root: str,
    now_iso: str,
    lookups: Iterable[object] = (),
    identification: dict[str, object] | None = None,
    unresolved: tuple[str, str] | None = None,
    resolved_prefix: str | None = None,
    frame: str | None = None,
    detected: bool = False,
    source_fault: bool = False,
) -> None:
    """Add one frame cycle to the store. `lookups` are the `(directory,
    outcome)` requests the cycle made; `identification` is set only when the
    cycle recorded a flight (`route_source`, `route_directory`,
    `corroborated`); `unresolved` is `(prefix, example callsign)` of a prefix
    the cycle could not name; `resolved_prefix` one that now resolves.
    `frame` (see `frame_key`) records the cycle in the heartbeat: it ran,
    `detected` an aircraft, and saw `source_fault`.
    Never raises: a fault is logged in one line and the cycle goes on."""
    items = list(lookups)
    if not (items or identification or unresolved or resolved_prefix or frame):
        return
    hour = _hour_of(now_iso)
    if hour is None:
        return
    try:
        conn = connect(root)
        try:
            _write(
                conn, now_iso, hour, items, identification, unresolved, resolved_prefix,
                None if frame is None else (frame, detected, source_fault))
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        print("poll_loop: metrics write failed: %s: %s" % (type(exc).__name__, exc))


# --- Reads (the Console System view) ----------------------------------------
#
# Every reader takes the connection `open_read()` returns, which is None while
# no poll has written yet (nothing to read: an empty answer, not a fault).


def open_read(root: str) -> sqlite3.Connection | None:
    """A read-only connection to `<root>/metrics.db`, or None when the file
    does not exist yet. The caller closes it. A file that cannot be opened
    or read raises `sqlite3.Error`."""
    path = os.path.abspath(metrics_db_path(root))
    if not os.path.exists(path):
        return None
    conn = sqlite3.connect(
        pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=WRITE_BUSY_TIMEOUT_MS / 1000)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=%d" % WRITE_BUSY_TIMEOUT_MS)
        conn.execute("PRAGMA query_only=ON")
    except BaseException:
        conn.close()
        raise
    return conn


def _since_hour(since: datetime) -> str:
    return str(history_db.utc_hour_start(since))


def route_source_counts(conn: sqlite3.Connection | None, since: datetime) -> dict[str | None, int]:
    """`{route_source: flights}` since the hour of `since`; an event without
    a recorded source is counted under None."""
    if conn is None:
        return {}
    rows = conn.execute(
        "SELECT route_source, SUM(n) AS n FROM identifications WHERE hour >= ? "
        "GROUP BY route_source", (_since_hour(since),)).fetchall()
    return {(row["route_source"] or None): row["n"] for row in rows}


def corroboration_counts(conn: sqlite3.Connection | None, since: datetime) -> dict[str, int]:
    """`{"True"|"False"|"None": flights}` since the hour of `since`."""
    if conn is None:
        return {}
    rows = conn.execute(
        "SELECT corroborated, SUM(n) AS n FROM identifications WHERE hour >= ? "
        "GROUP BY corroborated", (_since_hour(since),)).fetchall()
    return {row["corroborated"]: row["n"] for row in rows}


def route_directory_counts(conn: sqlite3.Connection | None, since: datetime) -> dict[str, int]:
    """`{directory: flights}` whose route a directory supplied since the hour
    of `since`, for every known directory."""
    counts = dict.fromkeys(history_db.ROUTE_DIRECTORIES, 0)
    if conn is None:
        return counts
    for row in conn.execute(
            "SELECT route_directory, SUM(n) AS n FROM identifications "
            "WHERE hour >= ? AND route_directory != '' GROUP BY route_directory",
            (_since_hour(since),)):
        if row["route_directory"] in counts:
            counts[row["route_directory"]] = row["n"]
    return counts


def route_directory_stats(conn: sqlite3.Connection | None, since: datetime) -> dict[str, dict[str, Any]]:
    """`{directory: stats}` for every known directory: `lookups`, `found` and
    `failed` requests since the hour of `since`, `last_answer_ts` (the newest
    answered request, else None) and `reachable` (True when the newest
    request was answered, False when it failed, None when there is none)."""
    stats: dict[str, dict[str, Any]] = {
        directory: {
            "lookups": 0, "found": 0, "failed": 0, "last_answer_ts": None, "reachable": None}
        for directory in history_db.ROUTE_DIRECTORIES}
    if conn is None:
        return stats
    for row in conn.execute(
            "SELECT directory, outcome, SUM(n) AS n FROM route_requests WHERE hour >= ? "
            "GROUP BY directory, outcome", (_since_hour(since),)):
        entry = stats.get(row["directory"])
        if entry is None:
            continue
        entry["lookups"] += row["n"]
        if row["outcome"] in ("found", "failed"):
            entry[row["outcome"]] = row["n"]
    for row in conn.execute("SELECT * FROM directory_state"):
        entry = stats.get(row["directory"])
        if entry is not None:
            entry["last_answer_ts"] = row["last_answer_ts"]
            entry["reachable"] = row["last_outcome"] != "failed"
    return stats


def unresolved_rows(conn: sqlite3.Connection | None) -> list[tuple[str, int, str, str, str]]:
    """The unresolved-prefix registry as `(prefix, count, first_seen,
    last_seen, example_callsign)`, most sightings first, then by prefix."""
    if conn is None:
        return []
    return [
        (row["prefix"], row["count"], row["first_seen"], row["last_seen"], row["example_callsign"])
        for row in conn.execute(
            "SELECT * FROM unresolved_prefixes ORDER BY count DESC, prefix ASC")]


def heartbeat(conn: sqlite3.Connection | None) -> dict[str, Any]:
    """What the poll as a whole last did: the newest cycle of any frame
    (`pipeline_ts`), the newest detection (`last_detection`) and whether a
    recently running frame saw every position source fail (`source_fault`).
    Both timestamps are None before any frame has run."""
    empty: dict[str, Any] = {"pipeline_ts": None, "last_detection": None, "source_fault": False}
    if conn is None:
        return empty
    row = conn.execute("SELECT MAX(last_run) AS run, MAX(last_detection) AS det FROM heartbeat").fetchone()
    if row is None or row["run"] is None:
        return empty
    newest = history_db.instant_or_none(row["run"])
    fault = False
    if newest is not None:
        floor = history_db.utc_text(newest - HEARTBEAT_FAULT_WINDOW)
        fault = conn.execute(
            "SELECT 1 FROM heartbeat WHERE source_fault = 1 AND last_run >= ?", (floor,)).fetchone() is not None
    return {"pipeline_ts": row["run"], "last_detection": row["det"], "source_fault": fault}
