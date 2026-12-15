# SPDX-License-Identifier: AGPL-3.0-only
"""The band a frame's picture carries after a Wi-Fi setup or a firmware
installation: solid green when it worked (WI-FI CONNECTÉ, MISE À JOUR
FAITE), solid red when it did not (REFUSÉ, MISE À JOUR ÉCHOUÉE, with one
line saying what to do or what happened).

The band is drawn into an already packed panel (`server.panel_format` wire
format) at serve time, across the bottom of the frame's visible window: the
picture itself is untouched on disk, and the band goes away by serving the
plain picture again. White ink, the mark at the left and a giant Anton
title, the same family as the frame's status screens, in the language of
whoever asked for the last Wi-Fi change. Deterministic: the same inputs give
the same bytes, so the frame's content hash only changes when the band does.
"""
from __future__ import annotations

from typing import NamedTuple

from PIL import Image, ImageDraw

from server import hardware, panel_format, update_result, wifi_setup_result
from server.plane.render.giant import fonts, icons, setup_screen, status

LANGS = ("fr", "en")


class BandText(NamedTuple):
    mark: str
    title: dict[str, str]
    line: dict[str, str] | None
    failed: bool


WIFI_MARK = "wifi"
UPDATE_MARK = "update"

TEXTS = {
    wifi_setup_result.JOINED: BandText(
        WIFI_MARK, {"fr": "WI-FI CONNECTÉ", "en": "WI-FI CONNECTED"}, None, False),
    wifi_setup_result.REFUSED: BandText(
        WIFI_MARK, {"fr": "REFUSÉ", "en": "REFUSED"},
        {"fr": "Mot de passe incorrect. Réessayez depuis l'app.",
         "en": "Wrong password. Try again from the app."}, True),
    update_result.DONE: BandText(
        UPDATE_MARK, {"fr": "MISE À JOUR FAITE", "en": "UPDATE DONE"}, None, False),
    update_result.FAILED: BandText(
        UPDATE_MARK, {"fr": "MISE À JOUR ÉCHOUÉE", "en": "UPDATE FAILED"},
        {"fr": "Le cadre garde l'ancienne version.",
         "en": "The frame keeps its previous version."}, True),
}

# Band height as a share of the window's height: 101 px on a 800x480
# landscape window and 203 px on a 1200x1600 portrait panel.
_LANDSCAPE_SHARE = 0.21
_PORTRAIT_SHARE = 0.127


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
    return max(48, round(window.height * share))


def _draw_mark(mask: Image.Image, mark: str, x: int, px: int) -> None:
    """The mark, `px` tall, its left edge at `x`, centred in the band."""
    height = mask.height
    if mark == WIFI_MARK:
        setup_screen.draw_wifi(ImageDraw.Draw(mask), x, (height - px) // 2 - round(px * 0.05),
                               px, max(3, px // 7), 1)
        return
    glyph = icons.icon_mask("updating", px).convert("1")
    mask.paste(1, (x, (height - glyph.height) // 2), glyph)


def _draw_words(mask: Image.Image, title: str, line: str | None, left: int, room: int) -> None:
    """The title alone centred on its ink, or the title and its line as one
    centred block."""
    height = mask.height
    draw = ImageDraw.Draw(mask)
    font = status.fit_anton(title, round(height * 0.58), room)
    ink_l, ink_t, _, ink_b = status.ink_box(font, title)
    if line is None:
        draw.text((left - ink_l, (height - (ink_b - ink_t)) // 2 - ink_t), title, font=font, fill=1)
        return
    small = fonts.inter_bold(round(height * 0.17))
    gap = round(height * 0.1)
    top = (height - ((ink_b - ink_t) + gap + small.size)) // 2
    draw.text((left - ink_l, top - ink_t), title, font=font, fill=1)
    draw.text((left, top + (ink_b - ink_t) + gap), line, font=small, fill=1)


def render_band(kind: str, lang: str, width: int, height: int) -> Image.Image:
    """The band alone, a P-mode canvas of `width` x `height`."""
    text = TEXTS[kind]
    lang = lang if lang in LANGS else "fr"
    canvas = panel_format.new_canvas(
        panel_format.IDX_RED if text.failed else panel_format.IDX_GREEN, (width, height))
    mask = Image.new("1", (width, height), 0)
    pad = round(height * 0.22)
    mark = round(height * 0.62)
    _draw_mark(mask, text.mark, pad, mark)
    left = pad + mark + round(pad * 0.9)
    _draw_words(mask, text.title[lang], text.line[lang] if text.line else None,
                left, width - left - pad)
    canvas.paste(panel_format.IDX_WHITE, mask=mask)
    return canvas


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
