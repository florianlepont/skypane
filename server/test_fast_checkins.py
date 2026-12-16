# SPDX-License-Identifier: AGPL-3.0-only
"""The reactive window (`server.fast_checkins`): a visit or an action arms
it, the frame's next check-in starts it, a new arming restarts it at the
following check-in, an arming no check-in picks up in time is dropped, and
the window ends after its length."""
import json
import os

from server import device_policy, fast_checkins

NOW = 1_800_000_000
FAST = fast_checkins.FAST_SLEEP_S
WINDOW = fast_checkins.FAST_WINDOW_S
TTL = fast_checkins.ARM_TTL_S


def _sleep(state_dir, now, sleep_s=300):
    return fast_checkins.window_sleep_s(state_dir, sleep_s, now)


def test_the_numbers_are_the_owners():
    assert (FAST, WINDOW, TTL) == (15, 600, 900)
    assert device_policy.DISPLAY_OFF_SLEEP_S == 900


def test_nothing_armed_keeps_the_cadence(tmp_path):
    assert _sleep(str(tmp_path), NOW) == 300
    assert not os.path.exists(os.path.join(str(tmp_path), fast_checkins.FILENAME))
    assert fast_checkins.fast_until(str(tmp_path), NOW) is None


def test_an_arming_starts_the_window_at_the_next_check_in(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    # The check-in comes 4 minutes later: the 10 minutes start there.
    assert _sleep(d, NOW + 240) == FAST
    assert _sleep(d, NOW + 240 + WINDOW - 1) == FAST
    assert _sleep(d, NOW + 240 + WINDOW) == 300


def test_a_check_in_without_a_new_arming_does_not_restart_the_window(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    assert _sleep(d, NOW + 10) == FAST
    for t in range(NOW + 25, NOW + 10 + WINDOW, 30):
        assert _sleep(d, t) == FAST
    assert _sleep(d, NOW + 10 + WINDOW) == 300


def test_a_new_arming_restarts_the_open_window_at_the_next_check_in(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    assert _sleep(d, NOW + 10) == FAST
    fast_checkins.arm(d, NOW + 500)
    assert _sleep(d, NOW + 510) == FAST
    # The window now runs from NOW + 510.
    assert _sleep(d, NOW + 510 + WINDOW - 1) == FAST
    assert _sleep(d, NOW + 510 + WINDOW) == 300


def test_an_arming_no_check_in_picks_up_in_time_is_dropped(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    assert _sleep(d, NOW + TTL + 1) == 300
    assert _sleep(d, NOW + TTL + 30) == 300


def test_a_shorter_cadence_is_never_lengthened(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    assert _sleep(d, NOW + 1, sleep_s=10) == 10


def test_an_unreadable_file_counts_as_nothing_armed(tmp_path):
    d = str(tmp_path)
    with open(os.path.join(d, fast_checkins.FILENAME), "w") as fh:
        fh.write("not json")
    assert _sleep(d, NOW) == 300
    with open(os.path.join(d, fast_checkins.FILENAME), "w") as fh:
        json.dump({"armed_at": True, "from": "x"}, fh)
    assert _sleep(d, NOW) == 300
    fast_checkins.arm(d, NOW)
    assert _sleep(d, NOW + 1) == FAST


def test_fast_until_covers_the_wait_then_the_window(tmp_path):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)
    assert fast_checkins.fast_until(d, NOW + 1) == NOW + TTL
    _sleep(d, NOW + 100)
    assert fast_checkins.fast_until(d, NOW + 101) == NOW + 100 + WINDOW
    assert fast_checkins.fast_until(d, NOW + 100 + WINDOW) is None


def test_a_write_failure_costs_only_the_fast_check_ins(tmp_path, monkeypatch):
    d = str(tmp_path)
    fast_checkins.arm(d, NOW)

    def refuse(*_args, **_kwargs):
        raise OSError("read-only")
    monkeypatch.setattr(fast_checkins.atomic_io, "atomic_write", refuse)
    assert _sleep(d, NOW + 1) == 300
