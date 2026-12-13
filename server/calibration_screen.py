# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration screen: rulers and checker marks over a whole panel.

The administrator reads from this screen how many pixels the frame's mat
hides on each side. It is drawn over the whole panel and never passed through
a frame's window, so its bytes are the same for every frame of a hardware
type, whatever margins the frame has.

Layout, in panel pixels (the panel is 800 x 480):

* On each of the four edges there are three rulers. A ruler is a one pixel
  line running from the edge inward over `RULER_LENGTH` pixels, with a short
  tick at every multiple of `PITCH` pixels counted from the edge and a long
  tick, with its number, at every multiple of `NUMBER_STEP`. The pitch is the
  same on all four sides. Reading a side: the pixel count hidden on that side
  is where the first tick that is fully visible sits, and the largest of the
  three rulers' readings is the side's.
* Four checker marks sit inside the core of the panel, which every legal
  margin leaves visible, so a photo of the screen can be fitted to the panel
  by their known positions.
* Only black on white is used.

The constants below are the one description of the layout; `layout()` returns
them as a plain dictionary for anything that reads a photo of the screen.
"""
from __future__ import annotations

import functools
from typing import Any, NamedTuple

from PIL import Image, ImageDraw, ImageFont

from server import frame_window, hardware, panel_format
from server.plane.render import style

# Changes whenever a pixel of the screen changes, so anything that keeps a
# rendered copy of it can tell when its copy is stale.
SCREEN_REVISION = 1

PANEL_SIZE = (800, 480)

PITCH = 5
NUMBER_STEP = 25
RULER_LENGTH = 200
SHORT_TICK = 6
LONG_TICK = 14
# Distance from the ruler's line to the near edge of a number.
NUMBER_OFFSET = 16
NUMBER_FONT_PX = 12

SIDE_TOP = "top"
SIDE_BOTTOM = "bottom"
SIDE_LEFT = "left"
SIDE_RIGHT = "right"
SIDES = (SIDE_TOP, SIDE_BOTTOM, SIDE_LEFT, SIDE_RIGHT)

# Where each side's three rulers cross the other axis: columns for the top and
# bottom edges, rows for the left and right ones. They keep clear of the
# rulers of the neighbouring edges, which run 200 pixels in from the corner.
RULER_POSITIONS: dict[str, tuple[int, ...]] = {
    SIDE_TOP: (260, 400, 540),
    SIDE_BOTTOM: (260, 400, 540),
    SIDE_LEFT: (120, 240, 360),
    SIDE_RIGHT: (120, 240, 360),
}
# +1: the ticks and numbers of the ruler are on the increasing-coordinate side
# of its line; -1: on the other side.
RULER_TICK_SIGNS: dict[str, tuple[int, ...]] = {
    SIDE_TOP: (1, 1, -1),
    SIDE_BOTTOM: (1, 1, -1),
    SIDE_LEFT: (1, 1, 1),
    SIDE_RIGHT: (1, 1, 1),
}

# Centres of the four marks (x, y) and their outer size; a mark is a black
# border of MARK_BORDER pixels around MARK_CELLS x MARK_CELLS alternating
# cells, the top-left one black.
MARK_CENTRES = ((235, 130), (565, 130), (235, 350), (565, 350))
MARK_SIZE = 36
MARK_BORDER = 2
MARK_CELLS = 4

Box = tuple[int, int, int, int]


class _Ruler(NamedTuple):
    side: str
    slot: int
    line: int
    sign: int


def _rulers() -> list[_Ruler]:
    return [
        _Ruler(side, index, line, RULER_TICK_SIGNS[side][index])
        for side in SIDES
        for index, line in enumerate(RULER_POSITIONS[side])
    ]


def _ruler(side: str, index: int) -> _Ruler:
    return _Ruler(side, index, RULER_POSITIONS[side][index], RULER_TICK_SIGNS[side][index])


def _vertical(side: str) -> bool:
    """True for the rulers of the top and bottom edges, which run vertically."""
    return side in (SIDE_TOP, SIDE_BOTTOM)


def edge_coordinate(side: str, distance: int) -> int:
    """The pixel row (top, bottom edges) or column (left, right edges) lying
    `distance` pixels in from `side`'s edge; the edge's own pixel is 0."""
    width, height = PANEL_SIZE
    if side == SIDE_TOP or side == SIDE_LEFT:
        return distance
    if side == SIDE_BOTTOM:
        return height - 1 - distance
    if side == SIDE_RIGHT:
        return width - 1 - distance
    raise ValueError("unknown side %r" % (side,))


def tick_distances() -> list[int]:
    """The distances from an edge at which a ruler has a tick."""
    return list(range(0, RULER_LENGTH + 1, PITCH))


def number_distances() -> list[int]:
    """The distances at which a ruler's tick carries a number."""
    return list(range(NUMBER_STEP, RULER_LENGTH + 1, NUMBER_STEP))


@functools.lru_cache(maxsize=1)
def _font() -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(style.PT_SERIF_BOLD, NUMBER_FONT_PX)


def _number_anchor(ruler: _Ruler, distance: int) -> tuple[tuple[int, int], str]:
    """Where a number is drawn and which of its points sits there."""
    along = edge_coordinate(ruler.side, distance)
    if _vertical(ruler.side):
        if ruler.sign > 0:
            return (ruler.line + NUMBER_OFFSET, along), "lm"
        return (ruler.line - NUMBER_OFFSET, along), "rm"
    if ruler.sign > 0:
        return (along, ruler.line + NUMBER_OFFSET), "mt"
    return (along, ruler.line - NUMBER_OFFSET), "mb"


