# SPDX-License-Identifier: AGPL-3.0-only
"""The six real inks, measured from photos of the trial chart.

Method, for each of the six patch boxes (given in IDX order, in the photo's
pixel coordinates):

1. Average the central 50% of the box in each photo (the edges carry the
   gutter, the digit and any focus blur).
2. Reject the box when any channel's standard deviation there exceeds
   GLARE_STDDEV in any photo: that is glare or a gradient, not ink.
3. Take the per-channel median of the averages across the one to three
   shots.
4. Linearise with the sRGB transfer function, compute per-channel gains
   that make the white patch neutral 1.0, apply them to every patch, and
   re-encode to sRGB 0-255. White is (255, 255, 255) by construction; the
   other inks are relative to it.

The optional checkerboard box (1-px black/white on the panel) is a
linearity check: once white-normalised, its measured linear light should be
close to the linear-light mean of the measured black and white. A large gap
means the camera's tone curve is bending the values.

Photos are expected already decoded to sRGB (the trial CLI decodes them
through the ingest path). Stdlib and Pillow only.
"""
from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageStat

INKS = 6
MAX_SHOTS = 3
GLARE_STDDEV = 8.0
# The central half of a box must keep at least one pixel each way.
MIN_BOX_SIDE = 4
WHITE_INDEX = 1

Box = tuple[int, int, int, int]
Rgb = tuple[float, float, float]


@dataclass(frozen=True)
class BoxStat:
    """One patch box: the median of its central-half means across shots,
    and the largest per-channel standard deviation seen in any shot."""

    index: int
    mean: Rgb
    stddev: float


@dataclass(frozen=True)
class MeasuredPalette:
    """The measured inks as 18 sRGB integers in IDX order, the per-box
    statistics, and the checkerboard check (measured, expected, measured
    minus expected, in white-normalised linear light averaged over the
    three channels) or None when no checkerboard box was given."""

    rgb: tuple[int, ...]
    box_stats: tuple[BoxStat, ...]
    checker: tuple[float, float, float] | None


class GlareRejected(ValueError):
    """At least one patch box is too uneven to measure; `rejected` holds
    the IDX of every such box."""

    def __init__(self, rejected: tuple[int, ...], box_stats: tuple[BoxStat, ...]) -> None:
        stds = ", ".join(f"{i}: sd {box_stats[i].stddev:.1f}" for i in rejected)
        super().__init__(f"glare or gradient in patch box(es) {stds}; "
                         f"retake the photo or tighten the box")
        self.rejected = rejected
        self.box_stats = box_stats


def srgb_to_linear(value: float) -> float:
    """sRGB 0-255 to linear light 0-1 (IEC 61966-2-1)."""
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(lin: float) -> int:
    """Linear light, clipped to 0-1, to sRGB 0-255."""
    lin = min(max(lin, 0.0), 1.0)
    c = lin * 12.92 if lin <= 0.0031308 else 1.055 * lin ** (1 / 2.4) - 0.055
    return round(c * 255)


def _check_box(box: Sequence[int], size: tuple[int, int]) -> Box:
    if len(box) != 4:
        raise ValueError(f"a box is [x0, y0, x1, y1]: {box!r}")
    x0, y0, x1, y1 = (int(v) for v in box)
    if not (0 <= x0 and 0 <= y0 and x1 <= size[0] and y1 <= size[1]):
        raise ValueError(f"box {box!r} lies outside the {size[0]}x{size[1]} photo")
    if x1 - x0 < MIN_BOX_SIDE or y1 - y0 < MIN_BOX_SIDE:
        raise ValueError(f"box {box!r} is smaller than {MIN_BOX_SIDE} px a side")
    return (x0, y0, x1, y1)


def _central_stats(photo: Image.Image, box: Box) -> tuple[Rgb, float]:
    """Mean colour and largest channel standard deviation of the box's
    central 50%."""
    x0, y0, x1, y1 = box
    dx, dy = (x1 - x0) // 4, (y1 - y0) // 4
    stat = ImageStat.Stat(photo.crop((x0 + dx, y0 + dy, x1 - dx, y1 - dy)))
    r, g, b = stat.mean[:3]
    return (r, g, b), max(stat.stddev[:3])


def _box_stat(index: int, photos: Sequence[Image.Image], box: Box) -> BoxStat:
    seen = [_central_stats(photo, box) for photo in photos]
    means = [m for m, _ in seen]
    r, g, b = (statistics.median(m[c] for m in means) for c in range(3))
    return BoxStat(index=index, mean=(r, g, b), stddev=max(sd for _, sd in seen))


def _checked_inputs(photos: Sequence[Image.Image], boxes: Sequence[Sequence[int]],
                    checker_box: Sequence[int] | None) -> tuple[list[Box], Box | None]:
    if not 1 <= len(photos) <= MAX_SHOTS:
        raise ValueError(f"give one to {MAX_SHOTS} photos, not {len(photos)}")
    if len(boxes) != INKS:
        raise ValueError(f"give {INKS} patch boxes in IDX order, not {len(boxes)}")
    sizes = {photo.size for photo in photos}
    if len(sizes) != 1:
        raise ValueError(f"the photos differ in size: {sorted(sizes)}")
    size = sizes.pop()
    checked = [_check_box(box, size) for box in boxes]
    checker = None if checker_box is None else _check_box(checker_box, size)
    return checked, checker


def _normalised_linear(rgb: Rgb, gains: Rgb) -> Rgb:
    r, g, b = (srgb_to_linear(v) * k for v, k in zip(rgb, gains))
    return (r, g, b)


def measure(photos: Sequence[Image.Image], boxes: Sequence[Sequence[int]],
            checker_box: Sequence[int] | None = None) -> MeasuredPalette:
    """The measured palette from one to three RGB photos of the chart.

    Raises ValueError for bad input and GlareRejected when any patch box
    is too uneven to measure.
    """
    checked, checker = _checked_inputs(photos, boxes, checker_box)
    rgb_photos = [photo.convert("RGB") for photo in photos]
    stats = tuple(_box_stat(i, rgb_photos, box) for i, box in enumerate(checked))
    rejected = tuple(s.index for s in stats if s.stddev > GLARE_STDDEV)
    if rejected:
        raise GlareRejected(rejected, stats)
    white_r, white_g, white_b = (srgb_to_linear(v) for v in stats[WHITE_INDEX].mean)
    if min(white_r, white_g, white_b) <= 0:
        raise ValueError("the white patch measured black in a channel")
    gains = (1 / white_r, 1 / white_g, 1 / white_b)
    linear = [_normalised_linear(s.mean, gains) for s in stats]
    rgb = tuple(linear_to_srgb(v) for colour in linear for v in colour)
    check = None
    if checker is not None:
        measured_rgb = _box_stat(-1, rgb_photos, checker).mean
        measured = statistics.fmean(_normalised_linear(measured_rgb, gains))
        expected = statistics.fmean((b + w) / 2 for b, w in zip(linear[0], linear[WHITE_INDEX]))
        check = (measured, expected, measured - expected)
    return MeasuredPalette(rgb=rgb, box_stats=stats, checker=check)
