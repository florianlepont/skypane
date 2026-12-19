# SPDX-License-Identifier: AGPL-3.0-only
"""Server-side frame operations: register, claim, retire, re-activate, reassign.

Leaf module shared by the console handlers and the CLI so each operation is
testable without HTTP. It imports only `fleet_db`, `device_dirs`,
`pairing_code`, `hardware` and `history_archive`; the poll loop's lock is
injected as a `busy_guard`.

Security invariants:
- A claim is one BEGIN IMMEDIATE transaction that deletes the pending row,
  inserts the device, provisions its directory and writes the audit row, so
  two simultaneous claims of one code have exactly one winner.
- Wrong, expired, used and malformed codes raise the same `ClaimRefused`
  after the same scan; neither the guess nor a code appears in any message,
  audit row or log.
- Operations that delete data move the old directory aside inside the
  transaction, and delete it only after COMMIT. A failure before COMMIT rolls
  the database back and moves the directory back, so nothing is lost or
  half-wiped; the new owner always starts from a fresh provisioned directory.
- A state path that is not exactly `devices/<id>` (the state root "." included) is never wiped, retired or re-provisioned.
- A frame's `history.db` is archived and audited before anything wipes it; when
  the archive cannot be written the operation is refused with nothing changed.
"""
from __future__ import annotations

import contextlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager
from typing import NamedTuple

from server import (
    device_dirs, fleet_db, frame_profile, hardware, history_archive, wizard_fast,
    wizard_state,
)
from server.pairing import code as pairing_code

PAIRING_DIRNAME = "pairing"

_LOG = logging.getLogger(__name__)

_ASIDE_PREFIX = ".wipe-"
FAIL_REFUSED = "refused"
FAIL_INVALID_PATH = "invalid_path"
FAIL_STORAGE = "storage_error"
FAIL_ARCHIVE = "archive_failed"
FAILURE_REASONS = (FAIL_REFUSED, FAIL_INVALID_PATH, FAIL_STORAGE, FAIL_ARCHIVE)
_ID_ATTEMPTS = 8

ACTION_REGISTER = "frame.register"
ACTION_PREPARE = "frame.prepare"
ACTION_RESET = "frame.reset"
ACTION_SELFTEST = "frame.selftest"
ACTION_CLAIM = "pairing.claim"
ACTION_REASSIGN = "device.reassign"
ACTION_RETIRE = "device.retire"
ACTION_REACTIVATE = "device.reactivate"
ACTION_HISTORY_ARCHIVE = "device.history_archive"
ACTION_CO_MANAGER_ADD = fleet_db.ACTION_CO_MANAGER_ADD
ACTION_CO_MANAGER_REMOVE = fleet_db.ACTION_CO_MANAGER_REMOVE

FAIL_INVALID = "invalid"
FAIL_THROTTLED = "throttled"
_FAIL_REASONS = (FAIL_INVALID, FAIL_THROTTLED)

# A well-formed code used to run the scan when the typed text is malformed.
_DUMMY_CODE = "2" * pairing_code.CODE_LENGTH

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

BusyGuard = Callable[[str], AbstractContextManager[bool]]


class OpsError(Exception):
    """Base class; no message carries a secret, code or guess."""


class ClaimRefused(OpsError):
    """The code is wrong, expired, already used or malformed."""


class OwnerUnavailable(OpsError):
    """The chosen owner is missing or disabled."""


class FrameBusy(OpsError):
    """A poll for this frame is running."""


class NotFound(OpsError):
    """No such frame in the expected state."""


class DuplicateFrame(OpsError):
    """The MAC is already registered or pending."""


class ArchiveFailed(OpsError):
    """The frame's history could not be archived, so nothing was changed."""


class ClaimResult(NamedTuple):
    device_id: str
    pending_id: str
    owner_user_id: int


def pairing_dir(root: str, pending_id: str) -> str:
    """`<root>/pairing/<pending_id>`; the id must have the pending shape."""
    if not fleet_db.PENDING_ID_RE.match(pending_id):
        raise ValueError("invalid pending id")
    return os.path.join(root, PAIRING_DIRNAME, pending_id)


def _now(now: int | None) -> int:
    return int(time.time()) if now is None else now


def _owner_is_active(conn: sqlite3.Connection, owner_user_id: int) -> bool:
    row = conn.execute(
        "SELECT disabled FROM users WHERE id = ?", (owner_user_id,)
    ).fetchone()
    return row is not None and not row["disabled"]


def _require_owner(conn: sqlite3.Connection, owner_user_id: int) -> None:
    if not _owner_is_active(conn, owner_user_id):
        raise OwnerUnavailable("owner is unknown or disabled")


def record_failure(
    conn: sqlite3.Connection,
    actor: fleet_db.AuditActor,
    action: str,
    target_type: str,
    target_id: str | None,
    reason: str,
) -> None:
    """Audit a failed operation; `reason` is a fixed enum word, never text."""
    if reason not in FAILURE_REASONS:
        raise ValueError("invalid failure reason")
    if conn.in_transaction:
        conn.execute("ROLLBACK")
    _audit_standalone(conn, actor, action, target_type, target_id, "failed", {"reason": reason})


def _audit_standalone(
    conn: sqlite3.Connection,
    actor: fleet_db.AuditActor,
    action: str,
    target_type: str,
    target_id: str | None,
    outcome: str,
    detail: Mapping[str, object] | None,
) -> None:
    """One audit row in its own short transaction (denied and failed rows)."""
    with fleet_db.transaction(conn):
        fleet_db.audit_append(conn, actor, action, target_type, target_id, outcome, detail)


# ---- register ---------------------------------------------------------


