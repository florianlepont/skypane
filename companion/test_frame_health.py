# SPDX-License-Identifier: AGPL-3.0-only
"""The period read model: check-ins received against expected, quiet hours
and display off, crashes, failed wakes, Wi-Fi failures, updates and
redraws, values the frame never reported, the since-delivery cap and a
history file that cannot be read."""
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
import health_seed
from companion import frame_health
from server import history_db, history_diag

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
WEEK_AGO = NOW - timedelta(days=7)
QUIET = {"quiet_hours_enabled": True, "quiet_hours_start": "23:00",
         "quiet_hours_end": "07:00"}
QUIET_OFF = dict(QUIET, quiet_hours_enabled=False)


@pytest.fixture(autouse=True)
def _no_deployed_cadence(monkeypatch):
    monkeypatch.delenv("SKYPANE_SLEEP_S", raising=False)


def _week(state_dir, cfg=None, period="7d"):
    return frame_health.summarize(str(state_dir), NOW, period, cfg=cfg or {})


def test_a_burst_of_fast_checkins_never_lifts_received_above_expected(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 300)
    health_seed.seed_burst(tmp_path, NOW - timedelta(days=2), 600, 15)
    summary = _week(tmp_path)
    assert summary.state == frame_health.OK
    assert (summary.checkins_received, summary.checkins_expected) == (2016, 2016)
    assert (summary.start, summary.end, summary.capped) == (WEEK_AGO, NOW, False)


def test_half_the_period_at_the_display_off_cadence_lowers_expected(tmp_path):
    middle = WEEK_AGO + timedelta(days=3, hours=12)
    health_seed.seed_epoch(tmp_path, WEEK_AGO - timedelta(days=1), 300)
    health_seed.seed_epoch(tmp_path, middle, 900)
    health_seed.seed_checkins(tmp_path, WEEK_AGO, middle, 300)
    health_seed.seed_checkins(tmp_path, middle, NOW, 900)
    summary = _week(tmp_path)
    assert summary.checkins_expected == 1008 + 336
    assert summary.checkins_received == 1008 + 336
    assert summary.display_off_minutes == 7 * 24 * 60 // 2


def test_missed_slots_lower_received_only(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW - timedelta(hours=1), 300)
    summary = _week(tmp_path)
    assert (summary.checkins_received, summary.checkins_expected) == (2004, 2016)


def test_enabled_quiet_hours_take_their_slots_out_of_expected(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 300)
    summary = _week(tmp_path, QUIET)
    assert summary.quiet_excluded is True
    assert summary.quiet_minutes == 7 * 8 * 60
    assert summary.checkins_expected == 2016 - 7 * 8 * 12
    assert summary.checkins_received == summary.checkins_expected


def test_disabled_quiet_hours_remove_nothing(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 300)
    summary = _week(tmp_path, QUIET_OFF)
    assert (summary.quiet_excluded, summary.quiet_minutes) == (False, 0)
    assert summary.checkins_expected == 2016


def test_crashes_and_failed_wakes_in_the_range_are_counted(tmp_path):
    health_seed.seed_checkins(
        tmp_path, WEEK_AGO, NOW, 3600, diag_header=diag_seed.HEALTHY_HEADER)
    for days, stage in ((5, "wifi"), (2, "blit")):
        health_seed.seed_event(
            tmp_path, NOW - timedelta(days=days), history_diag.EVENT_CRASH, stage, 4, days)
    for days in (6, 4, 1):
        health_seed.seed_event(
            tmp_path, NOW - timedelta(days=days), history_diag.EVENT_FAILED_WAKE, "http", 1)
    health_seed.seed_event(tmp_path, NOW - timedelta(days=9), history_diag.EVENT_CRASH, "boot", 4, 9)
    health_seed.seed_event(tmp_path, NOW + timedelta(hours=1), history_diag.EVENT_CRASH, "json", 4, 1)
    summary = _week(tmp_path)
    assert (summary.crashes, summary.failed_wakes) == (2, 3)
    assert summary.last_crash_stage == "blit"


def test_wifi_failures_count_rows_and_name_the_most_frequent_reason(tmp_path):
    base = NOW - timedelta(days=1)
    headers = ("v=1;cs=none;wr=201", "v=1;cs=none;wr=15", "v=1;cs=none;wr=201",
               "v=1;cs=none;wr=0")
    health_seed.seed_rows(tmp_path, [
        {"ts": base + timedelta(minutes=5 * i), "diag_header": header}
        for i, header in enumerate(headers)])
    summary = _week(tmp_path)
    assert summary.wifi_failures == 3
    assert summary.wifi_top_reason == "no-ap-found"


