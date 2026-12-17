#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Fleet database: users, roles, locations and devices in one SQLite file.

Leaf module: stdlib plus `server.hardware`, `server.atomic_io`,
`server.device_dirs`, `server.sqlite_migrations` and
`server.fleet_db_migrations` (the schema steps, re-exported here). It must
never import the companion, the poll loop, or the byos server.

Invariants:
- Every device has exactly one owner: `devices.owner_user_id` is NOT NULL
  and references `users(id)`. Foreign keys are enforced per connection
  (SQLite does not persist the setting), so every connection helper here
  turns them on. Nothing cascades and there is no user-delete API:
  disabling a user never orphans a device.
- A user's role lives only in `users.role` and is read only through
  `get_user_role`.
- The schema moves forward by `PRAGMA user_version` steps, each applied in
  one transaction together with the version bump. A database newer than
  this code is refused and never written.
- The file is created mode 0600 before SQLite touches it, so the -wal and
  -shm files derived from it are never wider than 0600 either.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import sqlite3
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

from server import atomic_io, device_dirs, hardware, sqlite_migrations
from server.fleet_db_migrations import (  # noqa: F401
    FLEET_STEPS,
    MIGRATIONS,
    SCHEMA_VERSION,
    FleetDbError,
    Migration,
    _copy_user_sessions,
    _count_rows,
    _fixed_impact,
    _impact_v5,
    _migrate_v1,
    _migrate_v2,
    _migrate_v3,
    _migrate_v4,
    _migrate_v5,
    _SESSION_COLUMNS,
    _STEP_DETAILS,
    _steps_for,
)
from server.sqlite_migrations import Policy

FLEET_DB_FILENAME = "fleet.db"
FLEET_STATUS_FILENAME = "fleet_status.json"

META_MIGRATED = "migrated_v1"
META_BOOTSTRAP_OWNER = "bootstrap_owner_user_id"

# "absent": no fleet.db or not yet migrated (a normal pre-deploy state).
# "fault": the file exists but is unreadable, corrupt, or newer than this code.
STATUS_OK = "ok"
STATUS_ABSENT = "absent"
STATUS_FAULT = "fault"

ROLES = ("admin", "user")

# The one MAC form every module checks against: six lowercase hex byte pairs
# joined by colons. Test it with `is_mac` (a full match): `re.match` with a `$`
# anchor would also pass a value that ends in a newline.
MAC_RE = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+$")
# Leading characters of a secret hash shown in listings; never the full hash.
_SECRET_PREFIX_LEN = 12


class FleetDbAbsent(FleetDbError):
    """fleet.db does not exist."""


class FleetDbTooNew(FleetDbError):
    """The database schema is newer than this code understands."""


class LastAdminError(FleetDbError):
    """The change would leave no active admin."""


class SelfActionError(FleetDbError):
    """A user may not demote or disable themselves."""


class UserOwnsFrame(FleetDbError):
    """The user still owns a frame, so the person cannot be deleted.
    `frame_name` is the frame's name, or its id when it has none."""

    def __init__(self, frame_name: str) -> None:
        super().__init__("user still owns a frame")
        self.frame_name = frame_name


class UnknownDevice(FleetDbError):
    """No frame has the given id."""


class IneligibleUser(FleetDbError):
    """The user cannot be added as a co-manager of the frame."""


class AlreadyCoManager(FleetDbError):
    """The user already co-manages the frame."""


FLEET_POLICY = Policy(
    locking="immediate", newer="refuse", error=FleetDbTooNew, label="fleet.db"
)


def utc_now_iso() -> str:
    """Timezone-aware UTC ISO-8601 string at seconds precision."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fleet_db_path(state_dir: str) -> str:
    return os.path.join(state_dir, FLEET_DB_FILENAME)


def schema_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0])


def _apply_pragmas(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    sqlite_migrations.set_busy_timeout(conn)
    # Per connection: SQLite does not persist this setting in the file.
    conn.execute("PRAGMA foreign_keys=ON")


def _refuse_if_too_new(conn: sqlite3.Connection) -> None:
    sqlite_migrations.refuse_if_newer(conn, FLEET_STEPS, FLEET_POLICY)


def migrate_schema(
    conn: sqlite3.Connection,
    migrations: tuple[Migration, ...] = MIGRATIONS,
) -> None:
    """Apply pending steps, each atomically with its version bump."""
    sqlite_migrations.apply_steps(conn, _steps_for(migrations), FLEET_POLICY)


def connect(
    state_dir: str, create: bool = True, timeout: float = 5.0
) -> sqlite3.Connection:
    """Open (and migrate) fleet.db, creating it mode 0600 when allowed."""
    path = fleet_db_path(state_dir)
    if not os.path.exists(path):
        if not create:
            raise FleetDbAbsent(path)
        fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
    conn = sqlite3.connect(path, timeout=timeout, isolation_level=None)
    try:
        _apply_pragmas(conn)
        # Checked before the journal mode is touched so a too-new file is
        # never written.
        _refuse_if_too_new(conn)
        sqlite_migrations.enable_wal(conn)
        migrate_schema(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def connect_readonly(state_dir: str, immutable: bool = False) -> sqlite3.Connection:
    """Read-only handle; never creates and never migrates.

    `immutable` skips locking and the WAL side files, which is the only way
    to read a database inside a directory that cannot be written. It is for
    that degraded case only: concurrent writers would go unseen.
    """
    path = fleet_db_path(state_dir)
    if not os.path.exists(path):
        raise FleetDbAbsent(path)
    uri = Path(os.path.abspath(path)).as_uri() + "?mode=ro"
    if immutable:
        uri += "&immutable=1"
    conn = sqlite3.connect(uri, uri=True, isolation_level=None)
    try:
        _apply_pragmas(conn)
        _refuse_if_too_new(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def _state_dir_writable(state_dir: str) -> bool:
    return os.access(state_dir, os.W_OK)


def _wal_has_pending_data(state_dir: str) -> bool:
    """Whether the write-ahead log holds data not yet merged into the main
    file. A log that cannot be inspected counts as pending.
    """
    try:
        return os.path.getsize(fleet_db_path(state_dir) + "-wal") > 0
    except FileNotFoundError:
        return False
    except OSError:
        return True


def connect_readonly_fallback(state_dir: str) -> sqlite3.Connection | None:
    """The degraded read for a state directory that cannot be written, or
    None when the caller should surface the original connect error: the
    directory is writable, or a pending write-ahead log means an immutable
    read would skip revocations and demotions and serve a revoked session.
    Prints one line (no secrets) whenever it engages or refuses.
    """
    if _state_dir_writable(state_dir):
        return None
    if _wal_has_pending_data(state_dir):
        print("companion: fleet.db read-only fallback refused: "
              "write-ahead log has unmerged data", flush=True)
        return None
    print("companion: fleet.db state directory is not writable; "
          "reading sessions from the main file only", flush=True)
    return connect_readonly(state_dir, immutable=True)


def connect_memory() -> sqlite3.Connection:
    """Fully migrated in-memory database for dry runs."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    _apply_pragmas(conn)
    migrate_schema(conn)
    return conn


