# SPDX-License-Identifier: AGPL-3.0-only
"""The pure redraw-period rules: which saved values are valid, when a period
is in force, what counts as a render input, and how a queued detection ages.
"""
import json
import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.device_config as device_config  # noqa: E402
import server.redraw_policy as redraw_policy  # noqa: E402

CHOICES = (900, 1800, 3600, 7200, 10800, 21600, 43200)
DEBUG_CHOICES = (120, 300)


def test_the_offered_choices_are_the_owner_list():
    assert redraw_policy.REDRAW_INTERVAL_CHOICES_S == CHOICES
    assert redraw_policy.DEBUG_REDRAW_INTERVAL_CHOICES_S == DEBUG_CHOICES
    assert redraw_policy.ALL_REDRAW_INTERVAL_CHOICES_S == DEBUG_CHOICES + CHOICES
    assert redraw_policy.REDRAW_INTERVAL_MIN_S == 120
    assert redraw_policy.REDRAW_INTERVAL_MAX_S == 12 * 3600


@pytest.mark.parametrize("value", CHOICES + DEBUG_CHOICES)
def test_every_listed_choice_is_valid(value):
    assert redraw_policy.normalise_period_s(value) == value


@pytest.mark.parametrize("value", [
    None, 0, 119, 121, 299, 301, 1000, 43201, 86400, -900, True, False, 900.0, "900", [900], {"s": 900},
    float("nan"), float("inf"), 10 ** 30])
def test_anything_else_is_not_a_period(value):
    assert redraw_policy.normalise_period_s(value) is None


def test_a_period_longer_than_the_check_interval_is_active():
    assert redraw_policy.active_period_s(3600, 300) == 3600


@pytest.mark.parametrize("check", [3600, 7200, 43200])
def test_a_period_not_longer_than_the_check_interval_changes_nothing(check):
    assert redraw_policy.active_period_s(3600, check) is None


@pytest.mark.parametrize("check", [None, 0, -5, True, "300", 300.5])
def test_an_unknown_check_interval_leaves_the_period_off(check):
    assert redraw_policy.active_period_s(3600, check) is None


def test_the_default_period_is_fifteen_minutes_and_is_one_of_the_choices():
    assert redraw_policy.DEFAULT_REDRAW_INTERVAL_S == 900
    assert redraw_policy.DEFAULT_REDRAW_INTERVAL_S in redraw_policy.REDRAW_INTERVAL_CHOICES_S


@pytest.mark.parametrize("saved", [None, 1000, 0, True, "900", 12.5])
def test_a_missing_or_unlisted_saved_period_means_the_default(saved):
    assert redraw_policy.effective_period_s(saved) == 900


@pytest.mark.parametrize("saved", CHOICES)
def test_a_listed_saved_period_is_kept(saved):
    assert redraw_policy.effective_period_s(saved) == saved


def test_no_saved_period_holds_the_picture_for_the_default_when_checks_are_faster():
    assert redraw_policy.active_period_s(None, 300) == 900
    assert redraw_policy.active_period_s(1000, 300) == 900


@pytest.mark.parametrize("check", [900, 1800, 43200])
def test_the_default_changes_nothing_for_a_frame_checking_no_faster_than_it(check):
    assert redraw_policy.active_period_s(None, check) is None


def test_the_default_is_not_active_while_the_check_interval_is_unknown():
    assert redraw_policy.active_period_s(None, None) is None


BASE_CFG = {
    "theme": "classic", "theme_arriving": None, "calendar_theme_id": "",
    "tracked_runway": "3", "timezone": "Europe/Paris", "detection": None, "layout": "b",
    "led_enabled": True, "update_mode": "auto", "wake_interval_s": 300,
    "quiet_hours_enabled": False, "quiet_hours_start": "23:00", "quiet_hours_end": "07:00",
    "display_enabled": True, "update_accepted_version": None, "redraw_interval_s": 3600,
}


def signature(**changes):
    return redraw_policy.settings_signature(dict(BASE_CFG, **changes))


@pytest.mark.parametrize("changes", [
    {"theme": "other"},
    {"theme_arriving": "other"},
    {"calendar_theme_id": "holiday"},
    {"tracked_runway": "06-24"},
    {"timezone": "Europe/Lisbon"},
    {"detection": {"mode": "position", "radius_km": 5}},
    {"layout": "c"},
])
def test_a_render_input_changes_the_signature(changes):
    assert signature(**changes) != signature()


@pytest.mark.parametrize("changes", [
    {"led_enabled": False},
    {"update_mode": "ask"},
    {"update_accepted_version": "v1.2.3"},
    {"wake_interval_s": 900},
    {"quiet_hours_enabled": True, "quiet_hours_start": "22:00"},
    {"display_enabled": False},
    {"redraw_interval_s": 7200},
    {"display_mode": "photo"},
])
def test_an_input_that_is_not_drawn_leaves_the_signature(changes):
    assert signature(**changes) == signature()


def test_the_signature_is_stable_and_order_free():
    detection_a = {"mode": "runway", "airport": "LFPO", "runway": "07/25"}
    detection_b = {"runway": "07/25", "airport": "LFPO", "mode": "runway"}
    assert signature(detection=detection_a) == signature(detection=detection_b)
    assert signature() == signature()
    assert len(signature()) == 64


