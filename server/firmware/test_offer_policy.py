# SPDX-License-Identifier: AGPL-3.0-only
"""The pure offer decision: which release a frame is due for, and why not.

Every row builds a normalised type document, a device entry and the inputs
of one request, and asserts the offer and the reason of the decision.
"""
import hashlib
import itertools
import time

import pytest

from server import hardware
from server.firmware import offer_policy
from server.firmware import registry as registry_mod
from server.firmware.offer_policy import OfferInputs
from server.firmware.versions import parse_version

TYPE = hardware.LEGACY_KEY
OTHER_TYPE = "another-type"
BASE_URL = "http://example.org"
NOW = "2026-12-01T12:00:00+00:00"
TARGET = "fw-v1.1.0"
RUNNING = "fw-v1.0.0"


def _sha(version):
    return hashlib.sha256(version.encode()).hexdigest()


def _release(version, hardware_type=TYPE, bench=False, size=1234):
    return {
        "version": version, "sha256": _sha(version), "size": size,
        "released_at": "2026-12-01", "published_at": NOW, "commit": "a" * 40,
        "notes": [], "bench": bench, "installed_at": [],
        "hardware_type": hardware_type,
    }


def _pointer(version=TARGET, sha=None, critical=False):
    return {
        "version": version, "sha256": sha or _sha(version), "set_at": NOW,
        "critical": critical, "summary": {"en": "", "fr": ""},
    }


def _document(releases=(TARGET,), recommended=None, schedule=None,
              floor="fw-v1.0.0", reconciled_seq=0, paused=None, devices=None):
    return {
        "schema": 1, "floor_version": floor,
        "releases": [_release(v) if isinstance(v, str) else v for v in releases],
        "schedule": schedule, "last_outcome": None,
        "reconciled_seq": reconciled_seq,
        "policy": {
            "recommended": recommended, "paused": paused or {},
            "devices": devices or {}, "last_result": {}, "breaker": {},
        },
    }


def _schedule(version=TARGET, state="scheduled", attempts=0, installed_by=None):
    return {
        "id": "s1", "version": version, "sha256": _sha(version),
        "scheduled_at": NOW, "state": state, "attempts": attempts,
        "failed_at": None, "last_result": None,
        "installed_by": installed_by or {},
    }


def _entry(version=RUNNING, events=()):
    return {"fw_version": version, "reported_at": NOW, "events": list(events)}


def _inputs(registry=None, version=RUNNING, **overrides):
    fields = {
        "registry": registry if registry is not None else _document(recommended=_pointer()),
        "hardware_type": TYPE, "device_id": "frame-a",
        "device_entry": _entry(version), "now": NOW, "base_url": BASE_URL,
        "battery_mv": 3900,
    }
    fields.update(overrides)
    return OfferInputs(**fields)


def _assert_valid_reason(decision):
    assert decision.reason in offer_policy.REASONS


# --- Day one: no recommended release -----------------------------------------

@pytest.mark.parametrize("reported", [RUNNING, "fw-v0.9.0", "garbage", None])
def test_no_pointer_offers_nothing_to_any_frame(reported):
    inputs = _inputs(_document(), version=reported)
    for decide in (offer_policy.eligibility, offer_policy.decide_offer):
        decision = decide(inputs)
        assert decision.offer is None
        assert decision.reason == "no_target"
        assert decision.source is None
        assert decision.target is None


def test_a_frame_with_no_report_and_no_pointer_is_offered_nothing():
    decision = offer_policy.decide_offer(_inputs(_document(), device_entry=None))
    assert (decision.offer, decision.reason) == (None, "no_target")


def test_a_frame_of_unresolved_type_has_no_target_even_with_a_pointer():
    decision = offer_policy.decide_offer(_inputs(hardware_type=None))
    assert (decision.offer, decision.reason) == (None, "no_target")


# --- The offer itself ----------------------------------------------------------

def test_an_older_frame_is_offered_the_recommended_release():
    decision = offer_policy.decide_offer(_inputs())
    assert decision.reason == "offered"
    assert decision.source == offer_policy.SOURCE_RECOMMENDED
    assert decision.target == TARGET
    assert decision.offer == {
        "version": TARGET,
        "url": BASE_URL + "/fw/" + _sha(TARGET) + ".bin",
        "sha256": "sha256:" + _sha(TARGET),
        "size": 1234,
    }


def test_the_offer_url_ignores_a_trailing_slash_of_the_base_url():
    decision = offer_policy.decide_offer(_inputs(base_url=BASE_URL + "/"))
    assert decision.offer["url"] == BASE_URL + "/fw/" + _sha(TARGET) + ".bin"


def test_a_frame_that_never_reported_is_not_offered_the_recommended_release():
    decision = offer_policy.decide_offer(_inputs(device_entry=None))
    assert (decision.offer, decision.reason) == (None, "not_newer")


# --- Upgrade only ---------------------------------------------------------------

