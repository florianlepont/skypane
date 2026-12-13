# SPDX-License-Identifier: AGPL-3.0-only
"""The poll's side of the calibration screen: a registered frame whose record
is active gets the calibration screen on its panel, and its normal screen back
when the record ends. Everything runs through the real fleet cycle and the
real `run_once`; only the aggregator fetch and the request ledger are faked.
"""
import os
import sqlite3
import time

import pytest
import skypane_two_device_fleet as two_fleet

from server import (
    calibration_screen,
    fleet_db,
    frame_calibration,
    hardware,
    history_db,
    poll_cycle,
    state_store,
)
from server.polling import fleet_cycle, zone_fetch

GEOFENCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "runway3.json")
ANSWERED = zone_fetch.ZoneFetch((("adsbfi", []), ("adsblol", [])), ("adsbfi", "adsblol"), ())
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
LANDSCAPE = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
SECOND_LANDSCAPE_INDEX = 4


class _Ledger:
    def zone_last_served(self):
        return {}

    def mark_zone_served(self, key, when):
        return None


class _Fetches:
    """Counts the zone fetches the fleet makes."""

    def __init__(self):
        self.count = 0

    def __call__(self, ledger, lat, lon, radius_nm, **kwargs):
        self.count += 1
        return ANSWERED


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    with two_fleet.sim_hardware_env():
        fleet = two_fleet.seed_two_device_fleet(str(tmp_path), with_landscape=True)
        yield fleet


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


def _only(monkeypatch, *devices):
    """Serve only the given seeded devices."""
    ids = {d.id for d in devices}
    real_load = fleet_cycle.load_fleet
    monkeypatch.setattr(
        fleet_cycle, "load_fleet",
        lambda root_, now=None: [d for d in real_load(root_, now) if d.id in ids])


def _run(root, now, fetches=None):
    fetches = fetches if fetches is not None else _Fetches()
    result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=_Ledger(), runner=poll_cycle.run_once, fetcher=fetches,
        route_transport="transport", environ={hardware.SIM_ENV_VAR: "1"}, clock=lambda: now)
    return result, fetches


def _panel(device):
    with open(os.path.join(device.state_dir, "panel.bin"), "rb") as fh:
        return fh.read()


def _gallery(device):
    path = os.path.join(device.state_dir, "gallery")
    return sorted(os.listdir(path)) if os.path.isdir(path) else []


def _with_conn(root, action):
    conn = fleet_db.connect(root)
    try:
        return action(conn)
    finally:
        conn.close()


def _start(root, device, now):
    assert _with_conn(root, lambda c: frame_calibration.start_calibration(c, device.mac, int(now)))


def _finish(root, device):
    _with_conn(root, lambda c: frame_calibration.finish_calibration(c, device.mac))


def _poll_state(device):
    return state_store.load_poll_state(device.state_dir)


def _second_landscape(root):
    """A second registered landscape frame in the same fleet."""
    conn = fleet_db.connect(root)
    try:
        owner = int(fleet_db.list_devices(conn)[0]["owner_user_id"])
        with two_fleet.sim_hardware_env(), fleet_db.transaction(conn):
            return two_fleet._simulated_device(
                root, conn, owner, SECOND_LANDSCAPE_INDEX, hardware.SIM_LANDSCAPE_KEY, 0x55)
    finally:
        conn.close()


# --- the tracer ----------------------------------------------------------------


def test_a_registered_frame_with_an_active_record_shows_the_calibration_screen(
        seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame)
    now = time.time()
    _start(root, frame, now)
    result, fetches = _run(root, now)
    assert [o.status for o in result.outcomes] == ["held"]
    assert _panel(frame) == calibration_screen.render_panel(LANDSCAPE)
    assert _gallery(frame) == []
    assert fetches.count == 0
    assert _poll_state(frame)[poll_cycle.CALIBRATION_STATE_KEY] is True


