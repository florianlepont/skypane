# SPDX-License-Identifier: AGPL-3.0-only
"""Failure accounting per frame and release, and the early-failure breaker,
over the pure reconcile function and the locked wrapper around it.

Every document here is built whole and passed in; the only file the tests
touch is the registry of the wrapper tests, inside `tmp_path`.
"""
import copy
import json
import os

import pytest

from server import hardware
from server.firmware import offer_policy
from server.firmware import registry as registry_mod
from server.firmware.offer import (
    BREAKER_DISTINCT_FRAMES,
    BREAKER_EARLY_WINDOW_S,
    compute_offer,
    reconcile,
)

TYPE = hardware.LEGACY_KEY
RUNNING = "fw-v1.0.0"
TARGET = "fw-v1.1.0"
OTHER = "fw-v1.2.0"
PROMOTED = "2026-12-01T12:00:00+00:00"
NOW = "2026-12-01T13:00:00+00:00"
LATER = "2026-12-01T14:00:00+00:00"
BASE_URL = "https://example.test"
FRAME_A = "aa:bb:cc:dd:ee:01"
FRAME_B = "aa:bb:cc:dd:ee:02"
FRAME_C = "aa:bb:cc:dd:ee:03"
EARLY = "2026-12-02T12:00:00+00:00"
INSIDE_EDGE = "2026-12-04T11:59:59+00:00"
WINDOW_END = "2026-12-04T12:00:00+00:00"
LATE = "2026-12-04T13:00:00+00:00"
AFTER_ALL = "2026-12-05T00:00:00+00:00"


def _release(version):
    sha = (version[-1] * 64)[:64]
    return {
        "version": version, "sha256": sha, "size": 10, "released_at": "2026-12-01",
        "published_at": PROMOTED, "commit": "d" * 40, "notes": [], "bench": False,
        "installed_at": [], "hardware_type": TYPE,
    }


def _policy(recommended=None):
    return {
        "recommended": recommended, "paused": {}, "devices": {},
        "last_result": {}, "breaker": {},
    }


def _pointer(version=TARGET, set_at=PROMOTED):
    return {
        "version": version, "sha256": (version[-1] * 64)[:64], "set_at": set_at,
        "critical": False, "summary": None,
    }


def _doc(schedule=None, pointer=None, versions=(TARGET, OTHER)):
    return {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [_release(v) for v in versions],
        "schedule": schedule, "last_outcome": None, "reconciled_seq": 0,
        "policy": _policy(pointer),
    }


def _schedule(version=TARGET, installed_by=None, scheduled_at=PROMOTED):
    return {
        "id": "sched1", "version": version, "sha256": (version[-1] * 64)[:64],
        "scheduled_at": scheduled_at, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None, "installed_by": installed_by or {},
    }


def _event(seq, token, version=TARGET, schedule_id=None, at=NOW, kind="result"):
    return {
        "seq": seq, "at": at, "kind": kind, "schedule_id": schedule_id,
        "token": token, "version": version,
    }


def _report(frames):
    """frames: {device_id: (fw_version, [events])}"""
    events = [e for _, evs in frames.values() for e in evs]
    return {
        "schema": 1, "next_seq": max((e["seq"] for e in events), default=0) + 1,
        "devices": {
            device_id: {"fw_version": fw, "reported_at": NOW, "events": list(evs)}
            for device_id, (fw, evs) in frames.items()
        },
    }


def _fails(first_seq, count, token="fail-hash", version=TARGET, schedule_id=None, at=NOW):
    return [
        _event(first_seq + i, token, version, schedule_id, at) for i in range(count)
    ]


def _row(doc, version, device_id):
    return doc["policy"]["devices"].get(version, {}).get(device_id)


def _offered(doc, report, device_id):
    entry = report["devices"][device_id]
    return compute_offer(doc, entry, False, BASE_URL, device_id=device_id)


# --- Schedule: attempts are per frame ---------------------------------------

