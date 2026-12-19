# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the photo layout: physical window, viewer-space target and
the transpose back to the panel, for both frame types and all orientations.

The orientation convention (clockwise degrees the picture is turned on the
physical panel) is pinned by a marker test: a pixel at the viewer-space
top-left must land at the matching physical corner of the window.
"""
from __future__ import annotations

import pytest
from PIL import Image

from server import frame_window, hardware
from server.photo import geometry

GATE_ENV = {hardware.SECOND_ENV_VAR: "1"}


def ee02() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.LEGACY_KEY, GATE_ENV)


def ee04() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.EVALUATION_KEY, GATE_ENV)


def ee04_custom() -> hardware.HardwareProfile:
    # Window (40, 20, 720x450) on the 800x480 panel.
    margins = frame_window.Margins(left=40, top=20, right=40, bottom=10)
    return frame_window.resolve_profile(ee04(), margins)


PROFILES = {"ee02": ee02, "ee04": ee04, "ee04-custom": ee04_custom}


def test_orientations_are_the_four_right_angles() -> None:
    assert geometry.ORIENTATIONS == (0, 90, 180, 270)


def test_ee02_window_is_whole_panel() -> None:
    portrait = geometry.layout(ee02(), 0)
    assert portrait.window == hardware.VisibleWindow(0, 0, 1200, 1600)
    assert portrait.panel_size == (1200, 1600)
    assert portrait.target_size == (1200, 1600)
    assert portrait.transpose is None
    assert geometry.layout(ee02(), 90).target_size == (1600, 1200)


@pytest.mark.parametrize(
    ("orientation", "target"),
    [(0, (702, 448)), (90, (448, 702)), (180, (702, 448)), (270, (448, 702))],
)
def test_ee04_default_window_and_targets(orientation: int, target: tuple[int, int]) -> None:
    result = geometry.layout(ee04(), orientation)
    assert result.window == hardware.VisibleWindow(48, 30, 702, 448)
    assert result.panel_size == (800, 480)
    assert result.target_size == target


def test_ee04_custom_window_is_used() -> None:
    result = geometry.layout(ee04_custom(), 0)
    assert result.window == hardware.VisibleWindow(40, 20, 720, 450)
    assert result.target_size == (720, 450)
    assert geometry.layout(ee04_custom(), 90).target_size == (450, 720)


@pytest.mark.parametrize("name", sorted(PROFILES))
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_transposed_target_fills_window(name: str, orientation: int) -> None:
    result = geometry.layout(PROFILES[name](), orientation)
    image = Image.new("P", result.target_size, 1)
    if result.transpose is not None:
        image = image.transpose(result.transpose)
    assert image.size == (result.window.width, result.window.height)


def _physical_corner(width: int, height: int, orientation: int) -> tuple[int, int]:
    return {
        0: (0, 0),
        90: (width - 1, 0),
        180: (width - 1, height - 1),
        270: (0, height - 1),
    }[orientation]


@pytest.mark.parametrize("name", sorted(PROFILES))
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_viewer_top_left_lands_on_expected_corner(name: str, orientation: int) -> None:
    result = geometry.layout(PROFILES[name](), orientation)
    image = Image.new("P", result.target_size, 1)
    image.putpixel((0, 0), 3)
    if result.transpose is not None:
        image = image.transpose(result.transpose)
    marked = [
        (x, y)
        for y in range(image.height)
        for x in (0, image.width - 1)
        if image.getpixel((x, y)) == 3
    ]
    width, height = result.window.width, result.window.height
    assert marked == [_physical_corner(width, height, orientation)]


@pytest.mark.parametrize("orientation", [-90, 45, 360, 1])
def test_unknown_orientation_is_refused(orientation: int) -> None:
    with pytest.raises(ValueError):
        geometry.layout(ee04(), orientation)
