#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The 90-day retention of diagnostic data: the diagnostic columns of old
`device_health` rows are cleared and old `device_events` rows are deleted,
battery readings are never touched, and the prune is bounded, repeatable and
independent of the batch size.
"""
import io
import os
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.diag_report as diag_report  # noqa: E402
import server.fleet_db as fleet_db  # noqa: E402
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


# ---- the nightly run: order, gate independence, dry run, failures ----

DEV_A = "d_aaaaaaaa"
DEV_B = "d_bbbbbbbb"
CUT_OFF = "2026-01-20T00:00:00Z"
TYPICAL_HEADER = "v=1;cs=none;rr=8;rc=0;hi=61440;hp=7340032;wr=0;ch=6;pb=0;pd=0"


def _frame_dir(root, device_id=None):
    directory = root if device_id is None else root / "devices" / device_id
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _seed_fleet_db(root, cut_off=None):
    conn = fleet_db.connect(str(root))
    if cut_off is not None:
        with fleet_db.transaction(conn):
            fleet_db.meta_set(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, cut_off)
    conn.close()


def _seed_frame(directory):
    """Two readings a month old (one with diagnostics), a recent reading with
    diagnostics, and two events, one of them past the retention."""
    conn = history_db.connect(str(directory))
    _insert_health(conn, _aged(120), 3900)
    _insert_health(conn, _aged(100), 3800, diag=False)
    _insert_health(conn, _aged(1), 3700)
    _insert_event(conn, _aged(100))
    _insert_event(conn, _aged(2), value=2)
    conn.commit()
    conn.close()


def _seed_root(root, cut_off=CUT_OFF, frames=(None, DEV_A, DEV_B)):
    _seed_fleet_db(root, cut_off)
    for device in frames:
        _seed_frame(_frame_dir(root, device))


def _run(root, **kwargs):
    out = io.StringIO()
    code = history_maintenance.run(str(root), NOW, out=out, **kwargs)
    return code, out.getvalue()


def _rows_in(directory):
    conn = sqlite3.connect(str(directory / "history.db"))
    conn.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM device_health ORDER BY ts")]
    finally:
        conn.close()


def test_the_diagnostics_line_follows_each_files_rollup_line(tmp_path):
    _seed_root(tmp_path)

    code, text = _run(tmp_path)

    assert code == 0
    lines = text.splitlines()
    for label in ("history.db", f"devices/{DEV_A}/history.db", f"devices/{DEV_B}/history.db"):
        rolled = next(i for i, line in enumerate(lines) if line.startswith(label + " rolled="))
        assert lines[rolled + 1].startswith(label + " diagnostics cleared_rows=")
    assert "done files=3 failed=0 skipped=0" in text


def test_every_line_of_the_rollup_run_is_unchanged(tmp_path, monkeypatch):
    first, second = tmp_path / "with", tmp_path / "without"
    first.mkdir()
    second.mkdir()
    _seed_root(first)
    _seed_root(second)

    _code, text = _run(first)
    monkeypatch.setattr(history_maintenance, "_diagnostics_entry", lambda *args: None)
    _code, bare = _run(second)

    def kept(output):
        return [line for line in output.splitlines()[1:] if " diagnostics " not in line]

    assert kept(text) == kept(bare)
    assert text.count(" diagnostics ") == 3


def test_the_line_counts_what_the_prune_changed(tmp_path):
    _seed_root(tmp_path, frames=(DEV_A,))

    _code, text = _run(tmp_path)

    # The 120-day-old reading is rolled up first; the 100-day-old one has no
    # diagnostic values, so only its event is left to delete.
    assert f"devices/{DEV_A}/history.db diagnostics cleared_rows=0 events_deleted=1" in text


def test_the_prune_runs_on_the_live_file_while_its_battery_gate_is_closed(tmp_path):
    _seed_fleet_db(tmp_path, None)
    live = _frame_dir(tmp_path)
    conn = history_db.connect(str(live))
    _insert_health(conn, _aged(120), 3900)
    _insert_health(conn, _aged(1), 3700)
    _insert_event(conn, _aged(100))
    conn.commit()
    conn.close()

    code, text = _run(tmp_path)

    assert code == 0
    assert "history.db skipped: no clean cut-off instant recorded" in text
    assert "history.db diagnostics cleared_rows=1 events_deleted=1" in text
    old, recent = _rows_in(live)
    assert _is_cleared(old) and old["battery_mv"] == 3900
    assert not _is_cleared(recent)
    assert "done files=0 failed=0 skipped=1" in text


def test_a_row_the_rollup_deletes_is_not_left_for_the_prune(tmp_path):
    conn = _open(_frame_dir(tmp_path, DEV_A))
    _insert_health(conn, _aged(200), 3900)
    _insert_health(conn, _aged(1), 3700)
    conn.commit()
    conn.close()

    _code, text = _run(tmp_path)

    assert f"devices/{DEV_A}/history.db rolled=1" in text
    assert f"devices/{DEV_A}/history.db diagnostics cleared_rows=0 events_deleted=0" in text
    assert [row["battery_mv"] for row in _rows_in(tmp_path / "devices" / DEV_A)] == [3700]


def test_the_time_limit_message_is_unchanged_and_no_diagnostics_run_after_it(tmp_path):
    _seed_root(tmp_path)

    code, text = _run(tmp_path, max_seconds=0)

    assert code == 0
    assert "left for the next run: history.db, devices/%s/history.db" % DEV_A in text
    assert " diagnostics " not in text
    assert sum(1 for row in _rows_in(tmp_path / "devices" / DEV_A) if not _is_cleared(row)) == 2


def _stamp(directory):
    """The database file and its write-ahead log; a log that does not exist
    reads as empty, since a read-only open may create it empty."""
    names = [directory / "history.db", directory / "history.db-wal"]
    return [path.read_bytes() if path.exists() else b"" for path in names]


def test_dry_run_reports_would_counts_and_changes_no_file(tmp_path):
    _seed_root(tmp_path)
    directories = [tmp_path, tmp_path / "devices" / DEV_A, tmp_path / "devices" / DEV_B]
    before = [_stamp(directory) for directory in directories]

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert [_stamp(directory) for directory in directories] == before
    for label in ("history.db", f"devices/{DEV_A}/history.db"):
        assert f"{label} diagnostics would_clear_rows=1 would_delete_events=1" in text
    lines = text.splitlines()
    rolled = next(i for i, line in enumerate(lines) if line.startswith("history.db auto_vacuum="))
    assert lines[rolled + 1].startswith("history.db diagnostics would_clear_rows=")


def test_dry_run_reports_the_diagnostics_of_a_gated_live_file(tmp_path):
    _seed_root(tmp_path, cut_off=None, frames=(None,))

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert "live gate: closed" in text
    assert "history.db diagnostics would_clear_rows=1 would_delete_events=1" in text


def test_dry_run_reads_zero_for_a_file_without_the_diagnostic_schema(tmp_path):
    directory = _frame_dir(tmp_path, DEV_A)
    conn = _open(directory)
    _insert_health(conn, _aged(200), 3001, diag=False)
    conn.commit()
    conn.execute("DROP TABLE device_events")
    for name in diag_report.DIAG_COLUMNS:
        conn.execute(f"ALTER TABLE device_health DROP COLUMN {name}")
    conn.execute("PRAGMA user_version=2")
    conn.commit()
    conn.close()
    before = _stamp(directory)

    code, text = _run(tmp_path, dry_run=True)

    assert code == 0
    assert f"devices/{DEV_A}/history.db diagnostics would_clear_rows=0 would_delete_events=0" in text
    assert _stamp(directory) == before


def test_a_failing_file_is_reported_counted_once_and_the_others_still_run(tmp_path):
    _seed_root(tmp_path, frames=(DEV_A,))
    broken = _frame_dir(tmp_path, DEV_B)
    (broken / "history.db").write_bytes(b"not a database" * 50)

    code, text = _run(tmp_path)

    assert code == 1
    assert f"devices/{DEV_B}/history.db failed: DatabaseError" in text
    assert f"devices/{DEV_B}/history.db diagnostics failed: DatabaseError" in text
    assert "done files=1 failed=1 skipped=0" in text
    assert f"devices/{DEV_A}/history.db diagnostics cleared_rows=0 events_deleted=1" in text


def test_a_diagnostics_only_failure_marks_the_file_failed_not_done(tmp_path, monkeypatch):
    _seed_root(tmp_path, frames=(DEV_A, DEV_B))
    real = history_maintenance.prune_diagnostics_file

    def prune(state_dir, *args, **kwargs):
        if state_dir.endswith(DEV_A):
            raise sqlite3.OperationalError("disk I/O error")
        return real(state_dir, *args, **kwargs)

    monkeypatch.setattr(history_maintenance, "prune_diagnostics_file", prune)

    code, text = _run(tmp_path)

    assert code == 1
    assert f"devices/{DEV_A}/history.db diagnostics failed: OperationalError" in text
    assert f"devices/{DEV_B}/history.db diagnostics cleared_rows=" in text
    assert "done files=1 failed=1 skipped=0" in text


def test_a_writer_between_two_batches_succeeds_and_keeps_its_diagnostics(tmp_path, monkeypatch):
    _seed_mixed(tmp_path, old=10)
    written = []

    class Clock:
        monotonic = staticmethod(time.monotonic)

        @staticmethod
        def sleep(_seconds):
            conn = history_db.connect(str(tmp_path))
            stamp = _text(NOW - timedelta(seconds=len(written)))
            written.append(history_db.record_device_health(
                conn, stamp, battery_mv=4100 + len(written), diag_header=TYPICAL_HEADER))
            conn.close()

    monkeypatch.setattr(history_maintenance, "time", Clock)

    stats = _prune(tmp_path, batch_rows=3)

    assert stats == history_maintenance.DiagPruneStats(10, 10)
    assert len(written) >= 3 and set(written) == {1}
    fresh = [row for row in _rows(tmp_path) if row["battery_mv"] >= 4100]
    assert len(fresh) == len(written)
    assert all(row["diag_wifi_channel"] == 6 for row in fresh)


def test_a_concurrent_writer_is_never_blocked_for_long_and_loses_nothing(tmp_path, monkeypatch):
    conn = _open(tmp_path)
    conn.executemany(
        "INSERT INTO device_health (ts, battery_mv, diag_reset_count) VALUES (?, ?, 1)",
        [(_text(NOW - timedelta(days=100, minutes=index)), 3000 + index % 500)
         for index in range(20000)])
    conn.commit()
    conn.close()
    monkeypatch.setattr(history_maintenance, "_BATCH_PAUSE_S", 0.005)
    stop = threading.Event()
    waits, errors, written = [], [], []

    def writer():
        try:
            link = history_db.connect(str(tmp_path))
            index = 0
            while not stop.is_set():
                began = time.monotonic()
                history_db.record_device_health(
                    link, _text(NOW - timedelta(seconds=index)), battery_mv=5000 + index,
                    diag_header=TYPICAL_HEADER)
                waits.append(time.monotonic() - began)
                written.append(5000 + index)
                index += 1
                time.sleep(0.005)
            link.close()
        except Exception as exc:  # reported through the assertions below
            errors.append(exc)

    thread = threading.Thread(target=writer)
    thread.start()
    time.sleep(0.05)
    try:
        stats = _prune(tmp_path, batch_rows=500)
    finally:
        stop.set()
        thread.join()

    assert not errors and written
    assert stats.rows_cleared == 20000
    assert max(waits) < 1.0
    stored = {row["battery_mv"] for row in _rows(tmp_path) if row["battery_mv"] >= 5000}
    assert stored == set(written)
    assert all(row["diag_wifi_channel"] == 6 for row in _rows(tmp_path)
               if row["battery_mv"] >= 5000)