@contextlib.contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT, or ROLLBACK when the body raises."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


@contextlib.contextmanager
def _atomic(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Join the caller's transaction, or open one when none is active, so a
    check-then-write helper is never run without the write lock held.
    """
    if conn.in_transaction:
        yield conn
        return
    with transaction(conn):
        yield conn


def meta_get(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else str(row["value"])


def meta_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


# An instant with seconds precision, UTC only: a `Z` or `+00:00` suffix.
INSTANT_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|\+00:00)$"
)


def parse_instant(text: str) -> datetime | None:
    """The aware UTC instant for a strict `...Z` or `...+00:00` text, or None."""
    if INSTANT_RE.fullmatch(text) is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc)


def format_instant(moment: datetime) -> str:
    """The stored form of an instant: `YYYY-MM-DDTHH:MM:SSZ` in UTC."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_status(state_dir: str) -> dict[str, str] | None:
    """The status document, or None when absent or malformed."""
    path = os.path.join(state_dir, FLEET_STATUS_FILENAME)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    out: dict[str, str] = {}
    for key in ("state", "detail", "updated_at"):
        value = doc.get(key)
        if not isinstance(value, str):
            return None
        out[key] = value
    return out


def write_status(state_dir: str, state: str, detail: str = "") -> None:
    """Record the fleet.db state; skips the write when nothing changed."""
    current = read_status(state_dir)
    if current is not None and current["state"] == state and current["detail"] == detail:
        return
    doc = {"state": state, "detail": detail, "updated_at": utc_now_iso()}
    atomic_io.atomic_write(
        os.path.join(state_dir, FLEET_STATUS_FILENAME),
        json.dumps(doc, sort_keys=True) + "\n",
    )


# ---- users -----------------------------------------------------------


def normalize_email(value: str) -> str:
    """Lowercase and shape-check an email; raises ValueError."""
    email = value.strip().lower()
    if not _EMAIL_RE.match(email):
        raise ValueError(f"invalid email: {value!r}")
    return email


def add_user(
    conn: sqlite3.Connection,
    email: str,
    role: str,
    disabled: bool = False,
    iss: str | None = None,
    sub: str | None = None,
) -> int:
    """Insert a user and return its id; duplicates raise IntegrityError."""
    if role not in ROLES:
        raise ValueError(f"invalid role: {role!r}")
    cur = conn.execute(
        "INSERT INTO users (email, role, disabled, iss, sub, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (normalize_email(email), role, 1 if disabled else 0, iss, sub, utc_now_iso()),
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def get_user_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM users WHERE email = ?", (normalize_email(email),)
    ).fetchone()
    return row


def list_users(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM users ORDER BY id"))


def _remove_owned_co_managers(
    conn: sqlite3.Connection, user_id: int, actor: AuditActor
) -> None:
    """Clear and audit the co-managers of every frame the user owns.

    Runs inside the caller's transaction; one audit row per removed user.
    """
    owned = [
        str(r["id"]) for r in conn.execute(
            "SELECT id FROM devices WHERE owner_user_id = ? ORDER BY id", (user_id,)
        )
    ]
    for device_id in owned:
        removed = clear_co_managers(conn, device_id)
        audit_co_manager_removals(conn, actor, device_id, removed, "owner_disabled")


def set_user_disabled(
    conn: sqlite3.Connection,
    email: str,
    disabled: bool,
    actor: AuditActor | None = None,
) -> bool:
    """Disable or enable a user by e-mail; no sessions, no guards.

    Disabling an enabled user also removes the co-managers of the frames
    they own (audited); re-enabling restores nothing.
    """
    with _atomic(conn):
        row = conn.execute(
            "SELECT id, disabled FROM users WHERE email = ?", (normalize_email(email),)
        ).fetchone()
        if row is None:
            return False
        conn.execute(
            "UPDATE users SET disabled = ? WHERE id = ?",
            (1 if disabled else 0, row["id"]),
        )
        if disabled and not row["disabled"]:
            _remove_owned_co_managers(
                conn, int(row["id"]), actor or AuditActor(None, "system", None)
            )
        return True


def get_user_role(conn: sqlite3.Connection, user_id: int) -> str | None:
    """The stored role of a user, or None for an unknown id.

    This is the only role reader. The role comes from the local row alone;
    it is never derived from an issuer claim or a request header.
    """
    row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    return None if row is None else str(row["role"])


def get_user_id_by_normalized_email(
    conn: sqlite3.Connection, normalized: str
) -> int | None:
    """The id of the user stored under `normalized` (an e-mail already passed
    through `normalize_email`), or None for an unknown address."""
    row = conn.execute("SELECT id FROM users WHERE email = ?", (normalized,)).fetchone()
    return None if row is None else int(row["id"])


def get_user_email(conn: sqlite3.Connection, user_id: int) -> str | None:
    """The stored e-mail of a user, or None for an unknown id."""
    row = conn.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
    return None if row is None else str(row["email"])


def get_user_disabled(conn: sqlite3.Connection, user_id: int) -> bool | None:
    """Whether a user is disabled, or None for an unknown id."""
    row = conn.execute("SELECT disabled FROM users WHERE id = ?", (user_id,)).fetchone()
    return None if row is None else bool(row["disabled"])


def get_user_account(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    """A user's id, e-mail, role, disabled flag and identity link (iss, sub),
    or None for an unknown id."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT id, email, role, disabled, iss, sub FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    return row


def get_user_emails(conn: sqlite3.Connection, user_ids: Sequence[int]) -> dict[int, str]:
    """{user id: e-mail} for the ids that exist; unknown ids are absent."""
    marks = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"SELECT id, email FROM users WHERE id IN ({marks})", list(user_ids)
    ).fetchall()
    return {int(row["id"]): str(row["email"]) for row in rows}


# A first or last name: at most this many characters after trimming; any
# control character (a line break included) is refused.
NAME_MAX_CHARS = 60


def clean_name(value: str) -> str | None:
    """`value` trimmed, or None when it is empty after trimming. Raises
    ValueError for a name that is too long or holds a control character."""
    text = value.strip()
    if not text:
        return None
    if len(text) > NAME_MAX_CHARS:
        raise ValueError("name too long")
    if any(ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0 for c in text):
        raise ValueError("name holds a control character")
    return text


def set_user_names(
    conn: sqlite3.Connection, user_id: int, first_name: str, last_name: str
) -> bool:
    """Store a user's first and last name (each trimmed, empty stored as
    NULL). False for an unknown id; ValueError for an invalid name."""
    first, last = clean_name(first_name), clean_name(last_name)
    cur = conn.execute(
        "UPDATE users SET first_name = ?, last_name = ? WHERE id = ?",
        (first, last, user_id),
    )
    return cur.rowcount == 1


def set_user_email(conn: sqlite3.Connection, user_id: int, email: str) -> bool:
    """Store a user's new address (normalised). False for an unknown id;
    ValueError for a malformed address; sqlite3.IntegrityError when another
    user has it."""
    cur = conn.execute(
        "UPDATE users SET email = ? WHERE id = ?", (normalize_email(email), user_id)
    )
    return cur.rowcount == 1


def get_user_names(conn: sqlite3.Connection, user_id: int) -> tuple[str, str] | None:
    """(first name, last name) of a user, "" for a missing one; None for an
    unknown id."""
    row = conn.execute(
        "SELECT first_name, last_name FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return None
    return (row["first_name"] or "", row["last_name"] or "")


def count_active_admins(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT count(*) FROM users WHERE role = 'admin' AND disabled = 0"
    ).fetchone()
    return int(row[0])


def _is_active_admin(conn: sqlite3.Connection, user_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM users WHERE id = ? AND role = 'admin' AND disabled = 0",
        (user_id,),
    ).fetchone() is not None


def set_user_role_guarded(
    conn: sqlite3.Connection, actor_user_id: int | None, target_user_id: int, role: str
) -> bool:
    """Change a role; False for an unknown user.

    Raises SelfActionError when an actor demotes themselves and
    LastAdminError when the target is the only active admin. The count and
    the write share one transaction.
    """
    if role not in ROLES:
        raise ValueError(f"invalid role: {role!r}")
    with _atomic(conn):
        if role != "admin":
            if actor_user_id is not None and actor_user_id == target_user_id:
                raise SelfActionError("cannot demote yourself")
            if _is_active_admin(conn, target_user_id) and count_active_admins(conn) <= 1:
                raise LastAdminError("cannot demote the last active admin")
        cur = conn.execute(
            "UPDATE users SET role = ? WHERE id = ?", (role, target_user_id)
        )
        return cur.rowcount > 0


def set_user_disabled_guarded(
    conn: sqlite3.Connection,
    actor_user_id: int | None,
    target_user_id: int,
    disabled: bool,
    actor: AuditActor | None = None,
) -> bool:
    """Disable or re-enable a user; False for an unknown user.

    Disabling deletes the user's sessions in the same transaction (this
    module is a leaf and cannot call the session store). It also removes the
    co-managers of the frames the user owns, audited once per removed user
    under `actor`; re-enabling does not restore them. The same self-action
    and last-admin refusals as `set_user_role_guarded` apply.
    """
    with _atomic(conn):
        if disabled:
            if actor_user_id is not None and actor_user_id == target_user_id:
                raise SelfActionError("cannot disable yourself")
            if _is_active_admin(conn, target_user_id) and count_active_admins(conn) <= 1:
                raise LastAdminError("cannot disable the last active admin")
        prior = conn.execute(
            "SELECT disabled FROM users WHERE id = ?", (target_user_id,)
        ).fetchone()
        cur = conn.execute(
            "UPDATE users SET disabled = ? WHERE id = ?",
            (1 if disabled else 0, target_user_id),
        )
        if cur.rowcount > 0 and disabled:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_user_id,))
            if prior is not None and not prior["disabled"]:
                _remove_owned_co_managers(
                    conn, target_user_id, actor or AuditActor(None, "system", None)
                )
        return cur.rowcount > 0


def delete_user_guarded(
    conn: sqlite3.Connection,
    actor_user_id: int | None,
    target_user_id: int,
    actor: AuditActor | None = None,
) -> bool:
    """Delete a user record; False for an unknown user.

    Refused with SelfActionError for the actor's own record, LastAdminError
    for the only active administrator and UserOwnsFrame while the user owns a
    frame. Otherwise, in the caller's transaction: the user's sessions go,
    each co-manager row of theirs goes (one audit row per frame, under
    `actor`), locations they created become unowned (administrators only see
    them), their feedback messages and invitation dismissals go, and the row
    is deleted. Audit rows keep their actor label and id.
    """
    with _atomic(conn):
        if actor_user_id is not None and actor_user_id == target_user_id:
            raise SelfActionError("cannot delete yourself")
        if _is_active_admin(conn, target_user_id) and count_active_admins(conn) <= 1:
            raise LastAdminError("cannot delete the last active admin")
        owned = conn.execute(
            "SELECT id, name FROM devices WHERE owner_user_id = ? ORDER BY id LIMIT 1",
            (target_user_id,),
        ).fetchone()
        if owned is not None:
            raise UserOwnsFrame(str(owned["name"] or owned["id"]))
        who = actor or AuditActor(None, "system", None)
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_user_id,))
        for row in list(conn.execute(
            "SELECT device_id FROM device_co_managers WHERE user_id = ? "
            "ORDER BY device_id", (target_user_id,),
        )):
            audit_co_manager_removals(
                conn, who, str(row["device_id"]), [target_user_id], "user_deleted")
        conn.execute("DELETE FROM device_co_managers WHERE user_id = ?", (target_user_id,))
        conn.execute(
            "UPDATE locations SET owner_user_id = NULL WHERE owner_user_id = ?",
            (target_user_id,),
        )
        conn.execute("DELETE FROM feedback WHERE user_id = ?", (target_user_id,))
        conn.execute("DELETE FROM feedback_prompts WHERE user_id = ?", (target_user_id,))
        return conn.execute(
            "DELETE FROM users WHERE id = ?", (target_user_id,)).rowcount > 0


def list_users_with_frame_counts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Users with owned-frame count, co-managed-frame count, newest session
    activity and whether an
    identity has signed in (iss and sub set). Never the issuer or subject.
    """
    return list(conn.execute(
        "SELECT u.id, u.email, u.role, u.disabled, u.created_at, "
        "(SELECT count(*) FROM devices d WHERE d.owner_user_id = u.id) AS frame_count, "
        "(SELECT count(*) FROM device_co_managers c WHERE c.user_id = u.id) "
        "AS co_managed_count, "
        "(SELECT max(s.last_seen_at) FROM sessions s WHERE s.user_id = u.id) "
        "AS last_seen_at, "
        "(u.iss IS NOT NULL AND u.sub IS NOT NULL) AS has_identity "
        "FROM users u ORDER BY u.id"
    ))


# ---- locations -------------------------------------------------------


def _validate_location(name: str, latitude: float, longitude: float, tz: str) -> None:
    if not name.strip():
        raise ValueError("location name is empty")
    if not -90.0 <= latitude <= 90.0:
        raise ValueError(f"latitude out of range: {latitude}")
    if not -180.0 <= longitude <= 180.0:
        raise ValueError(f"longitude out of range: {longitude}")
    try:
        ZoneInfo(tz)
    except (KeyError, ValueError, OSError) as exc:
        raise ValueError(f"unknown timezone: {tz!r}") from exc


def add_location(
    conn: sqlite3.Connection,
    name: str,
    latitude: float,
    longitude: float,
    timezone: str,
    owner_user_id: int | None = None,
) -> int:
    """Insert a location; latitude/longitude are degrees, timezone an IANA name.

    A NULL owner (the default, and every pre-existing row) is visible to
    admins only.
    """
    _validate_location(name, latitude, longitude, timezone)
    cur = conn.execute(
        "INSERT INTO locations (name, latitude, longitude, timezone, owner_user_id) "
        "VALUES (?, ?, ?, ?, ?)",
        (name, latitude, longitude, timezone, owner_user_id),
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def list_locations(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM locations ORDER BY id"))


def get_location(conn: sqlite3.Connection, location_id: int) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM locations WHERE id = ?", (location_id,)
    ).fetchone()
    return row


def list_locations_for(
    conn: sqlite3.Connection, user_id: int, is_admin: bool
) -> list[sqlite3.Row]:
    """All locations for an admin; only the user's own for everyone else."""
    if is_admin:
        return list_locations(conn)
    return list(conn.execute(
        "SELECT * FROM locations WHERE owner_user_id = ? ORDER BY id", (user_id,)
    ))


def update_location(
    conn: sqlite3.Connection,
    location_id: int,
    name: str,
    latitude: float,
    longitude: float,
    timezone: str,
) -> bool:
    """Rewrite a location's name, position and timezone; False when unknown."""
    _validate_location(name, latitude, longitude, timezone)
    cur = conn.execute(
        "UPDATE locations SET name = ?, latitude = ?, longitude = ?, timezone = ? "
        "WHERE id = ?",
        (name, latitude, longitude, timezone, location_id),
    )
    return cur.rowcount > 0


def set_device_location_checked(
    conn: sqlite3.Connection,
    device_id: str,
    location_id: int | None,
    actor_user_id: int | None,
    is_admin: bool,
) -> bool:
    """Assign (or clear, with None) a device's location with owner checks.

    A user who owns or co-manages the device may assign only a location owned
    by the device owner. An admin may assign any location except one owned by
    a different user than the device owner; a location or device without an
    owner links to anything. Anything else raises PermissionError; an unknown
    device returns False.
    """
    with _atomic(conn):
        device = conn.execute(
            "SELECT owner_user_id FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        if device is None:
            return False
        if not is_admin and (
            actor_user_id is None
            or (
                device["owner_user_id"] != actor_user_id
                and not is_co_manager(conn, device_id, actor_user_id)
            )
        ):
            raise PermissionError("device is not managed by the acting user")
        if location_id is not None:
            loc = get_location(conn, location_id)
            if loc is None:
                if is_admin:
                    raise ValueError(f"unknown location: {location_id}")
                raise PermissionError("location is not owned by the device owner")
            if not is_admin and loc["owner_user_id"] != device["owner_user_id"]:
                raise PermissionError("location is not owned by the device owner")
            location_owner = loc["owner_user_id"]
            if (
                location_owner is not None
                and device["owner_user_id"] is not None
                and location_owner != device["owner_user_id"]
            ):
                raise PermissionError("location belongs to another owner")
        conn.execute(
            "UPDATE devices SET location_id = ? WHERE id = ?", (location_id, device_id)
        )
        return True


_FRAME_POSITION_DEFAULT_NAME = "Frame position"
_FRAME_POSITION_LABEL_MAX = 60
_POSITION_DECIMALS = 4


def _clean_position_label(label: str) -> str:
    """The trimmed label, or the default name when blank; ValueError for a
    label over 60 characters or one holding control characters."""
    text = label.strip()
    if any(ord(ch) < 32 or ord(ch) == 127 or 0x80 <= ord(ch) < 0xA0 for ch in text):
        raise ValueError("label has control characters")
    if len(text) > _FRAME_POSITION_LABEL_MAX:
        raise ValueError("label is too long")
    return text or _FRAME_POSITION_DEFAULT_NAME


def frame_position(
    conn: sqlite3.Connection, device_id: str
) -> dict[str, object] | None:
    """The frame's own position row, or None when it has no usable row.

    `shared` is true when more than one device uses the row.
    """
    row = conn.execute(
        "SELECT l.id AS id, l.name AS name, l.latitude AS latitude, "
        "l.longitude AS longitude, l.timezone AS timezone, "
        "(SELECT count(*) FROM devices WHERE location_id = l.id) AS uses "
        "FROM devices d JOIN locations l ON l.id = d.location_id WHERE d.id = ?",
        (device_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "name": str(row["name"]),
        "latitude": float(row["latitude"]),
        "longitude": float(row["longitude"]),
        "timezone": str(row["timezone"]),
        "shared": int(row["uses"]) > 1,
    }


def _require_frame_manager(
    conn: sqlite3.Connection,
    device_id: str,
    owner_user_id: int | None,
    actor_user_id: int | None,
    is_admin: bool,
) -> None:
    if is_admin:
        return
    if actor_user_id is None or (
        owner_user_id != actor_user_id
        and not is_co_manager(conn, device_id, actor_user_id)
    ):
        raise PermissionError("device is not managed by the acting user")


def save_frame_position(
    conn: sqlite3.Connection,
    device_id: str,
    label: str,
    latitude: float,
    longitude: float,
    timezone: str,
    actor_user_id: int | None,
    is_admin: bool,
) -> tuple[int, bool]:
    """Save a frame's own position; returns (location id, whether anything changed).

    The first save creates a private row (owned by the frame's owner) and
    links it; a later save updates that row in place; a save with the same
    values writes nothing. A row used by another frame, or owned by someone
    other than the frame's owner, is never edited: a new private row is
    inserted and only this frame is linked to it. One transaction. Raises
    ValueError for invalid input or an unknown device, PermissionError when
    the actor may not manage the frame.
    """
    name = _clean_position_label(label)
    latitude = round(float(latitude), _POSITION_DECIMALS)
    longitude = round(float(longitude), _POSITION_DECIMALS)
    _validate_location(name, latitude, longitude, timezone)
    with _atomic(conn):
        device = conn.execute(
            "SELECT owner_user_id, location_id FROM devices WHERE id = ?",
            (device_id,),
        ).fetchone()
        if device is None:
            raise ValueError(f"unknown device: {device_id!r}")
        owner = device["owner_user_id"]
        _require_frame_manager(conn, device_id, owner, actor_user_id, is_admin)
        current = (
            None if device["location_id"] is None
            else get_location(conn, int(device["location_id"]))
        )
        if current is not None and _private_to_frame(conn, device_id, current, owner):
            location_id = int(current["id"])
            if (
                current["name"], current["latitude"],
                current["longitude"], current["timezone"],
            ) == (name, latitude, longitude, timezone):
                return location_id, False
            update_location(conn, location_id, name, latitude, longitude, timezone)
            return location_id, True
        location_id = add_location(
            conn, name, latitude, longitude, timezone, owner_user_id=owner
        )
        set_device_location_checked(conn, device_id, location_id, actor_user_id, is_admin)
        return location_id, True


def _private_to_frame(
    conn: sqlite3.Connection, device_id: str, location: sqlite3.Row, owner: int | None
) -> bool:
    """True when only this device uses the row and its owner is the device's."""
    if owner is None or location["owner_user_id"] != owner:
        return False
    uses = conn.execute(
        "SELECT count(*) FROM devices WHERE location_id = ? AND id != ?",
        (location["id"], device_id),
    ).fetchone()[0]
    return int(uses) == 0


# ---- devices ---------------------------------------------------------


def is_mac(value: str) -> bool:
    """True when the whole of `value` is one lowercase MAC, aa:bb:cc:dd:ee:ff.

    A caller that accepts either letter case passes the lowercased value.
    """
    return MAC_RE.fullmatch(value) is not None


def _check_mac(mac: str) -> None:
    if not is_mac(mac):
        raise ValueError(f"invalid MAC (lowercase aa:bb:cc:dd:ee:ff): {mac!r}")


def _check_secret(secret_sha256: str) -> None:
    if not _SHA256_RE.match(secret_sha256):
        raise ValueError("secret_sha256 must be 64 lowercase hex characters")


def add_device(
    conn: sqlite3.Connection,
    mac: str,
    secret_sha256: str,
    hardware_type: str,
    owner_user_id: int | None,
    location_id: int | None = None,
    name: str | None = None,
    token: str | None = None,
    state_path: str = "auto",
    environ: Mapping[str, str] | None = None,
) -> str:
    """Insert a device and return its opaque id (`d_` plus 8 hex).

    The owner is mandatory: a missing or unknown owner raises
    sqlite3.IntegrityError. The hardware type must be available under the
    simulation gate in `environ`; reading existing rows never consults it.

    `state_path` must be "auto" (the default), which stores
    `devices/<the generated id>`. Any other value raises
    ValueError before the INSERT: a stored path becomes a directory the
    services read and write, and a hand-built `devices/<id>` could name
    another device's directory. Reads re-validate through
    `device_dirs.resolve_state_dir`, so an edited row cannot escape either.
    """
    _check_mac(mac)
    _check_secret(secret_sha256)
    if state_path != "auto":
        raise ValueError(f"state_path must be 'auto': {state_path!r}")
    hardware.get_profile(hardware_type, environ)
    if conn.execute("SELECT 1 FROM pending_devices WHERE mac = ?", (mac,)).fetchone():
        raise ValueError("MAC is already registered as a pending frame")
    while True:
        device_id = "d_" + secrets.token_hex(4)
        if conn.execute("SELECT 1 FROM devices WHERE id = ?", (device_id,)).fetchone() is None:
            break
    if state_path == "auto":
        state_path = device_dirs.state_path_for(device_id)
    conn.execute(
        "INSERT INTO devices (id, mac, secret_sha256, token, hardware_type, "
        "owner_user_id, location_id, name, state_path, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (device_id, mac, secret_sha256, token, hardware_type, owner_user_id,
         location_id, name, state_path, utc_now_iso()),
    )
    return device_id


def get_device_by_mac(conn: sqlite3.Connection, mac: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM devices WHERE mac = ?", (mac,)
    ).fetchone()
    return row


def get_device(conn: sqlite3.Connection, device_id: str) -> sqlite3.Row | None:
    """One device by id; never a secret hash or token."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT id, mac, hardware_type, name, state_path, owner_user_id, "
        "location_id, created_at FROM devices WHERE id = ?",
        (device_id,),
    ).fetchone()
    return row


def rename_device(conn: sqlite3.Connection, device_id: str, name: str) -> str | None:
    """Store `name` as the frame's display name and return the previous one
    (an empty string when it had none); None for an unknown frame. The
    caller validates the name and holds the transaction."""
    row = get_device(conn, device_id)
    if row is None:
        return None
    conn.execute("UPDATE devices SET name = ? WHERE id = ?", (name, device_id))
    return str(row["name"] or "")


def get_device_owner(conn: sqlite3.Connection, device_id: str) -> int | None:
    """The owner user id of a device, or None for an unknown id.

    Reads only `owner_user_id`; never a secret hash or token.
    """
    row = conn.execute(
        "SELECT owner_user_id FROM devices WHERE id = ?", (device_id,)
    ).fetchone()
    return None if row is None else int(row["owner_user_id"])


def owner_ids_by_mac(conn: sqlite3.Connection) -> dict[str, int]:
    """Every registered frame's MAC with its owner's user id. Reads only
    those two columns; co-managers are not owners and never appear.
    """
    return {
        str(row["mac"]): int(row["owner_user_id"])
        for row in conn.execute("SELECT mac, owner_user_id FROM devices")
    }


def list_devices(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Devices with owner email and location name; no token, no full hash."""
    return list(conn.execute(
        "SELECT d.id, d.mac, d.hardware_type, d.name, d.state_path, d.created_at, "
        "substr(d.secret_sha256, 1, ?) AS secret_prefix, "
        "u.email AS owner_email, l.name AS location_name, d.owner_user_id "
        "FROM devices d JOIN users u ON u.id = d.owner_user_id "
        "LEFT JOIN locations l ON l.id = d.location_id ORDER BY d.created_at, d.id",
        (_SECRET_PREFIX_LEN,),
    ))


def device_coordinates(conn: sqlite3.Connection) -> dict[str, tuple[float, float]]:
    """Device id -> (latitude, longitude) of its own assigned location.

    Devices without a location are absent. Reads only coordinates, so the
    poll cycle never touches owner or secret columns.
    """
    rows = conn.execute(
        "SELECT d.id AS id, l.latitude AS lat, l.longitude AS lon "
        "FROM devices d JOIN locations l ON l.id = d.location_id"
    )
    return {str(r["id"]): (float(r["lat"]), float(r["lon"])) for r in rows}


def remove_device(
    conn: sqlite3.Connection,
    mac: str,
    actor: AuditActor | None = None,
    via: str = "delete",
) -> bool:
    """Hard-delete a frame by MAC, clearing and auditing its co-managers first
    (the audit rows name `via` as the operation that removed them)."""
    with _atomic(conn):
        row = conn.execute("SELECT id FROM devices WHERE mac = ?", (mac,)).fetchone()
        if row is not None:
            removed = clear_co_managers(conn, str(row["id"]))
            audit_co_manager_removals(
                conn, actor or AuditActor(None, "system", None),
                str(row["id"]), removed, via,
            )
        return conn.execute("DELETE FROM devices WHERE mac = ?", (mac,)).rowcount > 0


def set_device_secret(conn: sqlite3.Connection, mac: str, secret_sha256: str) -> bool:
    _check_secret(secret_sha256)
    cur = conn.execute(
        "UPDATE devices SET secret_sha256 = ? WHERE mac = ?", (secret_sha256, mac)
    )
    return cur.rowcount > 0


def set_device_token(conn: sqlite3.Connection, mac: str, token: str | None) -> bool:
    cur = conn.execute("UPDATE devices SET token = ? WHERE mac = ?", (token, mac))
    return cur.rowcount > 0


def assign_owner(conn: sqlite3.Connection, mac: str, owner_user_id: int) -> bool:
    """Re-point the single owner; an unknown user raises IntegrityError."""
    cur = conn.execute(
        "UPDATE devices SET owner_user_id = ? WHERE mac = ?", (owner_user_id, mac)
    )
    return cur.rowcount > 0


def set_device_location(
    conn: sqlite3.Connection, mac: str, location_id: int | None
) -> bool:
    cur = conn.execute(
        "UPDATE devices SET location_id = ? WHERE mac = ?", (location_id, mac)
    )
    return cur.rowcount > 0


def restore_device_location(
    conn: sqlite3.Connection, device_id: str, location_id: int | None
) -> None:
    """Put a device's stored `location_id` back (None clears it), by device id.

    Runs in the caller's transaction and checks no ownership: it restores a
    value the device already held, after a failed write elsewhere. Every
    assignment a user chooses goes through `set_device_location_checked`.
    """
    conn.execute(
        "UPDATE devices SET location_id = ? WHERE id = ?", (location_id, device_id)
    )


def tokens_by_mac(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT mac, token FROM devices WHERE token IS NOT NULL")
    return {str(r["mac"]): str(r["token"]) for r in rows}


def registry_view(conn: sqlite3.Connection) -> dict[str, dict[str, dict[str, str]]]:
    """Secret registry in the shape the byos server already consumes."""
    rows = conn.execute("SELECT mac, secret_sha256 FROM devices")
    return {
        "devices": {
            str(r["mac"]): {"secret_sha256": str(r["secret_sha256"])} for r in rows
        }
    }


# ---- co-managers -----------------------------------------------------

# A user can be added to a frame when invited (a users row exists), not
# disabled, and neither the frame owner nor already a co-manager. Admins and
# users who never signed in qualify.
_ELIGIBLE_SQL = (
    "FROM users u WHERE u.disabled = 0 "
    "AND u.id <> (SELECT owner_user_id FROM devices WHERE id = :device) "
    "AND NOT EXISTS (SELECT 1 FROM device_co_managers c "
    "WHERE c.device_id = :device AND c.user_id = u.id)"
)


def is_co_manager(conn: sqlite3.Connection, device_id: str, user_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM device_co_managers WHERE device_id = ? AND user_id = ?",
        (device_id, user_id),
    ).fetchone()
    return row is not None


def list_co_managers(conn: sqlite3.Connection, device_id: str) -> list[sqlite3.Row]:
    """Co-managers of a frame, disabled ones included, ordered by e-mail."""
    return list(conn.execute(
        "SELECT c.user_id, u.email, u.disabled, c.added_at "
        "FROM device_co_managers c JOIN users u ON u.id = c.user_id "
        "WHERE c.device_id = ? ORDER BY lower(u.email), c.user_id",
        (device_id,),
    ))


def co_managed_device_ids(conn: sqlite3.Connection, user_id: int) -> set[str]:
    return {
        str(r["device_id"]) for r in conn.execute(
            "SELECT device_id FROM device_co_managers WHERE user_id = ?", (user_id,)
        )
    }


def add_co_manager(
    conn: sqlite3.Connection,
    device_id: str,
    user_id: int,
    added_by: int | None,
    now: int | None = None,
) -> None:
    """Add a co-manager; eligibility is checked inside the write transaction."""
    with _atomic(conn):
        owner = conn.execute(
            "SELECT owner_user_id FROM devices WHERE id = ?", (device_id,)
        ).fetchone()
        if owner is None:
            raise UnknownDevice(device_id)
        user = conn.execute(
            "SELECT disabled FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None or user["disabled"] or user_id == owner["owner_user_id"]:
            raise IneligibleUser("user cannot co-manage this frame")
        if is_co_manager(conn, device_id, user_id):
            raise AlreadyCoManager("user already co-manages this frame")
        conn.execute(
            "INSERT INTO device_co_managers (device_id, user_id, added_by, added_at) "
            "VALUES (?, ?, ?, ?)",
            (device_id, user_id, added_by, int(time.time()) if now is None else now),
        )


def remove_co_manager(conn: sqlite3.Connection, device_id: str, user_id: int) -> bool:
    cur = conn.execute(
        "DELETE FROM device_co_managers WHERE device_id = ? AND user_id = ?",
        (device_id, user_id),
    )
    return cur.rowcount > 0


def clear_co_managers(conn: sqlite3.Connection, device_id: str) -> list[int]:
    """Remove every co-manager of a frame; returns the removed user ids."""
    with _atomic(conn):
        ids = [
            int(r["user_id"]) for r in conn.execute(
                "SELECT user_id FROM device_co_managers WHERE device_id = ? "
                "ORDER BY user_id", (device_id,)
            )
        ]
        conn.execute("DELETE FROM device_co_managers WHERE device_id = ?", (device_id,))
    return ids


def eligible_co_manager_candidates(
    conn: sqlite3.Connection, device_id: str
) -> list[sqlite3.Row]:
    """Users who could be added to the frame, ordered by e-mail."""
    return list(conn.execute(
        f"SELECT u.id, u.email {_ELIGIBLE_SQL} ORDER BY lower(u.email), u.id",
        {"device": device_id},
    ))


def find_eligible_co_manager(
    conn: sqlite3.Connection, device_id: str, email: str
) -> int | None:
    """The user id for an eligible address, or None for any other outcome."""
    try:
        normalized = normalize_email(email)
    except ValueError:
        return None
    row = conn.execute(
        f"SELECT u.id {_ELIGIBLE_SQL} AND u.email = :email",
        {"device": device_id, "email": normalized},
    ).fetchone()
    return None if row is None else int(row["id"])


def dump_logical(conn: sqlite3.Connection) -> list[str]:
    """The `iterdump()` statements, for logical-equality assertions."""
    return list(conn.iterdump())


# ---- audit log -------------------------------------------------------

_AUDIT_DETAIL_MAX = 1000

ACTION_RENAME = "device.rename"
ACTION_BATTERY_CLEAN_SINCE = "device.battery_clean_since"
ACTION_CO_MANAGER_ADD = "device.co_manager_add"
ACTION_CO_MANAGER_REMOVE = "device.co_manager_remove"

# UI filter chips mapped to action prefixes; "failed" is by outcome instead.
AUDIT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "all": (),
    "pairing": ("pairing.",),
    "frames": ("frame.", "device."),
    "users": ("user.",),
    "locations": ("location.",),
    "releases": ("release.",),
    "failed": (),
}


class AuditActor(NamedTuple):
    """Who performed an audited action; `user_id` is None for the legacy
    admin or a system actor.
    """

    user_id: int | None
    label: str
    source_ip: str | None


DELETED_USER_LABEL = "deleted user #%d"


def redact_user_in_audit(conn: sqlite3.Connection, user_id: int, email: str) -> int:
    """Replace a deleted person's address in the audit log; return the rows changed.

    A row is redacted when that person acted (actor id) or when the address
    appears as the actor label, the target id or inside the detail, case
    ignored. The address becomes "deleted user #<id>" and, on the rows the
    person acted on themselves, the source IP is cleared. Nothing else in a
    row changes: the schema-7 trigger refuses any other update.
    """
    label = DELETED_USER_LABEL % user_id
    needle = email.strip().lower()
    if not needle:
        raise ValueError("empty address")
    pattern = re.compile(re.escape(needle), re.IGNORECASE)
    rows = list(conn.execute(
        "SELECT id, actor_user_id, actor_label, target_id, source_ip, detail "
        "FROM audit_log WHERE actor_user_id = ? OR lower(actor_label) = ? "
        "OR lower(target_id) = ? OR instr(lower(detail), ?) > 0",
        (user_id, needle, needle, needle)))
    for row in rows:
        own = row["actor_user_id"] == user_id
        actor_label = label if own or str(row["actor_label"]).lower() == needle \
            else row["actor_label"]
        target_id = label if (row["target_id"] or "").lower() == needle else row["target_id"]
        detail = row["detail"]
        if detail is not None:
            detail = pattern.sub(label, detail)
        conn.execute(
            "UPDATE audit_log SET actor_label = ?, target_id = ?, source_ip = ?, "
            "detail = ? WHERE id = ?",
            (actor_label, target_id, None if own else row["source_ip"], detail, row["id"]))
    return len(rows)


def audit_append(
    conn: sqlite3.Connection,
    actor: AuditActor,
    action: str,
    target_type: str,
    target_id: str | None,
    outcome: str,
    detail: Mapping[str, object] | None = None,
    now: int | None = None,
) -> int:
    """Insert one audit row in the caller's transaction and return its id.

    `detail` is a mapping of non-secret facts, stored as JSON truncated to
    1000 characters. Codes, secrets, tokens and guesses have no parameter.
    """
    if outcome not in ("ok", "failed", "denied"):
        raise ValueError(f"invalid audit outcome: {outcome!r}")
    text: str | None = None
    if detail is not None:
        text = json.dumps(dict(detail), sort_keys=True, default=str)[:_AUDIT_DETAIL_MAX]
    ts = int(time.time()) if now is None else now
    cur = conn.execute(
        "INSERT INTO audit_log (ts, actor_user_id, actor_label, action, "
        "target_type, target_id, outcome, source_ip, detail) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ts, actor.user_id, actor.label, action, target_type, target_id,
         outcome, actor.source_ip, text),
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def audit_co_manager_removals(
    conn: sqlite3.Connection,
    actor: AuditActor,
    device_id: str,
    user_ids: Iterable[int],
    via: str,
) -> None:
    """One audit row per co-manager removed by a wider operation."""
    for user_id in user_ids:
        audit_append(
            conn, actor, ACTION_CO_MANAGER_REMOVE, "device", device_id, "ok",
            {"co_manager_user_id": user_id, "via": via},
        )


def _audit_where(category: str) -> tuple[str, tuple[str, ...]]:
    if category not in AUDIT_CATEGORIES:
        raise ValueError(f"unknown audit category: {category!r}")
    if category == "all":
        return "", ()
    if category == "failed":
        return " WHERE outcome != 'ok'", ()
    prefixes = AUDIT_CATEGORIES[category]
    clause = " OR ".join("substr(action, 1, ?) = ?" for _ in prefixes)
    params: list[str] = []
    for prefix in prefixes:
        params.extend((str(len(prefix)), prefix))
    return f" WHERE ({clause})", tuple(params)


def list_audit(
    conn: sqlite3.Connection, category: str, limit: int, offset: int
) -> list[sqlite3.Row]:
    """Audit rows newest first for a category chip."""
    where, params = _audit_where(category)
    return list(conn.execute(
        "SELECT * FROM audit_log" + where + " ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?",
        (*params, int(limit), int(offset)),
    ))


def list_release_events(
    conn: sqlite3.Connection, hardware_type: str, actions: tuple[str, ...], limit: int
) -> list[sqlite3.Row]:
    """The successful release-policy events of `actions` on one hardware type,
    newest first: when, who and the event's detail."""
    marks = ", ".join("?" for _ in actions)
    return list(conn.execute(
        "SELECT ts, actor_label, action, detail FROM audit_log WHERE target_type = 'release' "
        "AND target_id = ? AND outcome = 'ok' AND action IN (" + marks + ") "
        "ORDER BY ts DESC, id DESC LIMIT ?",
        (hardware_type, *actions, int(limit)),
    ))


def count_audit(conn: sqlite3.Connection, category: str) -> int:
    where, params = _audit_where(category)
    row = conn.execute("SELECT count(*) FROM audit_log" + where, params).fetchone()
    return int(row[0])


# Audit targets named by a table and a column; the names are fixed here and
# never come from the request.
_AUDIT_NAME_SOURCES: dict[str, tuple[str, str]] = {
    "user": ("users", "email"),
    "location": ("locations", "name"),
}


def audit_target_name(
    conn: sqlite3.Connection, target_type: str, target_id: str | None
) -> str:
    """A display name for an audited target, "" when none can be found.

    A device is named from its row, or from the name kept on the retired row
    it left behind; a user by e-mail and a location by name, from a plain
    decimal id of at most nine digits.
    """
    if target_id is None:
        return ""
    if target_type == "device":
        row = conn.execute(
            "SELECT name FROM devices WHERE id = ?", (target_id,)).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT previous_name AS name FROM pending_devices "
                "WHERE previous_device_id = ?", (target_id,)).fetchone()
        return str(row["name"]) if row is not None and row["name"] else ""
    source = _AUDIT_NAME_SOURCES.get(target_type)
    if source is not None and target_id.isascii() and target_id.isdigit() \
            and len(target_id) < 10:
        table, column = source
        row = conn.execute(
            f"SELECT {column} AS name FROM {table} WHERE id = ?",
            (int(target_id),)).fetchone()
        return str(row["name"]) if row is not None and row["name"] else ""
    return ""


# ---- pending devices -------------------------------------------------

PENDING_STATUS_PENDING = "pending"
PENDING_STATUS_RETIRED = "retired"
PENDING_ID_RE = re.compile(r"\Ap_[0-9a-f]{8}\Z")

# Listing columns: never the secret hash, token, code salt or code hash.
_PENDING_LIST_COLS = (
    "id, mac, hardware_type, status, code_expires_at, last_seen_at, battery_mv, "
    "fw_version, created_at, created_by, previous_owner_user_id, "
    "previous_device_id, previous_state_path, previous_name, retired_at, "
    "(code_hash IS NOT NULL) AS has_code"
)


def new_pending_id(conn: sqlite3.Connection | None = None) -> str:
    """A fresh `p_` plus 8 hex id; unused in `conn` when one is given."""
    while True:
        pending_id = "p_" + secrets.token_hex(4)
        if conn is None or conn.execute(
            "SELECT 1 FROM pending_devices WHERE id = ?", (pending_id,)
        ).fetchone() is None:
            return pending_id


def register_pending(
    conn: sqlite3.Connection,
    mac: str,
    secret_sha256: str,
    hardware_type: str,
    created_by: int | None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Insert a pending frame and return its id. Only the secret's sha256 is
    accepted; a MAC already in `devices` or `pending_devices` raises
    ValueError.
    """
    _check_mac(mac)
    _check_secret(secret_sha256)
    hardware.get_profile(hardware_type, environ)
    with _atomic(conn):
        if conn.execute("SELECT 1 FROM devices WHERE mac = ?", (mac,)).fetchone():
            raise ValueError("MAC is already a registered frame")
        if conn.execute("SELECT 1 FROM pending_devices WHERE mac = ?", (mac,)).fetchone():
            raise ValueError("MAC is already pending")
        pending_id = new_pending_id(conn)
        conn.execute(
            "INSERT INTO pending_devices (id, mac, secret_sha256, hardware_type, "
            "status, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (pending_id, mac, secret_sha256, hardware_type,
             PENDING_STATUS_PENDING, utc_now_iso(), created_by),
        )
    return pending_id


def set_pending_claim(
    conn: sqlite3.Connection, pending_id: str, claim_sha256: str
) -> bool:
    """Store the SHA-256 of a pending frame's claim token. The token itself is
    never accepted here. False when no pending frame has that id."""
    if not _SHA256_RE.fullmatch(claim_sha256):
        raise ValueError("claim_sha256 must be 64 lowercase hex characters")
    cur = conn.execute(
        "UPDATE pending_devices SET claim_sha256 = ? WHERE id = ? AND status = ?",
        (claim_sha256, pending_id, PENDING_STATUS_PENDING),
    )
    return cur.rowcount == 1


def pending_id_for_claim(conn: sqlite3.Connection, claim_sha256: str) -> str | None:
    """The id of the pending (unclaimed) frame whose claim token hashes to
    `claim_sha256`, or None. A malformed hash matches nothing."""
    if not isinstance(claim_sha256, str) or not _SHA256_RE.fullmatch(claim_sha256):
        return None
    row = conn.execute(
        "SELECT id FROM pending_devices WHERE claim_sha256 = ? AND status = ?",
        (claim_sha256, PENDING_STATUS_PENDING),
    ).fetchone()
    return None if row is None else row["id"]


# The code columns are included for single-row lookups (the pairing check
# needs the salt and hash); the secret hash and token never are, and of the
# claim token's hash only whether there is one (a frame prepared for the
# getting-started wizard).
_PENDING_GET_COLS = (
    _PENDING_LIST_COLS + ", code_salt, code_hash, (claim_sha256 IS NOT NULL) AS for_wizard")


def get_pending(conn: sqlite3.Connection, pending_id: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        f"SELECT {_PENDING_GET_COLS} FROM pending_devices WHERE id = ?", (pending_id,)
    ).fetchone()
    return row


def get_pending_by_mac(conn: sqlite3.Connection, mac: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        f"SELECT {_PENDING_GET_COLS} FROM pending_devices WHERE mac = ?", (mac,)
    ).fetchone()
    return row


def list_pending(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute(
        f"SELECT {_PENDING_LIST_COLS} FROM pending_devices ORDER BY created_at, id"
    ))


def set_pending_token(conn: sqlite3.Connection, mac: str, token: str | None) -> bool:
    cur = conn.execute("UPDATE pending_devices SET token = ? WHERE mac = ?", (token, mac))
    return cur.rowcount > 0


def issue_pending_code(
    conn: sqlite3.Connection,
    pending_id: str,
    code_salt: str,
    code_hash: str,
    expires_at: int,
) -> bool:
    """Store a pairing code as salt, hash and an epoch-seconds expiry."""
    cur = conn.execute(
        "UPDATE pending_devices SET code_salt = ?, code_hash = ?, code_expires_at = ? "
        "WHERE id = ?",
        (code_salt, code_hash, expires_at, pending_id),
    )
    return cur.rowcount > 0


def clear_pending_code(conn: sqlite3.Connection, pending_id: str) -> bool:
    cur = conn.execute(
        "UPDATE pending_devices SET code_salt = NULL, code_hash = NULL, "
        "code_expires_at = NULL WHERE id = ?",
        (pending_id,),
    )
    return cur.rowcount > 0


def touch_pending(
    conn: sqlite3.Connection,
    pending_id: str,
    now: int,
    battery_mv: int | None,
    fw_version: str | None,
) -> bool:
    """Record a check-in: epoch seconds, battery in millivolts, firmware."""
    cur = conn.execute(
        "UPDATE pending_devices SET last_seen_at = ?, battery_mv = ?, fw_version = ? "
        "WHERE id = ?",
        (now, battery_mv, fw_version, pending_id),
    )
    return cur.rowcount > 0


def delete_pending(conn: sqlite3.Connection, pending_id: str) -> bool:
    return conn.execute(
        "DELETE FROM pending_devices WHERE id = ?", (pending_id,)
    ).rowcount > 0


def pending_registry_view(conn: sqlite3.Connection) -> dict[str, dict[str, dict[str, str]]]:
    """Same shape as `registry_view`, over pending and retired rows."""
    rows = conn.execute("SELECT mac, secret_sha256 FROM pending_devices")
    return {
        "devices": {
            str(r["mac"]): {"secret_sha256": str(r["secret_sha256"])} for r in rows
        }
    }


def pending_tokens_by_mac(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT mac, token FROM pending_devices WHERE token IS NOT NULL")
    return {str(r["mac"]): str(r["token"]) for r in rows}


def park_retired(conn: sqlite3.Connection, device_id: str, now: int) -> str | None:
    """Move a registered frame to a retired pending row in one transaction.

    The MAC, secret hash, token and hardware type carry over, and the
    previous owner, device id, state path and name are kept for the audit
    trail. Returns the new pending id, or None for an unknown device.
    """
    with _atomic(conn):
        dev = conn.execute("SELECT * FROM devices WHERE id = ?", (device_id,)).fetchone()
        if dev is None:
            return None
        # Membership rows reference the device; clear them before the delete.
        clear_co_managers(conn, device_id)
        conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        pending_id = new_pending_id(conn)
        conn.execute(
            "INSERT INTO pending_devices (id, mac, secret_sha256, token, hardware_type, "
            "status, created_at, previous_owner_user_id, previous_device_id, "
            "previous_state_path, previous_name, retired_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (pending_id, dev["mac"], dev["secret_sha256"], dev["token"],
             dev["hardware_type"], PENDING_STATUS_RETIRED, utc_now_iso(),
             dev["owner_user_id"], dev["id"], dev["state_path"], dev["name"], now),
        )
        return pending_id


def get_retired_state_path(conn: sqlite3.Connection, device_id: str) -> str | None:
    """The state path a retired frame had, from its newest retired row; None
    when no retired row names that device id."""
    row = conn.execute(
        "SELECT previous_state_path FROM pending_devices "
        "WHERE previous_device_id = ? AND status = ? ORDER BY retired_at DESC LIMIT 1",
        (device_id, PENDING_STATUS_RETIRED)).fetchone()
    if row is None:
        return None
    path: str | None = row["previous_state_path"]
    return path


def reactivate_pending(conn: sqlite3.Connection, pending_id: str) -> bool:
    """Bring a retired row back to pending with its code cleared."""
    cur = conn.execute(
        "UPDATE pending_devices SET status = ?, code_salt = NULL, code_hash = NULL, "
        "code_expires_at = NULL WHERE id = ?",
        (PENDING_STATUS_PENDING, pending_id),
    )
    return cur.rowcount > 0


# ---- first contact of a pending frame ---------------------------------------


class PendingContact(NamedTuple):
    """What the device server has recorded about a pending frame: whether it
    issued a token (the chip's secret matched) and the last poll. The token
    itself is never selected."""

    enrolled: bool
    last_seen_at: int | None
    fw_version: str | None


def get_pending_contact(conn: sqlite3.Connection, mac: str) -> PendingContact | None:
    """The first-contact reading of the pending or retired row for `mac`,
    else None."""
    row = conn.execute(
        "SELECT (token IS NOT NULL) AS enrolled, last_seen_at, fw_version "
        "FROM pending_devices WHERE mac = ?", (mac,)).fetchone()
    if row is None:
        return None
    seen = row["last_seen_at"]
    firmware = row["fw_version"]
    return PendingContact(
        bool(row["enrolled"]), None if seen is None else int(seen),
        None if firmware is None else str(firmware))
