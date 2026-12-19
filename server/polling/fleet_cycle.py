# SPDX-License-Identifier: AGPL-3.0-only
"""Fleet poll cycle: which devices to serve, grouped by the zone they poll.

`load_fleet` lists the devices of the state root, `runnable_devices` drops
the ones this cycle must not serve, and `plan_zones` groups the rest by
exact zone so one upstream request set serves every device in a zone.
Device directories come only from `device_dirs.resolve_state_dir` on the
stored `state_path`; a row that does not resolve is skipped, never joined
onto a path. With no readable fleet.db the fleet is empty: there is
nothing to serve.
"""

from __future__ import annotations

import dataclasses
import os
import sqlite3
import sys
import time
import traceback
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from server import (
    detection,
    device_config,
    device_dirs,
    fleet_db,
    frame_calibration,
    frame_profile,
    frame_window,
    hardware,
    history_db,
    metrics_backfill,
    panel_format,
    poll_cycle,
    state_store,
)
from server.plane import detect
from server.firmware import registry as firmware_registry
from server.plane.shared_route_cache import SharedRouteTransport
from server.polling import fleet_zones, request_budget, zone_fetch

# No new zone or device starts after this many seconds into a run. The timer
# fires every 30 s, so a longer run would delay every frame's next cycle;
# one zone costs two spaced requests, so roughly a dozen zones fit.
FLEET_START_DEADLINE_S = 25.0

STATUS_OK = "ok"
STATUS_HELD = "held"
STATUS_BUSY = "busy"
STATUS_FAILED = "failed"
STATUS_DEFERRED = "deferred"
STATUS_SKIPPED = "skipped"
STATUS_STALE_ZONE = "stale_zone"

Resolver = Callable[["FleetDevice"], "tuple[fleet_zones.Zone, dict[str, Any]]"]


@dataclass(frozen=True)
class FleetDevice:
    """One device the cycle may serve."""

    id: str
    state_dir: str
    hardware_type: str
    created_epoch: float | None
    # The device's own assigned location, or None when it has none.
    location: tuple[float, float] | None = None
    # The frame's own margins (hidden pixels left, top, right, bottom), or
    # None when it has none and is drawn in its type's window.
    margins: frame_window.Margins | None = None
    # True while the frame's calibration record is active and its type takes a
    # window: the poll then gives it the calibration screen and no flight data.
    calibrating: bool = False
    # True when the frame shows photos: it joins no zone, costs no ADS-B
    # request, and its cycle keeps the panel it already shows.
    photo: bool = False


@dataclass
class ZoneGroup:
    """The devices that share one zone, plus the geofence that defines it."""

    zone: fleet_zones.Zone
    geofence: dict[str, Any]
    devices: list[FleetDevice] = field(default_factory=list)


@dataclass
class ZonePlan:
    """Grouping result: zones keyed by zone key, held devices, unresolved ones."""

    zones: dict[str, ZoneGroup] = field(default_factory=dict)
    held: list[FleetDevice] = field(default_factory=list)
    unzoned: list[FleetDevice] = field(default_factory=list)


def _created_epoch(raw: object) -> float | None:
    try:
        parsed = datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _device_from_row(
    root: str,
    row: sqlite3.Row,
    locations: Mapping[str, tuple[float, float]] | None = None,
    windows: Mapping[str, frame_calibration.FrameWindow] | None = None,
    profiles: Mapping[str, str] | None = None,
) -> FleetDevice:
    """A FleetDevice for the row; ValueError when its state_path is unusable."""
    state_path = str(row["state_path"])
    state_dir = device_dirs.resolve_state_dir(root, state_path)
    if not os.path.isdir(state_dir):
        raise ValueError("device directory is missing")
    return FleetDevice(
        id=str(row["id"]),
        state_dir=state_dir,
        hardware_type=str(row["hardware_type"]),
        created_epoch=_created_epoch(row["created_at"]),
        location=(locations or {}).get(str(row["id"])),
        margins=_margins_of(row, windows),
        calibrating=_calibrating_of(row, windows),
        photo=_photo_of(row, state_dir, profiles),
    )