@pytest.mark.parametrize("reported, reason", [
    pytest.param(TARGET, "same_version", id="equal"),
    pytest.param("fw-v1.2.0", "not_newer", id="newer"),
    pytest.param("fw-v1.1.0-bench1", "not_newer", id="bench-build-of-the-same-number"),
    pytest.param(None, "not_newer", id="never-reported"),
    pytest.param("garbage", "not_newer", id="unparsable"),
    pytest.param(RUNNING, "offered", id="older"),
    pytest.param("fw-v1.0.5", "offered", id="older-patch"),
])
def test_recommended_path_never_offers_a_downgrade(reported, reason):
    decision = offer_policy.decide_offer(_inputs(version=reported))
    _assert_valid_reason(decision)
    assert decision.reason == reason
    assert (decision.offer is not None) == (reason == "offered")


# --- Integrity ----------------------------------------------------------------------

def _integrity_documents():
    wrong_sha = _document(recommended=_pointer(sha=_sha("other")))
    absent = _document(releases=(), recommended=_pointer())
    foreign = _document(
        releases=(_release(TARGET, hardware_type=OTHER_TYPE),),
        recommended=_pointer())
    bench = _document(
        releases=(_release(TARGET, bench=True),), recommended=_pointer())
    return {
        "sha-differs": wrong_sha, "release-absent": absent,
        "release-of-another-type": foreign, "bench-release": bench,
    }


@pytest.mark.parametrize("name", sorted(_integrity_documents()))
def test_an_untrustworthy_pointer_is_never_offered(name):
    decision = offer_policy.decide_offer(_inputs(_integrity_documents()[name]))
    assert (decision.offer, decision.reason) == (None, "integrity")
    assert decision.source == offer_policy.SOURCE_RECOMMENDED
    assert decision.target == TARGET


def test_a_frame_of_another_type_is_not_offered_this_types_pointer():
    decision = offer_policy.decide_offer(_inputs(hardware_type=OTHER_TYPE))
    assert (decision.offer, decision.reason) == (None, "integrity")


# --- Floor ------------------------------------------------------------------------------

def test_a_pointer_below_the_floor_is_refused():
    registry = _document(releases=("fw-v1.0.0",), recommended=_pointer("fw-v1.0.0"),
                         floor="fw-v1.1.0")
    decision = offer_policy.decide_offer(_inputs(registry, version="fw-v0.5.0"))
    assert (decision.offer, decision.reason) == (None, "below_floor")


def test_a_frame_below_the_floor_is_refused():
    registry = _document(recommended=_pointer(), floor="fw-v1.0.5")
    decision = offer_policy.decide_offer(_inputs(registry, version="fw-v1.0.1"))
    assert (decision.offer, decision.reason) == (None, "below_floor")


# --- Battery and quiet hours on the recommended path -------------------------------------

@pytest.mark.parametrize("battery_mv, latch, reason", [
    pytest.param(None, False, "battery", id="unknown-reading"),
    pytest.param(3699, False, "battery", id="one-below-the-level"),
    pytest.param(3900, True, "battery", id="latch-overrides-a-good-reading"),
    pytest.param(3700, False, "offered", id="at-the-level"),
    pytest.param(4100, False, "offered", id="full"),
])
def test_battery_gate_boundary_is_the_profile_recover_level(battery_mv, latch, reason):
    decision = offer_policy.decide_offer(
        _inputs(battery_mv=battery_mv, battery_low_active=latch))
    assert decision.reason == reason
    assert (decision.offer is not None) == (reason == "offered")
    assert decision.source == offer_policy.SOURCE_RECOMMENDED
    assert decision.target == TARGET


def test_the_battery_level_is_the_one_the_caller_passes():
    assert offer_policy.decide_offer(
        _inputs(battery_mv=3600, battery_min_mv=3500)).reason == "offered"
    assert offer_policy.decide_offer(
        _inputs(battery_mv=3600, battery_min_mv=3800)).reason == "battery"


def test_quiet_hours_hold_the_recommended_release_before_the_battery_is_looked_at():
    decision = offer_policy.decide_offer(_inputs(in_quiet_hours=True, battery_mv=None))
    assert (decision.offer, decision.reason) == (None, "quiet_hours")
    assert decision.source == offer_policy.SOURCE_RECOMMENDED
    assert decision.target == TARGET


def test_eligibility_does_not_apply_quiet_hours_or_battery():
    decision = offer_policy.eligibility(
        _inputs(in_quiet_hours=True, battery_mv=None, battery_low_active=True))
    assert decision.reason == "offered"
    assert decision.offer is not None


# --- The explicit schedule keeps its gates ------------------------------------------------------

def test_schedule_still_offered_in_quiet_hours_without_battery_header():
    registry = _document(schedule=_schedule())
    decision = offer_policy.decide_offer(
        _inputs(registry, in_quiet_hours=True, battery_mv=None))
    assert decision.reason == "offered"
    assert decision.source == offer_policy.SOURCE_SCHEDULED
    assert decision.offer["version"] == TARGET


