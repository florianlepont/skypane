# SPDX-License-Identifier: AGPL-3.0-only
"""The Wi-Fi setup screen a frame draws by itself when it has no network.

The firmware cannot ask the server for this screen (it has no network), so
the server only provides its fixed part: `build_setup(size, flat=True)` is
the two-colour canvas the firmware's ink mask is cut from, and
`setup_layout(size)` the places the firmware fills at run time (the join QR
code, the four hex digits of the access point name and the passphrase).
The name and passphrase are the fallback for a phone that does not read
the QR code, so they are printed small, under the code.
`glyph_atlas(size)` is the font those run-time characters are drawn with.

French first, English second: the screen is read by the person setting the
frame up, not by the owner. Same calm composition as the status screens:
dithered dark field, white ink, the link glyph top-left.
"""
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from server import panel_format as pf
from server.plane import dither
from server.plane.render import style
from server.plane.render.giant import fonts, icons

Size = Tuple[int, int]

SSID_PREFIX = "SkyPane-"
PORTAL_ADDRESS = "192.168.4.1"
PORTAL_URL = "http://" + PORTAL_ADDRESS
# Four hex digits of the MAC (the access point name) and the passphrase
# alphabet: no 0/O, 1/I/L, so a passphrase is never misread on the panel.
SSID_SUFFIX_CHARS = "0123456789ABCDEF"
PASS_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
ATLAS_CHARS = "".join(sorted(set(SSID_SUFFIX_CHARS + PASS_CHARS)))
SSID_SUFFIX_LEN = 4
PASS_LEN = 8

LABEL = "CONFIGURATION WI-FI"
FALLBACK_LABEL = "Si le code ne marche pas · If the code does not work"
NETWORK_LABEL = "Réseau · Network"
PASS_LABEL = "Mot de passe · Password"
PAGE_LABEL = "Page"
PORTRAIT_LINES = (
    "Scannez ce code avec l'appareil",
    "photo de votre téléphone.",
    "",
    "Scan this code with your phone camera.",
)
LANDSCAPE_LINES = (
    "Scannez ce code avec",
    "l'appareil photo du téléphone.",
    "",
    "Scan with your phone camera.",
)


@dataclass(frozen=True)
class QrBox:
    """A white square at (x, y) holding a QR symbol of `modules` modules
    plus a four-module quiet zone, `module_px` pixels per module."""
    x: int
    y: int
    module_px: int
    modules: int

    @property
    def side(self) -> int:
        return (self.modules + 8) * self.module_px


@dataclass(frozen=True)
class SetupLayout:
    margin: int
    icon_y: int
    icon_h: int
    label_y: int
    label_px: int
    join_qr: QrBox
    text_x: int
    text_y: int
    text_px: int
    text_step: int
    fallback_y: int
    network_x: int
    pass_x: int
    page_x: int
    value_label_y: int
    value_y: int
    small_px: int
    value_px: int


# Join payload "WIFI:T:WPA;S:SkyPane-XXXX;P:XXXXXXXX;;" is 38 bytes: version
# 3 (29 modules) at medium error correction.
JOIN_QR_MODULES = 29


def setup_layout(size: Size) -> SetupLayout:
    """Every position of the setup screen at `size`, portrait 1200x1600 or
    landscape 800x480."""
    w, h = size
    if w < h:
        m = 110
        return SetupLayout(
            margin=m, icon_y=120, icon_h=120, label_y=262, label_px=52,
            join_qr=QrBox(m, 380, 12, JOIN_QR_MODULES),
            text_x=m, text_y=880, text_px=40, text_step=58,
            fallback_y=1400, network_x=m, pass_x=450, page_x=830,
            value_label_y=1440, value_y=1472, small_px=24, value_px=28)
    m = 33
    join = QrBox(w - m - (JOIN_QR_MODULES + 8) * 7, m, 7, JOIN_QR_MODULES)
    return SetupLayout(
        margin=m, icon_y=m, icon_h=50, label_y=93, label_px=20,
        join_qr=join, text_x=m, text_y=136, text_px=18, text_step=24,
        fallback_y=372, network_x=m, pass_x=m + 180, page_x=m + 360,
        value_label_y=394, value_y=411, small_px=13, value_px=18)


