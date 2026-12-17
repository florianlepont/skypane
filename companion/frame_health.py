# SPDX-License-Identifier: AGPL-3.0-only
"""How a frame did over a period, counted from its own history.db.

A markup-free read model shared by every consumer that shows a count: the
administrator's Diagnostic section, the Fleet list's attention reasons, the
feedback snapshot and the health CSV. One function, `summarize`, so none of
them can disagree. Values are integers, None and closed-vocabulary names
(a Wi-Fi reason name from `server.diag_codes`, a crash stage from the X-Diag
grammar, a release version from the X-Ota-Result grammar), never free text
from the device.

A count the frame never reported in the period is None, never 0: frames
without the diagnostics firmware send no X-Diag and no wake statistics.
Nothing older than the diagnostics retention (90 days) is read, and the
hourly roll-up is never used for a count, because it has no diagnostic
columns. A history file that cannot be read gives the `unavailable` state
instead of raising.

Approximations, by design:
- Quiet hours of the whole period are taken from today's settings; the
  window's history is not stored.
- The short fast check-in window after a change is not logged anywhere, so
  check-ins are counted as cadence slots holding at least one check-in,
  never as rows; a burst cannot push received above expected. Only whole
  slots count, so the slot still running at the end of the period is not
  expected yet.
- The cadence comes from `wake_epochs` (display off, battery hold and the
  configured interval are inside it); a frame with none falls back to the
  configured interval, then the deployed default, then 300 s. Time at the
  display-off cadence is reported as display-off minutes.
- Failed wakes are events kept once per day for the same step and backoff,
  so a repeat on the same day is a slight undercount.
- Update counts start when the device server began recording update
  results as events; earlier installations are not counted.
"""
import bisect
import math
import os
import pathlib
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any, NamedTuple, Optional

from server import device_config, device_policy, diag_codes, history_db, history_diag
from server import wake
from server.diag_report import DIAG_COLUMNS

PERIODS = ("24h", "7d", "all")
DEFAULT_PERIOD = "7d"
_PERIOD_LENGTH = {"24h": timedelta(hours=24), "7d": timedelta(days=7)}

OK = "ok"
NO_CONTACT = "no_contact"
UNAVAILABLE = "unavailable"

# The longest period: diagnostic columns and events are kept this long.
MAX_PERIOD = timedelta(days=history_diag.DIAG_RETENTION_DAYS)

# Cadence used when neither the cadence log, the frame's settings nor the
# deployment name one.
FALLBACK_INTERVAL_S = 300

# Rows are fetched with this margin around the range and filtered on the
# parsed instant, so a stored time spelled with another offset is neither
# lost nor counted twice.
_FETCH_MARGIN = timedelta(days=1)

_ANY_DIAG_SET = " OR ".join(name + " IS NOT NULL" for name in DIAG_COLUMNS)


class PeriodSummary(NamedTuple):
    """One frame over `[start, end)`. None means the frame did not report
    that value in the period, or the state is not `ok`."""

    state: str
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    capped: bool = False
    first_checkin: Optional[datetime] = None
    checkins_received: Optional[int] = None
    checkins_expected: Optional[int] = None
    quiet_excluded: bool = False
    quiet_minutes: int = 0
    display_off_minutes: int = 0
    crashes: Optional[int] = None
    last_crash_stage: Optional[str] = None
    failed_wakes: Optional[int] = None
    wifi_failures: Optional[int] = None
    wifi_top_reason: Optional[str] = None
    updates_ok: Optional[int] = None
    updates_failed: Optional[int] = None
    last_failed_version: Optional[str] = None
    redraws: Optional[int] = None


class _Segment(NamedTuple):
    """A stretch of the range at one cadence, in epoch seconds."""

    start: float
    end: float
    interval_s: int


class _Checkins(NamedTuple):
    received: int
    expected: int
    quiet_excluded: bool
    quiet_minutes: int
    display_off_minutes: int


