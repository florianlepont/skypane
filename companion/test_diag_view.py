# SPDX-License-Identifier: AGPL-3.0-only
"""The read model of a frame's diagnostics: the four states, the 90-day
horizon, the healthy report, a history file that cannot be read, and the
size formatters."""
import pytest

import diag_seed
from companion import diag_view

NOW = "2026-12-02T12:00:00+00:00"
RECENT = "2026-12-02T11:00:00+00:00"
OLD = "2026-08-24T11:00:00+00:00"  # 100 days before NOW


def test_reported_carries_every_value_of_the_newest_report(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, diag_seed.CRASH_HEADER)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.REPORTED
    assert diag.last_report_ts == RECENT
    assert diag.crash_stage == "wifi"
    assert (diag.reset_reason, diag.reset_reason_name) == (4, "panic")
    assert diag.reset_count == 3
    assert (diag.heap_min, diag.psram_min) == (40960, 6291456)
    assert (diag.wifi_reason, diag.wifi_reason_name) == (201, "no-ap-found")
    assert diag.wifi_channel == 6
    assert (diag.panel_busy, diag.panel_driver) == (2, 1)
    assert [(w.step, w.backoff) for w in diag.failed_wakes] == [
        ("wifi", 3), ("http", 1)]


def test_the_newest_report_wins(tmp_path):
    diag_seed.seed_report(
        tmp_path, "2026-12-01T10:00:00+00:00", diag_seed.CRASH_HEADER)
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.last_report_ts == RECENT
    assert diag.crash_stage is None


def test_failed_wakes_are_newest_first_and_at_most_four(tmp_path):
    for day in range(1, 5):
        ring = "v=1;fw=wifi:%d,http:%d" % (day, day)
        diag_seed.seed_report(
            tmp_path, "2026-11-%02dT10:00:00+00:00" % (day + 10), ring,
            battery_mv=3800 + day)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert len(diag.failed_wakes) == 4
    assert [(w.step, w.backoff) for w in diag.failed_wakes] == [
        ("http", 4), ("wifi", 4), ("http", 3), ("wifi", 3)]


def test_not_reported_for_a_frame_that_never_sent_the_header(tmp_path):
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.NOT_REPORTED
    assert diag.last_report_ts is None
    assert diag.failed_wakes == ()
    assert diag.refused_count == 0


def test_a_report_that_only_carries_the_ring_is_reported(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;fw=wifi:2")
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.REPORTED
    assert diag.last_report_ts == RECENT
    assert [(w.step, w.backoff) for w in diag.failed_wakes] == [("wifi", 2)]


def test_not_reported_when_the_rows_carry_no_diagnostics(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, None)
    assert diag_view.read_admin_diag(
        str(tmp_path), NOW).state == diag_view.NOT_REPORTED


def test_refused_counts_the_dropped_headers_and_dates_the_last(tmp_path):
    diag_seed.seed_refused(tmp_path, "2026-12-02T09:00:00+00:00")
    diag_seed.seed_refused(tmp_path, RECENT, battery_mv=3801)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.REFUSED
    assert diag.refused_count == 2
    assert diag.refused_last_ts == RECENT
    assert diag.last_report_ts is None


def test_a_valid_report_outranks_earlier_refusals(tmp_path):
    diag_seed.seed_refused(tmp_path, "2026-12-02T09:00:00+00:00")
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    assert diag_view.read_admin_diag(
        str(tmp_path), NOW).state == diag_view.REPORTED


def test_horizon_ignores_a_report_older_than_ninety_days(tmp_path):
    diag_seed.seed_report(tmp_path, OLD, diag_seed.CRASH_HEADER)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.NOT_REPORTED
    assert diag.crash_stage is None
    assert diag.failed_wakes == ()


def test_horizon_keeps_a_report_just_inside_ninety_days(tmp_path):
    diag_seed.seed_report(
        tmp_path, "2026-09-03T12:00:00+00:00", diag_seed.CRASH_HEADER)
    assert diag_view.read_admin_diag(
        str(tmp_path), NOW).state == diag_view.REPORTED


def test_horizon_applies_to_the_events_of_a_recent_report(tmp_path):
    diag_seed.seed_report(tmp_path, OLD, "v=1;fw=wifi:9")
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.REPORTED
    assert diag.failed_wakes == ()


def test_horizon_ignores_an_old_refusal(tmp_path):
    diag_seed.seed_refused(tmp_path, OLD)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.NOT_REPORTED
    assert diag.refused_count == 0


def test_a_healthy_report_has_no_crash_no_wifi_reason_no_channel(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, diag_seed.HEALTHY_HEADER)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.REPORTED
    assert diag.crash_stage is None
    assert (diag.wifi_reason, diag.wifi_channel) == (None, None)
    assert (diag.panel_busy, diag.panel_driver) == (0, 0)
    assert diag.reset_reason_name == "deep-sleep"


def test_an_unlisted_reset_reason_keeps_its_bare_number(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;cs=boot;rr=31;rc=1")
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert (diag.reset_reason, diag.reset_reason_name) == (31, "31")


def test_unavailable_when_the_history_file_cannot_be_read(tmp_path):
    (tmp_path / "history.db").write_bytes(b"this is not a database" * 64)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    assert diag.state == diag_view.UNAVAILABLE
    assert diag.failed_wakes == ()


def test_unavailable_when_the_state_directory_cannot_be_opened(tmp_path):
    blocker = tmp_path / "state"
    blocker.write_text("a file where the directory should be")
    diag = diag_view.read_admin_diag(str(blocker), NOW)
    assert diag.state == diag_view.UNAVAILABLE


@pytest.mark.parametrize("header", (
    diag_seed.CRASH_HEADER, diag_seed.HEALTHY_HEADER, "v=1;fw=wifi:1"))
def test_no_returned_text_holds_markup(tmp_path, header):
    diag_seed.seed_report(tmp_path, RECENT, header)
    diag = diag_view.read_admin_diag(str(tmp_path), NOW)
    texts = [
        str(value) for value in diag
        if not isinstance(value, tuple)] + [
        str(item) for wake in diag.failed_wakes for item in wake]
    assert not [text for text in texts if "<" in text or ">" in text]


@pytest.mark.parametrize("value,english,french", (
    (61440, "60 KB", "60\u00a0Ko"),
    (7340032, "7.0 MB", "7,0\u00a0Mo"),
    (0, "0 KB", "0\u00a0Ko"),
    (1023, "1 KB", "1\u00a0Ko"),
    (1048576, "1.0 MB", "1,0\u00a0Mo"),
    (33554432, "32.0 MB", "32,0\u00a0Mo"),
))
def test_format_bytes(value, english, french):
    assert diag_view.format_bytes(value) == english
    assert diag_view.format_bytes(value, "fr") == french


def test_format_bytes_of_nothing_is_empty():
    assert diag_view.format_bytes(None) == ""
    assert diag_view.format_bytes(None, "fr") == ""
