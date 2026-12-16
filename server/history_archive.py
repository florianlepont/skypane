# SPDX-License-Identifier: AGPL-3.0-only
"""Archive a frame's `history.db` before an operation destroys or orphans it.

Leaf module: stdlib plus `server.device_dirs`. The archive is a gzip file of a
consistent `VACUUM INTO` copy, stored under `<state root>/history-archive/`,
which the nightly backup carries. Restore it with `gunzip` and open it with
`sqlite3`.

Security invariants:
- A file name is built only from a validated device id, a UTC stamp, a fixed
  reason word and a random suffix. The target path of `VACUUM INTO` is a bound
  parameter, never spliced into SQL.
- The source directory comes from `device_dirs.resolve_state_dir`; a symlinked
  or non-regular `history.db` and a symlinked archive directory are refused.
- Every artefact is written under a `.tmp` name (the backup never ships those)
  and published with one `os.replace` after an fsync. A failure removes every
  partial file and raises `ArchiveError`; nothing is ever half-published.
- The copy never blocks the device server: `VACUUM INTO` takes a read
  snapshot, so a writer keeps working.
"""
from __future__ import annotations

import gzip
import os
import secrets
import sqlite3
import zlib
from datetime import datetime, timezone
from typing import NamedTuple

from server import device_dirs

ARCHIVE_DIRNAME = "history-archive"
REASONS = ("reactivate", "remove")

_ARCHIVE_DIR_MODE = 0o750
_ARCHIVE_FILE_MODE = 0o640
_COPY_SUFFIX = ".sqlite.tmp"
_FINAL_SUFFIX = ".sqlite.gz"
_PARTIAL_SUFFIX = ".sqlite.gz.tmp"
_CHUNK = 1 << 20
_GZIP_LEVEL = 6
_SOURCE_BUSY_TIMEOUT_S = 30


class ArchiveError(Exception):
    """The archive could not be written; nothing is left behind."""


class ArchiveResult(NamedTuple):
    file_name: str
    bytes: int
    rows: int


def _validate(state_path: str, device_id: str, reason: str) -> None:
    if not isinstance(device_id, str) or not device_dirs.is_valid_device_id(device_id):
        raise ArchiveError("invalid device id")
    if reason not in REASONS:
        raise ArchiveError("invalid archive reason")
    if state_path != device_dirs.state_path_for(device_id):
        raise ArchiveError("state path does not belong to this frame")


def _source_path(root: str, state_path: str) -> str | None:
    """The frame's `history.db`, or None when the frame has none."""
    try:
        directory = device_dirs.resolve_state_dir(root, state_path)
    except ValueError as exc:
        raise ArchiveError("invalid state path") from exc
    source = os.path.join(directory, device_dirs.HISTORY_FILENAME)
    if not os.path.lexists(source):
        return None
    if os.path.islink(source) or not os.path.isfile(source):
        raise ArchiveError("history.db is not a regular file")
    return source


def _archive_directory(root: str) -> str:
    """Create `<root>/history-archive` (0750) unless it is already a real directory."""
    path = os.path.join(root, ARCHIVE_DIRNAME)
    if os.path.lexists(path):
        if os.path.islink(path) or not os.path.isdir(path):
            raise ArchiveError("the archive path is not a directory")
        return path
    os.mkdir(path, _ARCHIVE_DIR_MODE)
    os.chmod(path, _ARCHIVE_DIR_MODE)
    return path


def _copy_database(source: str, target: str) -> int:
    """Write a consistent copy of `source` to `target`; returns its device_health rows."""
    src = sqlite3.connect(source, timeout=_SOURCE_BUSY_TIMEOUT_S)
    try:
        # VACUUM INTO needs a write-capable handle but never writes `source`.
        src.execute("VACUUM INTO ?", (target,))
    finally:
        src.close()
    copy = sqlite3.connect(target)
    try:
        check = copy.execute("PRAGMA quick_check").fetchone()
        if check is None or check[0] != "ok":
            raise ArchiveError("the copy failed its integrity check")
        has_table = copy.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'device_health'"
        ).fetchone()
        if has_table is None:
            return 0
        return int(copy.execute("SELECT count(*) FROM device_health").fetchone()[0])
    finally:
        copy.close()


def _fsync_directory(path: str) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _compress(plain: str, partial: str) -> None:
    """Stream `plain` through gzip into `partial` and fsync it."""
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _ARCHIVE_FILE_MODE)
    with os.fdopen(fd, "wb") as out:
        with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=_GZIP_LEVEL, mtime=0) as gz:
            with open(plain, "rb") as src:
                for chunk in iter(lambda: src.read(_CHUNK), b""):
                    gz.write(chunk)
        out.flush()
        os.fsync(out.fileno())


def _read_back(path: str) -> int:
    """Decompress `path` fully (the gzip trailer checks the CRC); returns its size."""
    total = 0
    with gzip.open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            total += len(chunk)
    return total


def _remove_quietly(*paths: str) -> None:
    for path in paths:
        try:
            os.remove(path)
        except OSError:
            pass


def archive_history(
    root: str,
    state_path: str,
    device_id: str,
    reason: str,
    now: datetime | None = None,
) -> ArchiveResult | None:
    """Archive the frame's `history.db`; None when the frame has none.

    `state_path` is `devices/<device_id>`. Raises ArchiveError, leaving no file, on any
    refusal or failure.
    """
    _validate(state_path, device_id, reason)
    source = _source_path(root, state_path)
    if source is None:
        return None
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    stem = f"{device_id}-{stamp}-{reason}-{secrets.token_hex(4)}"
    directory = ""
    plain = partial = final = ""
    try:
        directory = _archive_directory(root)
        plain = os.path.join(directory, stem + _COPY_SUFFIX)
        partial = os.path.join(directory, stem + _PARTIAL_SUFFIX)
        final = os.path.join(directory, stem + _FINAL_SUFFIX)
        rows = _copy_database(source, plain)
        _compress(plain, partial)
        os.replace(partial, final)
        _fsync_directory(directory)
        if _read_back(final) != os.path.getsize(plain):
            raise ArchiveError("the archive does not read back whole")
        size = os.path.getsize(final)
    except (sqlite3.Error, OSError, EOFError, zlib.error, ArchiveError) as exc:
        if directory:
            _remove_quietly(plain, partial, final)
        if isinstance(exc, ArchiveError):
            raise
        raise ArchiveError(f"archive failed: {type(exc).__name__}") from exc
    _remove_quietly(plain)
    return ArchiveResult(os.path.basename(final), size, rows)


def archives_of(root: str, device_id: str) -> list[str]:
    """The paths of a frame's history archives, partial files included.

    A name belongs to the frame when it starts with its validated device id
    and a dash; nothing outside `<root>/history-archive/` is ever listed,
    and a symlinked archive directory lists nothing.
    """
    if not device_dirs.is_valid_device_id(device_id):
        raise ArchiveError("invalid device id")
    path = os.path.join(root, ARCHIVE_DIRNAME)
    if os.path.islink(path) or not os.path.isdir(path):
        return []
    prefix = device_id + "-"
    return sorted(
        os.path.join(path, name) for name in os.listdir(path)
        if name.startswith(prefix) and not os.path.islink(os.path.join(path, name)))
