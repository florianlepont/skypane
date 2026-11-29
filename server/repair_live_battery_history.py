#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Find, and optionally remove, other frames' battery readings in the live
frame's history database.

Run as `python3 -I server/repair_live_battery_history.py --state-dir DIR
[--apply | --record-clean-since INSTANT]` from a release directory, by the
owner. An earlier release copied
every `/device/v1/display` request from Caddy's access log into the live
frame's `history.db`, whichever frame sent it, so the live `device_health`
table can hold readings that belong to another frame. Each such reading also
sits in that frame's own `devices/<id>/history.db`, with the same `ts` and
`battery_mv`.

Invariants:
- Dry run by default: without `--apply` every database is opened read-only
  and nothing is written.
- A live row is a candidate only if another frame's own history holds a row
  with the same `ts` and `battery_mv`. Nothing else is ever selected, and
  the other frames' databases are never written.
- `--apply` deletes the candidate rows from the live `device_health` table
  in one transaction. Take a backup first (see deploy/README.md).
- The report also names, per frame, the first and last `ts` of the matching
  live rows and, for every other frame, the first `ts` of its own history
  (`own_first=`). Live rows between another frame's own-history start and the
  clean instant may mix sources even when no row matches exactly.
- `--record-clean-since` stores the first instant from which the live
  history is clean (UTC, seconds, `...Z` or `...+00:00`) in the fleet.db meta
  table with one audit row, in one transaction. It adds no schema step and
  deletes nothing. It refuses a value that does not parse, lies in the
  future, or is not later than the latest matching live row, and it is
  mutually exclusive with `--apply`. Recording the same value again changes
  nothing.
- Output names frame ids, counts and timestamps only; never a MAC, secret or
  token.

Exit codes: 0 done or nothing to do (including a dry run), 2 refused
(the live history is missing or unreadable, or the instant is refused),
1 a database operation failed.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import NamedTuple

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import device_dirs, fleet_db  # noqa: E402

HISTORY_FILENAME = "history.db"
_BUSY_TIMEOUT_S = 5.0


def _open(path: str, writable: bool) -> sqlite3.Connection:
    if writable:
        return sqlite3.connect(path, timeout=_BUSY_TIMEOUT_S)
    return sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=_BUSY_TIMEOUT_S)


def _frame_histories(state_dir: str) -> list[tuple[str, str]]:
    """(frame id, history.db path) for every real frame directory that has a
    history database; a symlink or a name that is not a frame id is skipped."""
    devices = os.path.join(state_dir, device_dirs.DEVICES_DIRNAME)
    if not os.path.isdir(devices) or os.path.islink(devices):
        return []
    found = []
    for name in sorted(os.listdir(devices)):
        directory = os.path.join(devices, name)
        path = os.path.join(directory, HISTORY_FILENAME)
        if (device_dirs.is_valid_device_id(name) and not os.path.islink(directory)
                and os.path.isfile(path) and not os.path.islink(path)):
            found.append((name, path))
    return found


def _readings(path: str) -> set[tuple[str, int]]:
    with _open(path, False) as conn:
        rows = conn.execute(
            "SELECT ts, battery_mv FROM device_health WHERE battery_mv IS NOT NULL")
        return {(ts, mv) for ts, mv in rows}


def _instant(ts: str) -> datetime | None:
    """A stored `ts` as an aware UTC instant (a naive value is taken as UTC),
    or None when it does not parse."""
    try:
        parsed = datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _span(stamps: list[str]) -> tuple[str | None, str | None]:
    """The earliest and latest of `stamps` by parsed instant, not by text;
    a stamp that does not parse is ignored."""
    parsed = [(moment, ts) for ts in stamps if (moment := _instant(ts)) is not None]
    if not parsed:
        return None, None
    return min(parsed)[1], max(parsed)[1]


class FrameMatch(NamedTuple):
    """Live rows matching one other frame: their ids and the span of their `ts`."""

    ids: list[int]
    stamps: list[str]

    @property
    def first(self) -> str | None:
        return _span(self.stamps)[0]

    @property
    def last(self) -> str | None:
        return _span(self.stamps)[1]


def find_foreign_rows(state_dir: str) -> dict[str, FrameMatch]:
    """Live `device_health` rows matching a reading of another frame's own
    history, keyed by that frame's id. A row matching several frames is listed
    under the first by id."""
    live_path = os.path.join(state_dir, HISTORY_FILENAME)
    with _open(live_path, False) as live:
        live_rows = live.execute(
            "SELECT id, ts, battery_mv FROM device_health WHERE battery_mv IS NOT NULL"
        ).fetchall()
    by_reading = {(ts, mv): row_id for row_id, ts, mv in live_rows}
    found: dict[str, FrameMatch] = {}
    claimed: set[int] = set()
    for frame_id, path in _frame_histories(state_dir):
        for reading in sorted(_readings(path) & by_reading.keys()):
            row_id = by_reading[reading]
            if row_id not in claimed:
                claimed.add(row_id)
                match = found.setdefault(frame_id, FrameMatch([], []))
                match.ids.append(row_id)
                match.stamps.append(reading[0])
    return found


def own_history_start(path: str) -> str | None:
    """The earliest `ts` of a frame's own `device_health`, by parsed instant."""
    with _open(path, False) as conn:
        stamps = [ts for (ts,) in conn.execute("SELECT ts FROM device_health")]
    return _span(stamps)[0]


