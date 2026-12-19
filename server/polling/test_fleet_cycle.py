# SPDX-License-Identifier: AGPL-3.0-only
"""Fleet enumeration, activity and hold gating, and zone grouping."""
import dataclasses
import json
import os
import sqlite3
import time

import pytest
import skypane_two_device_fleet as two_fleet

from server import device_dirs, fleet_db, hardware, history_db
from server.polling import fleet_cycle, fleet_zones

NOW = 2_000_000_000.0


@pytest.fixture
def fleet(tmp_path):
    state_dir = str(tmp_path)
    with two_fleet.sim_hardware_env():
        seeded = two_fleet.seed_two_device_fleet(state_dir)
        _forget_old_check_ins(seeded.live.frame_dir)
        yield seeded


def _forget_old_check_ins(frame_dir):
    """The seeded frame has recorded health from long ago; make it look new."""
    with history_db.open_db(frame_dir) as conn:
        conn.execute("DELETE FROM device_health")
        conn.commit()
    _write_battery(frame_dir, time.time())


def _env():
    return {hardware.SIM_ENV_VAR: "1"}


def _set_row(state_dir, device_id, **columns):
    conn = fleet_db.connect(state_dir)
    try:
        for column, value in columns.items():
            conn.execute("UPDATE devices SET %s = ? WHERE id = ?" % column, (value, device_id))
    finally:
        conn.close()


def _write_battery(state_dir, received_at):
    with open(os.path.join(state_dir, "battery_state.json"), "w") as fh:
        json.dump({"received_at": received_at, "battery_mv": 3900}, fh)


def test_no_fleet_db_means_nothing_to_serve(tmp_path):
    assert fleet_cycle.load_fleet(str(tmp_path), NOW) == []


def test_rows_map_to_resolved_directories(fleet, tmp_path):
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    expected = {
        d.id: d.state_dir for d in (fleet.live, fleet.dev_a, fleet.dev_b)}
    assert {d.id: d.state_dir for d in devices} == {
        device_id: os.path.join(str(tmp_path), "devices", device_id)
        for device_id in expected}
    assert {d.id: d.state_dir for d in devices if d.id != fleet.live.id} == {
        d.id: d.state_dir for d in (fleet.dev_a, fleet.dev_b)}
    assert next(d for d in devices if d.id == fleet.live.id).state_dir == fleet.live.frame_dir


def test_bad_state_path_rows_are_skipped_others_unaffected(fleet, tmp_path):
    _set_row(str(tmp_path), fleet.dev_a.id, state_path="devices/../x")
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert sorted(d.id for d in devices if d.id != fleet.live.id) == [fleet.dev_b.id]


def test_symlinked_device_directory_is_skipped(fleet, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    os.rename(fleet.dev_a.state_dir, str(tmp_path / "moved"))
    os.symlink(str(elsewhere), fleet.dev_a.state_dir)
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert sorted(d.id for d in devices if d.id != fleet.live.id) == [fleet.dev_b.id]


def test_missing_device_directory_is_skipped(fleet, tmp_path):
    os.rename(fleet.dev_b.state_dir, str(tmp_path / "gone"))
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert sorted(d.id for d in devices if d.id != fleet.live.id) == [fleet.dev_a.id]


def test_unreadable_fleet_db_means_nothing_to_serve(tmp_path):
    (tmp_path / "fleet.db").write_bytes(b"not a database")
    assert fleet_cycle.load_fleet(str(tmp_path), NOW) == []


def test_unknown_or_unrenderable_hardware_is_skipped(fleet, tmp_path):
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    keep, skipped = fleet_cycle.runnable_devices(devices, NOW, {})
    unsupported = {d for d, reason in skipped if reason == "unsupported_hardware"}
    assert unsupported == {fleet.dev_a.id, fleet.dev_b.id}
    assert fleet.live.id not in unsupported


def test_landscape_hardware_is_skipped_while_simulation_is_off(tmp_path):
    with two_fleet.sim_hardware_env():
        seeded = two_fleet.seed_two_device_fleet(str(tmp_path), with_landscape=True)
        devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
        keep, skipped = fleet_cycle.runnable_devices(devices, NOW, _env())
    assert seeded.landscape.id in {device_id for device_id, _ in skipped}
    assert seeded.landscape.id not in {d.id for d in keep}


def test_fresh_device_without_check_in_is_kept(fleet, tmp_path):
    created = "2033-05-17T00:00:00+00:00"
    _set_row(str(tmp_path), fleet.dev_a.id, created_at=created)
    now = fleet_cycle._created_epoch(created) + 86400
    devices = fleet_cycle.load_fleet(str(tmp_path), now)
    keep, _ = fleet_cycle.runnable_devices(devices, now, _env())
    assert fleet.dev_a.id in {d.id for d in keep}


def test_old_device_without_check_in_is_inactive_whichever_frame_it_is(fleet, tmp_path):
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    later = max(d.created_epoch or 0 for d in devices) + 30 * 86400
    keep, skipped = fleet_cycle.runnable_devices(devices, later, _env())
    assert keep == []
    assert {device_id for device_id, _ in skipped} == {
        fleet.live.id, fleet.dev_a.id, fleet.dev_b.id}
    assert {reason for _, reason in skipped} == {"inactive"}


def test_recent_check_in_keeps_an_old_device(fleet, tmp_path):
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    later = max(d.created_epoch or 0 for d in devices) + 30 * 86400
    _write_battery(fleet.dev_a.state_dir, later - 3600)
    keep, skipped = fleet_cycle.runnable_devices(devices, later, _env())
    assert fleet.dev_a.id in {d.id for d in keep}
    assert fleet.dev_b.id in {device_id for device_id, _ in skipped}


def test_last_check_in_is_tolerant_of_garbage(tmp_path):
    (tmp_path / "battery_state.json").write_text("{not json")
    assert fleet_cycle.last_check_in_epoch(str(tmp_path)) is None
    (tmp_path / "battery_state.json").write_text(json.dumps({"received_at": True}))
    assert fleet_cycle.last_check_in_epoch(str(tmp_path)) is None


def _zone(lat):
    return fleet_zones.Zone(lat, 2.0, 25.0), {"center": {"lat": lat, "lon": 2.0}}


def _devices(count):
    return [fleet_cycle.FleetDevice("d%d" % i, "/x/%d" % i, hardware.LEGACY_KEY, None)
            for i in range(count)]


def test_plan_zones_groups_by_exact_zone_and_separates_held():
    devices = _devices(4)
    zones = {"d0": 48.0, "d1": 48.0, "d2": 49.0, "d3": 48.0}
    holds = {"3": "display_off"}
    plan = fleet_cycle.plan_zones(
        devices, lambda d: _zone(zones[d.id]), hold_of=lambda path: holds.get(path.split("/")[-1]))
    assert sorted(len(g.devices) for g in plan.zones.values()) == [1, 2]
    assert [d.id for d in plan.held] == ["d3"]


def test_zone_of_only_held_devices_produces_no_group():
    devices = _devices(2)
    plan = fleet_cycle.plan_zones(
        devices, lambda d: _zone(48.0), hold_of=lambda path: "quiet_hours")
    assert plan.zones == {}
    assert len(plan.held) == 2


def test_resolver_failure_marks_the_device_unzoned():
    def resolver(device):
        if device.id == "d1":
            raise ValueError("bad")
        return _zone(48.0)

    plan = fleet_cycle.plan_zones(_devices(2), resolver, hold_of=lambda path: None)
    assert [d.id for d in plan.unzoned] == ["d1"]
    assert len(plan.zones) == 1


def test_state_dirs_never_come_from_unvalidated_paths(fleet, tmp_path):
    conn = sqlite3.connect(str(tmp_path / "fleet.db"))
    conn.execute("UPDATE devices SET state_path = ? WHERE id = ?", ("/etc", fleet.dev_a.id))
    conn.commit()
    conn.close()
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert fleet.dev_a.id not in {d.id for d in devices}
    assert device_dirs.valid_state_path("/etc") is False


# --- run_fleet ----------------------------------------------------------------

import threading

from server import poll_cycle, state_store
from server.polling import request_budget, zone_fetch
from server.firmware import registry as firmware_registry
from server.plane import detect

GEOFENCE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "server", "data", "runway3.json")
ZONE_A = fleet_zones.Zone(48.7, 2.4, 20.0)
ZONE_B = fleet_zones.Zone(49.0, 2.5, 20.0)
ANSWERED = zone_fetch.ZoneFetch((("adsbfi", []), ("adsblol", [])), ("adsbfi", "adsblol"), ())
ALL_FAILED = zone_fetch.ZoneFetch((), ("adsbfi", "adsblol"), ("adsbfi", "adsblol"))