# What each stored telemetry column is used for: a view, an export, the
# feedback snapshot, or `left_out:` and the reason it is not read.
FIELD_USE: dict[str, str] = {
    "ts": "view:diagnostic",
    "battery_mv": "view:fleet",
    "fw_version": "snapshot:feedback",
    "boot_reason": "left_out:crash events and the reset reason carry what it says",
    "rssi": "export:health_csv",
    "wake_seq": "left_out:sequence counter; cadence slots already show lost wakes",
    "prev_seq": "left_out:sequence counter; cadence slots already show lost wakes",
    "boot_ms": "export:battery_history",
    "wifi_ms": "export:battery_history",
    "wifi_attempts": "export:battery_history",
    "prev_awake_ms": "export:battery_history",
    "prev_request_ms": "export:battery_history",
    "prev_download_ms": "export:battery_history",
    "prev_draw_ms": "export:battery_history",
    "prev_spi_ms": "export:battery_history",
    "prev_tls_ms": "export:battery_history",
    "prev_redraw": "view:diagnostic",
    "prev_outcome": "export:battery_history",
    "diag_crash_stage": "view:diagnostic",
    "diag_reset_reason": "view:diagnostic",
    "diag_reset_count": "view:diagnostic",
    "diag_heap_min": "view:diagnostic",
    "diag_psram_min": "view:diagnostic",
    "diag_wifi_reason": "view:diagnostic",
    "diag_wifi_channel": "view:diagnostic",
    "diag_panel_busy": "view:diagnostic",
    "diag_panel_driver": "view:diagnostic",
    "diag_wifi_refused": "left_out:belongs to the Wi-Fi setup result, not to the counts",
    "diag_wifi_new": "left_out:belongs to the Wi-Fi setup result, not to the counts",
}

FIELD_USE_KINDS = (
    "view:diagnostic", "view:fleet", "export:health_csv",
    "export:battery_history", "snapshot:feedback",
)
LEFT_OUT = "left_out:"


def field_use_gaps(
    columns: tuple[str, ...], uses: Optional[dict[str, str]] = None
) -> tuple[set[str], set[str]]:
    """`(columns with no recorded use, recorded uses naming no column)`
    for the stored `columns`; both empty when the inventory is complete."""
    table = FIELD_USE if uses is None else uses
    return set(columns) - set(table), set(table) - set(columns)


def parse_period(value: Optional[str]) -> str:
    """`value` when it is one of `PERIODS`, else `DEFAULT_PERIOD`."""
    return value if value in PERIODS else DEFAULT_PERIOD


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _first_checkin(conn: sqlite3.Connection) -> Optional[datetime]:
    """The earliest check-in the file still knows of: the oldest raw row or
    the oldest rolled-up hour, whichever comes first."""
    found = []
    raw = conn.execute("SELECT MIN(ts) FROM device_health").fetchone()[0]
    found.append(history_db.instant_or_none(raw))
    try:
        hourly = conn.execute(
            "SELECT MIN(hour_start) FROM device_health_hourly").fetchone()[0]
        found.append(history_db.instant_or_none(hourly))
    except sqlite3.OperationalError:
        pass
    instants = [_utc(moment) for moment in found if moment is not None]
    return min(instants) if instants else None


def period_bounds(
    conn: sqlite3.Connection, period: str, now: datetime
) -> tuple[Optional[datetime], datetime, bool, Optional[datetime]]:
    """`(start, end, capped, first_checkin)` of `period` ending at `now`.
    The start is never before the first check-in nor more than 90 days
    back; `capped` is True when the 90-day limit cut the period. `start`
    is None when the frame never checked in."""
    end = _utc(now)
    first = _first_checkin(conn)
    if first is None:
        return None, end, False, None
    length = _PERIOD_LENGTH.get(parse_period(period), MAX_PERIOD)
    start = max(end - length, first)
    capped = first < end - MAX_PERIOD
    return start, end, capped, first