def _delete(state_dir: str, row_ids: list[int]) -> int:
    conn = _open(os.path.join(state_dir, HISTORY_FILENAME), True)
    try:
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        deleted = 0
        for row_id in row_ids:
            deleted += conn.execute(
                "DELETE FROM device_health WHERE id = ?", (row_id,)).rowcount
        conn.execute("COMMIT")
        return deleted
    finally:
        conn.close()


def _report(state_dir: str, found: dict[str, FrameMatch]) -> list[str]:
    """The report lines: matches per frame, the overall span, and where each
    other frame's own history starts."""
    total = sum(len(match.ids) for match in found.values())
    lines = ["live device_health rows matching another frame's own history: %d" % total]
    for frame_id, match in sorted(found.items()):
        lines.append("  %s: %d rows first=%s last=%s"
                     % (frame_id, len(match.ids), match.first, match.last))
    first, last = _span([ts for match in found.values() for ts in match.stamps])
    lines.append("matching live rows span %s .. %s" % (first, last) if first
                 else "no matching live rows")
    frames = _frame_histories(state_dir)
    if frames:
        lines.append("other frames' own history starts "
                     "(live rows from then to the cut-off may mix sources):")
        lines += ["  %s: own_first=%s" % (frame_id, own_history_start(path) or "none")
                  for frame_id, path in frames]
    return lines


def _refuse(reason: str) -> tuple[int, list[str]]:
    return 2, ["refused: " + reason]


def _record(
    state_dir: str, text: str, now: datetime | None, latest: str | None
) -> tuple[int, list[str]]:
    """Validate and store the clean cut-off instant; one audit row per change."""
    moment = fleet_db.parse_clean_since(text)
    if moment is None:
        return _refuse("the instant must look like 2026-01-31T12:00:00Z (UTC, seconds)")
    if moment > (now or datetime.now(timezone.utc)):
        return _refuse("the instant is in the future")
    latest_moment = None if latest is None else _instant(latest)
    if latest_moment is not None and moment <= latest_moment:
        return _refuse("the instant is not later than the latest matching live row (%s)"
                       % latest)
    try:
        conn = fleet_db.connect(state_dir, create=False)
    except fleet_db.FleetDbAbsent:
        return _refuse("no fleet.db in %s" % state_dir)
    except fleet_db.FleetDbError as exc:
        return _refuse("fleet.db cannot be opened (%s)" % type(exc).__name__)
    try:
        return _store(conn, moment)
    except sqlite3.Error as exc:
        return 1, ["failed: nothing recorded (%s)" % type(exc).__name__]
    finally:
        conn.close()


def _store(conn: sqlite3.Connection, moment: datetime) -> tuple[int, list[str]]:
    live = conn.execute(
        "SELECT id FROM devices WHERE state_path = ? ORDER BY id LIMIT 1",
        (device_dirs.LIVE_STATE_PATH,)).fetchone()
    if live is None:
        return _refuse("the fleet has no live frame")
    value = fleet_db.format_clean_since(moment)
    with fleet_db.transaction(conn):
        previous = fleet_db.meta_get(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE)
        if previous == value:
            return 0, ["clean cut-off instant unchanged: %s" % value]
        fleet_db.meta_set(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, value)
        fleet_db.audit_append(
            conn, fleet_db.AuditActor(None, "cli", None),
            fleet_db.ACTION_BATTERY_CLEAN_SINCE, "device", str(live["id"]), "ok",
            {"clean_since": value, "previous": previous})
    return 0, ["recorded clean cut-off instant %s for the live frame" % value]


def run(
    state_dir: str,
    apply: bool,
    record_clean_since: str | None = None,
    now: datetime | None = None,
) -> tuple[int, list[str]]:
    if not os.path.isfile(os.path.join(state_dir, HISTORY_FILENAME)):
        return 2, ["refused: no live history.db in %s" % state_dir]
    try:
        found = find_foreign_rows(state_dir)
        lines = _report(state_dir, found)
    except sqlite3.Error as exc:
        return 2, ["refused: a history database is unreadable (%s)" % type(exc).__name__]
    if record_clean_since is not None:
        code, result = _record(
            state_dir, record_clean_since, now,
            _span([ts for match in found.values() for ts in match.stamps])[1])
        return code, (lines + result) if code == 0 else result
    if not found:
        return 0, lines + ["nothing to do"]
    if not apply:
        return 0, lines + ["dry run: nothing removed (rerun with --apply after a backup)"]
    try:
        deleted = _delete(state_dir, [i for match in found.values() for i in match.ids])
    except sqlite3.Error as exc:
        return 1, lines + ["failed: nothing removed (%s)" % type(exc).__name__]
    return 0, lines + ["removed %d rows from the live device_health table" % deleted]


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Report, and with --apply remove, live device_health rows that "
                    "are another frame's readings (dry run unless --apply).")
    ap.add_argument("--state-dir", required=True)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true",
                      help="delete the matching live rows; without it nothing changes")
    mode.add_argument("--record-clean-since", metavar="INSTANT",
                      help="record the first clean instant of the live history "
                           "(UTC, e.g. 2026-01-31T12:00:00Z) in fleet.db")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    code, lines = run(args.state_dir, args.apply, args.record_clean_since)
    for line in lines:
        print(line, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