@pytest.mark.parametrize("battery_mv, reason", [
    pytest.param(3699, "battery", id="known-one-below-the-level"),
    pytest.param(3000, "battery", id="known-low"),
    pytest.param(3700, "offered", id="at-the-level"),
    pytest.param(4100, "offered", id="full"),
    pytest.param(None, "offered", id="absent-reading-passes"),
    pytest.param(0, "offered", id="zero-sentinel-passes"),
])
def test_schedule_is_held_only_by_a_known_reading_below_the_level(battery_mv, reason):
    registry = _document(schedule=_schedule())
    decision = offer_policy.decide_offer(_inputs(registry, battery_mv=battery_mv))
    assert decision.reason == reason
    assert (decision.offer is not None) == (reason == "offered")
    assert decision.source == offer_policy.SOURCE_SCHEDULED
    assert decision.target == TARGET


def test_schedule_battery_level_is_the_one_the_caller_passes():
    registry = _document(schedule=_schedule())
    assert offer_policy.decide_offer(
        _inputs(registry, battery_mv=3600, battery_min_mv=3500)).reason == "offered"
    assert offer_policy.decide_offer(
        _inputs(registry, battery_mv=3600, battery_min_mv=3800)).reason == "battery"


def test_schedule_is_not_held_by_quiet_hours_even_with_a_good_reading():
    registry = _document(schedule=_schedule())
    decision = offer_policy.decide_offer(
        _inputs(registry, in_quiet_hours=True, battery_mv=3900))
    assert decision.reason == "offered"


def test_schedule_below_the_level_is_withheld_in_quiet_hours_as_battery():
    registry = _document(schedule=_schedule())
    decision = offer_policy.decide_offer(
        _inputs(registry, in_quiet_hours=True, battery_mv=3000))
    assert (decision.offer, decision.reason) == (None, "battery")


def test_eligibility_does_not_apply_the_battery_gate_to_the_schedule():
    registry = _document(schedule=_schedule())
    decision = offer_policy.eligibility(_inputs(registry, battery_mv=3000))
    assert decision.reason == "offered"


def test_a_low_frame_with_a_pending_trial_is_still_a_trial_not_a_battery_hold():
    registry = _document(schedule=_schedule())
    entry = _entry(RUNNING, [
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "s1",
         "token": "trial", "version": RUNNING}])
    decision = offer_policy.decide_offer(
        _inputs(registry, device_entry=entry, battery_mv=3000))
    assert (decision.offer, decision.reason) == (None, "trial_pending")


def test_a_low_frame_that_installed_the_schedule_follows_the_recommended_rules():
    registry = _document(
        recommended=_pointer(), schedule=_schedule(installed_by={"frame-a": NOW}))
    decision = offer_policy.decide_offer(_inputs(registry, battery_mv=3000))
    assert (decision.reason, decision.source) == ("battery", offer_policy.SOURCE_RECOMMENDED)
    decision = offer_policy.decide_offer(_inputs(registry, battery_mv=3900))
    assert decision.reason == "offered"


def test_critical_recommended_release_is_still_held_by_battery_and_quiet_hours():
    registry = _document(recommended=_pointer(critical=True))
    held = offer_policy.decide_offer(
        _inputs(registry, update_mode="ask", battery_mv=3000))
    assert (held.offer, held.reason) == (None, "battery")
    quiet = offer_policy.decide_offer(
        _inputs(registry, update_mode="ask", in_quiet_hours=True))
    assert quiet.reason == "quiet_hours"
    ok = offer_policy.decide_offer(_inputs(registry, update_mode="ask"))
    assert ok.reason == "offered"


def test_schedule_is_withheld_by_the_battery_low_latch():
    registry = _document(schedule=_schedule())
    decision = offer_policy.decide_offer(_inputs(registry, battery_low_active=True))
    assert (decision.offer, decision.reason) == (None, "battery")
    assert decision.source == offer_policy.SOURCE_SCHEDULED


def test_schedule_may_downgrade():
    registry = _document(releases=("fw-v1.0.1",), schedule=_schedule("fw-v1.0.1"))
    decision = offer_policy.decide_offer(_inputs(registry, version="fw-v1.2.0"))
    assert decision.offer["version"] == "fw-v1.0.1"


def test_a_scheduled_release_of_another_type_is_never_offered():
    registry = _document(
        releases=(_release(TARGET, hardware_type=OTHER_TYPE),), schedule=_schedule())
    decision = offer_policy.decide_offer(_inputs(registry))
    assert (decision.offer, decision.reason) == (None, "integrity")


def test_a_frame_that_has_installed_the_schedule_falls_through_to_the_pointer():
    registry = _document(
        releases=(TARGET, "fw-v1.2.0"), recommended=_pointer("fw-v1.2.0"),
        schedule=_schedule(installed_by={"frame-a": NOW}))
    decision = offer_policy.decide_offer(_inputs(registry, version=TARGET))
    assert decision.source == offer_policy.SOURCE_RECOMMENDED
    assert decision.offer["version"] == "fw-v1.2.0"


