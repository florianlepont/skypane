# SPDX-License-Identifier: AGPL-3.0-only
"""The update facts of companion frames, as plain dicts a page can render.

The firmware registry and the device report key a frame by its MAC address;
the companion keys it by the fleet id. `frame_mac` is the one place that
maps one to the other: the address is read here, used to pick the frame's
own report entry and rows, and never returned. `frame_update_for` gives an
owner one frame's facts, `type_rows_for` gives an administrator one row per
frame of a hardware type. Neither carries a MAC, a token or another frame's
data.
`reset_frame_attempts` gives one frame its attempts back on one release from
the companion frame id, so the address never leaves this module.
"""
import sqlite3
import time
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from companion import device_scope, page_context, prefs
from server import device_config, fleet_db, history_db, update_settings
from server.firmware import frame_update, offer_policy
from server.firmware import registry as firmware_registry

# A row of facts about one frame: the administrator rows and the single-frame
# state carry the same fields these helpers read.
_Facts = frame_update.FrameRow | frame_update.FrameUpdateState


def frame_mac(root_state_dir: str, device: Any) -> str | None:
    """The frame's registered MAC from fleet.db, or None for a frame
    without a row (the synthetic live frame included) or when the database
    cannot be read. The address is a lookup key for this module only.
    """
    try:
        conn = fleet_db.connect_readonly(root_state_dir)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return None
    try:
        row = fleet_db.get_device(conn, device.id)
        mac = row["mac"] if row is not None else None
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return None
    finally:
        conn.close()
    return mac if isinstance(mac, str) and mac else None


def _clock(ctx: Any) -> tuple[str, float]:
    """(ISO time, epoch seconds) of the request: the context's own clock
    when it parses, else the wall clock.
    """
    now = ctx.now or history_db.utc_now_iso()
    try:
        parsed = datetime.fromisoformat(now)
    except ValueError:
        return history_db.utc_now_iso(), time.time()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return now, parsed.timestamp()


class _Loaded:
    """The fleet-wide documents one render reads: the type's registry and
    the device report, from the root state directory.
    """

    def __init__(self, ctx: Any, hardware_type: str) -> None:
        self.ctx = ctx
        self.root: str = ctx.root_state_dir or ctx.state_dir
        self.now, self.epoch = _clock(ctx)
        self.report: Mapping[str, Any] = firmware_registry.load_device_report(self.root)
        self.registry: Mapping[str, Any] | None
        try:
            self.registry = firmware_registry.load_registry(self.root, hardware_type)
        except ValueError:
            self.registry = None

    def settings(self, device: Any) -> update_settings.OfferSettings:
        cfg = device_config.load_device_config(device.state_dir)
        return update_settings.offer_settings(cfg, self.epoch)


def _attempts_version(
    loaded: _Loaded, device: Any, mac: str | None, settings: update_settings.OfferSettings,
) -> str | None:
    """The release the frame used up its attempts on, or None while it has
    attempts left (or no registered address)."""
    registry = loaded.registry
    if mac is None or registry is None:
        return None
    devices = loaded.report.get("devices")
    entry = devices.get(mac) if isinstance(devices, dict) else None
    decision = offer_policy.eligibility(offer_policy.OfferInputs(
        registry=registry, hardware_type=device.hardware_type, device_id=mac,
        device_entry=entry if isinstance(entry, dict) else None, now=loaded.now,
        base_url="", update_mode=settings.mode, accepted_version=settings.accepted_version))
    return decision.target if decision.reason == "attempts" else None


def _result_dict(result: frame_update.LastResult | None) -> dict[str, str] | None:
    if result is None:
        return None
    return {"kind": result.kind, "version": result.version, "at": result.at}


def _first_note(registry: Mapping[str, Any], version: str | None) -> str:
    for release in registry.get("releases", []):
        if release.get("version") != version:
            continue
        notes = release.get("notes")
        if isinstance(notes, list) and notes and isinstance(notes[0], str):
            return notes[0]
    return ""


def _notes(registry: Mapping[str, Any], version: str | None) -> list[str]:
    """The release's notes as plain strings, in the order they are stored."""
    for release in registry.get("releases", []):
        if release.get("version") != version:
            continue
        notes = release.get("notes")
        if not isinstance(notes, list):
            return []
        return [note for note in notes if isinstance(note, str) and note.strip()]
    return []


