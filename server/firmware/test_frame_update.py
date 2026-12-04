# SPDX-License-Identifier: AGPL-3.0-only
"""The per-frame update state: what one frame runs, how its last
installation ended and what update state it is in, derived from the offer
rules and never from another frame's data.
"""
import dataclasses
import hashlib
import itertools
import json
import re

import pytest

from server import hardware
from server.firmware import frame_update, offer_policy
from server.firmware.frame_update import FrameUpdateState, LastResult
from server.update_settings import OfferSettings

TYPE = hardware.LEGACY_KEY
OTHER_TYPE = "another-type"
BASE_URL = "http://example.org"
NOW = "2026-12-01T12:00:00+00:00"
TARGET = "fw-v1.1.0"
RUNNING = "fw-v1.0.0"
FRAME_A = "frame-a"
FRAME_B = "frame-b"

AUTO = OfferSettings(mode="auto", accepted_version=None, in_quiet_hours=False)
ASK = OfferSettings(mode="ask", accepted_version=None, in_quiet_hours=False)
ASK_ACCEPTED = OfferSettings(mode="ask", accepted_version=TARGET, in_quiet_hours=False)
QUIET = OfferSettings(mode="auto", accepted_version=None, in_quiet_hours=True)


def _sha(version):
    return hashlib.sha256(version.encode()).hexdigest()


def _release(version, notes=(), hardware_type=TYPE):
    return {
        "version": version, "sha256": _sha(version), "size": 1234,
        "released_at": "2026-12-01", "published_at": NOW, "commit": "a" * 40,
        "notes": list(notes), "bench": False, "installed_at": [],
        "hardware_type": hardware_type,
    }


def _pointer(version=TARGET, critical=False, en="Fixes the clock", fr="Corrige l'horloge"):
    return {
        "version": version, "sha256": _sha(version), "set_at": NOW,
        "critical": critical, "summary": {"en": en, "fr": fr},
    }


def _document(recommended=None, paused=None, devices=None, last_result=None,
              schedule=None, floor="fw-v1.0.0", reconciled_seq=0):
    return {
        "schema": 1, "floor_version": floor,
        "releases": [_release(TARGET), _release(RUNNING)],
        "schedule": schedule, "last_outcome": None,
        "reconciled_seq": reconciled_seq,
        "policy": {
            "recommended": recommended, "paused": paused or {},
            "devices": devices or {}, "last_result": last_result or {},
            "breaker": {},
        },
    }


def _event(seq, token, version, kind="result"):
    return {
        "seq": seq, "at": "2026-12-01T10:%02d:00+00:00" % seq, "kind": kind,
        "schedule_id": None, "token": token, "version": version,
    }


def _entry(version=RUNNING, events=(), hardware_type=None):
    entry = {"fw_version": version, "reported_at": NOW, "events": list(events)}
    if hardware_type is not None:
        entry["hardware_type"] = hardware_type
    return entry


def _report(**entries):
    return {"schema": 1, "next_seq": 100, "devices": {
        key.replace("_", "-"): value for key, value in entries.items()}}


def _state(registry, report, device_id=FRAME_A, settings=AUTO):
    return frame_update.frame_update_state(registry, report, device_id, settings, NOW)


# --- Owner states ---------------------------------------------------------------

def test_an_automatic_frame_on_an_older_build_has_a_pending_update():
    state = _state(_document(_pointer()), _report(frame_a=_entry()))
    assert state.owner_state == "pending"
    assert state.target_version == TARGET
    assert state.running_version == RUNNING
    assert state.reported_at == NOW
    assert state.held is None
    assert state.critical is False
    assert state.mode == "auto"
    assert state.reason == "offered"


def test_a_pending_update_in_quiet_hours_is_held():
    state = _state(_document(_pointer()), _report(frame_a=_entry()), settings=QUIET)
    assert state.owner_state == "pending"
    assert state.held == "quiet_hours"
    assert state.reason == "offered"


def test_an_ask_me_frame_that_has_not_accepted_sees_the_update_as_available():
    state = _state(_document(_pointer()), _report(frame_a=_entry()), settings=ASK)
    assert state.owner_state == "available"
    assert state.target_version == TARGET
    assert state.summary_en == "Fixes the clock"
    assert state.summary_fr == "Corrige l'horloge"
    assert state.mode == "ask"
    assert state.accepted_version is None
    assert state.reason == "ask_not_accepted"
    assert state.held is None


