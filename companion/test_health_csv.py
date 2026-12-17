# SPDX-License-Identifier: AGPL-3.0-only
"""The health CSV rows: one per frame per Paris day from the first check-in,
at most 90 days, counts equal to the period read model for the same day,
battery from the frame's curve, the median RSSI, empty cells for values not
reported, retired frames left out and a daylight-saving day kept whole."""
import os
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
import health_seed
from companion import battery, frame_health, health_csv
from provisioned_fleet import device_dir, provision_fleet
from server import fleet_db, hardware, history_diag

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _no_deployed_cadence(monkeypatch):
    monkeypatch.delenv("SKYPANE_SLEEP_S", raising=False)


@pytest.fixture
def fleet(tmp_path):
    root = str(tmp_path / "state")
    return root, provision_fleet(root)


def _paris_midnight(year, month, day):
    return datetime(year, month, day, tzinfo=health_csv.PARIS).astimezone(timezone.utc)


def _rows_of(rows, frame_id):
    return [row for row in rows if row[1] == frame_id]


def _cell(row, name):
    return row[health_csv.HEADER.index(name)]


def _seed_days(directory, first_day, days, interval_s=300):
    start = _paris_midnight(*first_day)
    health_seed.seed_epoch(directory, start - timedelta(days=1), interval_s)
    health_seed.seed_checkins(directory, start, start + timedelta(days=days), interval_s)


def test_the_header_is_the_ui_spec_columns_then_rssi_and_the_note():
    assert health_csv.HEADER == (
        "date", "frame_id", "frame_name", "hardware_type", "checkins_received",
        "checkins_expected", "battery_min_percent", "battery_max_percent",
        "battery_drop_points", "crashes", "failed_wakes", "wifi_failures",
        "updates_ok", "updates_failed", "redraws", "quiet_minutes",
        "display_off_minutes", "rssi_median", "unreported_fields")