def test_a_frame_still_due_for_the_schedule_never_sees_the_recommended_release():
    registry = _document(
        releases=(TARGET, "fw-v1.2.0"), recommended=_pointer("fw-v1.2.0"),
        schedule=_schedule(TARGET))
    decision = offer_policy.decide_offer(_inputs(registry, version=TARGET))
    assert decision.source == offer_policy.SOURCE_SCHEDULED
    assert (decision.offer, decision.reason) == (None, "same_version")


# --- scheduled_rules is the previous compute_offer ---------------------------------------------------

def _counted_failure_events(count, schedule_id="s1"):
    return [
        {"seq": index + 1, "at": NOW, "kind": "result",
         "schedule_id": schedule_id, "token": "fail-hash", "version": TARGET}
        for index in range(count)
    ]


def _schedule_rows():
    ok = _document(schedule=_schedule())
    return {
        "no-schedule": (_document(), _entry(), False, None, "no_target"),
        "failed-schedule": (
            _document(schedule=_schedule(state="failed")), _entry(), False, None, "no_target"),
        "same-version": (ok, _entry(TARGET), False, None, "same_version"),
        "target-below-floor": (
            _document(schedule=_schedule(), floor="fw-v1.5.0"), _entry(), False, None,
            "below_floor"),
        "frame-below-floor": (
            _document(schedule=_schedule(), floor="fw-v1.0.5"), _entry("fw-v1.0.1"), False,
            None, "below_floor"),
        "three-counted-failures": (
            ok, _entry(events=_counted_failure_events(3)), False, None, "attempts"),
        "recorded-attempts": (
            _document(schedule=_schedule(attempts=3)), _entry(), False, None, "attempts"),
        "missing-release": (
            _document(releases=(), schedule=_schedule()), _entry(), False, None, "integrity"),
        "latch-on": (ok, _entry(), True, None, "battery"),
        "offered": (ok, _entry(), False, TARGET, "offered"),
        "never-reported": (ok, None, False, TARGET, "offered"),
        "two-failures-still-offered": (
            ok, _entry(events=_counted_failure_events(2)), False, TARGET, "offered"),
    }


@pytest.mark.parametrize("name", sorted(_schedule_rows()))
def test_scheduled_rules_match_the_schedule_offer_rules(name):
    registry, entry, latch, version, reason = _schedule_rows()[name]
    offer, got_reason = offer_policy.scheduled_rules(registry, entry, latch, BASE_URL)
    assert got_reason == reason
    assert (offer["version"] if offer else None) == version
    assert registry_mod.compute_offer(registry, entry, latch, BASE_URL) == offer


def test_failures_already_reconciled_do_not_count_again():
    registry = _document(schedule=_schedule(), reconciled_seq=3)
    entry = _entry(events=_counted_failure_events(3))
    offer, reason = offer_policy.scheduled_rules(registry, entry, False, BASE_URL)
    assert reason == "offered"
    assert offer is not None


def test_every_reason_a_decision_returns_is_in_the_closed_set():
    for name in _integrity_documents():
        _assert_valid_reason(offer_policy.decide_offer(_inputs(_integrity_documents()[name])))
    for row in _schedule_rows().values():
        _assert_valid_reason(offer_policy.decide_offer(_inputs(row[0], device_entry=row[1])))


# --- The full offer table ------------------------------------------------------------------------------

DEVICE = "frame-a"
OTHER_DEVICE = "frame-b"


def _result(seq, token, version=TARGET, schedule_id=None):
    return {"seq": seq, "at": NOW, "kind": "result", "schedule_id": schedule_id,
            "token": token, "version": version}


def _offered_event(seq, version=TARGET):
    return {"seq": seq, "at": NOW, "kind": "offered", "schedule_id": None,
            "version": version}


def _failures(count, token="fail-hash", version=TARGET, first=1):
    return [_result(first + index, token, version) for index in range(count)]


def _paused(version=TARGET, by="administrator"):
    return {version: {"by": by, "at": NOW, "reason": ""}}


def _attempts(count, version=TARGET, device=DEVICE):
    return {version: {device: {"attempts": count}}}


def _rec(critical=False, **document):
    """Inputs for a frame that follows the recommended release."""
    return _document(recommended=_pointer(critical=critical), **document)


def _row(registry=None, events=(), version=RUNNING, **overrides):
    entry = _entry(version, events)
    return _inputs(registry, device_entry=entry, **overrides)


