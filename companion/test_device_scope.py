# SPDX-License-Identifier: AGPL-3.0-only
"""companion/device_scope.py: device lookup, per-device poll locks, request
scope helpers, poll capability and offline status. Real fleet.db and state
directories seeded through the shared two-device fixture.
"""
import json
import os
import sqlite3
import subprocess
import sys
import threading

import pytest

from skypane_test_support import REPO_ROOT, child_env
from skypane_two_device_fleet import seed_two_device_fleet, sim_hardware_env

from companion import access, device_scope, routes
from server import (
    device_dirs, fleet_db, frame_calibration, frame_window, hardware, history_db,
    poll_cycle)


@pytest.fixture
def fleet(tmp_path):
    state_dir = str(tmp_path / "state")
    os.makedirs(state_dir)
    with sim_hardware_env():
        seeded = seed_two_device_fleet(state_dir, with_landscape=True)
    return state_dir, seeded


@pytest.fixture(autouse=True)
def _reset_scope():
    device_scope.set_request_scope(None, ())
    yield
    device_scope.set_request_scope(None, ())


def _set_state_path(state_dir, device_id, state_path):
    conn = fleet_db.connect(state_dir)
    try:
        conn.execute("UPDATE devices SET state_path = ? WHERE id = ?", (state_path, device_id))
    finally:
        conn.close()


class TestLookup:
    def test_find_known_device(self, fleet):
        state_dir, seeded = fleet
        device = device_scope.find_device(state_dir, seeded.dev_a.id)
        assert device is not None
        assert device.id == seeded.dev_a.id
        assert device.state_path == "devices/" + seeded.dev_a.id
        assert device.state_dir == seeded.dev_a.state_dir

    def test_unknown_and_malformed_ids_return_none(self, fleet):
        state_dir, _ = fleet
        assert device_scope.find_device(state_dir, "d_00000000") is None
        for bad in ("", "d_1a2b3c4", "D_1A2B3C4D", "../etc", "d_1a2b3c4d\n", None):
            assert device_scope.find_device(state_dir, bad) is None

    def test_tampered_state_path_returns_none(self, fleet):
        state_dir, seeded = fleet
        _set_state_path(state_dir, seeded.dev_a.id, "../../etc")
        assert device_scope.find_device(state_dir, seeded.dev_a.id) is None
        assert seeded.dev_a.id not in [d.id for d in device_scope.load_devices(state_dir)]

    def test_the_first_frame_is_an_ordinary_frame_with_its_own_directory(self, fleet):
        state_dir, seeded = fleet
        device = device_scope.find_device(state_dir, seeded.live.id)
        assert device is not None
        assert device.state_path == "devices/" + seeded.live.id
        assert device.state_dir == os.path.join(state_dir, "devices", seeded.live.id)
        assert device.state_dir != state_dir

    def test_device_has_no_secret_fields(self):
        for field in device_scope.Device._fields:
            assert field not in ("mac", "token", "secret")

    def test_load_devices_orders_by_name_then_id(self, fleet):
        state_dir, seeded = fleet
        devices = device_scope.load_devices(state_dir)
        assert [(d.name, d.id) for d in devices] == sorted((d.name, d.id) for d in devices)
        assert {d.id for d in devices} == {
            seeded.live.id, seeded.dev_a.id, seeded.dev_b.id, seeded.landscape.id}
        assert device_scope.default_device(state_dir) == devices[0]

    def test_nameless_device_is_named_by_its_id(self, fleet):
        state_dir, seeded = fleet
        conn = fleet_db.connect(state_dir)
        try:
            conn.execute("UPDATE devices SET name = NULL WHERE id = ?", (seeded.dev_a.id,))
        finally:
            conn.close()
        assert device_scope.find_device(state_dir, seeded.dev_a.id).name == seeded.dev_a.id

    def test_absent_fleet_db_yields_no_device(self, tmp_path):
        state_dir = str(tmp_path)
        assert device_scope.load_devices(state_dir) == []
        assert device_scope.default_device(state_dir) is None

    def test_unreadable_fleet_db_yields_no_device(self, tmp_path):
        with open(os.path.join(str(tmp_path), "fleet.db"), "wb") as fh:
            fh.write(b"not a sqlite database" * 20)
        assert device_scope.load_devices(str(tmp_path)) == []
        assert device_scope.default_device(str(tmp_path)) is None


