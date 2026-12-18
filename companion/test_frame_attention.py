# SPDX-License-Identifier: AGPL-3.0-only
"""Attention reasons of a live frame: each threshold at its boundary, the
priority order with severities, and a history file that cannot be read."""
from datetime import date, datetime, timedelta, timezone

import pytest

import health_seed
from companion import frame_attention as fa
from server import history_db, history_diag, update_result

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 10)
# A straight test curve: 10 mV per point between 3000 mV (0 %) and 4000 mV (100 %).
CURVE = ((3000, 0), (4000, 100))
CFG = {"wake_interval_s": 300}


@pytest.fixture(autouse=True)
def _no_deployed_cadence(monkeypatch):
    monkeypatch.delenv("SKYPANE_SLEEP_S", raising=False)


def _iso(moment):
    return moment.isoformat(timespec="seconds")


def _day(days_ago, mv, count=24):
    return {"ts": (TODAY - timedelta(days=days_ago)).isoformat(), "battery_mv": mv,
            "reading_count": count}


def _frame(tmp_path, version="fw-v1.2.9"):
    """A frame that checked in a minute ago with a steady battery."""
    health_seed.seed_rows(tmp_path, [
        {"ts": NOW - timedelta(minutes=1), "fw_version": version}])
    return tmp_path


def _reasons(state_dir, last_checkin=None, percent=80, running=None, critical=False):
    last = NOW - timedelta(minutes=1) if last_checkin is None else last_checkin
    return fa.reasons_for(
        str(state_dir), NOW, _iso(last), CFG, critical, percent, CURVE, running)


def _codes(reasons):
    return [(r.code, r.n) for r in reasons]


# ---- missed check-ins ------------------------------------------------------


def test_missed_is_zero_before_the_announced_wake():
    due = NOW + timedelta(seconds=1)
    assert fa.missed_in_a_row(_iso(due), 300, NOW) == 0


def test_missed_counts_one_at_the_wake_and_two_one_interval_later():
    assert fa.missed_in_a_row(_iso(NOW), 300, NOW) == 1
    assert fa.missed_in_a_row(_iso(NOW - timedelta(seconds=300)), 300, NOW) == 2


def test_missed_without_inputs_is_zero():
    assert fa.missed_in_a_row(None, 300, NOW) == 0
    assert fa.missed_in_a_row(_iso(NOW), None, NOW) == 0
    assert fa.missed_in_a_row("not a time", 300, NOW) == 0


def test_one_missed_check_in_is_no_reason_two_are(tmp_path):
    _frame(tmp_path)
    one = NOW - timedelta(seconds=300)
    two = NOW - timedelta(seconds=600)
    assert _reasons(tmp_path, last_checkin=one) == ()
    assert _codes(_reasons(tmp_path, last_checkin=two)) == [(fa.MISSED, 2)]


def test_a_day_of_silence_counts_days_not_missed_check_ins(tmp_path):
    _frame(tmp_path)
    almost = NOW - timedelta(hours=23)
    assert _codes(_reasons(tmp_path, last_checkin=almost)) == [(fa.NO_CONTACT_HOURS, 23)]
    long_ago = NOW - timedelta(days=139, hours=5)
    assert _codes(_reasons(tmp_path, last_checkin=long_ago)) == [(fa.NO_CONTACT, 139)]


def test_silent_days_needs_a_readable_check_in():
    assert fa.silent_days(None, NOW) is None
    assert fa.silent_days("not a time", NOW) is None
    assert fa.silent_days(_iso(NOW - timedelta(hours=24)), NOW) == 1


# ---- battery level ---------------------------------------------------------


def test_battery_below_twenty_is_a_reason_twenty_is_not(tmp_path):
    _frame(tmp_path)
    assert _codes(_reasons(tmp_path, percent=19)) == [(fa.LOW_BATTERY, 19)]
    assert _reasons(tmp_path, percent=20) == ()
    assert _reasons(tmp_path, percent=None) == ()


# ---- battery drop ----------------------------------------------------------


def test_a_drop_of_five_points_a_day_is_not_over_the_threshold():
    rows = [_day(1, 3800), _day(2, 3850), _day(3, 3900)]
    assert fa.battery_drop_points_per_day(rows, CURVE, TODAY) == 5.0


def test_a_drop_of_five_point_one_points_a_day_is_over_it():
    rows = [_day(1, 3798), _day(2, 3850), _day(3, 3900)]
    assert fa.battery_drop_points_per_day(rows, CURVE, TODAY) == pytest.approx(5.1)


def test_a_rising_series_gives_a_negative_drop():
    rows = [_day(1, 3900), _day(3, 3700)]
    assert fa.battery_drop_points_per_day(rows, CURVE, TODAY) < 0


def test_one_day_bucket_gives_no_drop():
    assert fa.battery_drop_points_per_day([_day(1, 3700)], CURVE, TODAY) is None
    assert fa.battery_drop_points_per_day([], CURVE, TODAY) is None


def test_todays_bucket_counts_only_with_enough_readings():
    thin = [_day(0, 3000, count=2), _day(1, 3900), _day(2, 3900)]
    assert fa.battery_drop_points_per_day(thin, CURVE, TODAY) == 0.0
    full = [_day(0, 3800, count=3), _day(1, 3900)]
    assert fa.battery_drop_points_per_day(full, CURVE, TODAY) == 10.0


def test_only_the_three_newest_complete_days_are_read():
    rows = [_day(1, 3900), _day(2, 3900), _day(3, 3900), _day(4, 4000)]
    assert fa.battery_drop_points_per_day(rows, CURVE, TODAY) == 0.0


