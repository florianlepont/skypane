# SPDX-License-Identifier: AGPL-3.0-only
"""deploy/tests/test_backup.py -- the nightly snapshot job. Exercises the
archive-name regex and CLI contract enforced by
deploy/backup/skypane_backup.py, loaded directly by path (importlib)
rather than as a package import, since deploy/backup/ is not itself a
package.
"""
import hashlib
import importlib.util
import os
import stat
import subprocess
import sys
import tarfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from server import fleet_db, history_db, metrics_store

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_MODULE_PATH = _REPO_ROOT / "deploy" / "backup" / "skypane_backup.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("skypane_backup", _MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


skypane_backup = _load_module()


def _members(archive_path):
    with tarfile.open(archive_path, "r:gz") as tar:
        return set(tar.getnames())


def _archive_names(archive_dir):
    return sorted(p.name for p in Path(archive_dir).iterdir() if skypane_backup.ARCHIVE_RE.match(p.name))


def _seed_minimal_state(state_dir):
    """A state/ directory with just enough for a run to succeed - no
    history.db at all (the "fresh box" case most other tests build on
    top of by adding one).
    """
    os.makedirs(state_dir, exist_ok=True)


class TestConsistentSnapshot:
    def test_concurrent_writer_produces_consistent_archive(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)

        conn = history_db.connect(str(state_dir))
        start_rows = 20
        for i in range(start_rows):
            history_db.record_device_health(conn, "2026-09-24T00:00:%02dZ" % i, battery_mv=3700 + i)

        conn.close()

        stop = threading.Event()
        written = []

        def writer():
            # A second, independent connection - sqlite3 connections are
            # not shareable across threads (check_same_thread=True), and
            # this is meant to simulate a genuinely separate writer
            # process (poll/companion), not the same connection object.
            writer_conn = history_db.connect(str(state_dir))
            n = start_rows
            while not stop.is_set():
                writer_conn.execute(
                    "INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)",
                    ("2026-09-24T00:01:%02d.%06dZ" % (n % 60, n), 3700),
                )
                writer_conn.commit()
                written.append(n)
                n += 1
                time.sleep(0.001)
            writer_conn.close()

        thread = threading.Thread(target=writer)
        thread.start()
        time.sleep(0.02)  # give the writer a head start before the snapshot
        try:
            rc = skypane_backup.main(
                ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir), "--keep", "14"]
            )
        finally:
            stop.set()
            thread.join()

        assert written  # the writer really did run concurrently with backup()
        assert rc == 0
        names = _archive_names(archive_dir)
        assert len(names) == 1
        archive_path = archive_dir / names[0]

        with tarfile.open(archive_path, "r:gz") as tar:
            tar.extractall(tmp_path / "restored", filter="data")
        restored_db = tmp_path / "restored" / "history.db"
        restored_conn = history_db.connect(str(tmp_path / "restored"))
        row = restored_conn.execute("PRAGMA integrity_check").fetchone()
        assert row[0] == "ok"
        count = restored_conn.execute("SELECT COUNT(*) FROM device_health").fetchone()[0]
        restored_conn.close()
        assert count >= start_rows
        assert restored_db.exists()


class TestMetricsStoreSnapshot:
    def test_the_metrics_store_is_archived_as_a_consistent_copy_without_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        for index in range(5):
            metrics_store.record_cycle(
                str(state_dir), "2026-11-18T10:0%d:00+00:00" % index, [("vrs", "found")])

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])

        assert rc == 0
        assert "not in include list" not in capsys.readouterr().out
        archive_path = archive_dir / _archive_names(archive_dir)[0]
        members = _members(archive_path)
        assert "metrics.db" in members
        assert "metrics.db-wal" not in members and "metrics.db-shm" not in members
        with tarfile.open(archive_path, "r:gz") as tar:
            tar.extractall(tmp_path / "restored", filter="data")
        restored = metrics_store.connect(str(tmp_path / "restored"))
        try:
            assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert restored.execute("SELECT SUM(n) FROM route_requests").fetchone()[0] == 5
        finally:
            restored.close()

    def test_wal_and_shm_files_of_the_store_are_known_exclusions(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        (state_dir / "metrics.db-wal").write_bytes(b"wal")
        (state_dir / "metrics.db-shm").write_bytes(b"shm")
        skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(tmp_path / "a")])
        assert "not in include list" not in capsys.readouterr().out


