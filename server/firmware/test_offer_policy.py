# SPDX-License-Identifier: AGPL-3.0-only
"""The pure offer decision: which release a frame is due for, and why not.

Every row builds a normalised type document, a device entry and the inputs
of one request, and asserts the offer and the reason of the decision.
"""
import hashlib

import pytest

from server import hardware
from server.firmware import offer_policy
from server.firmware import registry as registry_mod
from server.firmware.offer_policy import OfferInputs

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


def _pointer(version=TARGET, sha=None):
    return {
        "version": version, "sha256": sha or _sha(version), "set_at": NOW,
        "critical": False, "summary": {"en": "", "fr": ""},
    }


def _document(releases=(TARGET,), recommended=None, schedule=None,
              floor="fw-v1.0.0", reconciled_seq=0):
    return {
        "schema": 1, "floor_version": floor,
        "releases": [_release(v) if isinstance(v, str) else v for v in releases],
        "schedule": schedule, "last_outcome": None,
        "reconciled_seq": reconciled_seq,
        "policy": {
            "recommended": recommended, "paused": {}, "devices": {},
            "last_result": {}, "breaker": {},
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
