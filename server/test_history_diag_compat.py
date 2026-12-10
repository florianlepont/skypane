# SPDX-License-Identifier: AGPL-3.0-only
"""The diagnostic schema step stays additive: the previous release's schema
steps, insert and roll-up still run on a migrated history.db, and no
battery export carries a diagnostic value.
"""
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import (  # noqa: E402
    diag_report,
    history_db,
    history_export,
    history_maintenance,
    sqlite_migrations,
)

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)
OLD_DAY = "2026-01-10T10:00:%02d+00:00"
RECENT = "2026-05-30T10:00:00+00:00"

DIAG = "v=1;cs=wifi;rr=4;rc=2;hi=61440;hp=7340032;wr=15;ch=6;pb=3;pd=4;fw=wifi:1,http:2"
WAKE_STATS = {
    "wake_seq": 830, "boot_ms": 400, "wifi_ms": 1500, "wifi_attempts": 2,
    "prev_seq": 829, "prev_awake_ms": 41000, "prev_request_ms": 900,
    "prev_download_ms": 800, "prev_draw_ms": 700, "prev_spi_ms": 600,
    "prev_tls_ms": 500, "prev_redraw": 1, "prev_outcome": "ok",
}

# The insert statement of the release before the diagnostics step, written
# out in full on purpose: it must keep working whatever the schema grows.
PREVIOUS_INSERT = (
    "INSERT OR IGNORE INTO device_health (ts, battery_mv, fw_version, "
    "boot_reason, rssi, wake_seq, boot_ms, wifi_ms, wifi_attempts, prev_seq, "
    "prev_awake_ms, prev_request_ms, prev_download_ms, prev_draw_ms, "
    "prev_spi_ms, prev_tls_ms, prev_redraw, prev_outcome) VALUES "
    "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def seed(conn, ts, battery, diag=DIAG, wake_stats=None):
    history_db.record_device_health(
        conn, ts, battery_mv=battery, fw_version="1.0", boot_reason="timer",
        rssi=-60, wake_stats=wake_stats, diag_header=diag)


def snapshot(path):
    conn = sqlite3.connect(path)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        data = {t: conn.execute("SELECT * FROM " + t + " ORDER BY 1").fetchall()
                for t in tables}
        schema = conn.execute(
            "SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
        stamp = conn.execute("PRAGMA user_version").fetchone()[0]
        return data, schema, stamp
    finally:
        conn.close()


@pytest.fixture
def migrated(tmp_path):
    conn = history_db.connect(str(tmp_path))
    try:
        seed(conn, "2026-05-01T10:00:00+00:00", 3900, wake_stats=WAKE_STATS)
        seed(conn, "2026-05-01T10:00:30+00:00", 3899, diag="v=1;wr=2")
        seed(conn, "2026-05-01T10:01:00+00:00", 3898, diag=None)
    finally:
        conn.close()
    return tmp_path


def test_step_three_added_the_nullable_columns_and_the_file_is_at_the_current_version(migrated):
    assert history_db.HISTORY_SCHEMA_VERSION == len(history_db.HISTORY_STEPS)
    conn = sqlite3.connect(str(migrated / "history.db"))
    try:
        info = conn.execute("PRAGMA table_info(device_health)").fetchall()
    finally:
        conn.close()
    added = {row[1]: row for row in info if row[1] in diag_report.DIAG_COLUMNS}
    assert set(added) == set(diag_report.DIAG_COLUMNS)
    assert all(row[3] == 0 and row[4] is None for row in added.values())


def test_previous_release_steps_change_nothing_on_a_migrated_file(migrated):
    path = str(migrated / "history.db")
    before = snapshot(path)
    assert before[2] == history_db.HISTORY_SCHEMA_VERSION
    conn = sqlite3.connect(path)
    try:
        sqlite_migrations.apply_steps(
            conn, history_db.HISTORY_STEPS[:2], history_db.HISTORY_POLICY)
        conn.commit()
    finally:
        conn.close()
    assert snapshot(path) == before


def test_previous_insert_adds_a_row_with_every_diag_column_null(migrated):
    conn = sqlite3.connect(str(migrated / "history.db"))
    try:
        conn.execute(PREVIOUS_INSERT, (
            "2026-05-02T10:00:00+00:00", 3950, "0.9", "timer", -70)
            + tuple(WAKE_STATS.values()))
        conn.commit()
        row = conn.execute(
            "SELECT " + ", ".join(diag_report.DIAG_COLUMNS)
            + ", battery_mv, wake_seq FROM device_health WHERE battery_mv = 3950"
        ).fetchone()
    finally:
        conn.close()
    assert row[:len(diag_report.DIAG_COLUMNS)] == (None,) * len(diag_report.DIAG_COLUMNS)
    assert row[-2:] == (3950, 830)


def test_roll_up_still_folds_old_rows_and_leaves_events_alone(tmp_path):
    conn = history_db.connect(str(tmp_path))
    try:
        for second in range(5):
            seed(conn, OLD_DAY % second, 3900 + second, wake_stats=WAKE_STATS)
        seed(conn, RECENT, 3800)
        before_events = conn.execute(
            "SELECT * FROM device_events ORDER BY id").fetchall()
    finally:
        conn.close()
    # Three events per UTC day (the crash and two ring entries), two days.
    assert len(before_events) == 6

    stats = history_maintenance.rollup_file(str(tmp_path), NOW)

    assert (stats.rows_rolled, stats.rows_left) == (5, 0)
    assert stats.hours_written == 1
    conn = history_db.connect(str(tmp_path))
    try:
        remaining = conn.execute("SELECT ts FROM device_health").fetchall()
        assert [r[0] for r in remaining] == [RECENT]
        after_events = conn.execute(
            "SELECT * FROM device_events ORDER BY id").fetchall()
        hourly = conn.execute(
            "SELECT row_count FROM device_health_hourly").fetchall()
    finally:
        conn.close()
    assert [tuple(r) for r in after_events] == [tuple(r) for r in before_events]
    assert [r[0] for r in hourly] == [5]


RAW_KEYS = {"kind", "frame", "hardware_type"} | set(
    history_db.DEVICE_HEALTH_COLUMNS)
HOURLY_KEYS = {
    "kind", "frame", "hardware_type", "ts", "row_count",
    "battery_count", "battery_min_mv", "battery_max_mv", "battery_sum_mv",
    "battery_mean_mv", "battery_last_mv", "last_ts", "fw_version",
} | {name + suffix for name in history_db.HOURLY_WAKE_COLUMNS
     for suffix in ("_n", "_mean", "_max")}


def export_lines(state_dir):
    frame = history_export.ExportFrame("frame-test", "legacy", str(state_dir))
    payload = b"".join(history_export.stream_lines([frame]))
    return [json.loads(line) for line in payload.splitlines()]


def test_battery_exports_carry_no_diagnostic_key_or_column(tmp_path):
    conn = history_db.connect(str(tmp_path))
    try:
        for second in range(3):
            seed(conn, OLD_DAY % second, 3900 + second, wake_stats=WAKE_STATS)
        seed(conn, RECENT, 3800, wake_stats=WAKE_STATS)
    finally:
        conn.close()
    history_maintenance.rollup_file(str(tmp_path), NOW)

    lines = export_lines(tmp_path)
    by_kind = {}
    for line in lines:
        by_kind.setdefault(line["kind"], []).append(line)
    assert len(by_kind["hourly"]) == 1 and len(by_kind["raw"]) == 1
    assert set(by_kind["hourly"][0]) == HOURLY_KEYS
    assert set(by_kind["raw"][0]) == RAW_KEYS
    for line in lines:
        assert not any(key.startswith("diag_") for key in line)
    assert "61440" not in json.dumps(lines)

    rows = history_db.export_device_health(str(tmp_path), "2000-01-01T00:00:00Z", 100)
    assert rows and all(
        len(row) == len(history_db.DEVICE_HEALTH_COLUMNS) for row in rows)
    assert 61440 not in {value for row in rows for value in row}


def test_a_file_restored_at_the_previous_stamp_is_repaired_on_connect(
        migrated, tmp_path_factory):
    previous = tmp_path_factory.mktemp("previous")
    old_path = str(previous / "history.db")
    conn = sqlite3.connect(old_path)
    sqlite_migrations.apply_steps(
        conn, history_db.HISTORY_STEPS[:2], history_db.HISTORY_POLICY)
    conn.execute(PREVIOUS_INSERT, (
        "2026-04-01T10:00:00+00:00", 3700, "0.8", "timer", -65)
        + tuple(WAKE_STATS.values()))
    conn.commit()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()

    live = str(migrated / "history.db")
    for suffix in ("-wal", "-shm"):
        if os.path.exists(live + suffix):
            os.remove(live + suffix)
    shutil.copyfile(old_path, live)

    conn = history_db.connect(str(migrated))
    try:
        stamp = conn.execute("PRAGMA user_version").fetchone()[0]
        columns = {r[1] for r in conn.execute("PRAGMA table_info(device_health)")}
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        kept = conn.execute(
            "SELECT battery_mv, wake_seq FROM device_health").fetchall()
        seed(conn, "2026-04-02T10:00:00+00:00", 3701)
        stored = history_db.recent_device_health(conn)
    finally:
        conn.close()
    assert stamp == history_db.HISTORY_SCHEMA_VERSION
    assert set(diag_report.DIAG_COLUMNS) <= columns
    assert "device_events" in tables
    assert [tuple(r) for r in kept] == [(3700, 830)]
    assert len(stored) == 2