def _connect_read_only(state_dir: str) -> sqlite3.Connection:
    path = os.path.abspath(history_db.history_db_path(state_dir))
    conn = sqlite3.connect(
        pathlib.Path(path).as_uri() + "?mode=ro", uri=True, timeout=5.0)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _epochs(
    conn: sqlite3.Connection, start: datetime, end: datetime
) -> list[tuple[float, Optional[int]]]:
    """`(instant, interval)` of every cadence change before `end`, oldest
    first; the last one at or before `start` is the cadence in force when
    the range begins."""
    try:
        rows = conn.execute(
            "SELECT ts, wake_interval_s FROM wake_epochs ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        return []
    changes = []
    for ts, interval in rows:
        moment = history_db.instant_or_none(ts)
        if moment is None or moment >= end:
            continue
        valid = isinstance(interval, int) and interval > 0
        changes.append((moment.timestamp(), interval if valid else None))
    changes.sort(key=lambda change: change[0])
    return changes


def _segments(
    changes: list[tuple[float, Optional[int]]], start: float, end: float,
    fallback_s: int,
) -> list[_Segment]:
    """The range cut at each cadence change; a stretch whose cadence is
    undetermined (a NULL interval) is left out."""
    current: Optional[int] = fallback_s
    cuts: list[tuple[float, Optional[int]]] = []
    for moment, interval in changes:
        if moment <= start:
            current = interval
        else:
            cuts.append((moment, interval))
    segments = []
    begin = start
    for moment, interval in cuts + [(end, None)]:
        if current is not None and moment > begin:
            segments.append(_Segment(begin, moment, current))
        begin, current = moment, interval
    return segments


def _quiet_intervals(cfg: dict[str, Any], start: float, end: float) -> list[tuple[float, float]]:
    """The quiet-hours windows of today's settings that overlap
    `[start, end)`, one per local day, clipped to it, in epoch seconds."""
    window = device_policy.quiet_hours_window(cfg)
    if window is None or window[0] == window[1]:
        return []
    zone = device_policy.timezone_for(cfg)
    sh, sm = (int(x) for x in window[0].split(":"))
    eh, em = (int(x) for x in window[1].split(":"))
    wraps = (eh, em) <= (sh, sm)
    first = datetime.fromtimestamp(start, zone).date() - timedelta(days=1)
    last = datetime.fromtimestamp(end, zone).date()
    found = []
    day = first
    while day <= last:
        begin = datetime(day.year, day.month, day.day, sh, sm, tzinfo=zone)
        stop_day: date = day + timedelta(days=1) if wraps else day
        stop = datetime(stop_day.year, stop_day.month, stop_day.day, eh, em, tzinfo=zone)
        low, high = max(begin.timestamp(), start), min(stop.timestamp(), end)
        if low < high:
            found.append((low, high))
        day += timedelta(days=1)
    return found


def _quiet_overlap(
    segment: _Segment, slots: int, quiet: list[tuple[float, float]]
) -> tuple[int, float]:
    """`(slots of segment whose start falls in quiet hours, seconds of the
    segment inside quiet hours)`, by arithmetic per window, never per
    slot."""
    removed, seconds = 0, 0.0
    for low, high in quiet:
        low, high = max(low, segment.start), min(high, segment.end)
        if low >= high:
            continue
        seconds += high - low
        first = math.ceil((low - segment.start) / segment.interval_s)
        after = math.ceil((high - segment.start) / segment.interval_s)
        removed += max(0, min(after, slots) - min(first, slots))
    return removed, seconds


def _slots_hit(
    segment: _Segment, slots: int, checkins: list[float],
    quiet: list[tuple[float, float]],
) -> int:
    """How many whole slots of `segment` outside quiet hours hold at least
    one check-in; `quiet` is sorted and its windows do not overlap."""
    hit = set()
    for moment in checkins:
        if segment.start <= moment < segment.end:
            index = int((moment - segment.start) // segment.interval_s)
            if index < slots:
                hit.add(index)
    starts = [low for low, _ in quiet]
    quiet_hit = set()
    for index in hit:
        moment = segment.start + index * segment.interval_s
        window = bisect.bisect_right(starts, moment) - 1
        if window >= 0 and moment < quiet[window][1]:
            quiet_hit.add(index)
    return len(hit - quiet_hit)


def _count_checkins(
    segments: list[_Segment], checkins: list[float], cfg: dict[str, Any]
) -> _Checkins:
    expected = received = removed = 0
    quiet_s = off_s = 0.0
    if not segments:
        return _Checkins(0, 0, False, 0, 0)
    quiet = _quiet_intervals(cfg, segments[0].start, segments[-1].end)
    for segment in segments:
        slots = int((segment.end - segment.start) // segment.interval_s)
        dropped, seconds = _quiet_overlap(segment, slots, quiet)
        expected += slots - dropped
        removed += dropped
        quiet_s += seconds
        received += _slots_hit(segment, slots, checkins, quiet)
        if segment.interval_s == device_policy.DISPLAY_OFF_SLEEP_S:
            off_s += segment.end - segment.start
    return _Checkins(
        min(received, expected), expected, removed > 0,
        int(quiet_s // 60), int(off_s // 60))


def _rows(
    conn: sqlite3.Connection, start: datetime, end: datetime
) -> list[tuple[float, Optional[int], Optional[int], bool]]:
    """`(instant, prev_redraw, diag_wifi_reason, any diagnostic set)` of
    the check-ins in `[start, end)`."""
    raw = conn.execute(
        "SELECT ts, prev_redraw, diag_wifi_reason, (" + _ANY_DIAG_SET + ") "
        "FROM device_health WHERE ts >= ? AND ts < ?",
        (history_db.utc_text(start - _FETCH_MARGIN),
         history_db.utc_text(end + _FETCH_MARGIN)),
    ).fetchall()
    rows = []
    for ts, redraw, wifi, diag in raw:
        moment = history_db.instant_or_none(ts)
        if moment is not None and start <= moment < end:
            rows.append((moment.timestamp(), redraw, wifi, bool(diag)))
    return rows


def _events(
    conn: sqlite3.Connection, start: datetime, end: datetime
) -> list[tuple[str, str, str, int, int]]:
    kinds = (history_diag.EVENT_CRASH, history_diag.EVENT_FAILED_WAKE,
             history_diag.EVENT_UPDATE_OK, history_diag.EVENT_UPDATE_FAILED)
    found = history_diag.events_in(
        conn, kinds, history_db.utc_text(start - _FETCH_MARGIN),
        history_db.utc_text(end + _FETCH_MARGIN))
    kept = []
    for event in found:
        moment = history_db.instant_or_none(event[0])
        if moment is not None and start <= moment < end:
            kept.append(event)
    return kept


def _last_code(events: list[tuple[str, str, str, int, int]], kind: str) -> Optional[str]:
    codes = [event[2] for event in events if event[1] == kind]
    return codes[-1] if codes else None


def _diag_counts(
    rows: list[tuple[float, Optional[int], Optional[int], bool]],
    events: list[tuple[str, str, str, int, int]],
) -> dict[str, Any]:
    """Crashes, failed wakes and Wi-Fi failures: None each when no row in
    the range carries a diagnostic report."""
    if not any(row[3] for row in rows):
        return {}
    kinds = Counter(event[1] for event in events)
    reasons = Counter(row[2] for row in rows if isinstance(row[2], int) and row[2] > 0)
    top = min(reasons, key=lambda code: (-reasons[code], code)) if reasons else None
    return {
        "crashes": kinds[history_diag.EVENT_CRASH],
        "last_crash_stage": _last_code(events, history_diag.EVENT_CRASH),
        "failed_wakes": kinds[history_diag.EVENT_FAILED_WAKE],
        "wifi_failures": sum(reasons.values()),
        "wifi_top_reason": diag_codes.wifi_reason_name(top) if top is not None else None,
    }


def _update_counts(events: list[tuple[str, str, str, int, int]]) -> dict[str, Any]:
    kinds = Counter(event[1] for event in events)
    return {
        "updates_ok": kinds[history_diag.EVENT_UPDATE_OK],
        "updates_failed": kinds[history_diag.EVENT_UPDATE_FAILED],
        "last_failed_version": _last_code(events, history_diag.EVENT_UPDATE_FAILED),
    }


def _redraws(rows: list[tuple[float, Optional[int], Optional[int], bool]]) -> Optional[int]:
    if all(row[1] is None for row in rows):
        return None
    return sum(1 for row in rows if row[1] == 1)


def _fallback_interval_s(cfg: dict[str, Any]) -> int:
    return wake.effective_wake_interval_s(cfg) or FALLBACK_INTERVAL_S


def _range(
    conn: sqlite3.Connection, now: datetime, period: Optional[str],
    start: Optional[datetime], end: Optional[datetime],
) -> tuple[Optional[datetime], datetime, bool, Optional[datetime]]:
    """The bounds of a named period, or of an explicit `[start, end)`
    clipped like a period: not before the first check-in nor more than 90
    days before `now`."""
    if start is None or end is None:
        return period_bounds(conn, parse_period(period), now)
    first = _first_checkin(conn)
    if first is None:
        return None, _utc(end), False, None
    floor = _utc(now) - MAX_PERIOD
    begin = max(_utc(start), first, floor)
    return begin, max(begin, _utc(end)), _utc(start) < floor, first


def _read(
    conn: sqlite3.Connection, now: datetime, period: Optional[str],
    start: Optional[datetime], end: Optional[datetime], cfg: dict[str, Any],
) -> PeriodSummary:
    begin, stop, capped, first = _range(conn, now, period, start, end)
    if begin is None:
        return PeriodSummary(NO_CONTACT, end=stop)
    rows = _rows(conn, begin, stop)
    events = _events(conn, begin, stop)
    segments = _segments(
        _epochs(conn, begin, stop), begin.timestamp(), stop.timestamp(),
        _fallback_interval_s(cfg))
    checkins = _count_checkins(segments, [row[0] for row in rows], cfg)
    return PeriodSummary(
        OK, begin, stop, capped, first,
        checkins_received=checkins.received,
        checkins_expected=checkins.expected,
        quiet_excluded=checkins.quiet_excluded,
        quiet_minutes=checkins.quiet_minutes,
        display_off_minutes=checkins.display_off_minutes,
        redraws=_redraws(rows),
        **_diag_counts(rows, events),
        **_update_counts(events),
    )


def first_checkin(state_dir: str) -> Optional[datetime]:
    """The frame's first check-in still on record (UTC), or None when it
    never checked in or its history cannot be read. Never raises."""
    if not os.path.isfile(history_db.history_db_path(state_dir)):
        return None
    try:
        conn = _connect_read_only(state_dir)
        try:
            return _first_checkin(conn)
        finally:
            conn.close()
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        return None


def summarize(
    state_dir: str, now: datetime, period: Optional[str] = None,
    start: Optional[datetime] = None, end: Optional[datetime] = None,
    cfg: Optional[dict[str, Any]] = None,
) -> PeriodSummary:
    """The counts of the frame whose state directory is `state_dir`, over
    the named `period` ending at `now` (`DEFAULT_PERIOD` when unknown), or
    over `[start, end)` when both are given. `cfg` is the frame's settings,
    read from its state directory when None. Never raises: a frame with no
    history file is `no_contact`, an unreadable one `unavailable`."""
    if not os.path.isfile(history_db.history_db_path(state_dir)):
        return PeriodSummary(NO_CONTACT, end=_utc(now))
    settings = cfg if cfg is not None else device_config.load_device_config(state_dir)
    try:
        conn = _connect_read_only(state_dir)
        try:
            return _read(conn, now, period, start, end, settings)
        finally:
            conn.close()
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        return PeriodSummary(UNAVAILABLE, end=_utc(now))
