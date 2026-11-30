# SPDX-License-Identifier: AGPL-3.0-only
"""The raw battery retention covers every window that still reads raw
`device_health` rows: the battery chart, the wake-interval battery sentence
and the wake-energy baseline. Shortening the retention below any of them
would change a displayed value once the nightly job rolls the rows up."""
import companion.health_signals  # noqa: F401  (loads battery_chart without a circular import)
import companion.battery_chart as battery_chart
import companion.settings.wake_interval as wake_interval
from server import history_db


def _windows():
    return {
        "battery chart window": battery_chart.BATTERY_TREND_WINDOW_DAYS,
        "wake-interval battery window": wake_interval.WAKE_BATTERY_WINDOW_DAYS,
        "wake-energy baseline window": history_db.ENERGY_BASELINE_WINDOW_DAYS,
    }


def _uncovered(retention_days):
    return sorted(name for name, days in _windows().items() if retention_days < days)


def test_raw_retention_covers_the_battery_chart_window():
    assert history_db.RAW_RETENTION_DAYS >= battery_chart.BATTERY_TREND_WINDOW_DAYS, (
        "raw retention is shorter than the battery chart window")


def test_raw_retention_covers_the_wake_interval_battery_window():
    assert history_db.RAW_RETENTION_DAYS >= wake_interval.WAKE_BATTERY_WINDOW_DAYS, (
        "raw retention is shorter than the wake-interval battery window")


def test_raw_retention_covers_the_wake_energy_baseline_window():
    assert history_db.RAW_RETENTION_DAYS >= history_db.ENERGY_BASELINE_WINDOW_DAYS, (
        "raw retention is shorter than the wake-energy baseline window")


def test_energy_baseline_window_holds_two_fortnights():
    assert history_db.ENERGY_BASELINE_WINDOW_DAYS >= 28


def test_the_guard_bites_when_the_raw_retention_is_shortened(monkeypatch):
    monkeypatch.setattr(history_db, "RAW_RETENTION_DAYS", 30)

    assert _uncovered(history_db.RAW_RETENTION_DAYS) == ["battery chart window"]
    assert history_db.RAW_RETENTION_DAYS < battery_chart.BATTERY_TREND_WINDOW_DAYS


def test_the_guard_names_every_window_a_very_short_retention_misses(monkeypatch):
    monkeypatch.setattr(history_db, "RAW_RETENTION_DAYS", 7)

    assert _uncovered(history_db.RAW_RETENTION_DAYS) == [
        "battery chart window", "wake-energy baseline window",
        "wake-interval battery window"]
