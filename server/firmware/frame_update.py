# SPDX-License-Identifier: AGPL-3.0-only
"""What one frame runs, how its last installation ended and which update
state it is in, as plain values for the pages. Pure: a registry document, a
device report and a frame's update settings in, a value out.

The update state is derived from one `offer_policy.eligibility` call (the
rules the device server applies), never from a second copy of them. Every
fact is read from the named frame's own report entry and its own rows of the
type document, so another frame of the type can never change it.

There is deliberately no postponed state: with automatic updates off, the
promoted release stays available until the owner accepts it or switches
automatic updates on.

Imports `offer_policy`, `versions`, `update_settings` and `hardware` only.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from server import hardware
from server.firmware import offer_policy
from server.firmware.versions import COUNTED_FAILURES
from server.update_settings import UPDATE_MODE_ASK, OfferSettings

OWNER_STATES = ("none", "available", "pending", "critical")

HELD_QUIET_HOURS = "quiet_hours"

_DEFAULT_SETTINGS = OfferSettings(mode="auto", accepted_version=None, in_quiet_hours=False)
# Only the gates that read this request's own readings are left out of the
# held check: a battery at the install level never refuses.
_BATTERY_OK_MV = offer_policy.DEFAULT_BATTERY_MIN_MV


@dataclass(frozen=True)
class LastResult:
    """How the frame's last installation ended: `kind` is "installed",
    "failed" or "rollback", `version` the release it tried and `at` when.
    """

    kind: str
    version: str
    at: str


@dataclass(frozen=True)
class FrameUpdateState:
    """One frame's update facts. `owner_state` is one of OWNER_STATES;
    `target_version` and the summaries are set only while an update is
    available, pending or critical; `held` is "quiet_hours" while a due
    update waits for the frame's quiet hours to end; `attempts_used` counts
    this frame's failed installations of the current target; `reason` is the
    eligibility reason.
    """

    running_version: str | None
    reported_at: str | None
    last_result: LastResult | None
    owner_state: str
    target_version: str | None
    summary_en: str
    summary_fr: str
    critical: bool
    mode: str
    accepted_version: str | None
    held: str | None
    attempts_used: int
    reason: str


@dataclass(frozen=True)
class FrameRow:
    """One administrator row: a frame of the type and its own facts."""

    device_id: str
    running_version: str | None
    reported_at: str | None
    mode: str
    last_result: LastResult | None
    attempts_used: int
    accepted_version: str | None
    reason: str


def document_type(registry: Mapping[str, Any]) -> str:
    """The hardware type a type document belongs to; a document without the
    field is the legacy one.
    """
    value = registry.get("hardware_type")
    return value if isinstance(value, str) else hardware.LEGACY_KEY


def _entry_type(entry: Mapping[str, Any]) -> str:
    stored = entry.get("hardware_type")
    return stored if isinstance(stored, str) else hardware.LEGACY_KEY


def _device_entry(device_report: Mapping[str, Any], device_id: str | None) -> Mapping[str, Any] | None:
    devices = device_report.get("devices")
    if device_id is None or not isinstance(devices, Mapping):
        return None
    entry = devices.get(device_id)
    return entry if isinstance(entry, Mapping) else None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _registry_last_result(registry: Mapping[str, Any], device_id: str) -> LastResult | None:
    policy = registry.get("policy")
    rows = policy.get("last_result") if isinstance(policy, Mapping) else None
    row = rows.get(device_id) if isinstance(rows, Mapping) else None
    if not isinstance(row, Mapping):
        return None
    kind, version, at = row.get("kind"), _text(row.get("version")), _text(row.get("at"))
    if kind not in ("installed", "failed", "rollback") or version is None or at is None:
        return None
    return LastResult(str(kind), version, at)


def _event_kind(token: object) -> str | None:
    if token == "installed":
        return "installed"
    if token == "rollback":
        return "rollback"
    return "failed" if token in COUNTED_FAILURES else None


def _event_last_result(entry: Mapping[str, Any]) -> LastResult | None:
    """The frame's newest installation or counted-failure result event."""
    events = entry.get("events")
    best: tuple[int, LastResult] | None = None
    for event in events if isinstance(events, list) else []:
        if not isinstance(event, Mapping) or event.get("kind") != "result":
            continue
        seq, kind = event.get("seq"), _event_kind(event.get("token"))
        version, at = _text(event.get("version")), _text(event.get("at"))
        if not isinstance(seq, int) or isinstance(seq, bool):
            continue
        if kind is None or version is None or at is None:
            continue
        if best is None or seq > best[0]:
            best = (seq, LastResult(kind, version, at))
    return None if best is None else best[1]


def _last_result(
    registry: Mapping[str, Any], entry: Mapping[str, Any] | None, device_id: str | None,
) -> LastResult | None:
    if device_id is None:
        return None
    stored = _registry_last_result(registry, device_id)
    if stored is not None or entry is None:
        return stored
    return _event_last_result(entry)