def _photo_of(row: sqlite3.Row, state_dir: str, profiles: Mapping[str, str] | None) -> bool:
    """Whether the frame shows photos now. Only a Both frame reads its
    configuration, so a Plane frame costs no extra read; an unreadable
    configuration leaves a Both frame on planes."""
    profile = frame_profile.normalise_profile((profiles or {}).get(str(row["mac"])))
    if profile == frame_profile.PROFILE_PHOTO:
        return True
    if profile != frame_profile.PROFILE_BOTH:
        return False
    try:
        cfg = device_config.load_device_config(state_dir)
    except (OSError, ValueError):
        cfg = {}
    return frame_profile.effective_mode(profile, cfg) == frame_profile.MODE_PHOTO


def _margins_of(
    row: sqlite3.Row, windows: Mapping[str, frame_calibration.FrameWindow] | None,
) -> frame_window.Margins | None:
    frame = (windows or {}).get(str(row["mac"]))
    return None if frame is None else frame.margins


def _calibrating_of(
    row: sqlite3.Row, windows: Mapping[str, frame_calibration.FrameWindow] | None,
) -> bool:
    """Whether the frame's calibration record is active. A type that takes no
    window never is: a stray record must not hold the portrait frame back."""
    frame = (windows or {}).get(str(row["mac"]))
    if frame is None or not frame.calibrating:
        return False
    profile = hardware.REGISTRY.get(str(row["hardware_type"]))
    return profile is not None and frame_window.takes_window(profile)


_FleetRows = tuple[
    list[sqlite3.Row],
    dict[str, tuple[float, float]],
    dict[str, frame_calibration.FrameWindow],
    dict[str, str],
]


def _fleet_rows(root: str, now: float) -> _FleetRows:
    """Device rows of a migrated, readable fleet.db, each device's own
    location coordinates, each frame's own window and each frame's stored
    profile by MAC, read on one read-only connection; ([], {}, {}, {}) on any
    problem. An unreadable location, window or profile read leaves the
    devices without a location or window, or on planes, never without a
    row."""
    try:
        conn = fleet_db.connect_readonly(root)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return [], {}, {}, {}
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            return [], {}, {}, {}
        rows = fleet_db.list_devices(conn)
        try:
            locations = fleet_db.device_coordinates(conn)
        except (sqlite3.Error, ValueError, TypeError):
            locations = {}
        try:
            windows = frame_calibration.fleet_windows(conn, int(now))
        except (sqlite3.Error, ValueError, TypeError, OverflowError):
            windows = {}
        try:
            profiles = frame_profile.fleet_profiles(conn)
        except (sqlite3.Error, ValueError, TypeError):
            profiles = {}
        return rows, locations, windows, profiles
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return [], {}, {}, {}
    finally:
        conn.close()


def load_fleet(root: str, now: float | None = None) -> list[FleetDevice]:
    """The devices stored in fleet.db.

    Empty when fleet.db is absent, unreadable or not migrated. A bad row is
    logged and skipped without affecting the others.
    """
    devices: list[FleetDevice] = []
    rows, locations, windows, profiles = _fleet_rows(root, time.time() if now is None else now)
    for row in rows:
        try:
            device = _device_from_row(root, row, locations, windows, profiles)
        except (ValueError, KeyError, IndexError, TypeError):
            print("fleet: skipping a device row with an unusable state_path", file=sys.stderr)
            continue
        devices.append(device)
    return devices


def last_check_in_epoch(state_dir: str) -> float | None:
    """Epoch seconds of the newest check-in recorded for this directory, or None."""
    try:
        if os.path.exists(history_db.history_db_path(state_dir)):
            with history_db.open_db(state_dir) as conn:
                row = history_db.latest_device_health(conn)
            if row is not None:
                parsed = history_db.instant_or_none(row.get("ts"))
                if parsed is not None:
                    return float(parsed.timestamp())
    except (sqlite3.Error, OSError, ValueError, TypeError):
        pass
    return state_store.load_battery_received_at(state_dir)


