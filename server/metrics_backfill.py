# SPDX-License-Identifier: AGPL-3.0-only
"""One-time fill of the server-level metrics store from what each frame's own
`history.db` and `poll_state.json` already hold.

The poll adds to `metrics.db` from the release that introduced it on; this
module carries the older rows over, once per frame, so the System view does
not start empty. It reads only rows stamped before the store's first poll
write (`first_write`), so a row is never counted twice, and it writes a frame's
rows together with that frame's done marker in one transaction: running it
again changes nothing, and a run that stopped half way leaves the frames it
did not finish to the next run. A frame whose database cannot be read is
logged and tried again next time. The marker is a hash of the frame id: the
store itself holds no frame id.

Counts of unresolved prefixes come from each frame's registry, which keeps no
per-sighting time: an entry last seen after `first_write` is carried over as
one sighting, since the poll has already counted its newer ones.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timedelta

import server.device_dirs as device_dirs
import server.history_db as history_db
import server.metrics_store as metrics_store
import server.plane.enrich as enrich
import server.state_store as state_store

_MARKER_PREFIX = "backfilled:"
_LIVE_LAYOUT_ID = "."


def _marker(frame_id: str) -> str:
    return _MARKER_PREFIX + hashlib.sha256(frame_id.encode()).hexdigest()[:16]


def _frames(root: str) -> list[tuple[str, str]]:
    """`(id, state directory)` of every frame with a state directory under
    `root`: the ones in `devices/` and, while it exists, the root's own."""
    found = []
    if os.path.exists(history_db.history_db_path(root)):
        found.append((_LIVE_LAYOUT_ID, root))
    devices = os.path.join(root, device_dirs.DEVICES_DIRNAME)
    try:
        names = sorted(os.listdir(devices))
    except OSError:
        names = []
    for name in names:
        if device_dirs.is_valid_device_id(name):
            found.append((name, os.path.join(devices, name)))
    return found


def _before(ts: object, cutoff: datetime) -> datetime | None:
    moment = history_db.instant_or_none(ts) if isinstance(ts, str) else None
    return moment if moment is not None and moment < cutoff else None


def _read_history(state_dir: str, since: str, cutoff: datetime) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    conn = history_db._open_read_only(state_dir)
    try:
        # A database already brought to the current schema no longer has the
        # per-frame request table: its requests were carried over earlier or,
        # on a fresh install, never existed.
        has_lookups = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='route_lookups'").fetchone()
        lookups = conn.execute(
            "SELECT ts, directory, outcome FROM route_lookups WHERE ts >= ? ORDER BY ts, id",
            (since,)).fetchall() if has_lookups else []
        events = conn.execute(
            "SELECT ts, route_source, route_directory, corroborated FROM runway_events "
            "WHERE ts >= ?", (since,)).fetchall()
    finally:
        conn.close()
    return (
        [row for row in lookups if _before(row[0], cutoff)],
        [row for row in events if _before(row[0], cutoff)])


def _hour(ts: str) -> str:
    moment = history_db.instant_or_none(ts)
    return history_db.utc_hour_start(moment) if moment is not None else ts


def _write_lookups(conn: sqlite3.Connection, lookups: list[sqlite3.Row]) -> None:
    for ts, directory, outcome in lookups:
        if directory not in history_db.ROUTE_DIRECTORIES or outcome not in history_db.ROUTE_LOOKUP_OUTCOMES:
            continue
        conn.execute(
            "INSERT INTO route_requests (hour, directory, outcome, n) VALUES (?, ?, ?, 1) "
            "ON CONFLICT (hour, directory, outcome) DO UPDATE SET n = n + 1",
            (_hour(ts), directory, outcome))
        metrics_store.upsert_directory_state(
            conn, directory, ts, outcome, None if outcome == "failed" else ts)


def _write_events(conn: sqlite3.Connection, events: list[sqlite3.Row]) -> None:
    for ts, route_source, route_directory, corroborated in events:
        conn.execute(
            "INSERT INTO identifications "
            "(hour, route_source, route_directory, corroborated, n) VALUES (?, ?, ?, ?, 1) "
            "ON CONFLICT (hour, route_source, route_directory, corroborated) DO UPDATE SET n = n + 1",
            (_hour(ts), route_source or "", route_directory or "", str(corroborated)))


def _write_registry(conn: sqlite3.Connection, state_dir: str, first_write: datetime) -> None:
    registry = state_store.load_poll_state(state_dir).get("unresolved_prefixes")
    if not isinstance(registry, dict):
        return
    for prefix, entry in registry.items():
        count = entry.get("count") if isinstance(entry, dict) else None
        if not isinstance(prefix, str) or not isinstance(count, int) or isinstance(count, bool):
            continue
        first = str(entry.get("first_seen") or "")
        last = str(entry.get("last_seen") or "")
        if not first or not last:
            continue
        if _before(last, first_write) is None:
            count = 1
        conn.execute(
            "INSERT INTO unresolved_prefixes "
            "(prefix, count, first_seen, last_seen, example_callsign) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (prefix) DO UPDATE SET count = count + excluded.count, "
            "first_seen = MIN(first_seen, excluded.first_seen), "
            "last_seen = MAX(last_seen, excluded.last_seen)",
            (prefix, max(count, 1), first, last,
             str(entry.get("example_callsign") or "")[:enrich.UNRESOLVED_EXAMPLE_MAX_LEN]))


def _first_write(conn: sqlite3.Connection) -> datetime | None:
    conn.execute(
        "INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)",
        (metrics_store.FIRST_WRITE_META_KEY, history_db.utc_now_iso()))
    row = conn.execute(
        "SELECT value FROM meta WHERE key = ?", (metrics_store.FIRST_WRITE_META_KEY,)).fetchone()
    moment: datetime | None = history_db.instant_or_none(row["value"])
    return moment


def _backfill_frame(conn: sqlite3.Connection, frame_id: str, state_dir: str) -> None:
    marker = _marker(frame_id)
    if conn.execute("SELECT 1 FROM meta WHERE key = ?", (marker,)).fetchone():
        return
    cutoff = _first_write(conn)
    if cutoff is None:
        return
    since = history_db.utc_text(cutoff - timedelta(days=metrics_store.RETENTION_DAYS))
    lookups, events = _read_history(state_dir, since, cutoff)
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM meta WHERE key = ?", (marker,)).fetchone():
            conn.execute("COMMIT")
            return
        _write_lookups(conn, lookups)
        _write_events(conn, events)
        _write_registry(conn, state_dir, cutoff)
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?)", (marker, "1"))
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def backfill_missing(root: str) -> None:
    """Carry every frame's older data into the store, frames already done
    skipped. Never raises: a fault is logged and the poll goes on."""
    try:
        frames = _frames(root)
        if not frames:
            return
        conn = metrics_store.connect(root)
        try:
            for frame_id, state_dir in frames:
                try:
                    _backfill_frame(conn, frame_id, state_dir)
                except (sqlite3.Error, OSError) as exc:
                    print("poll_loop: metrics back-fill skipped a frame: %s: %s" % (type(exc).__name__, exc))
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        print("poll_loop: metrics back-fill failed: %s: %s" % (type(exc).__name__, exc))
