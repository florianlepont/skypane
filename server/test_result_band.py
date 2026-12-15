# SPDX-License-Identifier: AGPL-3.0-only
"""The band drawn on a packed panel after a Wi-Fi setup or a firmware
installation (server/result_band.py)."""
import dataclasses

import pytest
from PIL import Image

from server import hardware, panel_format, result_band, update_result, wifi_setup_result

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
    out = result_band.apply(_white(profile), profile, wifi_setup_result.REFUSED, "fr")
    window = profile.visible_window or hardware.VisibleWindow(0, 0, profile.width, profile.height)
    bottom = window.y + window.height - 1
    row = _nibbles(out, profile, bottom)
    assert row[window.x + 2] == panel_format.RED
    assert set(row[:window.x]) <= {panel_format.WHITE}
    assert set(_nibbles(out, profile, window.y)) == {panel_format.WHITE}
    if bottom + 1 < profile.height:
        assert set(_nibbles(out, profile, bottom + 1)) == {panel_format.WHITE}


@pytest.mark.parametrize("kind, field", [
    (wifi_setup_result.JOINED, panel_format.GREEN),
    (wifi_setup_result.REFUSED, panel_format.RED),
    (update_result.DONE, panel_format.GREEN),
    (update_result.FAILED, panel_format.RED),
])
def test_each_band_is_white_ink_on_a_solid_field(kind, field):
    out = result_band.apply(_white(EE04), EE04, kind, "fr")
    window = EE04.visible_window
    bottom = window.y + window.height - 1
    used = {n for y in range(EE04.height) for n in _nibbles(out, EE04, y)}
    assert used == {panel_format.WHITE, field}
    assert _nibbles(out, EE04, bottom)[window.x + 2] == field


@pytest.mark.parametrize("profile", [EE04, EE02])
def test_the_band_has_ink_and_every_title_fits_its_band(profile):
    window = result_band._window(profile)
    height = result_band._band_height(profile, window)
    for kind in result_band.TEXTS:
        for lang in result_band.LANGS:
            band = result_band.render_band(kind, lang, window.width, height)
            ink = Image.frombytes("L", band.size, bytes(
                255 if v == panel_format.IDX_WHITE else 0 for v in band.tobytes()))
            box = ink.getbbox()
            assert box is not None and box[2] <= window.width - round(height * 0.22), (kind, lang)


def test_the_band_follows_the_frame_window():
    narrow = dataclasses.replace(EE04, visible_window=hardware.VisibleWindow(101, 40, 600, 400))
    out = result_band.apply(_white(narrow), narrow, wifi_setup_result.REFUSED, "fr")
    row = _nibbles(out, narrow, 439)
    assert row[101] == panel_format.WHITE and row[102] == panel_format.RED
    assert row[700] == panel_format.WHITE and row[699] == panel_format.RED


def test_same_inputs_give_the_same_bytes_and_languages_differ():
    a = result_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "fr")
    assert a == result_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "fr")
    assert a != result_band.apply(_white(EE04), EE04, wifi_setup_result.REFUSED, "en")


def test_a_panel_of_another_size_is_refused():
    with pytest.raises(ValueError):
        result_band.apply(_white(EE04), EE02, wifi_setup_result.REFUSED, "fr")
