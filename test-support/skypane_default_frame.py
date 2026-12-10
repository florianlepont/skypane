# SPDX-License-Identifier: AGPL-3.0-only
"""The one frame a companion test server starts with.

A companion server serves nothing for a state root that holds no frame, so a
test that opens a page of "the" frame needs a frame to open. `seed_default_frame`
registers one the way a real one is stored: a fleet.db row and its own
`devices/<id>/` directory. It leaves a state root alone when that root already
holds a fleet.db with at least one frame, so a test that seeds its own fleet is
never changed.

No pytest import.
"""
import os
import sqlite3
from types import SimpleNamespace

from server import device_dirs, fleet_db, hardware

DEFAULT_FRAME_NAME = "Orly frame"
OWNER_EMAIL = "default-frame-owner@example.test"
_MAC = "aa:bb:cc:00:0d:01"
_SECRET_HASH = "d" * 64


def _has_frames(state_dir):
    if not os.path.exists(os.path.join(state_dir, fleet_db.FLEET_DB_FILENAME)):
        return False
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return False
    try:
        return bool(fleet_db.list_devices(conn))
    except (fleet_db.FleetDbError, sqlite3.Error):
        return False
    finally:
        conn.close()


def seed_default_frame(state_dir):
    """Register the default frame in `state_dir` and return its id and
    directory (`SimpleNamespace(id, dir)`), or None when the root already
    holds a frame."""
    os.makedirs(state_dir, exist_ok=True)
    if _has_frames(state_dir):
        return None
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
        owner = fleet_db.get_user_by_email(conn, OWNER_EMAIL)
        owner_id = (
            fleet_db.add_user(conn, OWNER_EMAIL, "user") if owner is None
            else owner["id"])
        device_id = fleet_db.add_device(
            conn, _MAC, _SECRET_HASH, hardware.LEGACY_KEY, owner_id,
            name=DEFAULT_FRAME_NAME)
    finally:
        conn.close()
    profile = hardware.REGISTRY[hardware.LEGACY_KEY]
    directory = device_dirs.provision_device_dir(
        state_dir, device_id, profile.width, profile.height)
    return SimpleNamespace(id=device_id, dir=directory)


def frame_id(state_dir):
    """The id of the frame a plain page path stands for in `state_dir`: the
    first frame by name then id, registering the default frame first when the
    root holds none."""
    seed_default_frame(state_dir)
    from companion import device_scope
    return device_scope.load_devices(state_dir)[0].id


def frame_dir(state_dir):
    """The directory of `frame_id(state_dir)`: where a test puts one frame's
    history, config, gallery and panel before its server starts."""
    return device_dirs.resolve_state_dir(
        state_dir, device_dirs.state_path_for(frame_id(state_dir)))
