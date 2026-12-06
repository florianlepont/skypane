# SPDX-License-Identifier: AGPL-3.0-only
"""The pure decision of which firmware release, if any, one frame is offered
at one poll. A value in, a value out: no file is opened and no clock is read,
every timestamp and every reading is a field of `OfferInputs`.

Two sources can name a target for a frame:

* the administrator's explicit schedule (`scheduled_rules`), the long-standing
  rule set: any release that differs from the running one, a downgrade
  included, offered to every frame of the type until it has installed it;
* the recommended release of the frame's hardware type (the document's
  `policy.recommended`), which only ever moves a frame to a newer build and
  follows the frame's own update mode: an "ask me" frame is offered it only
  once its owner accepted exactly that version, unless the release is
  critical.

A paused release (a key of `policy.paused`) is offered through neither
source. Every decision reads the requesting frame's own data and the type
document, never another frame's.

`eligibility` applies the policy gates alone, which is what a page needs to
say whether a release is due for a frame. `decide_offer` adds the gates that
depend on this request for the sources that are subject to them, and is what
the device server calls: quiet hours hold the recommended release only; the
battery reading holds both sources below the install level, the schedule only
on a known reading (an unknown one passes), the recommended release also on an
unknown one.

Imports only the standard library and `server.firmware.versions`, so the
offer, registry and device-server code depend on it and never the reverse.
"""
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from server.firmware.versions import (
    COUNTED_FAILURES,
    FLOOR_VERSION,
    MAX_ATTEMPTS,
    at_or_above_floor,
    parse_version,
)

SOURCE_SCHEDULED = "scheduled"
SOURCE_RECOMMENDED = "recommended"

# Why a frame is, or is not, offered a release. Closed: a page or a log maps
# each value to one sentence.
REASONS = (
    "no_target", "integrity", "paused", "same_version", "below_floor",
    "not_newer", "attempts", "trial_pending", "ask_not_accepted",
    "quiet_hours", "battery", "offered",
)

# The sources held by quiet hours: the recommended release only. The
# administrator's explicit schedule is a deliberate, supervised action and
# goes out at the frame's next wake whatever the quiet-hours window.
_QUIET_HOURS_GATED_SOURCES = (SOURCE_RECOMMENDED,)

# The sources held by this request's battery reading. Both are held below the
# install level; they differ on an unknown reading. The recommended release
# is refused without a reading (an unattended update is never started blind).
# The schedule is refused only by a KNOWN reading below the level (or by the
# battery-low latch in `scheduled_rules`), so a frame that reports no reading
# or the unknown sentinel is not stranded without its scheduled update.
_BATTERY_GATED_SOURCES = (SOURCE_RECOMMENDED, SOURCE_SCHEDULED)

# The battery level an installation needs on the server side, in millivolts
# (the hardware profile's recover level at the time of writing); callers pass
# the profile's own value in `OfferInputs.battery_min_mv`.
DEFAULT_BATTERY_MIN_MV = 3700


@dataclass(frozen=True)
class OfferInputs:
    """Everything one decision reads. `registry` is a normalised type
    document, `device_entry` the frame's report entry (None for a frame that
    never reported), `now` an ISO timestamp supplied by the caller.
    `update_mode` is "auto" or anything else, which reads as "ask me".
    """

    registry: Mapping[str, Any]
    hardware_type: str | None
    device_id: str
    device_entry: Mapping[str, Any] | None
    now: str
    base_url: str
    battery_mv: int | None = None
    battery_low_active: bool = False
    battery_min_mv: int = DEFAULT_BATTERY_MIN_MV
    in_quiet_hours: bool = False
    update_mode: str = "auto"
    accepted_version: str | None = None


@dataclass(frozen=True)
class OfferDecision:
    """`offer` is exactly the four device-protocol fields (`version`, `url`,
    `sha256`, `size`) or None; `reason` is one of REASONS; `source` and
    `target` name where the target came from and which version it is, and
    stay set when the offer itself is withheld.
    """

    offer: dict[str, Any] | None
    reason: str
    source: str | None
    target: str | None


def _find_release(registry: Mapping[str, Any], version: object) -> dict[str, Any] | None:
    releases: list[dict[str, Any]] = registry.get("releases", [])
    for release in releases:
        if release.get("version") == version:
            return release
    return None