def _renders_here(device: FleetDevice, environ: Mapping[str, str] | None) -> bool:
    try:
        profile = hardware.get_profile(
            device.hardware_type, os.environ if environ is None else environ)
    except hardware.UnknownHardwareType:
        return False
    if profile.layout_family == hardware.LAYOUT_LANDSCAPE:
        return True
    return (
        profile.layout_family == hardware.LAYOUT_PORTRAIT
        and (profile.width, profile.height) == (panel_format.WIDTH, panel_format.HEIGHT))


def _cycle_profile_kwargs(device: FleetDevice) -> dict[str, Any]:
    """`profile` keyword for a device's cycle: its hardware profile, with the
    frame's own window when it has one (the registry object itself when not)."""
    try:
        profile = hardware.get_profile(device.hardware_type, os.environ)
    except hardware.UnknownHardwareType:
        return {}
    return {"profile": frame_window.resolve_profile(profile, device.margins)}


def runnable_devices(
    devices: Iterable[FleetDevice],
    now: float,
    environ: Mapping[str, str] | None = None,
) -> tuple[list[FleetDevice], list[tuple[str, str]]]:
    """Split `devices` into those to serve and (id, reason) pairs skipped.

    A device is skipped when its hardware cannot be rendered by this cycle or
    when it has been inactive too long.
    """
    keep: list[FleetDevice] = []
    skipped: list[tuple[str, str]] = []
    for device in devices:
        if not _renders_here(device, environ):
            skipped.append((device.id, "unsupported_hardware"))
        elif not fleet_zones.device_is_active(
            device.created_epoch, last_check_in_epoch(device.state_dir), now
        ):
            skipped.append((device.id, "inactive"))
        else:
            keep.append(device)
    return keep, skipped


def detection_resolver(geofence_path: str | None) -> Resolver:
    """Resolver giving each device the zone of its own detection setting.

    Devices of one airport on different runways share one zone (the zone is
    the airport's), so the group's stored geofence belongs to whichever
    device came first and is never used for selection: every device's cycle
    builds its own spec from the same stored setting. Nothing is cached per
    run, so a setting saved between cycles takes effect on the next one.
    `geofence_path` is only read for the legacy Orly ids when the kill
    switch is on; a missing file then raises OSError (the device is unzoned).
    """

    def resolve(device: FleetDevice) -> tuple[fleet_zones.Zone, dict[str, Any]]:
        cfg = device_config.load_device_config(device.state_dir)
        spec = detection.spec_for(cfg, device.location, legacy_geofence_path=geofence_path)
        if spec.no_location:
            raise detection.NoLocationError("no usable location")
        return spec.zone, spec.geofence

    return resolve


def plan_zones(
    devices: Iterable[FleetDevice],
    resolver: Resolver,
    hold_of: Callable[[str], str | None] | None = None,
) -> ZonePlan:
    """Group non-held devices by exact zone key.

    A held device (battery critical, display off, quiet hours) joins no zone
    so a zone made only of held devices costs no request. A device in
    position mode without a usable location also joins no zone and is
    served like a held device, so its set-a-location screen still renders.
    A device whose calibration screen is on needs no flight data and is
    served the same way. A device whose zone cannot be resolved lands in `unzoned`.
    A frame that shows photos is held first, before any hold or zone read: it
    never asks the ADS-B sources for anything.
    """
    peek = hold_of if hold_of is not None else poll_cycle.peek_hold
    plan = ZonePlan()
    for device in devices:
        if device.photo:
            plan.held.append(device)
            continue
        if peek(device.state_dir) is not None or device.calibrating:
            plan.held.append(device)
            continue
        try:
            zone, geofence = resolver(device)
        except detection.NoLocationError:
            plan.held.append(device)
            continue
        except (OSError, ValueError, KeyError, TypeError):
            plan.unzoned.append(device)
            continue
        group = plan.zones.get(zone.key)
        if group is None:
            group = plan.zones[zone.key] = ZoneGroup(zone, geofence)
        group.devices.append(device)
    return plan