class TestPollLocks:
    def test_same_dir_same_lock_other_dir_other_lock(self, tmp_path):
        a, b = str(tmp_path / "a"), str(tmp_path / "b")
        assert device_scope.poll_lock_for(a) is device_scope.poll_lock_for(a)
        assert device_scope.poll_lock_for(a) is not device_scope.poll_lock_for(b)

    def test_key_is_realpathed(self, tmp_path):
        real = tmp_path / "real"
        real.mkdir()
        link = tmp_path / "link"
        os.symlink(str(real), str(link))
        assert device_scope.poll_lock_for(str(real)) is device_scope.poll_lock_for(str(link))

    def test_holding_one_does_not_block_another(self, tmp_path):
        lock_a = device_scope.poll_lock_for(str(tmp_path / "a"))
        lock_b = device_scope.poll_lock_for(str(tmp_path / "b"))
        assert lock_a.acquire(blocking=False)
        try:
            result = []
            thread = threading.Thread(
                target=lambda: result.append(
                    (lock_a.acquire(blocking=False), lock_b.acquire(blocking=False))))
            thread.start()
            thread.join(5)
            assert result == [(False, True)]
        finally:
            lock_a.release()
            lock_b.release()


def test_the_per_device_poll_lock_does_not_exclude_another_process(tmp_path):
    """The companion's per-device lock is in-process only: while another
    process holds the cross-process poll lock of the same directory, the
    in-process lock is still free to take without blocking."""
    state_dir = str(tmp_path)
    script = (
        "import sys\n"
        "from server import poll_cycle\n"
        "with poll_cycle.poll_cycle_lock(sys.argv[1], 0):\n"
        "    print('held', flush=True)\n"
        "    sys.stdin.readline()\n"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", script, state_dir], env=child_env(), cwd=REPO_ROOT,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "held", child.stderr.read()
        with pytest.raises(poll_cycle.PollBusy):
            with poll_cycle.poll_cycle_lock(state_dir, 0):
                pass
        lock = device_scope.poll_lock_for(state_dir)
        assert lock.acquire(blocking=False)
        lock.release()
    finally:
        child.stdin.write("\n")
        child.stdin.flush()
        child.communicate(timeout=30)
    assert child.returncode == 0


class TestPathHelpers:
    def test_strip_prefix(self):
        assert device_scope.strip_prefix("/devices/d_1a2b3c4d/health") == "/health"
        assert device_scope.strip_prefix("/devices/d_1a2b3c4d") == "/"
        assert device_scope.strip_prefix("/devices/x/health") == "/devices/x/health"
        assert device_scope.strip_prefix("/health") == "/health"

    def test_target_path(self, fleet):
        state_dir, seeded = fleet
        other = device_scope.find_device(state_dir, seeded.dev_b.id)
        live = device_scope.default_device(state_dir)
        assert device_scope.target_path("/health", other) == "/devices/%s/health" % other.id
        assert device_scope.target_path(
            "/devices/d_1a2b3c4d/health", other) == "/devices/%s/health" % other.id
        assert device_scope.target_path(
            "/devices/d_1a2b3c4d/health", live) == "/devices/%s/health" % live.id

    def test_scoped_without_scope_is_identity(self):
        assert device_scope.scoped("/flights") == "/flights"
        assert device_scope.current_prefix() == ""

    def test_scoped_for_the_default_frame_uses_its_fleet_id(self, fleet):
        state_dir, _ = fleet
        frame = device_scope.default_device(state_dir)
        device_scope.set_request_scope(frame, [frame])
        assert device_scope.scoped("/flights") == "/devices/%s/flights" % frame.id

    def test_scoped_with_a_device(self, fleet):
        state_dir, seeded = fleet
        dev = device_scope.find_device(state_dir, seeded.dev_a.id)
        device_scope.set_request_scope(dev, device_scope.load_devices(state_dir))
        prefix = "/devices/" + dev.id
        assert device_scope.current_prefix() == prefix
        assert device_scope.current_device() == dev
        assert len(device_scope.current_devices()) == 4
        assert device_scope.scoped("/flights") == prefix + "/flights"
        assert device_scope.scoped("/flights?x=1#top") == prefix + "/flights?x=1#top"
        assert device_scope.scoped("/quick/led", method="POST") == prefix + "/quick/led"
        assert device_scope.scoped("/quick/led") == "/quick/led"
        for global_path in ("/update", "/login", "/static/style.css", "/ui-lang"):
            assert device_scope.scoped(global_path) == global_path
        assert routes.match("GET", device_scope.scoped("/flights"), "") is not None


class TestDeviceStatus:
    NOW = 1_800_000_000.0

    def _device(self, fleet):
        state_dir, seeded = fleet
        return device_scope.find_device(state_dir, seeded.dev_a.id)

    def _write_battery(self, device, received_at):
        with open(os.path.join(device.state_dir, "battery_state.json"), "w") as fh:
            json.dump({"battery_mv": 3900, "received_at": received_at}, fh)

    def test_default_frame_has_a_status_like_any_other(self, fleet):
        state_dir, _ = fleet
        frame = device_scope.default_device(state_dir)
        self._write_battery(frame, self.NOW - 100)
        assert device_scope.device_status(frame, self.NOW) == "online"

    def test_never_seen(self, fleet):
        assert device_scope.device_status(self._device(fleet), self.NOW) == "never_seen"

    def test_online_and_offline_from_battery_state(self, fleet):
        device = self._device(fleet)
        self._write_battery(device, self.NOW - 100)
        assert device_scope.device_status(device, self.NOW) == "online"
        # Default wake interval is 3600 s, so offline starts past 7200 s.
        self._write_battery(device, self.NOW - 7300)
        assert device_scope.device_status(device, self.NOW) == "offline"

    def test_a_frame_asleep_for_its_quiet_hours_is_not_offline(self, fleet):
        """a frame that checked in just before its quiet hours sleeps until they end: it is
        online all night, and offline only once it misses its wake after them"""
        from datetime import datetime as _dt
        from zoneinfo import ZoneInfo
        device = self._device(fleet)
        with open(os.path.join(device.state_dir, "device_config.json"), "w") as fh:
            json.dump({"wake_interval_s": 300, "quiet_hours_enabled": True,
                       "quiet_hours_start": "23:00", "quiet_hours_end": "06:00",
                       "timezone": "Europe/Paris"}, fh)
        paris = ZoneInfo("Europe/Paris")
        last = _dt(2027, 1, 14, 22, 59, tzinfo=paris).timestamp()
        self._write_battery(device, last)
        night = _dt(2027, 1, 14, 23, 31, tzinfo=paris).timestamp()
        assert device_scope.device_status(device, night) == "online"
        dawn = _dt(2027, 1, 15, 6, 4, tzinfo=paris).timestamp()
        assert device_scope.device_status(device, dawn) == "online"
        late = _dt(2027, 1, 15, 6, 30, tzinfo=paris).timestamp()
        assert device_scope.device_status(device, late) == "offline"

    def test_threshold_follows_the_devices_own_wake_interval(self, fleet):
        device = self._device(fleet)
        with open(os.path.join(device.state_dir, "device_config.json"), "w") as fh:
            json.dump({"wake_interval_s": 60}, fh)
        self._write_battery(device, self.NOW - 300)
        assert device_scope.device_status(device, self.NOW) == "offline"
        self._write_battery(device, self.NOW - 100)
        assert device_scope.device_status(device, self.NOW) == "online"

    def test_history_db_check_in_is_preferred(self, fleet):
        device = self._device(fleet)
        self._write_battery(device, self.NOW - 100000)
        with history_db.open_db(device.state_dir) as conn:
            history_db.record_device_health(
                conn, "2027-01-15T08:00:00+00:00", battery_mv=3900)
        from datetime import datetime, timezone
        newest = datetime(2027, 1, 15, 8, 0, tzinfo=timezone.utc).timestamp()
        assert device_scope.device_status(device, newest + 60) == "online"
        assert device_scope.device_status(device, newest + 8000) == "offline"

    def test_unreadable_history_db_falls_back(self, fleet):
        device = self._device(fleet)
        with open(os.path.join(device.state_dir, "history.db"), "wb") as fh:
            fh.write(b"garbage" * 100)
        assert device_scope.device_status(device, self.NOW) == "never_seen"


def test_resolve_state_dir_is_the_only_directory_source(fleet):
    state_dir, seeded = fleet
    device = device_scope.find_device(state_dir, seeded.dev_b.id)
    assert device.state_dir == device_dirs.resolve_state_dir(state_dir, device.state_path)


def test_profile_for_reads_the_row_hardware_type_and_falls_back(fleet):
    state_dir, _seeded = fleet
    with sim_hardware_env():
        devices = device_scope.load_devices(state_dir)
        for device in devices:
            assert device_scope.profile_for(device).key == device.hardware_type
    # Gated off (simulation disabled): non-legacy rows read as legacy.
    for device in devices:
        assert device_scope.profile_for(device).key in (
            device.hardware_type, hardware.LEGACY_KEY)
    assert device_scope.profile_for(None).key == hardware.LEGACY_KEY


def _write_window(state_dir, mac, margins=None, raw=None):
    conn = fleet_db.connect(state_dir)
    try:
        if raw is not None:
            fleet_db.meta_set(conn, frame_calibration.WINDOW_META_PREFIX + mac, raw)
        else:
            frame_calibration.save_margins(
                conn, fleet_db.AuditActor(None, "test", "127.0.0.1"), mac,
                frame_window.Margins(*margins))
    finally:
        conn.close()


class TestMargins:
    MARGINS = (40, 20, 44, 6)

    def test_a_calibrated_frame_carries_four_integers_and_no_mac(self, fleet):
        state_dir, seeded = fleet
        _write_window(state_dir, seeded.landscape.mac, self.MARGINS)
        with sim_hardware_env():
            device = device_scope.find_device(state_dir, seeded.landscape.id)
            listed = {d.id: d for d in device_scope.load_devices(state_dir)}
        assert device.margins == self.MARGINS
        assert listed[seeded.landscape.id].margins == self.MARGINS
        assert listed[seeded.dev_a.id].margins is None
        assert device_scope.Device._fields == (
            "id", "name", "hardware_type", "state_path", "state_dir", "owner_user_id",
            "margins", "frame_profile")
        for frame in listed.values():
            for value in frame:
                assert value != seeded.landscape.mac
                assert not isinstance(value, str) or seeded.landscape.mac not in value

    def test_every_loader_carries_the_margins(self, fleet):
        state_dir, seeded = fleet
        _write_window(state_dir, seeded.landscape.mac, self.MARGINS)
        owner = device_scope.find_device(state_dir, seeded.landscape.id).owner_user_id
        principal = access.Principal("user", owner, "owner@example.com", access.USER)
        with sim_hardware_env():
            visible = device_scope.load_devices_for(state_dir, principal)
            personal = device_scope.personal_frames_for(state_dir, principal)
        for frames in (visible, personal):
            assert [d.margins for d in frames if d.id == seeded.landscape.id] == [self.MARGINS]
            assert all(d.margins is None for d in frames if d.id != seeded.landscape.id)

    def test_profile_for_resolves_the_frames_window(self, fleet):
        state_dir, seeded = fleet
        _write_window(state_dir, seeded.landscape.mac, self.MARGINS)
        with sim_hardware_env():
            device = device_scope.find_device(state_dir, seeded.landscape.id)
            profile = device_scope.profile_for(device)
            plain = device_scope.profile_for(
                device_scope.find_device(state_dir, seeded.dev_a.id))
        registry = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
        window = profile.visible_window
        assert (window.x, window.y, window.width, window.height) == (40, 20, 716, 454)
        assert profile.key == registry.key and registry.visible_window is None
        assert plain is hardware.REGISTRY[hardware.SIM_CLONE_KEY]

    def test_a_garbled_value_reads_as_no_margins_and_the_type_profile(self, fleet):
        state_dir, seeded = fleet
        for raw in ("garbage", "{}", '{"left":-1,"top":0,"right":0,"bottom":0}',
                    '{"left":9999,"top":0,"right":0,"bottom":0}', "[1,2,3,4]"):
            _write_window(state_dir, seeded.landscape.mac, raw=raw)
            with sim_hardware_env():
                device = device_scope.find_device(state_dir, seeded.landscape.id)
                profile = device_scope.profile_for(device)
            assert device.margins is None, raw
            assert profile is hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]

    def test_margins_a_type_cannot_take_leave_its_profile_alone(self, fleet):
        state_dir, seeded = fleet
        with sim_hardware_env():
            device = device_scope.find_device(state_dir, seeded.dev_a.id)
            stray = device._replace(margins=frame_window.Margins(1, 2, 3, 4))
            assert device_scope.profile_for(stray) is device_scope.profile_for(device)
        assert device_scope.profile_for(
            device._replace(margins="not margins")) is hardware.REGISTRY[hardware.LEGACY_KEY]

    def test_a_failed_margins_read_keeps_every_frame(self, fleet, monkeypatch):
        state_dir, seeded = fleet
        _write_window(state_dir, seeded.landscape.mac, self.MARGINS)

        def fail(conn, now):
            raise sqlite3.OperationalError("no such table")

        monkeypatch.setattr(frame_calibration, "fleet_windows", fail)
        with sim_hardware_env():
            devices = device_scope.load_devices(state_dir)
        assert {d.id for d in devices} == {
            seeded.live.id, seeded.dev_a.id, seeded.dev_b.id, seeded.landscape.id}
        assert all(d.margins is None for d in devices)


class TestMigratedFrameIsTheDefaultDevice:
    """A fleet whose only frame was moved into devices/<id>/ has its default
    device in that directory, never one reading the state root."""

    def test_admin_default_device_is_the_migrated_frame(self, tmp_path):
        from skypane_live_state import seed_live_like_state
        root = str(tmp_path / "state")
        os.makedirs(root)
        seeded = seed_live_like_state(root)
        devices = device_scope.load_devices_for(root, None)
        assert [d.id for d in devices] == [seeded.device_id]
        assert devices[0].state_dir == seeded.frame_dir
        assert devices[0].state_dir != root

    def test_no_fleet_rows_means_no_device(self, tmp_path):
        assert device_scope.load_devices_for(str(tmp_path), None) == []


def test_profile_for_a_device_without_margins_returns_the_registered_profile(monkeypatch):
    import types
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    sim = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
    assert device_scope.profile_for(types.SimpleNamespace(hardware_type=sim.key)) is sim
