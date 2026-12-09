#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for server/live_frame_migrate.py: the explicit, idempotent, atomic
move of the live frame's state from the state root into devices/<id>/."""
import json
import sqlite3
import os

import pytest

import server.atomic_io as atomic_io
import server.device_dirs as device_dirs
import server.fleet_db as fleet_db
import server.history_db as history_db
import server.live_frame_migrate as lfm
import skypane_live_state as live


@pytest.fixture
def root(tmp_path):
    """A production-shaped root: the live frame at ".", its files in the root,
    a gallery, a WAL history, fleet-shared files and one ordinary frame."""
    state = str(tmp_path)
    seeded = live.seed_live_like_state(state, moved=False)
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery" / "20260101T000000Z.png").write_bytes(b"png-one")
    (tmp_path / "colour_rules.json").write_text('{"rules": []}')
    (tmp_path / "calendar_rules.json").write_text('{"entries": []}')
    (tmp_path / "manual_resolutions.json").write_text('{"shared": true}')
    (tmp_path / "firmware").mkdir(exist_ok=True)
    with history_db.open_db(state) as conn:
        history_db.record_device_health(conn, "2026-12-01T10:00:00+00:00", battery_mv=3900)
        history_db.record_device_health(conn, "2026-12-01T11:00:00+00:00", battery_mv=3890)
    device_dirs.record_live_macs(state, {seeded.mac})
    conn = fleet_db.connect(state)
    try:
        with fleet_db.transaction(conn):
            owner = conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"]
            other = fleet_db.add_device(
                conn, "aa:bb:cc:dd:ee:02", "0" * 64, "xiao-ee02-13in3-spectra6",
                owner, state_path="auto")
        device_dirs.provision_device_dir(state, other, 1200, 1600)
    finally:
        conn.close()
    seeded.other_id = other
    return seeded


def _live_id(state):
    conn = fleet_db.connect_readonly(state)
    try:
        return conn.execute(
            "SELECT id FROM devices WHERE mac = ?", (live.DEFAULT_MAC,)).fetchone()["id"]
    finally:
        conn.close()


def _row_path(state, device_id):
    conn = fleet_db.connect_readonly(state)
    try:
        return conn.execute(
            "SELECT state_path FROM devices WHERE id = ?", (device_id,)).fetchone()[0]
    finally:
        conn.close()


def _history_rows(directory):
    with history_db.open_db(directory) as conn:
        return conn.execute("SELECT COUNT(*) FROM device_health").fetchone()[0]


def _snap(state):
    """The directory snapshot without the empty WAL sides a read-only open leaves."""
    return {k: v for k, v in live.snapshot_dir(state).items()
            if not k.endswith(("-wal", "-shm"))}


def _tree(path):
    return {k: v[0] for k, v in live.snapshot_dir(path).items()}


def test_move_puts_the_live_state_in_its_own_directory(root):
    state = root.state_dir
    device_id = _live_id(state)
    config = (open(os.path.join(state, "device_config.json"), "rb").read())
    report = lfm.migrate(state)
    target = os.path.join(state, "devices", device_id)
    assert report.pending is True
    assert _row_path(state, device_id) == "devices/" + device_id
    assert open(os.path.join(target, "device_config.json"), "rb").read() == config
    assert os.path.isfile(os.path.join(target, "poll_state.json"))
    assert os.path.isfile(os.path.join(target, "battery_state.json"))
    assert os.path.isfile(os.path.join(target, "panel.bin"))
    assert os.path.isfile(os.path.join(target, "colour_rules.json"))
    assert os.path.isfile(os.path.join(target, "gallery", "20260101T000000Z.png"))
    assert _history_rows(target) == 2
    assert not os.path.exists(os.path.join(target, lfm.MARKER_FILENAME))


def test_shared_files_and_the_other_frame_stay_untouched(root):
    state = root.state_dir
    before_other = _tree(os.path.join(state, "devices", root.other_id))
    shared = {n: open(os.path.join(state, n), "rb").read()
              for n in ("manual_resolutions.json", "devices.json", "byos_state.json")}
    lfm.migrate(state)
    assert _tree(os.path.join(state, "devices", root.other_id)) == before_other
    for name, data in shared.items():
        assert open(os.path.join(state, name), "rb").read() == data
    assert os.path.isfile(os.path.join(state, "fleet.db"))
    assert os.path.isdir(os.path.join(state, "firmware"))


def test_originals_are_kept_aside_never_deleted(root):
    state = root.state_dir
    lfm.migrate(state)
    kept = os.path.join(state, "retired-legacy")
    (name,) = os.listdir(kept)
    assert name.startswith("live-frame-")
    items = set(os.listdir(os.path.join(kept, name)))
    assert {"device_config.json", "panel.bin", "history.db", "gallery"} <= items
    for moved in ("device_config.json", "history.db", "gallery", "panel.bin"):
        assert not os.path.exists(os.path.join(state, moved))


