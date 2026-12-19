# SPDX-License-Identifier: AGPL-3.0-only
"""The chart a frame shows so the owner can photograph its six real inks.

Inside the frame's visible window: a 3x2 grid of solid patches in palette
index order (black, white, yellow, red, blue, green) separated by white
gutters, each with its index digit in the top-left corner, and below them
two smaller 1-px checkerboards (black/white and blue/white) that check ink
mixing is linear in light, as error diffusion assumes. The window's
outermost pixel ring is red and carries a blue ruler tick every 5 px
(longer every 25 px), so a photo shows how many edge pixels the mat hides.
Outside the window the panel is white.

The method that turns photos of this chart into a palette is described in
hardware/PHOTO-PALETTE.md once the inks are measured.
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from server import hardware, panel_format

# Inset of the patch area from the window edge, clear of the rulers.
CONTENT_MARGIN = 20
# White space between two patches.
GUTTER = 40
SHORT_TICK = 4
LONG_TICK = 10
TICK_STEP = 5
LONG_TICK_STEP = 25

INKS = (panel_format.IDX_BLACK, panel_format.IDX_WHITE, panel_format.IDX_YELLOW,
        panel_format.IDX_RED, panel_format.IDX_BLUE, panel_format.IDX_GREEN)
# Dark inks carry a white digit, light ones a black digit.
_DIGIT_INK = {
    panel_format.IDX_BLACK: panel_format.IDX_WHITE,
    panel_format.IDX_WHITE: panel_format.IDX_BLACK,
    panel_format.IDX_YELLOW: panel_format.IDX_BLACK,
    panel_format.IDX_RED: panel_format.IDX_WHITE,
    panel_format.IDX_BLUE: panel_format.IDX_WHITE,
    panel_format.IDX_GREEN: panel_format.IDX_BLACK,
}
_DIGIT_INSET = 4

Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class ChartLayout:
    """Panel coordinates of the chart's parts; boxes are (x0, y0, x1, y1)
    with x1 and y1 exclusive."""

    window: hardware.VisibleWindow
    patches: tuple[Box, ...]
    checker_bw: Box
    checker_blue: Box


def _window(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    return profile.visible_window or hardware.VisibleWindow(
        x=0, y=0, width=profile.width, height=profile.height)


def chart_layout(profile: hardware.HardwareProfile) -> ChartLayout:
    """Where the patches and checkerboards sit on `profile`'s panel.

    Three columns; two rows of solid patches and a third row half as tall
    holding the two checkerboards in the first two columns.
    """
    win = _window(profile)
    left, top = win.x + CONTENT_MARGIN, win.y + CONTENT_MARGIN
    patch_w = (win.width - 2 * CONTENT_MARGIN - 2 * GUTTER) // 3
    patch_h = int((win.height - 2 * CONTENT_MARGIN - 2 * GUTTER) / 2.5)
    checker_h = patch_h // 2

    def box(col: int, y: int, h: int) -> Box:
        x = left + col * (patch_w + GUTTER)
        return (x, y, x + patch_w, y + h)

    patches = tuple(box(i % 3, top + (i // 3) * (patch_h + GUTTER), patch_h)
                    for i in range(len(INKS)))
    checker_y = top + 2 * (patch_h + GUTTER)
    return ChartLayout(
        window=win,
        patches=patches,
        checker_bw=box(0, checker_y, checker_h),
        checker_blue=box(1, checker_y, checker_h),
    )


def _draw_border_and_rulers(draw: ImageDraw.ImageDraw, win: hardware.VisibleWindow) -> None:
    right, bottom = win.x + win.width - 1, win.y + win.height - 1
    draw.rectangle((win.x, win.y, right, bottom), outline=panel_format.IDX_RED)
    blue = panel_format.IDX_BLUE
    for k in range(TICK_STEP, win.width - 1, TICK_STEP):
        length = LONG_TICK if k % LONG_TICK_STEP == 0 else SHORT_TICK
        x = win.x + k
        draw.line((x, win.y + 1, x, win.y + length), fill=blue)
        draw.line((x, bottom - 1, x, bottom - length), fill=blue)
    for k in range(TICK_STEP, win.height - 1, TICK_STEP):
        length = LONG_TICK if k % LONG_TICK_STEP == 0 else SHORT_TICK
        y = win.y + k
        draw.line((win.x + 1, y, win.x + length, y), fill=blue)
        draw.line((right - 1, y, right - length, y), fill=blue)


def _checkerboard(size: tuple[int, int], dark: int) -> Image.Image:
    """A P image alternating `dark` and white pixel by pixel, `dark` at the
    top-left."""
    width, height = size
    even = bytes([dark, panel_format.IDX_WHITE] * (width // 2 + 1))[:width]
    odd = bytes([panel_format.IDX_WHITE, dark] * (width // 2 + 1))[:width]
    raw = b"".join(even if row % 2 == 0 else odd for row in range(height))
    return Image.frombytes("P", size, raw)


def _digit_mask(digit: int, scale: int) -> Image.Image:
    """The digit in the default bitmap font, enlarged by `scale` without
    smoothing, as a 0/255 mask."""
    font = ImageFont.load_default_imagefont()
    text = str(digit)
    _, _, w, h = font.getbbox(text)
    mask = Image.new("L", (int(w), int(h)), 0)
    ImageDraw.Draw(mask).text((0, 0), text, fill=255, font=font)
    big = mask.resize((mask.width * scale, mask.height * scale), Image.Resampling.NEAREST)
    return big.point(lambda v: 255 if v > 127 else 0)


def _draw_patches(canvas: Image.Image, layout: ChartLayout) -> None:
    draw = ImageDraw.Draw(canvas)
    first = layout.patches[0]
    scale = max(2, min(first[2] - first[0], first[3] - first[1]) // 50)
    for ink, (x0, y0, x1, y1) in zip(INKS, layout.patches):
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=ink)
        mask = _digit_mask(ink, scale)
        canvas.paste(_DIGIT_INK[ink], (x0 + _DIGIT_INSET, y0 + _DIGIT_INSET), mask)
    for box, dark in ((layout.checker_bw, panel_format.IDX_BLACK),
                      (layout.checker_blue, panel_format.IDX_BLUE)):
        canvas.paste(_checkerboard((box[2] - box[0], box[3] - box[1]), dark), box[:2])


def chart_canvas(profile: hardware.HardwareProfile) -> Image.Image:
    """The chart as a panel-sized P canvas for `profile` (already resolved
    for the frame's margins), ready for `panel_format.pack_panel`."""
    canvas = panel_format.new_canvas(panel_format.IDX_WHITE, (profile.width, profile.height))
    layout = chart_layout(profile)
    _draw_border_and_rulers(ImageDraw.Draw(canvas), layout.window)
    _draw_patches(canvas, layout)
    return canvas