def _number_box(ruler: _Ruler, distance: int) -> Box:
    (x, y), anchor = _number_anchor(ruler, distance)
    left, top, right, bottom = _font().getbbox(str(distance), anchor=anchor, mode="1")
    return (x + int(left), y + int(top), x + int(right), y + int(bottom))


def number_boxes(side: str, index: int) -> dict[int, Box]:
    """The pixel box (left, top, right, bottom; right and bottom exclusive) of
    each number of one ruler, keyed by the distance it names."""
    ruler = _ruler(side, index)
    return {distance: _number_box(ruler, distance) for distance in number_distances()}


def _union(boxes: list[Box]) -> Box:
    return (
        min(b[0] for b in boxes), min(b[1] for b in boxes),
        max(b[2] for b in boxes), max(b[3] for b in boxes),
    )


def _line_box(ruler: _Ruler) -> Box:
    """The box of a ruler's line and its longest ticks."""
    near = edge_coordinate(ruler.side, 0)
    far = edge_coordinate(ruler.side, RULER_LENGTH)
    low, high = min(near, far), max(near, far) + 1
    reach = ruler.line + ruler.sign * LONG_TICK
    across = (min(ruler.line, reach), max(ruler.line, reach) + 1)
    if _vertical(ruler.side):
        return (across[0], low, across[1], high)
    return (low, across[0], high, across[1])


def ruler_band(side: str, index: int) -> Box:
    """The box holding one ruler: its line, ticks and numbers."""
    ruler = _ruler(side, index)
    return _union([_line_box(ruler), *number_boxes(side, index).values()])


def mark_box(index: int) -> Box:
    """The box of one checker mark."""
    cx, cy = MARK_CENTRES[index]
    left, top = cx - MARK_SIZE // 2, cy - MARK_SIZE // 2
    return (left, top, left + MARK_SIZE, top + MARK_SIZE)


def layout() -> dict[str, Any]:
    """Every constant of the layout as a plain dictionary of numbers, strings
    and lists, for the code that reads a photo of the screen."""
    return {
        "revision": SCREEN_REVISION,
        "panel": list(PANEL_SIZE),
        "pitch": PITCH,
        "number_step": NUMBER_STEP,
        "ruler_length": RULER_LENGTH,
        "short_tick": SHORT_TICK,
        "long_tick": LONG_TICK,
        "number_offset": NUMBER_OFFSET,
        "number_font_px": NUMBER_FONT_PX,
        "sides": list(SIDES),
        "ruler_positions": {side: list(RULER_POSITIONS[side]) for side in SIDES},
        "ruler_tick_signs": {side: list(RULER_TICK_SIGNS[side]) for side in SIDES},
        "mark_centres": [list(centre) for centre in MARK_CENTRES],
        "mark_size": MARK_SIZE,
        "mark_border": MARK_BORDER,
        "mark_cells": MARK_CELLS,
    }


def _draw_ruler(draw: ImageDraw.ImageDraw, ruler: _Ruler) -> None:
    black = panel_format.IDX_BLACK
    vertical = _vertical(ruler.side)
    start, end = edge_coordinate(ruler.side, 0), edge_coordinate(ruler.side, RULER_LENGTH)
    if vertical:
        draw.line([(ruler.line, start), (ruler.line, end)], fill=black)
    else:
        draw.line([(start, ruler.line), (end, ruler.line)], fill=black)
    for distance in tick_distances():
        along = edge_coordinate(ruler.side, distance)
        length = LONG_TICK if distance % NUMBER_STEP == 0 else SHORT_TICK
        reach = ruler.line + ruler.sign * length
        near = ruler.line + ruler.sign
        if vertical:
            draw.line([(near, along), (reach, along)], fill=black)
        else:
            draw.line([(along, near), (along, reach)], fill=black)
    for distance in number_distances():
        xy, anchor = _number_anchor(ruler, distance)
        draw.text(xy, str(distance), font=_font(), fill=black, anchor=anchor)


def _draw_mark(draw: ImageDraw.ImageDraw, index: int) -> None:
    black, white = panel_format.IDX_BLACK, panel_format.IDX_WHITE
    left, top, right, bottom = mark_box(index)
    draw.rectangle([left, top, right - 1, bottom - 1], fill=black)
    cell = (MARK_SIZE - 2 * MARK_BORDER) // MARK_CELLS
    for row in range(MARK_CELLS):
        for column in range(MARK_CELLS):
            x = left + MARK_BORDER + column * cell
            y = top + MARK_BORDER + row * cell
            fill = black if (row + column) % 2 == 0 else white
            draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=fill)


def _check_profile(profile: hardware.HardwareProfile) -> None:
    if not frame_window.takes_window(profile):
        raise ValueError("the calibration screen is for landscape types only")
    if (profile.width, profile.height) != PANEL_SIZE:
        raise ValueError(
            "the calibration screen is laid out for %dx%d, not %dx%d"
            % (PANEL_SIZE + (profile.width, profile.height)))


def render_canvas(profile: hardware.HardwareProfile) -> Image.Image:
    """The calibration screen as a "P"-mode image of the whole panel.

    The profile only says which panel it is: whatever window it carries is
    ignored, so every frame of a type gets the same pixels. Raises ValueError
    for a type that takes no window.
    """
    _check_profile(profile)
    canvas = panel_format.new_canvas(panel_format.IDX_WHITE, PANEL_SIZE)
    draw = ImageDraw.Draw(canvas)
    for ruler in _rulers():
        _draw_ruler(draw, ruler)
    for index in range(len(MARK_CENTRES)):
        _draw_mark(draw, index)
    return canvas


def render_panel(profile: hardware.HardwareProfile) -> bytes:
    """The calibration screen packed into the panel's wire format."""
    return panel_format.pack_panel(render_canvas(profile))
