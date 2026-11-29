#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""server.history_archive: a gzip of a consistent VACUUM INTO copy, published
whole or not at all."""
import gzip
import os
import sqlite3
import stat
import sys
from datetime import datetime, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.history_archive as history_archive  # noqa: E402
import server.history_db as history_db  # noqa: E402
import server.history_maintenance as history_maintenance  # noqa: E402

DEVICE = "d_0a1b2c3d"
NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
STAMP = datetime(2026, 11, 29, 12, 30, 5, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0)


def _seed(directory, rows=40, roll_up=True):
    """A history.db with `rows` readings, the older half rolled into hourly rows."""
    os.makedirs(directory, exist_ok=True)
    conn = history_db.connect(str(directory))
    for i in range(rows):
        day = 1 + i // 24
        month = "01" if i % 2 else "05"
        history_db.record_device_health(
            conn, f"2026-{month}-{day:02d}T{i % 24:02d}:00:{i % 60:02d}Z",
            battery_mv=3600 + i, fw_version="1.0")
    conn.close()
    if roll_up:
        history_maintenance.rollup_file(str(directory), NOW)


def _dump(path, table):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
    finally:
        conn.close()


def _gunzip(archive, target):
    with gzip.open(archive, "rb") as src, open(target, "wb") as out:
        out.write(src.read())


def _archive_dir(root):
    return os.path.join(root, history_archive.ARCHIVE_DIRNAME)


def _leftovers(root):
    directory = _archive_dir(root)
    if not os.path.isdir(directory):
        return []
    return sorted(os.listdir(directory))


def test_round_trip_preserves_raw_and_hourly_rows(tmp_path):
    root = str(tmp_path)
    frame = tmp_path / "devices" / DEVICE
    _seed(frame)
    result = history_archive.archive_history(
        root, f"devices/{DEVICE}", DEVICE, "reactivate", now=STAMP)
    assert result is not None
    assert result.file_name.startswith(f"{DEVICE}-20261129T123005Z-reactivate-")
    assert result.file_name.endswith(".sqlite.gz")
    assert _leftovers(root) == [result.file_name]
    assert result.bytes == os.path.getsize(os.path.join(_archive_dir(root), result.file_name))
    plain = str(tmp_path / "restored.sqlite")
    _gunzip(os.path.join(_archive_dir(root), result.file_name), plain)
    source = str(frame / "history.db")
    for table in ("device_health", "device_health_hourly"):
        assert _dump(plain, table) == _dump(source, table)
    assert _dump(plain, "device_health_hourly"), "the fixture must roll something up"
    assert result.rows == len(_dump(source, "device_health"))


def test_live_layout_archives_the_root_history(tmp_path):
    root = str(tmp_path)
    _seed(tmp_path, rows=5, roll_up=False)
    result = history_archive.archive_history(root, ".", DEVICE, "remove", now=STAMP)
    assert result is not None and result.rows == 5
    assert "-remove-" in result.file_name


def test_a_frame_without_history_returns_none_and_writes_nothing(tmp_path):
    root = str(tmp_path)
    os.makedirs(tmp_path / "devices" / DEVICE)
    assert history_archive.archive_history(
        root, f"devices/{DEVICE}", DEVICE, "reassign") is None
    assert not os.path.exists(_archive_dir(root))


@pytest.mark.parametrize(
    "state_path,device_id,reason",
    [
        ("devices/d_0a1b2c3d", "d_0a1b2c3", "remove"),
        ("devices/d_0a1b2c3d", "../etc/passwd", "remove"),
        ("devices/d_0a1b2c3d", DEVICE, "wipe"),
        ("devices/d_0a1b2c3d", DEVICE, ""),
        ("devices/d_ffffffff", DEVICE, "remove"),
        ("devices/../x", DEVICE, "remove"),
    ],
)
def test_invalid_inputs_are_refused_without_a_file(tmp_path, state_path, device_id, reason):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=3, roll_up=False)
    with pytest.raises(history_archive.ArchiveError):
        history_archive.archive_history(root, state_path, device_id, reason)
    assert _leftovers(root) == []


def test_a_symlinked_history_db_is_refused(tmp_path):
    root = str(tmp_path)
    frame = tmp_path / "devices" / DEVICE
    frame.mkdir(parents=True)
    real = tmp_path / "elsewhere.db"
    sqlite3.connect(str(real)).close()
    os.symlink(real, frame / "history.db")
    with pytest.raises(history_archive.ArchiveError):
        history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert _leftovers(root) == []


@pytest.mark.parametrize("kind", ["file", "symlink"])
def test_an_archive_path_that_is_not_a_directory_is_refused(tmp_path, kind):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=3, roll_up=False)
    target = tmp_path / "other"
    target.mkdir()
    if kind == "file":
        (tmp_path / history_archive.ARCHIVE_DIRNAME).write_text("not a directory")
    else:
        os.symlink(target, tmp_path / history_archive.ARCHIVE_DIRNAME)
    with pytest.raises(history_archive.ArchiveError):
        history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert os.listdir(target) == []


def test_the_directory_is_created_0750(tmp_path):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=3, roll_up=False)
    history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert stat.S_IMODE(os.stat(_archive_dir(root)).st_mode) == 0o750


def test_a_corrupt_history_is_refused_and_leaves_nothing(tmp_path):
    root = str(tmp_path)
    frame = tmp_path / "devices" / DEVICE
    frame.mkdir(parents=True)
    (frame / "history.db").write_bytes(b"this is not a database" * 100)
    with pytest.raises(history_archive.ArchiveError):
        history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert _leftovers(root) == []


@pytest.mark.parametrize("failing", ["_compress", "_read_back", "_fsync_directory"])
def test_an_injected_failure_leaves_no_partial_or_final_file(tmp_path, monkeypatch, failing):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=10, roll_up=False)

    def boom(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(history_archive, failing, boom)
    with pytest.raises(history_archive.ArchiveError):
        history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert _leftovers(root) == []


def test_two_archives_in_the_same_second_do_not_collide(tmp_path):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=3, roll_up=False)
    first = history_archive.archive_history(
        root, f"devices/{DEVICE}", DEVICE, "remove", now=STAMP)
    second = history_archive.archive_history(
        root, f"devices/{DEVICE}", DEVICE, "remove", now=STAMP)
    assert first is not None and second is not None
    assert first.file_name != second.file_name
    assert len(_leftovers(root)) == 2


def test_the_archive_is_a_valid_gzip_with_a_checked_trailer(tmp_path):
    root = str(tmp_path)
    _seed(tmp_path / "devices" / DEVICE, rows=30, roll_up=False)
    result = history_archive.archive_history(root, f"devices/{DEVICE}", DEVICE, "remove")
    assert result is not None
    path = os.path.join(_archive_dir(root), result.file_name)
    assert history_archive._read_back(path) > 0
    with open(path, "r+b") as fh:
        fh.seek(-8, os.SEEK_END)
        fh.write(b"\xff" * 8)
    with pytest.raises((OSError, EOFError)):
        history_archive._read_back(path)
