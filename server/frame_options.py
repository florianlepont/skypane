# SPDX-License-Identifier: AGPL-3.0-only
"""Frame options of the administrator Console: reset a frame's settings and
delete its history.

Leaf module beside `fleet_ops`: it reads the device row, takes the poll guard
injected as `busy_guard` for the frame's directory and writes one audit row.

Security invariants:
- A frame's directory comes from its stored state path through
  `device_dirs.resolve_state_dir`, and only for a path that is exactly
  `devices/<its own id>` (or the live frame's "."): a bad shape or a link
  raises before anything is touched.
- Neither operation is attempted while a poll for the frame can write: a busy
  guard that is not free refuses with `FrameBusy` and changes nothing.
- Deleting history keeps no archive copy. The audit row records the counts of
  the rows removed and nothing about the flights, the owner or the network.
- Neither operation touches the owner, the location, the name, the secret,
  the token or any file other than the frame's own `device_config.json` and
  `history.db`.
"""
from __future__ import annotations

import contextlib
import os
import sqlite3
from collections.abc import Iterator
from typing import NamedTuple

from server import device_config, device_dirs, fleet_db, fleet_ops, history_db

ACTION_RESET_SETTINGS = "device.reset_settings"
ACTION_DELETE_HISTORY = "device.delete_history"


class HistoryDeleted(NamedTuple):
    """How many rows `delete_history` removed."""
    flights: int
    battery: int


@contextlib.contextmanager
def _guarded(
    busy_guard: fleet_ops.BusyGuard | None, directory: str
) -> Iterator[None]:
    """Hold the injected poll guard for `directory`, or refuse when busy."""
    if busy_guard is None:
        yield
        return
    with busy_guard(directory) as free:
        if not free:
            raise fleet_ops.FrameBusy("a poll for this frame is running")
        yield


def _require_own_path(state_path: str, device_id: str) -> None:
    """The stored path is the live frame's or exactly `devices/<its own id>`."""
    if state_path == device_dirs.LIVE_STATE_PATH:
        return
    if (not device_dirs.is_valid_device_id(device_id)
            or state_path != device_dirs.state_path_for(device_id)):
        raise fleet_ops.OpsError("state path does not belong to this frame")


def _frame_directory(conn: sqlite3.Connection, root: str, device_id: str) -> str:
    device = fleet_db.get_device(conn, device_id)
    if device is None:
        raise fleet_ops.NotFound("no such frame")
    state_path = str(device["state_path"])
    _require_own_path(state_path, device_id)
    return device_dirs.resolve_state_dir(root, state_path)


def reset_settings(
    conn: sqlite3.Connection,
    root: str,
    device_id: str,
    actor: fleet_db.AuditActor,
    busy_guard: fleet_ops.BusyGuard | None = None,
) -> None:
    """Put the wake interval, the image refresh period and the LED back to
    their defaults. Every other setting, the owner and the history stay."""
    directory = _frame_directory(conn, root, device_id)
    with _guarded(busy_guard, directory):
        device_config.save_device_config(
            directory,
            wake_interval_s=device_config.CLEAR_WAKE_INTERVAL,
            redraw_interval_s=device_config.CLEAR_REDRAW_INTERVAL,
            led_enabled=device_config.DEFAULT_LED_ENABLED)
        with fleet_db.transaction(conn):
            fleet_db.audit_append(
                conn, actor, ACTION_RESET_SETTINGS, "device", device_id, "ok", None)


def delete_history(
    conn: sqlite3.Connection,
    root: str,
    device_id: str,
    actor: fleet_db.AuditActor,
    busy_guard: fleet_ops.BusyGuard | None = None,
) -> HistoryDeleted:
    """Erase the flights seen (and with them the airline collection, which is
    computed from them) and the battery measurements, for good: no copy is
    archived. Settings, owner, gallery files and diagnostics stay."""
    directory = _frame_directory(conn, root, device_id)
    with _guarded(busy_guard, directory):
        if os.path.isfile(history_db.history_db_path(directory)):
            counts = history_db.clear_history(directory)
        else:
            counts = history_db.HistoryCleared(0, 0)
        with fleet_db.transaction(conn):
            fleet_db.audit_append(
                conn, actor, ACTION_DELETE_HISTORY, "device", device_id, "ok",
                {"flights": counts.flights, "battery": counts.battery})
    return HistoryDeleted(counts.flights, counts.battery)