def test_one_frame_failing_three_times_exhausts_only_that_frame():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_A: (RUNNING, _fails(1, 3, schedule_id="sched1")),
        FRAME_B: (RUNNING, []),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert _row(new, TARGET, FRAME_A)["attempts"] == 3
    assert _row(new, TARGET, FRAME_B) is None
    assert _offered(new, report, FRAME_A) is None
    assert _offered(new, report, FRAME_B)["version"] == TARGET
    assert new["schedule"]["state"] == "scheduled"
    assert [o for o in outcomes if o[0] == "failed"] == []


def test_a_single_frame_schedule_still_fails_after_the_third_failure():
    doc = _doc(schedule=_schedule())
    report = _report({FRAME_A: (RUNNING, _fails(1, 3, schedule_id="sched1"))})
    new, outcomes = reconcile(doc, report, LATER)
    assert new["schedule"]["state"] == "failed"
    assert new["schedule"]["failed_at"] == LATER
    assert new["last_outcome"] == {
        "kind": "failed", "version": TARGET, "back_on": RUNNING, "at": LATER}
    assert outcomes == [("failed", TARGET, RUNNING)]


def test_the_schedule_counters_stay_informational_and_never_fail_it_alone():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_A: (RUNNING, _fails(1, 2, schedule_id="sched1", at=LATE)),
        FRAME_B: (RUNNING, _fails(3, 2, token="rollback", schedule_id="sched1", at=LATE)),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert new["schedule"]["attempts"] == 4
    assert new["schedule"]["last_result"] == "rollback"
    assert new["schedule"]["state"] == "scheduled"
    assert outcomes == []