def _summary(registry: Mapping[str, Any], state: frame_update.FrameUpdateState) -> str:
    """The owner summary in the request language, else the English one,
    else the release's first note.
    """
    chosen = state.summary_fr if prefs.current_lang() == "fr" else state.summary_en
    return chosen or state.summary_en or _first_note(registry, state.target_version)


def _state_for(
    loaded: _Loaded, device: Any,
) -> tuple[Mapping[str, Any], frame_update.FrameUpdateState, str | None]:
    """(registry, state, release its attempts ran out on) of one frame; a type
    this host cannot read has an empty registry and nothing due.
    """
    settings = loaded.settings(device)
    registry = loaded.registry
    mac = frame_mac(loaded.root, device)
    state = frame_update.frame_update_state(
        registry if registry is not None else {}, loaded.report, mac, settings, loaded.now)
    return (
        registry if registry is not None else {}, state,
        _attempts_version(loaded, device, mac, settings))


def frame_update_for(ctx: Any, device: Any) -> dict[str, Any]:
    """One frame's update facts for its owner: the running version, the
    last report time, how its last installation ended, the update state
    (none, available, pending or critical), the target version with its
    summary in the request language and the release's notes, whether it is
    critical, the frame's
    mode, the version its owner accepted, whether a due update is held for
    quiet hours, the attempts used on the target and the reason. Plain
    values only, with no identifier of the frame.
    """
    ctx = page_context.coerce(ctx)
    loaded = _Loaded(ctx, device.hardware_type)
    registry, state, used_up_on = _state_for(loaded, device)
    return {
        "running_version": state.running_version,
        "reported_at": state.reported_at,
        "last_result": _result_dict(state.last_result),
        "owner_state": state.owner_state,
        "target_version": state.target_version,
        "summary": _summary(registry, state) if state.target_version else "",
        "notes": _notes(registry, state.target_version) if state.target_version else [],
        "critical": state.critical,
        "mode": state.mode,
        "accepted_version": state.accepted_version,
        "held": state.held,
        "attempts_used": state.attempts_used,
        "attempts_version": used_up_on,
        "reason": state.reason,
    }


def _row_for(device: Any, row: _Facts, used_up_on: str | None) -> dict[str, Any]:
    return {
        "id": device.id,
        "name": device.name,
        "running_version": row.running_version,
        "reported_at": row.reported_at,
        "mode": row.mode,
        "last_result": _result_dict(row.last_result),
        "attempts_used": row.attempts_used,
        "attempts_version": used_up_on,
        "accepted_version": row.accepted_version,
        "reason": row.reason,
    }


def type_rows_for(ctx: Any, hardware_type: str) -> list[dict[str, Any]]:
    """One administrator row per companion frame of `hardware_type`, keyed
    by the companion frame id and name, never by the MAC. A frame the
    device report does not list yet has a row with nothing running.
    """
    ctx = page_context.coerce(ctx)
    loaded = _Loaded(ctx, hardware_type)
    devices = [
        d for d in device_scope.load_devices(loaded.root)
        if d.hardware_type == hardware_type
    ]
    registry = loaded.registry if loaded.registry is not None else {}
    macs = {d.id: frame_mac(loaded.root, d) for d in devices}
    settings = {
        mac: loaded.settings(d) for d in devices if (mac := macs[d.id]) is not None}
    listed = {
        row.device_id: row
        for row in frame_update.frame_rows(registry, loaded.report, settings, loaded.now)}
    rows = []
    for device in devices:
        mac = macs[device.id]
        row: _Facts | None = listed.get(mac) if mac is not None else None
        if row is None:
            row = frame_update.frame_update_state(
                registry, loaded.report, mac, loaded.settings(device), loaded.now)
        rows.append(_row_for(device, row, _attempts_version(
            loaded, device, mac, loaded.settings(device))))
    return rows


def reset_frame_attempts(root_state_dir: str, device: Any, version: str) -> str:
    """Give `device` its attempts back on `version`: "reset", "none" when it
    has not used up its attempts there, or "no_frame" for a frame without a
    registered address. Raises what the registry raises (an unreadable or
    locked document).
    """
    mac = frame_mac(root_state_dir, device)
    if mac is None:
        return "no_frame"
    loaded = _Loaded(
        page_context.coerce({"state_dir": root_state_dir, "root_state_dir": root_state_dir}),
        device.hardware_type)
    used_up_on = _attempts_version(
        loaded, device, mac, loaded.settings(device))
    if used_up_on != version:
        return "none"
    outcome: str = firmware_registry.reset_attempts(
        root_state_dir, version, mac, hardware_type=device.hardware_type)
    return outcome
