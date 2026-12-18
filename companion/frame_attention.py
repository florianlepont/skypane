# SPDX-License-Identifier: AGPL-3.0-only
"""Why a live frame needs the administrator's attention, for the Fleet list.

A markup-free read model: `reasons_for` returns closed reason codes with an
integer each, in a fixed priority order; the Fleet list owns the wording.
Nothing the device wrote as text reaches a reason.

The thresholds are fixed in code, with no setting to change them; they will
be tuned later from field data:
- two check-ins missed in a row, counted from the next wake the frame
  announced (quiet hours and the low-battery hold are inside it);
- a battery below 20 %, or falling more than 5 points a day over the last
  three Paris days (today's bucket counts only once it holds a few readings);
- at least one crash or failed wake in the last 24 hours;
- a failed update, until the frame runs a newer version than the one that
  failed.

A frame whose history cannot be read gets no reason at all: a broken file
never breaks the list, the frame is simply not flagged.
"""
import os
import pathlib
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any, NamedTuple, Optional, Sequence

from companion import battery
from server import history_db, history_diag, update_result, wake
from server.firmware import versions

MISSED_THRESHOLD = 2
BATTERY_LOW_BELOW = battery.LOW_BATTERY_DISPLAY_PERCENT
DROP_POINTS_PER_DAY = 5.0
RECENT_S = 86400
# Past this much silence since the last check-in, the reason counts days
# without contact instead of missed check-ins, which grow too large to read.
NO_CONTACT_AFTER_S = 86400
# From an hour of silence, and until days are counted, the reason counts the
# hours without contact: a frame waking every 5 minutes would otherwise read
# hundreds of missed check-ins.
NO_CONTACT_HOURS_AFTER_S = 3600

# How many complete Paris days the battery slope reads, and how many
# readings today's partial day needs before it counts as the newest point.
_DROP_DAYS = 3
_PARTIAL_DAY_READINGS = 3
# Days of raw rows fetched for the slope: three complete days plus today.
_DROP_FETCH = timedelta(days=_DROP_DAYS + 1)
# Events are fetched with a margin in their stored spelling, then filtered
# on parsed instants, so the 24 h edge is exact.
_FETCH_MARGIN = timedelta(days=1)

UPDATE_FAILED = "update_failed"
CRASH = "crash"
FAILED_WAKE = "failed_wake"
MISSED = "missed"
NO_CONTACT_HOURS = "no_contact_hours"
NO_CONTACT = "no_contact"
LOW_BATTERY = "low_battery"
BATTERY_DROP = "battery_drop"

PRIORITY = (
    UPDATE_FAILED, CRASH, FAILED_WAKE, NO_CONTACT, NO_CONTACT_HOURS, MISSED, LOW_BATTERY,
    BATTERY_DROP)

SEVERITY_ERROR = "error"
SEVERITY_WARN = "warn"
# The frame itself misbehaved (red); the others may only mean an empty or
# offline frame (amber).
_ERROR_CODES = (UPDATE_FAILED, CRASH, FAILED_WAKE)


class Reason(NamedTuple):
    """One reason: `code` from PRIORITY, `n` its number (count, percent or
    points a day; 0 when it has none) and `severity` error or warn."""
    code: str
    n: int
    severity: str


