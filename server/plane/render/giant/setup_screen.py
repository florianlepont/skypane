# SPDX-License-Identifier: AGPL-3.0-only
"""The Wi-Fi setup screen a frame draws by itself when it has no network.

The firmware cannot ask the server for this screen (it has no network), so
the server provides its fixed parts as ink masks cut from flat canvases
(`part_canvas`), and `setup_layout(size)` the places the firmware fills at
run time: the join QR code, the four hex digits of the access point name
and the passphrase. The name and passphrase are the fallback for a phone
that does not read the QR code, so they are printed small, at the bottom.
`glyph_atlas(size)` is the font those run-time characters are drawn with.

One language per screen, the frame's companion language (French until the
server has said otherwise). No title: a Wi-Fi mark, then the sentence.
After a refused password the same screen opens with a red band under the
mark ("failed"), and the sentence (and on a portrait panel the QR code)
moves down to make room. Every part is drawn on the full panel, then the
whole screen is fitted into the frame's visible window (`fit_window`).
"""
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from server import panel_format as pf
from server.plane import dither
from server.plane.render import style
from server.plane.render.giant import fonts

Size = Tuple[int, int]
Window = Tuple[int, int, int, int]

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

LANGS = ("fr", "en")
DEFAULT_LANG = "fr"

WORDS: Dict[str, Dict[str, str]] = {
    "fr": {
        "fallback": "Si le code ne marche pas",
        "network": "Réseau",
        "password": "Mot de passe",
        "page": "Page",
        "refused": "Mot de passe incorrect, réessayez",
    },
    "en": {
        "fallback": "If the code does not work",
        "network": "Network",
        "password": "Password",
        "page": "Page",
        "refused": "Wrong password, try again",
    },
}
# The sentence under the mark, by language then orientation.
LINES: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "fr": {
        "portrait": ("Scannez ce code avec l'appareil", "photo de votre téléphone."),
        "landscape": ("Scannez ce code avec", "l'appareil photo du téléphone."),
    },
    "en": {
        "portrait": ("Scan this code with", "your phone camera."),
        "landscape": ("Scan this code with", "your phone camera."),
    },
}
# Any of the three keys under the enclosure's letters A, B and C opens a
# new window (firmware/main/setup_key.c).
HINT_LINES: Dict[str, Tuple[str, ...]] = {
    "fr": ("Maintenez A, B ou C", "pendant 3 secondes."),
    "en": ("Hold A, B or C", "for 3 seconds."),
}

# The fixed parts, each cut into its own mask: the Wi-Fi mark (shared by
# both languages and by the hint screen), the fallback block at the bottom,
# the sentence, the refused band's words, and the hint's sentence.
PARTS = ("icon", "fallback", "lines", "band", "hint")
LANG_PARTS = ("fallback", "lines", "band", "hint")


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
    icon_px: int
    icon_stroke: int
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
    band: Window
    band_px: int
    band_pad: int
    fail_shift: int
    fail_qr_shift: int
    hint_y: int
    hint_px: int
    hint_step: int


# Join payload "WIFI:T:WPA;S:SkyPane-XXXX;P:XXXXXXXX;;" is 38 bytes: version
# 3 (29 modules) at medium error correction.
JOIN_QR_MODULES = 29


def setup_layout(size: Size) -> SetupLayout:
    """Every position of the setup screen at `size`, portrait 1200x1600 or
    landscape 800x480, before it is fitted into the visible window."""
    w, h = size
    if w < h:
        m = 110
        return SetupLayout(
            margin=m, icon_y=110, icon_px=150, icon_stroke=20,
            join_qr=QrBox(m, 320, 12, JOIN_QR_MODULES),
            text_x=m, text_y=844, text_px=44, text_step=62,
            fallback_y=1400, network_x=m, pass_x=450, page_x=830,
            value_label_y=1440, value_y=1474, small_px=22, value_px=30,
            band=(m, 320, w - 2 * m, 100), band_px=48, band_pad=26,
            fail_shift=150, fail_qr_shift=150,
            hint_y=420, hint_px=96, hint_step=124)
    m = 34
    join = QrBox(w - 33 - (JOIN_QR_MODULES + 8) * 7, 33, 7, JOIN_QR_MODULES)
    return SetupLayout(
        margin=m, icon_y=m, icon_px=70, icon_stroke=10,
        join_qr=join, text_x=m, text_y=124, text_px=20, text_step=28,
        fallback_y=372, network_x=m, pass_x=m + 180, page_x=m + 360,
        value_label_y=396, value_y=416, small_px=13, value_px=19,
        band=(m, 124, 440, 52), band_px=24, band_pad=14,
        fail_shift=76, fail_qr_shift=0,
        hint_y=150, hint_px=40, hint_step=52)


