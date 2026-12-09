#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Move the historical live frame's state from the state root into its own
`devices/<id>/` directory.

Run as `python3 -m server.live_frame_migrate --state-dir DIR [--dry-run |
--check | --revert]` from a release directory, by the deploy with the device
server, the companion and the poll timer stopped. It is never run at service
start.

Invariants:
- Idempotent: with no frame left at the legacy state path "." and no journal
  to finish, a run changes nothing.
- Copy, verify, flip, retire: every file is copied into a staging directory
  and checked (hash for plain files, SQLite integrity and row counts for
  `history.db`), the staging directory is renamed into `devices/<id>/`, then
  the `devices` row moves to that path in one transaction, and only then are
  the originals renamed into `retired-legacy/live-frame-<UTC>/`. Nothing is
  ever deleted from the root, so every crash point leaves either the old
  layout (row still ".") or the new one (row moved) fully usable.
- A run killed after any step is finished by the next run: a directory that
  carries this module's marker and whose row still says "." is scratch and is
  rebuilt; a journal whose rows have moved is completed (record, retire).
- Fleet-shared files (registries, firmware, `fleet.db`, locks) stay in the
  root: only the files a frame owns move.
- `--revert` undoes a finished run: originals back, row back to ".", the
  frame directory set aside (never deleted). It is meant for a rollback
  straight after the deploy; data written under `devices/<id>/` since is kept
  in the set-aside directory and is not merged back.
- Output names frame ids, file names and counts only; never file content.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import atomic_io, device_dirs, fleet_db  # noqa: E402

JOURNAL_FILENAME = "live_frame_migration.json"
JOURNAL_VERSION = 1
STATUS_COPIED = "copied"
STATUS_FLIPPED = "flipped"
STATUS_DONE = "done"
STATUS_REVERTED = "reverted"
MARKER_FILENAME = ".live-frame-migration"
STAGING_PREFIX = ".live-migrating-"
RETIRED_DIRNAME = "retired-legacy"
RETIRED_PREFIX = "live-frame-"
POLL_LOCK_FILENAME = "poll.lock"
META_KEY = "live_frame_migrated"
LEGACY_PATH = "."

# What a frame owns in its directory and the live frame still keeps in the root.
FRAME_FILES = (
    "device_config.json", "poll_state.json", "battery_state.json",
    "calendar_rules.json", "calendar_url.secret", "colour_rules.json",
    "panel.bin",
)
FRAME_DIRS = ("gallery",)
HISTORY_FILENAME = device_dirs.HISTORY_FILENAME
HISTORY_SIDECARS = (HISTORY_FILENAME + "-wal", HISTORY_FILENAME + "-shm")

EXIT_PENDING = 10


class MigrationError(Exception):
    """The move cannot run safely; nothing was changed past the last step."""


@dataclass(frozen=True)
class Report:
    lines: list[str]
    pending: bool


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _real_file(path: str) -> bool:
    return os.path.isfile(path) and not os.path.islink(path)


def _fsync_dir(path: str) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# ---- journal -----------------------------------------------------------


def _journal_path(root: str) -> str:
    return os.path.join(root, JOURNAL_FILENAME)


