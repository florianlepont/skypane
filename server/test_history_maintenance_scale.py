#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""One year of a fast-waking frame (60 readings an hour) through the nightly
job: finishes in bounded time, the file shrinks, no reading is lost, and the
backup of the result still restores."""
import importlib.util
import io
import os
import sqlite3
import sys
import tarfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.history_db as history_db  # noqa: E402
import server.history_maintenance as history_maintenance  # noqa: E402

DEVICE = "d_aaaaaaaa"
YEAR_ROWS = 365 * 24 * 60
START = datetime(2025, 6, 1, tzinfo=timezone.utc)
NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
TIME_BOUND_S = 60


def _load_backup_module():
    path = Path(REPO_ROOT) / "deploy" / "backup" / "skypane_backup.py"
    spec = importlib.util.spec_from_file_location("skypane_backup_scale", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _seed_year(directory):
    """A populated file at auto_vacuum 0 holding a year of one-minute readings."""
    conn = history_db.connect(str(directory))
    rows = (
        (history_db.utc_text(START + timedelta(minutes=minute)), 3000 + (minute * 7) % 1200)
        for minute in range(YEAR_ROWS))
    conn.executemany("INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)", rows)
    conn.commit()
    conn.close()
    plain = sqlite3.connect(str(directory / "history.db"), isolation_level=None)
    plain.execute("PRAGMA auto_vacuum=NONE")
    plain.execute("VACUUM")
    plain.close()


def _counts(path):
    conn = sqlite3.connect(str(path))
    try:
        raw = conn.execute("SELECT count(*) FROM device_health").fetchone()[0]
        rolled = conn.execute(
            "SELECT coalesce(sum(row_count), 0) FROM device_health_hourly").fetchone()[0]
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()
    return raw, rolled, check


@pytest.mark.slow
def test_a_year_at_sixty_readings_an_hour_is_bounded_and_backs_up(tmp_path):
    state = tmp_path / "state"
    directory = state / "devices" / DEVICE
    directory.mkdir(parents=True)
    _seed_year(directory)
    size_before = os.path.getsize(directory / "history.db")

    began = time.monotonic()
    code = history_maintenance.run(str(state), NOW, out=io.StringIO())
    elapsed = time.monotonic() - began

    assert code == 0
    assert elapsed < TIME_BOUND_S
    assert os.path.getsize(directory / "history.db") < 0.6 * size_before
    raw, rolled, check = _counts(directory / "history.db")
    assert raw + rolled == YEAR_ROWS
    assert raw > 0 and rolled > 0
    assert check == "ok"

    backup = _load_backup_module()
    archives = tmp_path / "archives"
    assert backup.backup(str(state), str(archives), 3) == 0
    archive = next(path for path in archives.iterdir() if path.name.endswith(".tar.gz"))
    restored = tmp_path / "restored"
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(restored, filter="data")
    assert _counts(restored / "devices" / DEVICE / "history.db") == (raw, rolled, "ok")
