# SPDX-License-Identifier: AGPL-3.0-only
"""The screens a frame shows while its owner sets it up on their phone,
both under the getting-started step bar (`step_bar`).

- Scan (`build_scan`): from the frame's first check-in on its new network
  until someone signs in from it, a large QR code to the wizard, the giant
  title SCANNEZ CE NOUVEAU CODE and, under it, the same address written
  out for a phone that does not read the code (step 4 of 8).
- Continue (`build_continue`): from then until the owner reaches the last
  page, a phone glyph and the giant title POURSUIVEZ SUR VOTRE TÉLÉPHONE at
  the owner's current step, and a small QR code with "Page fermée ?
  Scannez ce code." that reopens the wizard for whoever closed the page.

The QR code's and the address's text are the caller's: this module only
draws them. In portrait every part is centred; in landscape the QR code is
on the right.
"""
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw

from server import label_qr, panel_format as pf
from server.plane import dither
from server.plane.render import style
from server.plane.render.giant import fonts, status, step_bar

Size = Tuple[int, int]

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"
# The step of the scan screen: the person leaves the frame's page for the
# wizard on the Internet.
SCAN_STEP = 4
TITLES: Dict[str, Tuple[str, ...]] = {
    "fr": ("POURSUIVEZ", "SUR VOTRE", "TÉLÉPHONE"),
    "en": ("CONTINUE", "ON YOUR", "PHONE"),
}
SCAN_TITLES: Dict[str, Tuple[str, ...]] = {
    "fr": ("SCANNEZ CE", "NOUVEAU CODE"),
    "en": ("SCAN THIS", "NEW CODE"),
}
# The line above the written-out address on the scan screen.
OR_OPEN: Dict[str, str] = {"fr": "ou ouvrez", "en": "or open"}
QR_LINES: Dict[str, Tuple[str, ...]] = {
    "fr": ("Page fermée ?", "Scannez ce code."),
    "en": ("Page closed?", "Scan this code."),
}
# White modules around the code, so a camera finds it on the dithered field.
QR_QUIET_MODULES = 2


def _field(size: Size, flat: bool) -> Image.Image:
    if flat:
        return pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    return dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)


def _paint_qr(canvas: Image.Image, text: str, x: int, y: int, side: int) -> int:
    """The QR code of `text` in a white square of at most `side` pixels at
    (x, y), black modules; returns the square's real side."""
    matrix = label_qr.qr_matrix(text)
    count = len(matrix) + 2 * QR_QUIET_MODULES
    module = max(1, side // count)
    real = module * count
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x, y, x + real - 1, y + real - 1), fill=pf.IDX_WHITE)
    for row, cells in enumerate(matrix):
        for col, dark in enumerate(cells):
            if dark:
                left = x + module * (col + QR_QUIET_MODULES)
                top = y + module * (row + QR_QUIET_MODULES)
                draw.rectangle((left, top, left + module - 1, top + module - 1), fill=pf.IDX_BLACK)
    return real


def _paint_lines(canvas: Image.Image, lines: Tuple[str, ...], x: int, top: int,
                 width: int, max_px: int, centred: bool, ink: int) -> int:
    """Giant Anton lines at one size, the first cap top at `top`, centred on
    `x` or flush left at it; returns the last line's cap bottom."""
    draw = ImageDraw.Draw(canvas)
    font = fonts.anton(min(int(status.fit_anton(line, max_px, width).size) for line in lines))
    cap_top, cap_bottom = status.ink_box(font, status.CAP_REFERENCE)[1::2]
    step = round((cap_bottom - cap_top) * 1.25)
    for i, line in enumerate(lines):
        left, _t, right, _b = status.ink_box(font, line)
        lx = x - (right - left) / 2 - left if centred else x - left
        draw.text((lx, top + i * step - cap_top), line, font=font, fill=ink)
    return top + (len(lines) - 1) * step + (cap_bottom - cap_top)


def _fitting(text: str, px: int, width: int):
    """Inter Bold at `px`, or smaller (down to 60 %) until `text` fits `width`."""
    floor = max(1, round(px * 0.6))
    while px > floor and fonts.inter_bold(px).getlength(text) > width:
        px -= 1
    return fonts.inter_bold(px)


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


