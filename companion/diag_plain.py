# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame's recent diagnostics say, in four plain states.

An owner or co-manager never sees a code, a figure or a step name from a
frame's reports. This module maps the last few days of them to one of four
states (`restarted`, `power`, `wifi`, `screen`) or to nothing, and each state
carries a fixed sentence and a fixed tip. No value from the data ever flows
into a returned value: the evidence only selects a state.

Evidence must be inside `PLAIN_WINDOW_DAYS`; an older report, a healthy one,
a missing one and a history file that cannot be read all give None, because a
wrong claim is worse than silence. The first state that applies wins, in the
order restarted, power, wifi, screen. No markup here.
"""
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import NamedTuple, Optional

from companion import i18n
from server import diag_codes, history_db, history_diag

# Evidence older than this many days is ignored (a display choice).
PLAIN_WINDOW_DAYS = 3

# More events than the window can hold in practice: the readers dedupe an
# event to one row per UTC day, at most five distinct ones per report.
_EVENTS_READ = 200

KEY_RESTARTED = "restarted"
KEY_POWER = "power"
KEY_WIFI = "wifi"
KEY_SCREEN = "screen"

_SENTENCE_RESTARTED = i18n.msg(
    "diag_plain.sentence_restarted",
    "Your frame restarted unexpectedly in the last few days.")
_TIP_RESTARTED = i18n.msg(
    "diag_plain.tip_restarted", "It usually recovers on its own.")
_SENTENCE_POWER = i18n.msg(
    "diag_plain.sentence_power",
    "Your frame's power dipped and it restarted in the last few days.")
_TIP_POWER = i18n.msg(
    "diag_plain.tip_power",
    "Check that its battery is charged or its cable is firmly plugged in.")
_SENTENCE_WIFI = i18n.msg(
    "diag_plain.sentence_wifi",
    "Your frame had trouble joining your Wi-Fi network in the last few days.")
_TIP_WIFI = i18n.msg(
    "diag_plain.tip_wifi",
    "Check that your router is on and that the Wi-Fi password has not changed.")
_SENTENCE_SCREEN = i18n.msg(
    "diag_plain.sentence_screen",
    "Your frame's screen reported a problem while refreshing.")
_TIP_SCREEN = i18n.msg(
    "diag_plain.tip_screen", "It usually recovers on its own.")

# The wake step whose failure means the frame could not reach its network.
_WIFI_STEP = "wifi"


class PlainState(NamedTuple):
    """One plain state: its key and the two fixed messages to show."""

    key: str
    sentence: i18n.Message
    tip: i18n.Message


_RESTARTED = PlainState(KEY_RESTARTED, _SENTENCE_RESTARTED, _TIP_RESTARTED)
_POWER = PlainState(KEY_POWER, _SENTENCE_POWER, _TIP_POWER)
_WIFI = PlainState(KEY_WIFI, _SENTENCE_WIFI, _TIP_WIFI)
_SCREEN = PlainState(KEY_SCREEN, _SENTENCE_SCREEN, _TIP_SCREEN)


def _since(now_iso: str) -> str:
    """The oldest stored `ts` still inside the window, in the spelling
    `device_health.ts` and `device_events.ts` use; an unreadable clock
    falls back to the real one."""
    try:
        now = datetime.fromisoformat(now_iso)
    except (TypeError, ValueError):
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return history_db.utc_text(now - timedelta(days=PLAIN_WINDOW_DAYS))


def _positive(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _reset_reasons(
    row: Optional[dict[str, object]], events: list[dict[str, object]]
) -> list[object]:
    """The reset reasons of the newest report and of every crash event."""
    reasons: list[object] = [e["value"] for e in events
                             if e["kind"] == history_diag.EVENT_CRASH]
    if row is not None:
        reasons.append(row.get("diag_reset_reason"))
    return reasons


def _wifi_trouble(
    row: Optional[dict[str, object]], events: list[dict[str, object]]
) -> bool:
    if row is not None and diag_codes.is_association_failure(
            row.get("diag_wifi_reason")):
        return True
    return any(
        e["kind"] == history_diag.EVENT_FAILED_WAKE and e["code"] == _WIFI_STEP
        for e in events)


def _screen_trouble(row: Optional[dict[str, object]]) -> bool:
    return row is not None and (
        _positive(row.get("diag_panel_busy"))
        or _positive(row.get("diag_panel_driver")))


def _classify(
    row: Optional[dict[str, object]], events: list[dict[str, object]]
) -> Optional[PlainState]:
    reasons = _reset_reasons(row, events)
    if any(diag_codes.is_unexpected_reset(r) for r in reasons):
        return _RESTARTED
    if any(diag_codes.is_power_reset(r) for r in reasons):
        return _POWER
    if _wifi_trouble(row, events):
        return _WIFI
    if _screen_trouble(row):
        return _SCREEN
    return None


def plain_state(state_dir: str, now_iso: str) -> Optional[PlainState]:
    """The plain state of the frame whose state directory is `state_dir`,
    from reports no older than `PLAIN_WINDOW_DAYS` before `now_iso`, or None
    when there is nothing to say. Never raises: a history file that is
    missing, locked or damaged gives None."""
    since = _since(now_iso)
    try:
        with history_db.open_db(state_dir) as conn:
            row = history_diag.latest_diag_row(conn, since)
            events = history_diag.recent_events(conn, since, _EVENTS_READ)
    except (sqlite3.Error, OSError):
        return None
    return _classify(row, events)