def _lines(size: Size, lang: str) -> Tuple[str, ...]:
    return LINES[lang]["portrait" if size[0] < size[1] else "landscape"]


def suffix_x(size: Size) -> int:
    """Left edge of the four run-time hex digits, right after the fixed
    "SkyPane-" prefix at the value size."""
    lay = setup_layout(size)
    return lay.network_x + round(fonts.inter_bold(lay.value_px).getlength(SSID_PREFIX))


def _draw_wifi(draw: ImageDraw.ImageDraw, x: int, y: int, px: int, stroke: int,
               ink: int) -> None:
    """Three arcs and a dot, the same Wi-Fi mark as the companion's rows."""
    cx, cy = x + px / 2, y + px * 0.92
    for r in (px * 0.92, px * 0.62, px * 0.32):
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=225, end=315, fill=ink,
                 width=stroke)
    dot = px * 0.08
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=ink)


def _draw_part(draw: ImageDraw.ImageDraw, size: Size, part: str, lang: str,
               ink: int) -> None:
    lay = setup_layout(size)
    words = WORDS[lang]
    if part == "icon":
        _draw_wifi(draw, lay.margin, lay.icon_y, lay.icon_px, lay.icon_stroke, ink)
    elif part == "lines":
        font = fonts.inter_bold(lay.text_px)
        for i, line in enumerate(_lines(size, lang)):
            _text(draw, lay.text_x, lay.text_y + i * lay.text_step, line, font, ink)
    elif part == "band":
        bx, by, _bw, _bh = lay.band
        _text(draw, bx + lay.band_pad, by + lay.band_pad, words["refused"],
              fonts.inter_bold(lay.band_px), ink)
    elif part == "hint":
        font = fonts.inter_bold(lay.hint_px)
        for i, line in enumerate(HINT_LINES[lang]):
            _text(draw, lay.margin, lay.hint_y + i * lay.hint_step, line, font, ink)
    elif part == "fallback":
        small = fonts.inter_bold(lay.small_px)
        _text(draw, lay.margin, lay.fallback_y, words["fallback"], small, ink)
        _text(draw, lay.network_x, lay.value_label_y, words["network"], small, ink)
        _text(draw, lay.pass_x, lay.value_label_y, words["password"], small, ink)
        _text(draw, lay.page_x, lay.value_label_y, words["page"], small, ink)
        value_font = fonts.inter_bold(lay.value_px)
        _text(draw, lay.network_x, lay.value_y, SSID_PREFIX, value_font, ink)
        _text(draw, lay.page_x, lay.value_y, PORTAL_ADDRESS, value_font, ink)
    else:
        raise ValueError("unknown setup part %r" % (part,))


def part_canvas(size: Size, part: str, lang: str = DEFAULT_LANG) -> Image.Image:
    """Two-colour "P" canvas of one fixed part at its normal place on the
    full panel: the canvas the firmware's mask of that part is cut from."""
    size = (int(size[0]), int(size[1]))
    canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    _draw_part(ImageDraw.Draw(canvas), size, part, lang, style.DIMMED_INK)
    return canvas


def _stamp_part(canvas: Image.Image, size: Size, part: str, lang: str,
                dy: int = 0) -> None:
    """White wherever the part's flat canvas has ink, moved down by `dy`,
    as the firmware stamps a mask."""
    flat = part_canvas(size, part, lang)
    lut = [0] * 256
    lut[style.DIMMED_INK] = 255
    mask = flat.point(lut, mode="L").convert("1")
    if dy:
        moved = Image.new("1", size, 0)
        moved.paste(mask.crop((0, 0, size[0], size[1] - dy)), (0, dy))
        mask = moved
    canvas.paste(pf.IDX_WHITE, (0, 0), mask)


