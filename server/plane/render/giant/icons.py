# SPDX-License-Identifier: AGPL-3.0-only
"""Status glyphs drawn larger than their native size without stair-stepping.

The production `glyphs.draw_*_icon` functions are reused unchanged: they draw
onto a coordinate-scaling proxy at a supersampled resolution, and the result is
reduced and thresholded to a binary mask. The mask is pure ink / no ink, so it
can be pasted with a palette index and never introduces an illegal colour.
"""
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from server.plane.render import glyphs

# Drawing resolution relative to the output; a fixed small factor keeps the
# cost bounded (the work area stays a few hundred pixels square).
SUPERSAMPLE = 4
_THRESHOLD = 128
# Room around the glyph in native units, so strokes never touch the work edge.
_PAD = 12
_NATIVE_BOX = 120

# Native height of the two marks drawn here rather than in `glyphs`.
_RADAR_PX = 100
_TRAY_PX = 100


def draw_radar_icon(draw: Any, center_x: float, top_y: float, ink: int) -> None:
    """Radar mark of the waiting screen: two rings, a sweep line from the
    centre to the upper right, a centre dot and one blip between the rings,
    `_RADAR_PX` tall."""
    c_x, c_y, stroke = center_x, top_y + _RADAR_PX / 2, 5.5
    for r in (47, 25):
        draw.ellipse((c_x - r, c_y - r, c_x + r, c_y + r), outline=ink, width=stroke)
    draw.line(((c_x, c_y), (c_x + 33, c_y - 33)), fill=ink, width=stroke)
    for (x, y), r in (((c_x, c_y), 5), ((c_x - 25, c_y + 25), 6)):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=ink)


def draw_tray_icon(draw: Any, center_x: float, top_y: float, ink: int) -> None:
    """Install mark of the firmware update screen and bands: an arrow down
    into an open tray, `_TRAY_PX` tall."""
    left = center_x - _TRAY_PX / 2
    draw.rectangle((center_x - 5, top_y, center_x + 5, top_y + 46), fill=ink)
    draw.polygon(((center_x - 24, top_y + 38), (center_x + 24, top_y + 38),
                  (center_x, top_y + 66)), fill=ink)
    for box in ((left + 5, top_y + 64, left + 15, top_y + 99),
                (left + 85, top_y + 64, left + 95, top_y + 99),
                (left + 5, top_y + 89, left + 95, top_y + 99)):
        draw.rectangle(box, fill=ink)


# kind -> (production drawer, native glyph height in pixels)
ICONS: Dict[str, Tuple[Callable[..., None], int]] = {
    "watching": (draw_radar_icon, _RADAR_PX),
    "quiet_hours": (glyphs.draw_moon_icon, glyphs.MOON_ICON_DIAMETER_PX),
    "display_off": (glyphs.draw_power_icon,
                    glyphs.POWER_ICON_BAR_RISE_PX + glyphs.POWER_ICON_DIAMETER_PX),
    "battery_empty": (glyphs.draw_empty_battery_icon, glyphs.EMPTY_BATTERY_ICON_HEIGHT_PX),
    "no_connection": (glyphs.draw_alert_icon, glyphs.ALERT_ICON_HEIGHT_PX),
    "updating": (draw_tray_icon, _TRAY_PX),
    "retired": (glyphs.draw_power_icon,
                glyphs.POWER_ICON_BAR_RISE_PX + glyphs.POWER_ICON_DIAMETER_PX),
    "pairing": (glyphs.draw_link_icon, glyphs.LINK_ICON_LOOP_HEIGHT_PX),
}


class _ScaledDraw:
    """The `ImageDraw` calls the glyph drawers use, with every coordinate and
    stroke width multiplied by `factor`. Box corners are inclusive pixel
    indices (the glyph code's convention), points are pixel centres."""

    def __init__(self, draw: ImageDraw.ImageDraw, factor: float) -> None:
        self._draw = draw
        self._f = factor

    def _point(self, p: Sequence[float]) -> Tuple[float, float]:
        f = self._f
        return (p[0] * f + (f - 1) / 2, p[1] * f + (f - 1) / 2)

    def _points(self, xy: Sequence[Any]) -> list[Tuple[float, float]]:
        if isinstance(xy[0], (tuple, list)):
            return [self._point(p) for p in xy]
        return [self._point(xy[i:i + 2]) for i in range(0, len(xy), 2)]

    def _box(self, xy: Sequence[Any]) -> Tuple[float, float, float, float]:
        f = self._f
        pts = self._points(xy)
        (x0, y0), (x1, y1) = pts[0], pts[1]
        # Back from pixel centres to edges, with the far corner inclusive.
        return (x0 - (f - 1) / 2, y0 - (f - 1) / 2, x1 + (f - 1) / 2, y1 + (f - 1) / 2)

    def _width(self, width: float) -> int:
        return max(1, round(width * self._f))

    def arc(self, xy: Sequence[Any], start: float, end: float, fill: Optional[int] = None,
            width: float = 1) -> None:
        self._draw.arc(self._box(xy), start, end, fill=fill, width=self._width(width))

    def rectangle(self, xy: Sequence[Any], fill: Optional[int] = None,
                  outline: Optional[int] = None, width: float = 1) -> None:
        self._draw.rectangle(self._box(xy), fill=fill, outline=outline, width=self._width(width))

    def rounded_rectangle(self, xy: Sequence[Any], radius: float = 0, fill: Optional[int] = None,
                          outline: Optional[int] = None, width: float = 1) -> None:
        self._draw.rounded_rectangle(
            self._box(xy), radius=radius * self._f, fill=fill, outline=outline,
            width=self._width(width))

    def ellipse(self, xy: Sequence[Any], fill: Optional[int] = None,
                outline: Optional[int] = None, width: float = 1) -> None:
        self._draw.ellipse(self._box(xy), fill=fill, outline=outline, width=self._width(width))

    def polygon(self, xy: Sequence[Any], fill: Optional[int] = None,
                outline: Optional[int] = None, width: float = 1) -> None:
        self._draw.polygon(self._points(xy), fill=fill, outline=outline, width=self._width(width))

    def line(self, xy: Sequence[Any], fill: Optional[int] = None, width: float = 1) -> None:
        self._draw.line(self._points(xy), fill=fill, width=self._width(width))


def icon_mask(kind: str, height: int) -> Image.Image:
    """Binary "L" mask (255 = ink) of the glyph for `kind`, cropped to its ink
    and `height` pixels tall. The glyph is the production one drawn at
    `SUPERSAMPLE` times the target size, reduced and thresholded."""
    drawer, native_h = ICONS[kind]
    factor = height / native_h * SUPERSAMPLE
    side = round((_NATIVE_BOX + 2 * _PAD) * factor)
    work = Image.new("L", (side, side), 0)
    drawer(_ScaledDraw(ImageDraw.Draw(work), factor), (_NATIVE_BOX + 2 * _PAD) // 2, _PAD, 255)
    box = work.getbbox()
    if box is None:
        raise ValueError("glyph drew nothing: " + kind)
    work = work.crop(box)
    out_w = max(1, round(work.width / SUPERSAMPLE))
    out_h = max(1, round(work.height / SUPERSAMPLE))
    small = work.resize((out_w, out_h), Image.Resampling.BOX)
    return small.point(lambda v: 255 if v >= _THRESHOLD else 0)