def _table():
    rows = {
        "no-pointer-no-schedule": (lambda: _row(_document()), "no_target", None),
        "pointer-only": (lambda: _row(), "offered", TARGET),
        "schedule-only": (lambda: _row(_document(schedule=_schedule())), "offered", TARGET),
        "schedule-installed-by-another-frame": (
            lambda: _row(_document(schedule=_schedule(installed_by={OTHER_DEVICE: NOW}))),
            "offered", TARGET),
        "schedule-ignores-ask-mode": (
            lambda: _row(_document(schedule=_schedule()), update_mode="ask"),
            "offered", TARGET),
        "schedule-ignores-quiet-hours": (
            lambda: _row(_document(schedule=_schedule()), in_quiet_hours=True),
            "offered", TARGET),
        "schedule-ignores-missing-battery": (
            lambda: _row(_document(schedule=_schedule()), battery_mv=None),
            "offered", TARGET),
        "schedule-may-downgrade": (
            lambda: _row(_document(releases=("fw-v1.0.1",), schedule=_schedule("fw-v1.0.1")),
                         version="fw-v1.2.0"), "offered", "fw-v1.0.1"),
        "paused-by-administrator": (
            lambda: _row(_rec(paused=_paused())), "paused", None),
        "paused-by-breaker": (
            lambda: _row(_rec(paused=_paused(by="breaker"))), "paused", None),
        "paused-other-version-only": (
            lambda: _row(_rec(paused=_paused("fw-v1.5.0"))), "offered", TARGET),
        "paused-after-acknowledgement": (
            lambda: _row(_rec(paused=_paused()), events=[_offered_event(1)]), "paused", None),
        "paused-beats-same-version": (
            lambda: _row(_rec(paused=_paused()), version=TARGET), "paused", None),
        "paused-critical": (
            lambda: _row(_rec(critical=True, paused=_paused())), "paused", None),
        "paused-schedule-by-administrator": (
            lambda: _row(_document(schedule=_schedule(), paused=_paused())), "paused", None),
        "paused-schedule-by-breaker": (
            lambda: _row(_document(schedule=_schedule(), paused=_paused(by="breaker"))),
            "paused", None),
        "paused-schedule-after-acknowledgement": (
            lambda: _row(_document(schedule=_schedule(), paused=_paused()),
                         events=[_offered_event(1)]), "paused", None),
        "paused-schedule-other-version-only": (
            lambda: _row(_document(schedule=_schedule(), paused=_paused("fw-v1.5.0"))),
            "offered", TARGET),
        "paused-pointer-not-schedule-target": (
            lambda: _row(_document(releases=(TARGET, "fw-v1.2.0"), schedule=_schedule(TARGET),
                                   recommended=_pointer("fw-v1.2.0"),
                                   paused=_paused("fw-v1.2.0"))), "offered", TARGET),
        "attempts-none": (
            lambda: _row(_rec(devices=_attempts(0))), "offered", TARGET),
        "attempts-two-persisted": (
            lambda: _row(_rec(devices=_attempts(2))), "offered", TARGET),
        "attempts-three-persisted": (
            lambda: _row(_rec(devices=_attempts(3))), "attempts", None),
        "attempts-two-persisted-and-one-tail": (
            lambda: _row(_rec(devices=_attempts(2)), events=_failures(1)), "attempts", None),
        "attempts-three-tail-failures": (
            lambda: _row(_rec(), events=_failures(3)), "attempts", None),
        "attempts-two-tail-failures": (
            lambda: _row(_rec(), events=_failures(2)), "offered", TARGET),
        "attempts-rollbacks-count": (
            lambda: _row(_rec(), events=_failures(3, token="rollback")), "attempts", None),
        "attempts-failures-of-another-version": (
            lambda: _row(_rec(), events=_failures(3, version="fw-v1.0.5")), "offered", TARGET),
        "attempts-reconciled-failures-not-counted-twice": (
            lambda: _row(_rec(reconciled_seq=3), events=_failures(3)), "offered", TARGET),
        "attempts-reconciled-failures-plus-persisted": (
            lambda: _row(_rec(reconciled_seq=3, devices=_attempts(3)), events=_failures(3)),
            "attempts", None),
        "attempts-deferred-battery-never-counts": (
            lambda: _row(_rec(), events=_failures(3, token="deferred-battery")),
            "offered", TARGET),
        "attempts-of-another-frame": (
            lambda: _row(_rec(devices=_attempts(3, device=OTHER_DEVICE))), "offered", TARGET),
        "attempts-of-another-version": (
            lambda: _row(_rec(devices=_attempts(3, version="fw-v1.5.0"))), "offered", TARGET),
        "attempts-unreadable-value": (
            lambda: _row(_rec(devices={TARGET: {DEVICE: {"attempts": "three"}}})),
            "offered", TARGET),
        "attempts-unreadable-row": (
            lambda: _row(_rec(devices={TARGET: {DEVICE: 3}})), "offered", TARGET),
        "attempts-unreadable-map": (
            lambda: _row(_rec(devices={TARGET: [DEVICE]})), "offered", TARGET),
        "attempts-critical": (
            lambda: _row(_rec(critical=True, devices=_attempts(3))), "attempts", None),
        "paused-beats-attempts": (
            lambda: _row(_rec(paused=_paused(), devices=_attempts(3))), "paused", None),
        "trial-pending-on-the-running-build": (
            lambda: _row(_rec(), events=[_result(1, "trial", RUNNING)]), "trial_pending", None),
        "trial-of-another-build": (
            lambda: _row(_rec(), events=[_result(1, "trial", "fw-v1.0.5")]), "offered", TARGET),
        "trial-ended-by-install": (
            lambda: _row(_rec(), events=[_result(1, "trial", RUNNING),
                                         _result(2, "installed", RUNNING)]),
            "offered", TARGET),
        "trial-listed-last-but-older-by-seq": (
            lambda: _row(_rec(), events=[_result(6, "installed", RUNNING),
                                         _result(5, "trial", RUNNING)]), "offered", TARGET),
        "trial-pending-schedule": (
            lambda: _row(_document(schedule=_schedule()),
                         events=[_result(1, "trial", RUNNING)]), "trial_pending", None),
        "trial-pending-critical": (
            lambda: _row(_rec(critical=True), events=[_result(1, "trial", RUNNING)]),
            "trial_pending", None),
        "attempts-beat-trial": (
            lambda: _row(_rec(devices=_attempts(3)), events=[_result(9, "trial", RUNNING)]),
            "attempts", None),
        "trial-beats-ask": (
            lambda: _row(_rec(), events=[_result(1, "trial", RUNNING)], update_mode="ask"),
            "trial_pending", None),
        "ask-not-accepted": (
            lambda: _row(update_mode="ask"), "ask_not_accepted", None),
        "ask-accepted": (
            lambda: _row(update_mode="ask", accepted_version=TARGET), "offered", TARGET),
        "ask-accepted-another-version": (
            lambda: _row(update_mode="ask", accepted_version="fw-v1.0.5"),
            "ask_not_accepted", None),
        "unknown-mode-reads-as-ask": (
            lambda: _row(update_mode="sometimes"), "ask_not_accepted", None),
        "auto-ignores-accepted-version": (
            lambda: _row(update_mode="auto", accepted_version="fw-v1.0.5"), "offered", TARGET),
        "ask-not-accepted-beats-quiet-hours": (
            lambda: _row(update_mode="ask", in_quiet_hours=True), "ask_not_accepted", None),
        "ask-accepted-then-quiet-hours": (
            lambda: _row(update_mode="ask", accepted_version=TARGET, in_quiet_hours=True),
            "quiet_hours", None),
        "ask-accepted-then-battery": (
            lambda: _row(update_mode="ask", accepted_version=TARGET, battery_mv=3000),
            "battery", None),
        "critical-skips-ask": (
            lambda: _row(_rec(critical=True), update_mode="ask"), "offered", TARGET),
        "critical-skips-ask-with-other-accept": (
            lambda: _row(_rec(critical=True), update_mode="ask", accepted_version="fw-v1.0.5"),
            "offered", TARGET),
        "critical-in-quiet-hours": (
            lambda: _row(_rec(critical=True), update_mode="ask", in_quiet_hours=True),
            "quiet_hours", None),
        "critical-battery-unknown": (
            lambda: _row(_rec(critical=True), update_mode="ask", battery_mv=None),
            "battery", None),
        "critical-battery-3499": (
            lambda: _row(_rec(critical=True), update_mode="ask", battery_mv=3499),
            "battery", None),
        "critical-battery-3699": (
            lambda: _row(_rec(critical=True), update_mode="ask", battery_mv=3699),
            "battery", None),
        "critical-battery-3700": (
            lambda: _row(_rec(critical=True), update_mode="ask", battery_mv=3700),
            "offered", TARGET),
        "critical-on-a-newer-running-build": (
            lambda: _row(_rec(critical=True), update_mode="ask", version="fw-v1.2.0"),
            "not_newer", None),
        "critical-on-the-same-build": (
            lambda: _row(_rec(critical=True), update_mode="ask", version=TARGET),
            "same_version", None),
        "critical-below-floor": (
            lambda: _row(_rec(critical=True, floor="fw-v1.5.0"), update_mode="ask"),
            "below_floor", None),
        "critical-with-unknown-running-version": (
            lambda: _row(_rec(critical=True), update_mode="ask", version=None),
            "not_newer", None),
    }
    return rows


