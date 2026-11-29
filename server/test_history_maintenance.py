#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The hourly roll-up of raw battery readings: aggregate values, no reading
lost at any batch size, atomic batches, a repeat run that changes nothing,
stragglers merged, and rows that must stay raw.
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

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
# The first hour that stays raw for NOW as the newest reading.
HORIZON = "2026-03-03T00:00:00+00:00"
OLD_HOUR = "2026-01-10T10:00:00+00:00"


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0)


def _text(moment):
    return history_db.utc_text(moment)


def _insert(conn, ts, battery, fw=None, **wake):
    columns = ["ts", "battery_mv", "fw_version"] + list(wake)
    conn.execute(
        "INSERT INTO device_health (" + ", ".join(columns) + ") VALUES ("
        + ", ".join("?" * len(columns)) + ")",
        [ts, battery, fw] + list(wake.values()))


def _open(tmp_path):
    return history_db.connect(str(tmp_path))


def _tables(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    try:
        raw = conn.execute("SELECT * FROM device_health ORDER BY id").fetchall()
        hourly = conn.execute("SELECT * FROM device_health_hourly ORDER BY hour_start").fetchall()
    finally:
        conn.close()
    return raw, hourly


def _hourly_row(tmp_path, hour):
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM device_health_hourly WHERE hour_start = ?", (hour,)).fetchone()
    finally:
        conn.close()
    return None if row is None else dict(row)


def _seed_old_hour(tmp_path):
    conn = _open(tmp_path)
    _insert(conn, "2026-01-10T10:00:00+00:00", 3900, "1.0.0", boot_ms=400, wifi_ms=1000)
    _insert(conn, "2026-01-10T10:15:00+00:00", 3850, "1.1.0", boot_ms=500)
    _insert(conn, "2026-01-10T10:30:00+00:00", None, None)
    _insert(conn, "2026-01-10T10:45:00+00:00", 3870, None, boot_ms=600, wifi_ms=3000)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700, "1.1.0")
    conn.commit()
    conn.close()


def test_rollup_values_of_one_hour(tmp_path):
    _seed_old_hour(tmp_path)

    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert (stats.rows_rolled, stats.hours_written, stats.rows_left) == (4, 1, 0)
    row = _hourly_row(tmp_path, OLD_HOUR)
    assert row["row_count"] == 4
    assert row["battery_count"] == 3
    assert (row["battery_min_mv"], row["battery_max_mv"]) == (3850, 3900)
    assert row["battery_sum_mv"] == 11620
    assert (row["battery_last_mv"], row["last_ts"]) == (3870, "2026-01-10T10:45:00+00:00")
    assert row["fw_version"] == "1.1.0"
    assert (row["boot_ms_n"], row["boot_ms_sum"], row["boot_ms_max"]) == (3, 1500, 600)
    assert (row["wifi_ms_n"], row["wifi_ms_sum"], row["wifi_ms_max"]) == (2, 4000, 3000)
    assert (row["prev_tls_ms_n"], row["prev_tls_ms_sum"], row["prev_tls_ms_max"]) == (0, None, None)
    raw, _hourly = _tables(tmp_path)
    assert [row[1] for row in raw] == ["2026-06-01T00:00:00+00:00"]


def _series(days, per_hour=2):
    """(ts, battery) for `days` days from 2026-01-01 at `per_hour` readings an
    hour, a quarter of them without a battery value."""
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    step = timedelta(hours=1) / per_hour
    out = []
    for index in range(int(days * 24 * per_hour)):
        battery = None if index % 4 == 3 else 3500 + (index * 37) % 600
        out.append((_text(start + index * step), battery))
    return out


def _reference(series):
    hours = {}
    for ts, battery in series:
        if battery is None:
            hours.setdefault(ts[:13], []).append(None)
        else:
            hours.setdefault(ts[:13], []).append(battery)
    return hours


@pytest.mark.parametrize("batch_rows", [1, 7, 100, 5000])
def test_no_reading_lost_at_any_batch_size(tmp_path, batch_rows):
    series = _series(10)
    conn = _open(tmp_path)
    for index, (ts, battery) in enumerate(series):
        _insert(conn, ts, battery, "1.0.0", boot_ms=100 + index % 7)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700, "1.0.0")
    conn.commit()
    conn.close()

    history_maintenance.rollup_file(str(tmp_path), NOW, batch_rows=batch_rows)

    raw, hourly = _tables(tmp_path)
    assert len(raw) == 1
    assert len(raw) + sum(row[1] for row in hourly) == len(series) + 1
    reference = _reference(series)
    assert len(hourly) == len(reference)
    for hour in reference:
        row = _hourly_row(tmp_path, hour + ":00:00+00:00")
        readings = [value for value in reference[hour] if value is not None]
        assert row["row_count"] == len(reference[hour])
        assert row["battery_count"] == len(readings)
        assert (row["battery_min_mv"], row["battery_max_mv"]) == (min(readings), max(readings))
        assert row["battery_sum_mv"] == sum(readings)
        assert row["boot_ms_n"] == len(reference[hour])


