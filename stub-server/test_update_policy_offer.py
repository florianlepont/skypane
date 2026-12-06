#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The recommended release over the real device server.

A release recorded as the recommended one of a hardware type is offered, at
each frame's own next allowed wake, to every frame of that type that runs an
older build; one frame's completed installation changes nothing for the
others. With no recommended release nothing is offered to anybody.

Each frame's own update settings decide the rest: a frame on automatic
updates follows the recommended release, an "ask me" frame waits for its
owner's accept, a critical release lifts only that wait, and neither quiet
hours nor a low or unknown battery is ever overridden. A paused release
stops being offered at the next poll, to a frame that had acknowledged it
too. The administrator's explicit schedule is judged as before.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from skypane_frame_server import FrameServer  # noqa: E402
from skypane_legacy_registry import write_legacy_registry  # noqa: E402
from skypane_update_fleet import (  # noqa: E402
    frame_headers,
    publish_for_type,
    seed_same_type_frames,
)

from server import device_config, device_policy, hardware  # noqa: E402
from server.firmware import registry as firmware_registry  # noqa: E402

SIM_ENV = {"SKYPANE_SIM_HARDWARE": "1"}
SIM_TYPE = hardware.SIM_CLONE_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"
OTHER = "fw-v1.2.0"
RESPONSE_KEYS = {"firmware", "image_hash", "image_url", "led_enabled", "reset", "sleep_s"}


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYPANE_SIM_HARDWARE", "1")
    return seed_same_type_frames(str(tmp_path), 3)


@pytest.fixture
def server(fleet):
    srv = FrameServer(fleet.live.state_dir, env_overrides=SIM_ENV)
    srv.start()
    yield srv
    srv.stop()


def _poll(server, frame, fw_version=OLD, **kwargs):
    status, doc = server.display(
        frame.token, frame_headers(frame, fw_version, **kwargs))
    assert status == 200, doc
    assert set(doc) == RESPONSE_KEYS
    return doc


def _promote(state_dir, version=NEW):
    sha = publish_for_type(state_dir, version, SIM_TYPE)
    assert firmware_registry.set_recommended(
        state_dir, version, hardware_type=SIM_TYPE) == "recommended"
    return sha


def test_a_promoted_release_reaches_every_frame_of_its_type(fleet, server):
    state_dir = fleet.live.state_dir
    sha = _promote(state_dir)
    frame_a, frame_b, frame_c = fleet.frames

    offer = _poll(server, frame_a)["firmware"]
    assert offer is not None
    assert offer["version"] == NEW
    assert offer["sha256"] == "sha256:" + sha
    registry = firmware_registry.load_registry(state_dir, SIM_TYPE)
    assert offer["size"] == registry["releases"][0]["size"]

    # Frame A installs it and says so: nothing is offered to it any more.
    done = _poll(server, frame_a, NEW, ota_result="installed;" + NEW)
    assert done["firmware"] is None
    firmware_registry.apply_reconcile_all(state_dir)

    # Neither the install nor the reconcile cancels the offer for the others.
    assert _poll(server, frame_b)["firmware"]["version"] == NEW
    assert _poll(server, frame_c)["firmware"]["version"] == NEW


def test_the_live_frame_is_offered_nothing_while_its_type_has_no_pointer(fleet, server):
    _promote(fleet.live.state_dir)
    doc = _poll(server, fleet.live)
    assert doc["firmware"] is None


def _paris_hm(hours_from_now):
    """The saved-zone wall-clock "HH:MM" `hours_from_now` away; a window built
    from two of these always contains "now", however close to midnight.
    """
    shifted = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    return shifted.astimezone(device_policy.QUIET_HOURS_TZ).strftime("%H:%M")


