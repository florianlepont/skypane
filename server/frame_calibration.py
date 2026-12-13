# SPDX-License-Identifier: AGPL-3.0-only
"""Where one frame's screen margins live, in the fleet.db meta table.

Both keys are named by the frame's MAC, the one identity that survives
claiming, Reset and retirement, so nothing in those operations moves them and
the fleet.db schema does not change:

    frame_window:<mac>             the four margins (see server.frame_window)
    frame_calibration_until:<mac>  the calibration-screen record
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from server import device_policy, fleet_db, frame_window, hardware

WINDOW_META_PREFIX = "frame_window:"
CALIBRATION_META_PREFIX = "frame_calibration_until:"
ACTION_CALIBRATION = "frame.calibration"

# How long the calibration screen stays up once the frame has fetched it.
CALIBRATION_LIMIT_S = 1800
# A request the frame never fetches lapses after the longest wake interval the
# device configuration accepts plus the time the screen may then stay up.
REQUEST_LIMIT_S = device_policy.WAKE_INTERVAL_MAX_S + CALIBRATION_LIMIT_S
# The frame's sleep never exceeds this while the record is active.
SLEEP_CAP_S = 60

MODE_OFF = "off"
MODE_REQUESTED = "requested"
MODE_SHOWING = "showing"


class MarginsRefused(ValueError):
    """The margins failed validation; `problems` are (field, reason code)."""

    def __init__(self, problems: list[tuple[str, str]]) -> None:
        super().__init__(", ".join(f"{field}: {code}" for field, code in problems))
        self.problems = problems


class Change(NamedTuple):
    """The margins a save replaced and the ones it stored; None is the
    type's own window."""

    old: frame_window.Margins | None
    new: frame_window.Margins | None


class CalibrationMode(NamedTuple):
    """The calibration-screen state: off, requested or showing, and the
    epoch second it ends (None when off)."""

    state: str
    until: int | None


class FrameWindow(NamedTuple):
    """What the poll needs for one frame: its margins (None when not
    calibrated) and whether the calibration screen is on."""

    margins: frame_window.Margins | None
    calibrating: bool


class _Frame(NamedTuple):
    target_type: str
    target_id: str
    profile: hardware.HardwareProfile | None


@contextlib.contextmanager
def _atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """Join the caller's transaction, or open one when none is active."""
    if conn.in_transaction:
        yield
        return
    with fleet_db.transaction(conn):
        yield


def _frame_for(conn: sqlite3.Connection, mac: str) -> _Frame | None:
    """The registered frame with this MAC, else the pending one, else None."""
    if not fleet_db.is_mac(mac):
        return None
    device = fleet_db.get_device_by_mac(conn, mac)
    if device is not None:
        return _Frame(
            "device", str(device["id"]), hardware.REGISTRY.get(str(device["hardware_type"])))
    pending = fleet_db.get_pending_by_mac(conn, mac)
    if pending is not None:
        return _Frame(
            "pending", str(pending["id"]), hardware.REGISTRY.get(str(pending["hardware_type"])))
    return None


def _refusals(
    profile: hardware.HardwareProfile | None, margins: frame_window.Margins
) -> list[tuple[str, str]]:
    if profile is None:
        return [(frame_window.FIELD_WINDOW, frame_window.REASON_NOT_LANDSCAPE)]
    return frame_window.validate(profile, margins)


def _as_list(margins: frame_window.Margins | None) -> list[int] | None:
    return None if margins is None else list(margins)


def margins_for(conn: sqlite3.Connection, mac: str) -> frame_window.Margins | None:
    """One frame's stored margins; None when absent or malformed."""
    return frame_window.parse_stored(fleet_db.meta_get(conn, WINDOW_META_PREFIX + mac))


def save_margins(
    conn: sqlite3.Connection,
    actor: fleet_db.AuditActor,
    mac: str,
    margins: frame_window.Margins | None,
) -> Change | None:
    """Store `margins` for the frame with this MAC, or clear them (None), and
    write one audit row with the old and new values, all in one transaction.

    Returns the old and new values, or None when no frame has that MAC.
    Raises MarginsRefused, writing nothing, when the margins are not valid for
    the frame's hardware type.
    """
    with _atomic(conn):
        frame = _frame_for(conn, mac)
        if frame is None:
            return None
        if margins is not None:
            problems = _refusals(frame.profile, margins)
            if problems:
                raise MarginsRefused(problems)
        old = margins_for(conn, mac)
        key = WINDOW_META_PREFIX + mac
        if margins is None:
            conn.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            fleet_db.meta_set(conn, key, frame_window.dump_margins(margins))
        detail: Mapping[str, object] = {"old": _as_list(old), "new": _as_list(margins)}
        fleet_db.audit_append(
            conn, actor, ACTION_CALIBRATION, frame.target_type, frame.target_id, "ok", detail)
    return Change(old, margins)


