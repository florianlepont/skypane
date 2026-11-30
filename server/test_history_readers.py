#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The battery readers answer the same before and after the nightly roll-up
turns old raw rows into hourly rows: daily averages, the chart window, the
Readings table and the newest reading.
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.history_db as history_db  # noqa: E402
import server.history_maintenance as history_maintenance  # noqa: E402

NOW = datetime(2026, 11, 29, 12, 20, 0, tzinfo=timezone.utc)
# Spans both Europe/Paris clock changes of 2026 (29 March and 25 October).
SERIES_START = datetime(2026, 2, 1, 0, 3, 0, tzinfo=timezone.utc)
READING_EVERY = timedelta(minutes=20)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0)


def _battery_for(index):
    """A deterministic reading; every seventh one is missing."""
    if index % 7 == 3:
        return None
    return 3300 + (index * 37) % 900


def _seed_series(state_dir, start=SERIES_START, end=NOW):
    conn = history_db.connect(str(state_dir))
    try:
        rows = []
        moment = start
        index = 0
        while moment <= end:
            rows.append((history_db.utc_text(moment), _battery_for(index), "1.0.0"))
            moment += READING_EVERY
            index += 1
        conn.executemany(
            "INSERT INTO device_health (ts, battery_mv, fw_version) VALUES (?, ?, ?)",
            rows)
        conn.commit()
    finally:
        conn.close()
    return len(rows)


def _read(state_dir, reader):
    conn = history_db.connect(str(state_dir))
    try:
        return reader(conn)
    finally:
        conn.close()


def _prune(state_dir):
    return history_maintenance.rollup_file(str(state_dir), NOW)


def _chart_since():
    return (NOW - timedelta(days=history_db.RAW_RETENTION_DAYS)).isoformat(
        timespec="seconds")


def test_unbounded_daily_averages_unchanged_after_a_prune(tmp_path):
    seeded = _seed_series(tmp_path)
    before = _read(tmp_path, history_db.daily_battery_averages)

    stats = _prune(tmp_path)

    assert stats.rows_rolled > seeded // 2
    after = _read(tmp_path, history_db.daily_battery_averages)
    assert len(before) > 250
    assert after == before


def test_daily_averages_unchanged_for_an_hour_aligned_since_older_than_raw(tmp_path):
    _seed_series(tmp_path)
    since = "2026-05-01T06:00:00+00:00"
    before = _read(tmp_path, lambda c: history_db.daily_battery_averages(c, since=since))

    _prune(tmp_path)

    after = _read(tmp_path, lambda c: history_db.daily_battery_averages(c, since=since))
    assert before[-1]["ts"] == "2026-05-01"
    assert after == before


def test_daily_averages_cover_the_paris_dst_days_after_a_prune(tmp_path):
    _seed_series(tmp_path)
    before = {r["ts"]: r for r in _read(tmp_path, history_db.daily_battery_averages)}

    _prune(tmp_path)

    after = {r["ts"]: r for r in _read(tmp_path, history_db.daily_battery_averages)}
    for day in ("2026-03-29", "2026-03-30"):
        assert day in before
        assert after[day] == before[day]


def test_chart_window_and_readings_unchanged_after_a_prune(tmp_path):
    _seed_series(tmp_path)
    since = _chart_since()

    def snapshot(conn):
        return (
            history_db.daily_battery_averages(conn, since=since),
            history_db.recent_device_health(conn, limit=200),
            history_db.latest_device_health(conn),
        )

    before = _read(tmp_path, snapshot)

    stats = _prune(tmp_path)

    assert stats.rows_rolled > 0
    assert _read(tmp_path, snapshot) == before


def test_file_without_the_hourly_table_answers_from_raw_rows(tmp_path):
    _seed_series(tmp_path, start=NOW - timedelta(days=5))
    expected = _read(tmp_path, history_db.daily_battery_averages)
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    try:
        conn.execute("DROP TABLE device_health_hourly")
        conn.commit()
    finally:
        conn.close()

    read_only = sqlite3.connect(
        "file:%s?mode=ro" % (tmp_path / "history.db"), uri=True)
    read_only.row_factory = sqlite3.Row
    try:
        rows = history_db.daily_battery_averages(read_only)
    finally:
        read_only.close()

    assert rows == expected
    assert len(rows) >= 5
