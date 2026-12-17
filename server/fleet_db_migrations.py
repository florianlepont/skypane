# SPDX-License-Identifier: AGPL-3.0-only
"""The fleet.db schema steps, their report details and the step table the
shared migration mechanism (`server.sqlite_migrations`) runs, with the base
class of every fleet database error the steps raise.

Leaf module: standard library plus `server.sqlite_migrations`. It must never
import `server.fleet_db`, which imports it and re-exports every name here.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable

from server.sqlite_migrations import Step


class FleetDbError(Exception):
    """Base class for fleet database failures."""


Migration = Callable[[sqlite3.Connection], None]


def _migrate_v1(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE users ("
        " id INTEGER PRIMARY KEY,"
        " email TEXT NOT NULL UNIQUE COLLATE NOCASE,"
        " role TEXT NOT NULL CHECK (role IN ('admin', 'user')),"
        " disabled INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0, 1)),"
        " iss TEXT,"
        " sub TEXT,"
        " created_at TEXT NOT NULL,"
        " UNIQUE (iss, sub))"
    )
    conn.execute(
        "CREATE TABLE locations ("
        " id INTEGER PRIMARY KEY,"
        " name TEXT NOT NULL,"
        " latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),"
        " longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),"
        " timezone TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE devices ("
        " id TEXT PRIMARY KEY,"
        " mac TEXT NOT NULL UNIQUE,"
        " secret_sha256 TEXT NOT NULL,"
        " token TEXT,"
        " hardware_type TEXT NOT NULL,"
        " owner_user_id INTEGER NOT NULL REFERENCES users(id),"
        " location_id INTEGER REFERENCES locations(id),"
        " name TEXT,"
        " state_path TEXT NOT NULL DEFAULT '.',"
        " created_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )


def _migrate_v2(conn: sqlite3.Connection) -> None:
    # Timestamps are integer epoch seconds: lifetime and idle checks are
    # arithmetic. Only the sha256 of the session token is stored.
    conn.execute(
        "CREATE TABLE sessions ("
        " id_hash TEXT PRIMARY KEY,"
        " user_id INTEGER REFERENCES users(id),"
        " principal TEXT NOT NULL CHECK (principal IN ('user', 'legacy-admin')),"
        " created_at INTEGER NOT NULL,"
        " last_seen_at INTEGER NOT NULL,"
        " expires_at INTEGER NOT NULL,"
        " CHECK ((principal = 'user') = (user_id IS NOT NULL)))"
    )
    conn.execute("CREATE INDEX sessions_user ON sessions (user_id)")
    conn.execute("CREATE INDEX sessions_expires ON sessions (expires_at)")


def _migrate_v3(conn: sqlite3.Connection) -> None:
    # Expand-only: a new nullable column and two new tables. Existing
    # locations keep owner NULL (visible to admins only).
    conn.execute(
        "ALTER TABLE locations ADD COLUMN owner_user_id INTEGER REFERENCES users(id)"
    )
    conn.execute(
        "CREATE TABLE pending_devices ("
        " id TEXT PRIMARY KEY CHECK (id GLOB 'p_[0-9a-f][0-9a-f][0-9a-f][0-9a-f]"
        "[0-9a-f][0-9a-f][0-9a-f][0-9a-f]' AND length(id) = 10),"
        " mac TEXT NOT NULL UNIQUE,"
        " secret_sha256 TEXT NOT NULL,"
        " token TEXT,"
        " hardware_type TEXT NOT NULL,"
        " status TEXT NOT NULL DEFAULT 'pending'"
        " CHECK (status IN ('pending', 'retired')),"
        " code_salt TEXT,"
        " code_hash TEXT,"
        " code_expires_at INTEGER,"
        " last_seen_at INTEGER,"
        " battery_mv INTEGER,"
        " fw_version TEXT,"
        " created_at TEXT NOT NULL,"
        " created_by INTEGER,"
        " previous_owner_user_id INTEGER,"
        " previous_device_id TEXT,"
        " previous_state_path TEXT,"
        " previous_name TEXT,"
        " retired_at INTEGER)"
    )
    # No foreign key on the actor: the trail must outlive a user row.
    conn.execute(
        "CREATE TABLE audit_log ("
        " id INTEGER PRIMARY KEY,"
        " ts INTEGER NOT NULL,"
        " actor_user_id INTEGER,"
        " actor_label TEXT NOT NULL,"
        " action TEXT NOT NULL,"
        " target_type TEXT NOT NULL,"
        " target_id TEXT,"
        " outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'failed', 'denied')),"
        " source_ip TEXT,"
        " detail TEXT)"
    )
    conn.execute("CREATE INDEX audit_log_ts ON audit_log (ts DESC, id DESC)")
    for event in ("UPDATE", "DELETE"):
        conn.execute(
            f"CREATE TRIGGER audit_log_no_{event.lower()} BEFORE {event} ON audit_log "
            "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )


def _migrate_v4(conn: sqlite3.Connection) -> None:
    # Expand-only: one new table, one index and two triggers; no existing
    # table or row is touched. A frame owner is never also a co-manager of
    # that frame: the first trigger refuses such a membership row, the second
    # refuses handing ownership to someone who is already a co-manager. The
    # adder has no foreign key so the trail outlives a user row.
    conn.execute(
        "CREATE TABLE device_co_managers ("
        " device_id TEXT NOT NULL REFERENCES devices(id),"
        " user_id INTEGER NOT NULL REFERENCES users(id),"
        " added_by INTEGER,"
        " added_at INTEGER NOT NULL,"
        " PRIMARY KEY (device_id, user_id))"
    )
    conn.execute(
        "CREATE INDEX device_co_managers_user ON device_co_managers (user_id)"
    )
    conn.execute(
        "CREATE TRIGGER device_co_managers_not_owner "
        "BEFORE INSERT ON device_co_managers "
        "WHEN NEW.user_id = (SELECT owner_user_id FROM devices WHERE id = NEW.device_id) "
        "BEGIN SELECT RAISE(ABORT, 'a frame owner cannot be a co-manager'); END"
    )
    conn.execute(
        "CREATE TRIGGER devices_owner_not_co_manager "
        "BEFORE UPDATE OF owner_user_id ON devices "
        "WHEN EXISTS (SELECT 1 FROM device_co_managers "
        "WHERE device_id = NEW.id AND user_id = NEW.owner_user_id) "
        "BEGIN SELECT RAISE(ABORT, 'a co-manager cannot become the frame owner'); END"
    )


_SESSION_COLUMNS = "id_hash, user_id, principal, created_at, last_seen_at, expires_at"


def _copy_user_sessions(conn: sqlite3.Connection) -> None:
    """Copy every 'user' session row, in rowid order, into sessions_new."""
    conn.execute(
        f"INSERT INTO sessions_new ({_SESSION_COLUMNS}) "
        f"SELECT {_SESSION_COLUMNS} FROM sessions WHERE principal = 'user' "
        "ORDER BY rowid"
    )


def _count_rows(conn: sqlite3.Connection, table: str) -> int:
    # `table` is one of two fixed names from this module, never input.
    return int(conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0])


def _migrate_v5(conn: sqlite3.Connection) -> None:
    # Rebuild `sessions` so the principal can only be 'user' and a session
    # always names a user. Runs inside the caller's BEGIN IMMEDIATE, so a
    # failure anywhere (including the checks below) rolls the whole step
    # back and the file stays at schema 4. Rows with the retired
    # 'legacy-admin' principal are expired old-format sessions: they are
    # counted, not copied, and the count is reported.
    # No other table references `sessions`, so the rebuild needs no
    # PRAGMA foreign_keys toggle (which is a no-op inside a transaction
    # anyway); foreign_key_check below proves nothing was left dangling.
    before = _count_rows(conn, "sessions")
    retired = int(conn.execute(
        "SELECT COUNT(*) FROM sessions WHERE principal = 'legacy-admin'"
    ).fetchone()[0])
    conn.execute(
        "CREATE TABLE sessions_new ("
        " id_hash TEXT PRIMARY KEY,"
        " user_id INTEGER NOT NULL REFERENCES users(id),"
        " principal TEXT NOT NULL CHECK (principal = 'user'),"
        " created_at INTEGER NOT NULL,"
        " last_seen_at INTEGER NOT NULL,"
        " expires_at INTEGER NOT NULL)"
    )
    _copy_user_sessions(conn)
    copied = _count_rows(conn, "sessions_new")
    if copied != before - retired:
        raise FleetDbError(
            f"sessions rebuild row count mismatch: {before} rows, "
            f"{retired} retired, {copied} copied"
        )
    conn.execute("DROP TABLE sessions")
    conn.execute("ALTER TABLE sessions_new RENAME TO sessions")
    conn.execute("CREATE INDEX sessions_user ON sessions (user_id)")
    conn.execute("CREATE INDEX sessions_expires ON sessions (expires_at)")
    if _count_rows(conn, "sessions") != copied:
        raise FleetDbError("sessions rebuild row count mismatch after rename")
    if conn.execute("PRAGMA foreign_key_check(sessions)").fetchall():
        raise FleetDbError("sessions rebuild left a dangling user reference")
    if retired:
        print(f"fleet.db schema 5: removed {retired} legacy-admin session row(s)",
              flush=True)


def _impact_v5(conn: sqlite3.Connection) -> str:
    # Report only: how many retired-principal rows the step would remove. A
    # file old enough to lack `sessions` has none.
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sessions'"
    ).fetchone()
    count = 0
    if has_table:
        count = int(conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE principal = 'legacy-admin'"
        ).fetchone()[0])
    return f"rebuilds-table:sessions,removes-legacy-admin-rows:{count}"


def _migrate_v6(conn: sqlite3.Connection) -> None:
    # Expand-only: three nullable columns, no row touched. A prepared frame
    # may carry the SHA-256 of its single-use claim token (the token itself
    # lives only on the frame); the first invited account that signs in with
    # it becomes the owner and the hash is cleared. Users get a first and a
    # last name, empty until the person or the wizard fills them in.
    conn.execute("ALTER TABLE pending_devices ADD COLUMN claim_sha256 TEXT")
    conn.execute("ALTER TABLE users ADD COLUMN first_name TEXT")
    conn.execute("ALTER TABLE users ADD COLUMN last_name TEXT")


# The only label a redacted audit row may carry in place of an address:
# "deleted user #" and the person's numeric id.
DELETED_USER_LABEL_GLOB = "deleted user #[0-9]*"


def _migrate_v7(conn: sqlite3.Connection) -> None:
    # No row is touched. The audit log stays append-only, with one
    # exception: when a person's account is deleted, the rows that name
    # them may have the address replaced by the redaction label (actor
    # label, target id, inside the detail) and the source IP cleared. Every
    # other column must stay as it was, and no row can be deleted.
    conn.execute("DROP TRIGGER audit_log_no_update")
    conn.execute(
        "CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log WHEN NOT ("
        " NEW.id IS OLD.id AND NEW.ts IS OLD.ts"
        " AND NEW.actor_user_id IS OLD.actor_user_id AND NEW.action IS OLD.action"
        " AND NEW.target_type IS OLD.target_type AND NEW.outcome IS OLD.outcome"
        " AND (NEW.actor_label IS OLD.actor_label"
        "      OR NEW.actor_label GLOB '%(glob)s')"
        " AND (NEW.target_id IS OLD.target_id OR NEW.target_id GLOB '%(glob)s')"
        " AND (NEW.source_ip IS OLD.source_ip OR NEW.source_ip IS NULL)"
        " AND (NEW.detail IS OLD.detail OR NEW.detail GLOB '*deleted user #[0-9]*'))"
        " BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        % {"glob": DELETED_USER_LABEL_GLOB}
    )


def _migrate_v8(conn: sqlite3.Connection) -> None:
    # Expand-only: two new tables and two indexes, no existing row touched.
    # `feedback` holds the messages testers send about a frame; `device_id`
    # has no foreign key because the message must outlive a retired or
    # re-paired frame, so the frame name is copied in at send time. Status
    # moves between 'unread', 'read' and 'done'. `feedback_prompts` records,
    # once per person and frame, that the feedback invitation was dismissed
    # or answered. Both tables reference users(id), so deleting a person
    # must delete their rows first.
    conn.execute(
        "CREATE TABLE feedback ("
        " id INTEGER PRIMARY KEY,"
        " user_id INTEGER NOT NULL REFERENCES users(id),"
        " device_id TEXT NOT NULL,"
        " frame_name TEXT NOT NULL,"
        " message TEXT NOT NULL,"
        " state_json TEXT NOT NULL,"
        " status TEXT NOT NULL DEFAULT 'unread'"
        " CHECK (status IN ('unread', 'read', 'done')),"
        " created_at INTEGER NOT NULL,"
        " read_at INTEGER,"
        " done_at INTEGER)"
    )
    conn.execute(
        "CREATE INDEX feedback_created ON feedback (created_at DESC, id DESC)"
    )
    conn.execute("CREATE INDEX feedback_user ON feedback (user_id, created_at)")
    conn.execute(
        "CREATE TABLE feedback_prompts ("
        " user_id INTEGER NOT NULL REFERENCES users(id),"
        " device_id TEXT NOT NULL,"
        " at INTEGER NOT NULL,"
        " PRIMARY KEY (user_id, device_id))"
    )


MIGRATIONS: tuple[Migration, ...] = (
    _migrate_v1, _migrate_v2, _migrate_v3, _migrate_v4, _migrate_v5, _migrate_v6,
    _migrate_v7, _migrate_v8)
SCHEMA_VERSION = len(MIGRATIONS)

# Report text for each step above, in order: a name and what it changes
# (fixed text, or a read-only function of the connection). Words only, no
# spaces, so a report line stays one space-separated record.
_STEP_DETAILS: tuple[tuple[str, str | Callable[[sqlite3.Connection], str]], ...] = (
    ("initial-schema", "creates-tables:users,locations,devices,meta"),
    ("sessions", "creates-table:sessions,indexes:2"),
    ("pending-devices-and-owned-locations",
     "adds-column:locations.owner_user_id,creates-tables:pending_devices,audit_log,"
     "index:1,triggers:2"),
    ("device-co-managers", "creates-table:device_co_managers,index:1,triggers:2"),
    ("sessions-user-principal-only", _impact_v5),
    ("claim-token-and-names",
     "adds-columns:pending_devices.claim_sha256,users.first_name,users.last_name"),
    ("audit-redaction-of-deleted-users", "replaces-trigger:audit_log_no_update"),
    ("feedback-and-prompts", "creates-tables:feedback,feedback_prompts,indexes:2"),
)


def _fixed_impact(text: str) -> Callable[[sqlite3.Connection], str]:
    def impact(_conn: sqlite3.Connection) -> str:
        return text

    return impact


def _steps_for(migrations: tuple[Migration, ...]) -> tuple[Step, ...]:
    """Number each plain step function by its position, 1-based."""
    named = migrations is MIGRATIONS
    steps = []
    for index, migration in enumerate(migrations):
        name, impact = _STEP_DETAILS[index] if named else (f"step-{index + 1}", "unknown")
        steps.append(Step(
            index + 1, name, migration,
            impact if callable(impact) else _fixed_impact(impact)))
    return tuple(steps)


FLEET_STEPS: tuple[Step, ...] = _steps_for(MIGRATIONS)
