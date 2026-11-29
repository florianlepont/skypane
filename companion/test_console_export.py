# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator battery-history download over real HTTP: a frame's
readings are rolled up hourly, then the route returns every reading exactly
once (hourly lines, raw lines, one end line), and refuses what it should.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from companion_app_server import http_request_full, session_cookie_for_state_dir
from provisioned_fleet import device_dir, provision_fleet
from server import history_db, history_maintenance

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
    "", "?frame=", "?frame=not-an-id", "?frame=d_0123456%0A", "?other=d_00000000",
    "?frame=d_00000000&frame=d_00000001", "?frame=d_00000000&since=2026-01-01T00:00:00Z",
])
def test_a_malformed_query_is_refused_before_any_stream(server, query):
    provision_fleet(server.state_dir)
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, headers, _body = _get(server, query, cookie)

    assert status == 400
    assert "Content-Disposition" not in headers


def test_an_unknown_frame_is_not_found(server):
    provision_fleet(server.state_dir)
    cookie = session_cookie_for_state_dir(server.state_dir)

    status, _headers, _body = _get(server, "?frame=d_deadbeef", cookie)

    assert status == 404


def test_the_route_needs_an_administrator(server):
    fleet = provision_fleet(server.state_dir)
    user_cookie = session_cookie_for_state_dir(
        server.state_dir, email="plain@example.test", role="user")

    anonymous, _h1, _b1 = _get(server, "?frame=" + fleet.a1)
    plain_user, _h2, _b2 = _get(server, "?frame=" + fleet.a1, user_cookie)

    assert anonymous != 200
    assert plain_user == 404