def _unstamped(fetched):
    """A zone fetch without the zone key the fleet stamps on it."""
    return dataclasses.replace(fetched, zone_key=None)


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.lock = threading.Lock()

    def time(self):
        return self.now

    def sleep(self, seconds):
        with self.lock:
            self.now += seconds


class FakeLedger:
    def __init__(self, last_served=None):
        self.last_served = dict(last_served or {})
        self.marked = []

    def zone_last_served(self):
        return dict(self.last_served)

    def mark_zone_served(self, key, when):
        self.marked.append(key)
        self.last_served[key] = when


class Recorder:
    """Fake runner and fetcher sharing one call log."""

    def __init__(self, zone_results=None, raises=(), clock=None, step=0.0):
        self.zone_results = zone_results or {}
        self.raises = set(raises)
        self.clock = clock
        self.step = step
        self.fetches = []
        self.runs = []

    def fetcher(self, ledger, lat, lon, radius_nm, **kwargs):
        self.fetches.append(((lat, lon, radius_nm), kwargs))
        outcome = self.zone_results.get((lat, lon, radius_nm), ANSWERED)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def runner(self, **kwargs):
        name = os.path.basename(kwargs["state_dir"])
        self.runs.append((name, kwargs))
        if self.clock is not None:
            self.clock.now += self.step
        if name in self.raises:
            raise RuntimeError("boom " + name)
        path = os.path.join(kwargs["state_dir"], state_store.POLL_STATE_FILENAME)
        with open(path, "w") as fh:
            fh.write("{}")
        os.utime(path, (len(self.runs), len(self.runs)))
        return {}

    def names(self):
        return [name for name, _ in self.runs]


def _fleet(monkeypatch, tmp_path, names):
    """Patch load_fleet to one device directory per name."""
    root = str(tmp_path)
    devices = []
    for name in names:
        directory = tmp_path / name
        directory.mkdir(exist_ok=True)
        devices.append(fleet_cycle.FleetDevice(name, str(directory), hardware.LEGACY_KEY, 1e12))
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    monkeypatch.setattr(poll_cycle, "peek_hold", lambda state_dir, now=None: None)
    return root


def _resolver(mapping):
    def resolve(device):
        zone = mapping.get(device.id, ZONE_A)
        return zone, {"center": {"lat": zone.lat, "lon": zone.lon}}
    return resolve


def _run(root, rec, ledger=None, **kwargs):
    kwargs.setdefault("resolver", _resolver({}))
    return fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=ledger or FakeLedger(),
        runner=rec.runner, fetcher=rec.fetcher, route_transport="transport",
        environ={}, **kwargs)


