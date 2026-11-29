#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Find, and optionally remove, other frames' battery readings in the live
frame's history database.

Run as `python3 -m server.repair_live_battery_history --state-dir DIR
[--apply]` from a release directory, by the owner. An earlier release copied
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
- Output names frame ids and counts only; never a MAC, secret or token.

Exit codes: 0 done or nothing to do (including a dry run), 2 refused
(the live history is missing or unreadable), 1 a database operation failed.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))  # server/
_REPO_ROOT = os.path.dirname(_HERE)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import device_dirs  # noqa: E402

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


def find_foreign_rows(state_dir: str) -> dict[str, list[int]]:
    """Live `device_health` row ids matching a reading of another frame's own
    history, keyed by that frame's id. A row matching several frames is listed
    under the first by id."""
    live_path = os.path.join(state_dir, HISTORY_FILENAME)
    with _open(live_path, False) as live:
        live_rows = live.execute(
            "SELECT id, ts, battery_mv FROM device_health WHERE battery_mv IS NOT NULL"
        ).fetchall()
    by_reading = {(ts, mv): row_id for row_id, ts, mv in live_rows}
    found: dict[str, list[int]] = {}
    claimed: set[int] = set()
    for frame_id, path in _frame_histories(state_dir):
        for reading in sorted(_readings(path) & by_reading.keys()):
            row_id = by_reading[reading]
            if row_id not in claimed:
                claimed.add(row_id)
                found.setdefault(frame_id, []).append(row_id)
    return found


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


def run(state_dir: str, apply: bool) -> tuple[int, list[str]]:
    if not os.path.isfile(os.path.join(state_dir, HISTORY_FILENAME)):
        return 2, ["refused: no live history.db in %s" % state_dir]
    try:
        found = find_foreign_rows(state_dir)
    except sqlite3.Error as exc:
        return 2, ["refused: a history database is unreadable (%s)" % type(exc).__name__]
    total = sum(len(ids) for ids in found.values())
    lines = ["live device_health rows matching another frame's own history: %d" % total]
    lines += ["  %s: %d rows" % (frame_id, len(ids)) for frame_id, ids in sorted(found.items())]
    if total == 0:
        return 0, lines + ["nothing to do"]
    if not apply:
        return 0, lines + ["dry run: nothing removed (rerun with --apply after a backup)"]
    try:
        deleted = _delete(state_dir, [i for ids in found.values() for i in ids])
    except sqlite3.Error as exc:
        return 1, lines + ["failed: nothing removed (%s)" % type(exc).__name__]
    return 0, lines + ["removed %d rows from the live device_health table" % deleted]


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Report, and with --apply remove, live device_health rows that "
                    "are another frame's readings (dry run unless --apply).")
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--apply", action="store_true",
                    help="delete the matching live rows; without it nothing changes")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    code, lines = run(args.state_dir, args.apply)
    for line in lines:
        print(line, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
