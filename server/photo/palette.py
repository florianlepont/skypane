# SPDX-License-Identifier: AGPL-3.0-only
"""The photo palette and the kernels that dither a photo onto it.

Photo-only: the plane palette (`panel_format.PALETTE_RGB`) is read here,
never edited, and nothing from the plane package is used. Every function
takes the six RGB triples as an argument, so a measured palette can be
compared with the nominal one. Whatever values the triples hold, the
indices that come out follow panel_format's IDX order (black, white,
yellow, red, blue, green), so pack_panel() drives the same six inks.
"""
from __future__ import annotations

from collections.abc import Sequence

from PIL import Image, ImageChops

from server import hardware, panel_format

INKS = 6
_PALETTE_LENGTH = INKS * 3

NOMINAL_RGB: tuple[int, ...] = tuple(panel_format.PALETTE_RGB)

# The six inks as measured on each real panel type (daylight photos of a
# six-patch chart, white normalised to 255): see hardware/PHOTO-PALETTE.md.
# A record, not a default: the 13.3-inch shot came out washed out, so its
# own values are kept here but not used.
MEASURED_RGB_BY_TYPE: dict[str, tuple[int, ...]] = {
    hardware.LEGACY_KEY: (
        121, 118, 125, 255, 255, 255, 255, 247, 146,
        187, 116, 120, 129, 153, 205, 145, 160, 154),
    hardware.EVALUATION_KEY: (
        62, 46, 52, 255, 255, 255, 255, 234, 59,
        177, 49, 51, 65, 88, 142, 68, 106, 101),
}


def blend(start: Sequence[int], end: Sequence[int], amount: float) -> tuple[int, ...]:
    """Each value `amount` of the way from `start` to `end`, rounded."""
    first, last = _checked(start), _checked(end)
    return tuple(round(a + (b - a) * amount) for a, b in zip(first, last))


# The palette a photo is dithered with, per real panel type, as the owner
# chose it on the glass (hardware/PHOTO-PALETTE.md): the 7.3-inch keeps the
# nominal inks; the 13.3-inch sits half way between the nominal inks and
# the 7.3-inch measurement.
PHOTO_RGB_BY_TYPE: dict[str, tuple[int, ...]] = {
    hardware.LEGACY_KEY: (
        31, 23, 26, 255, 255, 255, 248, 229, 70,
        168, 40, 42, 55, 92, 148, 59, 106, 83),
    hardware.EVALUATION_KEY: NOMINAL_RGB,
}

KERNEL_FLOYD_STEINBERG = "floyd-steinberg"
KERNEL_ATKINSON = "atkinson"
KERNEL_BAYER8 = "bayer8"
KERNELS = (KERNEL_FLOYD_STEINBERG, KERNEL_ATKINSON, KERNEL_BAYER8)

# Bayer 8x8 threshold ranks 0..63 (row-major).
_BAYER8 = (
    0, 32, 8, 40, 2, 34, 10, 42,
    48, 16, 56, 24, 50, 18, 58, 26,
    12, 44, 4, 36, 14, 46, 6, 38,
    60, 28, 52, 20, 62, 30, 54, 22,
    3, 35, 11, 43, 1, 33, 9, 41,
    51, 19, 59, 27, 49, 17, 57, 25,
    15, 47, 7, 39, 13, 45, 5, 37,
    63, 31, 55, 23, 61, 29, 53, 21,
)
# Peak-to-peak spread of the ordered threshold, in 0..255 levels. Six inks
# lie far apart in RGB, so the threshold spans the full range: a smaller
# spread leaves mid greys on a single ink.
_BAYER_SPREAD = 255

# Atkinson spreads 6/8 of the error over these (dx, dy) neighbours, 1/8 each.
_ATKINSON_TAPS = ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2))


def _checked(rgb: Sequence[int]) -> list[int]:
    values = [int(v) for v in rgb]
    if len(values) != _PALETTE_LENGTH or any(not 0 <= v <= 255 for v in values):
        raise ValueError(f"a photo palette is {_PALETTE_LENGTH} ints in 0..255")
    return values