def _seed_days(state_dir, mvs):
    """One reading at noon UTC on each of the last days, oldest first."""
    rows = []
    for days_ago, mv in mvs:
        rows.append({"ts": NOW - timedelta(days=days_ago), "battery_mv": mv})
    health_seed.seed_rows(state_dir, rows)


def test_a_seeded_drop_over_the_threshold_is_a_rounded_reason(tmp_path):
    _seed_days(tmp_path, [(3, 3900), (2, 3840), (1, 3780)])
    _frame(tmp_path)
    assert _codes(_reasons(tmp_path)) == [(fa.BATTERY_DROP, 6)]


def test_a_seeded_drop_at_the_threshold_is_no_reason(tmp_path):
    _seed_days(tmp_path, [(3, 3900), (2, 3850), (1, 3800)])
    _frame(tmp_path)
    assert _reasons(tmp_path) == ()


# ---- crashes and failed wakes ------------------------------------------------


@pytest.mark.parametrize("kind, code", [
    (history_diag.EVENT_CRASH, fa.CRASH),
    (history_diag.EVENT_FAILED_WAKE, fa.FAILED_WAKE),
])
def test_an_event_inside_24_hours_is_a_reason_outside_is_not(tmp_path, kind, code):
    _frame(tmp_path)
    health_seed.seed_event(tmp_path, NOW - timedelta(hours=24, minutes=1), kind, "a")
    assert _reasons(tmp_path) == ()
    health_seed.seed_event(tmp_path, NOW - timedelta(hours=23, minutes=59), kind, "b")
    assert _codes(_reasons(tmp_path)) == [(code, 1)]


def test_update_events_are_not_crashes(tmp_path):
    _frame(tmp_path)
    health_seed.seed_event(tmp_path, NOW - timedelta(hours=1),
                           history_diag.EVENT_UPDATE_FAILED, "fw-v1.3.0")
    assert _reasons(tmp_path) == ()


# ---- failed update -----------------------------------------------------------


def _failed(version):
    return update_result.Result(update_result.FAILED, version, 1, False)


def test_a_failed_update_stays_until_a_newer_version_runs():
    assert fa.update_failed(_failed("fw-v1.3.0"), "fw-v1.2.9") is True
    assert fa.update_failed(_failed("fw-v1.3.0"), "fw-v1.3.0") is True
    assert fa.update_failed(_failed("fw-v1.3.0"), "fw-v1.3.1") is False


def test_a_done_update_or_none_is_no_reason():
    done = update_result.Result(update_result.DONE, "fw-v1.3.0", 1, False)
    assert fa.update_failed(done, "fw-v1.2.9") is False
    assert fa.update_failed(None, "fw-v1.2.9") is False


def test_an_unparsable_version_keeps_the_failure_visible():
    assert fa.update_failed(_failed("fw-v1.3.0"), None) is True
    assert fa.update_failed(_failed("fw-v1.3.0"), "garbage") is True


def test_the_running_version_is_read_from_the_latest_check_in(tmp_path):
    _frame(tmp_path, version="fw-v1.2.9")
    update_result.note_result(str(tmp_path), "rollback", "fw-v1.3.0", NOW.timestamp())
    assert _codes(_reasons(tmp_path)) == [(fa.UPDATE_FAILED, 0)]
    health_seed.seed_rows(tmp_path, [{"ts": NOW - timedelta(seconds=30), "fw_version": "fw-v1.3.1"}])
    assert _reasons(tmp_path) == ()


# ---- order, severity and storage failures ------------------------------------


def test_several_reasons_come_in_priority_order_with_their_severity(tmp_path):
    _seed_days(tmp_path, [(3, 3900), (2, 3800), (1, 3700)])
    _frame(tmp_path)
    update_result.note_result(str(tmp_path), "rollback", "fw-v1.3.0", NOW.timestamp())
    health_seed.seed_event(tmp_path, NOW - timedelta(hours=1), history_diag.EVENT_CRASH, "a")
    health_seed.seed_event(
        tmp_path, NOW - timedelta(hours=2), history_diag.EVENT_FAILED_WAKE, "b")
    reasons = _reasons(tmp_path, last_checkin=NOW - timedelta(seconds=900), percent=10)
    assert [r.code for r in reasons] == [
        c for c in fa.PRIORITY if c not in (fa.NO_CONTACT, fa.NO_CONTACT_HOURS)]
    assert [r.severity for r in reasons] == ["error"] * 3 + ["warn"] * 3
    assert dict(_codes(reasons))[fa.MISSED] == 3


def test_an_unreadable_history_file_gives_no_reason(tmp_path):
    with open(history_db.history_db_path(str(tmp_path)), "wb") as fh:
        fh.write(b"not a database" * 100)
    assert _reasons(tmp_path, percent=5) == ()


def test_a_missing_history_file_gives_no_reason(tmp_path):
    assert _reasons(tmp_path, percent=5) == ()


def test_from_an_hour_of_silence_the_reason_counts_hours_not_missed_check_ins(tmp_path):
    """a frame waking every 5 minutes, silent for 23 h, reads "No contact for 23 h", not 276
    missed check-ins; under an hour the missed check-ins stay small and are counted"""
    _frame(tmp_path)
    minutes = NOW - timedelta(minutes=50)
    assert [r.code for r in _reasons(tmp_path, last_checkin=minutes)] == [fa.MISSED]
    hour = NOW - timedelta(minutes=61)
    assert _codes(_reasons(tmp_path, last_checkin=hour)) == [(fa.NO_CONTACT_HOURS, 1)]