def test_single_hour_batch_terminates_and_stays_exact(tmp_path):
    conn = _open(tmp_path)
    start = datetime(2026, 1, 10, 10, tzinfo=timezone.utc)
    for minute in range(40):
        _insert(conn, _text(start + timedelta(minutes=minute)), 3000 + minute)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700)
    conn.commit()
    conn.close()

    stats = history_maintenance.rollup_file(str(tmp_path), NOW, batch_rows=5)

    row = _hourly_row(tmp_path, OLD_HOUR)
    assert stats.rows_rolled == 40
    assert row["row_count"] == 40
    assert row["battery_sum_mv"] == sum(3000 + minute for minute in range(40))
    assert (row["battery_last_mv"], row["last_ts"]) == (3039, "2026-01-10T10:39:00+00:00")
    assert len(_tables(tmp_path)[0]) == 1


def test_rollup_is_atomic_when_the_delete_fails(tmp_path, monkeypatch):
    _seed_old_hour(tmp_path)
    before = _tables(tmp_path)

    def failing_delete(conn, ids):
        raise RuntimeError("injected after the upsert")

    monkeypatch.setattr(history_maintenance, "_delete_ids", failing_delete)
    with pytest.raises(RuntimeError):
        history_maintenance.rollup_file(str(tmp_path), NOW)

    assert _tables(tmp_path) == before
    assert before[1] == []


def test_rollup_is_idempotent(tmp_path):
    _seed_old_hour(tmp_path)
    history_maintenance.rollup_file(str(tmp_path), NOW)
    after_first = _tables(tmp_path)

    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert (stats.rows_rolled, stats.hours_written, stats.rows_left) == (0, 0, 0)
    assert _tables(tmp_path) == after_first


def test_straggler_merges_into_an_hour_already_rolled_up(tmp_path):
    _seed_old_hour(tmp_path)
    history_maintenance.rollup_file(str(tmp_path), NOW)

    conn = _open(tmp_path)
    _insert(conn, "2026-01-10T10:05:00+00:00", 3800, "0.9.0", boot_ms=900)
    conn.commit()
    conn.close()
    history_maintenance.rollup_file(str(tmp_path), NOW)
    earlier = _hourly_row(tmp_path, OLD_HOUR)
    assert earlier["row_count"] == 5
    assert earlier["battery_count"] == 4
    assert earlier["battery_min_mv"] == 3800
    assert earlier["battery_sum_mv"] == 11620 + 3800
    assert (earlier["battery_last_mv"], earlier["last_ts"]) == (3870, "2026-01-10T10:45:00+00:00")
    assert (earlier["boot_ms_n"], earlier["boot_ms_max"]) == (4, 900)

    conn = _open(tmp_path)
    _insert(conn, "2026-01-10T10:50:00+00:00", 3950)
    conn.commit()
    conn.close()
    history_maintenance.rollup_file(str(tmp_path), NOW)
    later = _hourly_row(tmp_path, OLD_HOUR)
    assert later["row_count"] == 6
    assert later["battery_max_mv"] == 3950
    assert (later["battery_last_mv"], later["last_ts"]) == (3950, "2026-01-10T10:50:00+00:00")
    assert len(_tables(tmp_path)[0]) == 1


def test_left_in_place_rows_are_never_deleted(tmp_path):
    conn = _open(tmp_path)
    _insert(conn, "2026-01-10 oops", 3111)
    _insert(conn, "", 3222)
    # 01:30 UTC on the horizon day: spelled before the horizon, dated after it.
    _insert(conn, "2026-03-02T23:30:00-02:00", 3333)
    # 10:30 UTC, spelled with a +02:00 offset.
    _insert(conn, "2026-01-10T12:30:00+02:00", 3444)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700)
    conn.commit()
    conn.close()

    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert (stats.rows_rolled, stats.hours_written, stats.rows_left) == (1, 1, 3)
    raw, _hourly = _tables(tmp_path)
    assert sorted(row[2] for row in raw) == [3111, 3222, 3333, 3700]
    assert _hourly_row(tmp_path, OLD_HOUR)["battery_sum_mv"] == 3444
    assert _hourly_row(tmp_path, "2026-01-10T12:00:00+00:00") is None


def test_recent_rows_stay_raw_and_an_empty_file_is_a_no_op(tmp_path):
    assert history_maintenance.rollup_file(str(tmp_path), NOW) == (0, 0, 0)
    conn = _open(tmp_path)
    for day in range(1, 10):
        _insert(conn, "2026-05-%02dT10:00:00+00:00" % day, 3600 + day)
    conn.commit()
    conn.close()

    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert stats.rows_rolled == 0
    assert len(_tables(tmp_path)[0]) == 9


def test_a_quiet_frame_keeps_the_window_before_its_last_reading(tmp_path):
    conn = _open(tmp_path)
    _insert(conn, "2026-01-01T10:00:00+00:00", 3600)
    _insert(conn, "2026-02-15T10:00:00+00:00", 3500)
    conn.commit()
    conn.close()

    # The newest reading is 2026-02-15, so nothing after 2025-11-17 is old.
    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert stats.rows_rolled == 0


def test_horizon_cap_lowers_the_horizon(tmp_path):
    _seed_old_hour(tmp_path)

    capped = history_maintenance.rollup_file(
        str(tmp_path), NOW, horizon_cap=datetime(2026, 1, 10, 10, 30, tzinfo=timezone.utc))

    assert capped.rows_rolled == 0
    uncapped = history_maintenance.rollup_file(str(tmp_path), NOW)
    assert uncapped.rows_rolled == 4