def test_a_second_run_changes_nothing(root):
    state = root.state_dir
    lfm.migrate(state)
    snap = _snap(state)
    report = lfm.migrate(state)
    assert report.pending is False
    assert report.lines == ["nothing to do"]
    assert _snap(state) == snap


def test_the_live_record_is_emptied(root):
    state = root.state_dir
    lfm.migrate(state)
    assert device_dirs.read_live_macs(state) == frozenset()


def test_dry_run_and_check_write_nothing_and_report_pending(root, capsys):
    state = root.state_dir
    snap = _snap(state)
    assert lfm.main(["--state-dir", state, "--dry-run"]) == 0
    assert lfm.main(["--state-dir", state, "--check"]) == lfm.EXIT_PENDING
    assert "would move" in capsys.readouterr().out
    assert _snap(state) == snap
    lfm.migrate(state)
    assert lfm.main(["--state-dir", state, "--check"]) == 0


def test_no_fleet_db_is_nothing_to_do(tmp_path):
    assert lfm.main(["--state-dir", str(tmp_path), "--check"]) == 0
    assert lfm.main(["--state-dir", str(tmp_path)]) == 0


def test_a_poll_in_progress_refuses_the_move(root):
    state = root.state_dir
    snap = live.snapshot_dir(state)
    with atomic_io.exclusive_lock(os.path.join(state, "poll.lock"), 0, blocking=False):
        assert lfm.main(["--state-dir", state]) == 2
    assert live.snapshot_dir(state)["fleet.db"] == snap["fleet.db"]
    assert _row_path(state, _live_id(state)) == "."


# ---- crash points: every one is finished or undone by the next run -------


@pytest.mark.parametrize("crash_at", [
    "_install_directory", "_write_journal_after_install", "_flip_rows",
    "_retire_originals", "_drop_markers"])
def test_a_run_killed_at_any_step_is_finished_by_the_next(root, monkeypatch, crash_at):
    state = root.state_dir
    device_id = _live_id(state)
    expected_history = _history_rows(state)
    original = getattr(lfm, crash_at.replace("_write_journal_after_install", "_flip_rows"))
    calls = {"n": 0}

    def boom(*args, **kwargs):
        calls["n"] += 1
        raise KeyboardInterrupt("simulated kill")

    target = crash_at.replace("_write_journal_after_install", "_flip_rows")
    monkeypatch.setattr(lfm, target, boom)
    with pytest.raises(KeyboardInterrupt):
        lfm.migrate(state)
    monkeypatch.setattr(lfm, target, original)
    # While half done, the frame is still served from exactly one layout.
    path = _row_path(state, device_id)
    assert path in (".", "devices/" + device_id)
    if path == ".":
        assert _history_rows(state) == expected_history
    lfm.migrate(state)
    assert _row_path(state, device_id) == "devices/" + device_id
    assert _history_rows(os.path.join(state, "devices", device_id)) == expected_history
    assert not os.path.exists(os.path.join(state, "history.db"))
    assert lfm.migrate(state).pending is False
    leftovers = [n for n in os.listdir(os.path.join(state, "devices"))
                 if n.startswith(lfm.STAGING_PREFIX)]
    assert leftovers == []
    assert not os.path.exists(
        os.path.join(state, "devices", device_id, lfm.MARKER_FILENAME))


def test_a_directory_that_is_not_ours_stops_the_move(root):
    state = root.state_dir
    device_id = _live_id(state)
    stray = os.path.join(state, "devices", device_id)
    os.makedirs(stray)
    with open(os.path.join(stray, "keep.txt"), "w") as fh:
        fh.write("someone else's file")
    assert lfm.main(["--state-dir", state]) == 2
    assert _row_path(state, device_id) == "."
    assert os.path.isfile(os.path.join(stray, "keep.txt"))
    assert os.path.isfile(os.path.join(state, "history.db"))


def test_a_corrupt_copy_is_refused_and_the_root_stays_intact(root, monkeypatch):
    state = root.state_dir
    device_id = _live_id(state)

    def bad_counts(conn):
        bad_counts.n += 1
        return {"device_health": bad_counts.n}
    bad_counts.n = 0
    monkeypatch.setattr(lfm, "_table_counts", bad_counts)
    assert lfm.main(["--state-dir", state]) == 2
    assert _row_path(state, device_id) == "."
    assert os.path.isfile(os.path.join(state, "history.db"))
    assert not os.path.exists(os.path.join(state, "devices", device_id))


def test_a_symbolic_link_in_the_frame_state_is_refused(root):
    state = root.state_dir
    os.symlink("/etc/hostname", os.path.join(state, "gallery", "link.png"))
    assert lfm.main(["--state-dir", state]) == 2
    assert _row_path(state, _live_id(state)) == "."


