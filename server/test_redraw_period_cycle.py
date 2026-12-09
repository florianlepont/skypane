# SPDX-License-Identifier: AGPL-3.0-only
"""The saved redraw period through the real poll cycle: the flight picture is
held until the period has passed, a settings change releases the hold, the
freshest detection is shown when it ends, hold and status screens are never
delayed, and with nothing saved the default period (15 minutes) applies.

Everything is read from panel.bin and poll_state.json after real
poll_cycle.run_once() calls driven by a fake clock.
"""
import datetime
import hashlib
import json
import os
import sys
import zoneinfo

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.check_interval as check_interval  # noqa: E402
import server.device_config as device_config  # noqa: E402
import server.plane.enrich as enrich  # noqa: E402
import server.poll_cycle as poll_cycle  # noqa: E402
import server.redraw_policy as redraw_policy  # noqa: E402
import server.state_store as state_store  # noqa: E402

GEOFENCE_PATH = os.path.join(REPO_ROOT, "server", "data", "runway3.json")
CLOCK_BASE = 1_700_000_000.0
STEP_S = 30
CHECK_S = 300
PERIOD_S = 3600
KEY = check_interval.LAST_FLIGHT_REDRAW_KEY
SIGNATURE_KEY = redraw_policy.SETTINGS_SIGNATURE_KEY

CITIES = ("Lisbon", "Madrid", "Rome", "Berlin", "Dublin", "Athens", "Vienna", "Oslo", "Prague", "Porto")


def route_payload(callsign):
    """An adsbdb-shaped route whose destination city depends on the callsign,
    so every aircraft draws differently on the panel.
    """
    index = int(callsign[3:]) - 100

    def airport(iata, city):
        return {"iata_code": iata, "icao_code": "X" + iata, "municipality": city, "name": city}
    return {"response": {"flightroute": {
        "callsign": callsign, "callsign_icao": callsign, "callsign_iata": callsign,
        "airline": {"name": "Air France", "icao": "AFR", "iata": "AF", "country": "France"},
        "origin": airport("ORY", "Paris"),
        "destination": airport("D%02d" % (index % 100), CITIES[index % len(CITIES)])}}}


@pytest.fixture(autouse=True)
def route_lookups(monkeypatch):
    def transport(callsign, timeout=None):
        return 200, route_payload(callsign)

    monkeypatch.setattr(enrich, "default_transport", transport)


@pytest.fixture
def clock(monkeypatch):
    fake = {"t": CLOCK_BASE}
    monkeypatch.setattr(poll_cycle, "now_s", lambda: fake["t"])
    return fake


def snapshot(index):
    """A departing aircraft; each index is a distinct, differently drawn one."""
    return {"ac": [{
        "hex": "%06x" % (0xA00000 + index), "flight": "AFR%03d" % (100 + index),
        "lat": 48.7233, "lon": 2.3794, "alt_baro": 450, "gs": 137.1,
        "baro_rate": 1500, "seen_pos": 1.0}]}


EMPTY_SNAPSHOT = {"ac": []}


def set_battery(state_dir, mv):
    with open(os.path.join(state_dir, "battery_state.json"), "w") as fh:
        json.dump({"battery_mv": mv}, fh)


def prepare(state_dir, period_s=PERIOD_S, wake_interval_s=CHECK_S, battery_mv=3900):
    if wake_interval_s is not None:
        device_config.save_device_config(state_dir, wake_interval_s=wake_interval_s)
    if period_s is not None:
        device_config.save_device_config(state_dir, redraw_interval_s=period_s)
    if battery_mv is not None:
        set_battery(state_dir, battery_mv)


def cycle(clock, state_dir, snap, advance_s=STEP_S):
    """One poll cycle `advance_s` after the last; returns panel.bin's hash."""
    clock["t"] += advance_s
    poll_cycle.run_once(snapshot=snap, state_dir=state_dir, geofence=GEOFENCE_PATH)
    return panel_hash(state_dir)


def panel_hash(state_dir):
    path = os.path.join(state_dir, "panel.bin")
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def shown_hex(state_dir):
    return state_store.load_poll_state(state_dir)["last_flight"]["hex"]