def test_one_zone_is_fetched_once_and_shared(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    rec = Recorder()
    result = _run(root, rec)
    assert len(rec.fetches) == 1
    assert len(rec.runs) == 2
    assert result.zone_fetches == 1
    assert len({id(kw["zone_fetch"]) for _, kw in rec.runs}) == 1
    assert all(kw["ledger_root"] == root for _, kw in rec.runs)


def test_two_zones_two_fetches(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    rec = Recorder()
    _run(root, rec, resolver=_resolver({"b": ZONE_B}))
    assert len(rec.fetches) == 2


def test_held_device_gets_not_fetched_and_costs_no_request(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    monkeypatch.setattr(
        poll_cycle, "peek_hold",
        lambda state_dir, now=None: "display_off" if state_dir.endswith("b") else None)
    rec = Recorder()
    result = _run(root, rec, resolver=_resolver({"b": ZONE_B}))
    assert len(rec.fetches) == 1
    held_kwargs = dict(rec.runs)["b"]
    assert held_kwargs["zone_fetch"] == zone_fetch.ZoneFetch.not_fetched()
    assert result.count("held") == 1


def test_zones_are_served_never_served_first_then_oldest_served(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b", "c"])
    rec = Recorder()
    zone_c = fleet_zones.Zone(50.0, 2.0, 20.0)
    ledger = FakeLedger({ZONE_B.key: 500.0, zone_c.key: 100.0})
    _run(root, rec, ledger=ledger,
         resolver=_resolver({"a": ZONE_B, "b": zone_c, "c": ZONE_A}))
    assert rec.names()[0] == "c"
    assert [centre for centre, _ in rec.fetches] == [
        (ZONE_A.lat, ZONE_A.lon, ZONE_A.radius_nm),
        (zone_c.lat, zone_c.lon, zone_c.radius_nm),
        (ZONE_B.lat, ZONE_B.lon, ZONE_B.radius_nm)]
    assert sorted(ledger.marked) == sorted([ZONE_A.key, ZONE_B.key, zone_c.key])


def test_unanswered_zone_is_not_marked_served(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    rec = Recorder({(ZONE_B.lat, ZONE_B.lon, ZONE_B.radius_nm): ALL_FAILED})
    ledger = FakeLedger()
    _run(root, rec, ledger=ledger, resolver=_resolver({"a": ZONE_B}))
    assert ledger.marked == [ZONE_A.key]
    received = dict(rec.runs)["a"]["zone_fetch"]
    assert _unstamped(received) == ALL_FAILED


def test_deadline_defers_unreached_devices(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b", "c"])
    clock = FakeClock()
    rec = Recorder(clock=clock, step=30.0)
    ledger = FakeLedger()
    result = _run(root, rec, ledger=ledger, monotonic=clock.time,
                  resolver=_resolver({"a": ZONE_B, "b": ZONE_B, "c": ZONE_B}))
    assert rec.names() == ["a"]
    assert len(rec.fetches) == 1
    assert result.count("deferred") == 2
    for name in ("b", "c"):
        assert not os.path.exists(tmp_path / name / state_store.POLL_STATE_FILENAME)
    deadline_at = rec.fetches[0][1]["deadline_at"]
    assert deadline_at <= 1000.0 + fleet_cycle.FLEET_START_DEADLINE_S


def test_fetch_deadline_follows_the_injected_start_deadline(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a"])
    clock = FakeClock()
    rec = Recorder()
    _run(root, rec, monotonic=clock.time, start_deadline_s=7.0)
    assert rec.fetches[0][1]["deadline_at"] == pytest.approx(1007.0)


def test_mid_zone_deadline_and_next_cycle_order(monkeypatch, tmp_path):
    names = ["a", "b", "c", "d"]
    root = _fleet(monkeypatch, tmp_path, names)
    clock = FakeClock()
    rec = Recorder(clock=clock, step=10.0)
    ledger = FakeLedger()
    first = _run(root, rec, ledger=ledger, monotonic=clock.time)
    ran_first = rec.names()
    assert len(ran_first) == 3
    assert first.count("deferred") == 1
    deferred = [o.device_id for o in first.outcomes if o.status == "deferred"]
    assert ledger.marked == [ZONE_A.key]
    rec.runs.clear()
    _run(root, rec, ledger=ledger, monotonic=clock.time)
    assert rec.names()[0] == deferred[0]


def test_zone_whose_devices_were_all_deferred_is_not_marked(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "z"])
    clock = FakeClock()

    def slow_fetcher(ledger, lat, lon, radius_nm, **kwargs):
        if lat == ZONE_B.lat:
            clock.now += 100.0
        return ANSWERED

    rec = Recorder()
    ledger = FakeLedger()
    fleet_result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=ledger, runner=rec.runner, fetcher=slow_fetcher,
        route_transport="t", monotonic=clock.time, environ={},
        resolver=_resolver({"a": ZONE_B}))
    assert fleet_result.count("deferred") == 1
    assert ledger.marked == [ZONE_A.key]


def test_runner_failure_does_not_stop_other_devices(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b", "c"])
    rec = Recorder(raises=["b"])
    result = _run(root, rec, resolver=_resolver({"c": ZONE_B}))
    assert sorted(rec.names()) == ["a", "b", "c"]
    assert result.count("failed") == 1
    assert result.count("ok") == 2


def test_busy_device_is_counted_and_skipped(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    rec = Recorder()
    inner = rec.runner

    def runner(**kwargs):
        if kwargs["state_dir"].endswith("a"):
            raise poll_cycle.PollBusy("lock-a", 1.0)
        return inner(**kwargs)

    result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=runner, fetcher=rec.fetcher,
        route_transport="t", environ={}, resolver=_resolver({}))
    assert result.count("busy") == 1
    assert result.count("ok") == 1


def test_failed_zone_does_not_touch_other_zones(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    rec = Recorder({(ZONE_B.lat, ZONE_B.lon, ZONE_B.radius_nm): ALL_FAILED})
    _run(root, rec, resolver=_resolver({"a": ZONE_B, "b": ZONE_B}))
    received = {name: kw["zone_fetch"] for name, kw in rec.runs}
    assert _unstamped(received["a"]) == ALL_FAILED
    assert _unstamped(received["b"]) == ALL_FAILED


def test_firmware_is_reconciled_once_per_run_at_the_root(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    reconciled = []
    monkeypatch.setattr(
        firmware_registry, "apply_reconcile_all", lambda state_root: reconciled.append(state_root))
    rec = Recorder()
    _run(root, rec)
    assert reconciled == [root]
    assert all("reconcile_firmware" not in kw for _, kw in rec.runs)
    assert {kw["route_transport"] for _, kw in rec.runs} == {"transport"}


def test_frame_with_unresolvable_zone_is_skipped_like_any_other(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a"])
    rec = Recorder()

    def resolver(device):
        raise OSError("no geofence")

    result = _run(root, rec, resolver=resolver)
    assert rec.runs == []
    assert rec.fetches == []
    assert result.count("skipped") == 1


def test_fetcher_crash_becomes_a_failed_fetch(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a"])
    rec = Recorder({(ZONE_B.lat, ZONE_B.lon, ZONE_B.radius_nm): RuntimeError("x")})
    _run(root, rec, resolver=_resolver({"a": ZONE_B}))
    received = dict(rec.runs)["a"]["zone_fetch"]
    assert received != zone_fetch.ZoneFetch.not_fetched()
    assert received.queried == received.failed == detect.DEFAULT_PROVIDER_ORDER


def test_real_cycle_reports_source_fault_only_for_the_failed_zone(fleet, tmp_path):
    outcomes = {}

    def runner(**kwargs):
        # The stub resolver below plans zones unrelated to the devices' own
        # settings; this test is about source faults, not zone matching.
        kwargs["zone_fetch"] = _unstamped(kwargs["zone_fetch"])
        outcomes[kwargs["state_dir"]] = poll_cycle.run_once(**kwargs)
        return outcomes[kwargs["state_dir"]]

    def fetcher(ledger, lat, lon, radius_nm, **kwargs):
        if lat == ZONE_B.lat:
            raise RuntimeError("down")
        return ANSWERED

    result = fleet_cycle.run_fleet(
        str(tmp_path), GEOFENCE, ledger=FakeLedger(), runner=runner, fetcher=fetcher,
        route_transport=None, environ=_env(),
        resolver=_resolver({fleet.dev_a.id: ZONE_B}))
    assert result.count("ok") == 3
    assert outcomes[fleet.dev_a.state_dir]["source_fault"] is True
    assert outcomes[fleet.dev_b.state_dir]["source_fault"] is False
    assert outcomes[fleet.live.frame_dir]["source_fault"] is False


def test_real_cycles_update_every_device_including_the_first_frame(fleet, tmp_path):
    root = str(tmp_path)
    dirs = {f.id: f.frame_dir if f is fleet.live else f.state_dir
            for f in (fleet.live, fleet.dev_a, fleet.dev_b)}
    before = {device_id: _panel(path) for device_id, path in dirs.items()}
    result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), fetcher=lambda *a, **k: ANSWERED,
        route_transport=None, environ=_env())
    assert result.count("ok") == 3
    for device_id, path in dirs.items():
        assert _panel(path) != before[device_id]
        assert os.path.exists(os.path.join(path, state_store.POLL_STATE_FILENAME))
    assert not os.path.exists(os.path.join(root, "panel.bin"))


def _panel(state_dir):
    with open(os.path.join(state_dir, "panel.bin"), "rb") as fh:
        return fh.read()


def test_overlapping_runs_never_space_requests_closer_than_the_budget(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, ["a"])
    clock = FakeClock()
    stamps = []

    def query(name, lat, lon, radius_nm, timeout):
        with clock.lock:
            stamps.append(clock.now)
        return []

    monkeypatch.setattr(detect, "query_provider", query)
    rec = Recorder()

    def one_run():
        fleet_cycle.run_fleet(
            root, GEOFENCE, clock=clock.time, sleep=clock.sleep, runner=rec.runner,
            route_transport="t", environ={}, resolver=_resolver({}))

    threads = [threading.Thread(target=one_run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    stamps.sort()
    assert len(stamps) == 4
    assert all(b - a >= request_budget.MIN_SPACING_S - 1e-6 for a, b in zip(stamps, stamps[1:]))


def test_landscape_hardware_is_kept_when_simulation_is_on(tmp_path):
    with two_fleet.sim_hardware_env():
        seeded = two_fleet.seed_two_device_fleet(str(tmp_path), with_landscape=True)
        devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
        keep, skipped = fleet_cycle.runnable_devices(
            devices, NOW, {"SKYPANE_SIM_HARDWARE": "1"})
    assert (seeded.landscape.id, "unsupported_hardware") not in skipped


def test_every_device_cycles_through_its_own_hardware_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("SKYPANE_SIM_HARDWARE", "1")
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    devices = fleet_cycle.load_fleet(root)
    devices[1] = fleet_cycle.FleetDevice(
        "b", devices[1].state_dir, hardware.SIM_LANDSCAPE_KEY, 1e12)
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=rec.runner,
        fetcher=rec.fetcher, route_transport="transport",
        environ={"SKYPANE_SIM_HARDWARE": "1"}, resolver=_resolver({}))
    profiles = {os.path.basename(kw["state_dir"]): kw["profile"].key for _, kw in rec.runs}
    assert profiles == {"a": hardware.LEGACY_KEY, "b": hardware.SIM_LANDSCAPE_KEY}


# --- per-device detection resolver --------------------------------------------

from server import detection, device_config  # noqa: E402


def _save_detection(state_dir, **kwargs):
    os.makedirs(state_dir, exist_ok=True)
    device_config.save_device_config(state_dir, **kwargs)


def _runway_setting(icao, designator):
    return {"mode": "runway", "airport": icao, "runway": designator}


def _plan(tmp_path, devices):
    resolver = fleet_cycle.detection_resolver(GEOFENCE)
    return fleet_cycle.plan_zones(devices, resolver, hold_of=lambda path: None)


def _device(tmp_path, name, location=None, **config):
    directory = str(tmp_path / name)
    os.makedirs(directory, exist_ok=True)
    if config:
        device_config.save_device_config(directory, **config)
    return fleet_cycle.FleetDevice(
        name, directory, hardware.LEGACY_KEY, 1e12, location)


def test_devices_of_one_airport_share_a_zone_across_runways(tmp_path):
    plain = _device(tmp_path, "plain")
    a = _device(tmp_path, "a", detection=_runway_setting("LFPG", "08L/26R"))
    b = _device(tmp_path, "b", detection=_runway_setting("LFPG", "08R/26L"))
    plan = _plan(tmp_path, [plain, a, b])
    assert len(plan.zones) == 2
    sizes = sorted(len(g.devices) for g in plan.zones.values())
    assert sizes == [1, 2]
    assert plan.unzoned == []


def test_shared_airport_zone_is_fetched_once_and_each_device_keeps_its_runway(
        monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, [])
    devices = [
        _device(tmp_path, "plain"),
        _device(tmp_path, "a", detection=_runway_setting("LFPG", "08L/26R")),
        _device(tmp_path, "b", detection=_runway_setting("LFPG", "08R/26L")),
    ]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    seen = {}
    base_runner = rec.runner

    def runner(**kwargs):
        cfg = device_config.load_device_config(kwargs["state_dir"])
        spec = detection.spec_for(cfg, kwargs.get("location"), legacy_geofence_path=GEOFENCE)
        seen[os.path.basename(kwargs["state_dir"])] = spec.display_id
        return base_runner(**kwargs)

    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=runner,
        fetcher=rec.fetcher, route_transport="transport", environ={})
    assert len(rec.fetches) == 2
    assert seen["a"] == "LFPG:08L/26R"
    assert seen["b"] == "LFPG:08R/26L"
    assert seen["plain"] == "3"


def test_neighbouring_position_devices_share_one_zone(tmp_path):
    setting = {"mode": "position", "radius_km": 9}
    a = _device(tmp_path, "a", location=(48.8566, 2.3522), detection=setting)
    b = _device(tmp_path, "b", location=(48.8601, 2.3500), detection=setting)
    plan = _plan(tmp_path, [a, b])
    assert len(plan.zones) == 1
    group = next(iter(plan.zones.values()))
    assert [d.id for d in group.devices] == ["a", "b"]
    assert (group.zone.lat, group.zone.lon) == (48.86, 2.35)


def test_position_devices_with_different_radius_are_different_zones(tmp_path):
    a = _device(tmp_path, "a", location=(48.86, 2.35), detection={"mode": "position", "radius_km": 9})
    b = _device(tmp_path, "b", location=(48.86, 2.35), detection={"mode": "position", "radius_km": 12})
    assert len(_plan(tmp_path, [a, b]).zones) == 2


def test_position_device_without_usable_location_joins_no_zone_and_is_served_held(tmp_path):
    setting = {"mode": "position", "radius_km": 9}
    plain = _device(tmp_path, "plain")
    nowhere = _device(tmp_path, "nowhere", detection=setting)
    abroad = _device(tmp_path, "abroad", location=(40.7128, -74.006), detection=setting)
    plan = _plan(tmp_path, [plain, nowhere, abroad])
    assert len(plan.zones) == 1
    assert [d.id for d in next(iter(plan.zones.values())).devices] == ["plain"]
    assert [d.id for d in plan.held] == ["nowhere", "abroad"]
    assert plan.unzoned == []


def test_run_fleet_renders_set_location_screen_without_any_fetch(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, [])
    setting = {"mode": "position", "radius_km": 9}
    nowhere = _device(tmp_path, "nowhere", detection=setting)
    plain = _device(tmp_path, "plain", detection=_runway_setting("LFPO", "02/20"))
    devices = [plain, nowhere]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    live_zone = detection.spec_for(
        device_config.load_device_config(plain.state_dir), legacy_geofence_path=GEOFENCE).zone
    result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=rec.runner,
        fetcher=rec.fetcher, route_transport="transport", environ={})
    assert [f[0] for f in rec.fetches] == [(live_zone.lat, live_zone.lon, live_zone.radius_nm)]
    runs = dict(rec.runs)
    assert runs["nowhere"]["zone_fetch"].queried == ()
    assert runs["nowhere"]["zone_fetch"].results == ()
    assert runs["plain"]["zone_fetch"] is not runs["nowhere"]["zone_fetch"]
    assert [o.status for o in result.outcomes if o.device_id == "nowhere"] == ["held"]


def test_real_cycle_shows_set_location_and_leaves_the_other_frame_alone(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, [])
    nowhere = _device(tmp_path, "nowhere", detection={"mode": "position", "radius_km": 9})
    plain = _device(tmp_path, "plain", detection=_runway_setting("LFPO", "02/20"))
    devices = [plain, nowhere]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    drawn = []
    real_build = poll_cycle.render.build_canvas

    def spy(*args, **kwargs):
        drawn.append((os.path.basename(kwargs["state_dir"]), kwargs["runway_id"]))
        return real_build(*args, **kwargs)

    monkeypatch.setattr(poll_cycle.render, "build_canvas", spy)
    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=poll_cycle.run_once,
        fetcher=rec.fetcher, route_transport="transport", environ={})
    assert len(rec.fetches) == 1
    assert ("nowhere", detection.NO_LOCATION_DISPLAY_ID) in drawn
    assert ("plain", "02-20") in drawn
    assert os.path.exists(os.path.join(nowhere.state_dir, "panel.bin"))
    with open(os.path.join(nowhere.state_dir, "poll_state.json")) as fh:
        assert json.load(fh).get("last_flight") is None
    conn = sqlite3.connect(os.path.join(nowhere.state_dir, "history.db"))
    try:
        assert conn.execute("SELECT COUNT(*) FROM runway_events").fetchone()[0] == 0
    finally:
        conn.close()


def test_setting_changed_after_planning_is_not_gated_against_the_old_zone(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, [])
    mover = _device(tmp_path, "mover", detection=_runway_setting("LFPG", "08L/26R"))
    devices = [_device(tmp_path, "plain"), mover]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    resolver = fleet_cycle.detection_resolver(GEOFENCE)

    def moving_resolver(device):
        planned = resolver(device)
        if device.id == "mover":
            device_config.save_device_config(
                device.state_dir, detection=_runway_setting("LFML", "13L/31R"))
        return planned

    def run(chosen_resolver):
        return fleet_cycle.run_fleet(
            root, GEOFENCE, ledger=FakeLedger(), runner=poll_cycle.run_once,
            fetcher=rec.fetcher, route_transport="transport", environ={},
            resolver=chosen_resolver)

    first = run(moving_resolver)
    assert [o.status for o in first.outcomes if o.device_id == "mover"] == ["stale_zone"]
    assert not os.path.exists(os.path.join(mover.state_dir, "panel.bin"))
    assert [o.status for o in first.outcomes if o.device_id == "plain"] == ["ok"]

    second = run(resolver)
    assert [o.status for o in second.outcomes if o.device_id == "mover"] == ["ok"]
    assert os.path.exists(os.path.join(mover.state_dir, "panel.bin"))


def test_corrupt_device_config_falls_back_to_the_legacy_zone(tmp_path):
    plain = _device(tmp_path, "plain")
    broken = _device(tmp_path, "broken")
    with open(os.path.join(broken.state_dir, "device_config.json"), "w") as fh:
        fh.write("{not json")
    plan = _plan(tmp_path, [plain, broken])
    assert len(plan.zones) == 1
    assert plan.unzoned == []


def test_missing_legacy_file_with_kill_switch_leaves_the_device_unzoned(monkeypatch, tmp_path):
    monkeypatch.setenv(detection.LEGACY_GEOFENCE_ENV, "1")
    resolver = fleet_cycle.detection_resolver(str(tmp_path / "nope.json"))
    plan = fleet_cycle.plan_zones(
        [_device(tmp_path, "plain")], resolver, hold_of=lambda path: None)
    assert [d.id for d in plan.unzoned] == ["plain"]


def test_generic_and_kill_switch_resolvers_give_a_frame_without_settings_one_zone(monkeypatch, tmp_path):
    plain = _device(tmp_path, "plain")
    generic_zone, _ = fleet_cycle.detection_resolver(GEOFENCE)(plain)
    monkeypatch.setenv(detection.LEGACY_GEOFENCE_ENV, "1")
    legacy_zone, _ = fleet_cycle.detection_resolver(GEOFENCE)(plain)
    assert generic_zone == legacy_zone
    assert generic_zone.key == legacy_zone.key


def test_runner_receives_location_only_for_devices_that_have_one(monkeypatch, tmp_path):
    root = _fleet(monkeypatch, tmp_path, [])
    devices = [
        _device(tmp_path, "plain"),
        _device(tmp_path, "p", location=(48.86, 2.35),
                detection={"mode": "position", "radius_km": 9}),
    ]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    rec = Recorder()
    _run(root, rec, resolver=_resolver({}))
    by_name = dict(rec.runs)
    assert "location" not in by_name["plain"]
    assert by_name["p"]["location"] == (48.86, 2.35)


def test_load_fleet_reads_each_devices_own_location(fleet, tmp_path):
    conn = fleet_db.connect(str(tmp_path))
    try:
        with fleet_db.transaction(conn):
            loc = fleet_db.add_location(conn, "Paris", 48.8566, 2.3522, "Europe/Paris")
            assert fleet_db.set_device_location(conn, fleet.dev_a.mac, loc)
    finally:
        conn.close()
    by_id = {d.id: d for d in fleet_cycle.load_fleet(str(tmp_path), NOW)}
    assert by_id[fleet.dev_a.id].location == (48.8566, 2.3522)
    assert by_id[fleet.dev_b.id].location is None
    assert by_id[fleet.live.id].location != by_id[fleet.dev_a.id].location


# --- type-level firmware reconcile -------------------------------------------


def _seed_second_type(root):
    import hashlib
    key = hardware.SIM_CLONE_KEY
    sha = hashlib.sha256(b"img").hexdigest()
    doc = firmware_registry._default_registry(key)
    doc["releases"] = [{
        "version": "fw-v1.1.0", "sha256": sha, "size": 3, "released_at": "d",
        "published_at": "2026-09-28T12:00:00+00:00", "commit": "a" * 40, "notes": [],
        "bench": False, "installed_at": [],
    }]
    doc["schedule"] = {
        "id": "sid-b", "version": "fw-v1.1.0", "sha256": sha,
        "scheduled_at": "2026-09-28T12:00:00+00:00", "state": "scheduled",
        "attempts": 0, "failed_at": None, "last_result": None,
    }
    with firmware_registry.registry_lock(root):
        firmware_registry._save_registry(root, doc, key)
    report = {"schema": 1, "next_seq": 2, "devices": {"b": {
        "fw_version": "fw-v1.0.0", "reported_at": "2026-09-28T12:00:00+00:00",
        "hardware_type": key, "events": [{
            "seq": 1, "at": "2026-09-28T12:00:00+00:00", "kind": "result",
            "schedule_id": "sid-b", "token": "installed", "version": "fw-v1.1.0"}]}}}
    with open(firmware_registry.device_report_path(root), "w") as fh:
        json.dump(report, fh)
    return key


def test_run_fleet_records_second_type_result_even_when_a_frame_cycle_raises(monkeypatch, tmp_path):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    root = _fleet(monkeypatch, tmp_path, [])
    key = _seed_second_type(root)

    def boom(**kwargs):
        raise poll_cycle.PollBusy("live", 1.0)

    rec = Recorder()
    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=boom,
        fetcher=rec.fetcher, route_transport="transport", environ={},
        resolver=_resolver({}))
    doc = firmware_registry.load_registry(root, key)
    assert doc["last_outcome"]["kind"] == "installed"
    assert doc["releases"][0]["installed_at"]


def test_run_fleet_reconcile_error_never_breaks_polling(monkeypatch, tmp_path, capsys):
    root = _fleet(monkeypatch, tmp_path, ["a"])

    def boom(state_dir):
        raise RuntimeError("secret-detail")

    monkeypatch.setattr(firmware_registry, "apply_reconcile_all", boom)
    rec = Recorder()
    _run(root, rec)
    assert len(rec.runs) == 1
    err = capsys.readouterr().err
    assert "RuntimeError" in err and "secret-detail" not in err


# --- a frame's own window -------------------------------------------------------

from server import frame_calibration, frame_window, panel_format  # noqa: E402

MARGINS = frame_window.Margins(40, 20, 44, 6)
SIM_LANDSCAPE = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY, {hardware.SIM_ENV_VAR: "1"})


@pytest.fixture
def landscape_fleet(tmp_path):
    with two_fleet.sim_hardware_env():
        seeded = two_fleet.seed_two_device_fleet(str(tmp_path), with_landscape=True)
        yield seeded


def _save_margins(root, mac, margins):
    conn = fleet_db.connect(root)
    try:
        frame_calibration.save_margins(conn, fleet_db.AuditActor(None, "test", "127.0.0.1"), mac, margins)
    finally:
        conn.close()


def _by_id(devices):
    return {d.id: d for d in devices}


def test_load_fleet_gives_each_frame_its_own_margins(landscape_fleet, tmp_path):
    seeded = landscape_fleet
    _save_margins(str(tmp_path), seeded.landscape.mac, MARGINS)
    devices = _by_id(fleet_cycle.load_fleet(str(tmp_path), NOW))
    assert devices[seeded.landscape.id].margins == MARGINS
    assert devices[seeded.dev_a.id].margins is None
    assert devices[seeded.live.id].margins is None


def test_the_cycle_profile_carries_the_frames_window(landscape_fleet, tmp_path):
    seeded = landscape_fleet
    _save_margins(str(tmp_path), seeded.landscape.mac, MARGINS)
    devices = _by_id(fleet_cycle.load_fleet(str(tmp_path), NOW))
    calibrated = fleet_cycle._cycle_profile_kwargs(devices[seeded.landscape.id])["profile"]
    assert calibrated.visible_window == hardware.VisibleWindow(x=40, y=20, width=716, height=454)
    plain = fleet_cycle._cycle_profile_kwargs(devices[seeded.dev_a.id])["profile"]
    assert plain is hardware.REGISTRY[hardware.SIM_CLONE_KEY]


def test_a_failing_margins_read_keeps_every_frame_on_its_types_window(
        landscape_fleet, tmp_path, monkeypatch):
    seeded = landscape_fleet
    _save_margins(str(tmp_path), seeded.landscape.mac, MARGINS)

    def broken(conn, now):
        raise sqlite3.OperationalError("meta unreadable")

    monkeypatch.setattr(frame_calibration, "fleet_windows", broken)
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert {d.id for d in devices} == {
        seeded.live.id, seeded.dev_a.id, seeded.dev_b.id, seeded.landscape.id}
    assert all(d.margins is None for d in devices)
    profile = fleet_cycle._cycle_profile_kwargs(_by_id(devices)[seeded.landscape.id])["profile"]
    assert profile is hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]


def test_a_garbled_stored_margin_leaves_that_frame_on_its_types_window(
        landscape_fleet, tmp_path):
    seeded = landscape_fleet
    conn = fleet_db.connect(str(tmp_path))
    try:
        fleet_db.meta_set(conn, frame_calibration.WINDOW_META_PREFIX + seeded.landscape.mac, "{bad")
    finally:
        conn.close()
    devices = _by_id(fleet_cycle.load_fleet(str(tmp_path), NOW))
    assert len(devices) == 4
    assert devices[seeded.landscape.id].margins is None


def test_a_polled_frame_with_margins_is_drawn_inside_its_window(
        landscape_fleet, tmp_path, monkeypatch):
    seeded = landscape_fleet
    root = str(tmp_path)
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    _save_margins(root, seeded.landscape.mac, MARGINS)
    real_load = fleet_cycle.load_fleet
    monkeypatch.setattr(
        fleet_cycle, "load_fleet",
        lambda root_, now=None: [
            d for d in real_load(root_, now) if d.id == seeded.landscape.id])
    drawn = []
    real_build = poll_cycle.render.build_canvas

    def spy(*args, **kwargs):
        drawn.append((args, kwargs))
        return real_build(*args, **kwargs)

    monkeypatch.setattr(poll_cycle.render, "build_canvas", spy)
    rec = Recorder()
    result = fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=poll_cycle.run_once,
        fetcher=rec.fetcher, route_transport="transport", environ=_env())
    assert [o.status for o in result.outcomes] == ["ok"]
    args, kwargs = drawn[-1]
    assert args[1] == "empty"
    own = frame_window.resolve_profile(SIM_LANDSCAPE, MARGINS)
    assert kwargs["profile"] == own
    with open(os.path.join(seeded.landscape.state_dir, "panel.bin"), "rb") as fh:
        written = fh.read()
    inside = panel_format.pack_panel(real_build(*args, **{**kwargs, "profile": own}))
    outside = panel_format.pack_panel(real_build(*args, **{**kwargs, "profile": SIM_LANDSCAPE}))
    assert written == inside
    assert written != outside


def test_a_frame_without_margins_gets_the_registry_profile_object_itself(
        landscape_fleet, tmp_path):
    seeded = landscape_fleet
    devices = fleet_cycle.load_fleet(str(tmp_path), NOW)
    assert len(devices) == 4
    for device in devices:
        assert device.margins is None
        profile = fleet_cycle._cycle_profile_kwargs(device)["profile"]
        assert profile is hardware.REGISTRY[device.hardware_type]
    assert hardware.REGISTRY[hardware.LEGACY_KEY] is fleet_cycle._cycle_profile_kwargs(
        _by_id(devices)[seeded.live.id])["profile"]


def test_the_portrait_frame_ignores_a_stray_window_key(landscape_fleet, tmp_path):
    seeded = landscape_fleet
    root = str(tmp_path)
    conn = fleet_db.connect(root)
    try:
        fleet_db.meta_set(
            conn, frame_calibration.WINDOW_META_PREFIX + seeded.live.mac,
            frame_window.dump_margins(MARGINS))
    finally:
        conn.close()
    live = _by_id(fleet_cycle.load_fleet(root, NOW))[seeded.live.id]
    assert live.margins == MARGINS
    profile = fleet_cycle._cycle_profile_kwargs(live)["profile"]
    assert profile is hardware.REGISTRY[hardware.LEGACY_KEY]

    fixture = os.path.join(os.path.dirname(GEOFENCE), "..", "fixtures", "geofence_empty.json")
    with open(fixture) as fh:
        snapshot = json.load(fh)
    panels = []
    for name, used in (("stray", profile), ("plain", hardware.REGISTRY[hardware.LEGACY_KEY])):
        state_dir = str(tmp_path / name)
        os.makedirs(state_dir)
        poll_cycle.run_once(
            snapshot=snapshot, state_dir=state_dir, geofence=GEOFENCE, profile=used)
        with open(os.path.join(state_dir, "panel.bin"), "rb") as fh:
            panels.append(fh.read())
    assert len(panels[0]) == 960000
    assert panels[0] == panels[1]


# --- frames that show photos ---------------------------------------------

import frame_profile_support  # noqa: E402

from server import frame_profile  # noqa: E402


def _store_display_mode(state_dir, mode):
    path = os.path.join(state_dir, device_dirs.CONFIG_FILENAME)
    try:
        with open(path) as fh:
            stored = json.load(fh)
    except FileNotFoundError:
        stored = {}
    stored["display_mode"] = mode
    with open(path, "w") as fh:
        json.dump(stored, fh)


def _photo_flags(root):
    return {d.id: d.photo for d in fleet_cycle.load_fleet(root, NOW)}


def test_no_profile_row_reads_as_not_photo(fleet, tmp_path):
    assert set(_photo_flags(str(tmp_path)).values()) == {False}


def test_a_photo_frame_is_photo_and_a_plane_frame_is_not(fleet, tmp_path):
    root = str(tmp_path)
    frame_profile_support.set_frame_profile(root, fleet.dev_a.id, "photo")
    frame_profile_support.set_frame_profile(root, fleet.dev_b.id, "plane")
    flags = _photo_flags(root)
    assert flags[fleet.dev_a.id] is True
    assert flags[fleet.dev_b.id] is False
    assert flags[fleet.live.id] is False


def test_a_both_frame_is_photo_only_when_its_configuration_chose_photo(fleet, tmp_path):
    root = str(tmp_path)
    frame_profile_support.set_frame_profile(root, fleet.dev_a.id, "both")
    frame_profile_support.set_frame_profile(root, fleet.dev_b.id, "both")
    _store_display_mode(fleet.dev_b.state_dir, "photo")
    flags = _photo_flags(root)
    assert flags[fleet.dev_a.id] is False
    assert flags[fleet.dev_b.id] is True


def test_a_failed_profile_read_leaves_every_frame_on_planes(fleet, tmp_path, monkeypatch):
    root = str(tmp_path)
    frame_profile_support.set_frame_profile(root, fleet.dev_a.id, "photo")

    def broken(conn):
        raise sqlite3.OperationalError("no such table")

    monkeypatch.setattr(frame_profile, "fleet_profiles", broken)
    devices = fleet_cycle.load_fleet(root, NOW)
    assert {d.id for d in devices} == {fleet.live.id, fleet.dev_a.id, fleet.dev_b.id}
    assert not any(d.photo for d in devices)


def test_a_photo_frame_is_held_before_any_hold_or_zone_read():
    photo = fleet_cycle.FleetDevice("p", "/x/p", hardware.LEGACY_KEY, None, photo=True)
    plane = fleet_cycle.FleetDevice("a", "/x/a", hardware.LEGACY_KEY, None)

    def resolver(device):
        assert device.id != "p", "a photo frame's zone was resolved"
        return _zone(48.0)

    def peek(path):
        assert not path.endswith("/p"), "a photo frame's hold was read"
        return None

    plan = fleet_cycle.plan_zones([photo, plane], resolver, hold_of=peek)
    assert [d.id for d in plan.held] == ["p"]
    assert [d.id for g in plan.zones.values() for d in g.devices] == ["a"]


def _photo_fleet(monkeypatch, tmp_path, photo_names):
    root = _fleet(monkeypatch, tmp_path, ["a", "b"])
    devices = [
        dataclasses.replace(d, photo=d.id in photo_names) for d in fleet_cycle.load_fleet(root)]
    monkeypatch.setattr(fleet_cycle, "load_fleet", lambda root_, now=None: devices)
    return root


def test_a_zone_of_photo_frames_only_costs_no_request(monkeypatch, tmp_path):
    root = _photo_fleet(monkeypatch, tmp_path, {"a", "b"})
    rec = Recorder()
    result = _run(root, rec)
    assert rec.fetches == []
    assert result.zone_fetches == 0
    assert result.requests == 0
    assert all(kw["photo"] is True for _, kw in rec.runs)
    assert all(kw["zone_fetch"] == zone_fetch.ZoneFetch.not_fetched() for _, kw in rec.runs)
    assert result.count("held") == 2


def test_only_the_photo_frame_gets_the_photo_keyword(monkeypatch, tmp_path):
    root = _photo_fleet(monkeypatch, tmp_path, {"b"})
    rec = Recorder()
    _run(root, rec)
    runs = dict(rec.runs)
    assert runs["b"]["photo"] is True
    assert "photo" not in runs["a"]
    assert len(rec.fetches) == 1


def _runner_kwargs(root):
    rec = Recorder()
    fleet_cycle.run_fleet(
        root, GEOFENCE, ledger=FakeLedger(), runner=rec.runner,
        fetcher=rec.fetcher, route_transport="transport", environ=_env())
    return {name: {k: v for k, v in kw.items() if k != "zone_fetch"} for name, kw in rec.runs}


def test_plane_and_unprofiled_frames_get_the_same_keywords_as_before(fleet, tmp_path):
    root = str(tmp_path)
    before = _runner_kwargs(root)
    frame_profile_support.set_frame_profile(root, fleet.dev_a.id, "plane")
    frame_profile_support.set_frame_profile(root, fleet.dev_b.id, "both")
    after = _runner_kwargs(root)
    assert len(before) == 3
    assert after == before
    assert all("photo" not in kw for kw in after.values())