@pytest.mark.parametrize("name", sorted(_table()))
def test_offer_table(name):
    build, reason, version = _table()[name]
    decision = offer_policy.decide_offer(build())
    _assert_valid_reason(decision)
    assert decision.reason == reason
    assert (decision.offer["version"] if decision.offer else None) == version
    assert (decision.offer is not None) == (reason == "offered")


# --- Several frames of one type ----------------------------------------------------------------------------

def _frame(device_id, version, events=(), **overrides):
    return _inputs(
        _rec(), device_id=device_id, device_entry=_entry(version, events), **overrides)


def _frames():
    return {
        "A": (lambda: _frame("frame-a", TARGET), "same_version"),
        "B": (lambda: _frame("frame-b", RUNNING), "offered"),
        "C": (lambda: _frame("frame-c", None), "not_newer"),
        "D": (lambda: _frame("frame-d", RUNNING, events=_failures(3)), "attempts"),
        "E": (lambda: _frame("frame-e", RUNNING, battery_mv=3600), "battery"),
        "F": (lambda: _frame("frame-f", RUNNING, update_mode="ask"), "ask_not_accepted"),
    }


@pytest.mark.parametrize("name", sorted(_frames()))
def test_several_frames_table(name):
    build, reason = _frames()[name]
    decision = offer_policy.decide_offer(build())
    assert decision.reason == reason
    assert (decision.offer is not None) == (reason == "offered")


