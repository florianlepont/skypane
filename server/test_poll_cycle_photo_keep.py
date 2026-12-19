# SPDX-License-Identifier: AGPL-3.0-only
"""run_once(photo=True): a frame that shows photos keeps the image it shows.

No ADS-B request, no panel or gallery write, the pipeline heartbeat and the
battery-low latch still advance, and no hold screen replaces the kept image.
"""
import dataclasses
import datetime
import json
import os
import zoneinfo

import pytest

import server.device_config as device_config
import server.hardware as hardware
import server.history_db as history_db
import server.poll_cycle as poll_cycle
import server.state_store as state_store

HERE = os.path.dirname(os.path.abspath(__file__))
GEOFENCE_PATH = os.path.join(os.path.dirname(HERE), "server", "data", "runway3.json")
LEGACY = hardware.get_profile(hardware.LEGACY_KEY)
KEPT_IMAGE = b"\x11" * 4096


def _fixture(name):
    with open(os.path.join(HERE, "fixtures", name)) as fh:
        return json.load(fh)


def _with_thresholds(**battery_fields):
    return dataclasses.replace(LEGACY, battery=dataclasses.replace(LEGACY.battery, **battery_fields))


def _write_battery(state_dir, mv):
    with open(os.path.join(state_dir, "battery_state.json"), "w") as fh:
        json.dump({"battery_mv": mv}, fh)


def _seed_panel(state_dir):
    os.makedirs(state_dir, exist_ok=True)
    path = os.path.join(state_dir, "panel.bin")
    with open(path, "wb") as fh:
        fh.write(KEPT_IMAGE)
    os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    return path


def _panel_fingerprint(path):
    with open(path, "rb") as fh:
        return fh.read(), os.stat(path).st_mtime_ns


def _photo_run(state_dir, profile=None, **kwargs):
    return poll_cycle.run_once(
        snapshot=_fixture("geofence_multi_aircraft.json"), state_dir=state_dir,
        geofence=GEOFENCE_PATH, profile=profile, photo=True, **kwargs)


def _heartbeat(state_dir):
    with history_db.open_db(state_dir) as conn:
        return history_db.get_meta(conn, history_db.META_LAST_PIPELINE_RUN)


def _set_heartbeat(state_dir, value):
    with history_db.open_db(state_dir) as conn:
        history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, value)


def test_the_kept_panel_is_never_rewritten(tmp_path):
    state_dir = str(tmp_path)
    panel = _seed_panel(state_dir)
    before = _panel_fingerprint(panel)
    result = _photo_run(state_dir)
    assert _panel_fingerprint(panel) == before
    assert result["state"] == "photo"
    assert result["panel_changed"] is False
    assert result["flight"] is None
    assert result["event_recorded"] is False
    assert not os.path.isdir(os.path.join(state_dir, "gallery")) or not os.listdir(
        os.path.join(state_dir, "gallery"))


def test_the_result_has_the_same_keys_as_a_plane_cycle(tmp_path):
    plane = poll_cycle.run_once(
        snapshot=_fixture("geofence_multi_aircraft.json"), state_dir=str(tmp_path / "plane"),
        geofence=GEOFENCE_PATH)
    photo = _photo_run(str(tmp_path / "photo"))
    assert photo.keys() == plane.keys()


