#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The hourly roll-up of raw battery readings: aggregate values, no reading
lost at any batch size, atomic batches, a repeat run that changes nothing,
stragglers merged, and rows that must stay raw.
"""
import re
import collections
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.fleet_db as fleet_db  # noqa: E402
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


# ---- whole-fleet run: enumeration, isolation, CLI, dry run ----

DEV_A = "d_aaaaaaaa"
DEV_B = "d_bbbbbbbb"
DEV_C = "d_cccccccc"
DEV_D = "d_dddddddd"


def _frame_dir(root, device_id):
    directory = root / "devices" / device_id
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _seed_frame(directory, battery=3987):
    """Two old rows and one recent row."""
    conn = history_db.connect(str(directory))
    _insert(conn, "2026-01-10T10:00:00+00:00", battery)
    _insert(conn, "2026-02-05T10:00:00+00:00", battery + 1)
    _insert(conn, "2026-06-01T00:00:00+00:00", battery + 2)
    conn.commit()
    conn.close()


def _seed_fleet_db(root):
    fleet_db.connect(str(root)).close()


def _seed_fleet(root):
    _seed_fleet_db(root)
    for directory in (_frame_dir(root, DEV_A), _frame_dir(root, DEV_B), _frame_dir(root, DEV_C)):
        _seed_frame(directory)


def _raw_stamps(directory):
    return [row[1] for row in _tables(directory)[0]]


def _hourly_hours(directory):
    return [row[0] for row in _tables(directory)[1]]


def _run(root, **kwargs):
    out = io.StringIO()
    code = history_maintenance.run(str(root), NOW, out=out, **kwargs)
    return code, out.getvalue()


def test_every_file_rolls_the_same_way_from_the_first_night(tmp_path):
    _seed_fleet(tmp_path)

    code, text = _run(tmp_path)

    assert code == 0
    assert "done files=3 failed=0" in text
    for directory in (tmp_path / "devices" / DEV_A, tmp_path / "devices" / DEV_B,
                      tmp_path / "devices" / DEV_C):
        assert _hourly_hours(directory) == [
            "2026-01-10T10:00:00+00:00", "2026-02-05T10:00:00+00:00"]
        assert _raw_stamps(directory) == ["2026-06-01T00:00:00+00:00"]


def test_a_missing_or_unreadable_fleet_db_stops_no_file(tmp_path):
    _seed_fleet(tmp_path)
    (tmp_path / "fleet.db").unlink()

    absent_code, absent_text = _run(tmp_path)

    (tmp_path / "fleet.db").write_bytes(b"this is not a database" * 100)
    broken_code, _broken_text = _run(tmp_path)

    assert absent_code == 0 and broken_code == 0
    assert "done files=3 failed=0" in absent_text
    for directory in (tmp_path / "devices" / DEV_C, tmp_path / "devices" / DEV_A):
        assert _raw_stamps(directory) == ["2026-06-01T00:00:00+00:00"]


def test_a_frame_with_readings_of_one_hour_keeps_them_together(tmp_path):
    frame = _frame_dir(tmp_path, DEV_A)
    conn = history_db.connect(str(frame))
    _insert(conn, "2026-02-05T10:00:00+00:00", 3100)
    _insert(conn, "2026-02-05T10:45:00+00:00", 3200)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700)
    conn.commit()
    conn.close()

    code, _text_out = _run(tmp_path)

    assert code == 0
    assert _raw_stamps(frame) == ["2026-06-01T00:00:00+00:00"]
    hour = _hourly_row(frame, "2026-02-05T10:00:00+00:00")
    assert (hour["row_count"], hour["battery_sum_mv"]) == (2, 6300)


def test_a_dormant_frame_keeps_its_last_ninety_days_raw(tmp_path):
    conn = history_db.connect(str(tmp_path))
    newest = datetime(2025, 11, 13, tzinfo=timezone.utc)
    for day in range(0, 200):
        _insert(conn, _text(newest - timedelta(days=day)), 3500 + day)
    conn.commit()
    conn.close()

    history_maintenance.rollup_file(str(tmp_path), NOW)

    kept = [stamp for stamp in _raw_stamps(tmp_path)]
    assert min(kept) == "2025-08-15T00:00:00+00:00"
    assert len(kept) == 91
    raw, hourly = _tables(tmp_path)
    assert len(raw) + sum(row[1] for row in hourly) == 200


def test_a_future_dated_row_cannot_advance_the_horizon(tmp_path):
    conn = history_db.connect(str(tmp_path))
    _insert(conn, "2026-01-10T10:00:00+00:00", 3000)
    _insert(conn, "2026-04-01T10:00:00+00:00", 3100)
    _insert(conn, "2027-06-01T00:00:00+00:00", 3200)
    conn.commit()
    conn.close()

    history_maintenance.rollup_file(str(tmp_path), NOW)

    assert _raw_stamps(tmp_path) == ["2026-04-01T10:00:00+00:00", "2027-06-01T00:00:00+00:00"]
    assert _hourly_hours(tmp_path) == ["2026-01-10T10:00:00+00:00"]


def test_one_failing_file_does_not_stop_the_others(tmp_path):
    _seed_fleet(tmp_path)
    _frame_dir(tmp_path, DEV_D)
    (tmp_path / "devices" / DEV_D / "history.db").write_bytes(b"not a database" * 50)

    code, text = _run(tmp_path)

    assert code == 1
    assert f"devices/{DEV_D}/history.db failed: DatabaseError" in text
    assert "done files=3 failed=1" in text
    assert _raw_stamps(tmp_path / "devices" / DEV_B) == ["2026-06-01T00:00:00+00:00"]
    assert _raw_stamps(tmp_path / "devices" / DEV_C) == ["2026-06-01T00:00:00+00:00"]


def test_time_limit_names_the_files_left_for_the_next_run(tmp_path):
    _seed_fleet(tmp_path)

    code, text = _run(tmp_path, max_seconds=0)

    assert code == 0
    assert "left for the next run: devices/%s/history.db, devices/%s/history.db" % (
        DEV_A, DEV_B) in text
    assert _hourly_hours(tmp_path / "devices" / DEV_A) == []


def _cli(*args, cwd=REPO_ROOT):
    return subprocess.run(
        [sys.executable, "-I", os.path.join(REPO_ROOT, "server", "history_maintenance.py"), *args],
        cwd=cwd, capture_output=True, text=True, timeout=120)


def test_cli_help_works_from_any_directory(tmp_path):
    result = _cli("--help", cwd=str(tmp_path))
    assert result.returncode == 0
    assert "--state-dir" in result.stdout and "--dry-run" in result.stdout


def test_cli_refuses_a_missing_or_wrong_state_dir(tmp_path):
    assert _cli().returncode == 2
    missing = _cli("--state-dir", str(tmp_path / "gone"))
    assert missing.returncode == 2
    assert "not a directory" in missing.stderr
    plain = tmp_path / "file"
    plain.write_text("x")
    assert _cli("--state-dir", str(plain)).returncode == 2


def test_cli_run_prints_labels_and_counts_only(tmp_path):
    _seed_fleet(tmp_path)

    result = _cli("--state-dir", str(tmp_path))

    assert result.returncode == 0, result.stderr
    assert "history maintenance sqlite=" in result.stdout
    assert "done files=" in result.stdout
    # The seeded readings are 3987..3989; none may reach the journal. A reading is matched as a
    # whole number, since the free-space byte count of the disk can hold the same digits.
    for value in ("3987", "3988", "3989"):
        assert not re.search(r"(?<!\d)%s(?!\d)" % value, result.stdout), value
    for value in ("fleet.db", str(tmp_path)):
        assert value not in result.stdout
    assert _hourly_hours(tmp_path / "devices" / DEV_A) != []


def _legacy_file(directory):
    """A history file at schema step 1: no hourly table."""
    conn = history_db.connect(str(directory))
    _insert(conn, "2026-01-10T10:00:00+00:00", 3900)
    _insert(conn, "2026-01-10T10:30:00+00:00", 3800)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700)
    conn.execute("DROP TABLE device_health_hourly")
    conn.execute("PRAGMA user_version=1")
    conn.commit()
    conn.close()


def _snapshot(directory):
    conn = sqlite3.connect(str(directory / "history.db"))
    try:
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        counts = {name: conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                  for name in tables if name in ("device_health", "device_health_hourly")}
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    return tables, counts, version, (directory / "history.db").read_bytes()


def test_dry_run_reports_each_file_and_changes_none(tmp_path):
    _seed_fleet(tmp_path)
    _legacy_file(_frame_dir(tmp_path, DEV_D))
    before = {d: _snapshot(d) for d in (
        tmp_path / "devices" / DEV_C, tmp_path / "devices" / DEV_A, tmp_path / "devices" / DEV_D)}

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    after = {d: _snapshot(d) for d in before}
    assert after == before
    assert "device_health_hourly" not in after[tmp_path / "devices" / DEV_D][0]
    assert f"sqlite={sqlite3.sqlite_version}" in text and "free_bytes=" in text
    assert "dry run: no file is changed" in text
    lines = {line.split(" ")[0]: line for line in text.splitlines()
             if " diagnostics " not in line}
    current = lines[f"devices/{DEV_C}/history.db"]
    assert "auto_vacuum=2" in current and "freelist=0" in current
    assert "to_roll_hours=2 to_delete_rows=2" in current
    legacy = lines[f"devices/{DEV_D}/history.db"]
    assert "hourly_table=would-be-created" in legacy
    assert "to_roll_hours=1 to_delete_rows=2" in legacy
    assert "bytes=" in legacy


def test_dry_run_counts_every_frame_file_alike(tmp_path):
    _seed_fleet(tmp_path)

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert "live gate" not in text
    lines = [line for line in text.splitlines() if "to_roll_hours=" in line]
    assert len(lines) == 3
    assert len({line.split("to_roll_hours=")[1] for line in lines}) == 1


def _names(directory):
    """File names under `directory`, without SQLite's own -wal/-shm files
    that any WAL reader may create."""
    found = []
    for base, _dirs, files in os.walk(directory):
        found.extend(os.path.join(base, n) for n in files if not n.endswith(("-wal", "-shm")))
    return sorted(found)


def test_cli_dry_run_creates_no_file(tmp_path):
    _seed_fleet(tmp_path)
    names = _names(tmp_path)

    result = _cli("--state-dir", str(tmp_path), "--dry-run")

    assert result.returncode == 0, result.stderr
    assert _names(tmp_path) == names
    assert _hourly_hours(tmp_path / "devices" / DEV_A) == []


# ---- conversion, reclaim, checkpoint, concurrent writer ----


def _make_plain(directory):
    """Turn a history file into a populated file at auto_vacuum 0, the shape
    every file had before the roll-up existed."""
    conn = sqlite3.connect(str(directory / "history.db"), isolation_level=None)
    conn.execute("PRAGMA auto_vacuum=NONE")
    conn.execute("VACUUM")
    mode = conn.execute("PRAGMA auto_vacuum").fetchone()[0]
    conn.close()
    assert mode == 0


def _convert_to_incremental(directory):
    """Do the one-time auto_vacuum conversion up front. It holds the write
    lock for the whole copy on purpose (its own test covers it), and on a
    slow disk that copy alone can last about a second, which would hide what
    a test of the roll-up batches is measuring."""
    conn = sqlite3.connect(str(directory / "history.db"), isolation_level=None)
    conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
    conn.execute("VACUUM")
    conn.close()


def _pragma(directory, name):
    conn = sqlite3.connect(str(directory / "history.db"))
    try:
        return conn.execute(f"PRAGMA {name}").fetchone()[0]
    finally:
        conn.close()


def _bulk(directory, start, count, step=timedelta(hours=1), battery=3600):
    """`count` raw rows from `start` every `step`, in one transaction."""
    conn = history_db.connect(str(directory))
    rows = [(_text(start + index * step), battery + index % 300) for index in range(count)]
    conn.executemany("INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)", rows)
    conn.commit()
    conn.close()


def test_auto_vacuum_conversion_keeps_every_row_and_the_wal_mode(tmp_path):
    original = _frame_dir(tmp_path, DEV_A)
    _bulk(original, datetime(2026, 1, 1, tzinfo=timezone.utc), 3000)
    _make_plain(original)
    copy = tmp_path / "copy"
    copy.mkdir()
    shutil.copy(original / "history.db", copy / "history.db")
    history_maintenance.rollup_file(str(copy), NOW)
    expected = _tables(copy)
    version = _pragma(original, "user_version")
    assert _pragma(original, "auto_vacuum") == 0

    code, text = _run(tmp_path)

    assert code == 0
    assert _pragma(original, "auto_vacuum") == 2
    assert _tables(original) == expected
    assert _pragma(original, "integrity_check") == "ok"
    assert _pragma(original, "user_version") == version
    assert _pragma(original, "journal_mode") == "wal"
    line = next(row for row in text.splitlines() if row.startswith(f"devices/{DEV_A}/history.db "))
    assert "auto_vacuum=2 converted=yes" in line and "convert_seconds=" in line
    code, text = _run(tmp_path)
    assert "auto_vacuum=2 converted=no" in text


def test_a_conversion_without_room_is_skipped_and_not_a_failure(tmp_path, monkeypatch):
    frame = _frame_dir(tmp_path, DEV_A)
    _bulk(frame, datetime(2026, 1, 1, tzinfo=timezone.utc), 3000)
    _make_plain(frame)
    footprint = history_maintenance._file_footprint(str(frame))
    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _path: usage(10**12, 0, int(2.5 * footprint) - 1))

    code, text = _run(tmp_path)

    assert code == 0
    assert "auto_vacuum=0 converted=skipped-space" in text
    assert _pragma(frame, "auto_vacuum") == 0
    assert len(_tables(frame)[1]) > 0  # the roll-up itself still ran


def test_a_conversion_with_exactly_enough_room_goes_ahead(tmp_path, monkeypatch):
    frame = _frame_dir(tmp_path, DEV_A)
    _bulk(frame, datetime(2026, 1, 1, tzinfo=timezone.utc), 3000)
    _make_plain(frame)
    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: usage(10**12, 0, 10**12))

    code, text = _run(tmp_path)

    assert code == 0 and "converted=yes" in text
    assert _pragma(frame, "auto_vacuum") == 2


def test_reclaim_returns_the_pruned_pages_and_shrinks_the_file(tmp_path):
    frame = _frame_dir(tmp_path, DEV_A)
    _bulk(frame, datetime(2026, 1, 1, tzinfo=timezone.utc), 40000, step=timedelta(minutes=5))
    before = os.path.getsize(frame / "history.db")
    assert _pragma(frame, "auto_vacuum") == 2

    code, text = _run(tmp_path)

    assert code == 0
    assert _pragma(frame, "freelist_count") == 0
    after = os.path.getsize(frame / "history.db")
    assert after < before * 0.8
    assert not os.path.exists(str(frame / "history.db") + "-wal") or \
        os.path.getsize(str(frame / "history.db") + "-wal") == 0
    freed = int(next(part for part in text.split() if part.startswith("freed_pages=")).split("=")[1])
    assert freed > 0 and "checkpoint=ok" in text


def test_reclaim_reads_each_incremental_vacuum_cursor_to_the_end(tmp_path):
    _bulk(tmp_path, datetime(2026, 1, 1, tzinfo=timezone.utc), 40000, step=timedelta(minutes=5))
    conn = history_db.connect(str(tmp_path))
    conn.execute("DELETE FROM device_health")
    conn.commit()
    conn.close()
    conn = history_maintenance._open_writable(str(tmp_path))
    free_before = conn.execute("PRAGMA freelist_count").fetchone()[0]
    assert free_before > 200
    statements = []
    conn.set_trace_callback(statements.append)

    freed = history_maintenance._drain_freelist(conn, time.monotonic() + 60, free_before + 10)

    assert freed == free_before
    assert conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
    assert [sql for sql in statements if "incremental_vacuum" in sql] == [
        f"PRAGMA incremental_vacuum({free_before + 10})"]
    conn.close()


def test_reclaim_steps_free_about_the_step_size(tmp_path):
    _bulk(tmp_path, datetime(2026, 1, 1, tzinfo=timezone.utc), 40000, step=timedelta(minutes=5))
    conn = history_db.connect(str(tmp_path))
    conn.execute("DELETE FROM device_health")
    conn.commit()
    conn.close()
    conn = history_maintenance._open_writable(str(tmp_path))
    free_before = conn.execute("PRAGMA freelist_count").fetchone()[0]

    conn.execute("PRAGMA incremental_vacuum(50)").fetchall()

    assert conn.execute("PRAGMA freelist_count").fetchone()[0] == free_before - 50
    conn.close()


def test_a_busy_checkpoint_is_reported_as_deferred_not_failed(tmp_path, monkeypatch):
    frame = _frame_dir(tmp_path, DEV_A)
    monkeypatch.setattr(sqlite_migrations_module(), "BUSY_TIMEOUT_MS", 50)
    _bulk(frame, datetime(2026, 1, 1, tzinfo=timezone.utc), 3000)
    reader = sqlite3.connect(str(frame / "history.db"), isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT count(*) FROM device_health").fetchone()
    try:
        code, text = _run(tmp_path)
    finally:
        reader.close()

    assert code == 0
    assert "checkpoint=deferred" in text
    assert "failed=0" in text


def sqlite_migrations_module():
    import server.sqlite_migrations as sqlite_migrations
    return sqlite_migrations


def test_concurrent_writer_loses_no_row_and_never_waits_near_the_busy_timeout(tmp_path):
    _bulk(tmp_path, datetime(2026, 1, 1, tzinfo=timezone.utc), 60000, step=timedelta(minutes=3))
    _make_plain(tmp_path)
    _convert_to_incremental(tmp_path)
    stop = threading.Event()
    waits, errors, written = [], [], []

    def writer():
        try:
            conn = history_db.connect(str(tmp_path))
            index = 0
            while not stop.is_set():
                began = time.monotonic()
                stamp = _text(datetime(2026, 5, 30, tzinfo=timezone.utc) + timedelta(seconds=index))
                conn.execute(
                    "INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)", (stamp, 5000 + index))
                conn.commit()
                waits.append(time.monotonic() - began)
                written.append(5000 + index)
                index += 1
                time.sleep(0.01)
            conn.close()
        except Exception as exc:  # reported through the assertions below
            errors.append(exc)

    thread = threading.Thread(target=writer)
    thread.start()
    time.sleep(0.05)
    try:
        code = history_maintenance.run(
            str(tmp_path), NOW, out=io.StringIO(), batch_rows=2000)
    finally:
        stop.set()
        thread.join()

    assert code == 0 and not errors
    assert written
    # The device server's write waits for the roll-up's current batch, and on a
    # slow runner the whole run can hold it for a second or more. The contract is
    # that a write is never refused: its wait stays well under the busy timeout.
    busy_timeout_s = sqlite_migrations_module().BUSY_TIMEOUT_MS / 1000
    assert max(waits) < busy_timeout_s / 2
    conn = sqlite3.connect(str(tmp_path / "history.db"))
    stored = {row[0] for row in conn.execute(
        "SELECT battery_mv FROM device_health WHERE battery_mv >= 5000")}
    conn.close()
    assert stored == set(written)
    assert _pragma(tmp_path, "auto_vacuum") == 2


# ---- tester feedback retention ------------------------------------------------------


def _seed_feedback(root):
    """fleet.db with one message 366 days old and one 10 days old."""
    conn = fleet_db.connect(str(root))
    try:
        uid = fleet_db.add_user(conn, "tester@example.com", "user")
        at = int(NOW.timestamp())
        for age_days in (366, 10):
            conn.execute(
                "INSERT INTO feedback (user_id, device_id, frame_name, message,"
                " state_json, created_at) VALUES (?, 'd_00000001', 'K', 'm', '{}', ?)",
                (uid, at - age_days * 86400))
    finally:
        conn.close()


def _feedback_ages(root):
    conn = sqlite3.connect(str(root / "fleet.db"))
    try:
        at = int(NOW.timestamp())
        return sorted((at - r[0]) // 86400 for r in conn.execute(
            "SELECT created_at FROM feedback"))
    finally:
        conn.close()


def test_feedback_older_than_365_days_is_pruned(tmp_path):
    _seed_feedback(tmp_path)

    code, text = _run(tmp_path)

    assert code == 0
    assert "feedback pruned=1" in text.splitlines()
    assert _feedback_ages(tmp_path) == [10]
    code, text = _run(tmp_path)
    assert code == 0 and "feedback pruned=0" in text.splitlines()


def test_feedback_dry_run_counts_and_deletes_nothing(tmp_path):
    _seed_feedback(tmp_path)
    before = (tmp_path / "fleet.db").read_bytes()

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert "feedback would-prune=1" in text.splitlines()
    assert _feedback_ages(tmp_path) == [10, 366]
    assert (tmp_path / "fleet.db").read_bytes() == before


def test_feedback_prune_without_fleet_db_counts_zero_and_creates_nothing(tmp_path):
    code, text = _run(tmp_path)

    assert code == 0
    assert "feedback pruned=0" in text.splitlines()
    assert not (tmp_path / "fleet.db").exists()


def test_feedback_prune_leaves_an_older_fleet_db_unmigrated(tmp_path):
    path = fleet_db.fleet_db_path(str(tmp_path))
    raw = sqlite3.connect(path, isolation_level=None)
    fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:7])
    raw.close()

    code, text = _run(tmp_path)

    assert code == 0
    assert "feedback pruned=0" in text.splitlines()
    check = sqlite3.connect(path)
    try:
        assert check.execute("PRAGMA user_version").fetchone()[0] == 7
    finally:
        check.close()


def test_a_database_error_during_the_feedback_prune_is_one_failure(tmp_path, monkeypatch):
    _seed_feedback(tmp_path)

    def broken(conn, now):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(history_maintenance.feedback, "prune", broken)
    code, text = _run(tmp_path)

    assert code == 1
    assert "feedback failed error=OperationalError" in text.splitlines()
    assert "done files=0 failed=1" in text
    assert "disk I/O error" not in text
    assert _feedback_ages(tmp_path) == [10, 366]


def test_an_unreadable_fleet_db_counts_as_nothing_to_prune(tmp_path):
    (tmp_path / "fleet.db").write_bytes(b"this is not a database" * 100)

    code, text = _run(tmp_path)

    assert code == 0
    assert "feedback pruned=0" in text.splitlines()