def test_accepting_the_version_makes_it_pending():
    state = _state(_document(_pointer()), _report(frame_a=_entry()), settings=ASK_ACCEPTED)
    assert state.owner_state == "pending"
    assert state.accepted_version == TARGET


def test_accepting_another_version_leaves_it_available():
    other = OfferSettings(mode="ask", accepted_version="fw-v1.0.5", in_quiet_hours=False)
    state = _state(_document(_pointer()), _report(frame_a=_entry()), settings=other)
    assert state.owner_state == "available"
    assert state.accepted_version == "fw-v1.0.5"


def test_a_critical_release_for_an_ask_me_frame_that_has_not_accepted_is_critical():
    state = _state(_document(_pointer(critical=True)), _report(frame_a=_entry()), settings=ASK)
    assert state.owner_state == "critical"
    assert state.critical is True
    assert state.target_version == TARGET


def test_a_critical_release_in_quiet_hours_is_held():
    quiet_ask = OfferSettings(mode="ask", accepted_version=None, in_quiet_hours=True)
    state = _state(_document(_pointer(critical=True)), _report(frame_a=_entry()), settings=quiet_ask)
    assert (state.owner_state, state.held) == ("critical", "quiet_hours")


def test_a_critical_release_for_an_automatic_frame_is_pending_and_flagged():
    state = _state(_document(_pointer(critical=True)), _report(frame_a=_entry()))
    assert (state.owner_state, state.critical) == ("pending", True)


def test_an_ask_me_frame_that_accepted_a_critical_release_is_pending():
    state = _state(
        _document(_pointer(critical=True)), _report(frame_a=_entry()), settings=ASK_ACCEPTED)
    assert state.owner_state == "pending"


def test_a_scheduled_install_is_pending_whatever_the_mode_and_is_not_held():
    schedule = {
        "id": "s1", "version": TARGET, "sha256": _sha(TARGET),
        "scheduled_at": NOW, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None, "installed_by": {},
    }
    quiet_ask = OfferSettings(mode="ask", accepted_version=None, in_quiet_hours=True)
    state = _state(_document(schedule=schedule), _report(frame_a=_entry()), settings=quiet_ask)
    assert state.owner_state == "pending"
    assert state.target_version == TARGET
    assert state.held is None


@pytest.mark.parametrize("name,registry,version,reason", [
    ("no pointer", _document(), RUNNING, "no_target"),
    ("paused pointer", _document(_pointer(), paused={
        TARGET: {"by": "admin", "at": NOW, "reason": "admin", "frames": 0, "tokens": []}}),
        RUNNING, "paused"),
    ("below the floor", _document(_pointer(), floor="fw-v1.0.0"), "fw-v0.9.0", "below_floor"),
    ("on the pointer", _document(_pointer()), TARGET, "same_version"),
    ("newer than the pointer", _document(_pointer()), "fw-v1.2.0", "not_newer"),
])
def test_nothing_is_due_for_the_other_cases(name, registry, version, reason):
    state = _state(registry, _report(frame_a=_entry(version)))
    assert state.owner_state == "none", name
    assert state.reason == reason
    assert state.target_version is None
    assert state.held is None


def test_nothing_due_shows_no_summary_or_target():
    state = _state(_document(_pointer()), _report(frame_a=_entry(TARGET)))
    assert (state.target_version, state.summary_en, state.summary_fr) == (None, "", "")
    assert state.critical is False


