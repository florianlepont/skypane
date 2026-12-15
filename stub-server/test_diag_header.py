#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The X-Diag request header on the byos request path.

A non-live (fleet) device's poll stores the diagnostic columns in that
device's own history database, on the same row as its wake statistics. The
header is parsed independently of X-Wake-Stats, never changes the response
and its value never reaches the server's stdout.
"""
import http.client
import json
import os
import sys
from urllib.parse import urlparse

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from skypane_frame_server import FrameServer  # noqa: E402
from skypane_two_device_fleet import device_headers, seed_two_device_fleet  # noqa: E402

from server import diag_report, history_db, history_diag  # noqa: E402
from server.wake_stats import WAKE_COLUMNS  # noqa: E402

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
    "diag_wifi_refused": None,
    "diag_wifi_new": None,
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


def measured(doc):
    """What the display response measures: its keys, the image hash and the
    path shape of the image URL (the host and port vary per server), the
    sleep time and the reset, firmware and LED fields."""
    return {
        "keys": sorted(doc),
        "image_hash": doc["image_hash"],
        "image_path": urlparse(doc["image_url"]).path,
        "sleep_s": doc["sleep_s"],
        "reset": doc.get("reset"),
        "firmware": doc.get("firmware"),
        "led_enabled": doc.get("led_enabled"),
    }


def raw_poll(server, device, repeated=(), battery=None):
    """One display request carrying `repeated` as `(name, value)` header
    lines, each sent as its own line (a dict cannot repeat a name).
    Returns `(status, parsed json or None)`."""
    headers = dict(device_headers(device))
    headers.pop("Authorization")
    headers["X-Battery-Mv"] = str(battery if battery is not None else next(_battery))
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    try:
        conn.putrequest("GET", "/device/v1/display", skip_accept_encoding=True)
        conn.putheader("Authorization", "Bearer %s" % device.token)
        for name, value in headers.items():
            conn.putheader(name, value)
        for name, value in repeated:
            conn.putheader(name, value)
        conn.endheaders()
        response = conn.getresponse()
        body = response.read()
    finally:
        conn.close()
    try:
        return response.status, json.loads(body.decode())
    except ValueError:
        return response.status, None


# Values that change on every request; everything else must stay equal.
_CLOCK_KEYS = ("received_at", "reported_at")


def _without_clock(value):
    if isinstance(value, dict):
        return {k: _without_clock(v) for k, v in value.items() if k not in _CLOCK_KEYS}
    return value


def read_state(device, root):
    """The state files the field validation measures (the frame's battery
    reading and the fleet-wide OTA report), minus their timestamps."""
    out = {}
    for directory, name in (
            (device.frame_dir, "battery_state.json"),
            (root, os.path.join("firmware", "device_report.json"))):
        path = os.path.join(directory, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                out[name] = _without_clock(json.load(fh))
    return out


def state_files(directory):
    """Every file under `directory` except the history database and its
    side files, as relative paths."""
    found = set()
    for root, _dirs, names in os.walk(directory):
        for name in names:
            if name.startswith("history.db"):
                continue
            found.add(os.path.relpath(os.path.join(root, name), directory))
    return found


def events_of(directory):
    with history_db.open_db(directory) as conn:
        return history_diag.recent_events(conn, "2000-01-01T00:00:00+00:00", 100)


def wake_columns_of(directory, battery):
    with history_db.open_db(directory) as conn:
        row = conn.execute(
            "SELECT " + ", ".join(WAKE_COLUMNS)
            + " FROM device_health WHERE battery_mv = ?", (battery,)).fetchone()
    return None if row is None else tuple(row)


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
    stored = rows(fleet.live.frame_dir)
    assert any(diag_columns_of(r) == VALID_COLUMNS for r in stored)
    assert dropped(fleet.live.frame_dir)[0] == 1


DISTINCT = (
    "v=1;cs=blit;rr=4;rc=65001;hi=1048000;hp=33554000;wr=204;ch=11;"
    "pb=61731;pd=61732;fw=wifi:3,json:4"
)
OVERSIZE = "v=1;" + "wr=1;" * 60 + "ch=2"
VARIANTS = {"valid": VALID, "distinct": DISTINCT, "invalid": INVALID["bad_value"],
            "oversize": OVERSIZE}


@pytest.mark.parametrize("name", ["fleet", "live"])
def test_the_display_response_is_identical_with_and_without_the_header(served, name):
    fleet, server = served
    device = fleet.dev_a if name == "fleet" else fleet.live
    plain = measured(poll(server, device))
    for variant, value in VARIANTS.items():
        assert measured(poll(server, device, {"X-Diag": value})) == plain, variant
    assert measured(poll(server, device)) == plain


def test_live_state_files_are_identical_with_and_without_the_header(served):
    fleet, server = served
    extra = {"X-Battery-Mv": "3900"}
    poll(server, fleet.live, extra)
    without = read_state(fleet.live, fleet.live.state_dir)
    files_without = state_files(fleet.live.frame_dir)
    assert without["battery_state.json"] == {"battery_mv": 3900}
    for variant, value in VARIANTS.items():
        poll(server, fleet.live, dict(extra, **{"X-Diag": value}))
        assert read_state(fleet.live, fleet.live.state_dir) == without, variant
        assert state_files(fleet.live.frame_dir) == files_without, variant


def test_the_header_leaves_no_trace_in_the_server_output(served):
    fleet, server = served
    for device in (fleet.dev_a, fleet.live):
        for value in (DISTINCT, VALID, INVALID["bad_value"], OVERSIZE):
            poll(server, device, {"X-Diag": value})
        poll(server, device, {"X-Diag": "v=1;ssid=hunter2-home-network"})
    out = server.stdout_text()
    assert "GET /device/v1/display" in out
    assert "x-diag" not in out.lower()
    assert "hunter2" not in out
    for fragment in DISTINCT.split(";") + VALID.split(";"):
        if "=" in fragment and fragment != "v=1":
            assert fragment not in out, fragment
    for number in ("1048000", "33554000", "fw=wifi"):
        assert number not in out


def test_each_frames_events_land_only_in_its_own_database(served):
    fleet, server = served
    poll(server, fleet.dev_a, {"X-Diag": "v=1;cs=wifi;rr=4;rc=11;fw=http:5"})
    poll(server, fleet.dev_b, {"X-Diag": "v=1;cs=json;rr=9;rc=22;fw=blit:6"})
    poll(server, fleet.live, {"X-Diag": "v=1;cs=boot;rr=15;rc=33;fw=wifi:7"})

    def summary(directory):
        return sorted((e["kind"], e["code"], e["value"], e["extra"])
                      for e in events_of(directory))

    assert summary(fleet.dev_a.state_dir) == [
        ("crash", "wifi", 4, 11), ("failed_wake", "http", 5, 0)]
    assert summary(fleet.dev_b.state_dir) == [
        ("crash", "json", 9, 22), ("failed_wake", "blit", 6, 0)]
    assert summary(fleet.live.frame_dir) == [
        ("crash", "boot", 15, 33), ("failed_wake", "wifi", 7, 0)]
    for device in (fleet.dev_a, fleet.dev_b, fleet.live):
        assert os.path.dirname(device.frame_dir) == os.path.join(
            fleet.live.state_dir, "devices")
        assert os.path.exists(os.path.join(device.frame_dir, "history.db"))
    for device, crash in ((fleet.dev_a, "wifi"), (fleet.dev_b, "json"), (fleet.live, "boot")):
        stored = rows(device.frame_dir)
        assert [r["diag_crash_stage"] for r in stored] == [crash]


@pytest.mark.parametrize("variant", list(VARIANTS))
def test_wake_statistics_are_identical_whatever_x_diag_carries(served, variant):
    fleet, server = served
    poll(server, fleet.dev_a, {"X-Wake-Stats": WAKE_STATS}, battery=3101)
    poll(server, fleet.dev_a, {"X-Wake-Stats": WAKE_STATS, "X-Diag": VARIANTS[variant]},
         battery=3102)
    reference = wake_columns_of(fleet.dev_a.state_dir, 3101)
    assert reference is not None and reference[0] == 830
    assert wake_columns_of(fleet.dev_a.state_dir, 3102) == reference


def test_unwritable_history_never_changes_the_response_with_x_diag(served):
    fleet, server = served
    baseline = poll(server, fleet.dev_a)
    db = os.path.join(fleet.dev_a.state_dir, "history.db")
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(db + suffix):
            os.remove(db + suffix)
    os.makedirs(db)
    for value in (DISTINCT, INVALID["bad_value"]):
        doc = poll(server, fleet.dev_a, {"X-Diag": value})
        assert measured(doc) == measured(baseline)


def test_twenty_invalid_headers_are_answered_like_any_poll_and_count_once(served):
    fleet, server = served
    plain = poll(server, fleet.dev_a)
    status, doc = raw_poll(
        server, fleet.dev_a, [("X-Diag", INVALID["unknown_key"])] * 20)
    assert status == 200
    assert measured(doc) == measured(plain)
    stored = rows(fleet.dev_a.state_dir)
    assert len(stored) == 2
    assert all(all(v is None for v in diag_columns_of(r).values()) for r in stored)
    assert dropped(fleet.dev_a.state_dir)[0] == 1
    assert events_of(fleet.dev_a.state_dir) == []


def test_repeated_valid_headers_store_one_report_and_no_more(served):
    fleet, server = served
    plain = poll(server, fleet.dev_a)
    headers = [("X-Diag", "v=1;cs=wifi;rr=4;rc=%d;fw=http:%d,http:%d,http:%d,http:%d"
                % (n, n, n + 1, n + 2, n + 3)) for n in range(20)]
    status, doc = raw_poll(server, fleet.dev_a, headers)
    assert status == 200
    assert measured(doc) == measured(plain)
    stored = [r for r in rows(fleet.dev_a.state_dir)
              if r["diag_crash_stage"] is not None]
    assert len(stored) == 1
    assert len(events_of(fleet.dev_a.state_dir)) <= 5
    assert dropped(fleet.dev_a.state_dir) == (0, None)


def test_a_header_of_about_64_kb_is_answered_like_any_poll_and_stores_no_column(served):
    fleet, server = served
    plain = poll(server, fleet.dev_a)
    status, doc = raw_poll(server, fleet.dev_a, [("X-Diag", "v=1;" + "a" * 64000)])
    assert status == 200
    assert measured(doc) == measured(plain)
    stored = rows(fleet.dev_a.state_dir)
    assert len(stored) == 2
    assert all(all(v is None for v in diag_columns_of(r).values()) for r in stored)
    assert dropped(fleet.dev_a.state_dir)[0] == 1
    assert events_of(fleet.dev_a.state_dir) == []
