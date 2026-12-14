# SPDX-License-Identifier: AGPL-3.0-only
"""The band a frame's picture carries after a Wi-Fi setup: red when the
network entered on the frame's page was refused, light green when the frame
joined it.

The band is drawn into an already packed panel (`server.panel_format` wire
format) at serve time, across the bottom of the frame's visible window: the
picture itself is untouched on disk, and the band goes away by serving the
plain picture again. Two lines, a Wi-Fi mark at the left, in the language of
whoever asked for the change. Deterministic: the same inputs give the same
bytes, so the frame's content hash only changes when the band does.
"""
from __future__ import annotations

import functools
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from server import hardware, panel_format, wifi_setup_result
from server.plane.render import style

INTER_BOLD = os.path.join(style.FONT_DIR, "Inter-Bold.ttf")

TEXTS = {
    wifi_setup_result.REFUSED: {
        "fr": ("Mot de passe incorrect",
               "Resté sur l'ancien Wi-Fi. Réessayez depuis l'app SkyPane."),
        "en": ("Wrong password",
               "Still on the previous Wi-Fi. Try again from the SkyPane app."),
    },
    wifi_setup_result.JOINED: {
        "fr": ("Wi-Fi connecté", "Le cadre utilise maintenant le nouveau réseau."),
        "en": ("Wi-Fi connected", "The frame now uses the new network."),
    },
}

# Band height as a share of the window's height: about 84 px on a
# 800x480 landscape window and 170 px on a 1200x1600 portrait panel.
_LANDSCAPE_SHARE = 0.175
_PORTRAIT_SHARE = 0.106


@functools.lru_cache(maxsize=32)
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(INTER_BOLD, size)


def _window(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    """The visible window, widened to even edges so the band is whole
    bytes on the wire (two pixels per byte)."""
    w = profile.visible_window or hardware.VisibleWindow(0, 0, profile.width, profile.height)
    x0 = w.x + (w.x % 2)
    x1 = (w.x + w.width) - ((w.x + w.width) % 2)
    return hardware.VisibleWindow(x0, w.y, x1 - x0, w.height)


def _band_height(profile: hardware.HardwareProfile, window: hardware.VisibleWindow) -> int:
    share = (_LANDSCAPE_SHARE if profile.layout_family == hardware.LAYOUT_LANDSCAPE
             else _PORTRAIT_SHARE)
    return max(40, round(window.height * share))


def _wifi_mark(draw: ImageDraw.ImageDraw, x: float, y: float, size: int, ink: int) -> None:
    """Three arcs and a dot, the dot at the bottom centre."""
    cx, cy = x + size / 2, y + size * 0.92
    stroke = max(3, size // 8)
    for r in (size * 0.92, size * 0.62, size * 0.32):
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=225, end=315, fill=ink, width=stroke)
    dot = size * 0.08
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=ink)


def _light_green(canvas: Image.Image) -> None:
    """One pixel in three green on white: the panel has no light green ink."""
    pixels = canvas.load()
    width, height = canvas.size
    for y in range(height):
        for x in range(width):
            if (x + 2 * y) % 3 == 0:
                pixels[x, y] = panel_format.IDX_GREEN


def _fit(text: str, size: int, room: float) -> ImageFont.FreeTypeFont:
    """The largest size up to `size` whose `text` fits `room` pixels."""
    while size > 8 and _font(size).getlength(text) > room:
        size -= 1
    return _font(size)


def render_band(kind: str, lang: str, width: int, height: int) -> Image.Image:
    """The band alone, a P-mode canvas of `width` x `height`."""
    title, detail = TEXTS[kind][lang if lang in wifi_setup_result.LANGS else "fr"]
    refused = kind == wifi_setup_result.REFUSED
    canvas = panel_format.new_canvas(
        panel_format.IDX_RED if refused else panel_format.IDX_WHITE, (width, height))
    draw = ImageDraw.Draw(canvas)
    ink = panel_format.IDX_WHITE if refused else panel_format.IDX_BLACK
    if not refused:
        _light_green(canvas)
        draw.rectangle((0, 0, width, max(2, height // 28) - 1), fill=panel_format.IDX_GREEN)
    # The mark and the words, drawn once as a mask: on the green field a
    # white rim is cleared around them first, so no green dot touches a
    # letter.
    mask = Image.new("1", (width, height), 0)
    _draw_content(ImageDraw.Draw(mask), title, detail, width, height, 1)
    if not refused:
        rim = mask.convert("L").filter(ImageFilter.MaxFilter(5))
        canvas.paste(panel_format.IDX_WHITE, mask=rim)
    canvas.paste(ink, mask=mask)
    return canvas


def _draw_content(
    draw: ImageDraw.ImageDraw, title: str, detail: str, width: int, height: int, ink: int
) -> None:
    pad = round(height * 0.4)
    icon = round(height * 0.48)
    _wifi_mark(draw, pad, (height - icon) / 2 - icon * 0.05, icon, ink)
    left = pad + icon + pad * 0.6
    room = width - left - pad
    big = _fit(title, round(height * 0.26), room)
    small = _fit(detail, round(height * 0.18), room)
    top = (height - (big.size + small.size * 1.5)) / 2 - big.size * 0.1
    draw.text((left, top), title, font=big, fill=ink)
    draw.text((left, top + big.size * 1.3), detail, font=small, fill=ink)


def apply(panel: bytes, profile: hardware.HardwareProfile, kind: str, lang: str) -> bytes:
    """`panel` (packed, for `profile` as drawn, its window included) with
    the band across the bottom of the window. Raises ValueError when the
    panel is not that profile's size."""
    row_bytes = profile.width // 2
    if len(panel) != row_bytes * profile.height:
        raise ValueError("panel is not the profile's size")
    window = _window(profile)
    band_h = _band_height(profile, window)
    band = panel_format.pack_panel(render_band(kind, lang, window.width, band_h))
    out = bytearray(panel)
    band_row = window.width // 2
    first = window.y + window.height - band_h
    start = window.x // 2
    for row in range(band_h):
        at = (first + row) * row_bytes + start
        out[at:at + band_row] = band[row * band_row:(row + 1) * band_row]
    return bytes(out)
