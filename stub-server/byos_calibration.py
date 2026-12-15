# SPDX-License-Identifier: AGPL-3.0-only
"""The device server's side of a frame's own window and of the calibration
screen: what the record asks for, the sleep cap while it is active, the
first-fetch clock of a registered frame, and the names under which a pending
or retired frame's cached screens are kept.

Everything here degrades to "not calibrated, mode off" on a database error:
a display poll never fails because of calibration.
"""
import os
import re
import sqlite3
import threading
from typing import NamedTuple

from server import calibration_screen, fleet_db, frame_calibration, frame_window, hardware

SLEEP_CAP_S = frame_calibration.SLEEP_CAP_S
MODE_OFF = frame_calibration.MODE_OFF

_OFF = frame_calibration.CalibrationMode(frame_calibration.MODE_OFF, None)
_DB_ERRORS = (fleet_db.FleetDbError, sqlite3.Error, OSError)
_WINDOW_SUFFIX = r"(?:-w\d+-\d+-\d+-\d+)?"

_panels = {}
_panels_lock = threading.Lock()


class FrameState(NamedTuple):
    """What the pending path needs: the frame's usable margins (None when it
    is not calibrated) and its calibration record."""

    margins: frame_window.Margins | None
    mode: frame_calibration.CalibrationMode


def usable_margins(profile, margins):
    """`margins` when they draw a window on `profile`, else None: a type
    that takes no window, or margins that fail validation, are not
    calibration."""
    if margins is None or frame_window.resolve_profile(profile, margins) is profile:
        return None
    return frame_window.Margins(*margins)


def frame_state(conn, mac, profile, now):
    """The margins and the calibration record of the frame with this MAC,
    read inside the caller's connection. A type that takes no window is never
    calibrating, whatever a stray record says; a database error reads as not
    calibrated."""
    try:
        margins = usable_margins(profile, frame_calibration.margins_for(conn, mac))
        if not frame_window.takes_window(profile):
            return FrameState(margins, _OFF)
        return FrameState(margins, frame_calibration.calibration_mode(conn, mac, now))
    except _DB_ERRORS:
        return FrameState(None, _OFF)


def mark_first_fetch(conn, mac, now):
    """Start the 30 minutes for a pending frame being served the screen, in
    the caller's transaction. A database error leaves the record as it was
    and the frame on its answer."""
    try:
        return frame_calibration.mark_shown(conn, mac, now)
    except _DB_ERRORS:
        return False


def capped_sleep_s(base_s, mode):
    """`base_s`, or at most SLEEP_CAP_S while the calibration record is
    requested or showing. Applied to the base interval only."""
    if mode.state == frame_calibration.MODE_OFF:
        return base_s
    return min(base_s, SLEEP_CAP_S)


def mode_for(state_dir, mac, now):
    """The calibration record of a registered frame, from a short read-only
    connection. Off for a frame of a type that takes no window, for an
    unknown frame, and on any database error."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except _DB_ERRORS:
        return _OFF
    try:
        device = fleet_db.get_device_by_mac(conn, mac)
        profile = None if device is None else hardware.REGISTRY.get(device["hardware_type"])
        if profile is None or not frame_window.takes_window(profile):
            return _OFF
        return frame_calibration.calibration_mode(conn, mac, now)
    except _DB_ERRORS:
        return _OFF
    finally:
        conn.close()


def drawn_profile(state_dir, mac, hardware_type):
    """The profile a registered frame's picture is drawn with: its type's,
    with the frame's own window when it has valid margins. None for an
    unknown type and on any database error."""
    profile = hardware.REGISTRY.get(hardware_type) if hardware_type else None
    if profile is None:
        return None
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except _DB_ERRORS:
        return None
    try:
        return frame_window.resolve_profile(profile, frame_calibration.margins_for(conn, mac))
    except _DB_ERRORS:
        return None
    finally:
        conn.close()


def calibration_panel(profile):
    """The calibration screen of `profile`'s type, rendered once per type and
    kept in memory."""
    with _panels_lock:
        panel = _panels.get(profile.key)
        if panel is None:
            panel = calibration_screen.render_panel(profile)
            _panels[profile.key] = panel
        return panel


def note_registered_fetch(state_dir, mac, mode, served_panel, hardware_type, now):
    """Start the 30 minutes when a registered frame is served the calibration
    screen itself: only while the record is requested, and only when the
    panel bytes equal the screen of the frame's type, so a display call made
    before the poll drew it does not count. Never raises."""
    if mode.state != frame_calibration.MODE_REQUESTED:
        return False
    profile = hardware.REGISTRY.get(hardware_type)
    if profile is None or not frame_window.takes_window(profile):
        return False
    try:
        if served_panel != calibration_panel(profile):
            return False
        conn = fleet_db.connect(state_dir, create=False)
    except (ValueError, *_DB_ERRORS):
        return False
    try:
        return frame_calibration.mark_shown(conn, mac, now)
    except _DB_ERRORS:
        return False
    finally:
        conn.close()


# ---- cached pairing, retired and calibration files ----------------------


def window_name(name, margins):
    """The cached file name of a screen drawn for a frame: `name` itself for a
    frame without margins (so no frame that exists today changes), else the
    name with the four margins."""
    if margins is None:
        return name
    stem, ext = os.path.splitext(name)
    return "%s-w%d-%d-%d-%d%s" % (stem, *margins, ext)


def remove_other_windows(directory, name, keep):
    """Remove the cached copies of `name` made for any other window than
    `keep`, so a changed window leaves no stale screen behind."""
    stem, ext = os.path.splitext(name)
    pattern = re.compile(re.escape(stem) + _WINDOW_SUFFIX + re.escape(ext) + r"\Z")
    try:
        names = os.listdir(directory)
    except OSError:
        return
    for existing in names:
        if existing != keep and pattern.match(existing):
            try:
                os.remove(os.path.join(directory, existing))
            except OSError:
                pass


def calibration_file_name():
    """The pending frame's cached calibration screen, named by its design."""
    return "calibration-r%d.bin" % calibration_screen.SCREEN_REVISION
