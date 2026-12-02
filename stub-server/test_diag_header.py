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

from server import diag_report, history_db  # noqa: E402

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