# ---- the calibration-screen record ------------------------------------


def _dump_record(until: int, shown: bool) -> str:
    return json.dumps({"until": until, "shown": shown}, separators=(",", ":"), sort_keys=True)


def _parse_record(text: object) -> tuple[int, bool] | None:
    """(until, shown) for the exact stored shape, else None."""
    if not isinstance(text, str):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or set(data) != {"until", "shown"}:
        return None
    until, shown = data["until"], data["shown"]
    if isinstance(until, bool) or not isinstance(until, int) or not isinstance(shown, bool):
        return None
    return until, shown


def _mode_of(text: object, now: int) -> CalibrationMode:
    record = _parse_record(text)
    if record is None or now >= record[0]:
        return CalibrationMode(MODE_OFF, None)
    until, shown = record
    return CalibrationMode(MODE_SHOWING if shown else MODE_REQUESTED, until)


def calibration_mode(conn: sqlite3.Connection, mac: str, now: int) -> CalibrationMode:
    """The calibration-screen state of one frame at `now`."""
    return _mode_of(fleet_db.meta_get(conn, CALIBRATION_META_PREFIX + mac), now)


def start_calibration(conn: sqlite3.Connection, mac: str, now: int) -> bool:
    """Ask for the calibration screen on a frame that exists and takes a
    window. A record that is already active is left as it is, so a shown
    screen is never extended. Returns False, writing nothing, otherwise."""
    with _atomic(conn):
        frame = _frame_for(conn, mac)
        if frame is None or frame.profile is None or not frame_window.takes_window(frame.profile):
            return False
        if calibration_mode(conn, mac, now).state == MODE_OFF:
            fleet_db.meta_set(
                conn, CALIBRATION_META_PREFIX + mac, _dump_record(now + REQUEST_LIMIT_S, False))
    return True


def mark_shown(conn: sqlite3.Connection, mac: str, now: int) -> bool:
    """Record the frame's first fetch of the calibration screen: a requested,
    unexpired record becomes a showing one that lasts CALIBRATION_LIMIT_S from
    `now`. Returns True once; False when there is nothing to mark."""
    with _atomic(conn):
        if calibration_mode(conn, mac, now).state != MODE_REQUESTED:
            return False
        fleet_db.meta_set(
            conn, CALIBRATION_META_PREFIX + mac, _dump_record(now + CALIBRATION_LIMIT_S, True))
    return True


def finish_calibration(conn: sqlite3.Connection, mac: str) -> None:
    """End the calibration screen at once; a no-op without a record."""
    with _atomic(conn):
        conn.execute("DELETE FROM meta WHERE key = ?", (CALIBRATION_META_PREFIX + mac,))


# ---- the batched read -------------------------------------------------


def fleet_windows(conn: sqlite3.Connection, now: int) -> dict[str, FrameWindow]:
    """Every frame's margins and calibration state, from one query, keyed by
    MAC. A frame with neither is absent. Malformed rows read as not set; this
    never raises on a value."""
    rows = conn.execute(
        "SELECT key, value FROM meta WHERE substr(key, 1, ?) = ? OR substr(key, 1, ?) = ?",
        (len(WINDOW_META_PREFIX), WINDOW_META_PREFIX,
         len(CALIBRATION_META_PREFIX), CALIBRATION_META_PREFIX),
    ).fetchall()
    margins: dict[str, frame_window.Margins] = {}
    calibrating: set[str] = set()
    for row in rows:
        key = str(row["key"])
        if key.startswith(WINDOW_META_PREFIX):
            mac = key[len(WINDOW_META_PREFIX):]
            parsed = frame_window.parse_stored(row["value"])
            if fleet_db.is_mac(mac) and parsed is not None:
                margins[mac] = parsed
        else:
            mac = key[len(CALIBRATION_META_PREFIX):]
            if fleet_db.is_mac(mac) and _mode_of(row["value"], now).state != MODE_OFF:
                calibrating.add(mac)
    return {
        mac: FrameWindow(margins.get(mac), mac in calibrating)
        for mac in margins.keys() | calibrating
    }
