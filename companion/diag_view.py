# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame reports about its own health, read for the administrator.

A markup-free read model: `read_admin_diag` turns one frame's history.db
into an `AdminDiag` whose state is one of four words (`reported`,
`not_reported`, `refused`, `unavailable`) and whose values are integers,
closed-vocabulary tokens and code names, never text from the device. The
page module `companion/pages/diag_card.py` turns it into rows.

Nothing older than the diagnostics retention is read, whether or not the
nightly prune has run, and a history file that cannot be read degrades to
`unavailable` instead of raising, so one frame's file never breaks its page.
"""
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import NamedTuple, Optional

from server import diag_codes, history_db, history_diag

REPORTED = "reported"
NOT_REPORTED = "not_reported"
REFUSED = "refused"
UNAVAILABLE = "unavailable"

# The failed wakes the block lists.
FAILED_WAKES_SHOWN = 4

_KB = 1024
_MB = 1024 * 1024
_UNITS = {"en": ("KB", "MB", ".", " "), "fr": ("Ko", "Mo", ",", "\u00a0")}


class FailedWake(NamedTuple):
    """One failed wake: the step that failed, its backoff count and when the
    report that told about it arrived."""

    step: str
    backoff: int
    ts: str


class AdminDiag(NamedTuple):
    """One frame's diagnostics as the administrator card shows them.

    A value the frame did not send is None. A healthy report (stage `none`,
    Wi-Fi reason 0, channel 0) reads as no crash, no reason and no channel.
    """

    state: str
    last_report_ts: Optional[str] = None
    crash_stage: Optional[str] = None
    reset_reason: Optional[int] = None
    reset_reason_name: str = ""
    reset_count: Optional[int] = None
    heap_min: Optional[int] = None
    psram_min: Optional[int] = None
    wifi_reason: Optional[int] = None
    wifi_reason_name: str = ""
    wifi_channel: Optional[int] = None
    panel_busy: Optional[int] = None
    panel_driver: Optional[int] = None
    failed_wakes: tuple[FailedWake, ...] = ()
    refused_count: int = 0
    refused_last_ts: Optional[str] = None


def format_bytes(value: Optional[int], lang: str = "en") -> str:
    """A memory size as kilobytes (whole) below one megabyte and as
    megabytes with one decimal above, in the language's units and decimal
    mark; an empty string for None. French uses Ko and Mo and a no-break
    space before the unit."""
    if value is None:
        return ""
    kilo, mega, mark, space = _UNITS.get(lang, _UNITS["en"])
    kilobytes = round(value / _KB)
    if kilobytes < _KB:
        return "%d%s%s" % (kilobytes, space, kilo)
    return ("%.1f" % (value / _MB)).replace(".", mark) + space + mega


def _since(now_iso: str) -> str:
    """The oldest stored `ts` still inside the retention, in the spelling
    `device_health.ts` and `device_events.ts` use."""
    try:
        now = datetime.fromisoformat(now_iso)
    except (TypeError, ValueError):
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return history_db.utc_text(
        now - timedelta(days=history_diag.DIAG_RETENTION_DAYS))


def _int_or_none(value: object) -> Optional[int]:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _failed_wakes(conn: sqlite3.Connection, since: str) -> tuple[FailedWake, ...]:
    events = history_diag.recent_events(conn, since)
    wakes = [
        FailedWake(str(event["code"]), int(str(event["value"])), str(event["ts"]))
        for event in events if event["kind"] == history_diag.EVENT_FAILED_WAKE]
    return tuple(wakes[:FAILED_WAKES_SHOWN])


def _reported(row: dict[str, object], wakes: tuple[FailedWake, ...]) -> AdminDiag:
    stage = row.get("diag_crash_stage")
    reason = _int_or_none(row.get("diag_reset_reason"))
    wifi = _int_or_none(row.get("diag_wifi_reason")) or None
    channel = _int_or_none(row.get("diag_wifi_channel")) or None
    return AdminDiag(
        state=REPORTED,
        last_report_ts=str(row["ts"]),
        crash_stage=stage if isinstance(stage, str) and stage != "none" else None,
        reset_reason=reason,
        reset_reason_name=diag_codes.reset_reason_name(reason),
        reset_count=_int_or_none(row.get("diag_reset_count")),
        heap_min=_int_or_none(row.get("diag_heap_min")),
        psram_min=_int_or_none(row.get("diag_psram_min")),
        wifi_reason=wifi,
        wifi_reason_name=diag_codes.wifi_reason_name(wifi),
        wifi_channel=channel,
        panel_busy=_int_or_none(row.get("diag_panel_busy")),
        panel_driver=_int_or_none(row.get("diag_panel_driver")),
        failed_wakes=wakes,
    )


def _read(conn: sqlite3.Connection, since: str) -> AdminDiag:
    row = history_diag.latest_diag_row(conn, since)
    wakes = _failed_wakes(conn, since)
    if row is None and wakes:
        # A report that only carried the failed-wake ring has no scalar
        # column; the newest ring entry dates it.
        row = {"ts": wakes[0].ts}
    if row is not None:
        return _reported(row, wakes)
    count, last = history_diag.dropped_count(conn)
    if count > 0 and last is not None and last >= since:
        return AdminDiag(state=REFUSED, refused_count=count, refused_last_ts=last)
    return AdminDiag(state=NOT_REPORTED)


def read_admin_diag(state_dir: str, now_iso: str) -> AdminDiag:
    """The diagnostics of the frame whose state directory is `state_dir`, as
    of `now_iso`. Only rows at or after `now_iso` minus the retention are
    read. Never raises: a history file that is missing, locked or damaged
    gives the `unavailable` state."""
    since = _since(now_iso)
    try:
        with history_db.open_db(state_dir) as conn:
            return _read(conn, since)
    except (sqlite3.Error, OSError):
        return AdminDiag(state=UNAVAILABLE)
