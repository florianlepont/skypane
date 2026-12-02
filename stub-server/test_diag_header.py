#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The X-Diag request header on the byos request path.

A non-live (fleet) device's poll stores the diagnostic columns in that
device's own history database, on the same row as its wake statistics. The
header is parsed independently of X-Wake-Stats, never changes the response
and its value never reaches the server's stdout.
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from skypane_frame_server import FrameServer  # noqa: E402
from skypane_two_device_fleet import device_headers, seed_two_device_fleet  # noqa: E402

from server import diag_report, history_db, history_diag  # noqa: E402

WAKE_STATS = "v=1;seq=830;bt=400;wf=1500;att=2;p_seq=829;p_aw=41000;p_rd=1;p_out=ok"
VALID = "v=1;cs=none;rr=8;rc=0;hi=61440;hp=7340032;wr=0;ch=6;pb=0;pd=0"
VALID_COLUMNS = {
    "diag_crash_stage": "none",
    "diag_reset_reason": 8,
    "diag_reset_count": 0,
    "diag_heap_min": 61440,
    "diag_psram_min": 7340032,
    "diag_wifi_reason": 0,
    "diag_wifi_channel": 6,
    "diag_panel_busy": 0,
    "diag_panel_driver": 0,
}
SIM_ENV = {"SKYPANE_SIM_HARDWARE": "1"}


