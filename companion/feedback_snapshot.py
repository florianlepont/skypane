# SPDX-License-Identifier: AGPL-3.0-only
"""The frame state attached to a tester's feedback, built by the server.

Security invariant: the snapshot is a fixed allow-list of typed values
(`KEYS`), each read and converted here; no dict, row or text from storage is
ever copied into it. It never carries a Wi-Fi name, BSSID, IP or MAC
address, location, place or any configuration value. The firmware version
is kept only when it parses as a release version.
"""
import json
import os
import pathlib
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

from companion import battery, frame_attention, frame_health, page_context
from server import history_db, update_result, wake
from server.firmware import versions

KEYS = (
    "battery_percent", "crashes_24h", "failed_wakes_24h", "firmware_version",
    "last_checkin_at", "update_failed")


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _latest_reading(state_dir: str) -> Optional[dict[str, Any]]:
    """The newest check-in row, read-only; None without one or when the
    history cannot be read. The file is never created."""
    path = os.path.abspath(history_db.history_db_path(state_dir))
    if not os.path.isfile(path):
        return None
    try:
        conn = sqlite3.connect(pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0)
        try:
            conn.row_factory = sqlite3.Row
            reading: Optional[dict[str, Any]] = history_db.latest_device_health(conn)
            return reading
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return None


def _battery_percent(reading: Optional[dict[str, Any]], critical: bool, device: Any) -> Optional[int]:
    if critical:
        return 0
    millivolts = reading.get("battery_mv") if reading else None
    if not isinstance(millivolts, (int, float)) or isinstance(millivolts, bool):
        return None
    percent = battery.percent(millivolts, page_context.device_curve(device))
    return percent if isinstance(percent, int) else None


def _checkin_epoch(reading: Optional[dict[str, Any]]) -> Optional[int]:
    moment = history_db.instant_or_none(reading.get("ts")) if reading else None
    return None if moment is None else int(_utc(moment).timestamp())


def _firmware_version(reading: Optional[dict[str, Any]]) -> Optional[str]:
    text = reading.get("fw_version") if reading else None
    return text if versions.parse_version(text) is not None else None


def _count(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def snapshot(device: Any, now: datetime) -> dict[str, Any]:
    """The allow-listed state of `device` (a device_scope.Device) at `now`."""
    state_dir = device.state_dir
    reading = _latest_reading(state_dir)
    version = _firmware_version(reading)
    summary = frame_health.summarize(state_dir, _utc(now), period="24h")
    counted = summary.state == frame_health.OK
    return {
        "battery_percent": _battery_percent(reading, wake.read_battery_critical(state_dir), device),
        "last_checkin_at": _checkin_epoch(reading),
        "firmware_version": version,
        "crashes_24h": _count(summary.crashes) if counted else None,
        "failed_wakes_24h": _count(summary.failed_wakes) if counted else None,
        "update_failed": frame_attention.update_failed(update_result.read(state_dir), version),
    }


def build_snapshot(device: Any, now: datetime) -> str:
    """`snapshot()` as the JSON text stored with the feedback, keys sorted."""
    values = snapshot(device, now)
    return json.dumps({key: values[key] for key in KEYS}, sort_keys=True)