def test_one_frames_install_or_failures_leave_another_frames_decision_alone():
    before = offer_policy.decide_offer(_frame("frame-b", RUNNING))
    document = _rec(devices=_attempts(3, device="frame-d"))
    document["policy"]["last_result"]["frame-a"] = {"token": "installed", "version": TARGET}
    document["policy"]["breaker"]["frame-d"] = {"failures": 3}
    document["schedule"] = _schedule(installed_by={"frame-a": NOW}, state="installed")
    after = offer_policy.decide_offer(_inputs(
        document, device_id="frame-b", device_entry=_entry(RUNNING)))
    assert after == before
    assert after.reason == "offered"


# --- The pointer moves ------------------------------------------------------------------------------------------

def test_an_accepted_version_of_the_old_pointer_does_not_cover_a_new_pointer():
    registry = _document(releases=(TARGET, "fw-v1.2.0"), recommended=_pointer("fw-v1.2.0"))
    decision = offer_policy.decide_offer(
        _inputs(registry, update_mode="ask", accepted_version=TARGET))
    assert (decision.offer, decision.reason) == (None, "ask_not_accepted")
    assert decision.target == "fw-v1.2.0"


def test_a_new_pointer_without_critical_holds_a_previously_critical_ask_frame():
    releases = (TARGET, "fw-v1.2.0")
    critical = _document(releases=releases, recommended=_pointer(TARGET, critical=True))
    moved = _document(releases=releases, recommended=_pointer("fw-v1.2.0"))
    first = offer_policy.decide_offer(_inputs(critical, update_mode="ask"))
    second = offer_policy.decide_offer(_inputs(moved, update_mode="ask"))
    assert first.reason == "offered"
    assert (second.offer, second.reason) == (None, "ask_not_accepted")


# --- Invariants over the whole decision space -----------------------------------------------------------------

SWEEP_SOURCES = ("none", "schedule", "recommended")
SWEEP_MODES = ("auto", "ask")
SWEEP_ACCEPTED = (None, TARGET, "fw-v1.0.5")
SWEEP_PAUSED = (None, "administrator", "breaker")
SWEEP_BATTERY = (
    (None, False), (3499, False), (3500, False), (3699, False),
    (3700, False), (3900, False), (3900, True),
)
SWEEP_ATTEMPTS = ("none", "persisted-2", "persisted-3", "persisted-2-and-tail")
SWEEP_RUNNING = (None, RUNNING, TARGET, "fw-v1.2.0", "fw-v1.1.0-bench1", "garbage")


def _sweep_document(source, paused, critical, attempts, noise=False):
    schedule = _schedule() if source == "schedule" else None
    pointer = None if source == "none" else _pointer(critical=critical)
    devices = {
        "persisted-2": _attempts(2), "persisted-3": _attempts(3),
        "persisted-2-and-tail": _attempts(2),
    }.get(attempts, {})
    document = _document(
        recommended=pointer, schedule=schedule,
        paused=_paused(by=paused) if paused else None, devices=devices)
    if noise:
        _add_other_frames(document)
    return document


def _add_other_frames(document):
    """Rows of other frames of the same type: their attempts, results,
    breaker evidence and an installation of the open schedule.
    """
    policy = document["policy"]
    for version in (TARGET, "fw-v1.0.5"):
        policy["devices"].setdefault(version, {})[OTHER_DEVICE] = {"attempts": 3}
    policy["last_result"][OTHER_DEVICE] = {"token": "rollback", "version": TARGET}
    policy["breaker"][TARGET] = {"frames": [OTHER_DEVICE], "failures": 5}
    if document["schedule"] is not None:
        document["schedule"]["installed_by"][OTHER_DEVICE] = NOW


def _sweep_events(attempts, trial, running):
    events = []
    if attempts == "persisted-2-and-tail":
        events.append(_result(1, "fail-download"))
    if trial:
        events.append(_result(2, "trial", running if running else RUNNING))
    return events


def _sweep_inputs(case, critical, noise=False):
    source, mode, accepted, paused, battery, quiet, attempts, running, trial = case
    entry = {
        "fw_version": running, "reported_at": NOW,
        "events": _sweep_events(attempts, trial, running),
    }
    return _inputs(
        _sweep_document(source, paused, critical, attempts, noise),
        device_entry=entry, update_mode=mode, accepted_version=accepted,
        battery_mv=battery[0], battery_low_active=battery[1], in_quiet_hours=quiet)


