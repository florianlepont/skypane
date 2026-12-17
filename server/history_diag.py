# SPDX-License-Identifier: AGPL-3.0-only
"""history.db storage of the X-Diag diagnostics.

Schema step 3 adds the nullable diagnostic columns to `device_health` and
the `device_events` table. Both are strictly additive and idempotent: a
release that knows nothing about them still runs on a migrated file, because
it never names the new columns or the new table.

Every SQL identifier below comes from a fixed tuple (`DIAG_COLUMNS`), never
from input; every value reaches the database as a bound parameter.

Leaf module: stdlib plus `server.sqlite_migrations`, `server.diag_report`
and `server.update_result`; it must not import `server.history_db`, which
imports this module.
"""
import sqlite3
from typing import Optional

from server import sqlite_migrations, update_result
from server.diag_report import DIAG_COLUMN_TYPES, DIAG_COLUMNS, DiagReport

# Diagnostic columns and events are kept this many days.
DIAG_RETENTION_DAYS = 90

# The four kinds of row in `device_events`: a crash and a failed wake come
# from X-Diag, an installed or failed update from X-Ota-Result.
EVENT_CRASH = "crash"
EVENT_FAILED_WAKE = "failed_wake"
EVENT_UPDATE_OK = "update_ok"
EVENT_UPDATE_FAILED = "update_failed"

# The kinds X-Diag stores, the only ones `recent_events` returns: its
# readers list failed wakes and crashes and must not lose them to update
# events under the cap.
DIAG_EVENT_KINDS = (EVENT_CRASH, EVENT_FAILED_WAKE)

# The event kind of each `update_result.kind_for` answer.
_UPDATE_EVENT_KINDS = {
    update_result.DONE: EVENT_UPDATE_OK,
    update_result.FAILED: EVENT_UPDATE_FAILED,
}

# Default size of the event list the readers return.
EVENTS_LIMIT = 20

# SQL condition: at least one diagnostic column is set (identifiers come
# from `DIAG_COLUMNS`, never from input).
_ANY_DIAG_SET = " OR ".join(name + " IS NOT NULL" for name in DIAG_COLUMNS)

# Meta key counting the X-Diag headers dropped for breaking a grammar rule.
META_DIAG_DROPPED = "diag_dropped"