def test_an_earlier_install_does_not_stop_a_later_frame_from_failing_the_schedule():
    doc = _doc(schedule=_schedule(installed_by={FRAME_A: PROMOTED}))
    report = _report({
        FRAME_A: (TARGET, []),
        FRAME_B: (RUNNING, _fails(1, 3, schedule_id="sched1")),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert new["schedule"]["state"] == "failed"
    assert outcomes == [("failed", TARGET, RUNNING)]


def test_an_install_and_an_exhaustion_in_one_batch_clear_the_schedule_and_report_both():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_A: (TARGET, [_event(1, "installed", schedule_id="sched1")]),
        FRAME_B: (RUNNING, _fails(2, 3, schedule_id="sched1")),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert new["schedule"] is None
    assert ("installed", TARGET, None) in outcomes
    assert ("failed", TARGET, RUNNING) in outcomes


def test_a_schedule_stays_while_a_frame_that_never_failed_is_still_due():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_A: (TARGET, [_event(1, "installed", schedule_id="sched1")]),
        FRAME_B: (RUNNING, _fails(2, 3, schedule_id="sched1")),
        FRAME_C: (RUNNING, []),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert new["schedule"] is not None and new["schedule"]["state"] == "scheduled"
    assert [o for o in outcomes if o[0] == "failed"] == []
    assert _offered(new, report, FRAME_C)["version"] == TARGET


def test_a_frame_exhausted_in_an_earlier_batch_does_not_hold_the_schedule_open():
    doc = _doc(schedule=_schedule())
    first = _report({
        FRAME_A: (RUNNING, _fails(1, 3, schedule_id="sched1")),
        FRAME_B: (RUNNING, []),
    })
    after_a, _ = reconcile(doc, first, NOW)
    second = _report({
        FRAME_A: (RUNNING, _fails(1, 3, schedule_id="sched1")),
        FRAME_B: (TARGET, [_event(4, "installed", schedule_id="sched1")]),
    })
    after_b, outcomes = reconcile(after_a, second, LATER)
    assert after_b["schedule"] is None
    assert outcomes == [("installed", TARGET, None)]


# --- compute_offer: type-wide without a device id, per frame with one --------

def test_compute_offer_without_a_device_id_keeps_the_type_wide_attempts():
    doc = _doc(schedule=_schedule())
    doc["schedule"]["attempts"] = 3
    entry = {"fw_version": RUNNING, "events": []}
    assert compute_offer(doc, entry, False, BASE_URL) is None
    assert compute_offer(doc, entry, False, BASE_URL, device_id=FRAME_A) is not None


def test_compute_offer_with_a_device_id_adds_the_frames_unreconciled_tail():
    doc = _doc(schedule=_schedule())
    doc["policy"]["devices"][TARGET] = {FRAME_A: {
        "attempts": 2, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}
    tail = {"fw_version": RUNNING, "events": _fails(1, 1, schedule_id="sched1")}
    assert compute_offer(doc, tail, False, BASE_URL, device_id=FRAME_A) is None
    assert compute_offer(doc, tail, False, BASE_URL, device_id=FRAME_B) is not None
    no_tail = {"fw_version": RUNNING, "events": []}
    assert compute_offer(doc, no_tail, False, BASE_URL, device_id=FRAME_A) is not None


def test_another_frames_rows_never_reach_this_frames_schedule_decision():
    doc = _doc(schedule=_schedule())
    doc["policy"]["devices"][TARGET] = {FRAME_B: {
        "attempts": 3, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}
    entry = {"fw_version": RUNNING, "events": []}
    assert compute_offer(doc, entry, False, BASE_URL, device_id=FRAME_A) is not None
    assert compute_offer(doc, entry, False, BASE_URL, device_id=FRAME_B) is None


def _byos_style_rules(registry, entry, battery_low_active, base_url):
    offer = compute_offer(registry, entry, battery_low_active, base_url)
    return offer, ("offered" if offer is not None else "no_target")


def test_an_injected_schedule_rule_set_still_judges_each_frame_by_its_own_attempts():
    doc = _doc(schedule=_schedule())
    doc["schedule"]["attempts"] = 3
    doc["policy"]["devices"][TARGET] = {FRAME_A: {
        "attempts": 3, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}
    for device_id, expected in ((FRAME_A, None), (FRAME_B, "offered")):
        inputs = offer_policy.OfferInputs(
            registry=doc, hardware_type=TYPE, device_id=device_id,
            device_entry={"fw_version": RUNNING, "events": []}, now=NOW,
            base_url=BASE_URL)
        decision = offer_policy.decide_offer(inputs, _byos_style_rules)
        if expected is None:
            assert decision.offer is None
        else:
            assert decision.offer is not None and decision.offer["version"] == TARGET


# --- Recommended release: per-frame rows, last results ------------------------

def test_a_failure_on_the_recommended_release_is_recorded_for_that_frame_only():
    doc = _doc(pointer=_pointer())
    report = _report({
        FRAME_A: (RUNNING, [_event(1, "fail-download"), _event(2, "fail-hash", at=LATER)]),
        FRAME_B: (RUNNING, []),
    })
    new, outcomes = reconcile(doc, report, LATER)
    assert _row(new, TARGET, FRAME_A) == {
        "attempts": 2, "last_token": "fail-hash", "last_at": LATER, "installed_at": None}
    assert _row(new, TARGET, FRAME_B) is None
    assert new["policy"]["last_result"] == {FRAME_A: {
        "kind": "failed", "version": TARGET, "token": "fail-hash", "at": LATER}}
    assert outcomes == []
    assert new["schedule"] is None


def test_a_rollback_is_recorded_with_the_rollback_kind():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, [_event(1, "rollback")])})
    new, _ = reconcile(doc, report, LATER)
    assert new["policy"]["last_result"][FRAME_A]["kind"] == "rollback"
    assert new["policy"]["last_result"][FRAME_A]["token"] == "rollback"
    assert new["last_outcome"]["kind"] == "rollback"


def test_an_install_of_the_recommended_release_is_recorded_once_per_frame():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (TARGET, [_event(1, "installed", at=NOW)])})
    new, outcomes = reconcile(doc, report, LATER)
    assert _row(new, TARGET, FRAME_A)["installed_at"] == LATER
    assert _row(new, TARGET, FRAME_A)["attempts"] == 0
    assert new["releases"][0]["installed_at"] == [LATER]
    assert new["policy"]["last_result"][FRAME_A] == {
        "kind": "installed", "version": TARGET, "token": "installed", "at": LATER}
    assert outcomes == []
    again = _report({FRAME_A: (TARGET, [
        _event(1, "installed", at=NOW), _event(2, "installed", at=LATER)])})
    twice, _ = reconcile(new, again, "2026-12-02T00:00:00+00:00")
    assert _row(twice, TARGET, FRAME_A)["installed_at"] == LATER
    assert twice["releases"][0]["installed_at"] == [LATER]


