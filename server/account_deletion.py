# SPDX-License-Identifier: AGPL-3.0-only
"""Delete one person's account and the personal data tied to it.

Shared by the personal app (the person deletes their own account) and the
Console (an administrator deletes someone else's). Leaf module: it imports
`device_dirs`, `fleet_db`, `fleet_ops` and `history_archive`; the poll loop's lock is
injected as a `busy_guard`, as for the other wiping operations.

What a deletion does, in one fleet transaction:
- every frame the person owns is retired like "Unpair" (it keeps its MAC,
  secret and token and waits under Retired for an administrator), but its
  directory is wiped at once and no history archive is written;
- places the person created are deleted, and any frame pointing at one loses
  its place;
- sessions, co-manager rows and the user row go (`delete_user_guarded`, which
  keeps its self and last-administrator refusals);
- the audit log keeps the trace: the person's address is redacted everywhere
  and one `user.delete` row lists the retired frames.

Security invariants:
- All or nothing: each frame directory is renamed aside inside the
  transaction and deleted only after COMMIT; any failure rolls the database
  back and renames every directory back. The frames' old history archives
  are deleted after COMMIT only.
- A directory is wiped only when its stored path is exactly `devices/<id>`.
- Frames the person only co-manages are never touched beyond the membership.
- The sign-in identity at Auth0 is the caller's to delete after this
  returns (`DeletionResult.iss` / `.sub`); this module makes no network call.
"""
from __future__ import annotations

import contextlib
import logging
import os
import sqlite3
import time
from typing import NamedTuple

from server import device_dirs, fleet_db, fleet_ops, history_archive

ACTION_DELETE = "user.delete"
VIA_SELF = "self"
VIA_CONSOLE = "console"

_LOG = logging.getLogger(__name__)


class NotFound(fleet_ops.OpsError):
    """No such account."""


class Frame(NamedTuple):
    device_id: str
    name: str


class Preview(NamedTuple):
    """What a deletion of this account would erase, for its confirmation."""

    owned: tuple[Frame, ...]
    co_managed: tuple[Frame, ...]
    places: int


class DeletionResult(NamedTuple):
    user_id: int
    email: str
    iss: str | None
    sub: str | None
    retired: tuple[Frame, ...]
    places: int


def _frames(conn: sqlite3.Connection, sql: str, user_id: int) -> tuple[Frame, ...]:
    return tuple(
        Frame(str(row["id"]), str(row["name"] or ""))
        for row in conn.execute(sql, (user_id,)))


def preview(conn: sqlite3.Connection, user_id: int) -> Preview:
    """The frames owned and co-managed, by name, and the number of places."""
    owned = _frames(
        conn, "SELECT id, name FROM devices WHERE owner_user_id = ? ORDER BY name, id",
        user_id)
    co_managed = _frames(
        conn, "SELECT d.id, d.name FROM device_co_managers c JOIN devices d "
        "ON d.id = c.device_id WHERE c.user_id = ? ORDER BY d.name, d.id", user_id)
    places = int(conn.execute(
        "SELECT COUNT(*) FROM locations WHERE owner_user_id = ?", (user_id,)
    ).fetchone()[0])
    return Preview(owned, co_managed, places)