@pytest.fixture
def served(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYPANE_SIM_HARDWARE", "1")
    fleet = seed_two_device_fleet(str(tmp_path), with_landscape=True)
    server = FrameServer(fleet.live.state_dir, env_overrides=SIM_ENV)
    server.start()
    yield fleet, server
    server.stop()


_battery = iter(range(3600, 4200))


def poll(server, device, extra=None, battery=None):
    headers = dict(device_headers(device))
    headers.pop("Authorization")
    # History rows are unique per (timestamp, battery); vary the reading so
    # polls within one second each store a row.
    headers["X-Battery-Mv"] = str(battery if battery is not None else next(_battery))
    headers.update(extra or {})
    status, doc = server.display(device.token, headers)
    assert status == 200, doc
    return doc


def rows(directory):
    with history_db.open_db(directory) as conn:
        return [dict(r) for r in history_db.recent_device_health(conn)]


def shape(doc):
    return (sorted(doc), doc["image_hash"], doc["sleep_s"])


def test_the_grammar_columns_are_the_ones_this_test_expects():
    assert set(VALID_COLUMNS) == set(diag_report.DIAG_COLUMNS)


def test_valid_header_is_stored_beside_the_wake_statistics(served):
    fleet, server = served
    plain = poll(server, fleet.dev_a)
    doc = poll(server, fleet.dev_a, {"X-Wake-Stats": WAKE_STATS, "X-Diag": VALID})
    assert shape(doc) == shape(plain)
    stored = rows(fleet.dev_a.state_dir)
    assert len(stored) == 2
    newest = next(r for r in stored if r["wake_seq"] == 830)
    for column, expected in VALID_COLUMNS.items():
        assert newest[column] == expected, column
    assert newest["wake_seq"] == 830
    assert newest["prev_outcome"] == "ok"
    untouched = next(r for r in stored if r["wake_seq"] is None)
    assert all(untouched[column] is None for column in VALID_COLUMNS)


def test_header_value_never_reaches_stdout(served):
    fleet, server = served
    poll(server, fleet.dev_a, {"X-Diag": VALID})
    poll(server, fleet.live, {"X-Diag": VALID})
    out = server.stdout_text()
    assert VALID not in out
    assert "hi=61440" not in out


def dropped(directory):
    with history_db.open_db(directory) as conn:
        return history_diag.dropped_count(conn)


def diag_columns_of(row):
    return {column: row[column] for column in diag_report.DIAG_COLUMNS}


INVALID = {
    "oversize": "v=1;" + "wr=1;" * 60 + "ch=2",
    "unknown_key": "v=1;ssid=home",
    "bad_value": "v=1;ch=15",
    "version_two": "v=2;wr=1",
    "garbage": "not a header",
    "quote": "v=1;wr=1'; DROP TABLE device_health;--",
}


@pytest.mark.parametrize("value", list(INVALID.values()), ids=list(INVALID))
def test_invalid_header_is_dropped_counted_once_and_wake_stats_are_kept(served, value):
    fleet, server = served
    before = dropped(fleet.dev_a.state_dir)
    assert before == (0, None)
    plain = poll(server, fleet.dev_a)
    doc = poll(server, fleet.dev_a, {"X-Wake-Stats": WAKE_STATS, "X-Diag": value})
    assert shape(doc) == shape(plain)
    stored = rows(fleet.dev_a.state_dir)
    row = next(r for r in stored if r["wake_seq"] == 830)
    assert row["prev_outcome"] == "ok"
    assert all(v is None for v in diag_columns_of(row).values())
    count, last_ts = dropped(fleet.dev_a.state_dir)
    assert count == 1
    assert last_ts == row["ts"]


def test_absent_and_valid_headers_leave_the_counter_unchanged(served):
    fleet, server = served
    poll(server, fleet.dev_a)
    poll(server, fleet.dev_a, {"X-Diag": VALID})
    assert dropped(fleet.dev_a.state_dir) == (0, None)
    poll(server, fleet.dev_a, {"X-Diag": INVALID["unknown_key"]})
    poll(server, fleet.dev_a, {"X-Diag": INVALID["unknown_key"]})
    assert dropped(fleet.dev_a.state_dir)[0] == 2


def test_a_dropped_header_is_counted_even_when_its_row_is_ignored(served):
    fleet, server = served
    # Two polls with one battery reading inside the same second store one
    # row; retry with fresh readings until a pair lands in one second.
    ignored_pairs = 0
    for attempt in range(20):
        battery = 3000 + attempt
        before = len(rows(fleet.dev_a.state_dir))
        poll(server, fleet.dev_a, battery=battery)
        poll(server, fleet.dev_a, {"X-Diag": INVALID["bad_value"]}, battery=battery)
        if len(rows(fleet.dev_a.state_dir)) - before == 1:
            ignored_pairs += 1
            break
    assert ignored_pairs == 1
    assert dropped(fleet.dev_a.state_dir)[0] == attempt + 1


def test_an_invalid_wake_stats_does_not_discard_a_valid_diag(served):
    fleet, server = served
    poll(server, fleet.dev_a, {"X-Wake-Stats": "v=1;seq=abc", "X-Diag": VALID})
    row = rows(fleet.dev_a.state_dir)[0]
    assert row["wake_seq"] is None and row["prev_outcome"] is None
    assert diag_columns_of(row) == VALID_COLUMNS
    assert dropped(fleet.dev_a.state_dir) == (0, None)


def test_a_valid_wake_stats_survives_an_invalid_diag(served):
    fleet, server = served
    poll(server, fleet.dev_a, {"X-Wake-Stats": WAKE_STATS, "X-Diag": INVALID["bad_value"]})
    row = rows(fleet.dev_a.state_dir)[0]
    assert row["wake_seq"] == 830 and row["prev_outcome"] == "ok"
    assert all(v is None for v in diag_columns_of(row).values())


def test_a_quote_bearing_header_leaves_the_database_unchanged(served):
    fleet, server = served
    poll(server, fleet.dev_a)
    poll(server, fleet.dev_a, {"X-Diag": INVALID["quote"]})
    stored = rows(fleet.dev_a.state_dir)
    assert len(stored) == 2
    assert all(all(v is None for v in diag_columns_of(r).values()) for r in stored)
    with history_db.open_db(fleet.dev_a.state_dir) as conn:
        assert history_db.get_meta(conn, "diag_dropped") == "1"
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"device_health", "device_events"} <= tables


def test_live_device_poll_stores_and_counts_like_a_fleet_frame(served):
    fleet, server = served
    poll(server, fleet.live, {"X-Diag": VALID})
    poll(server, fleet.live, {"X-Diag": INVALID["unknown_key"]})
    stored = rows(fleet.live.state_dir)
    assert any(diag_columns_of(r) == VALID_COLUMNS for r in stored)
    assert dropped(fleet.live.state_dir)[0] == 1
