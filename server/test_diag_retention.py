#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The 90-day retention of diagnostic data: the diagnostic columns of old
`device_health` rows are cleared and old `device_events` rows are deleted,
battery readings are never touched, and the prune is bounded, repeatable and
independent of the batch size.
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

import server.diag_report as diag_report  # noqa: E402
import server.history_db as history_db  # noqa: E402
import server.history_diag as history_diag  # noqa: E402
import server.history_maintenance as history_maintenance  # noqa: E402

NOW = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
DIAG_VALUES = {
    "diag_crash_stage": "wifi", "diag_reset_reason": 3, "diag_reset_count": 7,
    "diag_heap_min": 120000, "diag_psram_min": 3000000, "diag_wifi_reason": 15,
    "diag_wifi_channel": 6, "diag_panel_busy": 2, "diag_panel_driver": 1,
}


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0)


def _text(moment):
    return history_db.utc_text(moment)


def _aged(days, seconds=0):
    return _text(NOW - timedelta(days=days, seconds=seconds))


def _insert_health(conn, ts, battery, diag=True, **extra):
    columns = {"ts": ts, "battery_mv": battery, "fw_version": "1.2.3",
               "boot_reason": "timer", "rssi": "-61"}
    columns.update(extra)
    if diag:
        columns.update(DIAG_VALUES)
    conn.execute(
        "INSERT INTO device_health (" + ", ".join(columns) + ") VALUES ("
        + ", ".join("?" * len(columns)) + ")", list(columns.values()))


def _insert_event(conn, ts, code="wifi", value=1):
    conn.execute(
        "INSERT INTO device_events (ts, day, kind, code, value, extra) "
        "VALUES (?, ?, 'failed_wake', ?, ?, 0)", (ts, ts[:10], code, value))


def _open(tmp_path):
    conn = history_db.connect(str(tmp_path))
    conn.row_factory = sqlite3.Row
    return conn