def _owner_state(decision: offer_policy.OfferDecision, pointer_critical: bool, mode: str,
                 accepted: str | None) -> str:
    """"pending" for an offered target (a critical one for an ask-me frame
    that has not accepted it is "critical"), "available" for a target that
    waits for the owner's accept, "none" for anything else.
    """
    if decision.reason == "ask_not_accepted":
        return "available"
    if decision.reason != "offered":
        return "none"
    waiting = mode == UPDATE_MODE_ASK and accepted != decision.target
    return "critical" if pointer_critical and waiting else "pending"


def _inputs(
    registry: Mapping[str, Any], entry: Mapping[str, Any] | None, device_id: str,
    settings: OfferSettings, now: str, battery_mv: int | None,
) -> offer_policy.OfferInputs:
    return offer_policy.OfferInputs(
        registry=registry, hardware_type=document_type(registry), device_id=device_id,
        device_entry=entry, now=now, base_url="", battery_mv=battery_mv,
        in_quiet_hours=settings.in_quiet_hours, update_mode=settings.mode,
        accepted_version=settings.accepted_version)


def _pointer(registry: Mapping[str, Any]) -> Mapping[str, Any]:
    policy = registry.get("policy")
    pointer = policy.get("recommended") if isinstance(policy, Mapping) else None
    return pointer if isinstance(pointer, Mapping) else {}


def _summaries(pointer: Mapping[str, Any], target: str | None) -> tuple[str, str]:
    summary = pointer.get("summary")
    if target is None or pointer.get("version") != target or not isinstance(summary, Mapping):
        return "", ""
    return _text(summary.get("en")) or "", _text(summary.get("fr")) or ""


def _empty_state(settings: OfferSettings, entry: Mapping[str, Any] | None) -> FrameUpdateState:
    return FrameUpdateState(
        running_version=_text(entry.get("fw_version")) if entry else None,
        reported_at=_text(entry.get("reported_at")) if entry else None,
        last_result=None, owner_state="none", target_version=None,
        summary_en="", summary_fr="", critical=False, mode=settings.mode,
        accepted_version=settings.accepted_version, held=None, attempts_used=0,
        reason="no_target")


def frame_update_state(
    registry: Mapping[str, Any], device_report: Mapping[str, Any],
    device_id: str | None, settings: OfferSettings, now: str,
) -> FrameUpdateState:
    """The update facts of one frame. `device_id` is the frame's key in the
    device report; None (an unknown frame) has no running version and
    nothing due. The state comes from `offer_policy.eligibility`, and a due
    update is held when `offer_policy.decide_offer`, given a battery at the
    install level, would withhold it for quiet hours.
    """
    if device_id is None:
        return _empty_state(settings, None)
    entry = _device_entry(device_report, device_id)
    inputs = _inputs(registry, entry, device_id, settings, now, _BATTERY_OK_MV)
    decision = offer_policy.eligibility(inputs)
    pointer = _pointer(registry)
    state = _owner_state(
        decision, pointer.get("critical") is True and pointer.get("version") == decision.target,
        settings.mode, settings.accepted_version)
    target = decision.target if state != "none" else None
    held = None
    if state in ("pending", "critical"):
        if offer_policy.decide_offer(inputs).reason == "quiet_hours":
            held = HELD_QUIET_HOURS
    summary_en, summary_fr = _summaries(pointer, target)
    attempts = 0
    if decision.target is not None:
        attempts = offer_policy._device_attempts(
            registry, entry or {}, decision.target, device_id)
    return FrameUpdateState(
        running_version=_text((entry or {}).get("fw_version")),
        reported_at=_text((entry or {}).get("reported_at")),
        last_result=_last_result(registry, entry, device_id), owner_state=state,
        target_version=target, summary_en=summary_en, summary_fr=summary_fr,
        critical=state != "none" and pointer.get("critical") is True
        and pointer.get("version") == target,
        mode=settings.mode, accepted_version=settings.accepted_version, held=held,
        attempts_used=attempts, reason=decision.reason)


def frame_rows(
    registry: Mapping[str, Any], device_report: Mapping[str, Any],
    settings_by_device: Mapping[str, OfferSettings], now: str,
) -> list[FrameRow]:
    """One row per frame of the document's type in the report, ordered by
    device id. A frame with no stored settings reads as automatic.
    """
    wanted = document_type(registry)
    raw_devices = device_report.get("devices")
    devices: Mapping[str, Any] = raw_devices if isinstance(raw_devices, Mapping) else {}
    rows: list[FrameRow] = []
    for device_id in sorted(devices):
        entry = devices[device_id]
        if not isinstance(entry, Mapping) or _entry_type(entry) != wanted:
            continue
        settings = settings_by_device.get(device_id, _DEFAULT_SETTINGS)
        state = frame_update_state(registry, device_report, device_id, settings, now)
        rows.append(FrameRow(
            device_id=device_id, running_version=state.running_version,
            reported_at=state.reported_at, mode=state.mode,
            last_result=state.last_result, attempts_used=state.attempts_used,
            accepted_version=state.accepted_version, reason=state.reason))
    return rows