def test_no_adsb_request_is_made(tmp_path, monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("a frame that shows photos made an ADS-B request")

    monkeypatch.setattr(poll_cycle, "_fetch_standalone", refuse)
    monkeypatch.setattr(poll_cycle, "detect_flight", refuse)
    state_dir = str(tmp_path)
    _seed_panel(state_dir)
    result = poll_cycle.run_once(state_dir=state_dir, geofence=GEOFENCE_PATH, photo=True)
    assert result["state"] == "photo"


def test_the_pipeline_heartbeat_advances(tmp_path):
    state_dir = str(tmp_path)
    _seed_panel(state_dir)
    _set_heartbeat(state_dir, "SENTINEL")
    _photo_run(state_dir)
    beat = _heartbeat(state_dir)
    assert beat not in (None, "SENTINEL")


def test_the_battery_low_latch_follows_the_reading(tmp_path):
    state_dir = str(tmp_path)
    _seed_panel(state_dir)
    _write_battery(state_dir, 3700)
    profile = _with_thresholds(low_mv=3800, low_clear_mv=3900)
    _photo_run(state_dir, profile)
    assert state_store.load_poll_state(state_dir)["battery_low_active"] is True
    _write_battery(state_dir, 4000)
    _photo_run(state_dir, profile)
    assert state_store.load_poll_state(state_dir)["battery_low_active"] is False


def _display_off(state_dir):
    device_config.save_device_config(state_dir, display_enabled=False)
    return None


def _quiet_hours(state_dir):
    local = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Paris"))
    start = (local - datetime.timedelta(hours=1)).strftime("%H:%M")
    end = (local + datetime.timedelta(hours=2)).strftime("%H:%M")
    device_config.save_device_config(
        state_dir, quiet_hours_enabled=True, quiet_hours_start=start, quiet_hours_end=end)
    return None


def _battery_empty(state_dir):
    _write_battery(state_dir, 3700)
    return _with_thresholds(critical_mv=3750, critical_recover_mv=3800)


@pytest.mark.parametrize("arrange, hold", [
    (_display_off, "display_off"), (_quiet_hours, "quiet_hours"), (_battery_empty, "battery_empty")])
def test_the_photo_branch_wins_over_every_hold(tmp_path, arrange, hold):
    control_dir = str(tmp_path / "control")
    os.makedirs(control_dir)
    control = poll_cycle.run_once(
        snapshot=_fixture("geofence_multi_aircraft.json"), state_dir=control_dir,
        geofence=GEOFENCE_PATH, profile=arrange(control_dir))
    assert control["state"] == hold
    state_dir = str(tmp_path / "photo")
    panel = _seed_panel(state_dir)
    profile = arrange(state_dir)
    state = state_store.load_poll_state(state_dir)
    state["hold_state"] = None
    state_store.save_poll_state(state_dir, state)
    before = _panel_fingerprint(panel)
    result = _photo_run(state_dir, profile)
    assert result["state"] == "photo"
    assert _panel_fingerprint(panel) == before
    assert state_store.hold_state(state_store.load_poll_state(state_dir)) is None


def test_a_hold_latch_already_stored_is_left_as_it_was(tmp_path):
    state_dir = str(tmp_path)
    _seed_panel(state_dir)
    state = state_store.load_poll_state(state_dir)
    state["hold_state"] = "display_off"
    state_store.save_poll_state(state_dir, state)
    _photo_run(state_dir)
    assert state_store.load_poll_state(state_dir)["hold_state"] == "display_off"


def test_the_photo_branch_wins_over_the_calibration_screen(tmp_path):
    landscape = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY, {hardware.SIM_ENV_VAR: "1"})
    state_dir = str(tmp_path)
    panel = _seed_panel(state_dir)
    before = _panel_fingerprint(panel)
    result = _photo_run(state_dir, landscape, calibration=True)
    assert result["state"] == "photo"
    assert _panel_fingerprint(panel) == before
    assert poll_cycle.CALIBRATION_STATE_KEY not in state_store.load_poll_state(state_dir)


def test_without_photo_the_cycle_is_unchanged(tmp_path):
    plain = poll_cycle.run_once(
        snapshot=_fixture("geofence_multi_aircraft.json"), state_dir=str(tmp_path / "a"),
        geofence=GEOFENCE_PATH)
    explicit = poll_cycle.run_once(
        snapshot=_fixture("geofence_multi_aircraft.json"), state_dir=str(tmp_path / "b"),
        geofence=GEOFENCE_PATH, photo=False)
    assert plain == explicit
    assert plain["state"] != "photo"
    with open(str(tmp_path / "a" / "panel.bin"), "rb") as fh_a, open(str(tmp_path / "b" / "panel.bin"), "rb") as fh_b:
        assert fh_a.read() == fh_b.read()
