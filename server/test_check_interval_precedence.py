# SPDX-License-Identifier: AGPL-3.0-only
"""A saved redraw period takes precedence over the check-interval experiment:
with both present the experiment is inactive, so the frame keeps its saved
wake interval and the poll cycle holds by the saved period; clearing the
period lets an unexpired experiment apply again.

The served sleep comes from stub-server/byos_sleep.base_sleep_s; the hold is
read from panel.bin after real poll_cycle.run_once() calls on a fake clock.
"""
import hashlib
import json
import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (REPO_ROOT, os.path.join(REPO_ROOT, "stub-server")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import byos_sleep  # noqa: E402
import server.check_interval as check_interval  # noqa: E402
import server.device_config as device_config  # noqa: E402
import server.plane.enrich as enrich  # noqa: E402
import server.poll_cycle as poll_cycle  # noqa: E402
import server.redraw_policy as redraw_policy  # noqa: E402
import server.state_store as state_store  # noqa: E402

GEOFENCE_PATH = os.path.join(REPO_ROOT, "server", "data", "runway3.json")
CLOCK_BASE = 1_700_000_000.0
STEP_S = 30
WAKE_S = 300
CHECK_S = 60
PERIOD_S = 3600
FALLBACK_SLEEP_S = 45
KEY = check_interval.LAST_FLIGHT_REDRAW_KEY
SIGNATURE_KEY = redraw_policy.SETTINGS_SIGNATURE_KEY


@pytest.fixture(autouse=True)
def route_lookups(monkeypatch):
    def transport(callsign, timeout=None):
        index = int(callsign[3:]) - 100
        airport = {"iata_code": "D%02d" % index, "icao_code": "XD%02d" % index,
                   "municipality": "City%d" % index, "name": "City%d" % index}
        return 200, {"response": {"flightroute": {
            "callsign": callsign, "callsign_icao": callsign, "callsign_iata": callsign,
            "airline": {"name": "Air France", "icao": "AFR", "iata": "AF", "country": "France"},
            "origin": dict(airport, iata_code="ORY", icao_code="LFPO", municipality="Paris"),
            "destination": airport}}}

    monkeypatch.setattr(enrich, "default_transport", transport)


@pytest.fixture
def clock(monkeypatch):
    fake = {"t": CLOCK_BASE}
    monkeypatch.setattr(poll_cycle, "now_s", lambda: fake["t"])
    return fake


def snapshot(index):
    return {"ac": [{
        "hex": "%06x" % (0xA00000 + index), "flight": "AFR%03d" % (100 + index),
        "lat": 48.7233, "lon": 2.3794, "alt_baro": 450, "gs": 137.1,
        "baro_rate": 1500, "seen_pos": 1.0}]}


def prepare(state_dir, period_s=None, experiment=True):
    device_config.save_device_config(state_dir, wake_interval_s=WAKE_S)
    if period_s is not None:
        device_config.save_device_config(state_dir, redraw_interval_s=period_s)
    with open(os.path.join(state_dir, "battery_state.json"), "w") as fh:
        json.dump({"battery_mv": 3900}, fh)
    if experiment:
        check_interval.write_experiment(state_dir, CHECK_S, 24 * 3600, CLOCK_BASE)


def served_sleep_s(state_dir):
    return byos_sleep.base_sleep_s(state_dir, FALLBACK_SLEEP_S, 3900, now=CLOCK_BASE + 60)


def cycle(clock, state_dir, snap):
    clock["t"] += STEP_S
    poll_cycle.run_once(snapshot=snap, state_dir=state_dir, geofence=GEOFENCE_PATH)
    with open(os.path.join(state_dir, "panel.bin"), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def test_an_experiment_without_a_saved_period_is_as_before(tmp_path):
    state_dir = str(tmp_path)
    prepare(state_dir)
    assert served_sleep_s(state_dir) == CHECK_S
    assert check_interval.active_check_interval_s(state_dir, WAKE_S, 3900, CLOCK_BASE + 60) == CHECK_S


def test_an_experiment_with_a_saved_period_is_inactive(tmp_path):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=PERIOD_S)
    assert check_interval.active_check_interval_s(state_dir, WAKE_S, 3900, CLOCK_BASE + 60) is None
    assert served_sleep_s(state_dir) == WAKE_S


def test_a_saved_period_not_longer_than_the_wake_interval_still_wins(tmp_path):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=900)
    device_config.save_device_config(state_dir, wake_interval_s=1800)
    assert served_sleep_s(state_dir) == 1800


def test_clearing_the_saved_period_lets_the_experiment_apply_again(tmp_path):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=PERIOD_S)
    assert served_sleep_s(state_dir) == WAKE_S
    device_config.save_device_config(state_dir, redraw_interval_s=device_config.CLEAR_REDRAW_INTERVAL)
    assert served_sleep_s(state_dir) == CHECK_S
    assert check_interval.active_check_interval_s(state_dir, WAKE_S, 3900, CLOCK_BASE + 60) == CHECK_S


def test_the_experiment_status_reports_inactive_under_a_saved_period(tmp_path, capsys):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=PERIOD_S)
    assert check_interval.main(["status", "--state-dir", state_dir]) == 0
    assert capsys.readouterr().out.startswith("inactive")


def test_the_hold_follows_the_saved_period_not_the_experiment(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=PERIOD_S)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    # The experiment alone would release the picture after one wake interval.
    for step in range(1, WAKE_S // STEP_S + 5):
        assert cycle(clock, state_dir, snapshot(step)) == first
    stored = state_store.load_poll_state(state_dir)
    assert stored[KEY] == first_at and SIGNATURE_KEY in stored


def test_the_experiment_holds_by_the_wake_interval_without_a_saved_period(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    for step in range(1, WAKE_S // STEP_S):
        assert cycle(clock, state_dir, snapshot(step)) == first
    assert cycle(clock, state_dir, snapshot(50)) != first
    assert clock["t"] - first_at == WAKE_S
    assert SIGNATURE_KEY not in state_store.load_poll_state(state_dir)
