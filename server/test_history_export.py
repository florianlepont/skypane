#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The battery read-out core: the frame list, the selection, the date bounds,
the live frame's clean flag, every reading exactly once (above the old row
cap and while a prune commits mid-stream) and the per-frame error line.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.device_dirs as device_dirs  # noqa: E402
import server.fleet_db as fleet_db  # noqa: E402
import server.hardware as hardware  # noqa: E402
import server.history_db as history_db  # noqa: E402
import server.history_export as history_export  # noqa: E402
import server.history_maintenance as history_maintenance  # noqa: E402

NOW = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
CUT_OFF = datetime(2026, 10, 1, 12, 8, 0, tzinfo=timezone.utc)
_SECRET = "d" * 64
_INSERT = (
    "INSERT INTO device_health (" + ", ".join(history_db.DEVICE_HEALTH_COLUMNS)
    + ") VALUES (" + ", ".join("?" * len(history_db.DEVICE_HEALTH_COLUMNS)) + ")")
_WAKE_WIDTH = len(history_db.DEVICE_HEALTH_COLUMNS[5:])


class Fleet:
    """A fleet.db in a temp state root with a live frame and two others."""

    def __init__(self, root):
        self.root = str(root)
        conn = fleet_db.connect(self.root)
        try:
            fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
            owner = fleet_db.add_user(conn, "admin@example.test", "admin")
            self.live = self._add(conn, "aa:bb:cc:00:00:01", owner, "Live", ".")
            self.second = self._add(conn, "aa:bb:cc:00:00:02", owner, "Second", "auto")
            self.other_type = self._add(
                conn, "aa:bb:cc:00:00:03", owner, "Other", "auto",
                hardware.EVALUATION_KEY)
            self.gone = self._add(conn, "aa:bb:cc:00:00:04", owner, "Gone", "auto")
            fleet_db.park_retired(conn, self.gone, 1_700_000_000)
        finally:
            conn.close()
        for frame_id in (self.second, self.other_type, self.gone):
            os.makedirs(self.directory(frame_id), exist_ok=True)

    @staticmethod
    def _add(conn, mac, owner, name, state_path, hardware_type=hardware.LEGACY_KEY):
        return fleet_db.add_device(
            conn, mac, _SECRET, hardware_type, owner, name=name,
            state_path=state_path, environ={hardware.SECOND_ENV_VAR: "1"})

    def directory(self, frame_id):
        if frame_id == self.live:
            return self.root
        return device_dirs.resolve_state_dir(
            self.root, device_dirs.state_path_for(frame_id))

    def record_cut_off(self, moment=CUT_OFF):
        conn = fleet_db.connect(self.root)
        try:
            fleet_db.meta_set(
                conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE,
                fleet_db.format_clean_since(moment))
        finally:
            conn.close()


@pytest.fixture
def fleet(tmp_path):
    return Fleet(tmp_path)


def seed(directory, moments, battery=3700):
    """One raw row per moment (an aware datetime or a ready `ts` string)."""
    rows = []
    for index, moment in enumerate(moments):
        ts = moment if isinstance(moment, str) else history_db.utc_text(moment)
        rows.append((ts, battery + index % 50, "1.0.0", "timer", "-60")
                    + (None,) * _WAKE_WIDTH)
    conn = history_db.connect(directory)
    try:
        conn.executemany(_INSERT, rows)
        conn.commit()
    finally:
        conn.close()
    return len(rows)


def hourly_moments(start, hours, per_hour=4):
    step = timedelta(hours=1) / per_hour
    return [start + index * step for index in range(hours * per_hour)]


def read(frames, **kwargs):
    """(data lines, end line) of a full stream."""
    chunks = list(history_export.stream_lines(frames, **kwargs))
    lines = [json.loads(line) for line in b"".join(chunks).decode("utf-8").splitlines()]
    return lines[:-1], lines[-1]


def frames_of(fleet, *ids):
    listed = {f.frame_id: f for f in history_export.list_export_frames(fleet.root)}
    return [listed[frame_id] for frame_id in ids]


def stored_total(lines):
    raw = [line for line in lines if line["kind"] == "raw"]
    hourly = [line for line in lines if line["kind"] == "hourly"]
    return len(raw) + sum(line["row_count"] for line in hourly)


# list_export_frames

def test_the_frame_list_is_ordered_and_carries_no_identity(fleet):
    frames = history_export.list_export_frames(fleet.root)

    assert [f.frame_id for f in frames] == sorted(
        [fleet.live, fleet.second, fleet.other_type, fleet.gone])
    by_id = {f.frame_id: f for f in frames}
    assert by_id[fleet.live].live is True
    assert by_id[fleet.second].live is False
    assert by_id[fleet.gone].retired is True
    assert by_id[fleet.second].retired is False
    assert by_id[fleet.second].hardware_label == hardware.REGISTRY[hardware.LEGACY_KEY].label
    assert by_id[fleet.other_type].hardware_type == hardware.EVALUATION_KEY
    assert by_id[fleet.second].name == "Second"
    flat = json.dumps([list(f) for f in frames])
    assert "aa:bb:cc" not in flat and "example.test" not in flat and _SECRET not in flat


