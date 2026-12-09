# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator battery-history download over real HTTP: a frame's
readings are rolled up hourly, then the route returns every reading exactly
once (hourly lines, raw lines, one end line), and refuses what it should.
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from companion_app_server import http_request_full, session_cookie_for_state_dir
from provisioned_fleet import device_dir, provision_fleet
from server import fleet_db, hardware, history_db, history_maintenance

ROUTE = "/fleet/export/battery-history"
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc)
SEEDED_DAYS = 120
READINGS_PER_HOUR = 4
_FORBIDDEN_KEYS = {"mac", "owner_email", "name", "token", "secret"}


@pytest.fixture
def server(app_server_in_process):
    return app_server_in_process


def _seed_history(directory):
    """About 120 days of readings, four per hour, every tenth without a
    battery value. Returns the number of rows inserted."""
    rows = []
    step = timedelta(hours=1) / READINGS_PER_HOUR
    total = SEEDED_DAYS * 24 * READINGS_PER_HOUR
    for index in range(total):
        moment = NOW - SEEDED_DAYS * timedelta(days=1) + index * step
        battery = None if index % 10 == 0 else 3600 + index % 500
        wake = [None] * len(history_db.DEVICE_HEALTH_COLUMNS[5:])
        wake[1] = 400 + index % 50  # boot_ms
        rows.append(
            (history_db.utc_text(moment), battery, "1.2.%d" % (index // 5000),
             "timer", "-60") + tuple(wake))
    conn = history_db.connect(directory)
    try:
        conn.executemany(
            "INSERT INTO device_health (" + ", ".join(history_db.DEVICE_HEALTH_COLUMNS)
            + ") VALUES (" + ", ".join("?" * len(history_db.DEVICE_HEALTH_COLUMNS)) + ")",
            rows)
        conn.commit()
    finally:
        conn.close()
    return len(rows)


def _audit_rows(server):
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM audit_log WHERE action = ? ORDER BY id",
            ("device.history_export",))]
    finally:
        conn.close()


def _lines(body):
    lines = [json.loads(line) for line in body.decode("utf-8").splitlines()]
    return lines[:-1], lines[-1]


def _record_cut_off(server, moment):
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.meta_set(
            conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE,
            fleet_db.format_clean_since(moment))
    finally:
        conn.close()


def _seed_at(directory, moments):
    rows = [(history_db.utc_text(moment), 3700 + index, "1.0.0", "timer", "-60")
            + (None,) * len(history_db.DEVICE_HEALTH_COLUMNS[5:])
            for index, moment in enumerate(moments)]
    conn = history_db.connect(directory)
    try:
        conn.executemany(
            "INSERT INTO device_health (" + ", ".join(history_db.DEVICE_HEALTH_COLUMNS)
            + ") VALUES (" + ", ".join("?" * len(history_db.DEVICE_HEALTH_COLUMNS)) + ")",
            rows)
        conn.commit()
    finally:
        conn.close()


def _retired_frame_id(server):
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        return conn.execute(
            "SELECT previous_device_id FROM pending_devices WHERE status = 'retired'"
        ).fetchone()[0]
    finally:
        conn.close()


def _get(server, query, cookie=None):
    status, headers, body = http_request_full(server.url(ROUTE + query), cookie=cookie)
    return status, headers, body


def test_roll_up_then_download_returns_every_reading_once(server):
    fleet = provision_fleet(server.state_dir)
    directory = device_dir(server.state_dir, fleet.a1)
    seeded = _seed_history(directory)
    stats = history_maintenance.rollup_file(directory, NOW)
    assert stats.rows_rolled > 0
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, headers, body = _get(server, "?frame=" + fleet.a1, cookie)

    assert status == 200
    assert headers["Content-Type"] == "application/x-ndjson; charset=utf-8"
    assert headers["Content-Disposition"] == (
        'attachment; filename="battery-history-%s.ndjson"' % fleet.a1)
    assert headers["Cache-Control"] == "no-store"
    lines = [json.loads(line) for line in body.decode("utf-8").splitlines()]
    kinds = [line["kind"] for line in lines]
    assert kinds[-1] == "end"
    data = lines[:-1]
    assert lines[-1]["rows"] == len(data)
    hourly = [line for line in data if line["kind"] == "hourly"]
    raw = [line for line in data if line["kind"] == "raw"]
    assert hourly and raw
    assert kinds.index("raw") > max(i for i, kind in enumerate(kinds) if kind == "hourly")
    assert len(raw) + sum(line["row_count"] for line in hourly) == seeded
    assert all(line["frame"] == fleet.a1 for line in data)
    for line in data:
        assert not _FORBIDDEN_KEYS & set(line)


