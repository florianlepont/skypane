# SPDX-License-Identifier: AGPL-3.0-only
"""The one-time carry-over of older frame data into the metrics store: every
frame once, nothing counted twice, a frame that cannot be read left for the
next run.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.history_db as history_db  # noqa: E402
import server.metrics_backfill as metrics_backfill  # noqa: E402
import server.metrics_store as metrics_store  # noqa: E402

FRAME_A = "d_0000000a"
FRAME_B = "d_0000000b"
# Older than the store's first write but well inside its retention window, whatever today is.
_OLD_AT = (datetime.now(timezone.utc) - timedelta(days=5)).replace(
    minute=15, second=0, microsecond=0)
OLD = _OLD_AT.isoformat()
OLD_HOUR = _OLD_AT.replace(minute=0).isoformat()
# A poll cycle after the old rows, also inside the window.
RECENT = (_OLD_AT + timedelta(days=2)).isoformat()
LATER = (_OLD_AT + timedelta(days=3)).isoformat()


def _frame(root, frame_id, lookups=(), events=(), registry=None):
    state_dir = os.path.join(root, "devices", frame_id)
    os.makedirs(state_dir)
    with history_db.open_db(state_dir) as conn:
        # The table a frame database made before the metrics store still has.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS route_lookups (id INTEGER PRIMARY KEY, "
            "ts TEXT NOT NULL, directory TEXT NOT NULL, outcome TEXT NOT NULL)")
        with history_db.write_batch(conn):
            for ts, directory, outcome in lookups:
                conn.execute(
                    "INSERT INTO route_lookups (ts, directory, outcome) VALUES (?, ?, ?)",
                    (ts, directory, outcome))
            for ts, source, directory, corroborated in events:
                history_db.record_runway_event(
                    conn, ts=ts, hex="aaaaaa", callsign="X", aircraft_type="A320",
                    confirmed_state="arriving", corroborated=corroborated,
                    route_source=source, airline=None, origin=None, destination=None,
                    tracked_runway="3", gallery_name="", route_directory=directory)
    if registry is not None:
        with open(os.path.join(state_dir, "poll_state.json"), "w") as fh:
            json.dump({"unresolved_prefixes": registry}, fh)
    return state_dir


def _rows(root, sql):
    conn = sqlite3.connect(metrics_store.metrics_db_path(root))
    try:
        return [tuple(r) for r in conn.execute(sql)]
    finally:
        conn.close()


def test_older_rows_of_every_frame_are_carried_over_once(tmp_path):
    root = str(tmp_path)
    _frame(root, FRAME_A, [(OLD, "vrs", "found"), (OLD, "adsbdb", "failed")],
           [(OLD, "fresh_hit", "vrs", True)],
           {"ZZZ": {"count": 3, "first_seen": OLD, "last_seen": OLD, "example_callsign": "ZZZ1"}})
    _frame(root, FRAME_B, [(OLD, "vrs", "found")], [(OLD, "miss", None, False)],
           {"ZZZ": {"count": 2, "first_seen": "2026-11-01T00:00:00+00:00", "last_seen": OLD,
                    "example_callsign": "ZZZ2"}})
    metrics_backfill.backfill_missing(root)
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT hour, directory, outcome, n FROM route_requests ORDER BY 2,3") == [
        (OLD_HOUR, "adsbdb", "failed", 1), (OLD_HOUR, "vrs", "found", 2)]
    assert _rows(root, "SELECT route_source, route_directory, corroborated, n FROM identifications ORDER BY 1") == [
        ("fresh_hit", "vrs", "True", 1), ("miss", "", "False", 1)]
    assert _rows(root, "SELECT directory, last_outcome FROM directory_state ORDER BY 1") == [
        ("adsbdb", "failed"), ("vrs", "found")]
    assert _rows(root, "SELECT prefix, count, first_seen, last_seen FROM unresolved_prefixes") == [
        ("ZZZ", 5, "2026-11-01T00:00:00+00:00", OLD)]


def test_rows_the_poll_already_counted_are_not_carried_over(tmp_path):
    root = str(tmp_path)
    _frame(root, FRAME_A, [(OLD, "vrs", "found"), ("2999-01-01T00:00:00+00:00", "vrs", "found")])
    metrics_store.record_cycle(root, RECENT, [("vrs", "found")])
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT SUM(n) FROM route_requests") == [(2,)]


def test_a_prefix_seen_after_the_first_poll_write_counts_as_one_sighting(tmp_path):
    root = str(tmp_path)
    metrics_store.record_cycle(root, RECENT, [("vrs", "found")])
    _frame(root, FRAME_A, registry={"ZZZ": {
        "count": 40, "first_seen": OLD, "last_seen": LATER,
        "example_callsign": "ZZZ1"}})
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT count FROM unresolved_prefixes") == [(1,)]


def test_a_frame_added_later_is_carried_over_on_a_later_run(tmp_path):
    root = str(tmp_path)
    _frame(root, FRAME_A, [(OLD, "vrs", "found")])
    metrics_backfill.backfill_missing(root)
    _frame(root, FRAME_B, [(OLD, "vrs", "found")])
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT SUM(n) FROM route_requests") == [(2,)]


def test_an_unreadable_frame_is_logged_and_retried_while_the_others_are_done(tmp_path, capsys):
    root = str(tmp_path)
    _frame(root, FRAME_A, [(OLD, "vrs", "found")])
    broken = os.path.join(root, "devices", FRAME_B)
    os.makedirs(broken)
    with open(history_db.history_db_path(broken), "wb") as fh:
        fh.write(b"not a database" * 100)
    metrics_backfill.backfill_missing(root)
    assert capsys.readouterr().out.count("back-fill skipped a frame") == 1
    assert _rows(root, "SELECT SUM(n) FROM route_requests") == [(1,)]
    assert len(_rows(root, "SELECT key FROM meta WHERE key LIKE 'backfilled:%'")) == 1


def test_no_frame_creates_no_file_and_a_store_fault_is_not_raised(tmp_path, capsys):
    root = str(tmp_path)
    metrics_backfill.backfill_missing(root)
    assert not os.path.exists(metrics_store.metrics_db_path(root))
    _frame(root, FRAME_A, [(OLD, "vrs", "found")])
    with open(metrics_store.metrics_db_path(root), "wb") as fh:
        fh.write(b"garbage" * 100)
    metrics_backfill.backfill_missing(root)
    assert "metrics back-fill failed" in capsys.readouterr().out


def test_a_frame_database_without_the_request_table_still_gives_its_flights(tmp_path):
    root = str(tmp_path)
    _frame(root, "d_0000000a", events=[(OLD, "fresh_hit", "vrs", True)])
    with history_db.open_db(os.path.join(root, "devices", "d_0000000a")) as conn:
        conn.execute("DROP TABLE route_lookups")
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT SUM(n) FROM identifications") == [(1,)]
    assert _rows(root, "SELECT COUNT(*) FROM route_requests") == [(0,)]


def test_history_left_at_the_state_root_is_not_a_frame(tmp_path):
    """Only `devices/<id>/` directories are frames: a history database at the root is not
    carried over."""
    root = str(tmp_path)
    with history_db.open_db(root) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS route_lookups (id INTEGER PRIMARY KEY, "
            "ts TEXT NOT NULL, directory TEXT NOT NULL, outcome TEXT NOT NULL)")
        conn.execute(
            "INSERT INTO route_lookups (ts, directory, outcome) VALUES (?, ?, ?)",
            (OLD, "vrs", "found"))
    _frame(root, FRAME_A, [(OLD, "vrs", "found")])
    metrics_backfill.backfill_missing(root)
    assert _rows(root, "SELECT SUM(n) FROM route_requests") == [(1,)]