@dataclass
class DeviceOutcome:
    """What happened to one device in a run."""

    device_id: str
    status: str
    detail: str = ""
    trace: str = ""


@dataclass
class FleetResult:
    """Per-device outcomes plus how many zone fetches and providers were used."""

    outcomes: list[DeviceOutcome] = field(default_factory=list)
    zone_fetches: int = 0
    requests: int = 0

    def count(self, status: str) -> int:
        return sum(1 for outcome in self.outcomes if outcome.status == status)


def _failed_fetch() -> zone_fetch.ZoneFetch:
    """A zone whose fetch blew up: every provider counts as failed."""
    names = tuple(detect.DEFAULT_PROVIDER_ORDER)
    return zone_fetch.ZoneFetch((), names, names)


def _last_run(device: FleetDevice) -> float:
    try:
        path = os.path.join(device.state_dir, state_store.POLL_STATE_FILENAME)
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


class _FleetRun:
    """One run's collaborators and the steps that serve zones and devices."""

    def __init__(
        self,
        state_root: str,
        geofence_path: str | None,
        deadline_s: float,
        clock: Callable[[], float],
        monotonic: Callable[[], float],
        ledger: Any,
        runner: Callable[..., Any],
        fetcher: Callable[..., Any],
        route_transport: Any,
    ) -> None:
        self.root = state_root
        self.geofence_path = geofence_path
        self.clock = clock
        self.monotonic = monotonic
        self.ledger = ledger
        self.runner = runner
        self.fetcher = fetcher
        self.route_transport = route_transport
        self.started = monotonic()
        self.deadline_at = self.started + deadline_s
        self.result = FleetResult()

    def expired(self) -> bool:
        return self.monotonic() >= self.deadline_at

    def _defer(self, device: FleetDevice) -> None:
        self.result.outcomes.append(DeviceOutcome(device.id, STATUS_DEFERRED))

    def run_device(
        self, device: FleetDevice, fetched: zone_fetch.ZoneFetch | None, held: bool = False,
    ) -> str:
        """Run one device's cycle; failures are recorded, never raised."""
        extra = _cycle_profile_kwargs(device)
        if device.location is not None:
            extra["location"] = device.location
        if device.calibrating:
            extra["calibration"] = True
        if device.photo:
            extra["photo"] = True
        try:
            self.runner(
                state_dir=device.state_dir,
                geofence=self.geofence_path,
                zone_fetch=fetched,
                route_transport=self.route_transport,
                ledger_root=self.root,
                **extra,
            )
        except poll_cycle.PollBusy as exc:
            status, detail, trace = STATUS_BUSY, str(exc), ""
        except poll_cycle.StaleZone as exc:
            status, detail, trace = STATUS_STALE_ZONE, str(exc), ""
        except Exception as exc:
            status = STATUS_FAILED
            detail = "%s: %s" % (type(exc).__name__, exc)
            trace = traceback.format_exc()
        else:
            status, detail, trace = (STATUS_HELD if held else STATUS_OK), "", ""
        self.result.outcomes.append(
            DeviceOutcome(device.id, status, detail, trace))
        return status

    def fetch(self, group: ZoneGroup) -> zone_fetch.ZoneFetch:
        """Fetch a zone once; an unexpected error yields an all-failed result."""
        zone = group.zone
        self.result.zone_fetches += 1
        fetched: zone_fetch.ZoneFetch
        try:
            fetched = self.fetcher(
                self.ledger, zone.lat, zone.lon, zone.radius_nm,
                clock=self.monotonic, deadline_at=self.deadline_at)
        except Exception as exc:
            print("fleet: zone fetch failed: %s" % type(exc).__name__, file=sys.stderr)
            fetched = _failed_fetch()
        fetched = dataclasses.replace(fetched, zone_key=zone.key)
        self.result.requests += len(fetched.results) + len(fetched.failed)
        return fetched

    def serve_zone(self, group: ZoneGroup) -> None:
        ordered = sorted(group.devices, key=_last_run)
        if self.expired():
            for device in ordered:
                self._defer(device)
            return
        fetched = self.fetch(group)
        ran = False
        for device in ordered:
            if self.expired():
                self._defer(device)
                continue
            status = self.run_device(device, fetched)
            ran = ran or status in (STATUS_OK, STATUS_FAILED)
        if fetched.results and ran:
            self.mark_served(group.zone.key)

    def mark_served(self, key: str) -> None:
        try:
            self.ledger.mark_zone_served(key, self.clock())
        except (request_budget.BudgetUnavailable, OSError, ValueError):
            print("fleet: could not record zone service time", file=sys.stderr)

    def serve_held(self, devices: Iterable[FleetDevice]) -> None:
        """Held devices run without a fetch; they cost no request."""
        for device in devices:
            if self.expired():
                self._defer(device)
            else:
                self.run_device(device, zone_fetch.ZoneFetch.not_fetched(), held=True)

    def ordered_groups(self, plan: ZonePlan) -> list[ZoneGroup]:
        try:
            last_served = self.ledger.zone_last_served()
        except (request_budget.BudgetUnavailable, OSError, ValueError):
            last_served = {}
        ordered = fleet_zones.order_zones((g.zone for g in plan.zones.values()), last_served)
        return [plan.zones[zone.key] for zone in ordered]