def _lines(size: Size) -> Tuple[str, ...]:
    return PORTRAIT_LINES if size[0] < size[1] else LANDSCAPE_LINES


def suffix_x(size: Size) -> int:
    """Left edge of the four run-time hex digits, right after the fixed
    "SkyPane-" prefix at the value size."""
    lay = setup_layout(size)
    return lay.network_x + round(fonts.inter_bold(lay.value_px).getlength(SSID_PREFIX))


def build_setup(size: Size, *, flat: bool = False, ssid_suffix: Optional[str] = None,
                passphrase: Optional[str] = None) -> Image.Image:
    """"P"-mode setup canvas of `size`. With `flat` and no run-time values
    it is the fixed part only, two colours, the canvas the firmware mask is
    cut from. With `ssid_suffix` and `passphrase` it is a preview of what a
    frame shows: the QR box and the run-time characters drawn as the
    firmware draws them."""
    size = (int(size[0]), int(size[1]))
    lay = setup_layout(size)
    ink = style.DIMMED_INK
    if flat:
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    else:
        canvas = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    canvas.paste(ink, (lay.margin, lay.icon_y), icons.icon_mask("pairing", lay.icon_h))
    draw = ImageDraw.Draw(canvas)
    _text(draw, lay.margin, lay.label_y, LABEL, fonts.inter_bold(lay.label_px), ink)
    text_font = fonts.inter_bold(lay.text_px)
    for i, line in enumerate(_lines(size)):
        _text(draw, lay.text_x, lay.text_y + i * lay.text_step, line, text_font, ink)
    small = fonts.inter_bold(lay.small_px)
    _text(draw, lay.margin, lay.fallback_y, FALLBACK_LABEL, small, ink)
    _text(draw, lay.network_x, lay.value_label_y, NETWORK_LABEL, small, ink)
    _text(draw, lay.pass_x, lay.value_label_y, PASS_LABEL, small, ink)
    _text(draw, lay.page_x, lay.value_label_y, PAGE_LABEL, small, ink)
    value_font = fonts.inter_bold(lay.value_px)
    _text(draw, lay.network_x, lay.value_y, SSID_PREFIX, value_font, ink)
    _text(draw, lay.page_x, lay.value_y, PORTAL_ADDRESS, value_font, ink)
    if ssid_suffix is not None and passphrase is not None:
        _draw_runtime(canvas, size, ssid_suffix, passphrase)
    return canvas


# The screen left after a setup window closed with no network saved: the
# QR code it replaces no longer works (each window has a new passphrase),
# so it only says how to open a new window. Any of the three keys under
# the enclosure's letters A, B and C does it (firmware/main/setup_key.c).
HINT_LINES = ("Maintenez A, B ou C", "pendant 5 secondes.")
HINT_EN = "Hold A, B or C for 5 seconds."


@dataclass(frozen=True)
class HintLayout:
    y: int
    px: int
    step: int
    en_gap: int


def hint_layout(size: Size) -> HintLayout:
    """Where the hint's sentence sits, under the setup screen's icon and
    label, at `size`."""
    if size[0] < size[1]:
        return HintLayout(y=420, px=96, step=124, en_gap=40)
    return HintLayout(y=150, px=40, step=52, en_gap=16)