def test_hourly_line_carries_the_aggregates(server):
    fleet = provision_fleet(server.state_dir)
    directory = device_dir(server.state_dir, fleet.a1)
    _seed_history(directory)
    history_maintenance.rollup_file(directory, NOW)
    cookie = session_cookie_for_state_dir(server.state_dir)

    _status, _headers, body = _get(server, "?frame=" + fleet.a1, cookie)

    first = json.loads(body.decode("utf-8").splitlines()[0])
    assert first["kind"] == "hourly"
    assert first["ts"].endswith(":00:00+00:00")
    assert first["row_count"] == READINGS_PER_HOUR
    assert first["battery_min_mv"] <= first["battery_mean_mv"] <= first["battery_max_mv"]
    assert first["boot_ms_n"] == READINGS_PER_HOUR
    assert first["boot_ms_max"] >= first["boot_ms_mean"]


def test_a_frame_without_history_downloads_only_the_end_line(server):
    fleet = provision_fleet(server.state_dir)
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, _headers, body = _get(server, "?frame=" + fleet.a2, cookie)

    assert status == 200
    assert [json.loads(line) for line in body.decode("utf-8").splitlines()] == [
        {"kind": "end", "rows": 0, "frames": 1, "errors": 0}]


@pytest.mark.parametrize("query", [
    "?frame=", "?frame=not-an-id", "?frame=d_0123456%0A", "?other=d_00000000",
    "?frame=d_00000000&frame=d_00000001", "?frame=d_00000000&type=" + hardware.LEGACY_KEY,
    "?type=not-a-type", "?type=", "?type=" + hardware.LEGACY_KEY + "&type=" + hardware.LEGACY_KEY,
    "?since=2026-01-01", "?since=2026-01-01T00:00:00", "?since=2026-01-01T00:00:00%2B00:00",
    "?since=2026-01-01T00:00:00Z&since=2026-01-02T00:00:00Z", "?until=yesterday",
    "?since=2026-02-01T00:00:00Z&until=2026-01-01T00:00:00Z",
    "?since=2026-02-01T00:00:00Z&until=2026-02-01T00:00:00Z",
    "?since=2026-01-01T00:00:00Z%0A", "?since=2026-13-45T00:00:00Z",
    "?a=1&b=2&c=3&d=4&e=5&f=6&g=7&h=8&i=9",
])
def test_parameters_that_are_malformed_are_refused_before_any_stream(server, query):
    provision_fleet(server.state_dir)
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, headers, _body = _get(server, query, cookie)

    assert status == 400
    assert "Content-Disposition" not in headers
    assert _audit_rows(server) == []


def test_an_unknown_frame_is_not_found(server):
    provision_fleet(server.state_dir)
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, _headers, _body = _get(server, "?frame=d_deadbeef", cookie)

    assert status == 404
    assert _audit_rows(server) == []


def test_the_route_needs_an_administrator(server):
    fleet = provision_fleet(server.state_dir)
    user_cookie = session_cookie_for_state_dir(
        server.state_dir, email="plain@example.test", role="user")

    anonymous, _h1, _b1 = _get(server, "?frame=" + fleet.a1)
    plain_user, _h2, _b2 = _get(server, "?frame=" + fleet.a1, user_cookie)

    assert anonymous != 200
    assert plain_user == 404


def _seeded_fleet(server, legacy_live=False):
    fleet = provision_fleet(server.state_dir, legacy_live=legacy_live)
    when = NOW - timedelta(days=3)
    _seed_at(device_dir(server.state_dir, fleet.a1), [when, when + timedelta(hours=1)])
    _seed_at(device_dir(server.state_dir, fleet.b1), [when])
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute("UPDATE devices SET hardware_type = ? WHERE id = ?",
                     (hardware.EVALUATION_KEY, fleet.b1))
    finally:
        conn.close()
    return fleet, session_cookie_for_state_dir(server.state_dir)


def test_no_parameter_streams_the_whole_fleet_audited_as_fleet(server):
    fleet, cookie = _seeded_fleet(server)

    status, headers, body = _get(server, "", cookie)

    data, end = _lines(body)
    assert status == 200
    assert {line["frame"] for line in data} == {fleet.a1, fleet.b1}
    assert end == {"kind": "end", "rows": 3, "frames": 5, "errors": 0}
    assert headers["Content-Disposition"] == (
        'attachment; filename="battery-history-fleet.ndjson"')
    rows = _audit_rows(server)
    assert len(rows) == 1
    assert (rows[0]["target_type"], rows[0]["target_id"], rows[0]["outcome"]) == (
        "fleet", None, "ok")
    assert json.loads(rows[0]["detail"]) == {
        "frame": None, "type": None, "since": None, "until": None}


