# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration screen's pixels: rulers, numbers and marks, read back from
the image at the positions the module declares."""
import itertools
import json

import pytest

from server import calibration_screen as screen
from server import frame_window, hardware, panel_format

LANDSCAPE = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
PORTRAIT = hardware.REGISTRY[hardware.LEGACY_KEY]
BLACK = panel_format.IDX_BLACK
WHITE = panel_format.IDX_WHITE


@pytest.fixture(scope="module")
def canvas():
    return screen.render_canvas(LANDSCAPE)


@pytest.fixture(scope="module")
def pixels(canvas):
    return canvas.load()


def _all_rulers():
    return [
        (side, index)
        for side in screen.SIDES
        for index in range(len(screen.RULER_POSITIONS[side]))
    ]


def _at(pixels, side, line, sign, offset, distance):
    """The pixel `offset` pixels off a ruler's line, `distance` in from its edge."""
    along = screen.edge_coordinate(side, distance)
    across = line + sign * offset
    return pixels[across, along] if side in (screen.SIDE_TOP, screen.SIDE_BOTTOM) else pixels[along, across]


def _inked_distances(pixels, side, index, offset):
    line = screen.RULER_POSITIONS[side][index]
    sign = screen.RULER_TICK_SIGNS[side][index]
    return [
        distance for distance in range(screen.RULER_LENGTH + 1)
        if _at(pixels, side, line, sign, offset, distance) == BLACK
    ]


def _inside(inner, outer):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def _disjoint(a, b):
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def _ink_in(pixels, box):
    return sum(
        1 for x in range(box[0], box[2]) for y in range(box[1], box[3]) if pixels[x, y] == BLACK)


def test_the_layout_has_three_rulers_on_each_of_the_four_sides():
    assert screen.SIDES == ("top", "bottom", "left", "right")
    for side in screen.SIDES:
        assert len(screen.RULER_POSITIONS[side]) == 3
        assert len(screen.RULER_TICK_SIGNS[side]) == 3
    assert len(_all_rulers()) == 12