def test_a_result_for_a_version_that_is_not_a_release_records_nothing():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, [_event(1, "fail-hash", version="fw-v9.9.9")])})
    new, _ = reconcile(doc, report, LATER)
    assert new["policy"]["devices"] == {}
    assert new["policy"]["last_result"] == {}
    assert new["policy"]["breaker"] == {}


def test_trial_and_deferred_battery_count_nothing():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, [
        _event(1, "trial"), _event(2, "deferred-battery")])})
    new, _ = reconcile(doc, report, LATER)
    assert new["policy"]["devices"] == {} and new["policy"]["last_result"] == {}


def test_another_types_frame_is_not_accounted_in_this_document():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, [_event(1, "fail-hash")])})
    report["devices"][FRAME_A]["hardware_type"] = "other-type"
    new, _ = reconcile(doc, report, LATER)
    assert new["policy"]["devices"] == {}
    assert new["reconciled_seq"] == 0


def test_a_replay_of_the_same_events_changes_nothing():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_A: (RUNNING, _fails(1, 3, schedule_id="sched1")),
        FRAME_B: (TARGET, [_event(4, "installed", schedule_id="sched1")]),
    })
    once, outcomes = reconcile(doc, report, NOW)
    assert outcomes
    again, replayed = reconcile(once, report, LATER)
    assert replayed == []
    assert again == once


def test_reconcile_never_mutates_its_inputs():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, [_event(1, "fail-hash")])})
    doc_before, report_before = copy.deepcopy(doc), copy.deepcopy(report)
    reconcile(doc, report, LATER)
    assert doc == doc_before and report == report_before


def test_a_document_without_a_policy_gains_one_only_when_something_is_accounted():
    doc = _doc(schedule=_schedule())
    del doc["policy"]
    untouched, _ = reconcile(doc, _report({FRAME_A: (RUNNING, [_event(1, "trial")])}), LATER)
    assert "policy" not in untouched
    failed, _ = reconcile(
        doc, _report({FRAME_A: (RUNNING, _fails(1, 1, schedule_id="sched1"))}), LATER)
    assert _row(failed, TARGET, FRAME_A)["attempts"] == 1


# --- The written rows satisfy the typed contract of the loader -----------------

def _roundtrip(doc):
    return registry_mod._normalise_registry(json.loads(json.dumps(doc)), TYPE)


def test_every_row_reconcile_writes_survives_the_next_load():
    doc = _doc(schedule=_schedule(), pointer=_pointer(OTHER))
    report = _report({
        FRAME_A: (RUNNING, _fails(1, 2, schedule_id="sched1")),
        FRAME_B: (TARGET, [_event(3, "installed", schedule_id="sched1")]),
        FRAME_C: (RUNNING, [_event(4, "rollback", version=OTHER)]),
    })
    new, _ = reconcile(doc, report, LATER)
    loaded = _roundtrip(new)
    assert loaded["policy"]["devices"] == new["policy"]["devices"]
    assert loaded["policy"]["last_result"] == new["policy"]["last_result"]
    assert loaded["policy"]["breaker"] == new["policy"]["breaker"]
    assert loaded["policy"]["devices"][TARGET][FRAME_A]["attempts"] == 2


