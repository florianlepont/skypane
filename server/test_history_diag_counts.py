# SPDX-License-Identifier: AGPL-3.0-only
"""Counting reader over `device_events` and the update-result events."""
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import history_db, history_diag  # noqa: E402

CRASH = "v=1;cs=wifi;rr=4;rc=2"


@pytest.fixture
def conn(tmp_path):
    connection = history_db.connect(str(tmp_path))
    yield connection
    connection.close()


def kinds(conn):
    return [
        tuple(row) for row in conn.execute(
            "SELECT kind, code, value, extra FROM device_events ORDER BY id")]


def test_count_events_counts_one_kind_inside_a_half_open_range(conn):
    for ts, rc in (("2026-12-01T10:00:00+00:00", 1),
                   ("2026-12-02T10:00:00+00:00", 2),
                   ("2026-12-03T10:00:00+00:00", 3)):
        history_db.record_device_health(
            conn, ts, battery_mv=3900 + rc, diag_header="v=1;cs=wifi;rr=4;rc=%d" % rc)
    history_db.record_device_health(
        conn, "2026-12-02T11:00:00+00:00", battery_mv=3800,
        diag_header="v=1;fw=http:1")
    count = history_diag.count_events
    assert count(conn, history_diag.EVENT_CRASH,
                 "2026-12-01T10:00:00+00:00", "2026-12-03T10:00:00+00:00") == 2
    assert count(conn, history_diag.EVENT_CRASH,
                 "2026-12-01T10:00:01+00:00", "2026-12-04T00:00:00+00:00") == 2
    assert count(conn, history_diag.EVENT_FAILED_WAKE,
                 "2026-12-01T00:00:00+00:00", "2026-12-04T00:00:00+00:00") == 1


def test_count_events_on_a_file_without_the_table_is_zero(tmp_path):
    bare = sqlite3.connect(str(tmp_path / "bare.db"))
    try:
        assert history_diag.count_events(
            bare, history_diag.EVENT_CRASH, "2026-01-01", "2027-01-01") == 0
        assert history_diag.events_in(
            bare, (history_diag.EVENT_CRASH,), "2026-01-01", "2027-01-01") == []
    finally:
        bare.close()


def test_events_in_returns_the_named_kinds_oldest_first(conn):
    history_db.record_device_health(
        conn, "2026-12-02T10:00:00+00:00", battery_mv=3900, diag_header=CRASH)
    history_db.record_device_health(
        conn, "2026-12-01T10:00:00+00:00", battery_mv=3901,
        diag_header="v=1;fw=http:1")
    history_diag.store_update_event(
        conn, "2026-12-03T10:00:00+00:00", "installed", "1.2.9")
    rows = history_diag.events_in(
        conn, (history_diag.EVENT_CRASH, history_diag.EVENT_UPDATE_OK),
        "2026-12-01T00:00:00+00:00", "2026-12-04T00:00:00+00:00")
    assert rows == [
        ("2026-12-02T10:00:00+00:00", "crash", "wifi", 4, 2),
        ("2026-12-03T10:00:00+00:00", "update_ok", "1.2.9", 0, 0),
    ]
    assert history_diag.events_in(
        conn, (), "2026-12-01T00:00:00+00:00", "2026-12-04T00:00:00+00:00") == []


def test_an_installed_result_is_one_update_ok_event(conn):
    history_diag.store_update_event(
        conn, "2026-12-03T10:00:00+00:00", "installed", "1.2.9")
    assert kinds(conn) == [("update_ok", "1.2.9", 0, 0)]


@pytest.mark.parametrize("token", ["rollback", "fail-hash", "fail-download"])
def test_a_counted_failure_is_one_update_failed_event(conn, token):
    history_diag.store_update_event(
        conn, "2026-12-03T10:00:00+00:00", token, "1.2.9")
    assert kinds(conn) == [("update_failed", "1.2.9", 0, 0)]


@pytest.mark.parametrize("token", ["trial", "deferred-battery", "nonsense"])
def test_a_trial_or_deferral_stores_nothing(conn, token):
    history_diag.store_update_event(
        conn, "2026-12-03T10:00:00+00:00", token, "1.2.9")
    assert kinds(conn) == []


def test_the_same_result_resent_the_same_day_adds_no_row(conn):
    for ts in ("2026-12-03T10:00:00+00:00", "2026-12-03T10:05:00+00:00",
               "2026-12-03T23:59:59+00:00"):
        history_diag.store_update_event(conn, ts, "installed", "1.2.9")
    assert len(kinds(conn)) == 1
    history_diag.store_update_event(
        conn, "2026-12-04T00:00:01+00:00", "installed", "1.2.9")
    history_diag.store_update_event(
        conn, "2026-12-04T00:00:02+00:00", "installed", "1.3.0")
    history_diag.store_update_event(
        conn, "2026-12-04T00:00:03+00:00", "fail-hash", "1.3.0")
    assert len(kinds(conn)) == 4


def test_recent_events_lists_only_crashes_and_failed_wakes(conn):
    history_db.record_device_health(
        conn, "2026-12-01T10:00:00+00:00", battery_mv=3900,
        diag_header="v=1;fw=wifi:1")
    for day in range(2, 30):
        history_diag.store_update_event(
            conn, "2026-12-%02dT10:00:00+00:00" % day, "installed", "1.2.%d" % day)
    events = history_diag.recent_events(conn, "2026-12-01T00:00:00+00:00", limit=5)
    assert [(e["kind"], e["code"]) for e in events] == [("failed_wake", "wifi")]
