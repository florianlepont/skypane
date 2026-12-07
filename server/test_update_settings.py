# SPDX-License-Identifier: AGPL-3.0-only
"""Per-frame update settings: the update mode and the accepted version.

Every check asserts on values the loaders return or bytes on disk.
"""
import json
import os

import pytest

from server import device_config as dc
from server import update_settings as us

# A copy of the loader rules that shipped before the update keys existed,
# built from the normalisers that already existed. A release running these
# rules must still read a file that holds the new keys.
_PREVIOUS_RELEASE_KEYS = (
    "theme", "theme_arriving", "calendar_theme_id", "tracked_runway", "led_enabled",
    "quiet_hours_enabled", "quiet_hours_start", "quiet_hours_end", "wake_interval_s",
    "display_enabled", "timezone", "detection", "layout",
)


def _previous_release_load(path):
    with open(path) as fh:
        data = json.load(fh)
    from server import screen_layouts
    return {
        "theme": dc.normalise_theme_id(data.get("theme")),
        "theme_arriving": dc.normalise_theme_arriving(data.get("theme_arriving")),
        "calendar_theme_id": dc.normalise_calendar_theme_id(data.get("calendar_theme_id")),
        "tracked_runway": dc.normalise_runway_id(data.get("tracked_runway")),
        "led_enabled": dc.normalise_led_enabled(data.get("led_enabled")),
        "quiet_hours_enabled": dc.normalise_quiet_hours_enabled(data.get("quiet_hours_enabled")),
        "quiet_hours_start": dc.normalise_quiet_hours_time(data.get("quiet_hours_start"), dc.DEFAULT_QUIET_HOURS_START),
        "quiet_hours_end": dc.normalise_quiet_hours_time(data.get("quiet_hours_end"), dc.DEFAULT_QUIET_HOURS_END),
        "wake_interval_s": dc.normalise_wake_interval_s(data.get("wake_interval_s")),
        "display_enabled": dc.normalise_display_enabled(data.get("display_enabled")),
        "timezone": dc.normalise_timezone(data.get("timezone")),
        "detection": dc.normalise_detection(data.get("detection")),
        "layout": screen_layouts.normalise_layout_id(data.get("layout")),
    }


def _read(state_dir):
    with open(dc.device_config_path(state_dir), "rb") as fh:
        return fh.read()


def _write_raw(state_dir, doc):
    with open(dc.device_config_path(state_dir), "w") as fh:
        json.dump(doc, fh)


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


# --- load_device_config --------------------------------------------------


def test_a_missing_file_reads_as_automatic(tmp_path):
    cfg = dc.load_device_config(str(tmp_path))
    assert cfg["update_mode"] == "auto"
    assert cfg["update_accepted_version"] is None


def test_a_file_without_the_keys_reads_as_automatic(tmp_path):
    _write_raw(str(tmp_path), {"theme": "white"})
    cfg = dc.load_device_config(str(tmp_path))
    assert cfg["update_mode"] == "auto"
    assert cfg["update_accepted_version"] is None
    assert len(cfg) == 16


@pytest.mark.parametrize("raw", [b"", b"{not json", b"[1, 2]", b"\xff\xfe"])
def test_an_unreadable_file_reads_as_automatic(tmp_path, raw):
    with open(dc.device_config_path(str(tmp_path)), "wb") as fh:
        fh.write(raw)
    assert dc.load_device_config(str(tmp_path))["update_mode"] == "auto"


@pytest.mark.parametrize("stored", ["never", "AUTO", 3, ["ask"], {"a": 1}, True])
def test_an_unknown_stored_mode_reads_as_ask_me(tmp_path, stored):
    _write_raw(str(tmp_path), {"update_mode": stored})
    assert dc.load_device_config(str(tmp_path))["update_mode"] == "ask"


def test_an_explicit_stored_auto_reads_as_automatic(tmp_path):
    _write_raw(str(tmp_path), {"update_mode": "auto"})
    assert dc.load_device_config(str(tmp_path))["update_mode"] == "auto"


@pytest.mark.parametrize("stored", ["1.2", 7, None, ["fw-v1.2.0"], "fw-v1.2.0-" + "a" * 22])
def test_a_malformed_stored_accepted_version_reads_as_absent(tmp_path, stored):
    _write_raw(str(tmp_path), {"update_accepted_version": stored})
    assert dc.load_device_config(str(tmp_path))["update_accepted_version"] is None


def test_the_retired_postponement_key_never_reaches_a_caller(tmp_path):
    _write_raw(str(tmp_path), {"update_postponed": {"version": "fw-v1.2.0", "until": "2026-12-04T00:00:00+00:00"}})
    cfg = dc.load_device_config(str(tmp_path))
    assert "update_postponed" not in cfg


# --- save_device_config --------------------------------------------------


def test_ask_is_written_loaded_and_carried_forward(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, update_mode="ask")
    assert json.loads(_read(d))["update_mode"] == "ask"
    assert dc.load_device_config(d)["update_mode"] == "ask"
    dc.save_device_config(d, led_enabled=False)
    assert dc.load_device_config(d)["update_mode"] == "ask"


def test_saving_auto_removes_the_key(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, update_mode="ask")
    dc.save_device_config(d, update_mode="auto")
    assert "update_mode" not in json.loads(_read(d))
    assert dc.load_device_config(d)["update_mode"] == "auto"


