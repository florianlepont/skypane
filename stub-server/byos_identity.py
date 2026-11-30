# SPDX-FileCopyrightText: 2026 YODE PTE LTD
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
# Modified from FlightPortrait (github.com/flightportrait/frame) for
# SkyPane; the changes are listed in stub-server/VENDOR.md. Full licence
# text: firmware/LICENSE.
"""Device identity of the device server (stub-server/byos_server.py): the
token-to-MAC match, hardware-type resolution from fleet.db, the hardware
claim check, and the per-request device context.

A failure at any step is an explicit refusal; nothing falls back to the
live frame's image or root state. byos_server.py re-exports every name
defined here.
"""
import hmac
import os
import re
import sqlite3
import threading
from collections import namedtuple

from server import device_dirs, device_policy, fleet_db, hardware
from server.panel_format import HEIGHT, WIDTH


IMAGE_BYTES = 960000


_fleet_status_cache: dict[str, tuple[str, str]] = {}
_fleet_status_lock = threading.Lock()


def _note_fleet_status(state_dir, status, detail=""):
    """Record the fleet.db state once per change: one log line and one
    fleet_status.json write, nothing per unchanged request. A read-only
    state directory never fails a poll.
    """
    with _fleet_status_lock:
        key = (status, detail)
        if _fleet_status_cache.get(state_dir) == key:
            return
        first = state_dir not in _fleet_status_cache
        _fleet_status_cache[state_dir] = key
    if status == fleet_db.STATUS_FAULT:
        print("fleet.db: fault (%s)" % detail)
    elif status == fleet_db.STATUS_OK and first:
        print("fleet.db: ok")
    try:
        fleet_db.write_status(state_dir, status, detail)
    except OSError:
        pass


def _resolve_device_id(state, presented_token):
    """The MAC byos issued `presented_token` to, compared with
    hmac.compare_digest against every stored token (never `==`, the same
    timing reason bearer_ok() above already gives), or None when none
    matches: an unmatched token resolves to no device.
    """
    if not isinstance(presented_token, str):
        return None
    presented_bytes = presented_token.encode("utf-8", "surrogateescape")
    # list(...): this runs on a ThreadingHTTPServer worker while
    # /device/v1/setup can concurrently insert into this same dict --
    # iterating the live dict directly risks "dictionary changed size
    # during iteration" (bearer_ok() above already snapshots for the
    # same reason).
    for mac, stored in list(state["tokens"].items()):
        stored_bytes = stored.encode("utf-8", "surrogateescape")
        if hmac.compare_digest(presented_bytes, stored_bytes):
            return mac
    return None


# Returned by _fleet_device_type() when fleet.db cannot answer (absent,
# unmigrated or faulted).
_FLEET_UNAVAILABLE = object()
_unresolved_logged: set[tuple[str, object]] = set()
_unresolved_logged_lock = threading.Lock()


def _fleet_device_type(state_dir, mac):
    """The hardware_type fleet.db stores for `mac` (a str), None when it
    has no row for that MAC, or _FLEET_UNAVAILABLE when fleet.db cannot
    answer. Never raises. The type is server-assigned: nothing a device
    sends is ever consulted.
    """
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except fleet_db.FleetDbAbsent:
        _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
        return _FLEET_UNAVAILABLE
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return _FLEET_UNAVAILABLE
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
            return _FLEET_UNAVAILABLE
        row = fleet_db.get_device_by_mac(conn, mac)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return _FLEET_UNAVAILABLE
    finally:
        conn.close()
    stored = row["hardware_type"] if row is not None else None
    return stored if isinstance(stored, str) else None


# A hardware type claim a frame sends in X-Hw-Type: lower-case key shape only.
_HW_TYPE_CLAIM_RE = re.compile(r"\A[a-z0-9-]{1,64}\Z")
_claim_mismatch_logged: set[tuple[str, str]] = set()
_claim_mismatch_lock = threading.Lock()


def claim_contradicts(raw_claim, resolved_type):
    """True when a well-formed claim differs from the server-assigned type.

    The claim can only withdraw the firmware offer and the container; it
    never selects a type. Absent, malformed or unresolvable cases are False.
    """
    if not isinstance(raw_claim, str) or resolved_type is None:
        return False
    if _HW_TYPE_CLAIM_RE.match(raw_claim) is None:
        return False
    return raw_claim != resolved_type


def _log_claim_mismatch_once(mac, claim):
    """One line per (mac, claim); the claim is regex-validated by the caller."""
    with _claim_mismatch_lock:
        first = (mac, claim) not in _claim_mismatch_logged
        _claim_mismatch_logged.add((mac, claim))
    if first:
        print("ota: %s claim mismatch (%s); no firmware offer" % (mac, claim))


def _log_unresolved_type_once(mac, stored):
    with _unresolved_logged_lock:
        first = (mac, stored) not in _unresolved_logged
        _unresolved_logged.add((mac, stored))
    if first:
        print("ota: %s has no usable hardware type (%s); no firmware offer" % (mac, stored))


