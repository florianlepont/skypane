# SPDX-License-Identifier: AGPL-3.0-only
"""Reset a frame's settings and delete its history (server/frame_options.py):
what changes, what is kept, the busy guard, the audit rows, no archive copy."""
import contextlib
import json
import os

import pytest

from server import (
    device_config, device_dirs, fleet_db, fleet_ops, frame_options, hardware,
    history_archive, history_db,
)

SECRET = "ab" * 32
MAC = "aa:bb:cc:dd:ee:01"
HW = hardware.LEGACY_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


@pytest.fixture
def frame(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "user")
    device_id = fleet_db.add_device(conn, MAC, SECRET, HW, owner, token="tok", state_path="auto")
    directory = device_dirs.resolve_state_dir(root, device_dirs.state_path_for(device_id))
    os.makedirs(directory, exist_ok=True)
    return device_id, directory


def _audit(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id")]


def _seed_history(directory):
    h = history_db.connect(directory)
    try:
        for n in range(3):
            history_db.record_runway_event(
                h, ts="2026-01-0%dT10:00:00Z" % (n + 1), hex="abc%d" % n,
                callsign="AFR%d" % n, airline="Air France")
        history_db.record_device_health(h, "2026-01-01T10:00:00Z", battery_mv=4000)
        history_db.record_poll_cycle(h, "2026-01-01T10:00:00Z", {})
        history_db.set_meta(h, "keep_me", "1")
        h.commit()
    finally:
        h.close()


def _counts(directory):
    h = history_db.connect(directory)
    try:
        return {
            t: h.execute("SELECT count(*) FROM %s" % t).fetchone()[0]
            for t in ("runway_events", "device_health", "device_health_hourly",
                      "poll_cycles", "meta")}
    finally:
        h.close()


@contextlib.contextmanager
def _busy(_directory):
    yield False


def test_reset_settings_restores_the_three_defaults_and_keeps_the_rest(conn, root, frame):
    device_id, directory = frame
    device_config.save_device_config(
        directory, wake_interval_s=900, redraw_interval_s=3600, led_enabled=False,
        tracked_runway=[r for r in device_config.RUNWAY_IDS if r != "3"][0],
        timezone="Europe/London")
    kept = device_config.load_device_config(directory)
    frame_options.reset_settings(conn, root, device_id, ACTOR)
    after = device_config.load_device_config(directory)
    assert after["wake_interval_s"] is None
    assert after["redraw_interval_s"] is None
    assert after["led_enabled"] is device_config.DEFAULT_LED_ENABLED
    for key in ("theme", "tracked_runway", "timezone", "quiet_hours_enabled", "layout"):
        assert after[key] == kept[key]
    row = [a for a in _audit(conn) if a["action"] == frame_options.ACTION_RESET_SETTINGS]
    assert [(r["outcome"], r["target_id"]) for r in row] == [("ok", device_id)]
    assert fleet_db.get_device(conn, device_id)["owner_user_id"] is not None


def test_reset_settings_of_unknown_frame_raises_not_found(conn, root):
    with pytest.raises(fleet_ops.NotFound):
        frame_options.reset_settings(conn, root, "0" * 32, ACTOR)


def test_reset_settings_refuses_a_busy_frame_and_changes_nothing(conn, root, frame):
    device_id, directory = frame
    device_config.save_device_config(directory, wake_interval_s=900)
    with pytest.raises(fleet_ops.FrameBusy):
        frame_options.reset_settings(conn, root, device_id, ACTOR, _busy)
    assert device_config.load_device_config(directory)["wake_interval_s"] == 900
    assert _audit(conn) == []


def test_delete_history_empties_flights_and_battery_and_keeps_the_rest(conn, root, frame):
    device_id, directory = frame
    _seed_history(directory)
    device_config.save_device_config(directory, wake_interval_s=900)
    done = frame_options.delete_history(conn, root, device_id, ACTOR)
    counts = _counts(directory)
    assert counts["runway_events"] == 0 and counts["device_health"] == 0
    assert counts["poll_cycles"] == 1 and counts["meta"] >= 1
    assert done.flights == 3 and done.battery == 1
    assert device_config.load_device_config(directory)["wake_interval_s"] == 900
    row = [a for a in _audit(conn) if a["action"] == frame_options.ACTION_DELETE_HISTORY]
    assert [r["outcome"] for r in row] == ["ok"]
    detail = json.loads(row[0]["detail"])
    assert detail == {"flights": 3, "battery": 1}


def test_delete_history_keeps_no_archive_copy(conn, root, frame):
    device_id, directory = frame
    _seed_history(directory)
    frame_options.delete_history(conn, root, device_id, ACTOR)
    assert not os.path.exists(os.path.join(root, history_archive.ARCHIVE_DIRNAME))
    assert not [a for a in _audit(conn) if a["action"] == fleet_ops.ACTION_HISTORY_ARCHIVE]


def test_delete_history_without_a_history_file_succeeds(conn, root, frame):
    device_id, _directory = frame
    done = frame_options.delete_history(conn, root, device_id, ACTOR)
    assert (done.flights, done.battery) == (0, 0)


def test_delete_history_refuses_a_busy_frame_and_changes_nothing(conn, root, frame):
    device_id, directory = frame
    _seed_history(directory)
    with pytest.raises(fleet_ops.FrameBusy):
        frame_options.delete_history(conn, root, device_id, ACTOR, _busy)
    assert _counts(directory)["runway_events"] == 3
    assert _audit(conn) == []


def test_delete_history_of_unknown_frame_raises_not_found(conn, root):
    with pytest.raises(fleet_ops.NotFound):
        frame_options.delete_history(conn, root, "0" * 32, ACTOR)


def test_delete_history_leaves_no_deleted_rows_in_the_file(conn, root, frame):
    device_id, directory = frame
    _seed_history(directory)
    frame_options.delete_history(conn, root, device_id, ACTOR)
    with open(os.path.join(directory, "history.db"), "rb") as fh:
        assert b"AFR1" not in fh.read()


@pytest.mark.parametrize("operation", ["reset_settings", "delete_history"])
def test_a_row_whose_state_path_names_another_frame_is_refused_and_changes_nothing(
        conn, root, frame, operation):
    device_id, _directory = frame
    owner = fleet_db.add_user(conn, "second@example.test", "user")
    other_id = fleet_db.add_device(
        conn, "aa:bb:cc:dd:ee:02", SECRET, HW, owner, token="tok-2", state_path="auto")
    other_dir = device_dirs.resolve_state_dir(root, device_dirs.state_path_for(other_id))
    os.makedirs(other_dir, exist_ok=True)
    _seed_history(other_dir)
    conn.execute(
        "UPDATE devices SET state_path = ? WHERE id = ?",
        (device_dirs.state_path_for(other_id), device_id))
    conn.commit()
    before = (_audit(conn), sorted(os.listdir(other_dir)))
    with pytest.raises(fleet_ops.OpsError):
        getattr(frame_options, operation)(conn, root, device_id, ACTOR)
    assert (_audit(conn), sorted(os.listdir(other_dir))) == before
    h = history_db.connect(other_dir)
    try:
        assert h.execute("SELECT COUNT(*) FROM runway_events").fetchone()[0] == 3
    finally:
        h.close()