def test_the_accepted_version_round_trips_and_clears(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, update_accepted_version="fw-v1.2.0")
    assert json.loads(_read(d))["update_accepted_version"] == "fw-v1.2.0"
    assert dc.load_device_config(d)["update_accepted_version"] == "fw-v1.2.0"
    dc.save_device_config(d, theme="black")
    assert dc.load_device_config(d)["update_accepted_version"] == "fw-v1.2.0"
    dc.save_device_config(d, update_accepted_version=dc.CLEAR_UPDATE_ACCEPTED)
    assert "update_accepted_version" not in json.loads(_read(d))
    assert dc.load_device_config(d)["update_accepted_version"] is None


def test_accepting_a_version_leaves_the_mode_alone(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, update_mode="ask")
    dc.save_device_config(d, update_accepted_version="fw-v1.2.0")
    cfg = dc.load_device_config(d)
    assert (cfg["update_mode"], cfg["update_accepted_version"]) == ("ask", "fw-v1.2.0")


@pytest.mark.parametrize("kwargs", [
    {"update_mode": "never"},
    {"update_mode": "AUTO"},
    {"update_mode": 1},
    {"update_accepted_version": "1.2"},
    {"update_accepted_version": ""},
    {"update_accepted_version": 7},
])
def test_an_invalid_value_raises_and_leaves_the_bytes_alone(tmp_path, kwargs):
    d = str(tmp_path)
    dc.save_device_config(d, update_mode="ask", update_accepted_version="fw-v1.0.1")
    before = _read(d)
    with pytest.raises(ValueError):
        dc.save_device_config(d, **kwargs)
    assert _read(d) == before


def test_there_is_no_postponement_keyword(tmp_path):
    with pytest.raises(TypeError):
        dc.save_device_config(str(tmp_path), update_postponed={"version": "fw-v1.2.0", "until": "x"})


def test_every_other_key_keeps_its_value_through_a_save_of_the_new_keys(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(
        d, theme="black", led_enabled=False, quiet_hours_enabled=True, quiet_hours_start="22:00",
        timezone="Europe/London", layout="a", tracked_runway="02-20", wake_interval_s=900)
    before = dc.load_device_config(d)
    dc.save_device_config(d, update_mode="ask", update_accepted_version="fw-v1.2.0")
    after = dc.load_device_config(d)
    for key in _PREVIOUS_RELEASE_KEYS:
        assert after[key] == before[key], key


# --- byte identity and previous-release compatibility ---------------------


_LEGACY_BYTES = (
    '{\n "theme": "black",\n "theme_arriving": null,\n "calendar_theme_id": null,\n'
    ' "tracked_runway": "3",\n "led_enabled": true,\n "quiet_hours_enabled": false,\n'
    ' "quiet_hours_start": "23:00",\n "quiet_hours_end": "07:00",\n "wake_interval_s": null,\n'
    ' "display_enabled": true\n}'
)


@pytest.mark.parametrize("kwargs", [
    {"led_enabled": True}, {"theme": "black"}, {"display_enabled": True},
])
def test_a_frame_with_no_update_setting_keeps_its_bytes(tmp_path, kwargs):
    d = str(tmp_path)
    with open(dc.device_config_path(d), "w") as fh:
        fh.write(_LEGACY_BYTES)
    dc.save_device_config(d, **kwargs)
    assert _read(d) == _LEGACY_BYTES.encode()


def test_no_update_key_appears_after_saving_other_fields(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, theme="black", timezone="Europe/London", detection={"mode": "position", "radius_km": 5})
    doc = json.loads(_read(d))
    assert not [key for key in doc if key.startswith("update_")]


def test_the_previous_release_reads_a_file_holding_the_new_keys(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, theme="black", led_enabled=False, layout="a")
    dc.save_device_config(d, update_mode="ask", update_accepted_version="fw-v1.2.0")
    on_disk = json.loads(_read(d))
    assert on_disk["update_mode"] == "ask"
    old = _previous_release_load(dc.device_config_path(d))
    assert set(old) == set(_PREVIOUS_RELEASE_KEYS)
    assert (old["theme"], old["led_enabled"], old["layout"]) == ("black", False, "a")
    current = dc.load_device_config(d)
    for key in _PREVIOUS_RELEASE_KEYS:
        assert old[key] == current[key], key


def test_a_save_by_the_previous_rules_drops_the_keys_and_the_frame_reads_as_automatic(tmp_path):
    d = str(tmp_path)
    dc.save_device_config(d, update_mode="ask", update_accepted_version="fw-v1.2.0")
    old = _previous_release_load(dc.device_config_path(d))
    with open(dc.device_config_path(d), "w") as fh:
        json.dump(old, fh, indent=1)
    cfg = dc.load_device_config(d)
    assert cfg["update_mode"] == "auto"
    assert cfg["update_accepted_version"] is None


def test_concurrent_saves_of_different_fields_keep_both(tmp_path):
    import threading
    d = str(tmp_path)
    errors = []

    def save(**kwargs):
        try:
            dc.save_device_config(d, **kwargs)
        except Exception as exc:  # pragma: no cover - failure path of the assertion below
            errors.append(exc)

    threads = [
        threading.Thread(target=save, kwargs={"update_mode": "ask"}),
        threading.Thread(target=save, kwargs={"update_accepted_version": "fw-v1.2.0"}),
        threading.Thread(target=save, kwargs={"led_enabled": False}),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    cfg = dc.load_device_config(d)
    assert (cfg["update_mode"], cfg["update_accepted_version"], cfg["led_enabled"]) == ("ask", "fw-v1.2.0", False)
    assert os.path.exists(dc.device_config_path(d))