def test_attempts_never_exceed_the_bound_the_loader_accepts():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_A: (RUNNING, _fails(1, 20))})
    new, _ = reconcile(doc, report, LATER)
    assert _row(new, TARGET, FRAME_A)["attempts"] == 12
    assert _roundtrip(new)["policy"]["devices"][TARGET][FRAME_A]["attempts"] == 12


def test_a_frame_with_an_unusable_id_is_not_accounted():
    doc = _doc(pointer=_pointer())
    report = _report({"x" * 65: (RUNNING, [_event(1, "fail-hash")])})
    new, _ = reconcile(doc, report, LATER)
    assert new["policy"]["devices"] == {}
    assert new["reconciled_seq"] == 1


def _write_doc(tmp_path, doc):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        json.dump(doc, fh)


def _write_report(tmp_path, report):
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(report, fh)


def test_the_locked_wrapper_persists_the_frame_rows(tmp_path):
    _write_doc(tmp_path, _doc(pointer=_pointer()))
    _write_report(tmp_path, _report({FRAME_A: (RUNNING, _fails(1, 2))}))
    assert registry_mod.apply_reconcile(str(tmp_path), now=LATER) == []
    loaded = registry_mod.load_registry(str(tmp_path))
    assert loaded["policy"]["devices"][TARGET][FRAME_A]["attempts"] == 2
    assert loaded["policy"]["last_result"][FRAME_A]["token"] == "fail-hash"


def test_the_wrapper_writes_nothing_when_nothing_changed(tmp_path):
    _write_doc(tmp_path, _doc(pointer=_pointer()))
    _write_report(tmp_path, _report({FRAME_A: (RUNNING, _fails(1, 1))}))
    registry_mod.apply_reconcile(str(tmp_path), now=LATER)
    path = registry_mod.registry_path(str(tmp_path))
    before = os.stat(path).st_ino
    assert registry_mod.apply_reconcile(str(tmp_path), now=LATER) == []
    assert os.stat(path).st_ino == before


@pytest.mark.parametrize("token", sorted(registry_mod.COUNTED_FAILURES))
def test_every_counted_token_is_recorded_as_a_failure_or_a_rollback(token):
    doc = _doc(pointer=_pointer())
    new, _ = reconcile(doc, _report({FRAME_A: (RUNNING, [_event(1, token)])}), LATER)
    kind = "rollback" if token == "rollback" else "failed"
    assert new["policy"]["last_result"][FRAME_A]["kind"] == kind
    assert _row(new, TARGET, FRAME_A)["last_token"] == token


# --- The breaker -----------------------------------------------------------



def test_the_breaker_constants_are_the_documented_ones():
    assert BREAKER_EARLY_WINDOW_S == 72 * 3600
    assert BREAKER_DISTINCT_FRAMES == 2


def test_two_frames_failing_the_recommended_release_early_pause_it():
    doc = _doc(pointer=_pointer())
    report = _report({
        FRAME_A: (RUNNING, []),
        FRAME_B: (RUNNING, [_event(1, "rollback", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-download", at=EARLY)]),
    })
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["paused"] == {TARGET: {
        "by": "breaker", "at": AFTER_ALL, "reason": "early_failures", "frames": 2,
        "tokens": ["fail-download", "rollback"],
    }}
    assert outcomes == [("paused", TARGET, "early_failures")]
    inputs = offer_policy.OfferInputs(
        registry=new, hardware_type=TYPE, device_id=FRAME_A,
        device_entry=report["devices"][FRAME_A], now=AFTER_ALL, base_url=BASE_URL,
        battery_mv=4000)
    decision = offer_policy.decide_offer(inputs)
    assert decision.offer is None and decision.reason == "paused"
    assert _roundtrip(new)["policy"]["paused"] == new["policy"]["paused"]


def test_one_frames_repeated_failures_never_pause_the_release():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_B: (RUNNING, _fails(1, 3, at=EARLY))})
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["paused"] == {}
    assert list(new["policy"]["breaker"][TARGET]) == [FRAME_B]
    assert outcomes == []


def test_a_failure_after_the_window_is_not_evidence():
    doc = _doc(pointer=_pointer())
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at="2026-12-04T13:00:00+00:00")]),
    })
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["paused"] == {}
    assert list(new["policy"]["breaker"][TARGET]) == [FRAME_B]
    assert outcomes == []