def _write_quiet_hours(frame):
    with open(os.path.join(frame.state_dir, "device_config.json"), "w") as fh:
        json.dump({
            "quiet_hours_enabled": True,
            "quiet_hours_start": _paris_hm(-1), "quiet_hours_end": _paris_hm(+2),
        }, fh)


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def test_no_pointer_offers_nothing_to_any_frame_and_leaves_the_registry_bytes(fleet, server):
    state_dir = fleet.live.state_dir
    original = write_legacy_registry(state_dir)
    registry_file = firmware_registry.registry_path(state_dir)
    publish_for_type(state_dir, NEW, SIM_TYPE)
    sim_file = firmware_registry.registry_path(state_dir, SIM_TYPE)
    sim_original = _read(sim_file)
    assert firmware_registry.load_registry(state_dir)["policy"]["recommended"] is None

    for _ in range(5):
        assert _poll(server, fleet.live, "fw-v1.0.0")["firmware"] is None
        for frame in fleet.frames:
            assert _poll(server, frame)["firmware"] is None
    firmware_registry.apply_reconcile_all(state_dir)

    assert _read(registry_file) == original
    assert _read(sim_file) == sim_original
    # A write of the legacy document must not add the empty policy either.
    assert firmware_registry.schedule_release(state_dir, "fw-v1.0.1", "fw-v1.0.0") == "scheduled"
    assert firmware_registry.cancel_schedule(state_dir) == "cancelled"
    assert _read(registry_file) == original


def test_a_recommended_frame_inside_quiet_hours_is_offered_nothing(fleet, server):
    state_dir = fleet.live.state_dir
    frame = fleet.frames[0]
    _write_quiet_hours(frame)
    baseline = _poll(server, frame)
    assert baseline["firmware"] is None

    _promote(state_dir)
    held = _poll(server, frame)
    assert held["firmware"] is None
    assert abs(held["sleep_s"] - baseline["sleep_s"]) <= 5
    # Another frame of the type, outside quiet hours, is offered it.
    assert _poll(server, fleet.frames[1])["firmware"]["version"] == NEW


def test_the_recommended_release_needs_the_profile_battery_level(fleet, server):
    _promote(fleet.live.state_dir)
    frame = fleet.frames[0]
    assert _poll(server, frame, battery_mv="3650")["firmware"] is None
    assert _poll(server, frame, battery_mv=None)["firmware"] is None
    assert _poll(server, frame, battery_mv="3700")["firmware"]["version"] == NEW


def _ask(frame, accepted=None):
    device_config.save_device_config(
        frame.state_dir, update_mode="ask", update_accepted_version=accepted)


def _raw_config(frame, text):
    with open(os.path.join(frame.state_dir, "device_config.json"), "w") as fh:
        fh.write(text)


def _offered_events(state_dir, frame):
    report = firmware_registry.load_device_report(state_dir)
    events = report["devices"].get(frame.mac, {}).get("events", [])
    return [e for e in events if e["kind"] == "offered"]


def test_the_live_frame_follows_automatic_updates_by_default(fleet, server):
    state_dir = fleet.live.state_dir
    assert _poll(server, fleet.live)["firmware"] is None

    sha = publish_for_type(state_dir, NEW, hardware.LEGACY_KEY)
    assert firmware_registry.set_recommended(state_dir, NEW) == "recommended"
    offer = _poll(server, fleet.live)["firmware"]
    assert offer["version"] == NEW
    assert offer["sha256"] == "sha256:" + sha
    # The promotion of the legacy type never reaches a frame of another type.
    assert _poll(server, fleet.frames[0])["firmware"] is None


def test_an_ask_me_frame_is_offered_nothing_until_its_owner_accepts(fleet, server):
    _promote(fleet.live.state_dir)
    frame = fleet.frames[0]
    _ask(frame)
    assert _poll(server, frame)["firmware"] is None

    _ask(frame, accepted=NEW)
    assert _poll(server, frame)["firmware"]["version"] == NEW


def test_an_acceptance_of_another_version_offers_nothing(fleet, server):
    _promote(fleet.live.state_dir)
    frame = fleet.frames[0]
    _ask(frame, accepted="fw-v1.0.5")
    assert _poll(server, frame)["firmware"] is None
    # The other frames, on automatic, are unaffected by this frame's choice.
    assert _poll(server, fleet.frames[1])["firmware"]["version"] == NEW


def test_a_critical_release_reaches_an_ask_me_frame_without_acceptance(fleet, server):
    state_dir = fleet.live.state_dir
    _promote(state_dir)
    frame = fleet.frames[0]
    _ask(frame)
    assert _poll(server, frame)["firmware"] is None

    assert firmware_registry.set_critical(
        state_dir, NEW, True, hardware_type=SIM_TYPE) == "critical"
    assert _poll(server, frame)["firmware"]["version"] == NEW


