# SPDX-License-Identifier: AGPL-3.0-only
"""A frame saved with its own time zone is read in that zone by the companion:
Home cuts today and the week there, the Flights page shows its clock there and
the battery readings fall on its own days. A frame without a saved zone, like a
request without a frame, keeps Europe/Paris. Every instant is a fixed literal."""
import pytest

from companion import health_signals, prefs
from companion import page_context
from companion.pages import health_page, history_page, home_page
from companion_markup import parse_html
from server import device_config, history_db

# 23:30 on 28 November in Indian/Reunion (UTC+4, no daylight saving) and 20:30
# in Paris (UTC+1), so the page time already reads 29 November in Reunion.
NOW = "2026-11-28T22:30:00+00:00"
ARRIVAL_TS = "2026-11-28T19:30:00+00:00"
BATTERY_READINGS = (
    ("2026-11-26T21:00:00+00:00", 4000),
    ("2026-11-27T21:00:00+00:00", 3900),
)


@pytest.fixture(autouse=True)
def _reset_request_prefs():
    yield
    prefs.set_request_prefs(lang="en")


def _frame(tmp_path, zone=None):
    """A frame directory holding one arrival and two battery readings, its
    saved settings, and the page context mapping for `NOW`."""
    state_dir = str(tmp_path)
    if zone is not None:
        device_config.save_device_config(state_dir, timezone=zone)
    with history_db.open_db(state_dir) as conn:
        history_db.record_runway_event(
            conn, ts=ARRIVAL_TS, hex="3944ed", callsign="AFR123",
            airline="Air France", origin="LFPO", destination="LFPO",
            confirmed_state="arriving")
        for ts, battery_mv in BATTERY_READINGS:
            history_db.record_device_health(conn, ts, battery_mv=battery_mv)
    return {
        "state_dir": state_dir, "now": NOW, "gallery_entries": [],
        "device_config": device_config.load_device_config(state_dir),
    }


def _stats(ctx):
    return home_page._read_history(page_context.coerce(ctx), {})


def _battery_days(ctx):
    page_context.coerce(ctx)
    with history_db.open_db(ctx["state_dir"]) as conn:
        rows = health_signals.battery_daily_rows(conn, ctx["now"])
    return sorted(row["ts"] for row in rows)


def _flights_times(ctx):
    """The local instants the Flights page prints for its rows (the `datetime`
    attribute of each `time` element, spelled with the zone's own offset)."""
    doc = parse_html(history_page.render(dict(ctx)))
    return [node.attrs["datetime"] for node in doc.select("time[datetime]")]


def test_home_cuts_today_in_the_frames_own_zone(tmp_path):
    """a frame in Indian/Reunion is already on 29 November at the page time, so
    yesterday's evening arrival is no arrival of today"""
    stats = _stats(_frame(tmp_path, "Indian/Reunion"))
    assert stats.timeline["day"] == "2026-11-29"
    assert stats.timeline["arriving"] == 0
    assert stats.week[-1]["day"] == "2026-11-29"
    assert [day["day"] for day in stats.week if day["arriving"]] == ["2026-11-28"]


def test_home_statistics_card_counts_the_arrival_for_the_right_day(tmp_path):
    """the flights-today figure on Home's served card follows the frame's zone"""
    ctx = _frame(tmp_path, "Indian/Reunion")
    big = parse_html(home_page.render(ctx)).select_one(".home-stats__big")
    assert big.text() == "0"


def test_the_flights_clock_reads_the_frames_own_zone(tmp_path):
    times = _flights_times(_frame(tmp_path, "Indian/Reunion"))
    assert times and set(times) == {"2026-11-28T23:30:00+04:00"}


def test_battery_readings_fall_on_the_frames_own_days(tmp_path):
    assert _battery_days(_frame(tmp_path, "Indian/Reunion")) == [
        "2026-11-27", "2026-11-28"]


def test_a_frame_without_a_saved_zone_keeps_paris(tmp_path):
    ctx = _frame(tmp_path)
    stats = _stats(ctx)
    assert stats.timeline["day"] == "2026-11-28"
    assert stats.timeline["arriving"] == 1
    assert set(_flights_times(ctx)) == {"2026-11-28T20:30:00+01:00"}
    assert _battery_days(ctx) == ["2026-11-26", "2026-11-27"]


def test_the_zone_of_one_request_does_not_shape_the_next(tmp_path):
    """a Reunion frame's page does not leave its zone behind for a request
    that starts afterwards"""
    reunion = _frame(tmp_path / "reunion", "Indian/Reunion")
    paris = _frame(tmp_path / "paris")
    assert set(_flights_times(reunion)) == {"2026-11-28T23:30:00+04:00"}
    prefs.set_request_prefs(lang="en")
    assert set(_flights_times(paris)) == {"2026-11-28T20:30:00+01:00"}
    assert _stats(paris).timeline["day"] == "2026-11-28"


def test_a_frame_west_of_utc_buckets_a_reading_on_the_day_before_paris(tmp_path):
    """02:00 UTC on 27 November is still the evening of the 26th in Martinique
    (UTC-4), and the chart's day label names that day, not the one Paris reads"""
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, timezone="America/Martinique")
    with history_db.open_db(state_dir) as conn:
        history_db.record_device_health(
            conn, "2026-11-27T02:00:00+00:00", battery_mv=4000)
    ctx = {"state_dir": state_dir, "now": NOW,
           "device_config": device_config.load_device_config(state_dir)}
    assert _battery_days(ctx) == ["2026-11-26"]
    assert health_page._axis_day_label("2026-11-26") == "26 Nov"
