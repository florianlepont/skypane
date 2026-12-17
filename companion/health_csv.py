# SPDX-License-Identifier: AGPL-3.0-only
"""The rows of the administrator's health CSV: one per frame per Paris day.

Every count comes from `frame_health.summarize` over that day's explicit
`[start, end)` (today ends at `now`), so a row says what the Diagnostic
section says for the same day. The battery columns are read from the raw
check-ins of the day through the frame's own discharge curve, and the
median RSSI is how the stored `rssi` column is read at all.

Rules:
- Frames are the registered ones plus a re-activated pending frame whose
  history is still kept; retired frames are left out.
- Days run from the frame's first check-in still on record, at most the
  last `MAX_DAYS` days, oldest first. A day is a Paris calendar day, so a
  daylight-saving change is one row of 23 or 25 hours.
- A value the frame did not report that day is None (an empty cell), never 0.
- A frame whose files cannot be read is skipped; its id alone is written to
  stderr, never a reading.
"""
import os
import pathlib
import sqlite3
import statistics
import sys
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, NamedTuple, Optional
from zoneinfo import ZoneInfo

from companion import battery, frame_health
from server import device_config, device_dirs, fleet_db, hardware, history_db

MAX_DAYS = 90
PARIS = ZoneInfo("Europe/Paris")

HEADER = (
    "date", "frame_id", "frame_name", "hardware_type",
    "checkins_received", "checkins_expected",
    "battery_min_percent", "battery_max_percent", "battery_drop_points",
    "crashes", "failed_wakes", "wifi_failures", "updates_ok", "updates_failed",
    "redraws", "quiet_minutes", "display_off_minutes", "rssi_median",
    "unreported_fields",
)

# The stored columns no view, export or snapshot reads, by choice.
UNREPORTED_FIELDS = ";".join(sorted(
    name for name, use in frame_health.FIELD_USE.items()
    if use.startswith(frame_health.LEFT_OUT)))

_STORAGE_ERRORS = (sqlite3.Error, OSError, ValueError, OverflowError)


class Frame(NamedTuple):
    frame_id: str
    name: str
    hardware_type: str
    state_dir: str


class _DayReadings(NamedTuple):
    """The day's battery percents in check-in order and its RSSI values."""
    percents: list[int]
    rssi: list[int]


def _frame(root, frame_id, state_path, hardware_type, name):
    """The frame of one stored row, or None when its id or path is not the
    canonical one."""
    frame_id = str(frame_id)
    if device_dirs.DEVICE_ID_RE.fullmatch(frame_id) is None:
        return None
    if state_path != device_dirs.state_path_for(frame_id):
        return None
    try:
        directory = device_dirs.resolve_state_dir(root, state_path)
    except ValueError:
        return None
    return Frame(frame_id, str(name or ""), str(hardware_type or ""), directory)


def list_frames(root: str) -> list[Frame]:
    """The registered frames and the pending ones that still have a history
    directory, ordered by frame id. Raises sqlite3.Error or
    fleet_db.FleetDbError when fleet.db cannot be read."""
    conn = fleet_db.connect_readonly(root)
    try:
        conn.row_factory = sqlite3.Row
        devices = fleet_db.list_devices(conn)
        pending = [row for row in fleet_db.list_pending(conn)
                   if row["status"] == fleet_db.PENDING_STATUS_PENDING
                   and row["previous_device_id"] and row["previous_state_path"]]
    finally:
        conn.close()
    registered = {str(row["id"]) for row in devices}
    frames = [_frame(root, row["id"], row["state_path"], row["hardware_type"], row["name"])
              for row in devices]
    frames += [
        _frame(root, row["previous_device_id"], row["previous_state_path"],
               row["hardware_type"], row["previous_name"])
        for row in pending if str(row["previous_device_id"]) not in registered]
    found = {f.frame_id: f for f in frames if f is not None}
    return [found[key] for key in sorted(found)]


def _curve(hardware_type):
    try:
        return hardware.get_profile(hardware_type, os.environ).battery.curve
    except Exception:
        return None