def apply_diag_schema(conn: sqlite3.Connection) -> None:
    """Create `device_events` and add the diagnostic columns of
    `device_health`; idempotent and safe while another process uses the
    file."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS device_events ("
        "id INTEGER PRIMARY KEY, "
        "ts TEXT NOT NULL, "
        "day TEXT NOT NULL, "
        "kind TEXT NOT NULL, "
        "code TEXT NOT NULL, "
        "value INTEGER NOT NULL, "
        "extra INTEGER NOT NULL DEFAULT 0"
        ")"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_device_events_key "
        "ON device_events(day, kind, code, value, extra)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_device_events_ts ON device_events(ts)"
    )
    for column in DIAG_COLUMNS:
        sqlite_migrations.add_column_if_missing(
            conn, "device_health", column, DIAG_COLUMN_TYPES[column])


def diag_schema_impact(conn: sqlite3.Connection) -> str:
    """What `apply_diag_schema` would still change in `conn`'s file, as
    counts (read-only, used by the schema report)."""
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' "
        "AND name='device_events'").fetchone()
    present = {row[1] for row in conn.execute(
        "PRAGMA table_info(device_health)")}
    missing = sum(1 for column in DIAG_COLUMNS if column not in present)
    return "creates-tables:%d,adds-columns:%d" % (
        0 if table else 1, missing)


def store_diag_columns(
    conn: sqlite3.Connection, row_id: int, columns: dict[str, int | str]
) -> None:
    """Write the diagnostic `columns` of one `device_health` row. A column
    that is not in `DIAG_COLUMNS` is ignored; an absent one stays NULL. The
    caller commits."""
    names = [name for name in DIAG_COLUMNS if name in columns]
    if not names:
        return
    assignments = ", ".join(name + " = ?" for name in names)
    conn.execute(
        "UPDATE device_health SET " + assignments + " WHERE id = ?",
        tuple(columns[name] for name in names) + (row_id,),
    )


def _events_of(report: DiagReport) -> list[tuple[str, str, int, int]]:
    """The `(kind, code, value, extra)` rows one report stands for: one
    crash row when the report names a crash stage other than `none` (value
    the reset reason, extra the reset count, 0 when absent) and one
    failed-wake row per ring entry (value the backoff count). At most five,
    by the grammar."""
    rows: list[tuple[str, str, int, int]] = []
    stage = report.columns.get("diag_crash_stage")
    if isinstance(stage, str) and stage != "none":
        reason = report.columns.get("diag_reset_reason")
        count = report.columns.get("diag_reset_count")
        rows.append((
            EVENT_CRASH, stage,
            reason if isinstance(reason, int) else 0,
            count if isinstance(count, int) else 0,
        ))
    for step, backoff in report.failed_wakes:
        rows.append((EVENT_FAILED_WAKE, step, backoff, 0))
    return rows


def store_events(conn: sqlite3.Connection, ts: str, report: DiagReport) -> None:
    """Store the events of one valid report, stamped `ts`. The unique index
    on `(day, kind, code, value, extra)` makes a repeat of an event within
    one UTC day (`day` is the first ten characters of `ts`) a no-op, so a
    ring the firmware never clears adds nothing after its first report that
    day. Independent of whether the wake's `device_health` row was inserted.
    The caller commits."""
    day = ts[:10]
    for kind, code, value, extra in _events_of(report):
        conn.execute(
            "INSERT OR IGNORE INTO device_events "
            "(ts, day, kind, code, value, extra) VALUES (?, ?, ?, ?, ?, ?)",
            (ts, day, kind, code, value, extra),
        )


def store_update_event(
    conn: sqlite3.Connection, ts: str, token: str, version: str
) -> None:
    """Store what one X-Ota-Result reports, stamped `ts`: an `update_ok`
    row for an installed release, an `update_failed` row for a rollback or
    any counted failure, nothing for a trial boot or a deferral. `code` is
    the version, `value` and `extra` 0, so the unique key makes the same
    result for the same version re-sent within one UTC day a no-op. The
    caller passes only a header that passed the device server's grammar
    and commits."""
    kind = _UPDATE_EVENT_KINDS.get(update_result.kind_for(token) or "")
    if kind is None:
        return
    conn.execute(
        "INSERT OR IGNORE INTO device_events "
        "(ts, day, kind, code, value, extra) VALUES (?, ?, ?, ?, 0, 0)",
        (ts, ts[:10], kind, version),
    )


def count_events(
    conn: sqlite3.Connection, kind: str, since: str, until: str
) -> int:
    """How many events of `kind` have `since <= ts < until` (both in the
    stored `ts` spelling); 0 on a file that has no `device_events` table
    yet. Not capped, unlike `recent_events`."""
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM device_events "
            "WHERE kind = ? AND ts >= ? AND ts < ?",
            (kind, since, until),
        ).fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0])


def events_in(
    conn: sqlite3.Connection, kinds: tuple[str, ...], since: str, until: str
) -> list[tuple[str, str, str, int, int]]:
    """The events of the given `kinds` with `since <= ts < until`, oldest
    first, as `(ts, kind, code, value, extra)` tuples; empty for no kinds or
    a file that has no `device_events` table yet."""
    if not kinds:
        return []
    marks = ", ".join("?" * len(kinds))
    try:
        rows = conn.execute(
            "SELECT ts, kind, code, value, extra FROM device_events "
            "WHERE kind IN (" + marks + ") AND ts >= ? AND ts < ? "
            "ORDER BY ts, id",
            tuple(kinds) + (since, until),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [(str(r[0]), str(r[1]), str(r[2]), int(r[3]), int(r[4])) for r in rows]


def recent_events(
    conn: sqlite3.Connection, since: str, limit: int = EVENTS_LIMIT
) -> list[dict[str, object]]:
    """The crash and failed-wake events at or after `since` (the stored
    `ts` spelling), newest first, at most `limit`, as dicts of `ts`, `kind`,
    `code`, `value` and `extra`. Empty on a file that has no
    `device_events` table yet."""
    try:
        rows = conn.execute(
            "SELECT ts, kind, code, value, extra FROM device_events "
            "WHERE kind IN (?, ?) AND ts >= ? "
            "ORDER BY ts DESC, id DESC LIMIT ?",
            DIAG_EVENT_KINDS + (since, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [
        {"ts": row[0], "kind": row[1], "code": row[2],
         "value": row[3], "extra": row[4]}
        for row in rows
    ]


def report_count(conn: sqlite3.Connection, since: str) -> int:
    """How many `device_health` rows at or after `since` carry at least one
    diagnostic column; 0 on a file that is not migrated yet."""
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM device_health WHERE ts >= ? AND ("
            + _ANY_DIAG_SET + ")",
            (since,),
        ).fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0])


def latest_diag_row(
    conn: sqlite3.Connection, since: str
) -> Optional[dict[str, object]]:
    """The newest `device_health` row at or after `since` (the stored `ts`
    spelling) with at least one diagnostic column set, as a dict of `ts`
    plus the diagnostic columns, or None."""
    try:
        row = conn.execute(
            "SELECT ts, " + ", ".join(DIAG_COLUMNS) + " FROM device_health "
            "WHERE ts >= ? AND (" + _ANY_DIAG_SET + ") "
            "ORDER BY ts DESC, id DESC LIMIT 1",
            (since,),
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    if row is None:
        return None
    return dict(zip(("ts",) + DIAG_COLUMNS, tuple(row)))


def record_dropped(conn: sqlite3.Connection, ts: str) -> None:
    """Count one dropped X-Diag header: the `meta` row `diag_dropped` holds
    the count as text and `updated_at` the time of the latest drop. One
    upsert adds one in the database, so concurrent writers cannot lose a
    count. The caller commits."""
    conn.execute(
        "INSERT INTO meta (key, value, updated_at) VALUES (?, '1', ?) "
        "ON CONFLICT(key) DO UPDATE SET "
        "value = CAST(CAST(meta.value AS INTEGER) + 1 AS TEXT), "
        "updated_at = excluded.updated_at",
        (META_DIAG_DROPPED, ts),
    )


def dropped_count(conn: sqlite3.Connection) -> tuple[int, Optional[str]]:
    """How many X-Diag headers were dropped and when the latest was, or
    `(0, None)` when none was."""
    row = conn.execute(
        "SELECT value, updated_at FROM meta WHERE key = ?",
        (META_DIAG_DROPPED,),
    ).fetchone()
    if row is None:
        return (0, None)
    try:
        return (int(row[0]), str(row[1]))
    except ValueError:
        return (0, None)