def test_extra_inputs_such_as_display_rules_change_the_signature():
    plain = redraw_policy.settings_signature(BASE_CFG)
    ruled = redraw_policy.settings_signature(BASE_CFG, {"colour_rules": {"airline": {"AFR": "red"}}})
    assert plain != ruled
    again = redraw_policy.settings_signature(BASE_CFG, {"colour_rules": {"airline": {"AFR": "red"}}})
    assert ruled == again


def test_the_signature_reads_only_the_render_keys_of_a_real_config(tmp_path):
    state_dir = str(tmp_path)
    before = redraw_policy.settings_signature(device_config.load_device_config(state_dir))
    device_config.save_device_config(state_dir, led_enabled=False, update_mode="ask")
    assert redraw_policy.settings_signature(device_config.load_device_config(state_dir)) == before
    device_config.save_device_config(state_dir, layout="c")
    assert redraw_policy.settings_signature(device_config.load_device_config(state_dir)) != before


def test_the_display_mode_is_not_a_render_input():
    """A deploy that teaches the loader the display mode must not release
    every frame's redraw hold, so the key stays out of the render inputs."""
    assert "display_mode" not in redraw_policy.RENDER_INPUT_KEYS


@pytest.mark.parametrize("raw", [
    BASE_CFG,
    {},
    {"theme": "black", "tracked_runway": "02-20", "layout": "c", "redraw_interval_s": 900},
    dict(BASE_CFG, display_mode="photo"),
])
def test_loading_a_stored_config_keeps_its_signature(tmp_path, raw):
    """The signature of a loaded config is the one it had before the loader
    returned a display mode, and a stored "photo" changes nothing."""
    state_dir = str(tmp_path)
    with open(device_config.device_config_path(state_dir), "w") as handle:
        json.dump(raw, handle)
    loaded = device_config.load_device_config(state_dir)
    without = {key: value for key, value in loaded.items() if key != "display_mode"}
    assert redraw_policy.settings_signature(loaded) == redraw_policy.settings_signature(without)
    assert redraw_policy.settings_signature(dict(loaded, display_mode="photo")) == (
        redraw_policy.settings_signature(without))


def test_a_saved_file_and_its_load_have_the_same_signature(tmp_path):
    state_dir = str(tmp_path)
    device_config.save_device_config(
        state_dir, theme="black", tracked_runway="02-20", layout="c", redraw_interval_s=900,
        timezone="Europe/Lisbon")
    with open(device_config.device_config_path(state_dir)) as handle:
        raw = json.load(handle)
    assert "display_mode" not in raw
    loaded = device_config.load_device_config(state_dir)
    assert redraw_policy.settings_signature(loaded) == redraw_policy.settings_signature(raw)


@pytest.mark.parametrize("stored,expected", [
    (None, True), ("", True), (5, True), ("abc", True),
])
def test_a_missing_or_foreign_stored_signature_counts_as_changed(stored, expected):
    assert redraw_policy.settings_changed(stored, signature()) is expected


def test_the_same_signature_is_not_a_change():
    assert redraw_policy.settings_changed(signature(), signature()) is False
    assert redraw_policy.settings_changed(signature(), signature(theme="other")) is True


def test_a_queued_detection_ages_from_first_sight_without_a_period():
    entry = {"first_seen": 100.0, "last_seen": 900.0}
    assert redraw_policy.pending_age_s(entry, 1000.0, False) == 900.0


def test_a_queued_detection_ages_from_last_sight_while_a_period_holds():
    entry = {"first_seen": 100.0, "last_seen": 900.0}
    assert redraw_policy.pending_age_s(entry, 1000.0, True) == 100.0


def test_an_entry_without_last_sight_ages_from_first_sight():
    assert redraw_policy.pending_age_s({"first_seen": 100.0}, 1000.0, True) == 900.0


NOW = 1_000_000.0
DAY = 24 * 3600


def test_a_debug_period_is_honoured_until_its_deadline_then_the_default_applies():
    deadline = redraw_policy.debug_deadline_s(NOW)
    assert deadline == NOW + DAY
    assert redraw_policy.effective_period_s(120, deadline, NOW) == 120
    assert redraw_policy.effective_period_s(300, deadline, deadline - 1) == 300
    assert redraw_policy.effective_period_s(300, deadline, deadline) == 900
    assert redraw_policy.effective_period_s(120, deadline, deadline + 5) == 900


@pytest.mark.parametrize("deadline", [None, 0, -5, True, "x", float("nan"), float("inf")])
def test_a_debug_period_without_a_usable_deadline_is_not_honoured(deadline):
    assert redraw_policy.effective_period_s(120, deadline, NOW) == 900


def test_a_debug_period_without_a_clock_reading_is_not_honoured():
    assert redraw_policy.effective_period_s(120, NOW + DAY, None) == 900


def test_a_normal_period_never_expires():
    assert redraw_policy.effective_period_s(3600, None, NOW) == 3600
    assert redraw_policy.effective_period_s(3600, NOW - 1, NOW) == 3600


def test_an_expired_debug_period_holds_the_picture_for_the_default():
    assert redraw_policy.active_period_s(120, 60, NOW + DAY, NOW) == 120
    assert redraw_policy.active_period_s(120, 60, NOW - 1, NOW) == 900


def test_a_debug_period_not_longer_than_the_check_interval_changes_nothing():
    assert redraw_policy.active_period_s(120, 900, NOW + DAY, NOW) is None