def test_three_days_of_checkins_give_three_rows_oldest_first(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    start = _paris_midnight(2026, 12, 8)
    health_seed.seed_epoch(directory, start - timedelta(days=1), 300)
    health_seed.seed_checkins(directory, start, NOW, 300)

    rows = _rows_of(health_csv.health_rows(root, NOW), ids.a1)

    assert [row[0] for row in rows] == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert all(len(row) == len(health_csv.HEADER) for row in rows)
    first = rows[0]
    assert first[1:4] == (ids.a1, "Orly window", hardware.LEGACY_KEY)
    assert (_cell(first, "checkins_received"), _cell(first, "checkins_expected")) == (288, 288)


def test_only_frames_with_history_have_rows(fleet):
    root, ids = fleet
    _seed_days(device_dir(root, ids.b1), (2026, 12, 9), 1)

    rows = health_csv.health_rows(root, NOW)

    assert {row[1] for row in rows} == {ids.b1}


def test_counts_equal_the_period_summary_of_the_same_day(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    _seed_days(directory, (2026, 12, 8), 2)
    when = _paris_midnight(2026, 12, 8) + timedelta(hours=10)
    health_seed.seed_rows(directory, [
        {"ts": when + timedelta(seconds=1), "diag_header": diag_seed.HEALTHY_HEADER}])
    health_seed.seed_event(directory, when, history_diag.EVENT_CRASH, "draw")
    health_seed.seed_event(directory, when, history_diag.EVENT_UPDATE_OK, "1.4.0")

    row = _rows_of(health_csv.health_rows(root, NOW), ids.a1)[0]

    start = _paris_midnight(2026, 12, 8)
    summary = frame_health.summarize(directory, NOW, start=start, end=start + timedelta(days=1))
    for name in ("checkins_received", "checkins_expected", "crashes", "failed_wakes",
                 "wifi_failures", "updates_ok", "updates_failed", "redraws",
                 "quiet_minutes", "display_off_minutes"):
        assert _cell(row, name) == getattr(summary, name), name
    assert (_cell(row, "crashes"), _cell(row, "updates_ok")) == (1, 1)


def test_a_count_not_reported_is_empty_not_zero(fleet):
    root, ids = fleet
    _seed_days(device_dir(root, ids.a1), (2026, 12, 9), 1)

    row = _rows_of(health_csv.health_rows(root, NOW), ids.a1)[0]

    for name in ("crashes", "failed_wakes", "wifi_failures", "redraws", "rssi_median"):
        assert _cell(row, name) is None, name
    assert (_cell(row, "updates_ok"), _cell(row, "updates_failed")) == (0, 0)


def test_battery_min_max_and_drop_come_from_the_frames_curve(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    day = _paris_midnight(2026, 12, 8)
    readings = [4100, 3950, 3990, 3800]
    health_seed.seed_rows(directory, [
        {"ts": day + timedelta(hours=2 + index), "battery_mv": mv}
        for index, mv in enumerate(readings)])
    rising = _paris_midnight(2026, 12, 9)
    health_seed.seed_rows(directory, [
        {"ts": rising + timedelta(hours=1), "battery_mv": 3700},
        {"ts": rising + timedelta(hours=5), "battery_mv": 4000}])

    rows = _rows_of(health_csv.health_rows(root, NOW), ids.a1)

    percents = [battery.percent(mv) for mv in readings]
    first = rows[0]
    assert _cell(first, "battery_min_percent") == min(percents)
    assert _cell(first, "battery_max_percent") == max(percents)
    assert _cell(first, "battery_drop_points") == percents[0] - percents[-1]
    assert _cell(rows[1], "battery_drop_points") == 0


def test_rssi_is_read_as_the_median_of_the_day(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    day = _paris_midnight(2026, 12, 9)
    health_seed.seed_rows(directory, [
        {"ts": day + timedelta(hours=hour), "rssi": rssi}
        for hour, rssi in ((1, "-70"), (2, "-60"), (3, None), (4, "-50"))])

    row = _rows_of(health_csv.health_rows(root, NOW), ids.a1)[0]

    assert _cell(row, "rssi_median") == -60


def test_the_unreported_fields_note_lists_the_left_out_columns_on_every_row(fleet):
    root, ids = fleet
    _seed_days(device_dir(root, ids.a1), (2026, 12, 8), 2)
    expected = sorted(
        name for name, use in frame_health.FIELD_USE.items() if use.startswith("left_out:"))

    rows = health_csv.health_rows(root, NOW)

    assert expected
    assert {_cell(row, "unreported_fields") for row in rows} == {";".join(expected)}


def test_days_before_the_first_checkin_are_left_out(fleet):
    root, ids = fleet
    _seed_days(device_dir(root, ids.a1), (2026, 12, 9), 1)

    rows = _rows_of(health_csv.health_rows(root, NOW), ids.a1)

    assert [row[0] for row in rows] == ["2026-12-09", "2026-12-10"]


def test_at_most_ninety_days(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    first = _paris_midnight(2026, 12, 10) - timedelta(days=120)
    health_seed.seed_rows(directory, [
        {"ts": first + timedelta(days=n, hours=12)} for n in range(121)])

    rows = _rows_of(health_csv.health_rows(root, NOW), ids.a1)

    assert len(rows) == health_csv.MAX_DAYS == 90
    assert rows[-1][0] == "2026-12-10"
    assert rows[0][0] == "2026-09-12"


def test_a_retired_frame_is_left_out(fleet):
    root, ids = fleet
    conn = fleet_db.connect_readonly(root)
    try:
        retired_id = conn.execute(
            "SELECT previous_device_id FROM pending_devices WHERE id = ?",
            (ids.retired,)).fetchone()[0]
    finally:
        conn.close()
    retired_dir = device_dir(root, retired_id)
    os.makedirs(retired_dir, exist_ok=True)
    _seed_days(retired_dir, (2026, 12, 9), 1)

    rows = health_csv.health_rows(root, NOW)

    assert retired_id not in {row[1] for row in rows}


def test_a_daylight_saving_day_is_one_row_of_twenty_five_hours(fleet):
    root, ids = fleet
    directory = device_dir(root, ids.a1)
    now = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)
    start, end = _paris_midnight(2026, 10, 25), _paris_midnight(2026, 10, 26)
    health_seed.seed_epoch(directory, start - timedelta(days=1), 300)
    health_seed.seed_checkins(directory, start, end, 300)

    rows = _rows_of(health_csv.health_rows(root, now), ids.a1)

    change_day = [row for row in rows if row[0] == "2026-10-25"]
    assert len(change_day) == 1
    assert _cell(change_day[0], "checkins_expected") == 25 * 12
    assert _cell(change_day[0], "checkins_received") == 25 * 12


def test_a_frame_whose_history_cannot_be_read_is_skipped(fleet, capsys):
    root, ids = fleet
    _seed_days(device_dir(root, ids.a1), (2026, 12, 9), 1)
    _seed_days(device_dir(root, ids.b1), (2026, 12, 9), 1)
    with open(os.path.join(device_dir(root, ids.b1), "history.db"), "wb") as fh:
        fh.write(b"not a database" * 100)

    rows = health_csv.health_rows(root, NOW)

    assert {row[1] for row in rows} == {ids.a1}
    assert ids.b1 in capsys.readouterr().err