def _reconcile_firmware(state_root: str) -> None:
    """Record device-reported OTA outcomes in the release registry of each
    hardware type, once per run, whether or not any frame's cycle gets that
    far. Never raises: a reconcile failure must not break polling.
    """
    try:
        firmware_registry.apply_reconcile_all(state_root)
    except Exception as exc:
        print(
            "fleet_cycle: firmware reconcile failed: %s" % type(exc).__name__,
            file=sys.stderr,
        )


def run_fleet(
    state_root: str,
    geofence_path: str | None,
    *,
    start_deadline_s: float | None = None,
    clock: Callable[[], float] | None = None,
    monotonic: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
    ledger: Any = None,
    runner: Callable[..., Any] | None = None,
    fetcher: Callable[..., Any] | None = None,
    resolver: Resolver | None = None,
    route_transport: Any = None,
    environ: Mapping[str, str] | None = None,
) -> FleetResult:
    """Serve every runnable device once: one budgeted fetch per zone.

    Zones are served oldest-served first.
    After `start_deadline_s` no new zone or device starts and the devices not
    reached keep their current image. A failing device, zone fetch or lock wait
    never stops the others. Held devices cost no request.
    """
    wall = clock if clock is not None else time.time
    if ledger is None:
        ledger = request_budget.RequestLedger(state_root, clock=clock, sleep=sleep)
    deadline = FLEET_START_DEADLINE_S if start_deadline_s is None else start_deadline_s
    run = _FleetRun(
        state_root, geofence_path, deadline, wall,
        monotonic if monotonic is not None else time.monotonic,
        ledger,
        runner if runner is not None else poll_cycle.run_once,
        fetcher if fetcher is not None else zone_fetch.fetch_zone,
        route_transport if route_transport is not None else SharedRouteTransport(state_root),
    )
    _reconcile_firmware(state_root)
    metrics_backfill.backfill_missing(state_root)
    devices, skipped = runnable_devices(load_fleet(state_root, wall()), wall(), environ)
    for device_id, reason in skipped:
        run.result.outcomes.append(DeviceOutcome(device_id, STATUS_SKIPPED, reason))
    plan = plan_zones(devices, resolver if resolver is not None else detection_resolver(geofence_path))
    for device in plan.unzoned:
        run.result.outcomes.append(DeviceOutcome(device.id, STATUS_SKIPPED, "no_zone"))
    for group in run.ordered_groups(plan):
        run.serve_zone(group)
    run.serve_held(plan.held)
    return run.result