class TestArchiveMembers:
    def test_include_list_present_known_excluded_absent(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)

        conn = history_db.connect(str(state_dir))
        history_db.record_device_health(conn, "2026-09-24T00:00:00Z", battery_mv=3700)
        conn.close()

        for filename in skypane_backup.INCLUDE_FILES:
            (state_dir / filename).write_text("x")

        gallery = state_dir / "gallery"
        gallery.mkdir()
        (gallery / "0001.png").write_bytes(b"PNG")
        overrides = state_dir / "illustration_overrides"
        overrides.mkdir()
        (overrides / "0001.png").write_bytes(b"PNG")

        # Known-excluded, must never be archived.
        (state_dir / "panel.bin").write_bytes(b"bin")
        (state_dir / "theme_previews").mkdir()
        (state_dir / "theme_previews" / "x.png").write_bytes(b"PNG")
        (state_dir / "caddy-access.log").write_text("log")
        (state_dir / "history.db-wal").write_bytes(b"wal")
        (state_dir / "history.db-shm").write_bytes(b"shm")
        (state_dir / "something.lock").write_text("lock")
        (state_dir / "something.tmp").write_text("tmp")

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        archive_path = archive_dir / _archive_names(archive_dir)[0]
        members = _members(archive_path)

        assert "history.db" in members
        for filename in skypane_backup.INCLUDE_FILES:
            assert filename in members
        assert "gallery/0001.png" in members
        assert "illustration_overrides/0001.png" in members

        for excluded in (
            "panel.bin",
            "theme_previews",
            "theme_previews/x.png",
            "caddy-access.log",
            "history.db-wal",
            "history.db-shm",
            "something.lock",
            "something.tmp",
        ):
            assert excluded not in members

    def test_firmware_directory_archived_no_drift_lock_excluded(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)

        firmware = state_dir / "firmware"
        firmware.mkdir()
        (firmware / "registry.json").write_text("{}")
        (firmware / ("a" * 64 + ".bin")).write_bytes(b"image-bytes")
        (firmware / "device_report.json").write_text("{}")
        (firmware / "registry.lock").write_text("")

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        out = capsys.readouterr().out
        assert "not in include list: firmware" not in out

        archive_path = archive_dir / _archive_names(archive_dir)[0]
        members = _members(archive_path)
        assert "firmware/registry.json" in members
        assert "firmware/%s.bin" % ("a" * 64) in members
        assert "firmware/device_report.json" in members
        assert "firmware/registry.lock" not in members

    def test_unlisted_file_is_drift_known_excluded_is_silent(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        (state_dir / "surprise.json").write_text("{}")
        (state_dir / "panel.bin").write_bytes(b"bin")
        rotated = "caddy-access-2026-09-12T04-16-18.345-size.log.gz"
        (state_dir / rotated).write_bytes(b"gz")

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        out = capsys.readouterr().out
        assert "surprise.json" in out
        assert "skypane_backup: not in include list: surprise.json" in out
        assert "panel.bin" not in out
        assert rotated not in out

        archive_path = archive_dir / _archive_names(archive_dir)[0]
        members = _members(archive_path)
        assert "surprise.json" not in members

    def test_missing_optional_include_files_skipped_without_error(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        archive_path = archive_dir / _archive_names(archive_dir)[0]
        members = _members(archive_path)
        assert members == set()


class TestArchiveNamingAndChecksum:
    def test_name_matches_regex_and_checksum_verifies_no_partials_left(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        (state_dir / "poll_state.json").write_text("{}")

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        names = _archive_names(archive_dir)
        assert len(names) == 1
        name = names[0]
        assert skypane_backup.ARCHIVE_RE.match(name)

        archive_path = archive_dir / name
        sha_path = archive_dir / (name + ".sha256")
        assert sha_path.exists()

        digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        content = sha_path.read_text()
        assert content == "%s  %s\n" % (digest, name)

        for entry in os.listdir(archive_dir):
            assert ".partial-" not in entry

    def test_umask_0027_produces_mode_0640(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)

        old_umask = os.umask(0o027)
        try:
            rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        finally:
            os.umask(old_umask)
        assert rc == 0

        name = _archive_names(archive_dir)[0]
        archive_mode = stat.S_IMODE((archive_dir / name).stat().st_mode)
        sha_mode = stat.S_IMODE((archive_dir / (name + ".sha256")).stat().st_mode)
        assert archive_mode == 0o640
        assert sha_mode == 0o640


class TestRetention:
    def test_keep_14_of_16_prunes_oldest_and_orphan_sha256(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        archive_dir.mkdir()

        base = datetime(2026, 9, 1, tzinfo=timezone.utc)
        existing_names = []
        for i in range(16):
            ts = (base + timedelta(days=i)).strftime("%Y%m%dT%H%M%SZ")
            name = "skypane-state-%s.tar.gz" % ts
            (archive_dir / name).write_bytes(b"fake")
            (archive_dir / (name + ".sha256")).write_text("deadbeef  %s\n" % name)
            existing_names.append(name)

        # An orphan .sha256 with no matching archive at all.
        (archive_dir / "skypane-state-20260801T000000Z.tar.gz.sha256").write_text("orphan\n")

        rc = skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir), "--keep", "14"]
        )
        assert rc == 0

        remaining = _archive_names(archive_dir)
        assert len(remaining) == 14
        # The 3 oldest of the 16 pre-existing archives were pruned (16 + 1
        # new - 14 kept = 3), leaving the newest 13 pre-existing plus the
        # new one.
        assert remaining == sorted(remaining)
        assert set(existing_names[3:]) <= set(remaining)
        for name in existing_names[:3]:
            assert not (archive_dir / name).exists()
            assert not (archive_dir / (name + ".sha256")).exists()
        assert not (archive_dir / "skypane-state-20260801T000000Z.tar.gz.sha256").exists()


def _seed_three_archives(archive_dir):
    archive_dir.mkdir()
    base = datetime(2026, 9, 1, tzinfo=timezone.utc)
    names = []
    for i in range(3):
        ts = (base + timedelta(days=i)).strftime("%Y%m%dT%H%M%SZ")
        name = "skypane-state-%s.tar.gz" % ts
        (archive_dir / name).write_bytes(b"fake")
        (archive_dir / (name + ".sha256")).write_text("deadbeef  %s\n" % name)
        names.append(name)
    return names


def _run_script(state_dir, archive_dir, keep):
    return subprocess.run(
        [
            sys.executable,
            str(_MODULE_PATH),
            "--state-dir",
            str(state_dir),
            "--archive-dir",
            str(archive_dir),
            "--keep",
            keep,
        ],
        capture_output=True,
        text=True,
    )


class TestKeepValidation:
    @pytest.mark.parametrize("value", ["0", "-1", "-5"])
    def test_keep_below_one_is_refused_and_no_archive_is_touched(self, tmp_path, value):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_three_archives(archive_dir)
        before = sorted(p.name for p in archive_dir.iterdir())

        result = _run_script(state_dir, archive_dir, value)

        assert result.returncode == 2
        assert "--keep" in result.stderr
        assert sorted(p.name for p in archive_dir.iterdir()) == before

    def test_keep_1_retains_only_the_newest_archive(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        seeded = _seed_three_archives(archive_dir)

        result = _run_script(state_dir, archive_dir, "1")

        assert result.returncode == 0
        remaining = _archive_names(archive_dir)
        assert len(remaining) == 1
        assert remaining[0] not in seeded


class TestErrorHandling:
    def test_missing_state_dir_returns_nonzero_one_line_no_traceback(self, tmp_path, capsys):
        missing = str(tmp_path / "does-not-exist")
        rc = skypane_backup.main(["--state-dir", missing])
        assert rc != 0
        out = capsys.readouterr().out
        lines = [line for line in out.splitlines() if line.strip()]
        assert len(lines) == 1
        assert missing in lines[0]
        assert "Traceback" not in out


# Runs a backup of the given state that blocks inside the first database
# snapshot: it tells the parent through a pipe that the copy is written, then
# waits on a second pipe whose write end only the parent holds.
_BLOCKED_SNAPSHOT_CHILD = """
import importlib.util
import os
import sys

module_path, state_dir, archive_dir, ready_fd, hold_fd = sys.argv[1:6]
spec = importlib.util.spec_from_file_location("skypane_backup", module_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
real_snapshot_db = module.snapshot_db


def snapshot_then_wait(src_path, dst_path):
    real_snapshot_db(src_path, dst_path)
    os.write(int(ready_fd), b"x")
    os.read(int(hold_fd), 1)


module.snapshot_db = snapshot_then_wait
sys.exit(module.main(["--state-dir", state_dir, "--archive-dir", archive_dir, "--keep", "14"]))
"""


class TestFailureAndCleanupPaths:
    def test_symlink_inside_included_dir_is_never_archived(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        included = state_dir / skypane_backup.INCLUDE_DIRS[0]
        included.mkdir()
        (included / "real.txt").write_text("kept")
        os.symlink("/etc/hostname", included / "escape")
        assert skypane_backup.backup(str(state_dir), str(archive_dir), keep=3) == 0
        (name,) = _archive_names(archive_dir)
        members = _members(archive_dir / name)
        assert "%s/real.txt" % skypane_backup.INCLUDE_DIRS[0] in members
        assert "%s/escape" % skypane_backup.INCLUDE_DIRS[0] not in members

    def test_unreadable_history_db_fails_cleanly_without_partial(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        (state_dir / "history.db").write_bytes(b"this is not a sqlite database" * 100)
        assert skypane_backup.backup(str(state_dir), str(archive_dir), keep=3) == 1
        assert "snapshot failed" in capsys.readouterr().out
        assert os.listdir(archive_dir) == []

    def test_prune_removes_orphan_checksums_and_leftover_partials(self, tmp_path):
        archive_dir = tmp_path / "archives"
        archive_dir.mkdir()
        orphan = "skypane-state-20260101T000000Z.tar.gz.sha256"
        leftover = ".partial-skypane-state-20260102T000000Z.tar.gz"
        (archive_dir / orphan).write_text("x")
        (archive_dir / leftover).write_text("x")
        (archive_dir / "unrelated.txt").write_text("x")
        skypane_backup._prune(str(archive_dir), keep=3)
        assert sorted(os.listdir(archive_dir)) == ["unrelated.txt"]

    def test_a_killed_run_leaves_a_snapshot_directory_the_next_run_removes(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        history_db.connect(str(state_dir)).close()

        ready_r, ready_w = os.pipe()
        hold_r, hold_w = os.pipe()
        child = subprocess.Popen(
            [
                sys.executable, "-c", _BLOCKED_SNAPSHOT_CHILD,
                str(_MODULE_PATH), str(state_dir), str(archive_dir), str(ready_w), str(hold_r),
            ],
            pass_fds=(ready_w, hold_r),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        os.close(ready_w)
        os.close(hold_r)
        try:
            # One byte arrives only once the child sits inside the snapshot
            # with the first database copy written; end of file means it died.
            assert os.read(ready_r, 1) == b"x", child.communicate()[1].decode()
            child.kill()
            child.wait()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stderr.close()
            os.close(ready_r)
            os.close(hold_w)

        (leftover,) = [p for p in archive_dir.iterdir() if p.name.startswith(".tmp-")]
        assert leftover.is_dir()
        assert (leftover / "history.db").is_file()

        assert skypane_backup.main([
            "--state-dir", str(state_dir), "--archive-dir", str(archive_dir), "--keep", "14",
        ]) == 0
        assert len(_archive_names(archive_dir)) == 1
        assert [
            p.name for p in archive_dir.iterdir() if p.name.startswith((".tmp-", ".partial-"))
        ] == []

    def test_prune_sweeps_only_real_snapshot_directories(self, tmp_path):
        archive_dir = tmp_path / "archives"
        archive_dir.mkdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "keep.txt").write_text("x")
        stale = archive_dir / ".tmp-abandoned"
        stale.mkdir()
        (stale / "history.db").write_text("x")
        (stale / "nested").mkdir()
        (stale / "nested" / "fleet.db").write_text("x")
        os.symlink(outside, archive_dir / ".tmp-link")
        (archive_dir / ".tmp-file").write_text("x")
        (archive_dir / "unrelated.txt").write_text("x")
        archive = "skypane-state-20260102T000000Z.tar.gz"
        (archive_dir / archive).write_bytes(b"fake")
        (archive_dir / (archive + ".sha256")).write_text("deadbeef  %s\n" % archive)

        skypane_backup._prune(str(archive_dir), keep=3)

        assert sorted(os.listdir(archive_dir)) == sorted(
            [".tmp-file", ".tmp-link", "unrelated.txt", archive, archive + ".sha256"]
        )
        assert (outside / "keep.txt").read_text() == "x"

    def test_main_reports_unexpected_errors_as_one_line(self, tmp_path, monkeypatch, capsys):
        def boom(*_args):
            raise OSError("disk gone")
        monkeypatch.setattr(skypane_backup, "backup", boom)
        rc = skypane_backup.main([
            "--state-dir", str(tmp_path / "state"),
            "--archive-dir", str(tmp_path / "archives"),
        ])
        assert rc == 1
        assert capsys.readouterr().out.strip() == "skypane_backup: OSError: disk gone"


_SECRET = "ab" * 32
_MAC = "aa:bb:cc:dd:ee:01"


_PENDING_MAC = "aa:bb:cc:dd:ee:02"
_RETIRED_MAC = "aa:bb:cc:dd:ee:03"


def _seed_fleet_db(state_dir):
    conn = fleet_db.connect(str(state_dir))
    owner = fleet_db.add_user(conn, "Owner@Example.org", "admin")
    loc = fleet_db.add_location(
        conn, "Orly east", 48.72, 2.38, "Europe/Paris", owner_user_id=owner
    )
    fleet_db.add_device(
        conn, _MAC, _SECRET, "xiao-ee02-13in3-spectra6", owner, location_id=loc, name="Salon"
    )
    fleet_db.register_pending(conn, _PENDING_MAC, _SECRET, "xiao-ee02-13in3-spectra6", owner)
    retired = fleet_db.register_pending(
        conn, _RETIRED_MAC, _SECRET, "xiao-ee02-13in3-spectra6", owner
    )
    conn.execute("UPDATE pending_devices SET status = 'retired' WHERE id = ?", (retired,))
    fleet_db.audit_append(
        conn, fleet_db.AuditActor(owner, "owner@example.org", None),
        "frame.register", "pending", retired, "ok", {"mac": _RETIRED_MAC}, now=1000,
    )
    fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
    conn.close()


_SCHEMA3_TABLES = ("pending_devices", "audit_log", "locations")


def _table_rows(conn, table):
    return [tuple(r) for r in conn.execute("SELECT * FROM %s ORDER BY 1" % table)]


class TestFleetDbBackup:
    def test_restore_into_empty_directory_matches_seeded_rows(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_fleet_db(state_dir)

        assert skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
        ) == 0
        archive = archive_dir / _archive_names(archive_dir)[0]
        assert "fleet.db" in _members(archive)

        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(restored, filter="data")
        conn = fleet_db.connect_readonly(str(restored))
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert fleet_db.schema_version(conn) == fleet_db.SCHEMA_VERSION
            (device,) = fleet_db.list_devices(conn)
            assert device["mac"] == _MAC
            assert device["owner_email"] == "owner@example.org"
            assert device["hardware_type"] == "xiao-ee02-13in3-spectra6"
            assert device["location_name"] == "Orly east"
            assert fleet_db.meta_get(conn, fleet_db.META_MIGRATED) == "1"
        finally:
            conn.close()

    def test_restore_carries_pending_audit_and_location_owner(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_fleet_db(state_dir)
        assert skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
        ) == 0
        archive = archive_dir / _archive_names(archive_dir)[0]
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(restored, filter="data")

        source = fleet_db.connect_readonly(str(state_dir))
        copy = fleet_db.connect_readonly(str(restored))
        try:
            assert fleet_db.schema_version(copy) == fleet_db.SCHEMA_VERSION
            for table in _SCHEMA3_TABLES:
                assert _table_rows(copy, table) == _table_rows(source, table)
            assert len(_table_rows(copy, "pending_devices")) == 2
            assert len(_table_rows(copy, "audit_log")) == 1
            assert copy.execute(
                "SELECT owner_user_id FROM locations"
            ).fetchone()[0] is not None
            assert [s for s in fleet_db.dump_logical(copy) if s.startswith("CREATE TRIGGER")] == [
                s for s in fleet_db.dump_logical(source) if s.startswith("CREATE TRIGGER")
            ]
            triggers = {
                r[0] for r in copy.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
            }
            assert {"audit_log_no_update", "audit_log_no_delete"} <= triggers
        finally:
            source.close()
            copy.close()

    def test_pairing_directory_is_excluded_without_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_fleet_db(state_dir)
        pairing = state_dir / "pairing" / "p_0123abcd" / "img"
        pairing.mkdir(parents=True)
        (state_dir / "pairing" / "p_0123abcd" / "panel.bin").write_bytes(b"pixels")
        (pairing / ("c" * 64 + ".bin")).write_bytes(b"pixels")

        assert skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
        ) == 0
        assert "not in include list" not in capsys.readouterr().out
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert not any(m == "pairing" or m.startswith("pairing/") for m in members)

    def test_wal_shm_and_status_file_never_archived_nor_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_fleet_db(state_dir)
        (state_dir / "fleet.db-wal").write_bytes(b"wal")
        (state_dir / "fleet.db-shm").write_bytes(b"shm")
        (state_dir / "fleet_status.json").write_text("{}")

        assert skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
        ) == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        for excluded in ("fleet.db-wal", "fleet.db-shm", "fleet_status.json"):
            assert excluded not in members
        assert "not in include list" not in capsys.readouterr().out

    def test_corrupt_fleet_db_fails_loudly_without_partial(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        (state_dir / "fleet.db").write_bytes(b"this is not a sqlite database" * 100)

        assert skypane_backup.backup(str(state_dir), str(archive_dir), keep=3) == 1
        out = capsys.readouterr().out
        assert "snapshot failed" in out
        assert "fleet.db" in out
        assert os.listdir(archive_dir) == []

    def test_concurrent_fleet_writer_still_yields_consistent_snapshot(self, tmp_path):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        _seed_fleet_db(state_dir)

        stop = threading.Event()
        written = []

        def writer():
            conn = fleet_db.connect(str(state_dir))
            n = 0
            while not stop.is_set():
                fleet_db.add_user(conn, "u%d@example.org" % n, "user")
                written.append(n)
                n += 1
                time.sleep(0.001)
            conn.close()

        thread = threading.Thread(target=writer)
        thread.start()
        time.sleep(0.02)
        try:
            rc = skypane_backup.main(
                ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
            )
        finally:
            stop.set()
            thread.join()
        assert written
        assert rc == 0
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive_dir / _archive_names(archive_dir)[0], "r:gz") as tar:
            tar.extractall(restored, filter="data")
        conn = fleet_db.connect_readonly(str(restored))
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            conn.close()

    def test_state_without_fleet_db_backs_up_silently(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        (state_dir / "poll_state.json").write_text("{}")

        assert skypane_backup.main(
            ["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)]
        ) == 0
        assert "fleet" not in capsys.readouterr().out
        assert "fleet.db" not in _members(archive_dir / _archive_names(archive_dir)[0])


_DEV = "d_1a2b3c4d"
_DEV2 = "d_deadbeef"


def _seed_device(state_dir, dev_id=_DEV, with_history=True):
    ddir = Path(state_dir) / "devices" / dev_id
    (ddir / "gallery").mkdir(parents=True)
    (ddir / "img").mkdir()
    for name in ("device_config.json", "poll_state.json", "battery_state.json"):
        (ddir / name).write_text('{"id": "%s"}' % dev_id)
    (ddir / "gallery" / "x.png").write_bytes(b"png")
    (ddir / "panel.bin").write_bytes(b"panel")
    (ddir / "img" / "h.bin").write_bytes(b"img")
    (ddir / "poll.lock").write_text("")
    if with_history:
        conn = history_db.connect(str(ddir))
        history_db.record_device_health(conn, "2026-09-24T00:00:00Z", battery_mv=3700)
        conn.close()
    return ddir


def _run_backup(tmp_path):
    state_dir = tmp_path / "state"
    archive_dir = tmp_path / "archives"
    rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
    return rc, archive_dir


class TestDeviceDirectories:
    def test_devices_include_list_and_exclusions(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        for name in ("calendar_rules.json", "calendar_url.secret", "colour_rules.json"):
            (ddir / name).write_text("x")
        (ddir / "history.db-wal").write_bytes(b"wal")
        (ddir / "history.db-shm").write_bytes(b"shm")
        (ddir / "state.tmp").write_text("t")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        base = "devices/" + _DEV + "/"
        for kept in (
            "device_config.json", "poll_state.json", "battery_state.json", "history.db",
            "gallery/x.png", "calendar_rules.json", "calendar_url.secret",
            "colour_rules.json",
        ):
            assert base + kept in members
        for dropped in ("panel.bin", "img", "img/h.bin", "poll.lock", "history.db-wal", "history.db-shm", "state.tmp"):
            assert base + dropped not in members
        assert "not in include list" not in capsys.readouterr().out

    def test_bad_directory_name_is_drift_not_archived(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        _seed_device(state_dir)
        bad = state_dir / "devices" / "D_5E6F7A8B"
        bad.mkdir()
        (bad / "device_config.json").write_text("{}")
        (state_dir / "devices" / "stray.txt").write_text("x")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert not any("D_5E6F7A8B" in m or "stray.txt" in m for m in members)
        out = capsys.readouterr().out
        assert "not in include list: devices/D_5E6F7A8B" in out

    def test_unexpected_file_in_device_directory_is_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        (ddir / "surprise.dat").write_text("x")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        out = capsys.readouterr().out
        assert "not in include list: devices/%s/surprise.dat" % _DEV in out
        assert out.count("not in include list") == 1
        assert "devices/%s/surprise.dat" % _DEV not in _members(archive_dir / _archive_names(archive_dir)[0])

    def test_symlinks_never_archived(self, tmp_path):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "device_config.json").write_text("secret")
        (state_dir / "devices" / _DEV2).symlink_to(outside, target_is_directory=True)
        (ddir / "colour_rules.json").symlink_to(outside / "device_config.json")
        (ddir / "gallery" / "link.png").symlink_to(outside / "device_config.json")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert not any(_DEV2 in m for m in members)
        assert "devices/%s/colour_rules.json" % _DEV not in members
        assert "devices/%s/gallery/link.png" % _DEV not in members
        assert "devices/%s/gallery/x.png" % _DEV in members

    def test_two_devices_restore_round_trip(self, tmp_path):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        _seed_device(state_dir, _DEV)
        d2 = _seed_device(state_dir, _DEV2, with_history=False)
        conn = history_db.connect(str(d2))
        for i in range(3):
            history_db.record_device_health(conn, "2026-09-24T00:00:%02dZ" % i, battery_mv=3600 + i)
        conn.close()

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive_dir / _archive_names(archive_dir)[0], "r:gz") as tar:
            tar.extractall(restored, filter="data")
        for dev_id, rows in ((_DEV, 1), (_DEV2, 3)):
            rdir = restored / "devices" / dev_id
            assert (rdir / "device_config.json").read_text() == '{"id": "%s"}' % dev_id
            rconn = history_db.connect(str(rdir))
            assert rconn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert rconn.execute("SELECT COUNT(*) FROM device_health").fetchone()[0] == rows
            rconn.close()

    def test_concurrent_device_writer_yields_consistent_snapshot(self, tmp_path):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)

        stop = threading.Event()
        written = []

        def writer():
            conn = history_db.connect(str(ddir))
            n = 0
            while not stop.is_set():
                conn.execute(
                    "INSERT INTO device_health (ts, battery_mv) VALUES (?, ?)",
                    ("2026-09-24T01:00:%02d.%06dZ" % (n % 60, n), 3700),
                )
                conn.commit()
                written.append(n)
                n += 1
                time.sleep(0.001)
            conn.close()

        thread = threading.Thread(target=writer)
        thread.start()
        time.sleep(0.02)
        try:
            rc, archive_dir = _run_backup(tmp_path)
        finally:
            stop.set()
            thread.join()
        assert written
        assert rc == 0
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive_dir / _archive_names(archive_dir)[0], "r:gz") as tar:
            tar.extractall(restored, filter="data")
        rconn = history_db.connect(str(restored / "devices" / _DEV))
        assert rconn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        rconn.close()

    def test_corrupt_device_history_fails_loudly_without_partial(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir, with_history=False)
        (ddir / "history.db").write_bytes(b"this is not a sqlite database" * 100)

        assert skypane_backup.backup(str(state_dir), str(tmp_path / "archives"), keep=3) == 1
        out = capsys.readouterr().out
        assert "snapshot failed" in out
        assert "history.db" in out
        assert os.listdir(tmp_path / "archives") == []


class TestAirlineFiles:
    """The owner-curated airline files are in the archive; the pure cache is
    a known exclusion, so a state file is never silently outside both lists."""

    def test_every_airline_state_file_is_classified(self):
        from fnmatch import fnmatch
        from server.plane import (
            airline_default_types, airline_suggest, manual_resolutions,
            name_overrides, shared_route_cache)

        archived = {
            manual_resolutions.MANUAL_RESOLUTIONS_FILENAME,
            name_overrides.NAME_OVERRIDES_FILENAME,
            airline_default_types.DEFAULT_TYPES_FILENAME,
        }
        for name in archived:
            assert name in skypane_backup.INCLUDE_FILES
            # The registries live at the fleet root only: a copy in a frame
            # directory is reported as drift, not archived.
            assert name not in skypane_backup.DEVICE_INCLUDE_FILES
        # The merge marker and the suggestion cache live in the state root only.
        assert "airline_registry_migration.json" in skypane_backup.INCLUDE_FILES
        assert "airline_registry_migration.json" not in skypane_backup.DEVICE_INCLUDE_FILES
        assert airline_suggest.CACHE_FILENAME in skypane_backup.INCLUDE_FILES
        assert airline_suggest.CACHE_FILENAME not in skypane_backup.DEVICE_INCLUDE_FILES
        cache = shared_route_cache.SHARED_CACHE_FILENAME
        assert any(fnmatch(cache, pat) for pat in skypane_backup.KNOWN_EXCLUDED)
        assert cache not in skypane_backup.INCLUDE_FILES

    def test_airline_files_reach_the_archive_without_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        _seed_device(state_dir)
        for name in (
            "airline_name_overrides.json", "airline_default_types.json",
            "airline_suggestions.json", "airline_registry_migration.json",
            "airline_default_types_migration.json", "airline_default_types_cleared.json",
            "airline_default_types_set_migration.json", "airline_default_types_set.json",
            "manual_resolutions.json", "adsbdb_shared_cache.json",
            "adsbdb_shared_cache.json.lock",
        ):
            (state_dir / name).write_text("{}")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        base = "devices/" + _DEV + "/"
        for kept in ("manual_resolutions.json", "airline_name_overrides.json", "airline_default_types.json",
                     "airline_suggestions.json", "airline_registry_migration.json",
                     "airline_default_types_migration.json", "airline_default_types_cleared.json",
                     "airline_default_types_set_migration.json", "airline_default_types_set.json"):
            assert kept in members
        assert not [m for m in members if m.startswith(base) and m.endswith(
            ("manual_resolutions.json", "airline_name_overrides.json", "airline_default_types.json"))]
        assert "adsbdb_shared_cache.json" not in members
        assert "not in include list" not in capsys.readouterr().out


class TestTransientStateFiles:
    """Short-lived or regenerable state is classified as excluded, so it is
    neither archived nor reported as drift, at the root and per device."""

    NAMES = ("request_ledger.json", "check_interval_experiment.json", "frame_previews")

    def _seed(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "request_ledger.json").write_text("{}")
        (directory / "check_interval_experiment.json").write_text("{}")
        (directory / "frame_previews").mkdir()
        (directory / "frame_previews" / "p.png").write_bytes(b"PNG")

    def test_not_archived_and_not_drift_at_the_root(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        self._seed(state_dir)

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        out = capsys.readouterr().out
        for name in self.NAMES:
            assert name not in out
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert not any(m.split("/")[0] in self.NAMES for m in members)

    def test_not_archived_and_not_drift_per_device(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        archive_dir = tmp_path / "archives"
        _seed_minimal_state(state_dir)
        device_dir = state_dir / "devices" / "d_0000000a"
        device_dir.mkdir(parents=True)
        (device_dir / "device_config.json").write_text("{}")
        self._seed(device_dir)

        rc = skypane_backup.main(["--state-dir", str(state_dir), "--archive-dir", str(archive_dir)])
        assert rc == 0

        out = capsys.readouterr().out
        for name in self.NAMES:
            assert name not in out
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert "devices/d_0000000a/device_config.json" in members
        assert not any(m.rsplit("/", 1)[-1] in self.NAMES or "frame_previews" in m for m in members)


class TestHistoryArchiveBackup:
    ARCHIVE = "history-archive"
    FINAL = "d_1a2b3c4d-20261129T123005Z-remove-0a1b2c3d.sqlite.gz"

    def _seed(self, state_dir):
        directory = state_dir / self.ARCHIVE
        directory.mkdir()
        (directory / self.FINAL).write_bytes(b"\x1f\x8b gzip bytes " * 50)
        (directory / (self.FINAL + ".tmp")).write_bytes(b"half written")
        (directory / "d_1a2b3c4d-20261129T123005Z-remove-ffffffff.sqlite.tmp").write_bytes(b"plain")
        return directory

    def test_archives_reach_the_backup_without_drift_and_partials_do_not(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        self._seed(state_dir)

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert "%s/%s" % (self.ARCHIVE, self.FINAL) in members
        assert not [m for m in members if m.endswith(".tmp")]
        assert "not in include list" not in capsys.readouterr().out

    def test_restore_gives_back_the_archive_byte_identical(self, tmp_path):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        directory = self._seed(state_dir)

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive_dir / _archive_names(archive_dir)[0], "r:gz") as tar:
            tar.extractall(restored, filter="data")
        assert (restored / self.ARCHIVE / self.FINAL).read_bytes() == (directory / self.FINAL).read_bytes()

    def test_a_symlink_inside_the_archive_directory_is_never_archived(self, tmp_path):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        directory = self._seed(state_dir)
        outside = tmp_path / "outside.sqlite.gz"
        outside.write_bytes(b"secret")
        os.symlink(outside, directory / "link.sqlite.gz")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert "%s/link.sqlite.gz" % self.ARCHIVE not in members


class TestArtworkMergeBackup:
    def test_fleet_artwork_directories_and_marker_reach_the_archive_without_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        _seed_device(state_dir)
        (state_dir / "illustration_overrides").mkdir()
        (state_dir / "illustration_overrides" / "ocn.png").write_bytes(b"o")
        (state_dir / "illustration_conflicts" / "live").mkdir(parents=True)
        (state_dir / "illustration_conflicts" / "live" / "ocn.png").write_bytes(b"c")
        (state_dir / "illustration_migration.json").write_text("{}")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        for kept in ("illustration_overrides/ocn.png", "illustration_conflicts/live/ocn.png",
                     "illustration_migration.json"):
            assert kept in members, kept
        assert "not in include list" not in capsys.readouterr().out

    def test_a_per_frame_copy_is_reported_as_drift_and_not_archived(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        (ddir / "illustration_overrides").mkdir()
        (ddir / "illustration_overrides" / "ocn.png").write_bytes(b"d")
        (ddir / "manual_resolutions.json").write_text("{}")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        assert not [m for m in members if m.endswith(("ocn.png", "manual_resolutions.json"))]
        out = capsys.readouterr().out
        assert "not in include list: devices/%s/illustration_overrides" % _DEV in out
        assert "not in include list: devices/%s/manual_resolutions.json" % _DEV in out


class TestQuarantineBackup:
    def test_quarantined_identity_files_reach_the_archive_without_drift(self, tmp_path, capsys):
        from server import retire_legacy_state

        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        quarantine = state_dir / retire_legacy_state.QUARANTINE_DIRNAME / "2030-01-02"
        quarantine.mkdir(parents=True)
        for name in retire_legacy_state.LEGACY_FILES:
            (quarantine / name).write_text("{}")

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        for name in retire_legacy_state.LEGACY_FILES:
            assert "%s/2030-01-02/%s" % (retire_legacy_state.QUARANTINE_DIRNAME, name) in members
        assert "not in include list" not in capsys.readouterr().out

    def test_quarantined_per_frame_copies_reach_the_archive_without_drift(self, tmp_path, capsys):
        from server import retire_legacy_state

        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        (state_dir / "airline_registry_migration.json").write_text("{}")
        (state_dir / "illustration_migration.json").write_text("{}")
        (ddir / "manual_resolutions.json").write_text("{}")
        (ddir / "illustration_overrides").mkdir()
        (ddir / "illustration_overrides" / "ocn.png").write_bytes(b"d")
        code, _lines = retire_legacy_state.run(str(state_dir), True, today="2030-01-02")
        assert code == 0

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        base = "retired-legacy/2030-01-02/devices/%s/" % _DEV
        assert base + "manual_resolutions.json" in members
        assert base + "illustration_overrides/ocn.png" in members
        assert "not in include list" not in capsys.readouterr().out


def _seed_via_production_writers(state_dir):
    """Fill one frame directory only through the code that writes it in
    production, with placeholder data."""
    from server import device_config, state_store

    state_dir = str(state_dir)
    os.makedirs(state_dir, exist_ok=True)
    state_store.save_poll_state(state_dir, {"placeholder": 1})
    device_config.save_device_config(state_dir, led_enabled=False)
    conn = history_db.connect(state_dir)
    history_db.record_device_health(conn, "2026-09-24T00:00:00Z", battery_mv=3700)
    conn.close()


class TestDriftGuard:
    def test_state_written_by_production_code_leaves_no_unclassified_file(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_via_production_writers(state_dir)
        _seed_fleet_db(state_dir)
        _seed_via_production_writers(state_dir / "devices" / _DEV)

        rc, archive_dir = _run_backup(tmp_path)

        assert rc == 0
        assert "not in include list" not in capsys.readouterr().out
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        for expected in (
            "fleet.db", "history.db", "poll_state.json", "device_config.json",
            "devices/%s/history.db" % _DEV, "devices/%s/poll_state.json" % _DEV,
            "devices/%s/device_config.json" % _DEV,
        ):
            assert expected in members

    def test_a_stray_file_is_reported_as_drift(self, tmp_path, capsys):
        state_dir = tmp_path / "state"
        _seed_via_production_writers(state_dir)
        (state_dir / "unclassified_state.json").write_text("{}")

        rc, _archive_dir = _run_backup(tmp_path)

        assert rc == 0
        assert "not in include list: unclassified_state.json" in capsys.readouterr().out

    def test_every_persistent_filename_constant_is_backed_up_or_excluded(self):
        """Every state file name a top-level server module declares (a
        `*_FILENAME`, `*FILE_NAME` or `*_NAME` constant naming a .json, .db,
        .secret or .bin file) is archived or a known exclusion, so a new
        per-frame file cannot silently miss the backup."""
        import importlib
        import re

        # Kept under the pairing directory, which is excluded as a whole.
        under_excluded_dir = {"fast_window.json"}
        found = []
        for path in sorted((_REPO_ROOT / "server").glob("*.py")):
            if path.stem.startswith("test_") or path.stem == "conftest":
                continue
            module = importlib.import_module("server." + path.stem)
            for attr, value in vars(module).items():
                if (re.search(r"(FILENAME|FILE_NAME|_NAME)$", attr) and isinstance(value, str)
                        and re.fullmatch(r"[\w.-]+\.(json|db|secret|bin)", value)):
                    found.append((module.__name__, attr, value))
        assert ("server.wizard_state", "WIZARD_FILENAME", "wizard.json") in found
        backed_up = (set(skypane_backup.INCLUDE_FILES) | set(skypane_backup.DEVICE_INCLUDE_FILES)
                     | set(skypane_backup.SNAPSHOT_DBS))
        unclassified = sorted(
            "%s.%s = %r" % item
            for item in found
            if item[2] not in backed_up and item[2] not in under_excluded_dir
            and not skypane_backup._is_known_excluded(item[2])
        )
        assert unclassified == []

    def test_newer_per_frame_files_are_archived_or_skipped_without_drift(self, tmp_path, capsys):
        from server import fast_checkins, update_result, wifi_setup_request, wifi_setup_result
        from server import wizard_state

        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        ddir = _seed_device(state_dir)
        skipped = (fast_checkins.FILENAME, wifi_setup_request.FILE_NAME,
                   wifi_setup_request.HANDED_NAME, wifi_setup_result.FILE_NAME,
                   update_result.FILE_NAME)
        for name in skipped + (wizard_state.WIZARD_FILENAME,):
            (ddir / name).write_text("{}")

        rc, archive_dir = _run_backup(tmp_path)

        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        base = "devices/" + _DEV + "/"
        assert base + wizard_state.WIZARD_FILENAME in members
        for name in skipped:
            assert base + name not in members
        assert "not in include list" not in capsys.readouterr().out


class TestRestoreThenMigrate:
    """A backup of a pre-migration state, restored into a scratch directory,
    is reported read-only, migrates on connect, and migrates again without
    changing a byte."""

    @staticmethod
    def _tree(root):
        out = {}
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                full = os.path.join(dirpath, name)
                with open(full, "rb") as handle:
                    out[os.path.relpath(full, root)] = hashlib.sha256(handle.read()).hexdigest()
        return out

    def test_old_backup_is_reported_migrated_and_stable(self, tmp_path):
        import sqlite3

        from server import sqlite_migrations

        state_dir = tmp_path / "state"
        _seed_minimal_state(state_dir)
        fleet_path = fleet_db.fleet_db_path(str(state_dir))
        raw = sqlite3.connect(fleet_path, isolation_level=None)
        fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:2])
        raw.execute("INSERT INTO meta (key, value) VALUES ('probe', 'kept')")
        raw.close()
        ddir = _seed_device(state_dir, with_history=False)
        old = sqlite3.connect(str(ddir / "history.db"))
        old.execute(
            "CREATE TABLE runway_events (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, "
            "hex TEXT, callsign TEXT)")
        old.execute("INSERT INTO runway_events (ts, hex) VALUES ('t', 'abc123')")
        old.commit()
        old.close()

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        restored = tmp_path / "restored"
        restored.mkdir()
        with tarfile.open(archive_dir / _archive_names(archive_dir)[0], "r:gz") as tar:
            tar.extractall(restored, filter="data")

        before = self._tree(restored)
        lines, code = sqlite_migrations.report(str(restored))
        assert code == 3
        assert lines[0].startswith("fleet.db pending current=2 target=8 pending=6 step=3:")
        assert lines[1] == "history.db absent"
        assert lines[2].startswith(
            "devices/%s/history.db pending current=0 target=%d pending=%d step=1:"
            % (_DEV, history_db.HISTORY_SCHEMA_VERSION, len(history_db.HISTORY_STEPS)))
        assert self._tree(restored) == before

        fleet_db.connect(str(restored)).close()
        history_db.connect(str(restored / "devices" / _DEV)).close()
        lines, code = sqlite_migrations.report(str(restored))
        assert code == 0
        assert lines[0] == "fleet.db ok current=8 target=8 pending=0"
        assert lines[2] == "devices/%s/history.db ok current=%d target=%d pending=0" % (
            _DEV, history_db.HISTORY_SCHEMA_VERSION, history_db.HISTORY_SCHEMA_VERSION)

        conn = fleet_db.connect_readonly(str(restored))
        assert fleet_db.meta_get(conn, "probe") == "kept"
        conn.close()
        rconn = history_db.connect(str(restored / "devices" / _DEV))
        assert rconn.execute("SELECT hex FROM runway_events").fetchone()[0] == "abc123"
        rconn.close()

        # Reopening once more clears the WAL side files the reads above left.
        fleet_db.connect(str(restored)).close()
        history_db.connect(str(restored / "devices" / _DEV)).close()
        settled = self._tree(restored)
        fleet_db.connect(str(restored)).close()
        history_db._SCHEMA_READY.clear()
        history_db.connect(str(restored / "devices" / _DEV)).close()
        assert self._tree(restored) == settled

    def test_schema_4_backup_with_sessions_migrates_to_current_and_is_stable(self, tmp_path):
        import sqlite3

        from server import sqlite_migrations

        source = tmp_path / "state"
        source.mkdir()
        raw = sqlite3.connect(fleet_db.fleet_db_path(str(source)), isolation_level=None)
        fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:4])
        raw.execute("PRAGMA foreign_keys=ON")
        raw.execute("INSERT INTO users (email, role, created_at) "
                    "VALUES ('a@example.org', 'user', 't')")
        kept = [("h%d" % i, 1, "user", 100 + i, 200 + i, 900000 + i) for i in range(3)]
        raw.executemany("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?)", kept)
        raw.execute("INSERT INTO sessions VALUES ('old', NULL, 'legacy-admin', 1, 1, 2)")
        raw.close()

        restored = tmp_path / "restored"
        restored.mkdir()
        skypane_backup.snapshot_db(
            fleet_db.fleet_db_path(str(source)), fleet_db.fleet_db_path(str(restored)))

        before = self._tree(restored)
        lines, code = sqlite_migrations.report(str(restored))
        assert code == 3
        assert lines[0] == (
            "fleet.db pending current=4 target=8 pending=4 "
            "step=5:sessions-user-principal-only:"
            "rebuilds-table:sessions,removes-legacy-admin-rows:1 "
            "step=6:claim-token-and-names:adds-columns:pending_devices.claim_sha256,"
            "users.first_name,users.last_name"
            " step=7:audit-redaction-of-deleted-users:replaces-trigger:audit_log_no_update"
            " step=8:feedback-and-prompts:creates-tables:feedback,feedback_prompts,indexes:2")
        assert self._tree(restored) == before

        fleet_db.connect(str(restored)).close()
        lines, code = sqlite_migrations.report(str(restored))
        assert code == 0
        assert lines[0] == "fleet.db ok current=8 target=8 pending=0"
        check = sqlite3.connect(fleet_db.fleet_db_path(str(restored)))
        try:
            rows = check.execute("SELECT * FROM sessions ORDER BY id_hash").fetchall()
        finally:
            check.close()
        assert rows == kept

        fleet_db.connect(str(restored)).close()
        settled = self._tree(restored)
        fleet_db.connect(str(restored)).close()
        assert self._tree(restored) == settled


class TestAFrameDirectory:
    def test_the_frames_own_files_are_archived(self, tmp_path):
        import skypane_live_state

        state_dir = tmp_path / "state"
        seeded = skypane_live_state.seed_live_like_state(str(state_dir))
        os.mkdir(os.path.join(seeded.frame_dir, "gallery"))
        with open(os.path.join(seeded.frame_dir, "gallery", "x.png"), "wb") as fh:
            fh.write(b"png")
        conn = history_db.connect(seeded.frame_dir)
        history_db.record_device_health(conn, "2026-09-24T00:00:00Z", battery_mv=3700)
        conn.close()

        rc, archive_dir = _run_backup(tmp_path)
        assert rc == 0
        members = _members(archive_dir / _archive_names(archive_dir)[0])
        base = "devices/" + seeded.device_id + "/"
        for kept in ("device_config.json", "poll_state.json", "battery_state.json",
                     "history.db", "gallery/x.png"):
            assert base + kept in members