def _offer_for(release: Mapping[str, Any], base_url: str) -> dict[str, Any]:
    """The device-protocol offer for a release: the download URL is the
    content address of the image under `base_url`.
    """
    sha256: str = release["sha256"]
    return {
        "version": release["version"],
        "url": base_url.rstrip("/") + "/fw/" + sha256 + ".bin",
        "sha256": "sha256:" + sha256,
        "size": release["size"],
    }


def _unreconciled_counted_failures(
    entry: Mapping[str, Any], schedule_id: object, reconciled_seq: int,
) -> int:
    """The counted failures of this schedule that the registry has not yet
    folded into the schedule's own attempt counter.
    """
    failures = 0
    for event in entry.get("events", []):
        if event.get("kind") != "result" or event.get("schedule_id") != schedule_id:
            continue
        seq = event.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= reconciled_seq:
            continue
        if event.get("token") in COUNTED_FAILURES:
            failures += 1
    return failures


def scheduled_rules(
    registry: Mapping[str, Any],
    device_entry: Mapping[str, Any] | None,
    battery_low_active: bool,
    base_url: str,
    device_id: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """The explicit schedule's rule set: the offer (or None) with the reason
    of the first rule that refuses. There is deliberately no quiet-hours or
    display-off input: a scheduled update goes out at the frame's next wake
    whatever the mode. Without a `device_id` the attempts rule is the
    schedule's own type-wide counter; with one it is that frame's attempts
    on the scheduled release.
    """
    if device_id is not None:
        registry = _scheduled_for_frame(registry, device_id)
    if battery_low_active:
        return None, "battery"
    schedule = registry.get("schedule")
    if schedule is None or schedule.get("state") == "failed":
        return None, "no_target"
    version = schedule.get("version")
    entry: Mapping[str, Any] = device_entry or {}
    reported_version = entry.get("fw_version")
    if version == reported_version:
        return None, "same_version"
    floor_version = registry.get("floor_version", FLOOR_VERSION)
    if not at_or_above_floor(version, floor_version):
        return None, "below_floor"
    # A frame whose own reported version cannot reach the floor (a pre-OTA
    # build's raw `git describe`, for instance) can never confirm, replace or
    # roll back an installation, and an offer it cannot act on would leave
    # the schedule permanently "offered" and so permanently un-cancellable.
    # No report at all is the ordinary state of a frame before its first
    # poll, not evidence of an ineligible frame, so it is let through.
    if reported_version is not None and not at_or_above_floor(reported_version, floor_version):
        return None, "below_floor"
    attempts = int(schedule.get("attempts", 0)) + _unreconciled_counted_failures(
        entry, schedule.get("id"), int(registry.get("reconciled_seq", 0)))
    if attempts >= MAX_ATTEMPTS:
        return None, "attempts"
    release = _find_release(registry, version)
    if release is None:
        return None, "integrity"
    return _offer_for(release, base_url), "offered"


def _scheduled_for_frame(registry: Mapping[str, Any], device_id: str) -> Mapping[str, Any]:
    """The document as one frame sees its schedule: the schedule's attempts
    are this frame's own persisted count on the scheduled release, so the
    rule set (this module's or an injected one) judges the frame by its own
    failures and never by another frame's.
    """
    schedule = registry.get("schedule")
    if not isinstance(schedule, Mapping):
        return registry
    version = schedule.get("version")
    attempts = _persisted_attempts(registry, version, device_id) if isinstance(version, str) else 0
    return {**registry, "schedule": {**schedule, "attempts": attempts}}


# The signature of a schedule rule set: `scheduled_rules` is the default. The
# device server passes its own through `decide_offer` so the one place that
# serves the schedule offer stays replaceable where it runs.
ScheduleRules = Callable[
    [Mapping[str, Any], Mapping[str, Any] | None, bool, str],
    tuple[dict[str, Any] | None, str],
]


def _schedule_is_due(registry: Mapping[str, Any], device_id: str) -> bool:
    """True while the explicit schedule is open and this frame has not
    installed it: such a frame follows the schedule and never the
    recommended release.
    """
    schedule = registry.get("schedule")
    if not isinstance(schedule, Mapping) or schedule.get("state") != "scheduled":
        return False
    installed_by = schedule.get("installed_by")
    return not (isinstance(installed_by, Mapping) and device_id in installed_by)


def _policy_map(registry: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    """One map of the document's policy object; empty when the policy, the
    map or its shape is missing or unreadable.
    """
    policy = registry.get("policy")
    if not isinstance(policy, Mapping):
        return {}
    value = policy.get(key)
    return value if isinstance(value, Mapping) else {}


def _is_paused(registry: Mapping[str, Any], version: object) -> bool:
    return isinstance(version, str) and version in _policy_map(registry, "paused")


def _result_events(entry: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The frame's result events that carry an integer sequence number."""
    events = entry.get("events")
    if not isinstance(events, list):
        return []
    return [
        event for event in events
        if isinstance(event, Mapping) and event.get("kind") == "result"
        and isinstance(event.get("seq"), int) and not isinstance(event.get("seq"), bool)
    ]


def _trial_pending(entry: Mapping[str, Any]) -> bool:
    """True when the frame's newest result is a trial of the build it runs:
    the new image booted and has not yet been confirmed or rolled back.
    """
    results = _result_events(entry)
    if not results:
        return False
    newest = max(results, key=lambda event: event["seq"])
    running = entry.get("fw_version")
    return newest.get("token") == "trial" and running is not None and (
        newest.get("version") == running)


def _persisted_attempts(registry: Mapping[str, Any], target: str, device_id: str) -> int:
    per_version = _policy_map(registry, "devices").get(target)
    row = per_version.get(device_id) if isinstance(per_version, Mapping) else None
    attempts = row.get("attempts") if isinstance(row, Mapping) else None
    if isinstance(attempts, int) and not isinstance(attempts, bool) and attempts > 0:
        return attempts
    return 0


def _device_attempts(
    registry: Mapping[str, Any], entry: Mapping[str, Any], target: str, device_id: str,
) -> int:
    """This frame's counted failures on `target`: the persisted count plus
    its own unreconciled result events for that version.
    """
    reconciled = registry.get("reconciled_seq", 0)
    reconciled_seq = reconciled if isinstance(reconciled, int) else 0
    tail = sum(
        1 for event in _result_events(entry)
        if event["seq"] > reconciled_seq
        and event.get("token") in COUNTED_FAILURES
        and event.get("version") == target
    )
    return _persisted_attempts(registry, target, device_id) + tail


def _scheduled_decision(inputs: OfferInputs, rules: ScheduleRules) -> OfferDecision:
    """The schedule's gates: integrity, pause, the schedule rule set, then a
    pending trial. The frame's mode and quiet hours do not apply (the request's
    battery reading is applied by `decide_offer`), and the target may be older
    than the running build.
    """
    schedule = inputs.registry["schedule"]
    target: str = schedule.get("version")
    release = _find_release(inputs.registry, target)
    if release is None or release.get("hardware_type") != inputs.hardware_type:
        return OfferDecision(None, "integrity", SOURCE_SCHEDULED, target)
    if _is_paused(inputs.registry, target):
        return OfferDecision(None, "paused", SOURCE_SCHEDULED, target)
    offer, reason = rules(
        _scheduled_for_frame(inputs.registry, inputs.device_id), inputs.device_entry, inputs.battery_low_active, inputs.base_url)
    if offer is not None and _trial_pending(inputs.device_entry or {}):
        return OfferDecision(None, "trial_pending", SOURCE_SCHEDULED, target)
    return OfferDecision(offer, reason, SOURCE_SCHEDULED, target)


def _recommended_pointer(registry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    policy = registry.get("policy")
    if not isinstance(policy, Mapping):
        return None
    pointer = policy.get("recommended")
    return pointer if isinstance(pointer, Mapping) else None


def _pointer_integrity_ok(
    registry: Mapping[str, Any], pointer: Mapping[str, Any], hardware_type: str | None,
) -> dict[str, Any] | None:
    """The release the pointer names when it is a trustworthy target for
    `hardware_type`: it is a release of this very document, built for this
    type, its digest is the one the pointer recorded and it is not a bench
    build. None otherwise.
    """
    release = _find_release(registry, pointer.get("version"))
    if release is None:
        return None
    if release.get("hardware_type") != hardware_type:
        return None
    if release.get("sha256") != pointer.get("sha256") or release.get("bench"):
        return None
    return release


def _version_gate(inputs: OfferInputs, target: str) -> str | None:
    """The same-version, floor and upgrade-only rules. Anything that does
    not order strictly below the target (an unknown or unparsable version, a
    tie on the number, a newer build) is refused.
    """
    entry: Mapping[str, Any] = inputs.device_entry or {}
    reported = entry.get("fw_version")
    if reported == target:
        return "same_version"
    floor_version = inputs.registry.get("floor_version", FLOOR_VERSION)
    if not at_or_above_floor(target, floor_version):
        return "below_floor"
    reported_parsed = parse_version(reported)
    floor_parsed = parse_version(floor_version)
    if reported_parsed is not None and floor_parsed is not None and reported_parsed < floor_parsed:
        return "below_floor"
    target_parsed = parse_version(target)
    if reported_parsed is None or target_parsed is None or reported_parsed >= target_parsed:
        return "not_newer"
    return None


def _mode_gate(inputs: OfferInputs, pointer: Mapping[str, Any], target: str) -> str | None:
    """The frame's own choice. Automatic passes. Anything else is "ask me":
    it passes once the owner accepted exactly this version, or when the
    release is critical. Critical lifts only this gate.
    """
    if inputs.update_mode == "auto":
        return None
    if inputs.accepted_version == target or pointer.get("critical") is True:
        return None
    return "ask_not_accepted"


def _recommended_decision(inputs: OfferInputs, pointer: Mapping[str, Any]) -> OfferDecision:
    """The recommended source's gates, in order: integrity, pause, version,
    this frame's attempts, a pending trial, then its update mode.
    """
    target: str = pointer["version"]

    def withheld(reason: str) -> OfferDecision:
        return OfferDecision(None, reason, SOURCE_RECOMMENDED, target)

    release = _pointer_integrity_ok(inputs.registry, pointer, inputs.hardware_type)
    if release is None:
        return withheld("integrity")
    if _is_paused(inputs.registry, target):
        return withheld("paused")
    refusal = _version_gate(inputs, target)
    if refusal is not None:
        return withheld(refusal)
    entry: Mapping[str, Any] = inputs.device_entry or {}
    if _device_attempts(inputs.registry, entry, target, inputs.device_id) >= MAX_ATTEMPTS:
        return withheld("attempts")
    if _trial_pending(entry):
        return withheld("trial_pending")
    refusal = _mode_gate(inputs, pointer, target)
    if refusal is not None:
        return withheld(refusal)
    return OfferDecision(
        _offer_for(release, inputs.base_url), "offered", SOURCE_RECOMMENDED, target)


def eligibility(
    inputs: OfferInputs, schedule_rules: ScheduleRules = scheduled_rules,
) -> OfferDecision:
    """The policy gates alone, with no quiet-hours or battery gate: which
    release this frame is due for, or why none is. A frame whose hardware
    type is unresolved has no target. `schedule_rules` is the rule set the
    explicit schedule is judged by.
    """
    no_target = OfferDecision(None, "no_target", None, None)
    if inputs.hardware_type is None:
        return no_target
    if _schedule_is_due(inputs.registry, inputs.device_id):
        return _scheduled_decision(inputs, schedule_rules)
    pointer = _recommended_pointer(inputs.registry)
    if pointer is None:
        return no_target
    return _recommended_decision(inputs, pointer)


def _battery_refuses(inputs: OfferInputs, source: str | None) -> bool:
    """True when this request's battery reading holds the offer of `source`.
    A reading below the install level always holds it, and so does the
    battery-low latch. An unknown reading (absent, or the device's zero
    sentinel) holds the recommended release but not the schedule.
    """
    if inputs.battery_low_active:
        return True
    mv = inputs.battery_mv
    if mv is None or mv <= 0:
        return source != SOURCE_SCHEDULED
    return mv < inputs.battery_min_mv


def decide_offer(
    inputs: OfferInputs, schedule_rules: ScheduleRules = scheduled_rules,
) -> OfferDecision:
    """`eligibility`, then the gates of this request: quiet hours first (the
    recommended source only), then the battery reading (both sources, see
    `_BATTERY_GATED_SOURCES`). A withheld decision keeps its source and
    target and has no offer.
    """
    decision = eligibility(inputs, schedule_rules)
    if decision.offer is None:
        return decision
    if inputs.in_quiet_hours and decision.source in _QUIET_HOURS_GATED_SOURCES:
        return replace(decision, offer=None, reason="quiet_hours")
    if decision.source in _BATTERY_GATED_SOURCES and _battery_refuses(inputs, decision.source):
        return replace(decision, offer=None, reason="battery")
    return decision
