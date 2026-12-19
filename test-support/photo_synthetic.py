# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic synthetic sources for the photo render tests.

Every source is drawn in memory with Pillow; no image file is ever written
to the repository. None of them holds pure white, so an all-white edge in a
render can only come from a band the render left empty, never from the
photo itself.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from server import panel_format

# Viewer-space source sizes: landscape, portrait, panorama (3:1), square.
SOURCE_SIZES = ((1600, 1200), (1200, 1600), (1600, 533), (1200, 1200))

RED = (210, 30, 35)
GREEN = (40, 150, 60)
BLUE = (35, 60, 180)
YELLOW = (230, 200, 40)

_NIBBLE_TO_INDEX = {nibble: index for index, nibble in panel_format.INDEX_TO_NIBBLE.items()}


def _blend(start: tuple[int, int, int], end: tuple[int, int, int],
           weight: Image.Image) -> Image.Image:
    """An RGB image that runs from `start` (weight 0) to `end` (weight 255)."""
    bands = []
    for low, high in zip(start, end):
        bands.append(weight.point([round(low + (high - low) * v / 255) for v in range(256)]))
    return Image.merge("RGB", bands)


def _vertical_weight(size: tuple[int, int]) -> Image.Image:
    return Image.linear_gradient("L").resize(size, Image.Resampling.BILINEAR)


def test_card(size: tuple[int, int]) -> Image.Image:
    """A mid-grey card with colour bars and one ink per corner.

    The top-left eighth (an eighth of the width by an eighth of the height)
    is saturated red; the top-right green, the bottom-right blue, the
    bottom-left yellow.
    """
    width, height = size
    card = Image.new("RGB", size, (128, 124, 120))
    draw = ImageDraw.Draw(card)
    bar = max(1, width // 6)
    for i, colour in enumerate(((90, 90, 90), (170, 160, 150), (60, 110, 160),
                                (160, 110, 70), (80, 140, 90), (40, 40, 45))):
        draw.rectangle((i * bar, height * 3 // 8, (i + 1) * bar - 1, height * 5 // 8), fill=colour)
    cw, ch = max(1, width // 8), max(1, height // 8)
    draw.rectangle((0, 0, cw - 1, ch - 1), fill=RED)
    draw.rectangle((width - cw, 0, width - 1, ch - 1), fill=GREEN)
    draw.rectangle((width - cw, height - ch, width - 1, height - 1), fill=BLUE)
    draw.rectangle((0, height - ch, cw - 1, height - 1), fill=YELLOW)
    return card


def skin_gradient(size: tuple[int, int]) -> Image.Image:
    """A radial blend from a light skin tone at the centre to a dark one."""
    weight = Image.radial_gradient("L").resize(size, Image.Resampling.BILINEAR)
    return _blend((225, 180, 150), (120, 75, 55), weight)


def sky_gradient(size: tuple[int, int]) -> Image.Image:
    """A sky: deep blue at the top, pale haze at the bottom."""
    return _blend((70, 120, 200), (185, 205, 230), _vertical_weight(size))


def green_field(size: tuple[int, int]) -> Image.Image:
    """A field: light green at the top, darker green at the bottom."""
    return _blend((120, 170, 80), (40, 90, 35), _vertical_weight(size))


SOURCES = {
    "test_card": test_card,
    "skin_gradient": skin_gradient,
    "sky_gradient": sky_gradient,
    "green_field": green_field,
}


def unpack(packed: bytes, width: int, height: int) -> list[bytes]:
    """Rows of palette indices from a packed panel (two pixels per byte,
    left pixel in the high nibble); the inverse of `pack_panel`."""
    row_bytes = width // 2
    if len(packed) != row_bytes * height:
        raise ValueError(f"{len(packed)} bytes is not a {width}x{height} panel")
    high = bytes(_NIBBLE_TO_INDEX.get(n >> 4, 255) for n in range(256))
    low = bytes(_NIBBLE_TO_INDEX.get(n & 0x0F, 255) for n in range(256))
    rows = []
    for y in range(height):
        chunk = packed[y * row_bytes:(y + 1) * row_bytes]
        row = bytearray(width)
        row[0::2] = chunk.translate(high)
        row[1::2] = chunk.translate(low)
        rows.append(bytes(row))
    return rows