def palette_image(rgb: Sequence[int]) -> Image.Image:
    """A 1x1 P image holding exactly the six triples, for quantize().

    Never padded to 256 entries: a zero filler entry could win near black
    and come out as an index the panel does not have.
    """
    image = Image.new("P", (1, 1))
    image.putpalette(_checked(rgb))
    return image


def _to_panel(quantized: Image.Image) -> Image.Image:
    """Indices 0..5 with the wire palette attached."""
    inner = Image.frombytes("P", quantized.size, quantized.tobytes())
    inner.putpalette(panel_format.padded_palette())
    return inner


def _floyd_steinberg(source: Image.Image, rgb: Sequence[int]) -> Image.Image:
    return source.quantize(palette=palette_image(rgb), dither=Image.Dither.FLOYDSTEINBERG)


def _bayer_tile() -> Image.Image:
    """The 8x8 threshold as an L tile biased by 128 (128 means no change)."""
    levels = bytes(
        max(0, min(255, round(128 + ((rank + 0.5) / 64 - 0.5) * _BAYER_SPREAD)))
        for rank in _BAYER8)
    return Image.frombytes("L", (8, 8), levels)


def _bayer8(source: Image.Image, rgb: Sequence[int]) -> Image.Image:
    tile = _bayer_tile()
    width, height = source.size
    threshold = Image.new("L", source.size)
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            threshold.paste(tile, (x, y))
    biased = ImageChops.add(
        source, Image.merge("RGB", (threshold, threshold, threshold)), 1.0, -128)
    return biased.quantize(palette=palette_image(rgb), dither=Image.Dither.NONE)


def _nearest(r: float, g: float, b: float, inks: list[tuple[int, int, int]]) -> int:
    best, best_distance = 0, float("inf")
    for index, (pr, pg, pb) in enumerate(inks):
        distance = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if distance < best_distance:
            best, best_distance = index, distance
    return best


def _atkinson(source: Image.Image, rgb: Sequence[int]) -> Image.Image:
    """Atkinson diffusion in pure Python, left to right on every row.

    About 7 s for a 1200x1600 frame on a 4-core build host, likely twice
    that on the VPS, so it is a trial candidate only: a
    live render with it would have to be cached, not done in the poll.
    """
    values = _checked(rgb)
    inks = [(values[i], values[i + 1], values[i + 2]) for i in range(0, _PALETTE_LENGTH, 3)]
    width, height = source.size
    data = source.tobytes()
    rows = [[float(v) for v in data[y * width * 3:(y + 1) * width * 3]]
            for y in range(min(3, height))]
    out = bytearray(width * height)
    for y in range(height):
        row = rows[0]
        for x in range(width):
            r, g, b = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
            index = _nearest(r, g, b, inks)
            out[y * width + x] = index
            ir, ig, ib = inks[index]
            errors = ((r - ir) / 8, (g - ig) / 8, (b - ib) / 8)
            for dx, dy in _ATKINSON_TAPS:
                nx = x + dx
                if 0 <= nx < width and dy < len(rows):
                    target = rows[dy]
                    for c in range(3):
                        target[nx * 3 + c] += errors[c]
        rows.pop(0)
        next_y = y + 3
        if next_y < height:
            rows.append([float(v) for v in data[next_y * width * 3:(next_y + 1) * width * 3]])
    return Image.frombytes("P", source.size, bytes(out))


_KERNEL_FUNCTIONS = {
    KERNEL_FLOYD_STEINBERG: _floyd_steinberg,
    KERNEL_ATKINSON: _atkinson,
    KERNEL_BAYER8: _bayer8,
}


def dither(source: Image.Image, rgb: Sequence[int], kernel: str) -> Image.Image:
    """`source` (RGB) dithered onto the six triples with `kernel`.

    Returns a P image of the same size whose indices are 0..5 in IDX order,
    with panel_format.padded_palette() attached. Deterministic. Raises
    ValueError for an unknown kernel or a palette that is not six triples.
    """
    function = _KERNEL_FUNCTIONS.get(kernel)
    if function is None:
        raise ValueError(f"kernel must be one of {KERNELS}: {kernel!r}")
    _checked(rgb)
    return _to_panel(function(source.convert("RGB"), rgb))
