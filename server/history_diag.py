# SPDX-License-Identifier: AGPL-3.0-only
"""history.db storage of the X-Diag diagnostics.

Schema step 3 adds the nullable diagnostic columns to `device_health` and
the `device_events` table. Both are strictly additive and idempotent: a
release that knows nothing about them still runs on a migrated file, because
it never names the new columns or the new table.

Every SQL identifier below comes from a fixed tuple (`DIAG_COLUMNS`), never
from input; every value reaches the database as a bound parameter.

Leaf module: stdlib plus `server.sqlite_migrations` and
`server.diag_report`; it must not import `server.history_db`, which imports
this module.
"""
import sqlite3
from typing import Optional

from server import sqlite_migrations
from server.diag_report import DIAG_COLUMN_TYPES, DIAG_COLUMNS

# Diagnostic columns and events are kept this many days.
DIAG_RETENTION_DAYS = 90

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


def latest_diag_row(
    conn: sqlite3.Connection, since: str
) -> Optional[dict[str, object]]:
    """The newest `device_health` row at or after `since` (the stored `ts`
    spelling) with at least one diagnostic column set, as a dict of `ts`
    plus the diagnostic columns, or None."""
    any_set = " OR ".join(name + " IS NOT NULL" for name in DIAG_COLUMNS)
    row = conn.execute(
        "SELECT ts, " + ", ".join(DIAG_COLUMNS) + " FROM device_health "
        "WHERE ts >= ? AND (" + any_set + ") "
        "ORDER BY ts DESC, id DESC LIMIT 1",
        (since,),
    ).fetchone()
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
