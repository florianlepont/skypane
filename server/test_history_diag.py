# SPDX-License-Identifier: AGPL-3.0-only
"""Event storage and readers of the X-Diag diagnostics in history.db."""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import history_db, history_diag  # noqa: E402

DAY_ONE = "2026-12-01T10:00:00+00:00"
DAY_TWO = "2026-12-02T10:00:00+00:00"
LONG_AGO = "2000-01-01T00:00:00+00:00"

CRASH = "v=1;cs=wifi;rr=4;rc=2"
RING = "v=1;fw=wifi:3,wifi:4,http:1"
FULL = "v=1;cs=blit;rr=3;rc=9;fw=wifi:1,http:2,json:3,blit:4"


@pytest.fixture
def conn(tmp_path):
    connection = history_db.connect(str(tmp_path))
    yield connection
    connection.close()


def events(conn):
    return [
        dict(row) for row in conn.execute(
            "SELECT kind, code, value, extra FROM device_events "
            "ORDER BY id")]


def wake(conn, ts, header, battery=3900):
    history_db.record_device_health(
        conn, ts, battery_mv=battery, diag_header=header)


def test_crash_event_is_stored_once_per_day(conn):
    wake(conn, DAY_ONE, CRASH)
    assert events(conn) == [
        {"kind": "crash", "code": "wifi", "value": 4, "extra": 2}]
    wake(conn, "2026-12-01T10:00:30+00:00", CRASH, battery=3901)
    assert len(events(conn)) == 1
    wake(conn, DAY_TWO, CRASH, battery=3902)
    assert len(events(conn)) == 2


def test_no_crash_event_for_the_none_stage_or_an_absent_stage(conn):
    wake(conn, DAY_ONE, "v=1;cs=none;rr=8;rc=0")
    wake(conn, "2026-12-01T10:00:30+00:00", "v=1;rr=4", battery=3901)
    assert events(conn) == []


def test_a_crash_without_numbers_stores_zero_for_them(conn):
    wake(conn, DAY_ONE, "v=1;cs=boot")
    assert events(conn) == [
        {"kind": "crash", "code": "boot", "value": 0, "extra": 0}]


def test_ring_entries_become_failed_wake_events(conn):
    wake(conn, DAY_ONE, RING)
    assert events(conn) == [
        {"kind": "failed_wake", "code": "wifi", "value": 3, "extra": 0},
        {"kind": "failed_wake", "code": "wifi", "value": 4, "extra": 0},
        {"kind": "failed_wake", "code": "http", "value": 1, "extra": 0},
    ]


def test_a_report_without_a_ring_stores_no_failed_wake(conn):
    wake(conn, DAY_ONE, "v=1;wr=3;ch=6")
    assert events(conn) == []


def test_one_request_stores_at_most_five_events(conn):
    wake(conn, DAY_ONE, FULL)
    assert len(events(conn)) == 5


def test_same_report_repeated_stores_each_event_once(conn):
    for second in range(100):
        wake(conn, "2026-12-01T10:%02d:%02d+00:00" % (second // 60, second % 60),
             FULL, battery=3000 + second)
    assert len(events(conn)) == 5
    wake(conn, DAY_TWO, FULL, battery=3500)
    assert len(events(conn)) == 10


def test_ignored_row_still_stores_events(conn):
    wake(conn, DAY_ONE, None)
    wake(conn, DAY_ONE, CRASH)
    rows = conn.execute("SELECT COUNT(*) FROM device_health").fetchone()[0]
    assert rows == 1
    assert [e["kind"] for e in events(conn)] == ["crash"]


def test_an_invalid_header_stores_no_event(conn):
    wake(conn, DAY_ONE, "v=1;cs=wifi;rr=4;rc=2;ssid=home")
    assert events(conn) == []
    assert history_diag.dropped_count(conn) == (1, DAY_ONE)


def test_row_columns_events_and_counter_commit_together(tmp_path):
    first = history_db.connect(str(tmp_path))
    second = history_db.connect(str(tmp_path))
    try:
        with pytest.raises(RuntimeError):
            with history_db.write_batch(first):
                wake(first, DAY_ONE, FULL)
                wake(first, "2026-12-01T10:00:05+00:00", "v=1;zz=1",
                     battery=3901)
                raise RuntimeError("abort the batch")
        assert second.execute(
            "SELECT COUNT(*) FROM device_health").fetchone()[0] == 0
        assert events(second) == []
        assert history_diag.dropped_count(second) == (0, None)
        wake(first, DAY_ONE, FULL)
        assert len(events(second)) == 5
        assert second.execute(
            "SELECT diag_reset_reason FROM device_health").fetchone()[0] == 3
    finally:
        first.close()
        second.close()


def test_readers_apply_the_horizon_and_order(conn):
    wake(conn, "2026-09-01T10:00:00+00:00", "v=1;cs=http;rr=4;rc=1;wr=9",
         battery=3800)
    wake(conn, DAY_ONE, "v=1;fw=wifi:2;wr=15", battery=3801)
    wake(conn, DAY_TWO, "v=1;cs=blit;rr=3;rc=2;wr=2", battery=3802)
    wake(conn, "2026-12-02T11:00:00+00:00", "v=1;hi=5", battery=3803)
    wake(conn, "2026-12-02T12:00:00+00:00", None, battery=3804)

    since = "2026-11-01T00:00:00+00:00"
    listed = history_diag.recent_events(conn, since)
    assert [(e["ts"], e["kind"], e["code"]) for e in listed] == [
        (DAY_TWO, "crash", "blit"),
        (DAY_ONE, "failed_wake", "wifi"),
    ]
    assert listed[0]["value"] == 3 and listed[0]["extra"] == 2
    assert len(history_diag.recent_events(conn, LONG_AGO)) == 3
    assert len(history_diag.recent_events(conn, LONG_AGO, limit=2)) == 2
    assert history_diag.recent_events(conn, "2027-01-01T00:00:00+00:00") == []

    assert history_diag.report_count(conn, since) == 3
    assert history_diag.report_count(conn, LONG_AGO) == 4
    latest = history_diag.latest_diag_row(conn, since)
    assert latest is not None and latest["ts"] == "2026-12-02T11:00:00+00:00"
    assert latest["diag_heap_min"] == 5
    assert history_diag.latest_diag_row(conn, "2027-01-01T00:00:00+00:00") is None


def test_events_of_one_instant_come_newest_row_first(conn):
    wake(conn, DAY_ONE, RING)
    listed = history_diag.recent_events(conn, LONG_AGO)
    assert [(e["code"], e["value"]) for e in listed] == [
        ("http", 1), ("wifi", 4), ("wifi", 3)]


def test_readers_are_empty_on_a_file_that_is_not_migrated(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.execute(
        "CREATE TABLE device_health (id INTEGER PRIMARY KEY, ts TEXT, "
        "battery_mv INTEGER)")
    old.execute("INSERT INTO device_health (ts, battery_mv) VALUES (?, 3900)",
                (DAY_ONE,))
    old.commit()
    try:
        assert history_diag.recent_events(old, LONG_AGO) == []
        assert history_diag.report_count(old, LONG_AGO) == 0
        assert history_diag.latest_diag_row(old, LONG_AGO) is None
    finally:
        old.close()