def _reason(code: str, n: int) -> Reason:
    return Reason(code, n, SEVERITY_ERROR if code in _ERROR_CODES else SEVERITY_WARN)


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def missed_in_a_row(
    next_wake_iso: Optional[str], interval_s: Optional[int], now: datetime
) -> int:
    """Check-ins missed in a row at `now`: 0 before the announced wake, 1 from
    it, one more per interval after it; 0 when either input is missing."""
    if not next_wake_iso or not interval_s or interval_s <= 0:
        return 0
    try:
        due = _utc(datetime.fromisoformat(next_wake_iso))
    except (TypeError, ValueError):
        return 0
    late_s = (_utc(now) - due).total_seconds()
    if late_s < 0:
        return 0
    return 1 + int(late_s // interval_s)


def silent_days(last_checkin_ts: Optional[str], now: datetime) -> Optional[int]:
    """Whole days since the last check-in once at least NO_CONTACT_AFTER_S
    have passed; None before that or without a readable check-in time."""
    if not last_checkin_ts:
        return None
    try:
        seen = _utc(datetime.fromisoformat(last_checkin_ts))
    except (TypeError, ValueError):
        return None
    silent_s = (_utc(now) - seen).total_seconds()
    if silent_s < NO_CONTACT_AFTER_S:
        return None
    return int(silent_s // 86400)


def silent_hours(last_checkin_ts: Optional[str], now: datetime) -> Optional[int]:
    """Whole hours since the last check-in once at least
    NO_CONTACT_HOURS_AFTER_S have passed; None before that or without a
    readable check-in time."""
    if not last_checkin_ts:
        return None
    try:
        seen = _utc(datetime.fromisoformat(last_checkin_ts))
    except (TypeError, ValueError):
        return None
    silent_s = (_utc(now) - seen).total_seconds()
    if silent_s < NO_CONTACT_HOURS_AFTER_S:
        return None
    return int(silent_s // 3600)


def _day(text: object) -> Optional[date]:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        return None


def _drop_points(daily_rows: Sequence[dict[str, Any]], today: date) -> list[tuple[date, Any]]:
    """(day, mean mV) of the points the slope uses, newest first."""
    points = []
    complete = 0
    for row in daily_rows:
        day = _day(row.get("ts"))
        if day is None or day > today:
            continue
        if day == today:
            if int(row.get("reading_count") or 0) >= _PARTIAL_DAY_READINGS:
                points.append((day, row.get("battery_mv")))
            continue
        if complete < _DROP_DAYS:
            points.append((day, row.get("battery_mv")))
            complete += 1
    points.sort(reverse=True)
    return points


def battery_drop_points_per_day(
    daily_rows: Sequence[dict[str, Any]], curve: Any, today: date
) -> Optional[float]:
    """How many points a day the battery lost, from `history_db`'s daily
    averages (newest first): oldest percent minus newest percent over the
    days between them. None with fewer than two days one day apart or an
    unreadable value; negative while charging."""
    points = _drop_points(daily_rows, today)
    if len(points) < 2:
        return None
    (newest_day, newest_mv), (oldest_day, oldest_mv) = points[0], points[-1]
    span = (newest_day - oldest_day).days
    newest = battery.fraction(newest_mv, curve)
    oldest = battery.fraction(oldest_mv, curve)
    if span < 1 or newest is None or oldest is None:
        return None
    # Rounded so curve arithmetic noise cannot push 5.0 over the threshold.
    return round((oldest - newest) * 100 / span, 3)


def update_failed(result: Optional[update_result.Result], running_version: Optional[str]) -> bool:
    """True while the last update result is a failure and the frame does not
    run a newer version than the one that failed. A version that does not
    parse never counts as newer, so the reason stays visible."""
    if result is None or result.kind != update_result.FAILED:
        return False
    failed = versions.parse_version(result.version)
    running = versions.parse_version(running_version)
    return failed is None or running is None or running <= failed


def _connect_read_only(state_dir: str) -> sqlite3.Connection:
    path = os.path.abspath(history_db.history_db_path(state_dir))
    conn = sqlite3.connect(pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0)
    conn.execute("PRAGMA query_only=ON")
    conn.row_factory = sqlite3.Row
    return conn


def _recent_counts(conn: sqlite3.Connection, now: datetime) -> dict[str, int]:
    """Crashes and failed wakes in the last `RECENT_S` seconds."""
    start = now - timedelta(seconds=RECENT_S)
    events = history_diag.events_in(
        conn, history_diag.DIAG_EVENT_KINDS, history_db.utc_text(start - _FETCH_MARGIN),
        history_db.utc_text(now + _FETCH_MARGIN))
    counts = {history_diag.EVENT_CRASH: 0, history_diag.EVENT_FAILED_WAKE: 0}
    for ts, kind, _code, _value, _extra in events:
        moment = history_db.instant_or_none(ts)
        if moment is not None and start <= _utc(moment) <= now and kind in counts:
            counts[kind] += 1
    return counts


def _latest_version(conn: sqlite3.Connection) -> Optional[str]:
    row = conn.execute(
        "SELECT fw_version FROM device_health WHERE fw_version IS NOT NULL "
        "ORDER BY ts DESC LIMIT 1").fetchone()
    return None if row is None else str(row[0])


class _History(NamedTuple):
    crashes: int
    failed_wakes: int
    daily: list[dict[str, Any]]
    running_version: Optional[str]


def _read_history(state_dir: str, now: datetime) -> _History:
    conn = _connect_read_only(state_dir)
    try:
        counts = _recent_counts(conn, now)
        daily = history_db.daily_battery_averages(
            conn, since=history_db.utc_text(now - _DROP_FETCH))
        return _History(
            counts[history_diag.EVENT_CRASH], counts[history_diag.EVENT_FAILED_WAKE],
            daily, _latest_version(conn))
    finally:
        conn.close()


def reasons_for(
    state_dir: str, now: datetime, last_checkin_ts: Optional[str], cfg: dict[str, Any],
    battery_critical: bool, battery_percent: Optional[int], curve: Any,
    running_version: Optional[str] = None,
) -> tuple[Reason, ...]:
    """The reasons of one live frame, highest priority first; empty when it
    needs nothing or its history cannot be read. `running_version` None
    reads the version of its latest check-in."""
    now = _utc(now)
    try:
        history = _read_history(state_dir, now)
        result = update_result.read(state_dir)
    except (sqlite3.Error, OSError):
        return ()
    next_iso, interval_s, _hold = wake.next_wake_status(
        last_checkin_ts, cfg, battery_critical=battery_critical)
    found = {}
    if update_failed(result, running_version or history.running_version):
        found[UPDATE_FAILED] = 0
    if history.crashes:
        found[CRASH] = history.crashes
    if history.failed_wakes:
        found[FAILED_WAKE] = history.failed_wakes
    missed = missed_in_a_row(next_iso, interval_s, now)
    if missed >= MISSED_THRESHOLD:
        days = silent_days(last_checkin_ts, now)
        hours = silent_hours(last_checkin_ts, now)
        if days is not None:
            found[NO_CONTACT] = days
        elif hours is not None:
            found[NO_CONTACT_HOURS] = hours
        else:
            found[MISSED] = missed
    if isinstance(battery_percent, int) and battery_percent < BATTERY_LOW_BELOW:
        found[LOW_BATTERY] = battery_percent
    today = history_db.paris_day_or_none(history_db.utc_text(now))
    drop = battery_drop_points_per_day(history.daily, curve, today) if today else None
    if drop is not None and drop > DROP_POINTS_PER_DAY:
        found[BATTERY_DROP] = int(round(drop))
    return tuple(_reason(code, found[code]) for code in PRIORITY if code in found)