def build_scan(size: Size, qr_text: Optional[str], address: Optional[str] = None, *,
               lang: str = DEFAULT_LANG, flat: bool = False) -> Image.Image:
    """"P"-mode canvas of `size`: the step bar at step 4, the QR code of
    `qr_text`, the giant title and `address` written out under it (both
    left out when `qr_text` is None). `flat` draws the field as one colour
    instead of dithered."""
    size = (int(size[0]), int(size[1]))
    lang = lang if lang in LANGS else DEFAULT_LANG
    canvas = _field(size, flat)
    ink = style.DIMMED_INK
    draw = ImageDraw.Draw(canvas)
    step_bar.draw(draw, size, SCAN_STEP, lang, ink)
    w, h = size
    small, big = (34, 40) if w < h else (17, 21)
    if w < h:
        m = 110
        side = _paint_qr(canvas, qr_text, (w - round(w * 0.56)) // 2, 210,
                         round(w * 0.56)) if qr_text else round(w * 0.56)
        bottom = _paint_lines(canvas, SCAN_TITLES[lang], w // 2, 210 + side + 90, w - 2 * m,
                              200, True, ink)
        x, anchor, gap, column = w // 2, "ma", (70, 118), w - 2 * m
    else:
        m = 34
        # The QR code shrinks with a framed (smaller) window so the text
        # column beside it keeps room for the written-out link.
        side = min(340, h - 92 - m, round(w * 0.42))
        if qr_text:
            _paint_qr(canvas, qr_text, w - m - side, 92, side)
        column = w - 2 * m - side - 30
        bottom = _paint_lines(canvas, SCAN_TITLES[lang], m, 130, column, 96, False, ink)
        x, anchor, gap = m, "la", (44, 68)
    if qr_text and address:
        draw.text((x, bottom + gap[0]), OR_OPEN[lang], font=fonts.inter_bold(small),
                  fill=ink, anchor=anchor)
        draw.text((x, bottom + gap[1]), address, font=_fitting(address, big, column),
                  fill=ink, anchor=anchor)
    return canvas


def build_continue(size: Size, qr_text: Optional[str] = None, *, step: int = 5,
                   lang: str = DEFAULT_LANG, flat: bool = False) -> Image.Image:
    """"P"-mode canvas of `size`: the step bar at `step`, the phone glyph
    (portrait) and the giant title, plus the QR code of `qr_text` and its
    two lines when `qr_text` is given. `flat` draws the field as one colour
    instead of dithered."""
    size = (int(size[0]), int(size[1]))
    lang = lang if lang in LANGS else DEFAULT_LANG
    step = min(max(int(step), 1), step_bar.STEP_COUNT)
    canvas = _field(size, flat)
    ink = style.DIMMED_INK
    draw = ImageDraw.Draw(canvas)
    step_bar.draw(draw, size, step, lang, ink)
    w, h = size
    lines = QR_LINES[lang]
    if w < h:
        m = 110
        canvas.paste(ink, ((w - 220) // 2, 230), _phone_mask(220))
        _paint_lines(canvas, TITLES[lang], w // 2, 560, w - 2 * m, 165, True, ink)
        if qr_text:
            side = 230
            real = _paint_qr(canvas, qr_text, (w - side) // 2, h - m - side - 56, side)
            draw.text((w // 2, h - m - side - 56 + real + 20), " ".join(lines),
                      font=fonts.inter_bold(32), fill=ink, anchor="ma")
        return canvas
    m = 34
    side = 170
    qx = w - m - side
    if qr_text:
        real = _paint_qr(canvas, qr_text, qx, 120, side)
        for i, line in enumerate(lines):
            draw.text((qx + real // 2, 120 + real + 14 + 24 * i), line,
                      font=fonts.inter_bold(17), fill=ink, anchor="ma")
    _paint_lines(canvas, TITLES[lang], m, 128, qx - m - 40, 84, False, ink)
    return canvas
