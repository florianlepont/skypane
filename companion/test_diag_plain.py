# SPDX-License-Identifier: AGPL-3.0-only
"""The plain-language state of a frame: which of four fixed states, if any,
the last three days of its diagnostics justify. Priority, the window, a
healthy or missing report, an unreadable history, and the fixed texts."""
import re

import pytest

import diag_seed
from companion import diag_plain, i18n

NOW = "2026-12-02T12:00:00+00:00"
RECENT = "2026-12-02T10:00:00+00:00"
TWO_DAYS = "2026-11-30T13:00:00+00:00"
FOUR_DAYS = "2026-11-28T11:00:00+00:00"

PANIC_CRASH = "v=1;cs=wifi;rr=4;rc=1"
BROWNOUT_CRASH = "v=1;cs=boot;rr=9;rc=1"


def _state(tmp_path):
    return diag_plain.plain_state(str(tmp_path), NOW)


def _key(tmp_path):
    state = _state(tmp_path)
    return None if state is None else state.key


def test_a_panic_crash_in_the_window_is_restarted(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, PANIC_CRASH)
    assert _key(tmp_path) == "restarted"


@pytest.mark.parametrize("reason", (4, 5, 6, 7, 15))
def test_every_unexpected_reset_reason_is_restarted(tmp_path, reason):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;cs=http;rr=%d;rc=1" % reason)
    assert _key(tmp_path) == "restarted"


def test_the_newest_report_alone_can_carry_an_unexpected_reset(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;cs=none;rr=4;rc=2")
    assert _key(tmp_path) == "restarted"


def test_a_crash_event_keeps_counting_after_a_healthy_report(tmp_path):
    diag_seed.seed_report(tmp_path, TWO_DAYS, PANIC_CRASH)
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    assert _key(tmp_path) == "restarted"


def test_window_a_crash_four_days_old_is_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, FOUR_DAYS, PANIC_CRASH)
    assert _state(tmp_path) is None


def test_window_edge_is_three_days(tmp_path):
    diag_seed.seed_report(tmp_path, "2026-11-29T12:00:01+00:00", PANIC_CRASH)
    assert _key(tmp_path) == "restarted"
    other = tmp_path / "other"
    other.mkdir()
    diag_seed.seed_report(other, "2026-11-29T11:59:59+00:00", PANIC_CRASH)
    assert _state(other) is None


def test_window_evidence_older_than_three_days_never_wins(tmp_path):
    diag_seed.seed_report(tmp_path, FOUR_DAYS, PANIC_CRASH)
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=15;ch=6", battery_mv=3801)
    assert _key(tmp_path) == "wifi"


@pytest.mark.parametrize("reason", (9, 14))
def test_a_brownout_or_power_glitch_is_power(tmp_path, reason):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;cs=boot;rr=%d;rc=1" % reason)
    assert _key(tmp_path) == "power"


def test_priority_panic_and_brownout_together_is_restarted(tmp_path):
    diag_seed.seed_report(tmp_path, TWO_DAYS, BROWNOUT_CRASH)
    diag_seed.seed_report(tmp_path, RECENT, PANIC_CRASH, battery_mv=3801)
    assert _key(tmp_path) == "restarted"


def test_priority_power_beats_wifi_and_screen(tmp_path):
    diag_seed.seed_report(
        tmp_path, RECENT, "v=1;cs=boot;rr=9;rc=1;wr=15;ch=1;pb=2")
    assert _key(tmp_path) == "power"


