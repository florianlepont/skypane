# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the photo render: exact packed size, a window filled edge to
edge on both panel sizes in every orientation, mat strips that repeat the
window's edges, the photo's top-left at the corner the orientation names,
and byte-identical output for identical input.

Sources are synthetic (`photo_synthetic`); no image file is read or written.
"""
from __future__ import annotations

from collections.abc import Callable

import photo_synthetic
import pytest
from PIL import Image

from server import frame_window, hardware, panel_format
from server.photo import geometry, palette, render, tone

GATE_ENV = {hardware.SECOND_ENV_VAR: "1"}

# Test parameters only; the frozen render parameters are chosen on glass.
PARAMS = tone.RenderParams(
    palette=palette.NOMINAL_RGB,
    gamma=1.0,
    s_curve=0.15,
    saturation=1.15,
    skin_saturation=1.0,
    sharpen=False,
    kernel=palette.KERNEL_FLOYD_STEINBERG,
)


def ee02() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.LEGACY_KEY, GATE_ENV)


def ee04() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.EVALUATION_KEY, GATE_ENV)


def ee04_custom() -> hardware.HardwareProfile:
    # Window (40, 20, 720x450) on the 800x480 panel.
    margins = frame_window.Margins(left=40, top=20, right=40, bottom=10)
    return frame_window.resolve_profile(ee04(), margins)


PROFILES: dict[str, Callable[[], hardware.HardwareProfile]] = {
    "ee02": ee02, "ee04": ee04, "ee04-custom": ee04_custom}


def _rows(profile: hardware.HardwareProfile, packed: bytes) -> list[bytes]:
    return photo_synthetic.unpack(packed, profile.width, profile.height)


def _window(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    return geometry.layout(profile, 0).window


@pytest.mark.parametrize(("name", "size"), [("ee02", 960000), ("ee04", 192000)])
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_packed_size_is_the_type_panel(name: str, size: int, orientation: int) -> None:
    source = photo_synthetic.green_field((800, 600))
    assert len(render.render_panel(source, PROFILES[name](), orientation, PARAMS)) == size


def _white_edges(rows: list[bytes], window: hardware.VisibleWindow) -> list[str]:
    white = panel_format.IDX_WHITE
    top, bottom = window.y, window.y + window.height - 1
    left, right = window.x, window.x + window.width - 1

    def row_white(y: int) -> bool:
        return all(v == white for v in rows[y][left:right + 1])

    def column_white(x: int) -> bool:
        return all(rows[y][x] == white for y in range(top, bottom + 1))

    named = {"top": row_white(top), "bottom": row_white(bottom),
             "left": column_white(left), "right": column_white(right)}
    return [edge for edge, is_white in named.items() if is_white]


@pytest.mark.parametrize("source_name", sorted(photo_synthetic.SOURCES))
@pytest.mark.parametrize("source_size", photo_synthetic.SOURCE_SIZES)
@pytest.mark.parametrize("name", sorted(PROFILES))
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_window_has_no_white_band(source_name: str, source_size: tuple[int, int],
                                  name: str, orientation: int) -> None:
    profile = PROFILES[name]()
    source = photo_synthetic.SOURCES[source_name](source_size)
    rows = _rows(profile, render.render_panel(source, profile, orientation, PARAMS))
    assert _white_edges(rows, _window(profile)) == []


@pytest.mark.parametrize("name", ["ee04", "ee04-custom"])
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_mat_strips_repeat_the_window_edges(name: str, orientation: int) -> None:
    profile = PROFILES[name]()
    window = _window(profile)
    source = photo_synthetic.test_card((1600, 1200))
    rows = _rows(profile, render.render_panel(source, profile, orientation, PARAMS))
    right = window.x + window.width
    bottom = window.y + window.height
    for y in range(window.y, bottom):
        row = rows[y]
        assert row[:window.x] == bytes([row[window.x]]) * window.x
        assert row[right:] == bytes([row[right - 1]]) * (profile.width - right)
    for y in range(window.y):
        assert rows[y] == rows[window.y]
    for y in range(bottom, profile.height):
        assert rows[y] == rows[bottom - 1]


def _corner_box(window: hardware.VisibleWindow, orientation: int) -> tuple[int, int, int, int]:
    """A box a sixteenth of the window wide and high, in the physical corner
    where the viewer-space top-left lands."""
    bw, bh = window.width // 16, window.height // 16
    left, top = window.x, window.y
    right, bottom = window.x + window.width - bw, window.y + window.height - bh
    x, y = {0: (left, top), 90: (right, top), 180: (right, bottom), 270: (left, bottom)}[orientation]
    return x, y, bw, bh


def _red_share(rows: list[bytes], box: tuple[int, int, int, int]) -> float:
    x, y, width, height = box
    red = sum(rows[row][x:x + width].count(panel_format.IDX_RED) for row in range(y, y + height))
    return red / (width * height)


@pytest.mark.parametrize("name", sorted(PROFILES))
@pytest.mark.parametrize("orientation", geometry.ORIENTATIONS)
def test_photo_top_left_lands_at_the_named_corner(name: str, orientation: int) -> None:
    profile = PROFILES[name]()
    target = geometry.layout(profile, orientation).target_size
    rows = _rows(profile, render.render_panel(
        photo_synthetic.test_card(target), profile, orientation, PARAMS))
    window = _window(profile)
    assert _red_share(rows, _corner_box(window, orientation)) > 0.5
    for other in geometry.ORIENTATIONS:
        if other != orientation:
            assert _red_share(rows, _corner_box(window, other)) < 0.5


@pytest.mark.parametrize("name", sorted(PROFILES))
def test_render_is_deterministic(name: str) -> None:
    profile = PROFILES[name]()
    first = render.render_panel(photo_synthetic.skin_gradient((1200, 1200)), profile, 90, PARAMS)
    second = render.render_panel(photo_synthetic.skin_gradient((1200, 1200)), profile, 90, PARAMS)
    assert first == second


def _red_left_panorama() -> Image.Image:
    source = photo_synthetic.green_field((1600, 533))
    source.paste(photo_synthetic.RED, (0, 0, 160, 533))
    return source


@pytest.mark.parametrize("name", sorted(PROFILES))
def test_centering_moves_the_crop(name: str) -> None:
    profile = PROFILES[name]()
    window = _window(profile)
    left_box = (window.x, window.y, 4, window.height)
    left = _rows(profile, render.render_panel(
        _red_left_panorama(), profile, 0, PARAMS, centering=(0.0, 0.5)))
    right = _rows(profile, render.render_panel(
        _red_left_panorama(), profile, 0, PARAMS, centering=(1.0, 0.5)))
    assert _red_share(left, left_box) > 0.5
    assert _red_share(right, left_box) < 0.05


def test_render_canvas_is_a_panel_sized_p_image() -> None:
    profile = ee04()
    canvas = render.render_canvas(photo_synthetic.sky_gradient((800, 600)), profile, 0, PARAMS)
    assert canvas.mode == "P"
    assert canvas.size == (profile.width, profile.height)
    assert max(canvas.tobytes()) <= panel_format.IDX_GREEN


@pytest.mark.parametrize("orientation", [-90, 45, 360])
def test_invalid_orientation_is_refused(orientation: int) -> None:
    with pytest.raises(ValueError):
        render.render_panel(photo_synthetic.green_field((400, 300)), ee04(), orientation, PARAMS)


@pytest.mark.parametrize("mode", ["L", "RGBA", "P", "CMYK"])
def test_non_rgb_source_is_converted(mode: str) -> None:
    source = photo_synthetic.skin_gradient((400, 300)).convert(mode)
    assert len(render.render_panel(source, ee04(), 0, PARAMS)) == 192000
