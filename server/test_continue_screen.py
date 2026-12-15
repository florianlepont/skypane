# SPDX-License-Identifier: AGPL-3.0-only
"""The "continue on your phone" screen: drawn at the panel's own size in
both orientations, the same bytes for the same inputs, the QR code only when
there is an address, the title in the screen's language, and the companion
address read from configuration only."""
import pytest

from server import companion_origin, panel_format as pf
from server.plane.render.giant import continue_screen

SIZES = ((1200, 1600), (800, 480))
TEXT = "https://cadre.example.test/welcome?c=ABCD2345"


def _bottom_left_white(canvas):
    w, h = canvas.size
    box = canvas.crop((0, h * 3 // 4, w // 3, h))
    return box.tobytes().count(bytes([pf.IDX_WHITE]))


@pytest.mark.parametrize("size", SIZES)
def test_the_screen_is_drawn_at_the_panel_size_and_is_deterministic(size):
    first = continue_screen.build_continue(size, TEXT)
    assert first.size == size and first.mode == "P"
    assert first.tobytes() == continue_screen.build_continue(size, TEXT).tobytes()


@pytest.mark.parametrize("size", SIZES)
def test_the_qr_code_is_drawn_only_with_an_address(size):
    with_code = continue_screen.build_continue(size, TEXT, flat=True)
    without = continue_screen.build_continue(size, None, flat=True)
    assert _bottom_left_white(with_code) > 5 * _bottom_left_white(without) + 1000


def test_the_language_changes_the_title_and_an_unknown_one_falls_back_to_french():
    french = continue_screen.build_continue((1200, 1600), None, flat=True).tobytes()
    english = continue_screen.build_continue((1200, 1600), None, lang="en", flat=True).tobytes()
    unknown = continue_screen.build_continue((1200, 1600), None, lang="xx", flat=True).tobytes()
    assert french != english and unknown == french


@pytest.mark.parametrize("environ,expected", [
    ({"SKYPANE_COMPANION_HOST": "cadre.example.test"}, "https://cadre.example.test"),
    ({"SKYPANE_COMPANION_PUBLIC_URL": "https://cadre.example.test:8443/"},
     "https://cadre.example.test:8443"),
    ({"SKYPANE_COMPANION_PUBLIC_URL": "http://cadre.example.test"}, None),
    ({"SKYPANE_COMPANION_PUBLIC_URL": "https://cadre.example.test/path"}, None),
    ({"SKYPANE_COMPANION_HOST": "bad host"}, None),
    ({"SKYPANE_COMPANION_HOST": "user@cadre.example.test"}, None),
    ({}, None),
])
def test_the_companion_origin_comes_from_configuration(environ, expected):
    assert companion_origin.origin(environ) == expected