def _sweep_cases():
    return itertools.product(
        SWEEP_SOURCES, SWEEP_MODES, SWEEP_ACCEPTED, SWEEP_PAUSED, SWEEP_BATTERY,
        (False, True), SWEEP_ATTEMPTS, SWEEP_RUNNING, (False, True))


@pytest.fixture(scope="module")
def sweep():
    """Every combination decided once per criticality; the invariants read
    the recorded rows. Deterministic order, no randomness.
    """
    rows = []
    for case in _sweep_cases():
        plain = _sweep_inputs(case, critical=False)
        critical = _sweep_inputs(case, critical=True)
        rows.append((
            case, plain, offer_policy.decide_offer(plain),
            critical, offer_policy.decide_offer(critical),
        ))
    return rows


def _sweep_failures(rows, predicate):
    """The first counter-example of `predicate`, as a readable string."""
    for case, inputs, decision, critical_inputs, critical_decision in rows:
        for flag, inp, dec in ((False, inputs, decision), (True, critical_inputs, critical_decision)):
            if not predicate(case, flag, inp, dec):
                return f"critical={flag} case={case} -> {dec}"
    return None


def test_invariant_sweep_is_large_and_deterministic(sweep):
    assert len(sweep) == 3 * 2 * 3 * 3 * 7 * 2 * 4 * 6 * 2
    assert {row[2].reason for row in sweep} >= {"offered", "paused", "attempts"}


def test_invariant_offer_exists_exactly_when_offered(sweep):
    assert _sweep_failures(sweep, lambda c, f, i, d: (
        (d.offer is not None) == (d.reason == "offered") and d.reason in offer_policy.REASONS
    )) is None


def test_invariant_an_offer_is_the_four_protocol_fields_of_the_target(sweep):
    def offer_is_exact(case, flag, inputs, decision):
        if decision.offer is None:
            return True
        release = next(r for r in inputs.registry["releases"] if r["version"] == decision.target)
        sha = release["sha256"]
        return (
            sorted(decision.offer) == ["sha256", "size", "url", "version"]
            and decision.offer["version"] == decision.target
            and decision.offer["sha256"] == "sha256:" + sha
            and decision.offer["url"].endswith("/fw/" + sha + ".bin")
            and decision.offer["size"] == release["size"]
        )
    assert _sweep_failures(sweep, offer_is_exact) is None


def test_invariant_a_recommended_offer_is_strictly_an_upgrade(sweep):
    def upgrades(case, flag, inputs, decision):
        if decision.offer is None or decision.source != offer_policy.SOURCE_RECOMMENDED:
            return True
        running = parse_version(inputs.device_entry["fw_version"])
        return running is not None and running < parse_version(decision.target)
    assert _sweep_failures(sweep, upgrades) is None


def test_invariant_quiet_hours_hold_every_recommended_offer(sweep):
    assert _sweep_failures(sweep, lambda c, f, i, d: not (
        d.offer is not None and d.source == offer_policy.SOURCE_RECOMMENDED
        and i.in_quiet_hours)) is None


def test_invariant_a_recommended_offer_needs_a_known_good_battery(sweep):
    def battery_ok(case, flag, inputs, decision):
        if decision.offer is None or decision.source != offer_policy.SOURCE_RECOMMENDED:
            return True
        return (inputs.battery_mv is not None and inputs.battery_mv >= inputs.battery_min_mv
                and not inputs.battery_low_active)
    assert _sweep_failures(sweep, battery_ok) is None


def test_invariant_a_paused_release_is_never_offered(sweep):
    assert _sweep_failures(sweep, lambda c, f, i, d: not (
        d.offer is not None and d.target in i.registry["policy"]["paused"])) is None


def test_invariant_ask_me_without_the_accept_gets_no_plain_recommended_offer(sweep):
    def accepted(case, flag, inputs, decision):
        if decision.offer is None or decision.source != offer_policy.SOURCE_RECOMMENDED:
            return True
        return (inputs.update_mode == "auto" or inputs.accepted_version == decision.target
                or flag)
    assert _sweep_failures(sweep, accepted) is None


def test_invariant_critical_changes_only_ask_me_decisions_that_lacked_the_accept(sweep):
    for case, inputs, plain, _critical_inputs, critical in sweep:
        if plain != critical:
            assert plain.reason == "ask_not_accepted", f"case={case} {plain} -> {critical}"
            assert inputs.update_mode != "auto" and inputs.accepted_version != plain.target


def test_invariant_other_frames_rows_never_change_this_frames_decision(sweep):
    for case, inputs, decision, _critical_inputs, _critical in sweep:
        noisy = offer_policy.decide_offer(_sweep_inputs(case, critical=False, noise=True))
        assert noisy == decision, f"case={case}"


def test_the_sweep_runs_in_a_few_seconds():
    started = time.monotonic()
    count = sum(1 for case in _sweep_cases()
                if offer_policy.decide_offer(_sweep_inputs(case, critical=False)))
    assert count > 0
    assert time.monotonic() - started < 10