def resolve_hardware_type(state_dir, mac):
    """The hardware type key the server assigned to `mac`, or None when
    it cannot be resolved (no fleet.db row, a key that is unknown or not
    available here). Fails closed: with fleet.db unavailable nothing
    resolves, so no firmware is offered.
    """
    stored = _fleet_device_type(state_dir, mac)
    if stored is _FLEET_UNAVAILABLE:
        return None
    if stored is None:
        return None
    if not hardware.is_known(stored) or stored not in hardware.available_types():
        _log_unresolved_type_once(mac, stored)
        return None
    return stored


# --- Token to device context -------------------------------------------
#
# Every display poll is bound to exactly one device: the token resolves to
# a MAC, the MAC to a fleet.db row, the row's state_path to a directory
# through device_dirs (the only code that turns a stored path into a
# filesystem path). A failure at any step is an explicit refusal; nothing
# ever falls back to the live frame's image or root state.
DeviceContext = namedtuple(
    "DeviceContext",
    "device_id mac state_dir image_path width height expected_bytes is_live "
    "recover_mv",
    defaults=(device_policy.BATTERY_CRITICAL_RECOVER_MV,))
# A registered but unassigned (pending) or retired frame: it has a token
# and a fleet.db row but no devices/ directory.
PendingContext = namedtuple("PendingContext", "row")
_NO_DEVICE = object()
_STATE_UNAVAILABLE = object()


def _fleet_row(state_dir, lookup):
    """`lookup(conn)` against a migrated, readable fleet.db: the row, None
    when it has no such row, or _FLEET_UNAVAILABLE when fleet.db cannot
    answer. Never raises.
    """
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except fleet_db.FleetDbAbsent:
        _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
        return _FLEET_UNAVAILABLE
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return _FLEET_UNAVAILABLE
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
            return _FLEET_UNAVAILABLE
        return lookup(conn)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return _FLEET_UNAVAILABLE
    finally:
        conn.close()


def _row_by_mac(mac):
    return lambda conn: conn.execute(
        "SELECT id, hardware_type, state_path FROM devices WHERE mac = ?",
        (mac,)).fetchone()


def _row_by_id(device_id):
    return lambda conn: conn.execute(
        "SELECT id, hardware_type, state_path FROM devices WHERE id = ?",
        (device_id,)).fetchone()


def _live_context(args, mac, device_id=None):
    return DeviceContext(device_id, mac, args.state_dir, args.image,
                         WIDTH, HEIGHT, IMAGE_BYTES, True)


def _context_without_fleet_db(args, mac):
    """The live frame's context, or _STATE_UNAVAILABLE, while fleet.db
    cannot answer. An install without a devices/ directory has only the
    live frame, so every authenticated MAC is it. Once per-device state
    exists only a MAC recorded as live is served the live image and
    state; any other MAC, or a missing or unreadable record, is refused.
    """
    if not device_dirs.devices_dir_exists(args.state_dir):
        return _live_context(args, mac)
    live_macs = device_dirs.read_live_macs(args.state_dir)
    if live_macs is not None and mac in live_macs:
        return _live_context(args, mac)
    return _STATE_UNAVAILABLE


def _pending_context(state_dir, mac):
    """PendingContext for a MAC with a pending or retired row, else
    _NO_DEVICE (or _STATE_UNAVAILABLE when fleet.db cannot answer).
    """
    row = _fleet_row(
        state_dir, lambda conn: fleet_db.get_pending_by_mac(conn, mac))
    if row is _FLEET_UNAVAILABLE:
        return _STATE_UNAVAILABLE
    if row is None:
        return _NO_DEVICE
    return PendingContext(row)


def _device_context(args, mac):
    """The DeviceContext for `mac`, or _NO_DEVICE (answer 401) when fleet.db
    is usable but has no row for it, or _STATE_UNAVAILABLE (answer 503)
    when the stored state_path or hardware type cannot be used. With
    fleet.db unusable see _context_without_fleet_db.
    """
    row = _fleet_row(args.state_dir, _row_by_mac(mac))
    if row is _FLEET_UNAVAILABLE:
        return _context_without_fleet_db(args, mac)
    if row is None:
        return _pending_context(args.state_dir, mac)
    try:
        directory = device_dirs.resolve_state_dir(args.state_dir, row["state_path"])
    except (ValueError, TypeError, OSError):
        return _STATE_UNAVAILABLE
    if row["state_path"] == device_dirs.LIVE_STATE_PATH:
        return _live_context(args, mac, row["id"])
    try:
        profile = hardware.get_profile(row["hardware_type"], os.environ)
    except (hardware.UnknownHardwareType, TypeError):
        return _STATE_UNAVAILABLE
    return DeviceContext(
        row["id"], mac, directory,
        os.path.join(directory, device_dirs.PANEL_FILENAME),
        profile.width, profile.height, (profile.width // 2) * profile.height,
        False, profile.battery.critical_recover_mv)