def _rows(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM device_health ORDER BY id")]
    finally:
        conn.close()


def _events(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    try:
        return [row[0] for row in conn.execute(
            "SELECT ts FROM device_events ORDER BY id")]
    finally:
        conn.close()


def _is_cleared(row):
    return all(row[name] is None for name in diag_report.DIAG_COLUMNS)


def _prune(tmp_path, **kwargs):
    return history_maintenance.prune_diagnostics_file(str(tmp_path), NOW, **kwargs)


def _seed_mixed(tmp_path, old=20):
    """`old` rows and events past the retention, and a few inside it."""
    conn = _open(tmp_path)
    for index in range(old):
        _insert_health(conn, _aged(91, index * 60), 3000 + index)
        _insert_event(conn, _aged(95, index * 60), value=index)
    for index in range(3):
        _insert_health(conn, _aged(10, index * 60), 3900 + index)
        _insert_event(conn, _aged(10, index * 60), value=100 + index)
    conn.commit()
    conn.close()


def test_rows_older_than_retention_lose_their_diag_columns(tmp_path):
    conn = _open(tmp_path)
    _insert_health(conn, _aged(91), 3001)
    _insert_health(conn, _aged(89), 3002)
    conn.commit()
    conn.close()

    stats = _prune(tmp_path)

    old, recent = _rows(tmp_path)
    assert _is_cleared(old)
    assert {name: recent[name] for name in diag_report.DIAG_COLUMNS} == DIAG_VALUES
    assert stats == history_maintenance.DiagPruneStats(1, 0)


def test_the_cut_off_is_exactly_the_retention_horizon(tmp_path):
    assert history_diag.DIAG_RETENTION_DAYS == 90
    conn = _open(tmp_path)
    _insert_health(conn, _aged(90, 1), 3001)
    _insert_health(conn, _aged(90), 3002)
    _insert_health(conn, _aged(90, -1), 3003)
    conn.commit()
    conn.close()

    _prune(tmp_path)

    just_past, on_the_line, just_inside = _rows(tmp_path)
    assert _is_cleared(just_past)
    assert not _is_cleared(on_the_line)
    assert not _is_cleared(just_inside)


def test_battery_columns_and_row_count_are_untouched(tmp_path):
    _seed_mixed(tmp_path)
    battery_columns = [
        name for name in _rows(tmp_path)[0] if name not in diag_report.DIAG_COLUMNS]
    before = _rows(tmp_path)

    _prune(tmp_path)

    after = _rows(tmp_path)
    assert len(after) == len(before) == 23
    assert [{name: row[name] for name in battery_columns} for row in after] == [
        {name: row[name] for name in battery_columns} for row in before]
    assert "battery_mv" in battery_columns and "rssi" in battery_columns
    assert sum(1 for row in after if _is_cleared(row)) == 20


def test_old_events_are_deleted(tmp_path):
    _seed_mixed(tmp_path)

    stats = _prune(tmp_path)

    assert stats.events_deleted == 20
    assert _events(tmp_path) == [_aged(10, index * 60) for index in range(3)]


def test_undatable_rows_are_left_alone(tmp_path):
    conn = _open(tmp_path)
    for index, stamp in enumerate(("not a date", "", "0000", "yesterday T10")):
        _insert_health(conn, stamp, 3000 + index)
        _insert_event(conn, stamp, value=index)
    conn.commit()
    before_rows = _rows(tmp_path)

    stats = _prune(tmp_path)

    assert _rows(tmp_path) == before_rows
    assert len(_events(tmp_path)) == 4
    assert stats == history_maintenance.DiagPruneStats(0, 0)
    conn.close()


def test_a_row_without_diag_values_is_not_counted(tmp_path):
    conn = _open(tmp_path)
    _insert_health(conn, _aged(200), 3001, diag=False)
    _insert_health(conn, _aged(200, 60), 3002, diag=True)
    conn.commit()
    conn.close()

    assert _prune(tmp_path).rows_cleared == 1


@pytest.mark.parametrize("batch_rows", [1, 7, 5000])
def test_batch_size_changes_nothing(tmp_path, batch_rows):
    _seed_mixed(tmp_path, old=30)

    stats = _prune(tmp_path, batch_rows=batch_rows)

    assert stats == history_maintenance.DiagPruneStats(30, 30)
    rows = _rows(tmp_path)
    assert sum(1 for row in rows if _is_cleared(row)) == 30
    assert all(not _is_cleared(row) for row in rows[30:])
    assert len(_events(tmp_path)) == 3


def test_second_run_is_a_no_op(tmp_path):
    _seed_mixed(tmp_path)
    first = _prune(tmp_path)
    after_first = (_rows(tmp_path), _events(tmp_path))

    second = _prune(tmp_path)

    assert first == history_maintenance.DiagPruneStats(20, 20)
    assert second == history_maintenance.DiagPruneStats(0, 0)
    assert (_rows(tmp_path), _events(tmp_path)) == after_first


def test_a_deadline_already_past_clears_nothing_without_an_error(tmp_path):
    _seed_mixed(tmp_path)
    before = (_rows(tmp_path), _events(tmp_path))

    stats = _prune(tmp_path, deadline=-1.0)

    assert stats == history_maintenance.DiagPruneStats(0, 0)
    assert (_rows(tmp_path), _events(tmp_path)) == before


class _FakeClock:
    """Time that moves only when the prune pauses between batches."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, _seconds):
        self.now += 10.0


def test_a_deadline_stops_between_batches_and_the_next_run_finishes(tmp_path, monkeypatch):
    _seed_mixed(tmp_path, old=10)
    monkeypatch.setattr(history_maintenance, "time", _FakeClock())

    partial = _prune(tmp_path, batch_rows=4, deadline=5.0)
    monkeypatch.undo()
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0)
    rest = _prune(tmp_path, batch_rows=4)

    assert partial.rows_cleared == 4
    assert partial.rows_cleared + rest.rows_cleared == 10
    assert partial.events_deleted + rest.events_deleted == 10


def test_a_file_from_the_first_release_is_migrated_and_reports_zero(tmp_path):
    conn = _open(tmp_path)
    _insert_health(conn, _aged(200), 3001, diag=False)
    conn.commit()
    conn.execute("DROP TABLE device_events")
    for name in diag_report.DIAG_COLUMNS:
        conn.execute(f"ALTER TABLE device_health DROP COLUMN {name}")
    conn.execute("PRAGMA user_version=2")
    conn.commit()
    conn.close()

    stats = _prune(tmp_path)

    assert stats == history_maintenance.DiagPruneStats(0, 0)
    row = _rows(tmp_path)[0]
    assert all(name in row for name in diag_report.DIAG_COLUMNS)
    assert row["battery_mv"] == 3001


def test_a_failing_batch_rolls_back_and_raises(tmp_path, monkeypatch):
    _seed_mixed(tmp_path)
    before = (_rows(tmp_path), _events(tmp_path))
    monkeypatch.setattr(history_maintenance, "_DIAG_EVENT_DELETE_SQL", "DELETE FROM missing_table")

    with pytest.raises(sqlite3.Error):
        _prune(tmp_path)

    conn = sqlite3.connect(str(tmp_path / "history.db"))
    in_transaction = conn.in_transaction
    conn.close()
    assert not in_transaction
    assert _events(tmp_path) == before[1]