def test_redraws_count_drawn_wakes_and_are_unknown_without_wake_statistics(tmp_path):
    base = NOW - timedelta(days=1)
    health_seed.seed_rows(tmp_path, [
        {"ts": base + timedelta(minutes=5 * i), "wake_stats": {"prev_redraw": value}}
        for i, value in enumerate((1, 0, 2, 1, None))])
    assert _week(tmp_path).redraws == 2
    other = tmp_path / "old-firmware"
    health_seed.seed_checkins(other, base, NOW, 300)
    assert _week(other).redraws is None


def test_a_frame_that_never_sent_diagnostics_is_not_reported_not_zero(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 3600)
    silent = _week(tmp_path)
    assert (silent.crashes, silent.failed_wakes, silent.wifi_failures) == (None, None, None)
    healthy_dir = tmp_path / "healthy"
    health_seed.seed_checkins(
        healthy_dir, WEEK_AGO, NOW, 3600, diag_header=diag_seed.HEALTHY_HEADER)
    healthy = _week(healthy_dir)
    assert (healthy.crashes, healthy.failed_wakes, healthy.wifi_failures) == (0, 0, 0)
    assert healthy.wifi_top_reason is None


def test_update_results_are_counted_per_period(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 3600)
    health_seed.seed_event(tmp_path, NOW - timedelta(days=6), history_diag.EVENT_UPDATE_OK, "1.2.8")
    health_seed.seed_event(tmp_path, NOW - timedelta(days=3), history_diag.EVENT_UPDATE_FAILED, "1.2.9")
    health_seed.seed_event(tmp_path, NOW - timedelta(days=1), history_diag.EVENT_UPDATE_OK, "1.2.9")
    health_seed.seed_event(tmp_path, NOW - timedelta(days=20), history_diag.EVENT_UPDATE_FAILED, "1.2.7")
    summary = _week(tmp_path)
    assert (summary.updates_ok, summary.updates_failed) == (2, 1)
    assert summary.last_failed_version == "1.2.9"


def test_since_delivery_is_capped_at_ninety_days(tmp_path):
    health_seed.seed_rows(tmp_path, [{"ts": NOW - timedelta(days=120)}])
    health_seed.seed_checkins(tmp_path, NOW - timedelta(days=1), NOW, 300)
    summary = _week(tmp_path, period="all")
    assert summary.start == NOW - timedelta(days=90)
    assert summary.capped is True
    assert summary.first_checkin == NOW - timedelta(days=120)


def test_since_delivery_starts_at_the_first_checkin(tmp_path):
    first = NOW - timedelta(days=10)
    health_seed.seed_checkins(tmp_path, first, NOW, 300)
    summary = _week(tmp_path, period="all")
    assert (summary.start, summary.capped, summary.first_checkin) == (first, False, first)
    assert summary.checkins_expected == summary.checkins_received == 10 * 288


def test_a_frame_that_never_checked_in_has_no_contact(tmp_path):
    assert _week(tmp_path).state == frame_health.NO_CONTACT
    history_db.connect(str(tmp_path)).close()
    assert _week(tmp_path, period="all").state == frame_health.NO_CONTACT


def test_a_corrupt_history_file_is_unavailable(tmp_path):
    (tmp_path / history_db.HISTORY_DB_FILENAME).write_bytes(b"not a database" * 100)
    summary = _week(tmp_path)
    assert summary.state == frame_health.UNAVAILABLE
    assert summary.crashes is None


def test_an_explicit_day_counts_only_that_day(tmp_path):
    health_seed.seed_checkins(tmp_path, WEEK_AGO, NOW, 300)
    day = datetime(2026, 12, 8, tzinfo=timezone.utc)
    summary = frame_health.summarize(
        str(tmp_path), NOW, start=day, end=day + timedelta(days=1), cfg={})
    assert (summary.checkins_received, summary.checkins_expected) == (288, 288)


@pytest.mark.parametrize("value, expected", [
    ("24h", "24h"), ("7d", "7d"), ("all", "all"), (None, "7d"), ("90d", "7d"),
    ("'; DROP", "7d")])
def test_an_unknown_period_falls_back_to_the_default(value, expected):
    assert frame_health.parse_period(value) == expected