@pytest.mark.parametrize("at,counts", [
    (PROMOTED, True),
    (INSIDE_EDGE, True),
    (WINDOW_END, False),
    ("2026-12-01T11:59:59+00:00", False),
])
def test_the_window_is_half_open_from_the_promotion(at, counts):
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_B: (RUNNING, [_event(1, "fail-hash", at=at)])})
    new, _ = reconcile(doc, report, AFTER_ALL)
    assert (TARGET in new["policy"]["breaker"]) is counts


def test_failures_of_a_release_that_is_neither_promoted_nor_scheduled_are_not_evidence():
    doc = _doc(pointer=_pointer(TARGET))
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", version=OTHER, at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "rollback", version=OTHER, at=EARLY)]),
    })
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["breaker"] == {} and new["policy"]["paused"] == {}
    assert _row(new, OTHER, FRAME_B)["attempts"] == 1
    assert outcomes == []


def test_a_schedule_without_a_pointer_anchors_the_window_on_its_own_time():
    doc = _doc(schedule=_schedule())
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-image", schedule_id="sched1", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "rollback", schedule_id="sched1", at=EARLY)]),
        FRAME_A: (RUNNING, []),
    })
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["paused"][TARGET]["frames"] == 2
    assert ("paused", TARGET, "early_failures") in outcomes
    assert new["schedule"]["state"] == "scheduled"


def test_a_scheduled_failure_late_in_the_window_of_the_schedule_is_not_evidence():
    doc = _doc(schedule=_schedule(scheduled_at="2026-11-01T12:00:00+00:00"))
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-image", schedule_id="sched1", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "rollback", schedule_id="sched1", at=EARLY)]),
    })
    new, _ = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["breaker"] == {} and new["policy"]["paused"] == {}


def test_the_promotion_time_wins_when_a_release_is_both_promoted_and_scheduled():
    doc = _doc(
        schedule=_schedule(scheduled_at=PROMOTED),
        pointer=_pointer(set_at="2026-11-01T12:00:00+00:00"))
    report = _report({FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)])})
    new, _ = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["breaker"] == {}


def test_evidence_from_two_batches_trips_the_breaker():
    doc = _doc(pointer=_pointer())
    first = _report({FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)])})
    after_first, outcomes = reconcile(doc, first, EARLY)
    assert outcomes == [] and after_first["policy"]["paused"] == {}
    second = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-size", at=EARLY)]),
    })
    after_second, outcomes = reconcile(after_first, second, AFTER_ALL)
    assert outcomes == [("paused", TARGET, "early_failures")]
    assert after_second["policy"]["paused"][TARGET]["tokens"] == ["fail-hash", "fail-size"]


def test_a_release_the_administrator_paused_is_not_paused_again():
    doc = _doc(pointer=_pointer())
    admin = {"by": "admin", "at": PROMOTED, "reason": "admin", "frames": 0, "tokens": []}
    doc["policy"]["paused"][TARGET] = dict(admin)
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at=EARLY)]),
    })
    new, outcomes = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["paused"][TARGET] == admin
    assert outcomes == []


