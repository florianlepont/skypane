# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame shows, chosen by an administrator: photos, planes or both.

Stored in the fleet.db meta table as `frame_profile:<mac>`, named by the MAC
so claim, Reset and retirement leave it in place and the schema does not
change. A frame with no row, or a row that is not one of PROFILES, is a plane
frame in every reader, so a missing or hand-edited value fails safe to the
behaviour every frame had before profiles existed.

This module imports only the standard library and server.fleet_db, so the
device server, the poll and the companion can all read it cheaply.
"""
from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from server import fleet_db

PROFILE_META_PREFIX = "frame_profile:"
PROFILE_PHOTO = "photo"
PROFILE_PLANE = "plane"
PROFILE_BOTH = "both"
# The order Prepare and the profile tiles list them in.
PROFILES = (PROFILE_PHOTO, PROFILE_PLANE, PROFILE_BOTH)
DEFAULT_PROFILE = PROFILE_PLANE

# What a frame draws at a given moment; only a Both frame may choose.
MODE_PLANE = "plane"
MODE_PHOTO = "photo"
DISPLAY_MODE_KEY = "display_mode"

# The "frame." prefix puts the change under the Activity page's frames filter.
ACTION_PROFILE = "frame.profile"


class Change(NamedTuple):
    """The stored profile a change replaced (None when there was no valid
    row) and the one it stored."""

    old: str | None
    new: str


@contextlib.contextmanager
def _atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """Join the caller's transaction, or open one when none is active."""
    if conn.in_transaction:
        yield
        return
    with fleet_db.transaction(conn):
        yield


def _target_for(conn: sqlite3.Connection, mac: str) -> tuple[str, str] | None:
    """(audit target type, row id) of the registered frame with this MAC,
    else the pending one, else None."""
    if not fleet_db.is_mac(mac):
        return None
    device = fleet_db.get_device_by_mac(conn, mac)
    if device is not None:
        return "device", str(device["id"])
    pending = fleet_db.get_pending_by_mac(conn, mac)
    if pending is not None:
        return "pending", str(pending["id"])
    return None


def normalise_profile(value: object) -> str:
    """The profile `value` names; anything that is not exactly one of
    PROFILES reads as plane."""
    if isinstance(value, str) and value in PROFILES:
        return value
    return DEFAULT_PROFILE


def profile_of(conn: sqlite3.Connection, mac: str) -> str:
    """One frame's profile; plane when no valid row is stored."""
    return normalise_profile(fleet_db.meta_get(conn, PROFILE_META_PREFIX + mac))


def fleet_profiles(conn: sqlite3.Connection) -> dict[str, str]:
    """Every stored profile by MAC, from one query. Rows with a malformed MAC
    or an unknown value are left out, so those frames read as plane."""
    rows = conn.execute(
        "SELECT key, value FROM meta WHERE substr(key, 1, ?) = ?",
        (len(PROFILE_META_PREFIX), PROFILE_META_PREFIX),
    ).fetchall()
    found: dict[str, str] = {}
    for row in rows:
        mac = str(row["key"])[len(PROFILE_META_PREFIX):]
        value = row["value"]
        if fleet_db.is_mac(mac) and isinstance(value, str) and value in PROFILES:
            found[mac] = value
    return found


def write_profile(conn: sqlite3.Connection, mac: str, profile: str) -> None:
    """Store `profile` for this MAC inside the caller's transaction and write
    no audit row: the caller's own audit row records the choice.

    Raises ValueError for a value outside PROFILES or a malformed MAC.
    """
    if profile not in PROFILES:
        raise ValueError("unknown frame profile")
    if not fleet_db.is_mac(mac):
        raise ValueError("malformed MAC")
    fleet_db.meta_set(conn, PROFILE_META_PREFIX + mac, profile)


def set_profile(
    conn: sqlite3.Connection,
    actor: fleet_db.AuditActor,
    mac: str,
    profile: str,
) -> Change | None:
    """Store `profile` for the frame with this MAC and write one audit row
    with the old and new values, in one transaction.

    Returns the old and new values, or None when no frame has that MAC. A
    change to the profile the frame already reads as (plane for a frame with
    no row) writes nothing, so the audit log is not padded. Raises ValueError,
    writing nothing, for a value outside PROFILES.
    """
    if profile not in PROFILES:
        raise ValueError("unknown frame profile")
    with _atomic(conn):
        target = _target_for(conn, mac)
        if target is None:
            return None
        stored = fleet_db.meta_get(conn, PROFILE_META_PREFIX + mac)
        old = stored if stored in PROFILES else None
        if normalise_profile(old) == profile:
            return Change(old, profile)
        fleet_db.meta_set(conn, PROFILE_META_PREFIX + mac, profile)
        target_type, target_id = target
        fleet_db.audit_append(
            conn, actor, ACTION_PROFILE, target_type, target_id, "ok",
            {"old": old, "new": profile})
    return Change(old, profile)


def effective_mode(profile: str, device_cfg: Mapping[str, object]) -> str:
    """What the frame draws now: photo for a Photo frame, or for a Both frame
    whose configuration chose photo; plane otherwise. The configuration's
    choice counts only on a Both frame."""
    if profile == PROFILE_PHOTO:
        return MODE_PHOTO
    if profile == PROFILE_BOTH and device_cfg.get(DISPLAY_MODE_KEY) == MODE_PHOTO:
        return MODE_PHOTO
    return MODE_PLANE


def may_choose_mode(profile: str) -> bool:
    """True when the frame's owner may switch between photos and planes."""
    return profile == PROFILE_BOTH