def test_a_repeated_cycle_in_the_mode_writes_nothing(seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame)
    now = time.time()
    _start(root, frame, now)
    _run(root, now)
    path = os.path.join(frame.state_dir, "panel.bin")
    os.utime(path, (1_000_000, 1_000_000))
    before = _panel(frame)
    result, _ = _run(root, now + 30)
    assert [o.status for o in result.outcomes] == ["held"]
    assert _panel(frame) == before
    assert os.stat(path).st_mtime == 1_000_000
    assert _gallery(frame) == []


def test_finish_brings_the_normal_screen_back_with_one_repaint(seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame)
    now = time.time()
    _run(root, now)
    normal = _panel(frame)
    gallery_before = _gallery(frame)
    _start(root, frame, now)
    _run(root, now + 30)
    assert _panel(frame) == calibration_screen.render_panel(LANDSCAPE)
    assert _gallery(frame) == gallery_before
    _finish(root, frame)
    result, fetches = _run(root, now + 60)
    assert [o.status for o in result.outcomes] == ["ok"]
    assert fetches.count == 1
    assert _panel(frame) == normal
    assert poll_cycle.CALIBRATION_STATE_KEY not in _poll_state(frame)


def test_a_frame_without_a_record_is_served_as_without_the_mode(seeded, root, monkeypatch):
    first = seeded.landscape
    second = _second_landscape(root)
    _only(monkeypatch, first, second)
    now = time.time()
    _run(root, now)
    untouched = _panel(second)
    _start(root, first, now)
    result, fetches = _run(root, now + 30)
    assert sorted(o.status for o in result.outcomes) == ["held", "ok"]
    assert _panel(first) == calibration_screen.render_panel(LANDSCAPE)
    assert _panel(second) == untouched
    assert poll_cycle.CALIBRATION_STATE_KEY not in _poll_state(second)
    assert fetches.count == 1


def test_fleet_device_carries_the_flag_from_the_batched_read(seeded, root):
    frame = seeded.landscape
    now = time.time()
    _start(root, frame, now)
    devices = {d.id: d for d in fleet_cycle.load_fleet(root, now)}
    assert devices[frame.id].calibrating is True
    assert devices[seeded.dev_a.id].calibrating is False


def test_the_record_does_not_make_run_device_pass_the_flag_to_other_frames(
        seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame, seeded.dev_a)
    seen = {}

    def runner(**kwargs):
        seen[os.path.basename(kwargs["state_dir"])] = kwargs.get("calibration", False)
        return {}

    now = time.time()
    _start(root, frame, now)
    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=_Ledger(), runner=runner, fetcher=_Fetches(),
        route_transport="transport", environ={hardware.SIM_ENV_VAR: "1"}, clock=lambda: now)
    assert seen[os.path.basename(frame.state_dir)] is True
    assert seen[os.path.basename(seeded.dev_a.state_dir)] is False


def test_history_gains_no_runway_event_across_the_mode(seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame)
    now = time.time()
    _run(root, now)

    def events():
        with history_db.open_db(frame.state_dir) as conn:
            return conn.execute("SELECT COUNT(*) FROM runway_events").fetchone()[0]

    baseline = events()
    _start(root, frame, now)
    _run(root, now + 30)
    _run(root, now + 60)
    _finish(root, frame)
    _run(root, now + 90)
    assert events() == baseline


def test_an_unreadable_record_table_never_gives_the_screen(seeded, root, monkeypatch):
    frame = seeded.landscape
    _only(monkeypatch, frame)
    now = time.time()
    _start(root, frame, now)

    def broken(conn, at):
        raise sqlite3.OperationalError("meta unreadable")

    monkeypatch.setattr(frame_calibration, "fleet_windows", broken)
    result, _ = _run(root, now)
    assert [o.status for o in result.outcomes] == ["ok"]
    assert _panel(frame) != calibration_screen.render_panel(LANDSCAPE)