def read_journal(root: str) -> dict[str, object] | None:
    try:
        with open(_journal_path(root), encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise MigrationError("the migration journal is unreadable") from exc
    if not isinstance(doc, dict) or doc.get("version") != JOURNAL_VERSION:
        raise MigrationError("the migration journal has an unknown shape")
    return doc


def _write_journal(root: str, doc: dict[str, object]) -> None:
    atomic_io.atomic_write(_journal_path(root), json.dumps(doc, indent=2) + "\n")


# ---- reading the fleet -------------------------------------------------


def _legacy_ids(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT id FROM devices WHERE state_path = ? ORDER BY id", (LEGACY_PATH,))
    ids = [str(r["id"]) for r in rows]
    for device_id in ids:
        if not device_dirs.is_valid_device_id(device_id):
            raise MigrationError("a legacy frame has an unusable id")
    return ids


def _row_path(conn: sqlite3.Connection, device_id: str) -> str | None:
    row = conn.execute(
        "SELECT state_path FROM devices WHERE id = ?", (device_id,)).fetchone()
    return None if row is None else str(row["state_path"])


def _present_names(root: str) -> list[str]:
    """Names of this frame's items that exist in the root."""
    names = [n for n in FRAME_FILES if os.path.lexists(os.path.join(root, n))]
    names += [n for n in FRAME_DIRS if os.path.lexists(os.path.join(root, n))]
    names += [n for n in (HISTORY_FILENAME, *HISTORY_SIDECARS)
              if os.path.lexists(os.path.join(root, n))]
    return names


# ---- copying and verifying ---------------------------------------------


def _tree_files(top: str) -> dict[str, str]:
    """Relative path -> sha256 of every file under `top`; links are refused."""
    found: dict[str, str] = {}
    for base, dirs, files in os.walk(top):
        for name in dirs + files:
            if os.path.islink(os.path.join(base, name)):
                raise MigrationError("a symbolic link inside the frame state")
        for name in files:
            full = os.path.join(base, name)
            found[os.path.relpath(full, top)] = _sha256(full)
    return found


def _table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])
            for t in tables}


def _copy_history(source: str, target: str) -> None:
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise MigrationError("the copied history failed its integrity check")
        if _table_counts(src) != _table_counts(dst):
            raise MigrationError("the copied history differs from the original")
        dst.execute("PRAGMA journal_mode = DELETE")
    except sqlite3.Error as exc:
        raise MigrationError("the history could not be copied") from exc
    finally:
        src.close()
        dst.close()


def _copy_item(root: str, staging: str, name: str) -> None:
    source = os.path.join(root, name)
    target = os.path.join(staging, name)
    if name in HISTORY_SIDECARS:
        return  # carried by the database copy
    if os.path.islink(source):
        raise MigrationError(f"{name} is a symbolic link")
    if name == HISTORY_FILENAME:
        _copy_history(source, target)
    elif name in FRAME_DIRS:
        before = _tree_files(source)
        shutil.copytree(source, target, symlinks=False)
        if _tree_files(target) != before:
            raise MigrationError(f"{name} changed while it was copied")
    else:
        shutil.copy2(source, target)
        if _sha256(source) != _sha256(target):
            raise MigrationError(f"{name} changed while it was copied")


