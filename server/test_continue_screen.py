# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's two panel screens, "scan this new code" and "continue on your
phone": drawn at the panel's own size in both orientations, the same bytes
for the same inputs, the QR code only when there is an address, the step bar
following the step, the title in the screen's language, and the companion
address read from configuration only."""
import pytest

from server import companion_origin, panel_format as pf
from server.plane.render.giant import continue_screen

SIZES = ((1200, 1600), (800, 480))
TEXT = "https://cadre.example.test/c/ABCD2345"
WRITTEN = "cadre.example.test/c/ABCD2345"


def _white(canvas):
    return canvas.tobytes().count(bytes([pf.IDX_WHITE]))


@pytest.mark.parametrize("size", SIZES)
def test_the_screen_is_drawn_at_the_panel_size_and_is_deterministic(size):
    first = continue_screen.build_continue(size, TEXT)
    assert first.size == size and first.mode == "P"
    assert first.tobytes() == continue_screen.build_continue(size, TEXT).tobytes()


@pytest.mark.parametrize("size", SIZES)
def test_the_qr_code_is_drawn_only_with_an_address(size):
    with_code = continue_screen.build_continue(size, TEXT, flat=True)
    without = continue_screen.build_continue(size, None, flat=True)
    assert _white(with_code) > _white(without) + 10000


@pytest.mark.parametrize("size", SIZES)
def test_the_scan_screen_is_deterministic_and_draws_its_code_and_link(size):
    first = continue_screen.build_scan(size, TEXT, WRITTEN, flat=True)
    assert first.size == size and first.mode == "P"
    assert first.tobytes() == continue_screen.build_scan(size, TEXT, WRITTEN, flat=True).tobytes()
    without_link = continue_screen.build_scan(size, TEXT, None, flat=True)
    without_code = continue_screen.build_scan(size, None, None, flat=True)
    assert len({first.tobytes(), without_link.tobytes(), without_code.tobytes()}) == 3


@pytest.mark.parametrize("size", SIZES)
def test_the_step_bar_follows_the_step_and_is_clamped(size):
    shots = {step: continue_screen.build_continue(size, None, step=step, flat=True).tobytes()
             for step in (0, 1, 5, 9, 10)}
    assert shots[0] == shots[1] and shots[10] == shots[9]
    assert len({shots[1], shots[5], shots[9]}) == 3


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


@pytest.mark.parametrize("size", ((800, 480), (720, 420), (660, 400)))
def test_the_written_link_never_runs_into_the_qr_code_in_landscape(size):
    w, h = size
    address = "skypane.algernon.is/c/DZDFABCD"
    side = min(340, h - 92 - 34, round(w * 0.42))
    column = w - 2 * 34 - side - 30
    font = continue_screen._fitting(address, 21, column)
    assert font.getlength(address) <= column