def day_bounds(day: date, zone=PARIS) -> tuple[datetime, datetime]:
    """`[start, end)` of the local calendar `day` in UTC."""
    start = datetime.combine(day, time(0), zone)
    after = day + timedelta(days=1)
    end = datetime.combine(after, time(0), zone)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def days_for(first: Optional[datetime], now: datetime, zone=PARIS) -> list[date]:
    """The local days from the first check-in to today, the last `MAX_DAYS`
    of them at most, oldest first; none when there was no check-in."""
    if first is None:
        return []
    today = now.astimezone(zone).date()
    begin = max(first.astimezone(zone).date(), today - timedelta(days=MAX_DAYS - 1))
    return [begin + timedelta(days=n) for n in range((today - begin).days + 1)]


def _int_or_none(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _readings(state_dir, start, end, curve, zone) -> dict[date, _DayReadings]:
    """The raw check-ins of `[start, end)` grouped by local day."""
    path = os.path.abspath(history_db.history_db_path(state_dir))
    conn = sqlite3.connect(pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        raw = conn.execute(
            "SELECT ts, battery_mv, rssi FROM device_health WHERE ts >= ? AND ts < ?"
            " ORDER BY ts, id",
            (history_db.utc_text(start - timedelta(days=1)),
             history_db.utc_text(end + timedelta(days=1)))).fetchall()
    finally:
        conn.close()
    stamped = []
    for ts, battery_mv, rssi in raw:
        moment = history_db.instant_or_none(ts)
        if moment is not None and start <= moment < end:
            stamped.append((moment, battery_mv, rssi))
    stamped.sort(key=lambda row: row[0])
    days: dict[date, _DayReadings] = {}
    for moment, battery_mv, rssi in stamped:
        bucket = days.setdefault(moment.astimezone(zone).date(), _DayReadings([], []))
        value = battery.percent(battery_mv, curve)
        if value is not None:
            bucket.percents.append(value)
        signal = _int_or_none(rssi)
        if signal is not None:
            bucket.rssi.append(signal)
    return days


def _battery_cells(readings: Optional[_DayReadings]) -> tuple[Any, Any, Any]:
    if readings is None or not readings.percents:
        return None, None, None
    values = readings.percents
    return min(values), max(values), max(0, values[0] - values[-1])


def _rssi_median(readings: Optional[_DayReadings]):
    if readings is None or not readings.rssi:
        return None
    middle = statistics.median(readings.rssi)
    return int(middle) if float(middle).is_integer() else middle


def _row(frame, day, summary, readings):
    low, high, drop = _battery_cells(readings)
    return (
        day.isoformat(), frame.frame_id, frame.name, frame.hardware_type,
        summary.checkins_received, summary.checkins_expected, low, high, drop,
        summary.crashes, summary.failed_wakes, summary.wifi_failures,
        summary.updates_ok, summary.updates_failed, summary.redraws,
        summary.quiet_minutes, summary.display_off_minutes, _rssi_median(readings),
        UNREPORTED_FIELDS,
    )


def frame_rows(frame: Frame, now: datetime, zone=PARIS) -> list[tuple]:
    """The rows of one frame, oldest day first. Raises on a storage error."""
    if not os.path.isfile(history_db.history_db_path(frame.state_dir)):
        return []
    cfg = device_config.load_device_config(frame.state_dir)
    whole = frame_health.summarize(frame.state_dir, now, "all", cfg=cfg)
    if whole.state == frame_health.UNAVAILABLE:
        raise OSError("history unavailable")
    days = days_for(whole.first_checkin, now, zone)
    if not days:
        return []
    first_start = day_bounds(days[0], zone)[0]
    readings = _readings(frame.state_dir, first_start, now, _curve(frame.hardware_type), zone)
    rows = []
    for day in days:
        start, end = day_bounds(day, zone)
        summary = frame_health.summarize(
            frame.state_dir, now, start=start, end=min(end, now), cfg=cfg)
        if summary.state == frame_health.UNAVAILABLE:
            raise OSError("history unavailable")
        if summary.state != frame_health.OK:
            continue
        rows.append(_row(frame, day, summary, readings.get(day)))
    return rows


def health_rows(root_state_dir: str, now: datetime, zone=PARIS) -> list[tuple]:
    """Every frame's rows, frames by id, days oldest first. A frame that
    cannot be read is skipped. Raises when fleet.db itself cannot be read."""
    rows: list[tuple] = []
    for frame in list_frames(root_state_dir):
        try:
            rows.extend(frame_rows(frame, now, zone))
        except _STORAGE_ERRORS:
            print("health csv: skipped frame %s" % frame.frame_id, file=sys.stderr)
    return rows