def _build_staging(root: str, device_id: str, names: list[str]) -> str:
    devices = os.path.join(root, device_dirs.DEVICES_DIRNAME)
    os.makedirs(devices, exist_ok=True)
    staging = os.path.join(devices, STAGING_PREFIX + device_id)
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging)
    for name in names:
        _copy_item(root, staging, name)
    with open(os.path.join(staging, MARKER_FILENAME), "w", encoding="utf-8") as fh:
        fh.write(device_id + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    _fsync_dir(staging)
    return staging


def _install_directory(root: str, device_id: str, staging: str) -> str:
    """Rename the verified staging directory into place. A directory already
    there is scratch only when it carries this module's marker."""
    target = os.path.join(root, device_dirs.DEVICES_DIRNAME, device_id)
    if os.path.lexists(target):
        if not _real_file(os.path.join(target, MARKER_FILENAME)):
            raise MigrationError(f"devices/{device_id} exists and is not scratch")
        shutil.rmtree(target)
    os.rename(staging, target)
    _fsync_dir(os.path.dirname(target))
    return target


# ---- flipping and retiring ---------------------------------------------


def _flip_rows(conn: sqlite3.Connection, ids: list[str]) -> None:
    with fleet_db.transaction(conn):
        for device_id in ids:
            conn.execute(
                "UPDATE devices SET state_path = ? WHERE id = ? AND state_path = ?",
                (device_dirs.state_path_for(device_id), device_id, LEGACY_PATH))
        fleet_db.meta_set(conn, META_KEY, fleet_db.utc_now_iso())


def _retire_originals(root: str, journal: dict[str, object]) -> list[str]:
    names = [str(n) for n in journal.get("items", [])]  # type: ignore[attr-defined]
    aside = os.path.join(root, RETIRED_DIRNAME, RETIRED_PREFIX + str(journal["stamp"]))
    moved: list[str] = []
    for name in names:
        source = os.path.join(root, name)
        if not os.path.lexists(source):
            continue
        os.makedirs(aside, exist_ok=True)
        os.rename(source, os.path.join(aside, name))
        moved.append(name)
    return moved


def _drop_markers(root: str, journal: dict[str, object]) -> None:
    for device_id in journal.get("ids", []):  # type: ignore[attr-defined]
        marker = os.path.join(
            root, device_dirs.DEVICES_DIRNAME, str(device_id), MARKER_FILENAME)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(marker)


def _finish(root: str, journal: dict[str, object]) -> list[str]:
    device_dirs.record_live_macs(root, frozenset())
    moved = _retire_originals(root, journal)
    _drop_markers(root, journal)
    journal["status"] = STATUS_DONE
    _write_journal(root, journal)
    return moved


# ---- orchestration -----------------------------------------------------


def _open_fleet(state_dir: str, write: bool) -> sqlite3.Connection | None:
    try:
        conn = fleet_db.connect(state_dir) if write else fleet_db.connect_readonly(state_dir)
    except fleet_db.FleetDbAbsent:
        return None
    if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
        conn.close()
        return None
    return conn


def _unfinished(conn: sqlite3.Connection, journal: dict[str, object] | None) -> bool:
    """A journal whose frames have all moved but whose clean-up is not done."""
    if journal is None or journal.get("status") in (STATUS_DONE, STATUS_REVERTED):
        return False
    ids = [str(i) for i in journal.get("ids", [])]  # type: ignore[attr-defined]
    return bool(ids) and all(
        _row_path(conn, i) == device_dirs.state_path_for(i) for i in ids)


def plan(state_dir: str) -> Report:
    """What a run would do; opens nothing for writing."""
    conn = _open_fleet(state_dir, write=False)
    if conn is None:
        return Report(["nothing to do: no migrated fleet.db"], False)
    try:
        ids = _legacy_ids(conn)
        unfinished = _unfinished(conn, read_journal(state_dir))
    finally:
        conn.close()
    lines = [f"would move the live frame state into devices/{i}/ and set its path"
             for i in ids]
    if unfinished:
        lines.append("would finish a previous run (record and retire the originals)")
    if not lines:
        return Report(["nothing to do"], False)
    lines.append(f"would keep the originals in {RETIRED_DIRNAME}/")
    return Report(lines, True)


def _move_all(state_dir: str, conn: sqlite3.Connection, ids: list[str]) -> list[str]:
    names = _present_names(state_dir)
    stamp = _utc_stamp()
    journal: dict[str, object] = {
        "version": JOURNAL_VERSION, "status": STATUS_COPIED, "stamp": stamp,
        "ids": ids, "items": names}
    for device_id in ids:
        staging = _build_staging(state_dir, device_id, names)
        _install_directory(state_dir, device_id, staging)
    _write_journal(state_dir, journal)
    _flip_rows(conn, ids)
    journal["status"] = STATUS_FLIPPED
    _write_journal(state_dir, journal)
    moved = _finish(state_dir, journal)
    return [f"moved {len(names)} item(s) into devices/{i}/" for i in ids] + [
        f"kept the originals in {RETIRED_DIRNAME}/{RETIRED_PREFIX}{stamp}/" if moved
        else "no original left to keep"]


def migrate(state_dir: str) -> Report:
    """Run the move; see the module docstring for the order and the crash
    behaviour. Raises MigrationError when it cannot run safely."""
    conn = _open_fleet(state_dir, write=True)
    if conn is None:
        return Report(["nothing to do: no migrated fleet.db"], False)
    try:
        with _poll_lock(state_dir):
            journal = read_journal(state_dir)
            if _unfinished(conn, journal):
                assert journal is not None
                _finish(state_dir, journal)
                return Report(["finished a previous run"], True)
            ids = _legacy_ids(conn)
            if not ids:
                return Report(["nothing to do"], False)
            return Report(_move_all(state_dir, conn, ids), True)
    finally:
        conn.close()


@contextlib.contextmanager
def _poll_lock(state_dir: str) -> Iterator[None]:
    try:
        with atomic_io.exclusive_lock(
                os.path.join(state_dir, POLL_LOCK_FILENAME), 0, blocking=False):
            yield
    except atomic_io.LockBusy as exc:
        raise MigrationError("a poll is running; stop the services first") from exc


def revert(state_dir: str) -> Report:
    """Undo a finished run (see the module docstring)."""
    journal = read_journal(state_dir)
    if journal is None or journal.get("status") not in (STATUS_DONE, STATUS_FLIPPED):
        return Report(["nothing to revert"], False)
    conn = _open_fleet(state_dir, write=True)
    if conn is None:
        raise MigrationError("no migrated fleet.db to revert")
    try:
        with _poll_lock(state_dir):
            return _revert(state_dir, conn, journal)
    finally:
        conn.close()


def _revert(state_dir: str, conn: sqlite3.Connection,
            journal: dict[str, object]) -> Report:
    ids = [str(i) for i in journal["ids"]]  # type: ignore[attr-defined]
    items = [str(n) for n in journal["items"]]  # type: ignore[attr-defined]
    stamp = str(journal["stamp"])
    aside = os.path.join(state_dir, RETIRED_DIRNAME, RETIRED_PREFIX + stamp)
    for name in items:
        if os.path.lexists(os.path.join(state_dir, name)):
            raise MigrationError(f"{name} exists in the root: cannot revert")
    kept = os.path.join(state_dir, RETIRED_DIRNAME, f"{RETIRED_PREFIX}reverted-{stamp}")
    os.makedirs(kept, exist_ok=True)
    for device_id in ids:
        directory = os.path.join(state_dir, device_dirs.DEVICES_DIRNAME, device_id)
        if os.path.lexists(directory):
            os.rename(directory, os.path.join(kept, device_id))
    for name in items:
        if os.path.lexists(os.path.join(aside, name)):
            os.rename(os.path.join(aside, name), os.path.join(state_dir, name))
    with fleet_db.transaction(conn):
        for device_id in ids:
            conn.execute("UPDATE devices SET state_path = ? WHERE id = ?",
                         (LEGACY_PATH, device_id))
    macs = {str(r["mac"]) for r in conn.execute(
        "SELECT mac FROM devices WHERE state_path = ?", (LEGACY_PATH,))}
    device_dirs.record_live_macs(state_dir, macs)
    journal["status"] = STATUS_REVERTED
    _write_journal(state_dir, journal)
    return Report([f"restored the live frame state of {len(ids)} frame(s)",
                   f"kept the frame directories in {RETIRED_DIRNAME}/"], True)


# ---- command line ------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Move the live frame's state into devices/<id>/.")
    ap.add_argument("--state-dir", required=True)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="report what would change, write nothing")
    mode.add_argument("--check", action="store_true",
                      help="like --dry-run; exit 10 when work is pending")
    mode.add_argument("--revert", action="store_true",
                      help="undo a finished run (rollback)")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.dry_run or args.check:
            report = plan(args.state_dir)
        elif args.revert:
            report = revert(args.state_dir)
        else:
            report = migrate(args.state_dir)
    except MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (sqlite3.Error, OSError, fleet_db.FleetDbError) as exc:
        print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 1
    for line in report.lines:
        print(line)
    if args.check and report.pending:
        return EXIT_PENDING
    return 0


if __name__ == "__main__":
    sys.exit(main())
