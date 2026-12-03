# SPDX-License-Identifier: AGPL-3.0-only
"""companion/firmware_frames.py: one frame's update facts for its owner and
one row per frame of a type for an administrator, built from a seeded
fleet.db, a real release registry and a device report. The MAC address of a
frame stays inside the lookup helper: no returned value carries it, a token
or another frame's data.
"""
import json
import os
import re

import pytest

from skypane_two_device_fleet import seed_two_device_fleet
from skypane_update_fleet import publish_for_type

from companion import device_scope, firmware_frames, prefs
from server import atomic_io, device_config, hardware
from server.firmware import registry as firmware_registry

SIM_TYPE = hardware.SIM_CLONE_KEY
NOW = "2026-12-01T12:00:00+00:00"
OLD = "fw-v1.0.7"
MID = "fw-v1.1.0"
TARGET = "fw-v1.2.0"
A_FAILED_ON = "fw-v1.1.9"
MAC_PATTERN = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")


@pytest.fixture(autouse=True)
def _sim_hardware_and_language(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    prefs.set_request_prefs(None)
    yield
    prefs.set_request_prefs(None)


def _event(seq, token, version):
    return {
        "seq": seq, "at": "2026-12-01T10:%02d:00+00:00" % seq, "kind": "result",
        "schedule_id": None, "token": token, "version": version,
    }


def _write_report(state_dir, entries):
    path = firmware_registry.device_report_path(state_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    document = {"schema": 1, "next_seq": 50, "devices": entries}
    atomic_io.atomic_write(path, json.dumps(document))


def _entry(version, events=(), hardware_type=SIM_TYPE):
    return {
        "fw_version": version, "reported_at": NOW, "events": list(events),
        "hardware_type": hardware_type,
    }


def _set_notes(state_dir, version, notes):
    path = firmware_registry.registry_path(state_dir, SIM_TYPE)
    with open(path) as fh:
        document = json.load(fh)
    for release in document["releases"]:
        if release["version"] == version:
            release["notes"] = notes
    atomic_io.atomic_write(path, json.dumps(document))


@pytest.fixture
def rig(tmp_path):
    """Two frames of one simulated type (and a landscape one of another),
    a recommended release, and a report where frame A runs an old build and
    failed an installation while frame B runs a newer one.
    """
    state_dir = str(tmp_path / "state")
    os.makedirs(state_dir)
    fleet = seed_two_device_fleet(state_dir, with_landscape=True)
    for version in (MID, TARGET):
        publish_for_type(state_dir, version, SIM_TYPE)
    outcome = firmware_registry.set_recommended(
        state_dir, TARGET, now=NOW, hardware_type=SIM_TYPE,
        summary_en="Fixes the clock", summary_fr="Corrige l'horloge")
    assert outcome == "recommended"
    _write_report(state_dir, {
        fleet.dev_a.mac: _entry(OLD, [_event(1, "fail-hash", A_FAILED_ON)]),
        fleet.dev_b.mac: _entry(MID),
    })
    ctx = {"state_dir": state_dir, "root_state_dir": state_dir, "now": NOW}
    devices = {d.id: d for d in device_scope.load_devices(state_dir)}
    return ctx, fleet, devices


# --- frame_mac ---------------------------------------------------------------------------

def test_frame_mac_is_the_registered_address_of_the_frame(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    assert firmware_frames.frame_mac(root, devices[fleet.dev_a.id]) == fleet.dev_a.mac
    assert firmware_frames.frame_mac(root, devices[fleet.dev_b.id]) == fleet.dev_b.mac


def test_frame_mac_is_none_for_the_synthetic_live_frame(tmp_path):
    root = str(tmp_path)
    live = device_scope.live_device(root)
    assert live.id == device_scope.LIVE_ID
    assert firmware_frames.frame_mac(root, live) is None


def test_frame_mac_is_none_for_a_frame_without_a_row(rig):
    ctx, fleet, devices = rig
    ghost = devices[fleet.dev_a.id]._replace(id="not-in-the-fleet")
    assert firmware_frames.frame_mac(ctx["root_state_dir"], ghost) is None


def test_frame_mac_is_none_for_an_unreadable_fleet_database(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    with open(os.path.join(root, "fleet.db"), "wb") as fh:
        fh.write(b"this is not a database" * 200)
    for suffix in ("-wal", "-shm"):
        if os.path.exists(os.path.join(root, "fleet.db" + suffix)):
            os.remove(os.path.join(root, "fleet.db" + suffix))
    assert firmware_frames.frame_mac(root, devices[fleet.dev_a.id]) is None


# --- frame_update_for -----------------------------------------------------------------------

def test_a_frames_facts_are_its_own(rig):
    ctx, fleet, devices = rig
    facts_a = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    facts_b = firmware_frames.frame_update_for(ctx, devices[fleet.dev_b.id])
    assert facts_a["running_version"] == OLD
    assert facts_a["last_result"] == {
        "kind": "failed", "version": A_FAILED_ON, "at": "2026-12-01T10:01:00+00:00"}
    assert facts_a["owner_state"] == "pending"
    assert facts_a["target_version"] == TARGET
    assert facts_a["attempts_used"] == 0
    assert facts_b["running_version"] == MID
    assert facts_b["last_result"] is None
    assert facts_b["owner_state"] == "pending"
    assert facts_b["reported_at"] == NOW
    assert facts_b["mode"] == "auto"


def test_a_frame_that_never_reported_has_nothing_due(rig):
    ctx, fleet, devices = rig
    _write_report(ctx["root_state_dir"], {})
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert facts["running_version"] is None
    assert facts["owner_state"] == "none"
    assert facts["last_result"] is None


def test_the_synthetic_live_frame_has_nothing_due(tmp_path):
    root = str(tmp_path)
    ctx = {"state_dir": root, "root_state_dir": root, "now": NOW}
    facts = firmware_frames.frame_update_for(ctx, device_scope.live_device(root))
    assert (facts["running_version"], facts["owner_state"]) == (None, "none")


def test_an_ask_me_frame_sees_the_release_as_available_until_its_owner_accepts(rig):
    ctx, fleet, devices = rig
    frame = devices[fleet.dev_b.id]
    device_config.save_device_config(frame.state_dir, update_mode="ask")
    before = firmware_frames.frame_update_for(ctx, frame)
    assert (before["owner_state"], before["mode"]) == ("available", "ask")
    device_config.save_device_config(frame.state_dir, update_accepted_version=TARGET)
    after = firmware_frames.frame_update_for(ctx, frame)
    assert after["owner_state"] == "pending"
    assert after["accepted_version"] == TARGET
    other = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert other["mode"] == "auto"


def test_the_summary_follows_the_request_language(rig):
    ctx, fleet, devices = rig
    frame = devices[fleet.dev_a.id]
    prefs.set_request_prefs("fr")
    assert firmware_frames.frame_update_for(ctx, frame)["summary"] == "Corrige l'horloge"
    prefs.set_request_prefs("en")
    assert firmware_frames.frame_update_for(ctx, frame)["summary"] == "Fixes the clock"
    prefs.set_request_prefs(None)
    assert firmware_frames.frame_update_for(ctx, frame)["summary"] == "Fixes the clock"


def test_a_french_request_falls_back_to_the_english_summary(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    firmware_registry.set_recommended(
        root, TARGET, now=NOW, hardware_type=SIM_TYPE, summary_en="English only", summary_fr="")
    prefs.set_request_prefs("fr")
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert facts["summary"] == "English only"


def test_with_no_summary_the_first_release_note_is_used(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    firmware_registry.set_recommended(root, TARGET, now=NOW, hardware_type=SIM_TYPE)
    _set_notes(root, TARGET, ["fix: the clock", "chore: tidy"])
    for lang in ("fr", "en"):
        prefs.set_request_prefs(lang)
        facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
        assert facts["summary"] == "fix: the clock"


def test_with_no_summary_and_no_note_the_summary_is_empty(rig):
    ctx, fleet, devices = rig
    firmware_registry.set_recommended(
        ctx["root_state_dir"], TARGET, now=NOW, hardware_type=SIM_TYPE)
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert facts["summary"] == ""


def test_nothing_due_has_no_summary(rig):
    ctx, fleet, devices = rig
    _write_report(ctx["root_state_dir"], {fleet.dev_a.mac: _entry(TARGET)})
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert (facts["owner_state"], facts["target_version"], facts["summary"]) == ("none", None, "")


def test_a_type_that_is_not_usable_here_has_nothing_due(rig, monkeypatch):
    ctx, fleet, devices = rig
    monkeypatch.delenv(hardware.SIM_ENV_VAR)
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert facts["owner_state"] == "none"


def test_a_missing_registry_and_report_read_as_nothing_due(tmp_path):
    state_dir = str(tmp_path / "state")
    os.makedirs(state_dir)
    with_fleet = seed_two_device_fleet(state_dir)
    ctx = {"state_dir": state_dir, "root_state_dir": state_dir, "now": NOW}
    device = {d.id: d for d in device_scope.load_devices(state_dir)}[with_fleet.dev_a.id]
    facts = firmware_frames.frame_update_for(ctx, device)
    assert (facts["running_version"], facts["owner_state"]) == (None, "none")


def test_the_registry_is_read_from_the_root_not_the_frames_own_directory(rig):
    ctx, fleet, devices = rig
    frame = devices[fleet.dev_b.id]
    assert frame.state_dir != ctx["root_state_dir"]
    narrowed = dict(ctx, state_dir=frame.state_dir)
    assert firmware_frames.frame_update_for(narrowed, frame)["running_version"] == MID


# --- nothing private reaches a view model ---------------------------------------------------------

def test_no_frame_fact_carries_a_mac_token_or_another_frames_data(rig):
    ctx, fleet, devices = rig
    facts_b = json.dumps(firmware_frames.frame_update_for(ctx, devices[fleet.dev_b.id]))
    assert not MAC_PATTERN.search(facts_b)
    for private in (fleet.dev_a.mac, fleet.dev_b.mac, fleet.dev_a.token, fleet.dev_b.token,
                    fleet.dev_a.secret_hex, OLD, A_FAILED_ON):
        assert private not in facts_b
    facts_a = json.dumps(firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id]))
    assert not MAC_PATTERN.search(facts_a)
    assert fleet.dev_b.mac not in facts_a
    assert MID not in facts_a


def test_a_frames_facts_have_no_identifier_key(rig):
    ctx, fleet, devices = rig
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_a.id])
    assert not {"device_id", "mac", "token"} & set(facts)


def test_a_last_result_read_from_the_registry_stays_mac_free(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    path = firmware_registry.registry_path(root, SIM_TYPE)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["last_result"] = {fleet.dev_b.mac: {
        "kind": "rollback", "version": TARGET, "token": "rollback", "at": NOW}}
    atomic_io.atomic_write(path, json.dumps(document))
    facts = firmware_frames.frame_update_for(ctx, devices[fleet.dev_b.id])
    assert facts["last_result"] == {"kind": "rollback", "version": TARGET, "at": NOW}
    assert facts["running_version"] == MID
    assert not MAC_PATTERN.search(json.dumps(facts))


# --- type_rows_for -------------------------------------------------------------------------------------

def test_one_row_per_frame_of_the_type_keyed_by_the_companion_id(rig):
    ctx, fleet, devices = rig
    rows = firmware_frames.type_rows_for(ctx, SIM_TYPE)
    assert [row["id"] for row in rows] == [fleet.dev_a.id, fleet.dev_b.id]
    assert [row["name"] for row in rows] == ["sim-1", "sim-2"]
    by_id = {row["id"]: row for row in rows}
    assert by_id[fleet.dev_a.id]["running_version"] == OLD
    assert by_id[fleet.dev_a.id]["last_result"] == {
        "kind": "failed", "version": A_FAILED_ON, "at": "2026-12-01T10:01:00+00:00"}
    assert by_id[fleet.dev_b.id]["running_version"] == MID
    assert by_id[fleet.dev_b.id]["last_result"] is None
    assert by_id[fleet.dev_b.id]["reason"] == "offered"
    assert by_id[fleet.dev_b.id]["attempts_used"] == 0
    assert by_id[fleet.dev_b.id]["mode"] == "auto"


def test_rows_leave_out_frames_of_other_types(rig):
    ctx, fleet, devices = rig
    ids = {row["id"] for row in firmware_frames.type_rows_for(ctx, SIM_TYPE)}
    assert fleet.landscape.id not in ids
    assert fleet.live.id not in ids
    landscape = firmware_frames.type_rows_for(ctx, fleet.landscape.hardware_type)
    assert [row["id"] for row in landscape] == [fleet.landscape.id]


def test_a_row_shows_that_frames_mode_and_accepted_version(rig):
    ctx, fleet, devices = rig
    frame = devices[fleet.dev_b.id]
    device_config.save_device_config(
        frame.state_dir, update_mode="ask", update_accepted_version=TARGET)
    by_id = {row["id"]: row for row in firmware_frames.type_rows_for(ctx, SIM_TYPE)}
    assert by_id[fleet.dev_b.id]["mode"] == "ask"
    assert by_id[fleet.dev_b.id]["accepted_version"] == TARGET
    assert by_id[fleet.dev_a.id]["mode"] == "auto"
    assert by_id[fleet.dev_a.id]["accepted_version"] is None


def test_a_frame_that_never_reported_still_has_a_row(rig):
    ctx, fleet, devices = rig
    _write_report(ctx["root_state_dir"], {fleet.dev_a.mac: _entry(OLD)})
    by_id = {row["id"]: row for row in firmware_frames.type_rows_for(ctx, SIM_TYPE)}
    assert by_id[fleet.dev_b.id]["running_version"] is None
    assert by_id[fleet.dev_b.id]["reported_at"] is None


def test_the_attempts_of_one_frame_are_not_the_others(rig):
    ctx, fleet, devices = rig
    root = ctx["root_state_dir"]
    path = firmware_registry.registry_path(root, SIM_TYPE)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"] = {TARGET: {fleet.dev_a.mac: {
        "attempts": 3, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}}
    atomic_io.atomic_write(path, json.dumps(document))
    by_id = {row["id"]: row for row in firmware_frames.type_rows_for(ctx, SIM_TYPE)}
    assert by_id[fleet.dev_a.id]["attempts_used"] == 3
    assert by_id[fleet.dev_a.id]["reason"] == "attempts"
    assert by_id[fleet.dev_b.id]["attempts_used"] == 0
    assert by_id[fleet.dev_b.id]["reason"] == "offered"


def test_no_row_carries_a_mac_a_token_or_a_key_that_names_one(rig):
    ctx, fleet, devices = rig
    rows = firmware_frames.type_rows_for(ctx, SIM_TYPE)
    text = json.dumps(rows)
    assert not MAC_PATTERN.search(text)
    for private in (fleet.dev_a.mac, fleet.dev_b.mac, fleet.dev_a.token, fleet.dev_b.token):
        assert private not in text
    for row in rows:
        assert not {"device_id", "mac", "token"} & set(row)


def test_a_type_with_no_frames_has_no_rows(rig):
    ctx, fleet, devices = rig
    assert firmware_frames.type_rows_for(ctx, "no-such-type") == []