def test_a_type_streams_only_that_type(server):
    fleet, cookie = _seeded_fleet(server)

    status, headers, body = _get(server, "?type=" + hardware.EVALUATION_KEY, cookie)

    data, end = _lines(body)
    assert status == 200
    assert {line["frame"] for line in data} == {fleet.b1}
    assert {line["hardware_type"] for line in data} == {hardware.EVALUATION_KEY}
    assert end["frames"] == 1
    assert headers["Content-Disposition"] == (
        'attachment; filename="battery-history-%s.ndjson"' % hardware.EVALUATION_KEY)
    assert json.loads(_audit_rows(server)[0]["detail"])["type"] == hardware.EVALUATION_KEY


def test_since_and_until_bound_the_download_and_are_audited(server):
    fleet, cookie = _seeded_fleet(server)
    since = history_db.utc_text(NOW - timedelta(days=3)).replace("+00:00", "Z")
    until = history_db.utc_text(NOW - timedelta(days=3, hours=-1)).replace("+00:00", "Z")

    status, _headers, body = _get(
        server, "?frame=%s&since=%s&until=%s" % (fleet.a1, since, until), cookie)

    data, _end = _lines(body)
    assert status == 200
    assert [line["ts"] for line in data] == [since.replace("Z", "+00:00")]
    rows = _audit_rows(server)
    assert (rows[0]["target_type"], rows[0]["target_id"]) == ("device", fleet.a1)
    assert json.loads(rows[0]["detail"]) == {
        "frame": fleet.a1, "type": None, "since": since, "until": until}


def test_a_retired_frame_with_kept_data_stays_readable(server):
    _fleet, cookie = _seeded_fleet(server)
    retired = _retired_frame_id(server)

    status, _headers, body = _get(server, "?frame=" + retired, cookie)

    assert status == 200
    assert _lines(body)[1] == {"kind": "end", "rows": 0, "frames": 1, "errors": 0}


def test_the_live_frame_starts_at_the_recorded_cut_off(server):
    fleet, cookie = _seeded_fleet(server, legacy_live=True)
    cut_off = NOW - timedelta(days=2)
    _record_cut_off(server, cut_off)
    live_rows = [cut_off - timedelta(days=1), cut_off, cut_off + timedelta(hours=1)]
    _seed_at(server.state_dir, live_rows)

    _status, _h, default_body = _get(server, "?frame=" + fleet.live, cookie)
    earlier = history_db.utc_text(cut_off - timedelta(days=2)).replace("+00:00", "Z")
    _status, _h, earlier_body = _get(
        server, "?frame=%s&since=%s" % (fleet.live, earlier), cookie)

    default = _lines(default_body)[0]
    assert [line["clean"] for line in default] == [True, True]
    assert default[0]["ts"] == history_db.utc_text(cut_off)
    older = _lines(earlier_body)[0]
    assert [line["clean"] for line in older] == [False, True, True]


def test_the_live_frame_carries_null_clean_without_a_recorded_instant(server):
    fleet, cookie = _seeded_fleet(server, legacy_live=True)
    _seed_at(server.state_dir, [NOW - timedelta(days=1)])

    _status, _h, body = _get(server, "?frame=" + fleet.live, cookie)

    assert [line["clean"] for line in _lines(body)[0]] == [None]


def test_the_stream_headers_and_no_content_length(server):
    fleet, cookie = _seeded_fleet(server)

    _status, headers, _body = _get(server, "?frame=" + fleet.a1, cookie)

    assert headers["Content-Type"] == "application/x-ndjson; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Length"] is None
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_a_failing_audit_row_gives_503_and_no_line(server, monkeypatch):
    fleet, cookie = _seeded_fleet(server)

    def refuse(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(fleet_db, "audit_append", refuse)

    status, headers, body = _get(server, "?frame=" + fleet.a1, cookie)

    assert status == 503
    assert "Content-Disposition" not in headers
    assert b'"kind"' not in body
    monkeypatch.undo()
    assert _audit_rows(server) == []


def test_a_refused_request_writes_no_audit_row_and_no_line(server):
    fleet, _cookie = _seeded_fleet(server)
    user_cookie = session_cookie_for_state_dir(
        server.state_dir, email="plain@example.test", role="user")

    anonymous, _h1, anonymous_body = _get(server, "?frame=" + fleet.a1)
    plain_user, _h2, user_body = _get(server, "?frame=" + fleet.a1, user_cookie)

    assert anonymous != 200 and plain_user != 200
    assert b'"kind"' not in anonymous_body + user_body
    assert _audit_rows(server) == []