def build_setup_hint(size: Size, *, flat: bool = False) -> Image.Image:
    """"P"-mode canvas of the hint screen at `size`: the setup screen's
    icon and label, the French sentence in large type, the English one
    small under it. `flat` gives the two-colour canvas the firmware mask
    is cut from."""
    size = (int(size[0]), int(size[1]))
    lay = setup_layout(size)
    hint = hint_layout(size)
    ink = style.DIMMED_INK
    if flat:
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    else:
        canvas = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    canvas.paste(ink, (lay.margin, lay.icon_y), icons.icon_mask("pairing", lay.icon_h))
    draw = ImageDraw.Draw(canvas)
    _text(draw, lay.margin, lay.label_y, LABEL, fonts.inter_bold(lay.label_px), ink)
    big = fonts.inter_bold(hint.px)
    for i, line in enumerate(HINT_LINES):
        _text(draw, lay.margin, hint.y + i * hint.step, line, big, ink)
    en_y = hint.y + len(HINT_LINES) * hint.step + hint.en_gap
    _text(draw, lay.margin, en_y, HINT_EN, fonts.inter_bold(lay.text_px), ink)
    return canvas


def _text(draw: ImageDraw.ImageDraw, x: int, y: int, line: str,
          font: ImageFont.FreeTypeFont, ink: int) -> None:
    if line:
        draw.text((x, y), line, font=font, fill=ink)


@dataclass(frozen=True)
class Glyph:
    off_x: int
    off_y: int
    w: int
    h: int
    advance: int
    bits: bytes  # MSB-first rows, stride (w + 7) // 8


def glyph_atlas(size: Size) -> Dict[str, Glyph]:
    """The run-time characters at the value size of `size`, one bit per
    pixel, as Pillow draws them in a "P" canvas (no anti-aliasing)."""
    font = fonts.inter_bold(setup_layout(size).value_px)
    atlas = {}
    for ch in ATLAS_CHARS:
        mask, (off_x, off_y) = font.getmask2(ch, mode="1")
        w, h = mask.size
        stride = (w + 7) // 8
        bits = bytearray(stride * h)
        for row in range(h):
            for col in range(w):
                if mask.getpixel((col, row)):
                    bits[row * stride + col // 8] |= 0x80 >> (col % 8)
        atlas[ch] = Glyph(off_x, off_y, w, h, round(font.getlength(ch)), bytes(bits))
    return atlas


def _stamp_text(canvas: Image.Image, x: int, y: int, text: str,
                atlas: Dict[str, Glyph]) -> None:
    px = canvas.load()
    assert px is not None
    for ch in text:
        g = atlas[ch]
        stride = (g.w + 7) // 8
        for row in range(g.h):
            for col in range(g.w):
                if g.bits[row * stride + col // 8] & (0x80 >> (col % 8)):
                    px[x + g.off_x + col, y + g.off_y + row] = pf.IDX_WHITE
        x += g.advance


def join_payload(ssid_suffix: str, passphrase: str) -> str:
    return "WIFI:T:WPA;S:%s%s;P:%s;;" % (SSID_PREFIX, ssid_suffix, passphrase)


def _draw_qr(canvas: Image.Image, box: QrBox, text: str) -> None:
    from server.label_qr import qr_matrix
    matrix = qr_matrix(text)
    if len(matrix) != box.modules:
        raise ValueError("QR of %r has %d modules, layout expects %d"
                         % (text, len(matrix), box.modules))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((box.x, box.y, box.x + box.side - 1, box.y + box.side - 1),
                   fill=pf.IDX_WHITE)
    q = 4 * box.module_px
    for my, row in enumerate(matrix):
        for mx, dark in enumerate(row):
            if dark:
                x0 = box.x + q + mx * box.module_px
                y0 = box.y + q + my * box.module_px
                draw.rectangle((x0, y0, x0 + box.module_px - 1, y0 + box.module_px - 1),
                               fill=pf.IDX_BLACK)


def _draw_runtime(canvas: Image.Image, size: Size, ssid_suffix: str,
                  passphrase: str) -> None:
    lay = setup_layout(size)
    atlas = glyph_atlas(size)
    _draw_qr(canvas, lay.join_qr, join_payload(ssid_suffix, passphrase))
    _stamp_text(canvas, suffix_x(size), lay.value_y, ssid_suffix, atlas)
    _stamp_text(canvas, lay.pass_x, lay.value_y, passphrase, atlas)