def test_a_breaker_pause_is_reported_once():
    doc = _doc(pointer=_pointer())
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at=EARLY)]),
    })
    once, outcomes = reconcile(doc, report, AFTER_ALL)
    assert outcomes == [("paused", TARGET, "early_failures")]
    more = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at=EARLY)]),
        FRAME_A: (RUNNING, [_event(3, "fail-hash", at=EARLY)]),
    })
    twice, outcomes = reconcile(once, more, AFTER_ALL)
    assert outcomes == []
    assert twice["policy"]["paused"][TARGET]["frames"] == 2


def test_an_unreadable_event_time_counts_at_the_time_of_the_reconcile():
    doc = _doc(pointer=_pointer())
    report = _report({
        FRAME_B: (RUNNING, [_event(1, "fail-hash", at="yesterday")]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at="2026-12-01T12:30:00")]),
    })
    new, _ = reconcile(doc, report, EARLY)
    assert sorted(new["policy"]["breaker"][TARGET]) == [FRAME_B, FRAME_C]
    assert new["policy"]["breaker"][TARGET][FRAME_B]["at"] == EARLY
    late, _ = reconcile(doc, report, LATE)
    assert sorted(late["policy"]["breaker"].get(TARGET, {})) == [FRAME_C]


def test_an_unreadable_anchor_leaves_no_evidence():
    doc = _doc(pointer=_pointer(set_at="not a time"))
    report = _report({FRAME_B: (RUNNING, [_event(1, "fail-hash", at=EARLY)])})
    new, _ = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["breaker"] == {}


def test_the_evidence_rows_survive_the_next_load():
    doc = _doc(pointer=_pointer())
    report = _report({FRAME_B: (RUNNING, [_event(1, "fail-interrupted", at=EARLY)])})
    new, _ = reconcile(doc, report, AFTER_ALL)
    assert new["policy"]["breaker"] == {
        TARGET: {FRAME_B: {"token": "fail-interrupted", "at": EARLY}}}
    assert _roundtrip(new)["policy"]["breaker"] == new["policy"]["breaker"]


def _tripped_state(tmp_path):
    _write_doc(tmp_path, _doc(pointer=_pointer()))
    _write_report(tmp_path, _report({
        FRAME_A: (RUNNING, []),
        FRAME_B: (RUNNING, [_event(1, "rollback", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at=EARLY)]),
    }))
    return str(tmp_path)


def test_the_wrapper_stores_the_pause_and_logs_the_version_and_type_only(tmp_path, capsys):
    state_dir = _tripped_state(tmp_path)
    outcomes = registry_mod.apply_reconcile(state_dir, now=AFTER_ALL)
    assert outcomes == [("paused", TARGET, "early_failures")]
    assert registry_mod.load_registry(state_dir)["policy"]["paused"][TARGET]["by"] == "breaker"
    err = capsys.readouterr().err
    assert err == (
        "firmware_registry: release %s paused for type %s (early_failures)\n" % (TARGET, TYPE))
    for text in (FRAME_A, FRAME_B, FRAME_C, "aa:bb"):
        assert text not in err


def test_resuming_after_a_breaker_pause_starts_the_release_over(tmp_path):
    state_dir = _tripped_state(tmp_path)
    registry_mod.apply_reconcile(state_dir, now=AFTER_ALL)
    assert registry_mod.resume_release(state_dir, TARGET) == "resumed"
    policy = registry_mod.load_registry(state_dir)["policy"]
    assert policy["breaker"] == {} and TARGET not in policy["devices"]
    _write_report(tmp_path, _report({
        FRAME_A: (RUNNING, []),
        FRAME_B: (RUNNING, [_event(1, "rollback", at=EARLY), _event(3, "fail-hash", at=EARLY)]),
        FRAME_C: (RUNNING, [_event(2, "fail-hash", at=EARLY)]),
    }))
    assert registry_mod.apply_reconcile(state_dir, now=AFTER_ALL) == []
    policy = registry_mod.load_registry(state_dir)["policy"]
    assert policy["paused"] == {}
    assert list(policy["breaker"][TARGET]) == [FRAME_B]
    assert policy["devices"][TARGET][FRAME_B]["attempts"] == 1