def test_a_retired_frame_registered_again_is_listed_once(fleet):
    conn = fleet_db.connect(fleet.root)
    try:
        conn.execute("DELETE FROM devices WHERE id = ?", (fleet.second,))
        conn.execute(
            "INSERT INTO pending_devices (id, mac, secret_sha256, hardware_type, "
            "status, created_at, previous_device_id, previous_state_path, "
            "previous_name, retired_at) VALUES (?, ?, ?, ?, 'retired', 'x', ?, ?, 'Old', 5)",
            ("p_00000001", "aa:bb:cc:00:00:09", _SECRET, hardware.LEGACY_KEY,
             fleet.second, device_dirs.state_path_for(fleet.second)))
        conn.execute(
            "INSERT INTO devices (id, mac, secret_sha256, hardware_type, owner_user_id, "
            "name, state_path, created_at) SELECT ?, ?, secret_sha256, hardware_type, "
            "owner_user_id, 'Back', ?, 'x' FROM devices WHERE id = ?",
            (fleet.second, "aa:bb:cc:00:00:0a", device_dirs.state_path_for(fleet.second),
             fleet.live))
    finally:
        conn.close()

    listed = [f for f in history_export.list_export_frames(fleet.root)
              if f.frame_id == fleet.second]

    assert len(listed) == 1 and listed[0].retired is False


def test_a_row_with_a_foreign_state_path_is_left_out(fleet):
    conn = fleet_db.connect(fleet.root)
    try:
        conn.execute("UPDATE devices SET state_path = ? WHERE id = ?",
                     ("devices/d_00000000", fleet.second))
    finally:
        conn.close()

    ids = [f.frame_id for f in history_export.list_export_frames(fleet.root)]

    assert fleet.second not in ids and fleet.live in ids


def test_an_absent_fleet_db_lists_no_frame(tmp_path):
    assert history_export.list_export_frames(str(tmp_path)) == []


# selection

def test_selecting_a_type_streams_only_that_type_in_id_order(fleet):
    frames = history_export.list_export_frames(fleet.root)

    chosen = history_export.select_frames(
        frames, history_export.Selection(hardware_type=hardware.LEGACY_KEY))
    one = history_export.select_frames(
        frames, history_export.Selection(frame_id=fleet.second))

    assert [f.frame_id for f in chosen] == sorted([fleet.live, fleet.second, fleet.gone])
    assert [f.frame_id for f in one] == [fleet.second]
    assert len(history_export.select_frames(frames, history_export.Selection())) == 4


# exactly once

def test_exactly_once_above_the_old_cap_with_hourly_rows(fleet):
    directory = fleet.directory(fleet.second)
    rolled = hourly_moments(NOW - timedelta(days=200), 24)
    seed(directory, rolled)
    seed(directory, [rolled[0]] * 3, battery=4000)  # duplicate ts values
    recent = [NOW - timedelta(seconds=index) for index in range(100_001)]
    seed(directory, recent)
    history_maintenance.rollup_file(directory, NOW)
    stored = len(rolled) + 3 + len(recent)

    data, end = read(frames_of(fleet, fleet.second))

    assert stored_total(data) == stored
    assert any(line["kind"] == "hourly" for line in data)
    assert sum(1 for line in data if line["kind"] == "raw") > 100_000
    assert end == {"kind": "end", "rows": len(data), "frames": 1, "errors": 0}


def test_snapshot_during_prune_counts_every_reading_once(fleet):
    directory = fleet.directory(fleet.second)
    earlier = hourly_moments(NOW - timedelta(days=200), 24)
    later = hourly_moments(NOW - timedelta(days=150), 24)
    seed(directory, earlier + [NOW])
    history_maintenance.rollup_file(directory, NOW)
    seed(directory, later)
    stored = len(earlier) + len(later) + 1
    # The first chunk is exactly the 24 stored hourly lines; the prune below
    # runs between the hourly part and the raw part of the stream.
    stream = history_export.stream_lines(frames_of(fleet, fleet.second), chunk_rows=24)

    first = next(stream)
    stats = history_maintenance.rollup_file(directory, NOW)
    rest = b"".join(stream)

    assert stats.rows_rolled == len(later)
    lines = [json.loads(line) for line in (first + rest).decode("utf-8").splitlines()]
    assert stored_total(lines[:-1]) == stored
    assert lines[-1]["rows"] == len(lines) - 1


# bounds