def register_frame(
    conn: sqlite3.Connection,
    mac: str,
    secret_sha256: str,
    hardware_type: str,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Register a frame awaiting a pairing code; returns the pending id.

    Only the SHA-256 of the enrolment secret is accepted.
    """
    mac = mac.strip().lower()
    if not fleet_db.is_mac(mac):
        raise ValueError("invalid MAC (aa:bb:cc:dd:ee:ff)")
    if not _SHA256_RE.match(secret_sha256):
        raise ValueError("secret_sha256 must be 64 lowercase hex characters")
    if hardware_type not in hardware.available_types(environ):
        raise ValueError("unknown hardware type")
    with fleet_db.transaction(conn):
        if (
            fleet_db.get_device_by_mac(conn, mac) is not None
            or fleet_db.get_pending_by_mac(conn, mac) is not None
        ):
            raise DuplicateFrame("MAC is already registered")
        pending_id = fleet_db.register_pending(
            conn, mac, secret_sha256, hardware_type, actor.user_id, environ
        )
        fleet_db.audit_append(
            conn, actor, ACTION_REGISTER, "pending", pending_id, "ok",
            {"mac": mac, "hardware_type": hardware_type},
        )
    return pending_id


# ---- claim ------------------------------------------------------------


def record_claim_failure(
    conn: sqlite3.Connection, actor: fleet_db.AuditActor, reason: str
) -> None:
    """Audit a failed claim. Only the reason enum is stored, never the guess."""
    if reason not in _FAIL_REASONS:
        raise ValueError("invalid claim failure reason")
    if conn.in_transaction:
        fleet_db.audit_append(
            conn, actor, ACTION_CLAIM, "pairing", None, "failed", {"reason": reason}
        )
        return
    _audit_standalone(
        conn, actor, ACTION_CLAIM, "pairing", None, "failed", {"reason": reason}
    )


def _claim_candidates(
    conn: sqlite3.Connection, wizard_only: bool = False
) -> list[dict[str, object]]:
    """Pending rows showing a pairing code; with `wizard_only`, only the
    frames prepared for the getting-started wizard (a claim token's hash)."""
    rows = conn.execute(
        "SELECT id, mac, secret_sha256, token, hardware_type, code_salt, code_hash, "
        "code_expires_at FROM pending_devices "
        "WHERE status = ? AND code_hash IS NOT NULL"
        + (" AND claim_sha256 IS NOT NULL" if wizard_only else ""),
        (fleet_db.PENDING_STATUS_PENDING,),
    )
    return [dict(r) for r in rows]


def _add_device_with_free_directory(
    conn: sqlite3.Connection,
    root: str,
    row: Mapping[str, object],
    hardware_key: str,
    owner_user_id: int,
    environ: Mapping[str, str] | None,
) -> str:
    """Insert the device, never reusing an id whose directory already exists.

    A leftover directory (for example a retired frame's kept data) must not be
    inherited by, or deleted with, a new device. A taken id is rolled back to a
    savepoint and a new one is generated.
    """
    for _attempt in range(_ID_ATTEMPTS):
        conn.execute("SAVEPOINT claim_id")
        device_id = fleet_db.add_device(
            conn, str(row["mac"]), str(row["secret_sha256"]), hardware_key,
            owner_user_id,
            token=None if row["token"] is None else str(row["token"]),
            state_path="auto", environ=environ,
        )
        taken = os.path.lexists(
            os.path.join(root, device_dirs.DEVICES_DIRNAME, device_id)
        )
        if not taken:
            conn.execute("RELEASE claim_id")
            return device_id
        conn.execute("ROLLBACK TO claim_id")
        conn.execute("RELEASE claim_id")
    raise OpsError("no free device directory")


def _claim_row(
    conn: sqlite3.Connection,
    root: str,
    row: Mapping[str, object],
    owner_user_id: int,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None,
    audit_extra: Mapping[str, object],
) -> tuple[str, str, str]:
    """Inside the claim transaction: turn the pending `row` into a device of
    the owner. Returns (device id, pending id, the new directory)."""
    _require_owner(conn, owner_user_id)
    pending_id = str(row["id"])
    profile = hardware.get_profile(str(row["hardware_type"]), environ)
    conn.execute("DELETE FROM pending_devices WHERE id = ?", (pending_id,))
    device_id = _add_device_with_free_directory(
        conn, root, row, profile.key, owner_user_id, environ
    )
    created_dir = device_dirs.provision_device_dir(
        root, device_id, profile.width, profile.height
    )
    detail: dict[str, object] = {"pending_id": pending_id, "owner_user_id": owner_user_id}
    detail.update(audit_extra)
    try:
        fleet_db.audit_append(conn, actor, ACTION_CLAIM, "device", device_id, "ok", detail)
    except BaseException:
        shutil.rmtree(created_dir, ignore_errors=True)
        raise
    return device_id, pending_id, created_dir


def claim_pairing_code(
    conn: sqlite3.Connection,
    root: str,
    code_text: str,
    owner_user_id: int,
    actor: fleet_db.AuditActor,
    now: int | None = None,
    environ: Mapping[str, str] | None = None,
) -> ClaimResult:
    """Turn the pending frame showing `code_text` into a device of the owner.

    Raises ClaimRefused (identical for every failure of the code),
    OwnerUnavailable (the code stays valid) or lets a storage error through
    after rolling everything back.
    """
    ts = _now(now)
    normalised = pairing_code.normalise_code(code_text)
    created_dir: str | None = None
    try:
        with fleet_db.transaction(conn):
            row = pairing_code.match_candidates(
                _claim_candidates(conn), normalised or _DUMMY_CODE, ts
            )
            if normalised is None or row is None:
                raise ClaimRefused("pairing code not accepted")
            device_id, pending_id, created_dir = _claim_row(
                conn, root, row, owner_user_id, actor, environ, {})
    except BaseException:
        if created_dir is not None:
            shutil.rmtree(created_dir, ignore_errors=True)
        raise
    shutil.rmtree(pairing_dir(root, pending_id), ignore_errors=True)
    return ClaimResult(device_id, pending_id, owner_user_id)


def resume_code_opens(conn: sqlite3.Connection, code_text: str, now: int | None = None) -> bool:
    """True when `code_text` is the live pairing code of a frame prepared for
    the getting-started wizard: the code its "continue on your phone" screen
    carries in its QR code. Reads only; the code stays valid."""
    normalised = pairing_code.normalise_code(code_text)
    row = pairing_code.match_candidates(
        _claim_candidates(conn, wizard_only=True), normalised or _DUMMY_CODE, _now(now))
    return normalised is not None and row is not None


def _fast_start(root: str, pending_id: str) -> int | None:
    """When the pending frame's fast check-ins started, carried into its
    wizard so the claim does not restart them (`server.wizard_fast`)."""
    return wizard_fast.pending_start(pairing_dir(root, pending_id))


def claim_resume_code(
    conn: sqlite3.Connection,
    root: str,
    code_text: str,
    owner_user_id: int,
    actor: fleet_db.AuditActor,
    now: int | None = None,
    environ: Mapping[str, str] | None = None,
) -> ClaimResult:
    """The getting-started claim through the resume code (see
    `resume_code_opens`) instead of the claim token: the effects of
    `claim_by_token`, the wizard opened included, for a frame prepared for
    the wizard only. Raises like `claim_pairing_code`."""
    ts = _now(now)
    normalised = pairing_code.normalise_code(code_text)
    created_dir: str | None = None
    try:
        with fleet_db.transaction(conn):
            row = pairing_code.match_candidates(
                _claim_candidates(conn, wizard_only=True), normalised or _DUMMY_CODE, ts)
            if normalised is None or row is None:
                raise ClaimRefused("pairing code not accepted")
            device_id, pending_id, created_dir = _claim_row(
                conn, root, row, owner_user_id, actor, environ, {"via": "welcome_resume"})
            wizard_state.start(created_dir, ts, _fast_start(root, pending_id))
    except BaseException:
        if created_dir is not None:
            shutil.rmtree(created_dir, ignore_errors=True)
        raise
    shutil.rmtree(pairing_dir(root, pending_id), ignore_errors=True)
    return ClaimResult(device_id, pending_id, owner_user_id)


def claim_pending(
    conn: sqlite3.Connection,
    root: str,
    pending_id: str,
    owner_user_id: int,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None = None,
) -> ClaimResult:
    """Turn a pending frame into a device of the owner without a pairing code.

    For an administrator acting from the console: the effects are those of
    `claim_pairing_code` (same transaction, device directory
    and audit row, which also says the claim came from the console), but the
    row is chosen by its pending id and needs no code, so no physical
    possession is proven. A frame still holding a retired state, or no row at
    all, raises the same ClaimRefused; an inactive owner raises
    OwnerUnavailable. Storage errors roll everything back.
    """
    if not isinstance(pending_id, str) or not fleet_db.PENDING_ID_RE.match(pending_id):
        raise ClaimRefused("frame not accepted")
    created_dir: str | None = None
    try:
        with fleet_db.transaction(conn):
            found = conn.execute(
                "SELECT id, mac, secret_sha256, token, hardware_type "
                "FROM pending_devices WHERE id = ? AND status = ?",
                (pending_id, fleet_db.PENDING_STATUS_PENDING),
            ).fetchone()
            if found is None:
                raise ClaimRefused("frame not accepted")
            device_id, pending_id, created_dir = _claim_row(
                conn, root, dict(found), owner_user_id, actor, environ,
                {"via": "console"})
    except BaseException:
        if created_dir is not None:
            shutil.rmtree(created_dir, ignore_errors=True)
        raise
    shutil.rmtree(pairing_dir(root, pending_id), ignore_errors=True)
    return ClaimResult(device_id, pending_id, owner_user_id)


def claim_by_token(
    conn: sqlite3.Connection,
    root: str,
    claim_sha256: str,
    owner_user_id: int,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None = None,
) -> ClaimResult:
    """Turn the pending frame whose claim token hashes to `claim_sha256` into
    a device of the owner: the getting-started claim at sign-in.

    The effects are those of `claim_pairing_code` (one transaction, the
    device directory, an audit row saying the claim came from the welcome
    link); deleting the pending row deletes the token's hash with it, so a
    token claims once. Two sign-ins racing on one token are serialised by
    the write lock: the second finds no row. An unknown, malformed or
    already used hash raises ClaimRefused; an inactive owner raises
    OwnerUnavailable. Storage errors roll everything back.
    """
    created_dir: str | None = None
    try:
        with fleet_db.transaction(conn):
            pending_id = fleet_db.pending_id_for_claim(conn, claim_sha256)
            found = None if pending_id is None else conn.execute(
                "SELECT id, mac, secret_sha256, token, hardware_type "
                "FROM pending_devices WHERE id = ?", (pending_id,),
            ).fetchone()
            if found is None:
                raise ClaimRefused("frame not accepted")
            device_id, pending_id, created_dir = _claim_row(
                conn, root, dict(found), owner_user_id, actor, environ,
                {"via": "welcome"})
            wizard_state.start(created_dir, fast_from=_fast_start(root, pending_id))
    except BaseException:
        if created_dir is not None:
            shutil.rmtree(created_dir, ignore_errors=True)
        raise
    shutil.rmtree(pairing_dir(root, pending_id), ignore_errors=True)
    return ClaimResult(device_id, pending_id, owner_user_id)


# ---- wipe helpers -----------------------------------------------------


@contextlib.contextmanager
def guarded(busy_guard: BusyGuard | None, directory: str | None) -> Iterator[None]:
    """Hold the injected poll guard for `directory`, or refuse when busy."""
    if busy_guard is None or directory is None:
        yield
        return
    with busy_guard(directory) as free:
        if not free:
            raise FrameBusy("a poll for this frame is running")
        yield


def require_canonical_path(state_path: str, device_id: object) -> None:
    """Refuse a wipe unless the stored path is exactly `devices/<its own id>`."""
    if not isinstance(device_id, str) or not device_dirs.is_valid_device_id(device_id):
        raise OpsError("state path does not belong to this frame")
    if state_path != device_dirs.state_path_for(device_id):
        raise OpsError("state path does not belong to this frame")


def move_aside(root: str, state_path: str) -> tuple[str, str] | None:
    """Rename the device directory next to itself; returns (directory, aside).

    Same filesystem, so the rename is atomic. None when there is no directory.
    A bad shape (the state root "." included) is refused before anything
    is touched.
    """
    directory = device_dirs.resolve_state_dir(root, state_path)
    if not os.path.lexists(directory):
        return None
    aside = os.path.join(
        os.path.dirname(directory), _ASIDE_PREFIX + secrets.token_hex(8)
    )
    os.rename(directory, aside)
    return directory, aside


def restore_aside(moved: tuple[str, str] | None) -> None:
    """Undo `move_aside`, discarding any fresh directory created since."""
    if moved is None:
        return
    directory, aside = moved
    if os.path.lexists(directory):
        shutil.rmtree(directory, ignore_errors=True)
    os.rename(aside, directory)


def discard_aside(moved: tuple[str, str] | None) -> None:
    """Delete the renamed directory after COMMIT; a failure is logged only."""
    if moved is None:
        return
    try:
        shutil.rmtree(moved[1])
    except OSError as exc:
        _LOG.warning("could not delete %s after commit: %s", moved[1], exc.__class__.__name__)


@contextlib.contextmanager
def transaction_keeping_directory(
    conn: sqlite3.Connection, moved: list[tuple[str, str] | None]
) -> Iterator[None]:
    """A fleet transaction whose directory move is undone on any failure.

    `moved` receives the aside pair; the caller appends it inside the body.
    After a successful COMMIT the renamed directory is deleted.
    """
    try:
        with fleet_db.transaction(conn):
            yield
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        for pair in moved:
            restore_aside(pair)
        raise
    for pair in moved:
        discard_aside(pair)


def archive_history_or_refuse(
    conn: sqlite3.Connection,
    root: str,
    state_path: str,
    device_id: str,
    reason: str,
    actor: fleet_db.AuditActor,
) -> None:
    """Archive the frame's history and audit it, or refuse with `ArchiveFailed`.

    Call it before the operation changes anything. The audit row is written in
    its own short transaction after the archive file is published, so a file
    that exists is always audited even if the operation later rolls back. A
    frame with no `history.db` is audited with `archived: false`.
    """
    try:
        result = history_archive.archive_history(root, state_path, device_id, reason)
    except (history_archive.ArchiveError, sqlite3.Error, OSError) as exc:
        _LOG.warning("history archive failed (%s): %s", reason, exc.__class__.__name__)
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        _audit_standalone(
            conn, actor, ACTION_HISTORY_ARCHIVE, "device", device_id, "failed",
            {"reason": FAIL_ARCHIVE, "via": reason},
        )
        raise ArchiveFailed("history archive failed: nothing was changed") from exc
    detail: dict[str, object] = {"reason": reason, "archived": False}
    if result is not None:
        detail = {
            "reason": reason, "file": result.file_name,
            "bytes": result.bytes, "rows": result.rows,
        }
    _audit_standalone(
        conn, actor, ACTION_HISTORY_ARCHIVE, "device", device_id, "ok", detail
    )


def _directory_for(state_path: str | None, root: str) -> str | None:
    """The directory a wiping operation touches, None for none."""
    if state_path is None:
        return None
    return device_dirs.resolve_state_dir(root, state_path)


# ---- reassign ---------------------------------------------------------


def reassign_frame(
    conn: sqlite3.Connection,
    device_id: str,
    new_owner_user_id: int,
    actor: fleet_db.AuditActor,
) -> None:
    """Give a frame to another owner.

    Only the owner changes: the frame keeps its settings, history, gallery and
    name, and no file is read, moved or deleted, so there is no directory
    argument. Its location is kept unless it is a place private to another
    user, which then leaves the frame. Every co-manager of the frame is
    removed and audited.
    """
    if fleet_db.get_device(conn, device_id) is None:
        raise NotFound("no such frame")
    _require_owner(conn, new_owner_user_id)
    with fleet_db.transaction(conn):
        dev = fleet_db.get_device(conn, device_id)
        if dev is None:
            raise NotFound("no such frame")
        _require_owner(conn, new_owner_user_id)
        old_owner = dev["owner_user_id"]
        # The owner and co-manager sets stay disjoint: the rows must be gone
        # before the owner column changes (a trigger aborts the update
        # otherwise), and a co-manager does not keep a frame it was lent by
        # the previous owner.
        removed = fleet_db.clear_co_managers(conn, device_id)
        fleet_db.audit_co_manager_removals(conn, actor, device_id, removed, "reassign")
        conn.execute(
            "UPDATE devices SET owner_user_id = ? WHERE id = ?",
            (new_owner_user_id, device_id),
        )
        # A place private to someone else stays with them; a shared (admin)
        # place or one the new owner owns is part of the frame's settings.
        conn.execute(
            "UPDATE devices SET location_id = NULL WHERE id = ? AND location_id IN ("
            "SELECT id FROM locations WHERE owner_user_id IS NOT NULL "
            "AND owner_user_id != ?)",
            (device_id, new_owner_user_id),
        )
        fleet_db.audit_append(
            conn, actor, ACTION_REASSIGN, "device", device_id, "ok",
            {"old_owner_user_id": old_owner, "new_owner_user_id": new_owner_user_id},
        )


# ---- retire and re-activate -------------------------------------------


def retire_frame(
    conn: sqlite3.Connection,
    root: str,
    device_id: str,
    actor: fleet_db.AuditActor,
    now: int | None = None,
    owner_user_id: int | None = None,
) -> str:
    """Park a frame as a retired pending row, keeping its data and token.

    Returns the new pending id. With `owner_user_id`, the frame must still belong to that user
    when the transaction holds the write lock, else NotFound: an owner retiring
    their own frame cannot retire one that was just reassigned.
    """
    dev = fleet_db.get_device(conn, device_id)
    if dev is None:
        raise NotFound("no such frame")
    with fleet_db.transaction(conn):
        current = fleet_db.get_device(conn, device_id)
        if owner_user_id is not None and (
                current is None or current["owner_user_id"] != owner_user_id):
            raise NotFound("no such frame")
        co_manager_ids = [int(r["user_id"]) for r in fleet_db.list_co_managers(conn, device_id)]
        pending_id = fleet_db.park_retired(conn, device_id, _now(now))
        if pending_id is None:
            raise NotFound("no such frame")
        fleet_db.audit_co_manager_removals(conn, actor, device_id, co_manager_ids, "retire")
        fleet_db.audit_append(
            conn, actor, ACTION_RETIRE, "device", device_id, "ok",
            {"pending_id": pending_id, "owner_user_id": dev["owner_user_id"],
             **({"via": "owner"} if owner_user_id is not None else {})},
        )
    return pending_id


def reactivate_frame(
    conn: sqlite3.Connection,
    root: str,
    pending_id: str,
    actor: fleet_db.AuditActor,
    busy_guard: BusyGuard | None = None,
) -> None:
    """Return a retired frame to pending, wiping its previous directory.

    The next display poll issues a fresh pairing code. MAC, secret and token
    are kept. The old directory is renamed aside, deleted only after COMMIT and
    restored on any failure.
    """
    first = fleet_db.get_pending(conn, pending_id)
    if first is None or first["status"] != fleet_db.PENDING_STATUS_RETIRED:
        raise NotFound("no such retired frame")
    previous = first["previous_state_path"]
    if previous is not None:
        require_canonical_path(str(previous), first["previous_device_id"])
    directory = _directory_for(None if previous is None else str(previous), root)
    moved: list[tuple[str, str] | None] = []
    with guarded(busy_guard, directory):
        if directory is not None:
            archive_history_or_refuse(
                conn, root, str(previous), str(first["previous_device_id"]),
                "reactivate", actor,
            )
        with transaction_keeping_directory(conn, moved):
            row = fleet_db.get_pending(conn, pending_id)
            if row is None or row["status"] != fleet_db.PENDING_STATUS_RETIRED:
                raise NotFound("no such retired frame")
            fleet_db.reactivate_pending(conn, pending_id)
            if directory is not None:
                moved.append(move_aside(root, str(previous)))
            fleet_db.audit_append(
                conn, actor, ACTION_REACTIVATE, "pending", pending_id, "ok",
                {"previous_device_id": row["previous_device_id"]},
            )


# ---- prepare ----------------------------------------------------------

# Verdict words: what the console may do with the MAC a chip reported.
PREPARE_NEW = "new"
PREPARE_PENDING = "pending"
PREPARE_REGISTERED = "registered"
PREPARE_RETIRED = "retired"
PREPARE_UNKNOWN_TYPE = "unknown_type"

# Refusal reason words carried by PrepareRefused and by the denied audit row.
REASON_ALREADY_REGISTERED = "already_registered"
REASON_RETIRED = "retired"
REASON_UNKNOWN_TYPE = "unknown_type"
REASON_TYPE_MISMATCH = "type_mismatch"
REASON_NOT_REGISTERED = "not_registered"

# How a committed preparation reached the fleet.
MODE_NEW = "new"
MODE_REPLACE_PENDING = "replace_pending"
MODE_REPLACE_REGISTERED = "replace_registered"

PREPARE_META_PREFIX = "frame_prep:"
LABEL_META_PREFIX = "frame_label:"
# Reverse of LABEL_META_PREFIX for a label minted on demand for a frame that was
# not prepared from the console: MAC -> label id.
LABEL_OF_META_PREFIX = "frame_label_of:"
_RELEASE_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
_UUID4_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


class PrepareVerdict(NamedTuple):
    """What the console may do with a chip that reported this MAC."""

    verdict: str
    hardware_type: str
    replace_allowed: bool = False


class PrepareResult(NamedTuple):
    """A committed preparation. A new or reset frame has a `pending_id` and
    awaits its pairing code (a reset registered frame has left its owner's
    account and is pending again); `device_id` is set only for the stored
    result of an earlier commit that found a registered frame."""

    label_id: str
    pending_id: str | None
    device_id: str | None
    mode: str


class PreparedRecord(NamedTuple):
    """The preparation record kept in `meta` next to a frame."""

    mac: str
    label_id: str
    hardware_type: str
    release: str
    pack_nominal_mah: int | None
    prepared_at: int
    prepared_by: int | None
    mode: str
    reset_at: int | None
    reset_by: int | None


class PrepareRefused(OpsError):
    """The MAC may not be prepared; the message is the fixed reason word."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Known(NamedTuple):
    verdict: str
    stored_type: str | None


def _prepare_mac(mac: str) -> str:
    text = mac.strip().lower()
    if not fleet_db.is_mac(text):
        raise ValueError("invalid MAC (aa:bb:cc:dd:ee:ff)")
    return text


def _preparable_type(hardware_type: str, environ: Mapping[str, str] | None) -> bool:
    if hardware_type not in hardware.available_types(environ):
        return False
    return not hardware.REGISTRY[hardware_type].simulated


def _known_frame(conn: sqlite3.Connection, mac: str) -> _Known | None:
    """What the fleet already holds for a MAC, else None. A database error
    propagates: no verdict is ever decided from a partial read."""
    device = fleet_db.get_device_by_mac(conn, mac)
    stored = None if device is None else str(device["hardware_type"])
    if device is not None:
        return _Known(PREPARE_REGISTERED, stored)
    pending = fleet_db.get_pending_by_mac(conn, mac)
    if pending is None:
        return None
    stored = str(pending["hardware_type"])
    if pending["status"] == fleet_db.PENDING_STATUS_RETIRED:
        return _Known(PREPARE_RETIRED, stored)
    return _Known(PREPARE_PENDING, stored)


def prepare_verdict(
    conn: sqlite3.Connection,
    state_root: str,
    mac: str,
    hardware_type: str,
    environ: Mapping[str, str] | None = None,
) -> PrepareVerdict:
    """Read-only: `new`, `pending`, `registered`, `retired` or
    `unknown_type` for the MAC a chip reported, and whether an explicit
    replacement could apply (a pending frame, or a registered frame of the
    same hardware type). Never writes."""
    mac = _prepare_mac(mac)
    known = _known_frame(conn, mac)
    preparable = _preparable_type(hardware_type, environ)
    if known is None:
        return PrepareVerdict(PREPARE_NEW if preparable else PREPARE_UNKNOWN_TYPE,
                              hardware_type)
    replaceable = preparable and (
        known.verdict == PREPARE_PENDING
        or (known.verdict == PREPARE_REGISTERED and known.stored_type == hardware_type))
    return PrepareVerdict(known.verdict, hardware_type, replaceable)


def _load_record(conn: sqlite3.Connection, mac: str) -> dict[str, object] | None:
    """The stored record dict of a MAC, or None when absent or unusable."""
    text = fleet_db.meta_get(conn, PREPARE_META_PREFIX + mac)
    if text is None:
        return None
    try:
        record = json.loads(text)
    except ValueError:
        return None
    if not isinstance(record, dict):
        return None
    label = record.get("label_id")
    if not isinstance(label, str) or not _UUID4_RE.fullmatch(label):
        return None
    return record


def _opt_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _to_prepared(mac: str, record: dict[str, object]) -> PreparedRecord | None:
    label, kind = record.get("label_id"), record.get("hardware_type")
    release, mode = record.get("release"), record.get("mode")
    prepared_at = _opt_int(record.get("prepared_at"))
    if not (isinstance(label, str) and isinstance(kind, str) and isinstance(release, str)
            and isinstance(mode, str) and prepared_at is not None):
        return None
    return PreparedRecord(
        mac, label, kind, release, _opt_int(record.get("pack_nominal_mah")),
        prepared_at,
        _opt_int(record.get("prepared_by")), mode,
        _opt_int(record.get("reset_at")), _opt_int(record.get("reset_by")))


def _frame_exists(conn: sqlite3.Connection, mac: str) -> bool:
    return (fleet_db.get_device_by_mac(conn, mac) is not None
            or fleet_db.get_pending_by_mac(conn, mac) is not None)


def _prepared_for_mac(conn: sqlite3.Connection, mac: str) -> PreparedRecord | None:
    record = _load_record(conn, mac)
    if record is None or not _frame_exists(conn, mac):
        return None
    return _to_prepared(mac, record)


def prepared_for_mac(conn: sqlite3.Connection, mac: str) -> PreparedRecord | None:
    """The preparation record of the frame with address `mac`, or None when it
    was not prepared from the console or its frame row is gone."""
    return _prepared_for_mac(conn, mac)


def prepared_record(conn: sqlite3.Connection, label_id: str) -> PreparedRecord | None:
    """The record a printed label id points to, or None for a malformed or
    unknown id and for a record whose frame row is gone."""
    if not isinstance(label_id, str) or not _UUID4_RE.fullmatch(label_id):
        return None
    mac = fleet_db.meta_get(conn, LABEL_META_PREFIX + label_id)
    if mac is None or not fleet_db.is_mac(mac):
        return None
    found = _prepared_for_mac(conn, mac)
    return found if found is not None and found.label_id == label_id else None


class LabelTarget(NamedTuple):
    """What the identity label of a frame needs: its label id, type and MAC address."""

    label_id: str
    hardware_type: str
    mac: str


def _frame_type(conn: sqlite3.Connection, mac: str) -> str | None:
    row = fleet_db.get_device_by_mac(conn, mac) or fleet_db.get_pending_by_mac(conn, mac)
    return None if row is None else str(row["hardware_type"])


def label_target(conn: sqlite3.Connection, label_id: str) -> LabelTarget | None:
    """The label id and hardware type a printed label id points to, or None.

    A frame prepared from the console resolves through its preparation
    record. Any other frame resolves through the reverse key written by
    `label_for_device`, and only while that key still names this label id.
    """
    prepared = prepared_record(conn, label_id)
    if prepared is not None:
        return LabelTarget(prepared.label_id, prepared.hardware_type, prepared.mac)
    if not isinstance(label_id, str) or not _UUID4_RE.fullmatch(label_id):
        return None
    mac = fleet_db.meta_get(conn, LABEL_META_PREFIX + label_id)
    if mac is None or not fleet_db.is_mac(mac):
        return None
    if fleet_db.meta_get(conn, LABEL_OF_META_PREFIX + mac) != label_id:
        return None
    kind = _frame_type(conn, mac)
    return None if kind is None else LabelTarget(label_id, kind, mac)


SELFTEST_CHECKS = ("wifi", "battery", "display")
# One word per check: it passed, it failed, or it failed and the administrator
# confirmed it by name before going on. Nothing measured is ever a word.
SELFTEST_WORDS = ("ok", "failed", "confirmed")
_SELFTEST_OK = SELFTEST_WORDS[0]


def record_selftest(
    conn: sqlite3.Connection,
    actor: fleet_db.AuditActor,
    label_id: str,
    wifi: str,
    battery: str,
    display: str,
) -> bool:
    """Append one audit line for the self-test of the frame a printed label id
    points to: the target is its pending id or device id, the outcome is ok
    when every check is ok and failed otherwise, and the detail holds exactly
    the three words and nothing else. Returns False, writing nothing, when the
    label points to no frame. Raises ValueError for a malformed label id and
    for any word outside SELFTEST_WORDS."""
    words = {"wifi": wifi, "battery": battery, "display": display}
    for word in words.values():
        if not isinstance(word, str) or word not in SELFTEST_WORDS:
            raise ValueError("invalid self-test word")
    if not isinstance(label_id, str) or not _UUID4_RE.fullmatch(label_id):
        raise ValueError("invalid label id")
    outcome = "ok" if all(word == _SELFTEST_OK for word in words.values()) else "failed"
    with fleet_db.transaction(conn):
        record = prepared_record(conn, label_id)
        if record is None:
            return False
        device = fleet_db.get_device_by_mac(conn, record.mac)
        pending = None if device is not None else fleet_db.get_pending_by_mac(conn, record.mac)
        if device is not None:
            target_type, target_id = "device", str(device["id"])
        elif pending is not None:
            target_type, target_id = "pending", str(pending["id"])
        else:
            return False
        fleet_db.audit_append(
            conn, actor, ACTION_SELFTEST, target_type, target_id, outcome, words)
    return True


def existing_label_id(conn: sqlite3.Connection, mac: str) -> str | None:
    """The label id a frame already has (its preparation record's, else the one
    minted for it), or None. Reads only: nothing is created."""
    record = _load_record(conn, mac)
    if record is not None:
        return str(record["label_id"])
    existing = fleet_db.meta_get(conn, LABEL_OF_META_PREFIX + mac)
    if existing is not None and _UUID4_RE.fullmatch(existing):
        return existing
    return None


def label_for_device(conn: sqlite3.Connection, device_id: str) -> str:
    """The label id of a registered frame, minted and stored when it has none.

    A frame prepared from the console keeps the id of its preparation record.
    For any other frame a random id is stored under `frame_label:<id>` (to
    the MAC) and `frame_label_of:<mac>` (to the id); no preparation record is
    invented. The id carries no secret and is the same on every later call.
    Raises NotFound for an unknown frame.
    """
    device = fleet_db.get_device(conn, device_id)
    if device is None:
        raise NotFound("no such frame")
    mac = str(device["mac"])
    with fleet_db.transaction(conn):
        record = _load_record(conn, mac)
        if record is not None:
            return str(record["label_id"])
        existing = fleet_db.meta_get(conn, LABEL_OF_META_PREFIX + mac)
        if existing is not None and _UUID4_RE.fullmatch(existing):
            return existing
        label_id = str(uuid.uuid4())
        fleet_db.meta_set(conn, LABEL_META_PREFIX + label_id, mac)
        fleet_db.meta_set(conn, LABEL_OF_META_PREFIX + mac, label_id)
        return label_id


CONTACT_WAITING = "waiting"
CONTACT_ENROLLED = "enrolled"
CONTACT_SEEN = "seen"
CONTACT_PAIRED = "paired"
CONTACT_REGISTERED = "registered"


class ContactState(NamedTuple):
    """What the fleet records about a prepared frame's first contact. `kind`
    is waiting, enrolled, seen or paired for a frame the device server reads
    from a pending row or has since been claimed, and `registered` for a
    registered frame whose secret was replaced: its contact is the first
    check-in after `since`, read from the frame's own state directory at
    `state_path`."""

    kind: str
    fw_version: str | None = None
    seen_at: int | None = None
    state_path: str | None = None
    since: int | None = None


def prepare_contact(
    conn: sqlite3.Connection, state_root: str, label_id: str
) -> ContactState | None:
    """Read-only first-contact state of the frame a label id points to, or
    None for a malformed or unknown id and for a frame that is gone. Only
    state the device server already writes is read: a token (the chip's
    secret matched), the last poll, and the devices row left by a claim."""
    record = prepared_record(conn, label_id)
    if record is None:
        return None
    contact = fleet_db.get_pending_contact(conn, record.mac)
    if contact is not None:
        if contact.last_seen_at is not None:
            return ContactState(CONTACT_SEEN, contact.fw_version, contact.last_seen_at)
        return ContactState(CONTACT_ENROLLED if contact.enrolled else CONTACT_WAITING)
    device = fleet_db.get_device_by_mac(conn, record.mac)
    if device is None:
        return None
    if record.mode != MODE_REPLACE_REGISTERED:
        return ContactState(CONTACT_PAIRED)
    return ContactState(
        CONTACT_REGISTERED, state_path=str(device["state_path"]),
        since=max(record.prepared_at, record.reset_at or 0))


def _decide_mode(verdict: PrepareVerdict, replace: bool, preparable: bool) -> str:
    """The mode a commit runs in, or PrepareRefused with the reason word."""
    if verdict.verdict == PREPARE_RETIRED:
        raise PrepareRefused(REASON_RETIRED)
    if not preparable:
        raise PrepareRefused(REASON_UNKNOWN_TYPE)
    if verdict.verdict == PREPARE_NEW:
        if replace:
            raise PrepareRefused(REASON_NOT_REGISTERED)
        return MODE_NEW
    if not replace:
        raise PrepareRefused(REASON_ALREADY_REGISTERED)
    if verdict.verdict == PREPARE_PENDING:
        return MODE_REPLACE_PENDING
    if not verdict.replace_allowed:
        raise PrepareRefused(REASON_TYPE_MISMATCH)
    return MODE_REPLACE_REGISTERED


def _prior_result(
    conn: sqlite3.Connection,
    mac: str,
    verdict: PrepareVerdict,
    release: str,
    secret_sha256: str,
) -> PrepareResult | None:
    """The stored result when this exact preparation (same secret hash,
    hardware type and release) was already committed, else None."""
    record = _load_record(conn, mac)
    if record is None or verdict.verdict not in (PREPARE_PENDING, PREPARE_REGISTERED):
        return None
    if record.get("release") != release or record.get("hardware_type") != verdict.hardware_type:
        return None
    table = "pending_devices" if verdict.verdict == PREPARE_PENDING else "devices"
    row = conn.execute(
        f"SELECT id, secret_sha256, hardware_type FROM {table} WHERE mac = ?", (mac,)
    ).fetchone()
    if row is None or row["hardware_type"] != verdict.hardware_type:
        return None
    if not hmac.compare_digest(str(row["secret_sha256"]), secret_sha256):
        return None
    label, mode = str(record["label_id"]), str(record.get("mode", MODE_NEW))
    if table == "pending_devices":
        return PrepareResult(label, str(row["id"]), None, mode)
    return PrepareResult(label, None, str(row["id"]), mode)


def _pack_snapshot(
    hardware_type: str, environ: Mapping[str, str] | None
) -> int | None:
    pack = hardware.get_profile(hardware_type, environ).pack
    return None if pack is None else pack.nominal_mah


def _build_record(
    prior: dict[str, object] | None,
    hardware_type: str,
    release: str,
    mode: str,
    actor: fleet_db.AuditActor,
    ts: int,
    environ: Mapping[str, str] | None,
) -> dict[str, object]:
    """The record to store. A replacement over a frame that already has one
    keeps its label id and first-preparation facts, and its pack
    while the hardware type is unchanged, so a printed label stays valid."""
    replacing = mode != MODE_NEW
    pack = _pack_snapshot(hardware_type, environ)
    if replacing and prior is not None:
        record = dict(prior)
        if prior.get("hardware_type") != hardware_type:
            record["pack_nominal_mah"] = pack
        record.update(hardware_type=hardware_type, release=release, mode=mode,
                      reset_at=ts, reset_by=actor.user_id)
        return record
    record = {
        "label_id": str(uuid.uuid4()), "hardware_type": hardware_type,
        "release": release, "pack_nominal_mah": pack, "prepared_at": ts,
        "prepared_by": actor.user_id, "mode": mode,
    }
    if replacing:
        record.update(reset_at=ts, reset_by=actor.user_id)
    return record


class _Applied(NamedTuple):
    """What a mode wrote: the pending id of the new row, the replaced pending
    id whose pairing directory must go after commit, and the frame that was
    taken off its owner's account (its id and owner) or None."""

    pending_id: str
    replaced: str | None
    detached: tuple[str, int, int] | None


def _detach_registered(
    conn: sqlite3.Connection,
    mac: str,
    hardware_type: str,
    secret_sha256: str,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None,
) -> _Applied:
    """Take a registered frame off its owner's account and park it as a new
    pending frame that nobody has paired yet. The co-managers go with the
    owner. The frame's data directory stays where it is, untouched: a later
    pairing makes a new device with a new directory, and the audit row of the
    reset names the old device id."""
    device = fleet_db.get_device_by_mac(conn, mac)
    if device is None:
        raise PrepareRefused(REASON_NOT_REGISTERED)
    device_id = str(device["id"])
    co_managers = len(fleet_db.list_co_managers(conn, device_id))
    fleet_db.remove_device(conn, mac, actor, via="reset")
    pending_id = fleet_db.register_pending(
        conn, mac, secret_sha256, hardware_type, actor.user_id, environ)
    return _Applied(pending_id, None, (device_id, int(device["owner_user_id"]), co_managers))


def _apply_mode(
    conn: sqlite3.Connection,
    mode: str,
    mac: str,
    hardware_type: str,
    secret_sha256: str,
    actor: fleet_db.AuditActor,
    environ: Mapping[str, str] | None,
) -> _Applied:
    """Write the fleet rows for a mode."""
    if mode == MODE_REPLACE_REGISTERED:
        return _detach_registered(
            conn, mac, hardware_type, secret_sha256, actor, environ)
    replaced: str | None = None
    if mode == MODE_REPLACE_PENDING:
        old = fleet_db.get_pending_by_mac(conn, mac)
        if old is None:
            raise PrepareRefused(REASON_NOT_REGISTERED)
        replaced = str(old["id"])
        fleet_db.delete_pending(conn, replaced)
    pending_id = fleet_db.register_pending(
        conn, mac, secret_sha256, hardware_type, actor.user_id, environ)
    return _Applied(pending_id, replaced, None)


def _reset_detail(
    mac: str,
    hardware_type: str,
    release: str,
    mode: str,
    record: Mapping[str, object],
    applied: _Applied,
    profile: str | None = None,
) -> dict[str, object]:
    """The audit detail of a commit: what was written, the profile chosen
    with a preparation (absent when none was), and, for a registered
    frame that left its owner's account, who it left (the user id only) and
    how many co-managers went with it. Never a secret, a hash or a name."""
    detail: dict[str, object] = {
        "mac": mac, "hardware_type": hardware_type, "release": release,
        "mode": mode, "pack_mah": record["pack_nominal_mah"]}
    if profile is not None:
        detail["profile"] = profile
    if applied.detached is not None:
        device_id, owner, co_managers = applied.detached
        detail.update(
            detached=True, previous_device_id=device_id,
            previous_owner_user_id=owner, co_managers_removed=co_managers,
            pending_id=applied.pending_id)
    return detail


def _commit_in_transaction(
    conn: sqlite3.Connection,
    state_root: str,
    mac: str,
    hardware_type: str,
    release: str,
    secret_sha256: str,
    actor: fleet_db.AuditActor,
    now: int | None,
    environ: Mapping[str, str] | None,
    replace: bool,
    profile: str | None = None,
) -> tuple[PrepareResult, str | None]:
    verdict = prepare_verdict(conn, state_root, mac, hardware_type, environ)
    preparable = _preparable_type(hardware_type, environ)
    if preparable:
        prior = _prior_result(conn, mac, verdict, release, secret_sha256)
        if prior is not None:
            return prior, None
    mode = _decide_mode(verdict, replace, preparable)
    applied = _apply_mode(
        conn, mode, mac, hardware_type, secret_sha256, actor, environ)
    record = _build_record(
        _load_record(conn, mac), hardware_type, release, mode, actor,
        _now(now), environ)
    label_id = str(record["label_id"])
    fleet_db.meta_set(conn, PREPARE_META_PREFIX + mac, json.dumps(record, sort_keys=True))
    if profile is not None:
        frame_profile.write_profile(conn, mac, profile)
    fleet_db.meta_set(conn, LABEL_META_PREFIX + label_id, mac)
    target_type, target_id = (
        ("device", applied.detached[0]) if applied.detached is not None
        else ("pending", applied.pending_id))
    fleet_db.audit_append(
        conn, actor, ACTION_RESET if replace else ACTION_PREPARE,
        target_type, target_id, "ok",
        _reset_detail(mac, hardware_type, release, mode, record, applied, profile))
    return PrepareResult(label_id, applied.pending_id, None, mode), applied.replaced


def _drop_pairing_directory(state_root: str, pending_id: str) -> None:
    try:
        shutil.rmtree(pairing_dir(state_root, pending_id))
    except FileNotFoundError:
        pass
    except OSError:
        _LOG.warning("could not remove a replaced pairing directory")


def prepare_commit(
    conn: sqlite3.Connection,
    state_root: str,
    mac: str,
    hardware_type: str,
    release: str,
    secret_sha256: str,
    actor: fleet_db.AuditActor,
    now: int | None = None,
    environ: Mapping[str, str] | None = None,
    *,
    replace: bool = False,
    claim_sha256: str | None = None,
    profile: str | None = None,
) -> PrepareResult:
    """Register a frame whose flash was verified, in one transaction.

    The verdict is recomputed inside the transaction; a MAC the mode does not
    allow raises PrepareRefused (a denied audit row, reason word only). Only
    the Reset routes pass `replace=True`, and only over a pending frame or a
    registered frame of the same type. A
    registered frame is taken off its owner's account (co-managers, name and
    location go with the device row) and becomes a pending frame again, with
    the same label id, and the audit row names the device and owner it left. The
    SHA-256 of the secret is the only secret-derived value stored, in the
    pending or device row and nowhere else. Repeating the same MAC, hash,
    type and release returns the stored result and writes nothing. A
    database error propagates: an unreadable database never yields an
    answer. `claim_sha256`, when given, is the SHA-256 of the frame's claim
    token and is stored on the pending row written here (the token itself
    never reaches the server).

    `profile` is what the frame shows (one of frame_profile.PROFILES). A
    preparation must carry one (ValueError otherwise, before any write): it is
    stored with the preparation in the same transaction and named in its audit
    row. A Reset never sets one (ValueError) and keeps whatever profile is
    stored."""
    mac = _prepare_mac(mac)
    # fullmatch: `$` would let a trailing newline through.
    if not _SHA256_RE.fullmatch(secret_sha256):
        raise ValueError("secret_sha256 must be 64 lowercase hex characters")
    if claim_sha256 is not None and not _SHA256_RE.fullmatch(claim_sha256):
        raise ValueError("claim_sha256 must be 64 lowercase hex characters")
    if not _RELEASE_RE.fullmatch(release):
        raise ValueError("invalid release name")
    # A preparation always carries a known profile; a Reset carries none.
    if (profile is not None or not replace) and profile not in frame_profile.PROFILES:
        raise ValueError("profile must be one of photo, plane, both")
    if replace and profile is not None:
        raise ValueError("a Reset keeps the stored profile and takes none")
    action = ACTION_RESET if replace else ACTION_PREPARE
    try:
        with fleet_db.transaction(conn):
            result, replaced = _commit_in_transaction(
                conn, state_root, mac, hardware_type, release, secret_sha256,
                actor, now, environ, replace, profile)
            if claim_sha256 is not None and result.pending_id is not None:
                fleet_db.set_pending_claim(conn, result.pending_id, claim_sha256)
    except PrepareRefused as refusal:
        _audit_standalone(
            conn, actor, action, "pending", None, "denied", {"reason": refusal.reason})
        raise
    if replaced is not None:
        _drop_pairing_directory(state_root, replaced)
    return result