@pytest.mark.parametrize(("side", "index"), _all_rulers())
def test_a_tick_every_pitch_and_a_longer_one_every_number_step(pixels, side, index):
    every = list(range(0, screen.RULER_LENGTH + 1, screen.PITCH))
    long = list(range(0, screen.RULER_LENGTH + 1, screen.NUMBER_STEP))
    assert _inked_distances(pixels, side, index, screen.SHORT_TICK // 2) == every
    assert _inked_distances(pixels, side, index, screen.SHORT_TICK + 1) == long
    assert _inked_distances(pixels, side, index, screen.LONG_TICK) == long
    assert _inked_distances(pixels, side, index, screen.LONG_TICK + 1) == []


def test_the_tick_positions_measured_from_each_edge_are_the_same_on_all_sides(pixels):
    measured = {
        (side, index): _inked_distances(pixels, side, index, 2)
        for side, index in _all_rulers()
    }
    assert {tuple(distances) for distances in measured.values()} == {
        tuple(range(0, screen.RULER_LENGTH + 1, 5))}


def test_the_edge_pixel_is_distance_zero_on_every_side(pixels):
    width, height = screen.PANEL_SIZE
    assert pixels[screen.RULER_POSITIONS["top"][1], 0] == BLACK
    assert pixels[screen.RULER_POSITIONS["bottom"][1], height - 1] == BLACK
    assert pixels[0, screen.RULER_POSITIONS["left"][1]] == BLACK
    assert pixels[width - 1, screen.RULER_POSITIONS["right"][1]] == BLACK


@pytest.mark.parametrize(("side", "index"), _all_rulers())
def test_each_number_is_drawn_beside_its_long_tick_within_the_ruler_band(pixels, side, index):
    band = screen.ruler_band(side, index)
    boxes = screen.number_boxes(side, index)
    assert sorted(boxes) == [25, 50, 75, 100, 125, 150, 175, 200]
    for distance, box in boxes.items():
        assert _inside(box, band)
        assert _ink_in(pixels, box) >= 8, distance
        along = screen.edge_coordinate(side, distance)
        centre = (box[1] + box[3]) / 2 if side in ("top", "bottom") else (box[0] + box[2]) / 2
        assert abs(centre - along) <= 1.5


def test_numbers_of_one_ruler_do_not_touch_each_other():
    for side, index in _all_rulers():
        boxes = list(screen.number_boxes(side, index).values())
        for first, second in itertools.combinations(boxes, 2):
            assert _disjoint(first, second)


def test_every_ink_pixel_belongs_to_a_ruler_band_or_a_mark(canvas, pixels):
    regions = [screen.ruler_band(*ruler) for ruler in _all_rulers()]
    regions += [screen.mark_box(i) for i in range(len(screen.MARK_CENTRES))]
    width, height = canvas.size
    for x in range(width):
        for y in range(height):
            if pixels[x, y] == BLACK:
                assert any(
                    box[0] <= x < box[2] and box[1] <= y < box[3] for box in regions), (x, y)


def test_four_checker_marks_sit_in_the_core_the_mat_never_hides(pixels):
    assert len(screen.MARK_CENTRES) == 4
    for index, (cx, cy) in enumerate(screen.MARK_CENTRES):
        box = screen.mark_box(index)
        assert box == (
            cx - screen.MARK_SIZE // 2, cy - screen.MARK_SIZE // 2,
            cx + screen.MARK_SIZE // 2, cy + screen.MARK_SIZE // 2)
        assert _inside(box, (210, 100, 590, 380))
        cell = (screen.MARK_SIZE - 2 * screen.MARK_BORDER) // screen.MARK_CELLS
        for row in range(screen.MARK_CELLS):
            for column in range(screen.MARK_CELLS):
                x = box[0] + screen.MARK_BORDER + column * cell + cell // 2
                y = box[1] + screen.MARK_BORDER + row * cell + cell // 2
                expected = BLACK if (row + column) % 2 == 0 else WHITE
                assert pixels[x, y] == expected
        assert pixels[box[0], box[1] + 5] == BLACK
        assert pixels[box[2] - 1, box[3] - 1] == BLACK


def test_no_ruler_number_or_mark_overlaps_another():
    bands = {ruler: screen.ruler_band(*ruler) for ruler in _all_rulers()}
    marks = {("mark", i): screen.mark_box(i) for i in range(len(screen.MARK_CENTRES))}
    everything = {**bands, **marks}
    width, height = screen.PANEL_SIZE
    for key, box in everything.items():
        assert _inside(box, (0, 0, width, height)), key
    for (first_key, first), (second_key, second) in itertools.combinations(everything.items(), 2):
        assert _disjoint(first, second), (first_key, second_key)


def test_the_screen_uses_only_black_and_white(canvas):
    assert canvas.mode == "P"
    assert canvas.size == screen.PANEL_SIZE
    assert set(canvas.tobytes()) == {BLACK, WHITE}


def test_the_bytes_are_the_same_every_time_and_whatever_the_margins():
    first = screen.render_panel(LANDSCAPE)
    assert first == screen.render_panel(LANDSCAPE)
    assert len(first) == panel_format.pack_panel(screen.render_canvas(LANDSCAPE)).__len__() == 192000
    for margins in (
            frame_window.Margins(0, 0, 0, 0), frame_window.Margins(40, 20, 44, 6),
            frame_window.Margins(200, 100, 200, 100)):
        resolved = frame_window.resolve_profile(LANDSCAPE, margins)
        assert resolved.visible_window is not None
        assert screen.render_panel(resolved) == first


def test_the_evaluation_type_with_its_own_window_gets_the_same_bytes():
    evaluation = hardware.REGISTRY[hardware.EVALUATION_KEY]
    assert evaluation.visible_window is not None
    assert screen.render_panel(evaluation) == screen.render_panel(LANDSCAPE)


def test_a_portrait_type_is_refused():
    with pytest.raises(ValueError):
        screen.render_canvas(PORTRAIT)
    with pytest.raises(ValueError):
        screen.render_panel(PORTRAIT)


def test_the_geometry_is_exported_as_a_plain_dictionary():
    geometry = screen.layout()
    assert json.loads(json.dumps(geometry)) == geometry
    assert geometry["revision"] == screen.SCREEN_REVISION
    assert geometry["pitch"] == screen.PITCH == 5
    assert geometry["number_step"] == screen.NUMBER_STEP == 25
    assert geometry["ruler_length"] == screen.RULER_LENGTH == 200
    assert geometry["mark_size"] == screen.MARK_SIZE
    assert geometry["mark_centres"] == [list(c) for c in screen.MARK_CENTRES]
    assert geometry["ruler_positions"] == {
        side: list(screen.RULER_POSITIONS[side]) for side in screen.SIDES}
    assert geometry["panel"] == [800, 480]
