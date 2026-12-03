# SPDX-License-Identifier: AGPL-3.0-only
"""Per-frame update settings: the update mode and the accepted version.

Every check asserts on values the loaders return or bytes on disk.
"""
import pytest

from server import update_settings as us

# --- normalisers ---------------------------------------------------------


@pytest.mark.parametrize("value, expected", [
    (None, "auto"), ("auto", "auto"), ("ask", "ask"),
    ("AUTO", "ask"), ("", "ask"), ("never", "ask"), (1, "ask"), (["auto"], "ask"), (True, "ask"),
])
def test_update_mode_reads_unknown_values_as_ask_me(value, expected):
    assert us.normalise_update_mode(value) == expected


@pytest.mark.parametrize("value, expected", [
    ("fw-v1.2.0", "fw-v1.2.0"),
    ("fw-v1.2.0-bench1", "fw-v1.2.0-bench1"),
    ("fw-v1.2.0-" + "a" * 22, None),
    ("1.2", None), ("", None), (None, None), (7, None), (["fw-v1.2.0"], None),
])
def test_accepted_version_keeps_only_a_well_formed_release_tag(value, expected):
    assert us.normalise_accepted_version(value) == expected


def test_a_version_longer_than_the_firmware_field_is_not_kept():
    assert len("fw-v1.2.0-" + "a" * 22) == 32
    assert us.normalise_accepted_version("fw-v1.2.0-" + "a" * 22) is None


def test_the_modes_tuple_lists_both_modes():
    assert us.UPDATE_MODES == (us.UPDATE_MODE_AUTO, us.UPDATE_MODE_ASK) == ("auto", "ask")


# --- offer_settings ------------------------------------------------------


def _epoch(hour, minute=0):
    """Epoch seconds of 2026-06-15 at the given UTC time (Paris is UTC+2 then)."""
    from datetime import datetime, timezone
    return datetime(2026, 6, 15, hour, minute, tzinfo=timezone.utc).timestamp()


def test_an_empty_config_offers_automatic_settings():
    got = us.offer_settings({}, _epoch(12))
    assert got == us.OfferSettings(mode="auto", accepted_version=None, in_quiet_hours=False)


def test_offer_settings_carries_mode_and_accepted_version():
    cfg = {"update_mode": "ask", "update_accepted_version": "fw-v1.2.0"}
    got = us.offer_settings(cfg, _epoch(12))
    assert got.mode == "ask"
    assert got.accepted_version == "fw-v1.2.0"


def test_offer_settings_normalises_hostile_values():
    cfg = {"update_mode": "never", "update_accepted_version": "1.2"}
    got = us.offer_settings(cfg, _epoch(12))
    assert got.mode == "ask"
    assert got.accepted_version is None


def test_offer_settings_flags_the_frames_quiet_hours():
    cfg = {"quiet_hours_enabled": True, "quiet_hours_start": "23:00", "quiet_hours_end": "07:00"}
    # 23:30 UTC is 01:30 in Paris: inside the window; 12:00 UTC is 14:00: outside.
    assert us.offer_settings(cfg, _epoch(23, 30)).in_quiet_hours is True
    assert us.offer_settings(cfg, _epoch(12)).in_quiet_hours is False


def test_quiet_hours_follow_the_frames_own_zone():
    cfg = {"quiet_hours_enabled": True, "quiet_hours_start": "23:00", "quiet_hours_end": "07:00",
           "timezone": "America/New_York"}
    # 03:00 UTC on 2026-06-15 is 23:00 the evening before in New York.
    assert us.offer_settings(cfg, _epoch(3)).in_quiet_hours is True
    assert us.offer_settings(cfg, _epoch(12)).in_quiet_hours is False


def test_disabled_quiet_hours_never_flag():
    cfg = {"quiet_hours_enabled": False, "quiet_hours_start": "00:00", "quiet_hours_end": "23:59"}
    assert us.offer_settings(cfg, _epoch(12)).in_quiet_hours is False


@pytest.mark.parametrize("now", [None, "x", float("nan"), 1e30])
def test_offer_settings_is_total_for_a_hostile_clock(now):
    cfg = {"quiet_hours_enabled": True}
    assert us.offer_settings(cfg, now).in_quiet_hours is False