def test_a_frame_with_three_attempts_is_not_due_and_reports_them():
    registry = _document(_pointer(), devices={TARGET: {FRAME_A: {
        "attempts": 3, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}})
    state = _state(registry, _report(frame_a=_entry()))
    assert state.owner_state == "none"
    assert state.reason == "attempts"
    assert state.attempts_used == 3


def test_attempts_include_the_failures_not_yet_reconciled():
    events = [_event(1, "fail-hash", TARGET), _event(2, "fail-size", TARGET),
              _event(3, "fail-size", "fw-v0.9.9")]
    state = _state(_document(_pointer()), _report(frame_a=_entry(events=events)))
    assert state.attempts_used == 2
    assert state.owner_state == "pending"


def test_attempts_used_is_zero_without_a_target():
    assert _state(_document(), _report(frame_a=_entry())).attempts_used == 0


# --- Last result -----------------------------------------------------------------

def test_a_rollback_reads_as_a_rollback_on_the_tried_version_while_the_old_build_runs():
    registry = _document(_pointer(), last_result={FRAME_A: {
        "kind": "rollback", "version": TARGET, "token": "rollback", "at": "2026-12-01T11:00:00+00:00"}})
    state = _state(registry, _report(frame_a=_entry(RUNNING)))
    assert state.running_version == RUNNING
    assert state.last_result == LastResult("rollback", TARGET, "2026-12-01T11:00:00+00:00")


def test_the_registry_row_wins_over_the_report_events():
    registry = _document(_pointer(), last_result={FRAME_A: {
        "kind": "installed", "version": RUNNING, "token": "installed", "at": "2026-11-30T10:00:00+00:00"}})
    events = [_event(5, "fail-hash", TARGET)]
    state = _state(registry, _report(frame_a=_entry(events=events)))
    assert state.last_result == LastResult("installed", RUNNING, "2026-11-30T10:00:00+00:00")


def test_a_failure_event_without_a_registry_row_reads_as_failed_on_that_version():
    events = [_event(4, "fail-hash", TARGET)]
    state = _state(_document(_pointer()), _report(frame_a=_entry(events=events)))
    assert state.last_result == LastResult("failed", TARGET, "2026-12-01T10:04:00+00:00")
    assert state.running_version == RUNNING


def test_a_rollback_event_reads_as_a_rollback():
    events = [_event(4, "rollback", TARGET)]
    state = _state(_document(_pointer()), _report(frame_a=_entry(events=events)))
    assert state.last_result.kind == "rollback"


def test_the_newest_installation_or_failure_event_decides():
    events = [
        _event(1, "fail-hash", TARGET), _event(2, "installed", TARGET),
        _event(3, "trial", TARGET), _event(4, "deferred-battery", TARGET),
        _event(5, "offered", TARGET, kind="offered"),
    ]
    state = _state(_document(_pointer()), _report(frame_a=_entry(TARGET, events)))
    assert state.last_result == LastResult("installed", TARGET, "2026-12-01T10:02:00+00:00")


def test_a_frame_with_only_trial_events_has_no_last_result():
    events = [_event(1, "trial", TARGET), _event(2, "deferred-battery", TARGET)]
    state = _state(_document(_pointer()), _report(frame_a=_entry(events=events)))
    assert state.last_result is None


def test_a_failure_without_a_version_is_not_a_last_result():
    events = [_event(1, "fail-hash", None)]
    assert _state(_document(_pointer()), _report(frame_a=_entry(events=events))).last_result is None


# --- Unknown frames --------------------------------------------------------------

def test_a_none_device_id_has_no_running_version_and_nothing_due():
    state = frame_update.frame_update_state(
        _document(_pointer()), _report(frame_a=_entry()), None, AUTO, NOW)
    assert state.running_version is None
    assert state.reported_at is None
    assert state.owner_state == "none"
    assert state.last_result is None
    assert state.attempts_used == 0


def test_a_frame_missing_from_the_report_is_not_due_anything():
    state = _state(_document(_pointer()), _report(frame_a=_entry()), device_id="nobody")
    assert (state.running_version, state.owner_state) == (None, "none")


# --- One frame never changes another -----------------------------------------------

def test_another_frames_install_and_failures_never_change_a_frames_state():
    registry = _document(_pointer())
    before = _state(registry, _report(frame_b=_entry()), FRAME_B)
    events = [_event(1, "fail-hash", TARGET), _event(2, "fail-size", TARGET),
              _event(3, "installed", TARGET)]
    busy_registry = _document(
        _pointer(), devices={TARGET: {FRAME_A: {
            "attempts": 3, "last_token": "fail-size", "last_at": NOW,
            "installed_at": NOW}}},
        last_result={FRAME_A: {
            "kind": "installed", "version": TARGET, "token": "installed", "at": NOW}})
    report = _report(frame_a=_entry(TARGET, events), frame_b=_entry())
    after = _state(busy_registry, report, FRAME_B)
    assert after == before
    assert after.last_result is None
    assert after.attempts_used == 0
    assert after.owner_state == "pending"


def test_a_frames_settings_are_its_own():
    registry = _document(_pointer())
    report = _report(frame_a=_entry(), frame_b=_entry())
    assert _state(registry, report, FRAME_A, ASK).owner_state == "available"
    assert _state(registry, report, FRAME_B, AUTO).owner_state == "pending"


# --- Same rules as the device server -------------------------------------------------

def test_the_state_agrees_with_the_offer_rule_over_a_table_of_frames():
    pointers = [None, _pointer(), _pointer(critical=True)]
    versions = [None, "garbage", "fw-v0.9.0", RUNNING, TARGET, "fw-v1.2.0"]
    settings_list = [AUTO, ASK, ASK_ACCEPTED, QUIET]
    for pointer, version, settings in itertools.product(pointers, versions, settings_list):
        registry = _document(pointer)
        entry = None if version is None else _entry(version)
        report = {"schema": 1, "next_seq": 1, "devices": {} if entry is None else {FRAME_A: entry}}
        state = _state(registry, report, settings=settings)
        decision = offer_policy.decide_offer(offer_policy.OfferInputs(
            registry=registry, hardware_type=TYPE, device_id=FRAME_A,
            device_entry=entry, now=NOW, base_url=BASE_URL, battery_mv=3900,
            in_quiet_hours=settings.in_quiet_hours, update_mode=settings.mode,
            accepted_version=settings.accepted_version))
        due = decision.offer is not None or decision.reason == "quiet_hours"
        assert (state.owner_state in ("pending", "critical")) == due, (pointer, version, settings)
        assert (state.held == "quiet_hours") == (decision.reason == "quiet_hours")
        if decision.reason == "ask_not_accepted":
            assert state.owner_state == "available"


# --- No postponement -------------------------------------------------------------------

def test_there_is_no_postponed_state_or_field():
    assert frame_update.OWNER_STATES == ("none", "available", "pending", "critical")
    names = {field.name for field in dataclasses.fields(FrameUpdateState)}
    assert not {name for name in names if "postpone" in name}
    assert not {field.name for field in dataclasses.fields(frame_update.FrameRow)
                if "postpone" in field.name}


# --- Administrator rows ---------------------------------------------------------------------

def test_frame_rows_list_the_frames_of_the_type_sorted_with_their_own_facts():
    registry = _document(_pointer(), devices={TARGET: {"frame-c": {
        "attempts": 3, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}})
    report = _report(
        frame_c=_entry(hardware_type=TYPE),
        frame_a=_entry(TARGET),
        frame_b=_entry(RUNNING),
        frame_x=_entry(hardware_type=OTHER_TYPE),
        frame_u=_entry(hardware_type="unresolved"),
    )
    settings = {"frame-b": ASK, "frame-c": AUTO}
    rows = frame_update.frame_rows(registry, report, settings, NOW)
    assert [row.device_id for row in rows] == ["frame-a", "frame-b", "frame-c"]
    by_id = {row.device_id: row for row in rows}
    assert by_id["frame-a"].reason == "same_version"
    assert by_id["frame-a"].mode == "auto"
    assert by_id["frame-b"].reason == "ask_not_accepted"
    assert by_id["frame-b"].mode == "ask"
    assert by_id["frame-b"].running_version == RUNNING
    assert by_id["frame-b"].attempts_used == 0
    assert by_id["frame-c"].reason == "attempts"
    assert by_id["frame-c"].attempts_used == 3
    assert by_id["frame-c"].reported_at == NOW


def test_a_row_carries_the_accepted_version_and_the_last_result():
    registry = _document(_pointer(), last_result={"frame-a": {
        "kind": "failed", "version": TARGET, "token": "fail-hash", "at": NOW}})
    report = _report(frame_a=_entry())
    settings = {"frame-a": ASK_ACCEPTED}
    (row,) = frame_update.frame_rows(registry, report, settings, NOW)
    assert row.accepted_version == TARGET
    assert row.last_result == LastResult("failed", TARGET, NOW)


def test_a_frame_without_stored_settings_reads_as_automatic():
    (row,) = frame_update.frame_rows(_document(_pointer()), _report(frame_a=_entry()), {}, NOW)
    assert (row.mode, row.accepted_version, row.reason) == ("auto", None, "offered")


def test_no_frames_of_the_type_gives_no_rows():
    report = _report(frame_x=_entry(hardware_type=OTHER_TYPE))
    assert frame_update.frame_rows(_document(_pointer()), report, {}, NOW) == []


def test_a_non_legacy_document_lists_only_its_own_frames():
    registry = _document(_pointer())
    registry["hardware_type"] = OTHER_TYPE
    for release in registry["releases"]:
        release["hardware_type"] = OTHER_TYPE
    report = _report(frame_x=_entry(hardware_type=OTHER_TYPE), frame_a=_entry())
    rows = frame_update.frame_rows(registry, report, {}, NOW)
    assert [row.device_id for row in rows] == ["frame-x"]


def test_the_state_is_plain_data_that_serialises():
    state = _state(_document(_pointer()), _report(frame_a=_entry()))
    text = json.dumps(dataclasses.asdict(state))
    assert not re.search(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}", text)
