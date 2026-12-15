# SPDX-License-Identifier: AGPL-3.0-only
"""The screen a frame shows while its owner sets it up on their phone.

From the frame's first check-in on its new network until the wizard ends,
the panel shows a phone glyph and the giant title POURSUIVEZ SUR VOTRE
TÉLÉPHONE, in the calm status composition (`status.py`). When the server
knows where the wizard is, a small QR code at the bottom left, with "Page
fermée ? Scannez ce code." beside it, reopens the wizard for whoever closed
the page. The QR code's text is the caller's: this module only draws it.
"""
import dataclasses
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw

from server import label_qr, panel_format as pf
from server.plane import dither
from server.plane.render import style
from server.plane.render.giant import fonts, status

Size = Tuple[int, int]

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"
# Giant lines by language: stacked on a portrait panel; two lines across a
# landscape one.
TITLES: Dict[str, Tuple[str, ...]] = {
    "fr": ("POURSUIVEZ", "SUR VOTRE", "TÉLÉPHONE"),
    "en": ("CONTINUE", "ON YOUR", "PHONE"),
}
LANDSCAPE_TITLES: Dict[str, Tuple[str, ...]] = {
    "fr": ("POURSUIVEZ SUR", "VOTRE TÉLÉPHONE"),
    "en": ("CONTINUE ON", "YOUR PHONE"),
}
QR_LINES: Dict[str, Tuple[str, ...]] = {
    "fr": ("Page fermée ?", "Scannez ce code."),
    "en": ("Page closed?", "Scan this code."),
}
# White modules around the code, so a camera finds it on the dithered field.
QR_QUIET_MODULES = 2
# Side of the QR code's white square, as a share of the panel's short side.
_QR_SHARE_PORTRAIT = 0.17
_QR_SHARE_LANDSCAPE = 0.21
# Share of a landscape panel's height a title line may take.
_LANDSCAPE_TITLE_FRACTION = 0.165


def _qr_side(size: Size) -> int:
    share = _QR_SHARE_PORTRAIT if size[0] < size[1] else _QR_SHARE_LANDSCAPE
    return round(min(size) * share)


def _geometry(size: Size) -> "status._Geometry":
    """The status geometry, with the giant lines lifted to leave the bottom
    band to the QR code (portrait), or a smaller icon (landscape)."""
    geom = status._geometry(size)
    w, h = size
    if w < h:
        return dataclasses.replace(
            geom, giant_bottom=h - geom.margin - _qr_side(size) - round(h * 0.17),
            giant_max_px=round(geom.giant_max_px * 0.82))
    return dataclasses.replace(geom, icon_h=round(h * 0.19), giant_top=round(h * 0.29))


def _phone_mask(height: int) -> Image.Image:
    """Binary "L" mask of the phone glyph, `height` pixels square: an
    outlined handset with its speaker slot and home dot."""
    big = height * 4
    work = Image.new("L", (big, big), 0)
    draw = ImageDraw.Draw(work)
    body_w = big * 0.5
    left = (big - body_w) / 2
    draw.rounded_rectangle((left, big * 0.02, left + body_w, big * 0.98),
                           radius=big * 0.09, outline=255, width=round(big * 0.07))
    draw.rounded_rectangle((big / 2 - big * 0.08, big * 0.1, big / 2 + big * 0.08, big * 0.14),
                           radius=big * 0.02, fill=255)
    draw.ellipse((big / 2 - big * 0.04, big * 0.83, big / 2 + big * 0.04, big * 0.91), fill=255)
    small = work.resize((height, height), Image.Resampling.LANCZOS)
    return small.point(lambda v: 255 if v > 128 else 0)


def _paint_landscape_title(canvas: Image.Image, geom, size: Size, lines, ink: int) -> None:
    draw = ImageDraw.Draw(canvas)
    width = size[0] - 2 * geom.margin
    max_px = round(size[1] * _LANDSCAPE_TITLE_FRACTION)
    font = fonts.anton(min(int(status.fit_anton(line, max_px, width).size) for line in lines))
    top, bottom = status.ink_box(font, status.CAP_REFERENCE)[1::2]
    step = round((bottom - top) * 1.25)
    for i, line in enumerate(lines):
        draw.text((geom.margin - status.ink_box(font, line)[0], geom.giant_top + i * step - top),
                  line, font=font, fill=ink)


def _paint_qr(canvas: Image.Image, geom, size: Size, text: str, lang: str, ink: int) -> None:
    """The QR code of `text` in a white square at the bottom left, black
    modules, and its two lines beside it."""
    matrix = label_qr.qr_matrix(text)
    count = len(matrix) + 2 * QR_QUIET_MODULES
    module = max(1, round(_qr_side(size) / count))
    side = module * count
    x, y = geom.margin, size[1] - geom.margin - side
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x, y, x + side - 1, y + side - 1), fill=pf.IDX_WHITE)
    for row, cells in enumerate(matrix):
        for col, dark in enumerate(cells):
            if dark:
                left = x + module * (col + QR_QUIET_MODULES)
                top = y + module * (row + QR_QUIET_MODULES)
                draw.rectangle((left, top, left + module - 1, top + module - 1), fill=pf.IDX_BLACK)
    share = 0.8 if size[0] < size[1] else 0.75
    font = fonts.inter_bold(round(geom.body_px * share))
    lines = QR_LINES[lang]
    line_h = round(font.size * 1.3)
    text_y = y + (side - line_h * len(lines)) // 2
    for i, line in enumerate(lines):
        draw.text((x + side + round(_qr_side(size) * 0.18), text_y + i * line_h), line,
                  font=font, fill=ink)


def build_continue(size: Size, qr_text: Optional[str] = None, *, lang: str = DEFAULT_LANG,
                   flat: bool = False) -> Image.Image:
    """"P"-mode canvas of `size`: the phone glyph and the giant title, plus
    the QR code of `qr_text` and its two lines when `qr_text` is given.
    `flat` draws the field as one colour instead of dithered."""
    size = (int(size[0]), int(size[1]))
    lang = lang if lang in LANGS else DEFAULT_LANG
    if flat:
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    else:
        canvas = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    geom = _geometry(size)
    ink = style.DIMMED_INK
    canvas.paste(ink, (geom.margin - round(geom.icon_h * 0.25), geom.icon_top),
                 _phone_mask(geom.icon_h))
    if size[0] < size[1]:
        status._paint_text(canvas, geom, size, TITLES[lang], (), ink)
    else:
        _paint_landscape_title(canvas, geom, size, LANDSCAPE_TITLES[lang], ink)
    if qr_text:
        _paint_qr(canvas, geom, size, qr_text, lang, ink)
    return canvas