def hash_sequence(clock, state_dir, cycles=16):
    """Panel hashes over `cycles` cycles; a new aircraft every three cycles."""
    clock["t"] = CLOCK_BASE
    return [cycle(clock, state_dir, snapshot(step // 3)) for step in range(cycles)]


# --- the default period: nothing saved holds for 15 minutes --------------


def test_a_frame_checking_no_faster_than_the_default_changes_at_every_new_aircraft(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=None, wake_interval_s=redraw_policy.DEFAULT_REDRAW_INTERVAL_S)
    first = cycle(clock, state_dir, snapshot(0))
    second = cycle(clock, state_dir, snapshot(1), advance_s=120)
    assert first is not None and second not in (None, first)
    keys = state_store.load_poll_state(state_dir)
    assert KEY not in keys and SIGNATURE_KEY not in keys


def test_without_a_saved_period_the_picture_is_held_for_the_default_period(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir, period_s=None)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    assert first is not None and state_store.load_poll_state(state_dir)[KEY] == first_at
    default_s = redraw_policy.DEFAULT_REDRAW_INTERVAL_S
    for step in range(1, default_s // STEP_S):
        assert cycle(clock, state_dir, snapshot(step // 3 + 1)) == first, step
    due = cycle(clock, state_dir, snapshot(500))
    assert clock["t"] - first_at == default_s and due != first


def test_nothing_saved_holds_exactly_like_the_default_saved_explicitly(tmp_path, clock):
    implicit_dir = str(tmp_path / "implicit")
    os.makedirs(implicit_dir)
    prepare(implicit_dir, period_s=None)
    implicit = hash_sequence(clock, implicit_dir, cycles=40)
    explicit_dir = str(tmp_path / "explicit")
    os.makedirs(explicit_dir)
    prepare(explicit_dir, period_s=redraw_policy.DEFAULT_REDRAW_INTERVAL_S)
    assert hash_sequence(clock, explicit_dir, cycles=40) == implicit


def test_a_period_not_longer_than_the_check_interval_behaves_as_without_one(tmp_path, clock):
    baseline_dir = str(tmp_path / "baseline")
    os.makedirs(baseline_dir)
    prepare(baseline_dir, period_s=None, wake_interval_s=redraw_policy.DEFAULT_REDRAW_INTERVAL_S)
    expected = hash_sequence(clock, baseline_dir)
    expected_keys = sorted(state_store.load_poll_state(baseline_dir))
    assert len(set(expected)) > 1
    for period_s, check_s in ((3600, 3600), (900, 900), (900, 1800)):
        held_dir = str(tmp_path / ("same-%d-%d" % (period_s, check_s)))
        os.makedirs(held_dir)
        prepare(held_dir, period_s=period_s, wake_interval_s=check_s)
        assert hash_sequence(clock, held_dir) == expected
        assert sorted(state_store.load_poll_state(held_dir)) == expected_keys


def test_an_unknown_check_interval_behaves_as_without_a_period(tmp_path, clock, monkeypatch):
    monkeypatch.delenv("SKYPANE_SLEEP_S", raising=False)
    baseline_dir = str(tmp_path / "baseline")
    os.makedirs(baseline_dir)
    prepare(baseline_dir, period_s=None, wake_interval_s=None)
    expected = hash_sequence(clock, baseline_dir)
    held_dir = str(tmp_path / "held")
    os.makedirs(held_dir)
    prepare(held_dir, period_s=3600, wake_interval_s=None)
    assert hash_sequence(clock, held_dir) == expected
    assert KEY not in state_store.load_poll_state(held_dir)


# --- hold until the period has passed ------------------------------------


def test_the_flight_picture_changes_once_per_period(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    assert first is not None
    stored = state_store.load_poll_state(state_dir)
    assert stored[KEY] == first_at
    assert isinstance(stored[SIGNATURE_KEY], str)
    for step in range(1, PERIOD_S // STEP_S):
        assert cycle(clock, state_dir, snapshot(step // 3 + 1)) == first, step
        assert state_store.load_poll_state(state_dir)[KEY] == first_at
    assert clock["t"] - first_at == PERIOD_S - STEP_S
    due = cycle(clock, state_dir, snapshot(500))
    assert clock["t"] - first_at == PERIOD_S
    assert due != first
    assert state_store.load_poll_state(state_dir)[KEY] == clock["t"]


def test_the_same_aircraft_rerender_waits_for_the_period(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    for _ in range(10):
        assert cycle(clock, state_dir, snapshot(0)) == first
    assert KEY in state_store.load_poll_state(state_dir)


# --- settings changes release the hold -----------------------------------


def held_frame(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    assert cycle(clock, state_dir, snapshot(0)) == first
    return state_dir, first


def other_theme(state_dir):
    current = device_config.load_device_config(state_dir)["theme"]
    return next(t for t in device_config.THEME_IDS if t != current)


def other_layout(state_dir):
    current = device_config.load_device_config(state_dir)["layout"]
    return next(layout for layout in ("a", "b", "c") if layout != current)


@pytest.mark.parametrize("setting", ["theme", "layout"])
def test_a_render_setting_changed_while_held_shows_at_the_next_cycle(tmp_path, clock, setting):
    state_dir, first = held_frame(tmp_path, clock)
    new_value = {"theme": other_theme, "layout": other_layout}[setting](state_dir)
    device_config.save_device_config(state_dir, **{setting: new_value})
    changed = cycle(clock, state_dir, snapshot(0))
    assert changed not in (None, first)
    assert state_store.load_poll_state(state_dir)[KEY] == clock["t"]
    assert cycle(clock, state_dir, snapshot(0)) == changed


def test_an_unrelated_setting_changed_while_held_leaves_the_panel(tmp_path, clock):
    state_dir, first = held_frame(tmp_path, clock)
    device_config.save_device_config(state_dir, update_mode="ask", led_enabled=False)
    assert cycle(clock, state_dir, snapshot(0)) == first


def test_a_changed_timezone_releases_the_hold(tmp_path, clock):
    state_dir, _ = held_frame(tmp_path, clock)
    before = state_store.load_poll_state(state_dir)[SIGNATURE_KEY]
    device_config.save_device_config(state_dir, timezone="Europe/Lisbon")
    cycle(clock, state_dir, snapshot(0))
    stored = state_store.load_poll_state(state_dir)
    assert stored[SIGNATURE_KEY] != before
    assert stored[KEY] >= CLOCK_BASE


# --- the freshest detection is shown when the period ends ----------------


def test_the_period_ending_shows_the_freshest_queued_detection(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    steps = PERIOD_S // STEP_S
    for step in range(1, steps - 3):
        assert cycle(clock, state_dir, EMPTY_SNAPSHOT) == first, step
    for index in (1, 2, 3):
        assert cycle(clock, state_dir, snapshot(index)) == first
    assert clock["t"] - first_at == PERIOD_S - STEP_S
    assert shown_hex(state_dir) == "a00000"
    ended = cycle(clock, state_dir, EMPTY_SNAPSHOT)
    assert ended != first
    assert shown_hex(state_dir) == "a00003"


def test_an_aircraft_seen_all_along_is_not_discarded_when_the_period_ends(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    first = cycle(clock, state_dir, snapshot(0))
    first_at = clock["t"]
    steps = PERIOD_S // STEP_S
    for _ in range(steps - 20):
        cycle(clock, state_dir, EMPTY_SNAPSHOT)
    for _ in range(19):
        assert cycle(clock, state_dir, snapshot(7)) == first
    assert clock["t"] - first_at == PERIOD_S - STEP_S
    ended = cycle(clock, state_dir, snapshot(7))
    assert ended != first
    assert shown_hex(state_dir) == "a00007"


# --- holds and status screens are never delayed --------------------------


def test_display_off_is_not_delayed_and_exit_repaints(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    flight_image = cycle(clock, state_dir, snapshot(0))
    cycle(clock, state_dir, snapshot(1))
    device_config.save_device_config(state_dir, display_enabled=False)
    off_image = cycle(clock, state_dir, snapshot(2))
    assert off_image != flight_image
    device_config.save_device_config(state_dir, display_enabled=True)
    back = cycle(clock, state_dir, EMPTY_SNAPSHOT)
    assert back not in (off_image, None)
    assert shown_hex(state_dir) == "a00000"


def test_quiet_hours_entry_is_not_delayed(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    flight_image = cycle(clock, state_dir, snapshot(0))
    local = datetime.datetime.fromtimestamp(clock["t"], zoneinfo.ZoneInfo("Europe/Paris"))
    start = (local - datetime.timedelta(hours=1)).strftime("%H:%M")
    end = (local + datetime.timedelta(hours=2)).strftime("%H:%M")
    device_config.save_device_config(
        state_dir, quiet_hours_enabled=True, quiet_hours_start=start, quiet_hours_end=end)
    assert cycle(clock, state_dir, snapshot(1)) != flight_image


def test_battery_empty_is_not_delayed(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    flight_image = cycle(clock, state_dir, snapshot(0))
    set_battery(state_dir, 3000)
    assert cycle(clock, state_dir, snapshot(1)) != flight_image


def test_a_low_battery_still_holds_the_period_with_no_battery_floor(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir, battery_mv=3650)
    first = cycle(clock, state_dir, snapshot(0))
    for step in range(1, 20):
        assert cycle(clock, state_dir, snapshot(step)) == first


# --- poll-state keys exist only while a period is active -----------------


def test_the_period_keys_are_removed_when_the_period_no_longer_applies(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    cycle(clock, state_dir, snapshot(0))
    stored = state_store.load_poll_state(state_dir)
    assert KEY in stored and SIGNATURE_KEY in stored
    # Clearing the saved period restores the default one, which still holds a 5 minute check...
    device_config.save_device_config(state_dir, redraw_interval_s=device_config.CLEAR_REDRAW_INTERVAL)
    cycle(clock, state_dir, snapshot(0))
    stored = state_store.load_poll_state(state_dir)
    assert KEY in stored and SIGNATURE_KEY in stored
    # ...and the keys go once the check is no faster than the default.
    device_config.save_device_config(
        state_dir, wake_interval_s=redraw_policy.DEFAULT_REDRAW_INTERVAL_S)
    cycle(clock, state_dir, snapshot(0))
    stored = state_store.load_poll_state(state_dir)
    assert KEY not in stored and SIGNATURE_KEY not in stored


def test_the_period_keys_survive_a_hold(tmp_path, clock):
    state_dir = str(tmp_path)
    prepare(state_dir)
    cycle(clock, state_dir, snapshot(0))
    device_config.save_device_config(state_dir, display_enabled=False)
    cycle(clock, state_dir, snapshot(0))
    stored = state_store.load_poll_state(state_dir)
    assert KEY in stored and SIGNATURE_KEY in stored


# --- the saved key in device_config.json ---------------------------------


def config_bytes(state_dir):
    with open(device_config.device_config_path(state_dir), "rb") as fh:
        return fh.read()


def test_a_frame_that_never_saved_the_key_keeps_its_file_bytes(tmp_path):
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, theme="white")
    before = config_bytes(state_dir)
    device_config.save_device_config(state_dir, theme="white")
    device_config.save_device_config(state_dir, redraw_interval_s=device_config.CLEAR_REDRAW_INTERVAL)
    assert config_bytes(state_dir) == before
    assert "redraw_interval_s" not in json.loads(before)
    assert device_config.load_device_config(state_dir)["redraw_interval_s"] is None


def test_a_listed_period_is_saved_carried_forward_and_cleared(tmp_path):
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, redraw_interval_s=3600)
    assert device_config.load_device_config(state_dir)["redraw_interval_s"] == 3600
    assert json.loads(config_bytes(state_dir))["redraw_interval_s"] == 3600
    device_config.save_device_config(state_dir, theme="white")
    assert device_config.load_device_config(state_dir)["redraw_interval_s"] == 3600
    device_config.save_device_config(state_dir, redraw_interval_s=device_config.CLEAR_REDRAW_INTERVAL)
    assert device_config.load_device_config(state_dir)["redraw_interval_s"] is None
    assert "redraw_interval_s" not in json.loads(config_bytes(state_dir))


@pytest.mark.parametrize("value", [0, 299, 300, 1000, 43201, 86400, -900, True, 900.0, "3600", [3600]])
def test_an_unlisted_period_raises_before_anything_is_written(tmp_path, value):
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, theme="white")
    before = config_bytes(state_dir)
    with pytest.raises(ValueError):
        device_config.save_device_config(state_dir, redraw_interval_s=value)
    assert config_bytes(state_dir) == before


@pytest.mark.parametrize("stored", [0, 299, 1000, 86400, True, 3600.0, "3600", None, [3600]])
def test_a_bad_stored_period_loads_as_off(tmp_path, stored):
    state_dir = str(tmp_path)
    with open(device_config.device_config_path(state_dir), "w") as fh:
        json.dump({"theme": "white", "redraw_interval_s": stored}, fh)
    assert device_config.load_device_config(state_dir)["redraw_interval_s"] is None