def _owned_rows(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    rows = list(conn.execute(
        "SELECT id, name, state_path FROM devices WHERE owner_user_id = ? ORDER BY id",
        (user_id,)))
    for row in rows:
        if row["state_path"] is not None:
            fleet_ops.require_canonical_path(str(row["state_path"]), row["id"])
    return rows


def _retire_and_empty(
    conn: sqlite3.Connection, root: str, row: sqlite3.Row,
    actor: fleet_db.AuditActor, moved: list[tuple[str, str] | None], now: int,
) -> None:
    device_id = str(row["id"])
    co_manager_ids = [int(r["user_id"]) for r in fleet_db.list_co_managers(conn, device_id)]
    pending_id = fleet_db.park_retired(conn, device_id, now)
    if pending_id is None:
        raise fleet_ops.NotFound("no such frame")
    fleet_db.audit_co_manager_removals(conn, actor, device_id, co_manager_ids, "retire")
    if row["state_path"] is not None:
        moved.append(fleet_ops.move_aside(root, str(row["state_path"])))
    fleet_db.audit_append(
        conn, actor, fleet_ops.ACTION_RETIRE, "device", device_id, "ok",
        {"pending_id": pending_id, "via": "account_delete", "emptied": True})


def _delete_places(conn: sqlite3.Connection, user_id: int) -> int:
    conn.execute(
        "UPDATE devices SET location_id = NULL WHERE location_id IN "
        "(SELECT id FROM locations WHERE owner_user_id = ?)", (user_id,))
    return conn.execute(
        "DELETE FROM locations WHERE owner_user_id = ?", (user_id,)).rowcount


def _remove_files(paths: list[str]) -> None:
    for path in paths:
        try:
            os.remove(path)
        except OSError as exc:
            _LOG.warning("could not delete a history archive after commit: %s",
                         exc.__class__.__name__)


def delete_account(
    conn: sqlite3.Connection,
    root: str,
    user_id: int,
    actor: fleet_db.AuditActor,
    via: str,
    busy_guard: fleet_ops.BusyGuard | None = None,
    now: int | None = None,
) -> DeletionResult:
    """Delete the account `user_id` and its personal data; see the module text.

    `via` is VIA_SELF (the person themselves, `actor.user_id == user_id`) or
    VIA_CONSOLE (an administrator, who can never delete their own account
    here). Raises NotFound, fleet_db.SelfActionError, fleet_db.LastAdminError
    or fleet_ops.FrameBusy with nothing changed.
    """
    if via not in (VIA_SELF, VIA_CONSOLE):
        raise ValueError("unknown deletion route")
    account = fleet_db.get_user_account(conn, user_id)
    if account is None:
        raise NotFound("no such account")
    if via == VIA_SELF and actor.user_id != user_id:
        raise fleet_db.SelfActionError("a self deletion must be made by the person")
    rows = _owned_rows(conn, user_id)
    archives = [p for row in rows for p in history_archive.archives_of(root, str(row["id"]))]
    moved: list[tuple[str, str] | None] = []
    stamp = int(time.time()) if now is None else now
    with contextlib.ExitStack() as guards:
        for row in rows:
            directory = None if row["state_path"] is None else \
                device_dirs.resolve_state_dir(root, str(row["state_path"]))
            guards.enter_context(fleet_ops.guarded(busy_guard, directory))
        with fleet_ops.transaction_keeping_directory(conn, moved):
            places = _finish_in_transaction(
                conn, root, user_id, account, rows, actor, via, moved, stamp)
    _remove_files(archives)
    return DeletionResult(
        user_id, str(account["email"]), account["iss"], account["sub"],
        tuple(Frame(str(r["id"]), str(r["name"] or "")) for r in rows), places)


def _finish_in_transaction(
    conn: sqlite3.Connection, root: str, user_id: int, account: sqlite3.Row,
    rows: list[sqlite3.Row], actor: fleet_db.AuditActor, via: str,
    moved: list[tuple[str, str] | None], now: int,
) -> int:
    current = {str(r["id"]) for r in _owned_rows(conn, user_id)}
    if current != {str(r["id"]) for r in rows}:
        raise fleet_ops.FrameBusy("the person's frames changed during the deletion")
    for row in rows:
        _retire_and_empty(conn, root, row, actor, moved, now)
    places = _delete_places(conn, user_id)
    guard_actor = None if via == VIA_SELF else actor.user_id
    if not fleet_db.delete_user_guarded(conn, guard_actor, user_id, actor):
        raise NotFound("no such account")
    fleet_db.redact_user_in_audit(conn, user_id, str(account["email"]))
    label = fleet_db.DELETED_USER_LABEL % user_id
    final_actor = actor
    if actor.user_id == user_id:
        final_actor = fleet_db.AuditActor(user_id, label, None)
    fleet_db.audit_append(
        conn, final_actor, ACTION_DELETE, "user", label, "ok",
        {"via": via, "frames": [str(r["id"]) for r in rows], "places": places},
        now=now)
    return places