def test_priority_wifi_beats_screen(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=15;ch=1;pb=2;pd=3")
    assert _key(tmp_path) == "wifi"


def test_priority_unexpected_reset_beats_everything(tmp_path):
    diag_seed.seed_report(
        tmp_path, RECENT, "v=1;cs=wifi;rr=4;rc=1;wr=15;ch=1;pb=2;fw=wifi:1")
    assert _key(tmp_path) == "restarted"


def test_wifi_handshake_timeout_in_the_newest_report_is_wifi(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=15;ch=11")
    assert _key(tmp_path) == "wifi"


@pytest.mark.parametrize("reason", (2, 15, 200, 201, 205, 210, 211, 212))
def test_every_association_failure_is_wifi(tmp_path, reason):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=%d;ch=1" % reason)
    assert _key(tmp_path) == "wifi"


def test_wifi_reason_zero_is_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=0;ch=0")
    assert _state(tmp_path) is None


def test_a_normal_wifi_leave_is_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;wr=8;ch=6")
    assert _state(tmp_path) is None


def test_the_wifi_reason_of_an_older_report_is_not_the_newest(tmp_path):
    diag_seed.seed_report(tmp_path, TWO_DAYS, "v=1;wr=15;ch=6")
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    assert _state(tmp_path) is None


def test_a_failed_wake_at_the_wifi_step_is_wifi(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;fw=wifi:2")
    assert _key(tmp_path) == "wifi"


def test_a_failed_wake_event_outlives_a_healthy_newest_report(tmp_path):
    diag_seed.seed_report(tmp_path, TWO_DAYS, "v=1;fw=wifi:2")
    diag_seed.seed_report(
        tmp_path, RECENT, diag_seed.HEALTHY_HEADER, battery_mv=3801)
    assert _key(tmp_path) == "wifi"


def test_a_failed_wake_at_another_step_alone_is_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;fw=http:1,download:2")
    assert _state(tmp_path) is None


def test_a_failed_wake_at_the_wifi_step_past_the_window_is_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, FOUR_DAYS, "v=1;fw=wifi:2")
    assert _state(tmp_path) is None


@pytest.mark.parametrize("counters", ("pb=1;pd=0", "pb=0;pd=1", "pb=5;pd=7"))
def test_a_panel_counter_above_zero_is_screen(tmp_path, counters):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;" + counters)
    assert _key(tmp_path) == "screen"


def test_zero_panel_counters_are_nothing(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;pb=0;pd=0")
    assert _state(tmp_path) is None


def test_calm_no_report_at_all(tmp_path):
    assert _state(tmp_path) is None


def test_calm_a_healthy_report(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, diag_seed.HEALTHY_HEADER)
    assert _state(tmp_path) is None


def test_calm_a_healthy_report_with_a_normal_restart_reason(tmp_path):
    diag_seed.seed_report(tmp_path, RECENT, "v=1;cs=none;rr=1;rc=0;wr=0;ch=0")
    assert _state(tmp_path) is None


def test_calm_a_refused_header_only(tmp_path):
    diag_seed.seed_refused(tmp_path, RECENT)
    assert _state(tmp_path) is None


def test_calm_an_unreadable_history_never_raises(tmp_path):
    (tmp_path / "history.db").write_bytes(b"this is not a database" * 64)
    assert _state(tmp_path) is None


def test_calm_a_state_directory_that_is_a_file_never_raises(tmp_path):
    blocker = tmp_path / "state"
    blocker.write_text("a file where the directory should be")
    assert diag_plain.plain_state(str(blocker), NOW) is None


@pytest.mark.parametrize("now", ("", "not a date", None))
def test_calm_an_unreadable_clock_never_raises(tmp_path, now):
    diag_seed.seed_report(tmp_path, RECENT, PANIC_CRASH)
    diag_plain.plain_state(str(tmp_path), now)


_FORBIDDEN_WORDS = (
    "admin", "administrator", "administrateur", "code", "channel", "canal",
    "heap", "memory", "mémoire", "diag")


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("header,key", (
    (PANIC_CRASH, "restarted"), (BROWNOUT_CRASH, "power"),
    ("v=1;wr=15;ch=6", "wifi"), ("v=1;pb=1", "screen")))
def test_fixed_text_has_no_digit_and_no_technical_word(tmp_path, header, key, lang):
    diag_seed.seed_report(tmp_path, RECENT, header)
    state = _state(tmp_path)
    assert state.key == key
    for text in (state.sentence, state.tip):
        shown = i18n.t_lang(text, lang)
        assert shown
        assert not re.search(r"\d", shown), shown
        for word in _FORBIDDEN_WORDS:
            assert word not in shown.lower(), (shown, word)


def test_the_sentences_are_the_fixed_messages_of_the_design(tmp_path):
    expected = {
        PANIC_CRASH: (
            "Your frame restarted unexpectedly in the last few days.",
            "It usually recovers on its own."),
        BROWNOUT_CRASH: (
            "Your frame's power dipped and it restarted in the last few days.",
            "Check that its battery is charged or its cable is firmly plugged in."),
        "v=1;wr=15;ch=6": (
            "Your frame had trouble joining your Wi-Fi network in the last few days.",
            "Check that your router is on and that the Wi-Fi password has not changed."),
        "v=1;pb=1": (
            "Your frame's screen reported a problem while refreshing.",
            "It usually recovers on its own."),
    }
    for index, (header, (sentence, tip)) in enumerate(expected.items()):
        directory = tmp_path / str(index)
        directory.mkdir()
        diag_seed.seed_report(directory, RECENT, header)
        state = _state(directory)
        assert (str(state.sentence), str(state.tip)) == (sentence, tip)


def test_no_value_from_the_data_reaches_the_returned_state(tmp_path):
    diag_seed.seed_report(
        tmp_path, RECENT,
        "v=1;cs=wifi;rr=4;rc=37;hi=41234;hp=7340031;wr=204;ch=11;pb=2;pd=1;"
        "fw=blit:53")
    state = _state(tmp_path)
    text = " ".join((state.key, str(state.sentence), str(state.tip)))
    for value in ("41234", "7340031", "204", "37", "11", "blit", "wifi", "panic"):
        assert value not in text.replace("Wi-Fi", "")
