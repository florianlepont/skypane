# SPDX-License-Identifier: AGPL-3.0-only
"""The band drawn on a packed panel after a Wi-Fi setup (server/wifi_band.py)."""
import dataclasses

import pytest

from server import hardware, panel_format, wifi_band, wifi_setup_result

EE04 = hardware.REGISTRY["seeed-ee04-7in3-spectra6"]
EE02 = hardware.REGISTRY[hardware.LEGACY_KEY]


def _white(profile):
    return bytes([panel_format.WHITE << 4 | panel_format.WHITE]) * (
        profile.width // 2 * profile.height)


def _nibbles(panel, profile, y):
    row = panel[y * profile.width // 2:(y + 1) * profile.width // 2]
    return [n for b in row for n in (b >> 4, b & 0xF)]


@pytest.mark.parametrize("profile", [EE04, EE02])
def test_the_band_sits_at_the_bottom_of_the_window_only(profile):
    out = wifi_band.apply(_white(profile), profile, wifi_setup_result.REFUSED, "fr")
    window = profile.visible_window or hardware.VisibleWindow(0, 0, profile.width, profile.height)
    bottom = window.y + window.height - 1
    row = _nibbles(out, profile, bottom)
    assert row[window.x + 2] == panel_format.RED
    assert set(row[:window.x]) <= {panel_format.WHITE}
    assert set(_nibbles(out, profile, window.y)) == {panel_format.WHITE}
    if bottom + 1 < profile.height:
        assert set(_nibbles(out, profile, bottom + 1)) == {panel_format.WHITE}


def test_the_green_band_uses_only_green_white_and_black():
    out = wifi_band.apply(_white(EE04), EE04, wifi_setup_result.JOINED, "en")
    used = {n for y in range(EE04.height) for n in _nibbles(out, EE04, y)}
    assert used == {panel_format.WHITE, panel_format.GREEN, panel_format.BLACK}


def test_the_band_follows_the_frame_window():
    narrow = dataclasses.replace(EE04, visible_window=hardware.VisibleWindow(101, 40, 600, 400))
    out = wifi_band.apply(_white(narrow), narrow, wifi_setup_result.REFUSED, "fr")
    row = _nibbles(out, narrow, 439)
    assert row[101] == panel_format.WHITE and row[102] == panel_format.RED
    assert row[700] == panel_format.WHITE and row[699] == panel_format.RED


def test_same_inputs_give_the_same_bytes_and_languages_differ():
    a = wifi_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "fr")
    assert a == wifi_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "fr")
    assert a != wifi_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "en")


def test_a_panel_of_another_size_is_refused():
    with pytest.raises(ValueError):
        wifi_band.apply(_white(EE04), EE02, wifi_setup_result.REFUSED, "fr")
