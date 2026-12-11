# SPDX-License-Identifier: AGPL-3.0-only
"""The Wi-Fi setup screen a frame draws by itself when it has no network.

The firmware cannot ask the server for this screen (it has no network), so
the server only provides its fixed part: `build_setup(size, flat=True)` is
the two-colour canvas the firmware's ink mask is cut from, and
`setup_layout(size)` the boxes the firmware fills at run time (the two QR
codes, the four hex digits of the access point name and the passphrase).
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
LEAD = "WI-FI"
NETWORK_LABEL = "Réseau · Network"
PASS_LABEL = "Mot de passe · Password"
SCAN_LINES = (
    "1. Scannez ce code avec",
    "l'appareil photo.",
    "Scan this code with",
    "your phone camera.",
)
BODY_LINES = (
    "2. Une page s'ouvre, sinon allez sur " + PORTAL_ADDRESS,
    "3. Choisissez votre box et son mot de passe.",
    "A page opens (or go to " + PORTAL_ADDRESS + "): choose your network.",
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
    icon_h: int
    label_y: int
    label_px: int
    lead_y: int
    lead_px: int
    join_qr: QrBox
    addr_qr: QrBox
    scan_x: int
    scan_y: int
    scan_px: int
    scan_step: int
    network_label_y: int
    network_y: int
    pass_label_y: int
    pass_y: int
    small_px: int
    value_px: int
    body_y: int
    body_px: int
    body_step: int


# Join payload "WIFI:T:WPA;S:SkyPane-XXXX;P:XXXXXXXX;;" is 38 bytes: version
# 3 (29 modules) at medium error correction; the address URL is version 2.
JOIN_QR_MODULES = 29
ADDR_QR_MODULES = 25


def setup_layout(size: Size) -> SetupLayout:
    """Every position of the setup screen at `size`, portrait 1200x1600 or
    landscape 800x480."""
    w, h = size
    if w < h:
        m = 110
        join = QrBox(m, 680, 10, JOIN_QR_MODULES)
        addr_side = (ADDR_QR_MODULES + 8) * 8
        return SetupLayout(
            margin=m, icon_h=120, label_y=262, label_px=52,
            lead_y=360, lead_px=230,
            join_qr=join, addr_qr=QrBox(w - m - addr_side, 1110, 8, ADDR_QR_MODULES),
            scan_x=m + join.side + 50, scan_y=730, scan_px=40, scan_step=58,
            network_label_y=1110, network_y=1160, pass_label_y=1260, pass_y=1310,
            small_px=34, value_px=72,
            body_y=1440, body_px=32, body_step=46)
    m = 33
    join = QrBox(w - m - (JOIN_QR_MODULES + 8) * 6, m, 6, JOIN_QR_MODULES)
    addr_side = (ADDR_QR_MODULES + 8) * 4
    return SetupLayout(
        margin=m, icon_h=50, label_y=93, label_px=20,
        lead_y=118, lead_px=62,
        join_qr=join, addr_qr=QrBox(w - m - addr_side, m + join.side + 14, 4,
                                    ADDR_QR_MODULES),
        scan_x=m, scan_y=196, scan_px=17, scan_step=22,
        network_label_y=232, network_y=250, pass_label_y=300, pass_y=318,
        small_px=15, value_px=36,
        body_y=h - m - 2 * 21 - 18, body_px=16, body_step=21)


def _scan_lines(size: Size) -> Tuple[str, ...]:
    # Landscape has no room beside the code: the two languages share a line.
    if size[0] < size[1]:
        return SCAN_LINES
    return ("1. Scannez le code / Scan the code",)


def _body_lines(size: Size) -> Tuple[str, ...]:
    if size[0] < size[1]:
        return BODY_LINES
    return (
        "2. Une page s'ouvre, sinon " + PORTAL_ADDRESS,
        "3. Choisissez votre box et son mot de passe.",
        "A page opens, or go to " + PORTAL_ADDRESS + ".",
    )


def suffix_x(size: Size) -> int:
    """Left edge of the four run-time hex digits, right after the fixed
    "SkyPane-" prefix at the value size."""
    lay = setup_layout(size)
    return lay.margin + round(fonts.inter_bold(lay.value_px).getlength(SSID_PREFIX))


def build_setup(size: Size, *, flat: bool = False, ssid_suffix: Optional[str] = None,
                passphrase: Optional[str] = None) -> Image.Image:
    """"P"-mode setup canvas of `size`. With `flat` and no run-time values
    it is the fixed part only, two colours, the canvas the firmware mask is
    cut from. With `ssid_suffix` and `passphrase` it is a preview of what a
    frame shows: the QR boxes and the run-time characters drawn as the
    firmware draws them."""
    size = (int(size[0]), int(size[1]))
    lay = setup_layout(size)
    ink = style.DIMMED_INK
    if flat:
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    else:
        canvas = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    canvas.paste(ink, (lay.margin, lay.margin if size[0] > size[1] else 120),
                 icons.icon_mask("pairing", lay.icon_h))
    draw = ImageDraw.Draw(canvas)
    _text(draw, lay.margin, lay.label_y, LABEL, fonts.inter_bold(lay.label_px), ink)
    _text(draw, lay.margin, lay.lead_y, LEAD, fonts.anton(lay.lead_px), ink)
    scan_font = fonts.inter_bold(lay.scan_px)
    for i, line in enumerate(_scan_lines(size)):
        _text(draw, lay.scan_x, lay.scan_y + i * lay.scan_step, line, scan_font, ink)
    small = fonts.inter_bold(lay.small_px)
    _text(draw, lay.margin, lay.network_label_y, NETWORK_LABEL, small, ink)
    _text(draw, lay.margin, lay.pass_label_y, PASS_LABEL, small, ink)
    _text(draw, lay.margin, lay.network_y, SSID_PREFIX, fonts.inter_bold(lay.value_px), ink)
    body = fonts.inter_bold(lay.body_px)
    for i, line in enumerate(_body_lines(size)):
        _text(draw, lay.margin, lay.body_y + i * lay.body_step, line, body, ink)
    if ssid_suffix is not None and passphrase is not None:
        _draw_runtime(canvas, size, ssid_suffix, passphrase)
    return canvas


def _text(draw: ImageDraw.ImageDraw, x: int, y: int, line: str,
          font: ImageFont.FreeTypeFont, ink: int) -> None:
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
    _draw_qr(canvas, lay.addr_qr, PORTAL_URL)
    _stamp_text(canvas, suffix_x(size), lay.network_y, ssid_suffix, atlas)
    _stamp_text(canvas, lay.margin, lay.pass_y, passphrase, atlas)
