# SPDX-License-Identifier: AGPL-3.0-only
"""Seed a frame's history.db with check-ins, cadence changes and events.

Period-count tests use these helpers instead of writing SQL by hand: every
check-in goes through `history_db.record_device_health`, every cadence
change through `history_db.record_wake_epoch`, so a seeded row is what the
device server and the poll loop store. Every value here is a made-up test
value.
"""
from datetime import datetime, timedelta

from server import history_db


def _ts(moment: datetime) -> str:
    return history_db.utc_text(moment)


def seed_rows(state_dir, rows):
    """Store one check-in per dict in `rows`: `ts` (a datetime) plus any of
    `record_device_health`'s keyword arguments. `battery_mv` defaults to
    3800 and `diag_header` and `wake_stats` to None."""
    conn = history_db.connect(str(state_dir))
    try:
        with history_db.write_batch(conn):
            for row in rows:
                fields = dict(row)
                moment = fields.pop("ts")
                fields.setdefault("battery_mv", 3800)
                history_db.record_device_health(conn, _ts(moment), **fields)
    finally:
        conn.close()


def _every(start, end, step_s):
    moment = start
    while moment < end:
        yield moment
        moment += timedelta(seconds=step_s)


def seed_checkins(state_dir, start, end, interval_s, battery_mv=3800,
                  diag_header=None, wake_stats=None):
    """One check-in every `interval_s` seconds from `start` (included) to
    `end` (excluded)."""
    seed_rows(state_dir, [
        {"ts": moment, "battery_mv": battery_mv, "diag_header": diag_header,
         "wake_stats": wake_stats}
        for moment in _every(start, end, interval_s)])


def seed_burst(state_dir, at, seconds, every_s, battery_mv=3801):
    """The fast check-ins after a change: one every `every_s` seconds for
    `seconds` seconds from `at`. `battery_mv` keeps them apart from cadence
    rows at the same second."""
    seed_rows(state_dir, [
        {"ts": moment, "battery_mv": battery_mv}
        for moment in _every(at, at + timedelta(seconds=seconds), every_s)])


def seed_epoch(state_dir, ts, interval_s):
    """The cadence becomes `interval_s` (None: undetermined) at `ts`."""
    conn = history_db.connect(str(state_dir))
    try:
        history_db.record_wake_epoch(conn, _ts(ts), interval_s)
    finally:
        conn.close()


def seed_event(state_dir, ts, kind, code, value=0, extra=0):
    """One `device_events` row of `kind` at `ts`, as the stores write it
    (`day` is the UTC date of `ts`)."""
    conn = history_db.connect(str(state_dir))
    try:
        stamp = _ts(ts)
        conn.execute(
            "INSERT OR IGNORE INTO device_events "
            "(ts, day, kind, code, value, extra) VALUES (?, ?, ?, ?, ?, ?)",
            (stamp, stamp[:10], kind, code, value, extra))
        conn.commit()
    finally:
        conn.close()