def test_a_critical_release_never_passes_quiet_hours_or_a_low_battery(fleet, server):
    state_dir = fleet.live.state_dir
    _promote(state_dir)
    assert firmware_registry.set_critical(
        state_dir, NEW, True, hardware_type=SIM_TYPE) == "critical"
    frame = fleet.frames[0]
    _ask(frame)
    assert _poll(server, frame, battery_mv="3650")["firmware"] is None
    assert _poll(server, frame, battery_mv=None)["firmware"] is None

    device_config.save_device_config(
        frame.state_dir, quiet_hours_enabled=True,
        quiet_hours_start=_paris_hm(-1), quiet_hours_end=_paris_hm(+2))
    assert _poll(server, frame)["firmware"] is None
    device_config.save_device_config(frame.state_dir, quiet_hours_enabled=False)
    assert _poll(server, frame)["firmware"]["version"] == NEW


def test_a_pause_stops_the_offer_to_a_frame_that_acknowledged_it(fleet, server):
    state_dir = fleet.live.state_dir
    _promote(state_dir)
    frame_a, frame_b = fleet.frames[:2]
    assert _poll(server, frame_a)["firmware"]["version"] == NEW
    assert len(_offered_events(state_dir, frame_a)) == 1

    assert firmware_registry.pause_release(
        state_dir, NEW, hardware_type=SIM_TYPE) == "paused"
    assert _poll(server, frame_a)["firmware"] is None
    assert _poll(server, frame_b)["firmware"] is None
    assert len(_offered_events(state_dir, frame_a)) == 1

    assert firmware_registry.resume_release(
        state_dir, NEW, hardware_type=SIM_TYPE) == "resumed"
    assert _poll(server, frame_a)["firmware"]["version"] == NEW
    assert _poll(server, frame_b)["firmware"]["version"] == NEW


def test_an_unrecognised_update_mode_is_never_offered_automatically(fleet, server):
    _promote(fleet.live.state_dir)
    frame = fleet.frames[0]
    _raw_config(frame, json.dumps({"update_mode": "never"}))
    assert _poll(server, frame)["firmware"] is None


def test_an_unreadable_config_reads_as_automatic(fleet, server):
    _promote(fleet.live.state_dir)
    frame = fleet.frames[0]
    _raw_config(frame, "{not json")
    assert _poll(server, frame)["firmware"]["version"] == NEW


def test_the_administrators_schedule_still_reaches_an_ask_me_frame(fleet, server):
    state_dir = fleet.live.state_dir
    _promote(state_dir)
    publish_for_type(state_dir, OTHER, SIM_TYPE)
    assert firmware_registry.schedule_release(
        state_dir, OTHER, OLD, hardware_type=SIM_TYPE) == "scheduled"
    frame = fleet.frames[0]
    _ask(frame)
    device_config.save_device_config(
        frame.state_dir, quiet_hours_enabled=True,
        quiet_hours_start=_paris_hm(-1), quiet_hours_end=_paris_hm(+2))
    offer = _poll(server, frame, battery_mv=None)["firmware"]
    assert offer["version"] == OTHER


def test_the_administrators_schedule_needs_a_known_battery_reading_at_the_level(fleet, server):
    state_dir = fleet.live.state_dir
    publish_for_type(state_dir, OTHER, SIM_TYPE)
    assert firmware_registry.schedule_release(
        state_dir, OTHER, OLD, hardware_type=SIM_TYPE) == "scheduled"
    frame = fleet.frames[0]
    assert _poll(server, frame, battery_mv="3650")["firmware"] is None
    assert _offered_events(state_dir, frame) == []
    assert _poll(server, frame, battery_mv="3700")["firmware"]["version"] == OTHER
    # The recommended path refuses an unknown reading; the schedule does not.
    assert _poll(server, frame, battery_mv="0")["firmware"]["version"] == OTHER
    assert _poll(server, frame, battery_mv=None)["firmware"]["version"] == OTHER


def test_the_administrators_schedule_is_withheld_below_the_level_inside_quiet_hours(
        fleet, server):
    state_dir = fleet.live.state_dir
    publish_for_type(state_dir, OTHER, SIM_TYPE)
    assert firmware_registry.schedule_release(
        state_dir, OTHER, OLD, hardware_type=SIM_TYPE) == "scheduled"
    frame = fleet.frames[0]
    device_config.save_device_config(
        frame.state_dir, quiet_hours_enabled=True,
        quiet_hours_start=_paris_hm(-1), quiet_hours_end=_paris_hm(+2))
    assert _poll(server, frame, battery_mv="3650")["firmware"] is None
    assert _poll(server, frame, battery_mv="3900")["firmware"]["version"] == OTHER