def _field(size: Size, flat: bool) -> Image.Image:
    if flat:
        return pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    return dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)


def compose_fixed(canvas: Image.Image, size: Size, lang: str, failed: bool) -> None:
    """The fixed parts on `canvas` (a field of `size`), as the firmware
    stamps them: the mark, the fallback block, then the sentence, under the
    red band on a failed screen."""
    lay = setup_layout(size)
    _stamp_part(canvas, size, "icon", lang)
    _stamp_part(canvas, size, "fallback", lang)
    _stamp_part(canvas, size, "lines", lang, lay.fail_shift if failed else 0)
    if failed:
        bx, by, bw, bh = lay.band
        ImageDraw.Draw(canvas).rectangle((bx, by, bx + bw - 1, by + bh - 1), fill=pf.IDX_RED)
        _stamp_part(canvas, size, "band", lang)


def build_setup(size: Size, *, flat: bool = False, lang: str = DEFAULT_LANG,
                failed: bool = False, ssid_suffix: Optional[str] = None,
                passphrase: Optional[str] = None,
                window: Optional[Window] = None) -> Image.Image:
    """"P"-mode setup screen of `size` in `lang`, `failed` after a refused
    password. With `ssid_suffix` and `passphrase` the QR box and the
    run-time characters are drawn as the firmware draws them; with
    `window` the result is fitted into that visible window."""
    size = (int(size[0]), int(size[1]))
    canvas = _field(size, flat)
    compose_fixed(canvas, size, lang, failed)
    if ssid_suffix is not None and passphrase is not None:
        _draw_runtime(canvas, size, ssid_suffix, passphrase, failed)
    return fit_window(canvas, window) if window else canvas


def build_setup_hint(size: Size, *, flat: bool = False, lang: str = DEFAULT_LANG,
                     window: Optional[Window] = None) -> Image.Image:
    """"P"-mode canvas of the hint screen left after a setup window closed
    with no network saved (the QR code it replaces no longer works, each
    window has a new passphrase): the Wi-Fi mark and how to open a new
    window, in `lang`."""
    size = (int(size[0]), int(size[1]))
    canvas = _field(size, flat)
    _stamp_part(canvas, size, "icon", lang)
    _stamp_part(canvas, size, "hint", lang)
    return fit_window(canvas, window) if window else canvas


def window_source(dest: int, origin: int, length: int, full: int) -> int:
    """The source pixel of destination pixel `dest` when a span of `full`
    pixels is shrunk into `length` pixels starting at `origin`: the nearest
    source to the destination pixel's centre. Same integer formula as the
    firmware (setup_screen.c)."""
    return ((2 * (dest - origin) + 1) * full) // (2 * length)


def fit_window(canvas: Image.Image, window: Window) -> Image.Image:
    """`canvas` shrunk into `window` (x, y, w, h) by nearest pixel, black
    around it, as the firmware does before drawing a setup screen."""
    full_w, full_h = canvas.size
    x, y, w, h = window
    if (x, y, w, h) == (0, 0, full_w, full_h):
        return canvas
    src = canvas.tobytes()
    cols = [window_source(d, x, w, full_w) for d in range(x, x + w)]
    out = bytearray(full_w * full_h)  # pf.IDX_BLACK is 0
    for d in range(y, y + h):
        row = window_source(d, y, h, full_h) * full_w
        base = d * full_w + x
        out[base:base + w] = bytes(src[row + c] for c in cols)
    fitted = Image.frombytes("P", canvas.size, bytes(out))
    fitted.putpalette(canvas.getpalette() or [])
    return fitted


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
                  passphrase: str, failed: bool = False) -> None:
    lay = setup_layout(size)
    atlas = glyph_atlas(size)
    box = lay.join_qr
    if failed:
        box = QrBox(box.x, box.y + lay.fail_qr_shift, box.module_px, box.modules)
    _draw_qr(canvas, box, join_payload(ssid_suffix, passphrase))
    _stamp_text(canvas, suffix_x(size), lay.value_y, ssid_suffix, atlas)
    _stamp_text(canvas, lay.pass_x, lay.value_y, passphrase, atlas)
