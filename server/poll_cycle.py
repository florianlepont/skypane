# SPDX-License-Identifier: AGPL-3.0-only
"""The poll-cycle library: detect -> infer -> enrich -> render -> publish
(atomic panel/gallery write) -> record (history.db). Shared by the
systemd-timer entrypoint module (a thin `argparse`/`main()` wrapper
around `run_once()`) and the fleet loop, so both paths run the exact same cycle body through the same `poll_cycle_lock()`.

Poll cadence: 30 seconds, inside both aggregators' 1 req/s limit, driven
from outside this module (the systemd `.timer`/`.service` unit pair, or a
companion request) - nothing in here loops.

No in-process memory between invocations: cross-cycle state lives in
`<state_dir>/poll_state.json` (written through server/atomic_io.py's
same-directory-mkstemp-then-os.replace(), so this process and a
concurrent companion/app.py trigger can never collide on one fixed temp
name); malformed state degrades to empty, never a crash.
`<state_dir>/battery_state.json` is a second, read-only input owned
exclusively by stub-server/byos_server.py.

Display pacing: the frame can't redraw as fast as this server polls, so a
distinct new detection is queued rather than shown immediately, and the
"current" slot advances no faster than the device's measured redraw floor
- a mitigation, not a cure: a severe burst can still overflow the queue
and lose flights.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
import os
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, cast

import server.atomic_io as atomic_io
import server.check_interval as check_interval
import server.detection as detection
import server.device_config as device_config
import server.device_dirs as device_dirs
import server.device_policy as device_policy
import server.firmware_registry as firmware_registry
import server.history_db as history_db
import server.panel_format as panel_format
import server.plane.calendar_rules as calendar_rules
import server.plane.colour_rules as colour_rules
import server.plane.detect as detect
import server.plane.enrich as enrich
import server.plane.manual_resolutions as manual_resolutions
import server.plane.name_overrides as name_overrides
import server.plane.render as render
import server.plane.route_sanity as route_sanity
import server.plane.runway_config as runway_config
import server.request_budget as request_budget
import server.screen_layouts as screen_layouts
import server.state_store as state_store
import server.wake as wake
import server.zone_fetch as zone_fetch

if TYPE_CHECKING:
    from PIL import Image

    from server import hardware
    from server.polling import fleet_zones

# A JSON object read from or written to poll_state.json or a provider response.
_Record = dict[str, Any]

DEFAULT_STATE_DIR = state_store.DEFAULT_STATE_DIR
POLL_INTERVAL_S = 30

# Each archived PNG is a full 1200x1600 panel image (a few hundred KB) -
# this cap bounds the gallery directory to single-digit megabytes of disk
# use regardless of how long the server has been running.
GALLERY_DIRNAME = "gallery"
GALLERY_MAX_ENTRIES = 25
# poll_state key set while the set-a-location screen is the frame image.
NO_LOCATION_STATE_KEY = "no_location_active"

# --- Display pacing constants -----------------------------------------------
#
# MIN_ADVANCE_INTERVAL_S is the device's physical redraw floor: 60s
# (firmware Kconfig FP_MIN_REFRESH_SPACING_S default) + ~31.5s (measured
# full Spectra 6 refresh) = 91.5s, rounded down to 90 so the server paces
# slightly ahead of the device.
MIN_ADVANCE_INTERVAL_S = 90

# Hard staleness bound: a queued aircraft older than this is discarded
# rather than shown as stale. 150s trades "never drop a flight" against
# "never show anything stale".
MAX_STALENESS_S = 150

# Depth backstop, independent of MAX_STALENESS_S, against a pathological
# burst piling up entries between two advances: at most 150/30 = 5
# aircraft can legitimately queue inside one staleness window.
MAX_PENDING_FLIGHTS = 5

# --- Cross-process poll-cycle lock ------------------------------------------
#
# poll.lock serialises run_once() across every process that shares
# state_dir: the systemd oneshot (main()) and any overlapping run
# both go through poll_cycle_lock() below. A normal cycle takes
# a few seconds; POLL_LOCK_WAIT_S=10 plus a worst-case cycle (every
# upstream at its own bounded deadline) stays comfortably under the
# systemd unit's TimeoutStartSec=90s.
POLL_LOCK_FILENAME = "poll.lock"
POLL_LOCK_WAIT_S = 10.0


class PollBusy(RuntimeError):
    """Raised when another process (or thread) holds poll.lock past the
    caller's own wait budget. The companion's lock_timeout_s=0 fast path
    catches this to answer the existing "already running" flash without
    ever blocking a request thread; the systemd oneshot waits up to
    POLL_LOCK_WAIT_S, then fails the cycle cleanly (main() prints this
    exception's message and returns 1).
    """

    def __init__(self, lock_path: str, waited_s: float) -> None:
        self.lock_path = lock_path
        self.waited_s = waited_s
        super().__init__(
            "poll_loop: another poll cycle holds %s; this cycle was skipped after %s s"
            % (lock_path, waited_s)
        )


@contextlib.contextmanager
def poll_cycle_lock(state_dir: str, timeout_s: float | None = None) -> Iterator[None]:
    """Serialises a poll cycle across every process sharing `state_dir`.
    `timeout_s=None` (the systemd oneshot's default) waits up to
    POLL_LOCK_WAIT_S; `timeout_s=0` (the companion's non-blocking fast
    path) raises PollBusy at once rather than ever blocking a request
    thread; any other value waits up to that many seconds. Read from the
    module global at call time (not a default-argument value), so a test
    that monkeypatches POLL_LOCK_WAIT_S is honoured. Translates
    atomic_io.LockBusy into the poll-cycle-specific PollBusy, so a caller
    need not import atomic_io just to catch this.
    """
    if timeout_s is None:
        timeout_s = POLL_LOCK_WAIT_S
    os.makedirs(state_dir, exist_ok=True)
    lock_path = os.path.join(state_dir, POLL_LOCK_FILENAME)
    try:
        with atomic_io.exclusive_lock(lock_path, timeout_s, blocking=timeout_s != 0):
            yield
    except atomic_io.LockBusy as exc:
        raise PollBusy(lock_path, timeout_s) from exc


def now_s() -> float:
    """Wall-clock epoch seconds, injectable so tests can drive cadence
    without sleeping through real 90s windows.
    """
    return time.time()


def _as_timestamp(value: object) -> float | None:
    """A persisted timestamp as a float, or None if missing/not a real
    number (bools rejected explicitly). Never raises.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def normalise_pending(value: object) -> list[_Record]:
    """Coerce poll_state.json's "pending_flights" into a list of
    `{"flight": dict, "first_seen": float, "last_seen": float}` entries
    (`last_seen` falls back to `first_seen` for an entry saved before it
    existed), dropping anything
    malformed rather than raising.
    """
    if not isinstance(value, list):
        return []
    entries: list[_Record] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        flight = entry.get("flight")
        first_seen = _as_timestamp(entry.get("first_seen"))
        if not isinstance(flight, dict) or first_seen is None:
            continue
        last_seen = _as_timestamp(entry.get("last_seen"))
        entries.append({
            "flight": flight, "first_seen": first_seen,
            "last_seen": first_seen if last_seen is None else last_seen})
    return entries


def advance_is_due(last_advance_at: float | None, now: float, min_interval_s: float | None = None) -> bool:
    """May the "current" display slot advance on this cycle? No recorded
    advance, or a negative elapsed time (clock stepped backwards), both
    read as due.
    """
    if min_interval_s is None:
        min_interval_s = MIN_ADVANCE_INTERVAL_S
    if last_advance_at is None:
        return True
    elapsed = now - last_advance_at
    if elapsed < 0:
        return True
    return elapsed >= min_interval_s


def enqueue_pending(
    pending: list[_Record], flight: _Record, now: float, max_entries: int | None = None,
    evicted_entries: list[_Record] | None = None,
) -> list[Any]:
    """Append `flight` to the pending queue; return hexes evicted by the
    depth cap. Re-detecting an already-queued aircraft refreshes its
    record and its `last_seen` but leaves `first_seen` untouched (it
    measures wait time, and must not be reset by re-detection). Eviction is
    oldest-first; the evicted entries are also appended to `evicted_entries`
    when given.
    """
    if max_entries is None:
        max_entries = MAX_PENDING_FLIGHTS
    hex_code = flight.get("hex")
    for entry in pending:
        if entry["flight"].get("hex") == hex_code:
            entry["flight"] = flight
            entry["last_seen"] = float(now)
            return []
    pending.append({"flight": flight, "first_seen": float(now), "last_seen": float(now)})
    evicted = []
    while len(pending) > max_entries:
        entry = pending.pop(0)
        evicted.append(entry["flight"].get("hex"))
        if evicted_entries is not None:
            evicted_entries.append(entry)
    return evicted


def pop_fresh_pending(
    pending: list[_Record], now: float, max_staleness_s: float | None = None,
    defer: Callable[[_Record], bool] | None = None,
    dropped_entries: list[_Record] | None = None,
) -> tuple[_Record | None, list[Any]]:
    """Pop the most recently seen still-fresh entry, dropping any entry that
    exceeded `max_staleness_s` on the way. Returns `(flight_or_None,
    dropped_hexes)`; mutates `pending` in place. A negative age (clock
    step) reads as fresh - the safe direction.

    The frame is a "right now" board: of the aircraft waiting, the one seen
    last is the one worth drawing. The other fresh entries stay queued, in
    their order, until they are drawn or go stale. An entry for which
    `defer(flight)` is true is skipped the same way, so it can still be
    shown once `defer` stops holding for it. The dropped entries are also
    appended to `dropped_entries` when given.
    """
    if max_staleness_s is None:
        max_staleness_s = MAX_STALENESS_S
    dropped: list[Any] = []
    fresh: list[_Record] = []
    for entry in pending:
        if (now - entry["first_seen"]) > max_staleness_s:
            dropped.append(entry["flight"].get("hex"))
            if dropped_entries is not None:
                dropped_entries.append(entry)
        else:
            fresh.append(entry)
    chosen: _Record | None = None
    for entry in fresh:
        if defer is not None and defer(entry["flight"]):
            continue
        if chosen is None or (
            cast("float", entry.get("last_seen", entry["first_seen"]))
            >= cast("float", chosen.get("last_seen", chosen["first_seen"]))
        ):
            chosen = entry
    pending[:] = [entry for entry in fresh if entry is not chosen]
    return (chosen["flight"] if chosen is not None else None), dropped


def _extract_aircraft(snapshot: object) -> list[Any]:
    """A raw aggregator response's aircraft array, under a provider-specific
    key ("ac" or "aircraft"). Never raises; [] on any unexpected shape.
    """
    if not isinstance(snapshot, dict):
        return []
    for key in ("ac", "aircraft"):
        value = snapshot.get(key)
        if isinstance(value, list):
            return value
    return []


def _state_source(flight: _Record, prior_state: str | None, state: str | None) -> str:
    """Log-only: `_classify_state_source()`, plus "trend" when the state came
    from the altitude trend because the vertical rate and the held state gave
    none.
    """
    source = _classify_state_source(flight.get("vertical_rate_fpm"))
    if source == "held" and prior_state is None and state is not None \
            and state == runway_config.altitude_trend_state(flight):
        return "trend"
    return source


def _classify_state_source(vertical_rate_fpm: object) -> str:
    """Log-only: was this cycle's state newly inferred from a vertical-rate
    reading that crossed a threshold, or held over (deadband/missing/
    non-numeric)?
    """
    if isinstance(vertical_rate_fpm, bool):
        return "held"
    if not isinstance(vertical_rate_fpm, (int, float)):
        return "held"
    if vertical_rate_fpm >= runway_config.CLIMB_THRESHOLD_FPM or vertical_rate_fpm <= runway_config.DESCEND_THRESHOLD_FPM:
        return "inferred"
    return "held"


def _reconcile_firmware(state_dir: str, now: str) -> None:
    """Fold every device-reported OTA outcome into the release registry
    of its hardware type, once per cycle, called before the hold decision so a battery-hold,
    quiet-hours or display-off cycle still closes out an install,
    rollback or failure exactly like a live cycle would. The outcomes
    the registry reports are recorded there (its `last_outcome`) and
    shown by the companion; nothing here sends them anywhere. Never
    raises: any exception is logged by type name only, and the cycle
    continues untouched - a reconcile failure must never break polling.
    """
    try:
        firmware_registry.apply_reconcile_all(state_dir, now)
    except Exception as exc:
        print(
            "poll_loop: firmware reconcile failed: %s" % type(exc).__name__,
            file=sys.stderr,
        )


def write_panel_atomic(state_dir: str, rendered: bytes) -> bool:
    """Write `rendered` (packed panel bytes) to <state_dir>/panel.bin only if
    its SHA-256 differs from the currently-served bytes - a same-directory-
    mkstemp-then-os.replace() via atomic_io, so byos_server.py can never
    serve a half-written file and two writers can never collide on one
    fixed temp name. Returns True if the served panel actually changed.
    """
    panel_path = os.path.join(state_dir, "panel.bin")
    if os.path.exists(panel_path):
        with open(panel_path, "rb") as fh:
            existing = fh.read()
        if hashlib.sha256(existing).hexdigest() == hashlib.sha256(rendered).hexdigest():
            return False

    atomic_io.atomic_write(panel_path, rendered)
    return True


def _classify_source_fault(diagnostics: object) -> bool:
    """True only when every ADS-B provider this cycle queried failed
    outright - never merely because providers found nothing on the
    runway (both cases return a `None` selection from
    the selection, so this is the only place that
    distinguishes them). `diagnostics=None` (the injected-snapshot test
    branch never queries) classifies as "no fault", not "unknown".
    """
    if not isinstance(diagnostics, dict):
        return False
    queried = diagnostics.get("queried")
    failed = diagnostics.get("failed")
    if not isinstance(queried, list) or not queried:
        return False
    if not isinstance(failed, list):
        return False
    return set(failed) == set(queried)


def _last_source_fault(state_dir: str) -> bool:
    """Best-effort read of the previously-persisted fault flag from
    `history.db`'s meta table - not `poll_state.json`, to avoid a second
    writer race. A missing database or any read failure resolves to
    `False`, never raises.
    """
    try:
        with history_db.open_db(state_dir) as conn:
            value = history_db.get_meta(conn, history_db.META_SOURCE_FAULT)
    except (sqlite3.Error, OSError) as exc:
        print("poll_loop: could not read source_fault meta: %s: %s" % (type(exc).__name__, exc))
        return False
    return cast("bool", value == "True")


def _should_record_event(
    flight: object, confirmed_state: str | None, poll_state: _Record,
) -> bool:
    """True only on a real transition - hex, confirmed state, or
    corroboration differs from what `poll_state["last_recorded_*"]` last
    saw - never on an unchanged repeat detection (writing a row every
    30s cycle would produce ~a million rows/year for no new information).
    """
    last_hex = poll_state.get("last_recorded_hex")
    last_confirmed = poll_state.get("last_recorded_confirmed_state")
    last_corroborated = poll_state.get("last_recorded_corroborated")
    hex_ = flight.get("hex") if isinstance(flight, dict) else None
    corroborated = flight.get("corroborated") if isinstance(flight, dict) else None
    return hex_ != last_hex or confirmed_state != last_confirmed or corroborated != last_corroborated


# Sentinel for "no epoch to record" - can't be None, since None is a
# legitimate effective wake interval ("cadence undetermined") worth
# recording in its own right.
_NO_WAKE_EPOCH = object()


def _run_isolated_write(
    conn: sqlite3.Connection, savepoint_name: str, action: Callable[[], None],
) -> None:
    """Run `action()` (a zero-argument callable making writes on `conn`)
    inside its own SAVEPOINT nested inside the caller's own outer
    `write_batch()`. A `(sqlite3.Error, OSError)` there rolls back only
    the writes `action()` itself made - never the pipeline heartbeat or
    the runway-event insert already staged earlier in the same outer
    batch - and is logged rather than propagated, so an accessory write's
    own fault can never stop the core writes' commit.
    """
    conn.execute("SAVEPOINT %s" % savepoint_name)
    try:
        action()
    except (sqlite3.Error, OSError) as exc:
        conn.execute("ROLLBACK TO %s" % savepoint_name)
        conn.execute("RELEASE %s" % savepoint_name)
        print("poll_loop: %s failed: %s: %s" % (savepoint_name, type(exc).__name__, exc))
    else:
        conn.execute("RELEASE %s" % savepoint_name)


def _write_unshown(conn: sqlite3.Connection, rows: Sequence[_Record]) -> None:
    for row in rows:
        history_db.record_unshown_event(conn, **row)


def _write_route_lookups(conn: sqlite3.Connection, now_iso: str, lookups: Sequence[Any]) -> None:
    history_db.record_route_lookups(conn, now_iso, lookups)
    history_db.prune_route_lookups(conn, now_iso)


def _write_trace(conn: sqlite3.Connection, now_iso: str, trace: _Record) -> None:
    history_db.record_poll_cycle(conn, now_iso, trace)
    history_db.prune_poll_cycles(conn, now_iso)


def _record_history(
    state_dir: str,
    flight: _Record | None,
    confirmed_state: str | None,
    route_source: str | None,
    route: _Record | None,
    tracked_runway_id: str | None,
    source_fault: bool,
    record_event: bool,
    now_iso: str,
    wake_interval_s: object = _NO_WAKE_EPOCH,
    detected: bool = False,
    gallery_name: str | None = None,
    trace: _Record | None = None,
    unshown_rows: Sequence[_Record] = (),
    route_lookups: Sequence[Any] = (),
    route_directory: str | None = None,
) -> None:
    """Write this cycle's durable signals into `history.db` in one
    connection and one transaction: every write below runs inside one
    `history_db.write_batch(conn)`, committed once as this function
    returns (or rolled back as one unit if any write raises) - never left
    open across any later work. A database/filesystem failure from a CORE write (the
    event insert, the three per-cycle meta keys, the wake epoch) is
    caught and logged, never allowed to fail the poll cycle - history is
    an accessory to the panel, not a dependency of it.

    Writes that are accessory rather than core (the poll trace, the unshown
    events, the route lookups) each run in their own SAVEPOINT via
    `_run_isolated_write()`, so a fault in one can never roll back the
    pipeline heartbeat or the runway-event insert staged in the same outer
    batch (a malformed row, `SQLITE_FULL`, or a corrupt page reached only
    by one table could otherwise stop `META_LAST_PIPELINE_RUN` from
    advancing, making the Health page report "stale" while the pipeline
    runs fine).

    `record_event` gates the one thing not written every cycle: a
    `runway_events` row, on a real transition only. The pipeline-run
    timestamp, source-fault flag, and last-detection timestamp go to the
    fixed-size `meta` table every cycle regardless, so they never grow
    the database. `wake_interval_s` records a `wake_epochs` row only when it
    differs from the newest one stored.

    `detected` covers the one case `flight is not None` alone misses: a
    cycle that detected an aircraft but only queued it (the held branch
    passes `flight=None` - nothing new reached the display - while the
    queue this cycle enqueued is a real detection in its own right). The
    last-detection timestamp advances on either signal, so "Last aircraft
    detected" never lags behind a genuinely queued sighting.

    `gallery_name` is stored with the runway event: the render archived in
    the cycle that recorded the flight, or "" when that cycle archived none
    (None, the column's default, then means a row from before the column).

    `trace`, when given, is this cycle's `poll_cycles` row (see
    `_cycle_trace()`), and `unshown_rows` the aircraft dropped from the
    display queue this cycle (see `_unshown_event_rows()`); each is written
    in its own SAVEPOINT, so a fault in it never rolls back the heartbeat or
    the event. `route_lookups`, the requests the cycle
    made to the route directories, are written the same way as counters, and
    `route_directory` is stored with the runway event.
    """
    route = route if isinstance(route, dict) else {}
    try:
        with history_db.open_db(state_dir) as conn:
            with history_db.write_batch(conn):
                if record_event and isinstance(flight, dict):
                    history_db.record_runway_event(
                        conn,
                        ts=now_iso,
                        hex=flight.get("hex"),
                        callsign=flight.get("callsign"),
                        aircraft_type=flight.get("aircraft_type"),
                        confirmed_state=confirmed_state,
                        corroborated=flight.get("corroborated"),
                        route_source=route_source,
                        airline=route.get("airline_name"),
                        origin=route.get("origin_iata"),
                        destination=route.get("destination_iata"),
                        tracked_runway=tracked_runway_id,
                        gallery_name=gallery_name or "",
                        route_directory=route_directory,
                    )
                history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, now_iso)
                history_db.set_meta(conn, history_db.META_SOURCE_FAULT, str(source_fault))
                if flight is not None or detected:
                    history_db.set_meta(conn, history_db.META_LAST_DETECTION, now_iso)
                if wake_interval_s is not _NO_WAKE_EPOCH:
                    history_db.record_wake_epoch(conn, now_iso, wake_interval_s)
                if trace is not None:
                    _run_isolated_write(conn, "poll_cycle_trace", lambda: _write_trace(conn, now_iso, trace))
                if unshown_rows:
                    _run_isolated_write(conn, "unshown_events", lambda: _write_unshown(conn, unshown_rows))
                if route_lookups:
                    _run_isolated_write(
                        conn, "route_lookups", lambda: _write_route_lookups(conn, now_iso, route_lookups))
    except (sqlite3.Error, OSError) as exc:
        print("poll_loop: history write failed: %s: %s" % (type(exc).__name__, exc))


def _gallery_dir(state_dir: str) -> str:
    return os.path.join(state_dir, GALLERY_DIRNAME)


def _prune_gallery(gallery_dir: str) -> None:
    """Remove the oldest PNGs beyond GALLERY_MAX_ENTRIES, oldest-first by
    lexical (= chronological, via ISO-8601 filenames) sort order. Never
    raises.
    """
    try:
        entries = sorted(
            name for name in os.listdir(gallery_dir) if name.endswith(".png")
        )
    except OSError:
        return
    while len(entries) > GALLERY_MAX_ENTRIES:
        stale = entries.pop(0)
        try:
            os.remove(os.path.join(gallery_dir, stale))
        except OSError:
            pass


def _save_to_gallery(state_dir: str, canvas: Image.Image, now_iso: str) -> str | None:
    """Archive `canvas` (the pre-pack render already produced for this
    cycle - never a second render pass) as a PNG into
    `<state_dir>/gallery/`, named from a filesystem-safe form of `now_iso`
    so lexical order is chronological, then prune down to
    GALLERY_MAX_ENTRIES.

    The filename is generated server-side from this process's own clock,
    never from any external input; the companion service additionally only
    ever serves a name matched against a fresh directory listing.

    Called only when `write_panel_atomic()` actually changed the served
    bytes - an unchanged cycle is not a new render, and archiving one would
    fill the gallery with visually-identical duplicates. Wrapped in the same
    catch-and-log containment as `_record_history()`: the gallery is an
    accessory, never allowed to fail a poll cycle - by the time this is
    called, `panel.bin` has already been written. The PNG is encoded into
    memory first, then published through atomic_io.atomic_write() (a
    same-directory-mkstemp-then-os.replace()), so a reader can never see a
    half-written gallery file and a failed encode/write leaves no temp
    file behind.

    Returns the archived file's name, or None when nothing was archived.
    """
    try:
        gallery_dir = _gallery_dir(state_dir)
        os.makedirs(gallery_dir, exist_ok=True)
        safe_name = now_iso.replace(":", "-") + ".png"
        buffer = io.BytesIO()
        canvas.convert("RGB").save(buffer, format="PNG")
        atomic_io.atomic_write(os.path.join(gallery_dir, safe_name), buffer.getvalue())
        _prune_gallery(gallery_dir)
        return safe_name
    except Exception as exc:
        print("poll_loop: gallery archive failed: %s: %s" % (type(exc).__name__, exc))
    return None


@dataclass(slots=True)
class CycleContext:
    """Mutable state threaded through one poll cycle's named steps, from
    `load_cycle_context()` through `log_cycle()`. Each step reads some of
    these fields and writes others - see each step's own docstring for
    exactly which. Grouped the same way `_run_once_locked()`'s own former
    anatomy grouped its locals: inputs (set once, never mutated again),
    config (the per-cycle settings snapshot), state (poll_state.json's
    read-once contents and its two hysteresis flags), detection (this
    cycle's ADS-B read), slots (the pacing queue's current/previous
    display state) and outcome (what render_and_publish() decided and
    published).
    """

    # Inputs: set once by load_cycle_context(), never mutated afterwards.
    state_dir: str
    snapshot: _Record | None
    geofence: str | None
    # Shared fetch result for this device's zone, the shared adsbdb
    # transport and the directory that holds the request ledger.
    zone_fetch: zone_fetch.ZoneFetch | None = None
    route_transport: object | None = None
    ledger_root: str | None = None

    # The device's own assigned location (lat, lon), or None, and the
    # detection spec built from it and the stored setting: the zone to
    # poll, the gating document, and the id shown on the frame.
    location: tuple[float, float] | None = None
    spec: detection.DetectionSpec | None = None

    # Config: the per-cycle settings snapshot, read once in
    # load_cycle_context() so a mid-cycle save can never split one cycle
    # across two configs.
    device_cfg: _Record = field(default_factory=dict)
    theme_id: str | None = None
    tracked_runway_id: str | None = None
    display_enabled: bool = True
    effective_wake_interval_s: float | None = None
    quiet_remaining: int | None = None
    quiet_until: str | None = None
    calendar_registry: _Record = field(default_factory=dict)
    colour_rules_registry: _Record = field(default_factory=dict)
    manual_registry: _Record = field(default_factory=dict)
    name_overrides: _Record = field(default_factory=dict)
    # The device's hardware profile; None is the legacy live-frame path.
    profile: hardware.HardwareProfile | None = None

    # State: poll_state.json's read-once contents, and the hysteresis
    # flags derived from it before the hold decision.
    poll_state: _Record = field(default_factory=dict)
    poll_state_baseline: str = ""
    battery_mv: int | None = None
    # The check-interval experiment's interval while it is active, else None.
    check_interval_s: int | None = None
    # True while the experiment holds the flight image until the saved wake
    # interval has elapsed since the last flight-path panel change.
    redraw_blocked: bool = False
    battery_critical: bool = False
    battery_low: bool = False
    battery_changed: bool = False
    hold_kind: str | None = None
    was_hold: str | None = None

    # Detection: this cycle's ADS-B read (live path only - never touched
    # on a hold, which returns before detect_flight() runs).
    diagnostics: _Record | None = None
    flight: _Record | None = None
    source_fault: bool = False
    previous_source_fault: bool = False
    now_iso: str = ""
    now: float = 0.0
    hold_exited: bool = False

    # Slots: the pacing queue's current/previous display state.
    current_flight: _Record | None = None
    current_confirmed_state: str | None = None
    current_route: _Record | None = None
    current_calendar_theme_id: str | None = None
    previous_flight: _Record | None = None
    previous_confirmed_state: str | None = None
    previous_route: _Record | None = None
    pending: list[_Record] = field(default_factory=list)
    last_advance_at: float | None = None

    # Pacing: which detection (if any) advances the "current" slot this
    # cycle.
    promoted: _Record | None = None
    refreshed: bool = False
    dropped: list[Any] = field(default_factory=list)
    dropped_entries: list[_Record] = field(default_factory=list)
    queue_dirty: bool = False
    prior_confirmed_state: str | None = None

    # Outcome: what render_and_publish() decided and published.
    branch: str | None = None
    confirmed_state: str | None = None
    render_state: str | None = None
    state_source: str | None = None
    route_source: str | None = None
    route: _Record | None = None
    # The route directory whose route is shown, and every request this cycle
    # made to the directories as `(directory, outcome)`.
    route_directory: str | None = None
    route_lookups: list[Any] = field(default_factory=list)
    calendar_theme_id: str | None = None
    effective_theme_id: str | None = None
    unknown_prefix: str | None = None
    event_recorded: bool = False
    panel_changed: bool = False
    # File name of the render archived this cycle, or None when none was.
    gallery_name: str | None = None


def _low_thresholds(profile: hardware.HardwareProfile | None) -> dict[str, int]:
    """Battery-low keyword overrides from a hardware profile; empty (the
    module defaults) for the legacy path."""
    if profile is None:
        return {}
    return {"low_mv": profile.battery.low_mv, "clear_mv": profile.battery.low_clear_mv}


def _critical_thresholds(profile: hardware.HardwareProfile | None) -> dict[str, int]:
    """BATTERY EMPTY keyword overrides from a hardware profile; empty (the
    module defaults) for the legacy path."""
    if profile is None:
        return {}
    return {"critical_mv": profile.battery.critical_mv, "recover_mv": profile.battery.critical_recover_mv}


def _resolve_check_interval(
    state_dir: str, device_cfg: _Record, poll_state: _Record, battery_mv: int | None,
) -> int | None:
    """The active check-interval experiment's interval, or None. While
    inactive the redraw timestamp is removed from `poll_state`, so the
    persisted key set is exactly what it is without the experiment.
    """
    active = check_interval.active_check_interval_s(
        state_dir, device_cfg["wake_interval_s"], battery_mv, now_s())
    if active is None:
        poll_state.pop(check_interval.LAST_FLIGHT_REDRAW_KEY, None)
    return active


def _redraw_blocked(ctx: CycleContext) -> bool:
    """Whether the experiment forbids changing the flight image this cycle:
    it is active and less than the saved wake interval has passed since the
    last flight-path panel change.
    """
    if ctx.check_interval_s is None:
        return False
    last = _as_timestamp(ctx.poll_state.get(check_interval.LAST_FLIGHT_REDRAW_KEY))
    return not check_interval.redraw_due(last, ctx.now, ctx.device_cfg["wake_interval_s"])


def load_cycle_context(
    snapshot: _Record | None,
    state_dir: str | None,
    geofence: str | None,
    zone_fetch: zone_fetch.ZoneFetch | None = None,
    route_transport: object | None = None,
    ledger_root: str | None = None,
    profile: hardware.HardwareProfile | None = None,
    location: tuple[float, float] | None = None,
) -> CycleContext:
    """Everything a cycle needs before the hold decision can be made:
    ensures `state_dir` exists, loads the manual-resolution and
    colour-rule registries from THIS cycle's state_dir (once per cycle,
    passed explicitly down the call chain so a companion-side save
    landing mid-cycle can't split one cycle across two registries),
    refreshes the calendar registry (may open a socket, safe
    unconditionally - never raises, makes no transport call when
    unconfigured or throttled), and reads device_cfg/poll_state/
    battery_state once, so every later step reuses these same objects
    rather than re-reading. The colour-rule registry's resolver itself is
    not called here - render_state and current_flight aren't settled
    yet. Illustration overrides need no load here: state_dir itself is
    passed straight through to `render.build_canvas()` by later steps.
    """
    state_dir = state_dir or DEFAULT_STATE_DIR
    os.makedirs(state_dir, exist_ok=True)

    manual_registry = manual_resolutions.load_manual_resolutions(state_dir)
    name_overrides_registry = name_overrides.load_name_overrides(state_dir)
    colour_rules_registry = colour_rules.load_colour_rules(state_dir)
    _, calendar_registry = calendar_rules.refresh_calendar_registry(state_dir, now_s())

    # Read the user's saved theme + tracked runway once per cycle - a
    # mid-cycle save landing between two reads is how a panel ends up
    # rendered half in one config and half in another.
    device_cfg = device_config.load_device_config(state_dir)
    theme_id = device_cfg["theme"]
    # poll_state.json/battery_state.json read once here; every branch
    # below reuses these objects rather than re-reading. One battery read
    # feeds three decisions: the badge, the BATTERY EMPTY latch, and (via
    # that latch) the wake-interval pin below.
    poll_state = state_store.load_poll_state(state_dir)
    # A string snapshot taken before any branch below mutates poll_state
    # in place - the dict itself can't serve as its own "did anything
    # change?" baseline once mutated. Compared against at the cycle's two
    # exits by state_store.persist_poll_state_if_changed(); never re-taken
    # mid-cycle.
    poll_state_baseline = state_store.serialize_poll_state(poll_state)
    battery_mv = state_store.load_battery_state(state_dir)
    # Resolved before the hold decision so a hold cycle also drops a stale
    # redraw timestamp left by an experiment that has since ended.
    check_interval_s = _resolve_check_interval(state_dir, device_cfg, poll_state, battery_mv)
    # Stored back into poll_state immediately, before
    # wake.effective_wake_interval_s() below, so it sees this cycle's own
    # decision, not last cycle's stale one.
    was_battery_critical = poll_state.get(wake.BATTERY_CRITICAL_STATE_KEY) is True
    battery_critical = device_policy.apply_battery_critical_hysteresis(
        battery_mv, was_battery_critical, **_critical_thresholds(profile))
    poll_state[wake.BATTERY_CRITICAL_STATE_KEY] = battery_critical
    # The cadence in force this cycle, resolved once and passed to every
    # _record_history() call rather than re-resolved. None is a
    # legitimate "cannot be determined" value.
    effective_wake_interval_s = wake.effective_wake_interval_s(device_cfg, battery_critical=battery_critical)
    # One spec per cycle: the shared fleet zone, the selection gate and the
    # frame tag all come from it, so they cannot disagree. The geofence file
    # is read only through the kill switch inside spec_for.
    spec = detection.spec_for(device_cfg, location, legacy_geofence_path=geofence)
    tracked_runway_id = spec.display_id
    # now_s(), not datetime.now(): this module's harness-replaceable clock
    # seam, so the test harness's fake clock drives this arithmetic too.
    quiet_remaining, quiet_until = device_config.quiet_hours_status(device_cfg, now_s())
    # The operator's display toggle wins over a standing quiet-hours
    # window on what the panel shows (checked by decide_hold(), first) -
    # the sleep-duration axis resolves the opposite way, in
    # stub-server/byos_server.py, not here.
    display_enabled = device_cfg["display_enabled"]

    return CycleContext(
        state_dir=state_dir, snapshot=snapshot, geofence=geofence,
        zone_fetch=zone_fetch, route_transport=route_transport, ledger_root=ledger_root,
        location=location, spec=spec,
        device_cfg=device_cfg, theme_id=theme_id, tracked_runway_id=tracked_runway_id,
        display_enabled=display_enabled, effective_wake_interval_s=effective_wake_interval_s,
        quiet_remaining=quiet_remaining, quiet_until=quiet_until,
        calendar_registry=calendar_registry, colour_rules_registry=colour_rules_registry,
        manual_registry=manual_registry, name_overrides=name_overrides_registry,
        poll_state=poll_state, poll_state_baseline=poll_state_baseline,
        battery_mv=battery_mv, check_interval_s=check_interval_s, battery_critical=battery_critical,
        # Default assignment, not a resolution: render_state/current_flight
        # aren't settled yet, so the colour_rules/calendar resolvers can't
        # run here without either raising or resolving against stale
        # values. Both are computed at the flight-detected branch's
        # resolver call site, further down the live path.
        effective_theme_id=theme_id, profile=profile,
    )


def decide_hold(battery_critical: bool, display_enabled: bool, quiet_remaining: int | None) -> str | None:
    """Priority: battery_empty > display_off > quiet_hours. A flat pack
    overrides everything else - it doesn't matter what was configured if
    the device is about to lose power mid-refresh. Pure: the same three
    inputs always give the same hold_kind (or None, no hold active).
    """
    if battery_critical:
        return "battery_empty"
    if not display_enabled:
        return "display_off"
    if quiet_remaining is not None:
        return "quiet_hours"
    return None


def peek_hold(state_dir: str, now: float | None = None) -> str | None:
    """The hold kind `run_once()` would decide for `state_dir` right now
    ("battery_empty", "display_off", "quiet_hours" or None), computed from
    read-only loads: nothing is created, written or locked. `run_once()`
    stays the authority; this peek only lets the fleet loop avoid
    spending request budget on a held device. A missing directory or
    unreadable state degrades to None.
    """
    try:
        device_cfg = device_config.load_device_config(state_dir)
        poll_state = state_store.load_poll_state(state_dir)
        battery_mv = state_store.load_battery_state(state_dir)
        was_critical = poll_state.get(wake.BATTERY_CRITICAL_STATE_KEY) is True
        critical = device_policy.apply_battery_critical_hysteresis(battery_mv, was_critical)
        quiet_remaining, _ = device_config.quiet_hours_status(device_cfg, now_s() if now is None else now)
        return decide_hold(critical, device_cfg["display_enabled"], quiet_remaining)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def publish_canvas(ctx: CycleContext, canvas: Image.Image) -> bool:
    """The one render -> pack -> write -> gallery sequence, replacing
    every former "publish copy": pack `canvas`, atomically write
    panel.bin only if its bytes actually changed, and archive to the
    gallery only on that same change (an unchanged cycle is not a new
    render, and archiving one would fill the gallery with visually
    identical duplicates). Sets `ctx.panel_changed` and returns it, so the
    branch that called this can gate its own poll_state writes on the
    same value it already asked for. Requires `ctx.now_iso` to already be
    set - every caller sets it before its first publish_canvas() call.
    """
    rendered = panel_format.pack_panel(canvas)
    changed = write_panel_atomic(ctx.state_dir, rendered)
    ctx.gallery_name = _save_to_gallery(ctx.state_dir, canvas, ctx.now_iso) if changed else None
    ctx.panel_changed = changed
    return changed


def run_hold_cycle(ctx: CycleContext) -> _Record:
    """The early-return hold branch: reached only when decide_hold()
    found `battery_empty`/`display_off`/`quiet_hours` active
    (`ctx.hold_kind` already set by the caller). No provider is queried
    here - inside a hold, this cycle must not touch `detect` at all, or
    an off period (no scheduled end) would query the aggregators
    unbounded. `ctx.poll_state`/`ctx.battery_mv` are reused from
    load_cycle_context() so this branch's battery_low decision can't
    observe a different mV reading than the live path's own.

    "Render once at entry, then hold": the held screen draws once, on the
    first cycle a hold starts, and every subsequent held cycle is a
    no-op, except crossing into/out of BATTERY EMPTY, which always
    repaints (the device can't fetch anything mid-hold, so re-rendering
    for no new information wastes the panel, but entering or recovering
    from BATTERY EMPTY must reach the glass).
    """
    poll_state = ctx.poll_state
    ctx.was_hold = state_store.hold_state(poll_state)
    legacy_present = "quiet_hours_active" in poll_state

    # Same battery decision the live path computes via the same shared
    # step - the held screen carries the same battery-low icon.
    update_battery_low(ctx)

    # No provider was queried this cycle - carry the previous fault flag
    # forward rather than inventing or clearing one.
    ctx.source_fault = _last_source_fault(ctx.state_dir)
    poll_state["hold_state"] = ctx.hold_kind
    if legacy_present:
        del poll_state["quiet_hours_active"]
    ctx.now_iso = history_db.utc_now_iso()

    battery_empty_boundary_crossed = (
        (ctx.was_hold == "battery_empty") != (ctx.hold_kind == "battery_empty"))
    ctx.panel_changed = False
    if ctx.was_hold is None or battery_empty_boundary_crossed:
        if ctx.hold_kind == "battery_empty":
            # The byte-stable BATTERY EMPTY screen: build_canvas() never
            # consults theme_id/quiet_hours_until/source_fault/
            # battery_low for this state, so none can leak a
            # hash-changing byte into the parked image.
            canvas = render.build_canvas(None, "battery_empty", profile=ctx.profile, layout=_layout_id(ctx))
        else:
            canvas = render.build_canvas(
                None, ctx.hold_kind, theme_id=ctx.theme_id, quiet_hours_until=ctx.quiet_until,
                source_fault=ctx.source_fault, battery_low=ctx.battery_low, profile=ctx.profile, layout=_layout_id(ctx),
            )
        publish_canvas(ctx, canvas)

    # Not optional: advances META_LAST_PIPELINE_RUN, or a long hold would
    # make the companion Health page raise a false staleness anomaly.
    _record_history(
        ctx.state_dir, None, None, None, None, ctx.tracked_runway_id,
        ctx.source_fault, False, ctx.now_iso,
        wake_interval_s=ctx.effective_wake_interval_s,
    )

    # The cycle's one save: written only if this branch's mutations above
    # (hold-kind, battery flags, migration flush) actually changed anything
    # from the snapshot taken at load.
    state_store.persist_poll_state_if_changed(ctx.state_dir, poll_state, ctx.poll_state_baseline)

    print(
        "poll_loop: hold_state=%s until=%s entered=%s panel_changed=%s "
        "battery_low=%s theme=%s tracked_runway=%s source_fault=%s"
        % (
            ctx.hold_kind,
            ctx.quiet_until,
            ctx.was_hold is None,
            ctx.panel_changed,
            ctx.battery_low,
            ctx.theme_id,
            ctx.tracked_runway_id,
            ctx.source_fault,
        )
    )

    return {
        "flight": None,
        "state": ctx.hold_kind,
        "panel_changed": ctx.panel_changed,
        "theme": ctx.theme_id,
        # A hold screen's effective theme IS the base theme - no rule or
        # arrivals override is ever consulted for a hold screen.
        "effective_theme": ctx.theme_id,
        "tracked_runway": ctx.tracked_runway_id,
        "source_fault": ctx.source_fault,
        "event_recorded": False,
    }


def run_no_location_cycle(ctx: CycleContext) -> _Record:
    """Cycle of a position-mode device with no usable location: no ADS-B
    request and no flight, only the set-a-location screen on the frame.
    Runs after the hold decision, so a real hold still wins. The heartbeat
    history write carries no runway event, so history gains no row for the
    device's stale runway; the remembered display slots stay untouched for
    when a location comes back.
    """
    poll_state = ctx.poll_state
    update_battery_low(ctx)
    ctx.source_fault = _last_source_fault(ctx.state_dir)
    ctx.now_iso = history_db.utc_now_iso()
    poll_state[NO_LOCATION_STATE_KEY] = True
    canvas = render.build_canvas(
        None, "empty", theme_id=ctx.theme_id, runway_id=ctx.tracked_runway_id,
        source_fault=ctx.source_fault, battery_low=ctx.battery_low,
        state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
    )
    publish_canvas(ctx, canvas)
    _record_history(
        ctx.state_dir, None, None, None, None, ctx.tracked_runway_id,
        ctx.source_fault, False, ctx.now_iso,
        wake_interval_s=ctx.effective_wake_interval_s,
    )
    state_store.persist_poll_state_if_changed(ctx.state_dir, poll_state, ctx.poll_state_baseline)
    print(
        "poll_loop: no_location panel_changed=%s battery_low=%s theme=%s tracked_runway=%s"
        % (ctx.panel_changed, ctx.battery_low, ctx.theme_id, ctx.tracked_runway_id)
    )
    return {
        "flight": None,
        "state": "empty",
        "panel_changed": ctx.panel_changed,
        "theme": ctx.theme_id,
        "effective_theme": ctx.theme_id,
        "tracked_runway": ctx.tracked_runway_id,
        "source_fault": ctx.source_fault,
        "event_recorded": False,
    }


def update_battery_low(ctx: CycleContext) -> None:
    """Battery-low decision, shared verbatim by the hold and live paths -
    every branch needs it, to thread into a render call or gate a
    hold-cycle repaint. Reads `ctx.battery_mv`/`ctx.poll_state`; sets
    `ctx.battery_low`/`ctx.battery_changed`.
    """
    poll_state = ctx.poll_state
    was_battery_low = bool(poll_state.get("battery_low_active", False))
    ctx.battery_low = device_policy.apply_battery_hysteresis(
        ctx.battery_mv, was_battery_low, **_low_thresholds(ctx.profile))
    ctx.battery_changed = ctx.battery_low != was_battery_low
    poll_state["battery_low_active"] = ctx.battery_low


def _ledger_root_for(state_dir: str) -> str:
    """The directory that holds the one request ledger for `state_dir`: the
    state root when `state_dir` is a per-device directory
    (`<root>/devices/<id>`), else `state_dir` itself. A per-device
    directory never holds a ledger, so every device spends the same budget.
    """
    parent = os.path.dirname(os.path.abspath(state_dir))
    if os.path.basename(parent) == device_dirs.DEVICES_DIRNAME:
        return os.path.dirname(parent)
    return state_dir


class StaleZone(Exception):
    """The shared zone fetch was made for a different zone than the one this
    device's setting now resolves to. The cycle stops before selecting, so the
    device keeps its image and the next planned cycle serves it."""


def _fetch_standalone(ctx: CycleContext, zone: fleet_zones.Zone) -> zone_fetch.ZoneFetch:
    """Fetch this device's zone itself, always through the persisted
    request ledger: no ADS-B request may exist outside the shared budget,
    including a single-device cycle run by hand or by the companion.
    """
    ledger = request_budget.RequestLedger(ctx.ledger_root or _ledger_root_for(ctx.state_dir))
    fetched = zone_fetch.fetch_zone(ledger, zone.lat, zone.lon, zone.radius_nm)
    return dataclasses.replace(fetched, zone_key=zone.key)


def _select_from_zone(ctx: CycleContext) -> tuple[_Record | None, _Record]:
    """Select this device's aircraft from the shared zone result, fetching
    the zone first when the caller supplied none. Returns the selection
    and the diagnostics dict.
    """
    spec = cast("detection.DetectionSpec", ctx.spec)
    fetched = ctx.zone_fetch if ctx.zone_fetch is not None else _fetch_standalone(ctx, spec.zone)
    if fetched.zone_key is not None and fetched.zone_key != spec.zone.key:
        raise StaleZone(
            "zone fetched for %s, device now watches %s" % (fetched.zone_key, spec.zone.key))
    diagnostics = fetched.diagnostics()
    flight = detect.select_from_provider_results(
        fetched.results, spec.geofence, runway_id=spec.display_id,
        diagnostics=diagnostics, queried=fetched.queried, failed=fetched.failed)
    return flight, diagnostics


def detect_flight(ctx: CycleContext) -> None:
    """This cycle's ADS-B read: a non-None `ctx.snapshot` is a raw
    aggregator response dict injected by tests (no network call);
    otherwise the selection runs over the shared `ctx.zone_fetch`, or over
    a ledger-budgeted fetch of this device's own zone when none was
    given. Sets `ctx.flight`, `ctx.diagnostics`, `ctx.source_fault`,
    `ctx.previous_source_fault` and `ctx.now_iso` - shared by every
    history/gallery write this cycle makes, so they all record the same
    instant.
    """
    spec = cast("detection.DetectionSpec", ctx.spec)

    # `diagnostics`, when populated, is the only signal that tells "every
    # source is down" apart from "nothing on the runway" - both otherwise
    # return the same None selection.
    diagnostics: _Record | None = None
    if ctx.snapshot is not None:
        aircraft = _extract_aircraft(ctx.snapshot)
        flight = detect.select_aircraft_for_runway(aircraft, spec.geofence, runway_id=spec.display_id)
    else:
        flight, diagnostics = _select_from_zone(ctx)

    ctx.diagnostics = diagnostics
    ctx.flight = flight
    ctx.source_fault = _classify_source_fault(diagnostics)
    ctx.previous_source_fault = _last_source_fault(ctx.state_dir)
    ctx.now_iso = history_db.utc_now_iso()


def load_display_slots(ctx: CycleContext) -> None:
    """Clears the hold latch on exit (remembering it in `ctx.hold_exited`
    so a branch that doesn't unconditionally repaint can still force
    exactly one exit repaint), then loads the two-deep current/previous
    display slots and the pending queue from `ctx.poll_state` - all
    reused, never re-read, by every step below.
    """
    poll_state = ctx.poll_state
    # Reaching this line means no hold is active any more, so a non-None
    # hold kind here means "first cycle after the last hold ended".
    ctx.hold_exited = state_store.hold_state(poll_state) is not None
    # The set-a-location screen is not a hold kind, but leaving it needs the
    # same one repaint so a remembered flight does not keep it on the glass.
    if poll_state.pop(NO_LOCATION_STATE_KEY, None) is not None:
        ctx.hold_exited = True
    if ctx.hold_exited:
        poll_state["hold_state"] = None
        if "quiet_hours_active" in poll_state:
            del poll_state["quiet_hours_active"]
    ctx.current_flight = poll_state.get("last_flight")
    ctx.current_confirmed_state = poll_state.get("last_confirmed_state")
    ctx.current_route = poll_state.get("last_route")
    # Calendar sibling of current_route: reused, never recomputed, by the
    # held/repaint branch. Membership-tested against device_config.THEMES
    # so a hand-edited poll_state.json can't smuggle an unregistered theme
    # id onto the panel.
    current_calendar_theme_id = poll_state.get("last_calendar_theme_id")
    if (not isinstance(current_calendar_theme_id, str)
            or current_calendar_theme_id not in device_config.THEMES):
        current_calendar_theme_id = None
    ctx.current_calendar_theme_id = current_calendar_theme_id
    ctx.previous_flight = poll_state.get("previous_flight")
    ctx.previous_confirmed_state = poll_state.get("previous_confirmed_state")
    ctx.previous_route = poll_state.get("previous_route")
    ctx.pending = normalise_pending(poll_state.get("pending_flights"))
    ctx.last_advance_at = _as_timestamp(poll_state.get("last_advance_at"))
    ctx.now = now_s()
    ctx.redraw_blocked = _redraw_blocked(ctx)
    # Defined before any branching - the shared log statement needs it
    # even on a cycle that detects nothing.
    ctx.unknown_prefix = None
    # Whether this cycle wrote a runway_events row - surfaced so the
    # companion's manual-trigger handler can report it.
    ctx.event_recorded = False


def _earlier_sighting(ctx: CycleContext, hex_code: object) -> _Record | None:
    """The queued or on-screen record of the same aircraft, or None."""
    for entry in ctx.pending:
        if entry["flight"].get("hex") == hex_code:
            return cast("_Record", entry["flight"])
    current = ctx.current_flight
    if isinstance(current, dict) and current.get("hex") == hex_code:
        return current
    return None


def _track_altitude(ctx: CycleContext, flight: _Record) -> None:
    """Tag `flight` with `altitude_ref_ft`, the altitude at which this
    aircraft was first tracked. Each detection replaces the stored record in
    place, so the reference is carried from the earlier record of the same
    aircraft; a first sighting is its own reference. The runway state can then
    be inferred from the altitude trend when the vertical rate gives none.
    """
    earlier = _earlier_sighting(ctx, flight.get("hex"))
    reference = None
    if earlier is not None:
        reference = earlier.get("altitude_ref_ft")
        if reference is None:
            reference = earlier.get("altitude_ft")
    if reference is None:
        reference = flight.get("altitude_ft")
    flight["altitude_ref_ft"] = reference


def _state_deferral(ctx: CycleContext) -> Callable[[_Record], bool]:
    """Predicate for aircraft that have no direction to show yet. Such an
    aircraft waits in the queue until its vertical rate or altitude trend
    gives one, or it goes stale, rather than blanking the frame.
    """
    return lambda candidate: runway_config.awaits_state(candidate, _position_mode(ctx))


def advance_display_queue(ctx: CycleContext) -> None:
    """Which detection (if any) advances the "current" display slot this
    cycle: `ctx.flight` is what this poll detected, not necessarily what
    reaches the display - a distinct new aircraft is queued, and the
    "current" slot advances no faster than MIN_ADVANCE_INTERVAL_S so the
    device gets a real chance to fetch and blit each one. Sets
    `ctx.promoted`/`ctx.refreshed`/`ctx.dropped`/`ctx.queue_dirty`/
    `ctx.prior_confirmed_state`, and shifts `ctx.current_flight`/
    `ctx.previous_*` on a paced advance.
    """
    flight = ctx.flight
    pending = ctx.pending
    now = ctx.now
    promoted: _Record | None = None       # the aircraft that BECAME "current" on this cycle
    refreshed = False     # the same aircraft as "current", re-observed
    dropped: list[Any] = []          # hexes this cycle discarded - the residual loss
    queue_dirty = False   # pending/last_advance_at changed -> must persist

    defer = _state_deferral(ctx)

    if flight is not None:
        _track_altitude(ctx, flight)
        new_hex = flight.get("hex")
        old_hex = ctx.current_flight.get("hex") if isinstance(ctx.current_flight, dict) else None
        if ctx.current_flight is None and (ctx.redraw_blocked or defer(flight)):
            # Either the check-interval experiment is holding the flight
            # image, or the aircraft is not displayable yet: keep the
            # detection queued until the redraw spacing has elapsed or a
            # state can be inferred.
            dropped.extend(enqueue_pending(pending, flight, now, evicted_entries=ctx.dropped_entries))
            queue_dirty = True
        elif ctx.current_flight is None:
            # Nothing on screen at all: show it immediately. Pacing exists to
            # stop a flight being overwritten before the device can fetch it;
            # there is nothing to overwrite yet, and deferring the very first
            # detection would only leave the frame empty for longer.
            promoted = flight
            pending[:] = [e for e in pending if e["flight"].get("hex") != new_hex]
        elif new_hex == old_hex:
            # Re-detecting the SAME aircraft is not a new one - nothing
            # shifts, nothing queues. Its record is refreshed in place so
            # the vertical rate driving state inference stays current.
            ctx.current_flight = flight
            refreshed = True
        else:
            dropped.extend(enqueue_pending(pending, flight, now, evicted_entries=ctx.dropped_entries))
            queue_dirty = True

    # Drain the queue when the device is due for a redraw, even on a cycle
    # that detected nothing - without draining on quiet cycles, a queued
    # aircraft would sit there until it expired. `promoted is None` guards
    # the bootstrap case above, which has already advanced.
    if promoted is None and pending and not ctx.redraw_blocked and advance_is_due(ctx.last_advance_at, now):
        promoted, expired = pop_fresh_pending(pending, now, defer=defer, dropped_entries=ctx.dropped_entries)
        dropped.extend(expired)
        queue_dirty = True

    # Two-deep flight history for the poster's current+previous layout: the
    # aircraft leaving "current" shifts into "previous" on a paced advance,
    # not on every distinct detection.
    prior_confirmed_state = ctx.current_confirmed_state
    outgoing_hex = ctx.current_flight.get("hex") if isinstance(ctx.current_flight, dict) else None
    if promoted is not None:
        if ctx.current_flight is not None:
            ctx.previous_flight = ctx.current_flight
            ctx.previous_confirmed_state = ctx.current_confirmed_state
            ctx.previous_route = ctx.current_route
        ctx.current_flight = promoted
        ctx.last_advance_at = now
        queue_dirty = True

    # A different aircraft never inherits the previous one's direction: on a
    # take-off roll its vertical rate is still inside the deadband and the
    # held state would be the arrival that just left.
    if promoted is not None and promoted.get("hex") != outgoing_hex:
        prior_confirmed_state = None

    ctx.promoted = promoted
    ctx.refreshed = refreshed
    ctx.dropped = dropped
    ctx.queue_dirty = queue_dirty
    ctx.prior_confirmed_state = prior_confirmed_state


def _drop_contradicting_route(
    ctx: CycleContext, route: _Record | None, route_source: str,
) -> tuple[_Record | None, str]:
    """The adsbdb route unless it cannot be true for the observed direction
    at the watched airport (a stale rotating-callsign entry): then the
    airline-only fallback, so the screen shows no wrong city."""
    if route_source not in ("fresh_hit", "cache_hit"):
        return route, route_source
    watched = route_sanity.watched_iata_codes(ctx.spec, ctx.tracked_runway_id)
    if not route_sanity.route_contradicts(route, ctx.confirmed_state, watched):
        return route, route_source
    fallback: tuple[_Record | None, str] = enrich.resolve_airline_only(
        cast("_Record", ctx.current_flight).get("callsign"), ctx.manual_registry, ctx.name_overrides)
    return fallback


def _enrich_current_flight(ctx: CycleContext) -> None:
    """Route enrichment for the confirmed-state render: adsbdb lookup
    (cached in poll_state.json's callsign-keyed cache - no in-process
    memory between oneshot invocations), the unresolved-prefix gap
    registry, and the one `_should_record_event()` call (before
    `last_recorded_*` is overwritten below). Sets `ctx.route`/
    `ctx.route_source`/`ctx.unknown_prefix`/`ctx.event_recorded`, and
    writes poll_state's `enrichment_cache`/`unresolved_prefixes`/
    `last_recorded_*` keys. Called only from `_render_promoted()`, once
    `ctx.confirmed_state` is already set.
    """
    current_flight = cast("_Record", ctx.current_flight)
    poll_state = ctx.poll_state
    # Callsign-keyed cache lives in poll_state.json, not in-process (no
    # memory between oneshot invocations).
    cache = poll_state.get("enrichment_cache")
    if not isinstance(cache, dict):
        cache = {}
    # route_source: "fresh_hit"/"cache_hit" resolved via adsbdb;
    # "airline_only" via the static ICAO-prefix table (no adsbdb route
    # this cycle); "manual" via the operator-writable registry (only
    # when the static table has no entry - it wins on a collision);
    # "miss" resolved nothing.
    watched = route_sanity.watched_iata_codes(ctx.spec, ctx.tracked_runway_id)
    report = enrich.LookupReport()
    route, route_source = enrich.resolve_route(
        current_flight.get("callsign"), cache, now=now_s(), manual_registry=ctx.manual_registry,
        name_overrides=ctx.name_overrides, transport=ctx.route_transport,
        leg=(ctx.confirmed_state, watched), report=report)
    enrich.trim_cache(cache)
    poll_state["enrichment_cache"] = cache
    # A "miss" is an unrecognized ICAO prefix - recorded so the finding
    # survives this oneshot's process boundary.
    unresolved_prefixes = poll_state.get("unresolved_prefixes")
    if not isinstance(unresolved_prefixes, dict):
        unresolved_prefixes = {}
    # Clear this prefix from the gap registry unconditionally if it now
    # resolves, before the miss-recording branch below - gating on
    # route_source would leave stale entries uncleaned.
    enrich.clear_resolved_unresolved_prefix(
        current_flight.get("callsign"), unresolved_prefixes, manual_registry=ctx.manual_registry)
    if route_source == "miss":
        ctx.unknown_prefix = enrich.note_unresolved_prefix(
            current_flight.get("callsign"), unresolved_prefixes, manual_registry=ctx.manual_registry)
    enrich.trim_unresolved_prefixes(unresolved_prefixes)
    poll_state["unresolved_prefixes"] = unresolved_prefixes
    # A real transition, computed before last_recorded_* is overwritten
    # below. Keyed on `current_flight` (what reached the display), not
    # `ctx.flight` - those are different aircraft on a paced cycle, and
    # `ctx.flight` can even be None here since this branch is reached
    # whenever the queue drains, including on a cycle that detected
    # nothing. `ctx.confirmed_state`/`route` below are both derived from
    # `current_flight`, so recording `ctx.flight` would write a
    # runway_events row whose hex and route describe two different
    # aircraft.
    route, route_source = _drop_contradicting_route(ctx, route, route_source)
    ctx.event_recorded = _should_record_event(current_flight, ctx.confirmed_state, poll_state)
    poll_state["last_recorded_hex"] = current_flight.get("hex")
    poll_state["last_recorded_confirmed_state"] = ctx.confirmed_state
    poll_state["last_recorded_corroborated"] = current_flight.get("corroborated")
    ctx.route = route
    ctx.route_source = route_source
    ctx.route_lookups.extend(report.network)
    # A route set aside as contradicting the direction was not the one shown.
    ctx.route_directory = report.directory if route_source in ("fresh_hit", "cache_hit") else None


def _layout_id(ctx: CycleContext) -> str:
    """The frame's stored screen layout id; the default layout when the
    configuration carries none."""
    return screen_layouts.normalise_layout_id(ctx.device_cfg.get("layout"))


def _resolve_theme(ctx: CycleContext) -> None:
    """The single calendar-match site: the first point where all of
    `match_calendar_theme()`'s inputs are settled. The held/repaint
    branch must NOT call this again - it reuses the persisted
    `ctx.current_calendar_theme_id` instead. Sets
    `ctx.calendar_theme_id`/`ctx.effective_theme_id`. Called only from
    `_render_promoted()`, after `_enrich_current_flight()` has set
    `ctx.route`.

    The invariant this pair (this resolver, and the held branch's reuse
    of its output) exists to hold is that the same flight, drawn again
    from `ctx.current_route` on a later cycle's battery-icon/source-fault
    repaint, gets the identical effective theme id it got here.
    """
    calendar_theme_id = calendar_rules.match_calendar_theme(
        ctx.calendar_registry, ctx.route, ctx.render_state, ctx.device_cfg, now_s())
    ctx.calendar_theme_id = calendar_theme_id
    ctx.effective_theme_id = colour_rules.resolve_effective_theme_id(
        ctx.render_state, ctx.current_flight, ctx.device_cfg,
        calendar_theme_id=calendar_theme_id, rules=ctx.colour_rules_registry,
        single_look=_position_mode(ctx))


def _position_mode(ctx: CycleContext) -> bool:
    return ctx.spec is not None and ctx.spec.mode == detection.POSITION_MODE


def _previous_display_state(ctx: CycleContext) -> str | None:
    return cast("str | None", runway_config.display_state(
        ctx.previous_flight, ctx.previous_confirmed_state, _position_mode(ctx)))


def _render_promoted(ctx: CycleContext) -> None:
    """The flight-detected branch: a new or re-observed aircraft occupies
    the "current" slot this cycle. Runway-state inference, enrichment
    (`_enrich_current_flight()`) and theme resolution (`_resolve_theme()`)
    all run against `ctx.current_flight`, not `ctx.flight` - those differ
    on a paced cycle. Publishes exactly once and writes every current/
    previous poll_state slot.
    """
    ctx.branch = "promoted"
    current_flight = cast("_Record", ctx.current_flight)
    # Runway-configuration inference from vertical rate, with a deadband
    # and hold-last-state behaviour (server.plane.runway_config).
    # Inference and enrichment run against the "current" slot, not
    # `ctx.flight` - on a paced cycle those differ.
    confirmed_state = runway_config.infer_from_flight(current_flight, ctx.prior_confirmed_state)
    # Only the drawn state may be "overhead"; the held state persisted below
    # stays departing/arriving/None.
    shown_state = cast(
        "str | None", runway_config.display_state(current_flight, confirmed_state, _position_mode(ctx)))
    ctx.confirmed_state = shown_state
    ctx.state_source = _state_source(current_flight, ctx.prior_confirmed_state, shown_state)

    if shown_state is None:
        # No direction can be inferred (an airborne aircraft inside the
        # deadband): render Empty rather than guess a colour. An aircraft on
        # the ground in that situation is deferred in the queue and never
        # reaches this branch.
        ctx.render_state = "empty"
        ctx.route_source = "n/a"
        ctx.route = None
        # Bare base theme (never effective_theme_id): a calendar match
        # must never reach an empty state.
        ctx.calendar_theme_id = None
        canvas = render.build_canvas(
            None, ctx.render_state, theme_id=ctx.theme_id, runway_id=ctx.tracked_runway_id,
            source_fault=ctx.source_fault, battery_low=ctx.battery_low, state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
        )
    else:
        ctx.render_state = shown_state
        _enrich_current_flight(ctx)
        _resolve_theme(ctx)
        # The previous flight's own real illustration/text rides along on
        # the same panel as the current detection's.
        canvas = render.build_canvas(
            current_flight, ctx.render_state, route=ctx.route,
            previous_flight=ctx.previous_flight, previous_route=ctx.previous_route,
            previous_state=_previous_display_state(ctx), theme_id=ctx.effective_theme_id,
            runway_id=ctx.tracked_runway_id, source_fault=ctx.source_fault,
            battery_low=ctx.battery_low, state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
        )

    publish_canvas(ctx, canvas)
    poll_state = ctx.poll_state
    if ctx.check_interval_s is not None and ctx.panel_changed:
        # Only a flight-path change restarts the redraw spacing; hold and
        # badge repaints do not.
        poll_state[check_interval.LAST_FLIGHT_REDRAW_KEY] = ctx.now
    poll_state["last_flight"] = current_flight
    poll_state["last_confirmed_state"] = confirmed_state
    poll_state["last_route"] = ctx.route
    # Written in the same block as last_flight/last_route so the calendar
    # value and route can never drift apart.
    poll_state["last_calendar_theme_id"] = ctx.calendar_theme_id
    poll_state["previous_flight"] = ctx.previous_flight
    poll_state["previous_confirmed_state"] = ctx.previous_confirmed_state
    poll_state["previous_route"] = ctx.previous_route
    poll_state["pending_flights"] = ctx.pending
    poll_state["last_advance_at"] = ctx.last_advance_at


def _render_held(ctx: CycleContext) -> None:
    """Nothing new reached the display this cycle, but a flight was
    already on screen - do nothing to panel.bin. Two ways to arrive here:
    nothing detected, or something is waiting in the pending queue. Both
    hold the panel, which is the point - the device is still mid-redraw
    on what it last fetched. The source-fault badge and battery-low icon
    can still change while otherwise held; folded into one guarded
    re-render since both draw onto the same canvas, gated on a
    TRANSITION of either flag (never a persistent value, or a
    persistent outage/flat battery would force a refresh every 30s cycle
    - a full e-ink refresh costs ~31.5s of battery for no new
    information). `ctx.hold_exited` also forces a repaint here:
    panel.bin may still hold whichever screen the early-return hold
    branch last drew, and without this a frame whose last detection
    predates the hold would keep serving that stale image indefinitely.
    """
    ctx.branch = "held"
    confirmed_state = cast("str | None", runway_config.display_state(
        ctx.current_flight, ctx.current_confirmed_state, _position_mode(ctx)))
    ctx.confirmed_state = confirmed_state
    ctx.render_state = confirmed_state if confirmed_state is not None else "empty"
    ctx.state_source = "held"
    ctx.route_source = "held"

    if ctx.source_fault != ctx.previous_source_fault or ctx.battery_changed or ctx.hold_exited:
        if confirmed_state is not None:
            # Reuses ctx.current_calendar_theme_id (persisted), never a
            # fresh match_calendar_theme() call: that resolver is a
            # function of the clock, so recomputing it here could move a
            # flight outside its calendar window hours after first
            # display, silently changing colour mid-hold.
            ctx.effective_theme_id = colour_rules.resolve_effective_theme_id(
                ctx.render_state, ctx.current_flight, ctx.device_cfg,
                calendar_theme_id=ctx.current_calendar_theme_id, rules=ctx.colour_rules_registry,
                single_look=_position_mode(ctx))
            held_canvas = render.build_canvas(
                ctx.current_flight, ctx.render_state, route=ctx.current_route,
                previous_flight=ctx.previous_flight, previous_route=ctx.previous_route,
                previous_state=_previous_display_state(ctx), theme_id=ctx.effective_theme_id,
                runway_id=ctx.tracked_runway_id, source_fault=ctx.source_fault,
                battery_low=ctx.battery_low, state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
            )
        else:
            held_canvas = render.build_canvas(
                None, "empty", theme_id=ctx.theme_id, runway_id=ctx.tracked_runway_id,
                source_fault=ctx.source_fault, battery_low=ctx.battery_low, state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
            )
        publish_canvas(ctx, held_canvas)
    if ctx.queue_dirty:
        # Nothing displayed changed, but the queue did, and this script
        # has no memory across invocations - unpersisted, an enqueue
        # would be lost the instant this process exits. Persisted once at
        # the cycle's end (persist()), along with any battery-flag or
        # hold-exit change this branch made.
        ctx.poll_state["pending_flights"] = ctx.pending
        ctx.poll_state["last_advance_at"] = ctx.last_advance_at


def _render_empty(ctx: CycleContext) -> None:
    """Nothing detected, and nothing has ever been detected since the
    state directory was last empty - render the Empty state. Any
    battery-flag or hold-exit change this branch made is persisted once
    at the cycle's end (persist()) - without that shared save, hysteresis
    memory for a frame that has never seen an aircraft would never reach
    disk.
    """
    ctx.branch = "empty"
    ctx.confirmed_state = None
    ctx.render_state = "empty"
    ctx.state_source = "held"
    ctx.route_source = "n/a"
    canvas = render.build_canvas(
        None, ctx.render_state, theme_id=ctx.theme_id, runway_id=ctx.tracked_runway_id,
        source_fault=ctx.source_fault, battery_low=ctx.battery_low, state_dir=ctx.state_dir, profile=ctx.profile, layout=_layout_id(ctx),
    )
    publish_canvas(ctx, canvas)
    if ctx.queue_dirty:
        # A detection queued with nothing on screen yet must survive to the
        # next cycle, which is a new process with no memory of it.
        ctx.poll_state["pending_flights"] = ctx.pending
        ctx.poll_state["last_advance_at"] = ctx.last_advance_at


def render_and_publish(ctx: CycleContext) -> None:
    """Dispatch to the branch this cycle's pacing decided (promoted/
    refreshed, held, or empty) - each builds its own canvas, sets
    `ctx.branch` and the outcome fields, and calls `publish_canvas()` at
    most once. The render -> pack -> write -> gallery sequence itself
    exists exactly once, inside `publish_canvas()`.
    """
    if ctx.redraw_blocked and ctx.promoted is None and ctx.refreshed and ctx.current_flight is not None:
        # The frame checks in more often than the panel may change, so the
        # same aircraft's re-render waits for the redraw spacing.
        _render_held(ctx)
    elif ctx.promoted is not None or ctx.refreshed:
        _render_promoted(ctx)
    elif ctx.current_flight is not None:
        _render_held(ctx)
    else:
        _render_empty(ctx)


def _cycle_trace(ctx: CycleContext) -> _Record | None:
    """The `poll_cycles` row for this cycle, or None. Only a cycle that saw,
    queued, dropped or drew an aircraft is traced, so a missed flight can be
    explained after the fact without a row for every idle cycle.
    """
    detected = ctx.flight if isinstance(ctx.flight, dict) else {}
    shown = ctx.current_flight if isinstance(ctx.current_flight, dict) else {}
    if not (detected or ctx.dropped or ctx.promoted is not None or ctx.panel_changed):
        return None
    return {
        "branch": ctx.branch,
        "detected_hex": detected.get("hex"),
        "detected_callsign": detected.get("callsign"),
        "detected_altitude_ft": detected.get("altitude_ft"),
        "detected_rate_fpm": detected.get("vertical_rate_fpm"),
        "detected_on_ground": detected.get("on_ground"),
        "shown_hex": shown.get("hex"),
        "shown_callsign": shown.get("callsign"),
        "confirmed_state": ctx.confirmed_state,
        "render_state": ctx.render_state,
        "state_source": ctx.state_source,
        "pending": len(ctx.pending),
        "pending_hexes": ",".join(str(e["flight"].get("hex")) for e in ctx.pending) or None,
        "dropped": ",".join(str(h) for h in ctx.dropped) or None,
        "redraw_blocked": ctx.redraw_blocked,
        "panel_changed": ctx.panel_changed,
        "source_fault": ctx.source_fault,
        "tracked_runway": ctx.tracked_runway_id,
    }


def _unshown_route(
    ctx: CycleContext, flight: _Record,
) -> tuple[_Record | None, str, str | None, str | None]:
    """`(route, source, state, directory)` for an aircraft dropped unseen: the
    directory's route when it fits the watched airport, the airline-only
    fallback otherwise. The state is the aircraft's own direction when it has
    one, else the one the route gives; `directory` names the route directory
    that supplied the route, None for the fallback."""
    state = cast("str | None", runway_config.infer_from_flight(flight, None))
    callsign = flight.get("callsign")
    airline_only: tuple[_Record | None, str] = enrich.resolve_airline_only(
        callsign, ctx.manual_registry, ctx.name_overrides)
    if not callsign:
        return airline_only + (state, None)
    cache = ctx.poll_state.get("enrichment_cache")
    if not isinstance(cache, dict):
        cache = {}
    watched = route_sanity.watched_iata_codes(ctx.spec, ctx.tracked_runway_id)
    report = enrich.LookupReport()
    route, source = enrich.resolve_route(
        callsign, cache, now=now_s(), manual_registry=ctx.manual_registry,
        name_overrides=ctx.name_overrides, transport=ctx.route_transport, leg=(state, watched),
        report=report)
    ctx.route_lookups.extend(report.network)
    enrich.trim_cache(cache)
    ctx.poll_state["enrichment_cache"] = cache
    if source not in ("fresh_hit", "cache_hit"):
        return route, source, state, None
    state = state or route_sanity.direction_from_route(route, watched)
    if watched and (state is None or route_sanity.route_contradicts(route, state, watched)):
        return airline_only + (state, None)
    return route, source, state, report.directory


def _unshown_event_rows(ctx: CycleContext) -> list[_Record]:
    """`runway_events` rows for the aircraft this cycle dropped from the
    display queue unseen, so every detected aircraft leaves a record. Each
    carries what the cycle knew: the route when adsbdb has one that fits the
    watched airport (see `_unshown_route()`), the airline from the callsign
    prefix otherwise, and a direction from the vertical rate, the altitude
    trend or the route.
    """
    rows = []
    for entry in ctx.dropped_entries:
        flight = entry["flight"]
        route, source, state, directory = _unshown_route(ctx, flight)
        route = route if isinstance(route, dict) else {}
        rows.append({
            "ts": datetime.fromtimestamp(entry["first_seen"], timezone.utc).isoformat(timespec="seconds"),
            "hex": flight.get("hex"),
            "callsign": flight.get("callsign"),
            "aircraft_type": flight.get("aircraft_type"),
            "confirmed_state": state,
            "corroborated": flight.get("corroborated"),
            "route_source": source,
            "airline": route.get("airline_name"),
            "origin": route.get("origin_iata"),
            "destination": route.get("destination_iata"),
            "tracked_runway": ctx.tracked_runway_id,
            "route_directory": directory,
        })
    return rows


def record(ctx: CycleContext) -> None:
    """The single live `_record_history()` call, its arguments derived
    from `ctx.branch` exactly as each former branch passed them - see
    `_record_history()`'s own docstring for what each write means.
    """
    unshown_rows = _unshown_event_rows(ctx)
    extras: dict[str, Any] = {
        "trace": _cycle_trace(ctx), "unshown_rows": unshown_rows,
        "route_lookups": list(ctx.route_lookups)}
    if ctx.branch == "promoted":
        _record_history(
            ctx.state_dir, ctx.current_flight, ctx.confirmed_state, ctx.route_source, ctx.route,
            ctx.tracked_runway_id, ctx.source_fault, ctx.event_recorded, ctx.now_iso,
            wake_interval_s=ctx.effective_wake_interval_s,
            gallery_name=ctx.gallery_name, route_directory=ctx.route_directory, **extras,
        )
    elif ctx.branch == "held":
        _record_history(
            ctx.state_dir, None, None, None, None,
            ctx.tracked_runway_id, ctx.source_fault, False, ctx.now_iso,
            wake_interval_s=ctx.effective_wake_interval_s,
            # This cycle's own raw detection (`ctx.flight`), not what
            # reached the display (`ctx.current_flight`, unchanged here) -
            # a distinct aircraft that only got queued is still a real
            # detection.
            detected=ctx.flight is not None, **extras,
        )
    else:
        _record_history(
            ctx.state_dir, None, None, None, None,
            ctx.tracked_runway_id, ctx.source_fault, False, ctx.now_iso,
            wake_interval_s=ctx.effective_wake_interval_s, **extras,
        )


def persist(ctx: CycleContext) -> None:
    """The live path's one end-of-cycle save of poll_state.json, written
    only if a branch's mutations changed anything from the snapshot taken
    at load. It runs after every branch's history write, so the
    `last_recorded_*` dedup fields that gate `_should_record_event()`
    reach disk in this save: a crash after a runway_events row committed
    can never leave the next cycle inserting the same event again.
    """
    state_store.persist_poll_state_if_changed(ctx.state_dir, ctx.poll_state, ctx.poll_state_baseline)


def log_cycle(ctx: CycleContext) -> None:
    """Logs only this project's own records/telemetry, never a
    third-party response body or the raw battery millivolt reading.
    `hex=` is this cycle's detection, not necessarily what's displayed
    (`shown=`); `pending=`/`dropped=` report the pacing queue's residual
    loss.
    """
    flight = ctx.flight
    print(
        "poll_loop: hex=%s callsign=%s aircraft_type=%s corroborated=%s altitude_ft=%s confirmed_state=%s "
        "render_state=%s state_source=%s route_source=%s unknown_prefix=%s shown=%s pending=%d dropped=%s "
        "battery_low=%s panel_changed=%s theme=%s effective_theme=%s tracked_runway=%s source_fault=%s hold_exited=%s"
        % (
            (flight or {}).get("hex"),
            (flight or {}).get("callsign"),
            (flight or {}).get("aircraft_type"),
            (flight or {}).get("corroborated"),
            (flight or {}).get("altitude_ft"),
            ctx.confirmed_state,
            ctx.render_state,
            ctx.state_source,
            ctx.route_source,
            ctx.unknown_prefix,
            (ctx.current_flight or {}).get("hex"),
            len(ctx.pending),
            ",".join(str(h) for h in ctx.dropped) if ctx.dropped else None,
            ctx.battery_low,
            ctx.panel_changed,
            ctx.theme_id,
            ctx.effective_theme_id,
            ctx.tracked_runway_id,
            ctx.source_fault,
            ctx.hold_exited,
        )
    )


def cycle_result(ctx: CycleContext) -> _Record:
    """The dict `run_once()` returns to every caller (the systemd
    oneshot and every test). `flight` is
    what this cycle detected, not necessarily what it displayed (see
    "Display pacing" module note) - read poll_state.json's "last_flight"
    for what's actually on the panel. `effective_theme` equals `theme` on
    a no-flight cycle, else the colour_rules-resolved id.
    """
    return {
        "flight": ctx.flight,
        "state": ctx.render_state,
        "panel_changed": ctx.panel_changed,
        "theme": ctx.theme_id,
        # The base theme on a no-flight cycle; the resolved id otherwise.
        "effective_theme": ctx.effective_theme_id,
        "tracked_runway": ctx.tracked_runway_id,
        "source_fault": ctx.source_fault,
        "event_recorded": ctx.event_recorded,
    }


def run_once(
    snapshot: _Record | None = None,
    state_dir: str | None = None,
    geofence: str | None = None,
    lock_timeout_s: float | None = None,
    reconcile_firmware: bool = True,
    zone_fetch: zone_fetch.ZoneFetch | None = None,
    route_transport: object | None = None,
    ledger_root: str | None = None,
    profile: hardware.HardwareProfile | None = None,
    location: tuple[float, float] | None = None,
) -> _Record:
    """One poll cycle: detect -> infer -> enrich -> render -> publish
    (atomic panel/gallery write) -> record (history.db), as a sequence of
    named steps over one `CycleContext`, serialised across every process
    that shares `state_dir` by `poll_cycle_lock()` (held for the cycle's
    whole body, acquired before any state read). `lock_timeout_s` is
    passed straight through to `poll_cycle_lock()` - `None` (the systemd
    oneshot's default) waits up to `POLL_LOCK_WAIT_S`; `0` (the
    overlapping trigger) raises `PollBusy` at once rather than
    ever blocking a request thread. Nested inside the lock, one
    `history_db.connection_scope(state_dir)` spans the whole cycle body,
    so every `history_db.open_db(state_dir)` call this cycle makes on
    this thread - directly, or nested inside `connection_scope` itself if
    a caller (e.g. the companion's request dispatch) is already inside
    one for the same path - shares the one connection this cycle opens.

    `snapshot=None` polls the live aggregators; a non-None `snapshot` is
    a raw aggregator response dict injected by tests (no live network
    call). Returns {"flight", "state", "panel_changed", "theme",
    "effective_theme", "tracked_runway", "source_fault",
    "event_recorded"} (see `cycle_result()`/`run_hold_cycle()`).
    Everything derived from the display (render, enrichment, history row)
    is keyed on the displayed aircraft, never on this cycle's raw
    detection.

    Before any hold decision, `_reconcile_firmware()` folds every
    device-reported OTA outcome into the release registry, unconditionally -
    a battery-hold, quiet-hours or display-off cycle still closes out a
    pending update exactly like a live cycle would. The firmware registry
    lives in the root state directory only, so a caller polling a
    per-device directory passes `reconcile_firmware=False`.

    `profile`: the device's `hardware.HardwareProfile`. `None` is the
    legacy live-frame path; otherwise rendering and the battery
    thresholds come from the profile.

    Hold states: a quiet-hours window and the manual display-off toggle
    both gate through one shared `poll_state["hold_state"]` latch
    (`state_store.hold_state()`), decided by `decide_hold()`. Either
    active takes an early return (`run_hold_cycle()`) before any ADS-B
    call - a hold suppresses detection entirely, not just display.
    "Render once at entry, then hold": the held screen draws once, on the
    first cycle a hold starts, and every subsequent held cycle is a
    no-op. `display_enabled=False` wins over a standing quiet-hours
    window on what the panel shows; the opposite resolution (longest
    sleep wins) governs only how long the device sleeps, in
    stub-server/byos_server.py. The first cycle after all holds clear
    forces one repaint of the live board (`load_display_slots()`'s own
    `hold_exited` bookkeeping).

    `zone_fetch`, when given, is a shared `ZoneFetch` the fleet loop
    fetched once for every device in the zone; this cycle only selects
    from it. With neither a snapshot nor a `zone_fetch`, the cycle fetches
    through the request ledger under `ledger_root` (default: derived from
    `state_dir`). `route_transport` replaces the adsbdb transport.

    The live path itself: `detect_flight`, `load_display_slots`,
    `update_battery_low`, `advance_display_queue`, `render_and_publish`,
    `record`, `persist`, `log_cycle`.
    """
    state_dir = state_dir or DEFAULT_STATE_DIR
    with poll_cycle_lock(state_dir, lock_timeout_s):
        with history_db.connection_scope(state_dir):
            ctx = load_cycle_context(
                snapshot, state_dir, geofence, zone_fetch=zone_fetch,
                route_transport=route_transport, ledger_root=ledger_root, profile=profile,
                location=location)
            # Before the hold decision, so a battery-hold, quiet-hours or
            # display-off cycle still reconciles device-reported OTA
            # outcomes exactly like a live cycle would.
            if reconcile_firmware:
                _reconcile_firmware(ctx.state_dir, history_db.utc_now_iso())
            ctx.hold_kind = decide_hold(ctx.battery_critical, ctx.display_enabled, ctx.quiet_remaining)
            if ctx.hold_kind is not None:
                return run_hold_cycle(ctx)
            if cast("detection.DetectionSpec", ctx.spec).no_location:
                return run_no_location_cycle(ctx)

            detect_flight(ctx)
            load_display_slots(ctx)
            update_battery_low(ctx)
            advance_display_queue(ctx)
            render_and_publish(ctx)
            record(ctx)
            persist(ctx)
            log_cycle(ctx)
            return cycle_result(ctx)
