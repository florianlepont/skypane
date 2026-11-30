# SPDX-License-Identifier: AGPL-3.0-only
"""What one poll cycle records into `history.db` and the gallery: the
runway-event transition check, the accessory writes that each run in their
own savepoint, the one history transaction of a cycle, and the PNG gallery
of rendered panels. Nothing here runs a cycle step or reads a clock; the
cycle steps in `server/poll_cycle.py` call these functions with everything
they need.
"""
from __future__ import annotations

import io
import os
import sqlite3
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

import server.atomic_io as atomic_io
import server.history_db as history_db

if TYPE_CHECKING:
    from PIL import Image

# A JSON object read from or written to poll_state.json or a provider response.
_Record = dict[str, Any]

# Each archived PNG is a full 1200x1600 panel image (a few hundred KB) -
# this cap bounds the gallery directory to single-digit megabytes of disk
# use regardless of how long the server has been running.
GALLERY_DIRNAME = "gallery"
GALLERY_MAX_ENTRIES = 25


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