def test_bounds_select_hours_and_rows_with_until_exclusive(fleet):
    directory = fleet.directory(fleet.second)
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    seed(directory, hourly_moments(start, 6))
    seed(directory, [NOW - timedelta(days=1), NOW - timedelta(days=2), NOW])
    history_maintenance.rollup_file(directory, NOW)
    frames = frames_of(fleet, fleet.second)

    hours, _ = read(frames, selection=history_export.Selection(
        since=start + timedelta(hours=1), until=start + timedelta(hours=3)))
    inside, _ = read(frames, selection=history_export.Selection(
        since=start + timedelta(hours=1, minutes=30), until=start + timedelta(hours=3)))
    raw, _ = read(frames, selection=history_export.Selection(
        since=NOW - timedelta(days=2), until=NOW))

    assert [line["ts"] for line in hours] == [
        history_db.utc_text(start + timedelta(hours=h)) for h in (1, 2)]
    assert [line["ts"] for line in inside] == [history_db.utc_text(start + timedelta(hours=2))]
    assert [line["ts"] for line in raw] == [
        history_db.utc_text(NOW - timedelta(days=2)),
        history_db.utc_text(NOW - timedelta(days=1))]


def test_a_since_older_than_400_days_is_accepted(fleet):
    directory = fleet.directory(fleet.second)
    old = NOW - timedelta(days=700)
    seed(directory, [old, NOW])

    data, _ = read(frames_of(fleet, fleet.second), selection=history_export.Selection(
        since=NOW - timedelta(days=800)))

    assert len(data) == 2


# the live frame's clean flag

def test_live_clean_starts_at_the_cut_off_by_default(fleet):
    fleet.record_cut_off()
    seed(fleet.root, [CUT_OFF - timedelta(seconds=1), CUT_OFF, CUT_OFF + timedelta(hours=1)])
    conn = fleet_db.connect_readonly(fleet.root)
    try:
        clean_since = fleet_db.live_battery_clean_since(conn)
    finally:
        conn.close()
    assert clean_since == CUT_OFF

    data, _ = read(frames_of(fleet, fleet.live), clean_since=clean_since)

    assert [line["ts"] for line in data] == [
        history_db.utc_text(CUT_OFF), history_db.utc_text(CUT_OFF + timedelta(hours=1))]
    assert all(line["clean"] is True for line in data)


def test_live_clean_marks_rows_before_the_cut_off_false_for_an_earlier_since(fleet):
    seed(fleet.root, [CUT_OFF - timedelta(days=1), CUT_OFF, CUT_OFF + timedelta(days=1)])

    data, _ = read(
        frames_of(fleet, fleet.live), clean_since=CUT_OFF,
        selection=history_export.Selection(since=CUT_OFF - timedelta(days=2)))

    assert [line["clean"] for line in data] == [False, True, True]


def test_live_clean_is_null_without_a_recorded_instant(fleet):
    seed(fleet.root, [CUT_OFF])
    seed(fleet.directory(fleet.second), [CUT_OFF])

    live, _ = read(frames_of(fleet, fleet.live))
    other, _ = read(frames_of(fleet, fleet.second))

    assert [line["clean"] for line in live] == [None]
    assert [line["clean"] for line in other] == [True]


def test_clean_applies_to_hourly_lines_of_the_live_frame(fleet):
    seed(fleet.root, hourly_moments(CUT_OFF - timedelta(days=100), 3))
    seed(fleet.root, [NOW])
    history_maintenance.rollup_file(fleet.root, NOW)

    data, _ = read(
        frames_of(fleet, fleet.live), clean_since=CUT_OFF,
        selection=history_export.Selection(
            since=CUT_OFF - timedelta(days=200), until=CUT_OFF))

    assert data and all(line["kind"] == "hourly" and line["clean"] is False for line in data)


def test_a_line_carries_no_identity_key(fleet):
    seed(fleet.root, [NOW - timedelta(days=200), NOW])
    history_maintenance.rollup_file(fleet.root, NOW)

    data, _ = read(frames_of(fleet, fleet.live))

    keys = set().union(*(set(line) for line in data))
    assert {"kind", "frame", "hardware_type", "clean"} <= keys
    assert not keys & {"mac", "owner_email", "name", "token", "secret", "location"}


# errors

def test_an_unreadable_history_yields_one_error_line_and_the_stream_goes_on(fleet):
    seed(fleet.directory(fleet.second), [NOW])
    seed(fleet.directory(fleet.other_type), [NOW, NOW - timedelta(days=1)])
    path = history_db.history_db_path(fleet.directory(fleet.second))
    with open(path, "wb") as handle:
        handle.write(b"this is not a database" * 100)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(path + suffix):
            os.remove(path + suffix)

    data, end = read(frames_of(fleet, fleet.second, fleet.other_type))

    assert [line for line in data if line["kind"] == "error"] == [
        {"kind": "error", "frame": fleet.second}]
    assert sum(1 for line in data if line["kind"] == "raw") == 2
    assert end == {"kind": "end", "rows": 2, "frames": 2, "errors": 1}


def test_a_frame_without_a_history_file_contributes_nothing(fleet):
    data, end = read(frames_of(fleet, fleet.second))

    assert data == []
    assert end == {"kind": "end", "rows": 0, "frames": 1, "errors": 0}

