#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The hourly roll-up of raw battery readings: aggregate values, no reading
lost at any batch size, atomic batches, a repeat run that changes nothing,
stragglers merged, and rows that must stay raw.
"""
import io
import os
import sqlite3
import subprocess
import sys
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


# ---- whole-fleet run: live gate, enumeration, isolation, CLI, dry run ----

DEV_A = "d_aaaaaaaa"
DEV_B = "d_bbbbbbbb"
DEV_C = "d_cccccccc"
CUT_OFF = "2026-01-20T00:00:00Z"


def _frame_dir(root, device_id=None):
    directory = root if device_id is None else root / "devices" / device_id
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _seed_frame(directory, battery=3987):
    """Two old rows (before and after CUT_OFF) and one recent row."""
    conn = history_db.connect(str(directory))
    _insert(conn, "2026-01-10T10:00:00+00:00", battery)
    _insert(conn, "2026-02-05T10:00:00+00:00", battery + 1)
    _insert(conn, "2026-06-01T00:00:00+00:00", battery + 2)
    conn.commit()
    conn.close()


def _seed_fleet_db(root, cut_off=None):
    conn = fleet_db.connect(str(root))
    if cut_off is not None:
        with fleet_db.transaction(conn):
            fleet_db.meta_set(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, cut_off)
    conn.close()


def _seed_fleet(root, cut_off=CUT_OFF):
    _seed_fleet_db(root, cut_off)
    for directory in (_frame_dir(root), _frame_dir(root, DEV_A), _frame_dir(root, DEV_B)):
        _seed_frame(directory)


def _raw_stamps(directory):
    return [row[1] for row in _tables(directory)[0]]


def _hourly_hours(directory):
    return [row[0] for row in _tables(directory)[1]]


def _run(root, **kwargs):
    out = io.StringIO()
    code = history_maintenance.run(str(root), NOW, out=out, **kwargs)
    return code, out.getvalue()


def test_live_frame_included_rolls_the_root_and_every_device_file(tmp_path):
    _seed_fleet(tmp_path)

    code, text = _run(tmp_path)

    assert code == 0
    assert "done files=3 failed=0 skipped=0" in text
    assert _hourly_hours(tmp_path) == ["2026-02-05T10:00:00+00:00"]
    assert _raw_stamps(tmp_path) == ["2026-01-10T10:00:00+00:00", "2026-06-01T00:00:00+00:00"]
    for device in (DEV_A, DEV_B):
        directory = tmp_path / "devices" / device
        assert _hourly_hours(directory) == [
            "2026-01-10T10:00:00+00:00", "2026-02-05T10:00:00+00:00"]
        assert _raw_stamps(directory) == ["2026-06-01T00:00:00+00:00"]


def test_live_gate_without_a_recorded_instant_leaves_the_root_file_alone(tmp_path):
    _seed_fleet(tmp_path, cut_off=None)
    before = (tmp_path / "history.db").read_bytes()

    code, text = _run(tmp_path)

    assert code == 0
    assert (tmp_path / "history.db").read_bytes() == before
    assert "history.db skipped: no clean cut-off instant recorded" in text
    assert "done files=2 failed=0 skipped=1" in text
    assert _hourly_hours(tmp_path / "devices" / DEV_A) == [
        "2026-01-10T10:00:00+00:00", "2026-02-05T10:00:00+00:00"]


def test_live_gate_without_a_readable_fleet_db_leaves_the_root_file_alone(tmp_path):
    _seed_fleet(tmp_path, cut_off=None)
    before = (tmp_path / "history.db").read_bytes()
    (tmp_path / "fleet.db").unlink()

    absent_code, absent_text = _run(tmp_path)

    (tmp_path / "fleet.db").write_bytes(b"this is not a database" * 100)
    broken_code, broken_text = _run(tmp_path)

    assert (tmp_path / "history.db").read_bytes() == before
    for code, text in ((absent_code, absent_text), (broken_code, broken_text)):
        assert code == 0
        assert "history.db skipped: no clean cut-off instant recorded" in text


def test_live_gate_ignores_a_malformed_stored_instant(tmp_path):
    _seed_fleet(tmp_path, cut_off="yesterday")

    code, text = _run(tmp_path)

    assert code == 0
    assert "history.db skipped" in text
    assert _hourly_hours(tmp_path) == []


def test_live_gate_rolls_only_readings_from_the_recorded_instant_on(tmp_path):
    _seed_fleet_db(tmp_path, "2026-02-05T10:30:00Z")
    conn = history_db.connect(str(tmp_path))
    _insert(conn, "2026-01-10T10:00:00+00:00", 3000)
    _insert(conn, "2026-02-05T10:00:00+00:00", 3100)
    _insert(conn, "2026-02-05T10:45:00+00:00", 3200)
    _insert(conn, "2026-02-06T08:00:00+00:00", 3300)
    _insert(conn, "2026-06-01T00:00:00+00:00", 3700)
    conn.commit()
    conn.close()

    code, _text_out = _run(tmp_path)

    assert code == 0
    assert _raw_stamps(tmp_path) == [
        "2026-01-10T10:00:00+00:00", "2026-02-05T10:00:00+00:00", "2026-06-01T00:00:00+00:00"]
    mixed = _hourly_row(tmp_path, "2026-02-05T10:00:00+00:00")
    assert (mixed["row_count"], mixed["battery_sum_mv"]) == (1, 3200)
    assert _hourly_row(tmp_path, "2026-02-06T08:00:00+00:00")["row_count"] == 1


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
    _frame_dir(tmp_path, DEV_C)
    (tmp_path / "devices" / DEV_C / "history.db").write_bytes(b"not a database" * 50)

    code, text = _run(tmp_path)

    assert code == 1
    assert f"devices/{DEV_C}/history.db failed: DatabaseError" in text
    assert "done files=3 failed=1 skipped=0" in text
    assert _raw_stamps(tmp_path / "devices" / DEV_B) == ["2026-06-01T00:00:00+00:00"]
    assert _raw_stamps(tmp_path) == ["2026-01-10T10:00:00+00:00", "2026-06-01T00:00:00+00:00"]


def test_time_limit_names_the_files_left_for_the_next_run(tmp_path):
    _seed_fleet(tmp_path)

    code, text = _run(tmp_path, max_seconds=0)

    assert code == 0
    assert "left for the next run: history.db, devices/%s/history.db" % DEV_A in text
    assert _hourly_hours(tmp_path) == []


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
    # The seeded readings are 3987..3989; none may reach the journal.
    for value in ("3987", "3988", "3989", "fleet.db", str(tmp_path)):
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
    _legacy_file(_frame_dir(tmp_path, DEV_C))
    before = {d: _snapshot(d) for d in (
        tmp_path, tmp_path / "devices" / DEV_A, tmp_path / "devices" / DEV_C)}

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    after = {d: _snapshot(d) for d in before}
    assert after == before
    assert "device_health_hourly" not in after[tmp_path / "devices" / DEV_C][0]
    assert f"sqlite={sqlite3.sqlite_version}" in text and "free_bytes=" in text
    assert "live gate: open, clean since 2026-01-20T00:00:00Z" in text
    assert "dry run: no file is changed" in text
    lines = {line.split(" ")[0]: line for line in text.splitlines()}
    root_line = lines["history.db"]
    assert "auto_vacuum=2" in root_line and "freelist=0" in root_line
    assert "to_roll_hours=1 to_delete_rows=1" in root_line
    legacy = lines[f"devices/{DEV_C}/history.db"]
    assert "hourly_table=would-be-created" in legacy
    assert "to_roll_hours=1 to_delete_rows=2" in legacy
    assert "bytes=" in legacy


def test_dry_run_with_a_closed_live_gate_reports_the_state_and_rolls_nothing(tmp_path):
    _seed_fleet(tmp_path, cut_off=None)

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert "live gate: closed" in text
    root_line = next(line for line in text.splitlines() if line.startswith("history.db "))
    assert "to_roll_hours=0 to_delete_rows=0" in root_line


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
    assert _hourly_hours(tmp_path) == []