# ---- rollback -----------------------------------------------------------


def test_revert_restores_the_old_layout(root):
    state = root.state_dir
    device_id = _live_id(state)
    before = {n: _tree(os.path.join(state, n)) if os.path.isdir(os.path.join(state, n))
              else open(os.path.join(state, n), "rb").read()
              for n in ("device_config.json", "gallery", "panel.bin")}
    lfm.migrate(state)
    report = lfm.revert(state)
    assert report.pending is True
    assert _row_path(state, device_id) == "."
    assert _history_rows(state) == 2
    for name, value in before.items():
        full = os.path.join(state, name)
        assert (_tree(full) if os.path.isdir(full) else open(full, "rb").read()) == value
    assert device_dirs.read_live_macs(state) == frozenset({live.DEFAULT_MAC})
    assert not os.path.exists(os.path.join(state, "devices", device_id))
    assert lfm.revert(state).pending is False
    # The move can then run again.
    assert lfm.migrate(state).pending is True
    assert _row_path(state, device_id) == "devices/" + device_id


def test_revert_refuses_when_the_root_already_has_the_files(root):
    state = root.state_dir
    lfm.migrate(state)
    with open(os.path.join(state, "device_config.json"), "w") as fh:
        fh.write("{}")
    assert lfm.main(["--state-dir", state, "--revert"]) == 2
    assert _row_path(state, _live_id(state)).startswith("devices/")


def test_the_moved_frame_resolves_like_any_other_frame(root):
    state = root.state_dir
    device_id = _live_id(state)
    lfm.migrate(state)
    path = _row_path(state, device_id)
    assert device_dirs.valid_state_path(path)
    assert device_dirs.resolve_state_dir(state, path) == os.path.join(
        state, "devices", device_id)
    labels = [label for label, _directory in device_dirs.history_state_dirs(state)]
    assert f"devices/{device_id}/history.db" in labels


def test_journal_shape(root):
    state = root.state_dir
    lfm.migrate(state)
    doc = json.load(open(os.path.join(state, lfm.JOURNAL_FILENAME)))
    assert doc["status"] == lfm.STATUS_DONE
    assert doc["ids"] == [_live_id(state)]
    assert "history.db" in doc["items"]


# ---- refusals and edges -------------------------------------------------


def test_an_unreadable_or_unknown_journal_stops_the_run(root):
    state = root.state_dir
    path = os.path.join(state, lfm.JOURNAL_FILENAME)
    with open(path, "w") as fh:
        fh.write("not json")
    assert lfm.main(["--state-dir", state]) == 2
    with open(path, "w") as fh:
        fh.write('{"version": 99}')
    assert lfm.main(["--state-dir", state]) == 2
    assert _row_path(state, _live_id(state)) == "."


def test_a_legacy_row_with_an_unusable_id_stops_the_run(root):
    state = root.state_dir
    conn = fleet_db.connect(state)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("UPDATE devices SET id = 'bad-id' WHERE mac = ?", (live.DEFAULT_MAC,))
        conn.commit()
    finally:
        conn.close()
    assert lfm.main(["--state-dir", state]) == 2


def test_a_history_that_fails_its_integrity_check_is_refused(root, monkeypatch):
    state = root.state_dir
    real_connect = sqlite3.connect

    class _Corrupt(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.startswith("PRAGMA integrity_check"):
                return real_connect(":memory:").execute("SELECT 'corrupt'")
            return super().execute(sql, *args)

    def connect(target, *args, **kwargs):
        if lfm.STAGING_PREFIX in str(target):
            kwargs["factory"] = _Corrupt
        return real_connect(target, *args, **kwargs)

    monkeypatch.setattr(lfm.sqlite3, "connect", connect)
    assert lfm.main(["--state-dir", state]) == 2
    assert _row_path(state, _live_id(state)) == "."


def test_revert_with_nothing_done_and_without_a_fleet(tmp_path, root):
    assert lfm.revert(root.state_dir).pending is False
    assert lfm.main(["--state-dir", root.state_dir, "--revert"]) == 0


def test_a_database_error_is_reported_without_detail(root, monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error with /secret/path")

    monkeypatch.setattr(lfm, "migrate", boom)
    assert lfm.main(["--state-dir", root.state_dir]) == 1
    assert "/secret/path" not in capsys.readouterr().err


def test_an_interrupted_run_is_described_by_the_dry_run(root, monkeypatch, capsys):
    state = root.state_dir

    def boom(*args, **kwargs):
        raise KeyboardInterrupt("simulated kill")

    monkeypatch.setattr(lfm, "_retire_originals", boom)
    with pytest.raises(KeyboardInterrupt):
        lfm.migrate(state)
    monkeypatch.undo()
    assert lfm.main(["--state-dir", state, "--check"]) == lfm.EXIT_PENDING
    assert "finish a previous run" in capsys.readouterr().out
