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
server has said otherwise). The composition of the status screens
(`status.py`): a large Wi-Fi mark, the giant title WI-FI, the QR code and
one line under it. After a refused password ("failed") the screen is white
on solid red, titled REFUSÉ, with the same QR code. Every part is drawn on
the full panel, then the whole screen is fitted into the frame's visible
window (`fit_window`).
"""
import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from server import panel_format as pf
from server.plane import dither
from server.plane.render import style
from server.plane.render.giant import fonts, status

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
        "fallback": "Sans appareil photo",
        "network": "Réseau",
        "password": "Mot de passe",
        "page": "Page",
    },
    "en": {
        "fallback": "Without a camera",
        "network": "Network",
        "password": "Password",
        "page": "Page",
    },
}
# The giant title of the screen; the same word in both languages.
TITLE = "WI-FI"
# The giant title on a frame's first setup (prepared for the
# getting-started wizard, no network yet): the person is starting, not
# only choosing a Wi-Fi.
FIRST_TITLE: Dict[str, str] = {"fr": "DÉMARRAGE", "en": "SETUP"}
# The giant title after a refused password, on the red screen.
REFUSED_TITLE: Dict[str, str] = {"fr": "REFUSÉ", "en": "REFUSED"}
# The one line under the QR code, by language.
LINES: Dict[str, str] = {
    "fr": "Scannez avec votre téléphone.",
    "en": "Scan with your phone.",
}
# The one line under the QR code after a refused password.
RETRY_LINES: Dict[str, str] = {
    "fr": "Mot de passe incorrect. Rescannez.",
    "en": "Wrong password. Scan again.",
}
# Any of the three keys under the enclosure's letters A, B and C opens a
# new window (firmware/main/setup_key.c).
HINT_LINES: Dict[str, str] = {
    "fr": "Maintenez A, B ou C au dos, 3 secondes.",
    "en": "Hold A, B or C on the back for 3 seconds.",
}

# The fixed parts, each cut into its own mask: the Wi-Fi mark and the
# giant title (shared by both languages and by the hint screen), the
# first-setup title ("first"), the
# fallback block at the bottom, the line under the QR code, the refused
# screen's title ("band") and line ("retry"), the hint's line, and the
# hint's picture of the frame's back: its white ("back") and black
# ("back_ink") pixels and the red ring round the three keys ("keys").
PARTS = ("icon", "title", "fallback", "lines", "band", "retry", "hint",
         "back", "back_ink", "keys", "first")
LANG_PARTS = ("fallback", "lines", "band", "retry", "hint", "first")
SHARED_PARTS = ("icon", "title", "back", "back_ink", "keys")
# The colour each part is stamped in; White when not listed.
PART_INK: Dict[str, int] = {"back_ink": pf.IDX_BLACK, "keys": pf.IDX_RED}

ASSET_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "assets", "setup")


@dataclass(frozen=True)
class Casing:
    """Where the hint screen shows the frame's back (a two-colour render of
    the enclosure from the CAD files, the one of the welcome screen,
    server/assets/setup/casing-back-<size>.png), at (x, y)
    on the full panel, and where its keys C, B, A sit in that picture, top
    to bottom, with the drawing scale of the ring and the letters."""
    x: int
    y: int
    keys_x: int
    key_ys: Tuple[int, int, int]
    scale: float


CASINGS: Dict[Size, Casing] = {
    (1200, 1600): Casing(110, 680, 256, (235, 263, 292), 1.0),
    (800, 480): Casing(486, 52, 154, (142, 159, 177), 0.606),
}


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
    title_y: int  # cap top of the giant title
    title_max_px: int
    title_width: int
    join_qr: QrBox
    text_x: int
    text_y: int
    text_px: int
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
    landscape 800x480, before it is fitted into the visible window. The
    same composition as the status screens (`status.py`): a large mark
    top-left, the giant title, then the QR code, one line and the small
    fallback block at the bottom."""
    w, h = size
    if w < h:
        m = 110
        return SetupLayout(
            margin=m, icon_y=110, icon_px=240, icon_stroke=34,
            title_y=430, title_max_px=240, title_width=w - 2 * m,
            join_qr=QrBox(m, 700, 16, JOIN_QR_MODULES),
            text_x=m, text_y=1322, text_px=40,
            fallback_y=1400, network_x=m, pass_x=450, page_x=830,
            value_label_y=1440, value_y=1474, small_px=22, value_px=30)
    m = 34
    join = QrBox(w - 33 - (JOIN_QR_MODULES + 8) * 9, 33, 9, JOIN_QR_MODULES)
    return SetupLayout(
        margin=m, icon_y=m, icon_px=115, icon_stroke=16,
        title_y=175, title_max_px=120, title_width=join.x - 2 * m,
        join_qr=join, text_x=m, text_y=300, text_px=20,
        fallback_y=372, network_x=m, pass_x=m + 180, page_x=m + 360,
        value_label_y=396, value_y=416, small_px=13, value_px=19)


def suffix_x(size: Size) -> int:
    """Left edge of the four run-time hex digits, right after the fixed
    "SkyPane-" prefix at the value size."""
    lay = setup_layout(size)
    return lay.network_x + round(fonts.inter_bold(lay.value_px).getlength(SSID_PREFIX))


def draw_wifi(draw: ImageDraw.ImageDraw, x: int, y: int, px: int, stroke: int,
               ink: int) -> None:
    """Three arcs and a dot, the same Wi-Fi mark as the companion's rows."""
    cx, cy = x + px / 2, y + px * 0.92
    for r in (px * 0.92, px * 0.62, px * 0.32):
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=225, end=315, fill=ink,
                 width=stroke)
    dot = px * 0.08
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=ink)


def _draw_title(draw: ImageDraw.ImageDraw, lay: SetupLayout, title: str, ink: int) -> None:
    """The giant Anton title, flush left, its cap top at `lay.title_y`."""
    font = status.fit_anton(title, lay.title_max_px, lay.title_width)
    left, _top, _r, _b = status.ink_box(font, title)
    cap_top = status.ink_box(font, status.CAP_REFERENCE)[1]
    draw.text((lay.margin - left, lay.title_y - cap_top), title, font=font, fill=ink)


def _draw_fallback(draw: ImageDraw.ImageDraw, lay: SetupLayout, lang: str, ink: int) -> None:
    words = WORDS[lang]
    small = fonts.inter_bold(lay.small_px)
    _text(draw, lay.margin, lay.fallback_y, words["fallback"], small, ink)
    _text(draw, lay.network_x, lay.value_label_y, words["network"], small, ink)
    _text(draw, lay.pass_x, lay.value_label_y, words["password"], small, ink)
    _text(draw, lay.page_x, lay.value_label_y, words["page"], small, ink)
    value_font = fonts.inter_bold(lay.value_px)
    _text(draw, lay.network_x, lay.value_y, SSID_PREFIX, value_font, ink)
    _text(draw, lay.page_x, lay.value_y, PORTAL_ADDRESS, value_font, ink)


def casing_size(size: Size) -> Size:
    """(width, height) of the back's picture at panel `size`."""
    with Image.open(os.path.join(ASSET_DIR, "casing-back-%dx%d.png" % size)) as src:
        return int(src.width), int(src.height)


def _casing(size: Size) -> Casing:
    return CASINGS[(size[0], size[1])]


def _draw_back(draw: ImageDraw.ImageDraw, size: Size, white: bool, ink: int) -> None:
    """The white or the black pixels of the frame's back, plus, with the
    black ones, the letters C, B and A beside the keys."""
    cas = _casing(size)
    path = os.path.join(ASSET_DIR, "casing-back-%dx%d.png" % size)
    with Image.open(path) as src:
        pic = src.convert("1")
    lut = [0] * 256
    lut[255 if white else 0] = 255
    draw.bitmap((cas.x, cas.y), pic.convert("L").point(lut, mode="1"), fill=ink)
    if white:
        return
    font = fonts.inter_bold(round(20 * cas.scale))
    for letter, ky in zip("CBA", cas.key_ys):
        draw.text((cas.x + cas.keys_x + round(14 * cas.scale), cas.y + ky), letter,
                  font=font, fill=ink, anchor="lm")


def _draw_keys(draw: ImageDraw.ImageDraw, size: Size, ink: int) -> None:
    """The red ring round the keys C, B and A and their letters."""
    cas = _casing(size)
    s = cas.scale
    x, y = cas.x + cas.keys_x, cas.y
    draw.rounded_rectangle(
        (x - round(34 * s), y + cas.key_ys[0] - round(22 * s),
         x + round(44 * s), y + cas.key_ys[2] + round(22 * s)),
        radius=round(22 * s), outline=ink, width=max(3, round(8 * s)))


def _draw_part(draw: ImageDraw.ImageDraw, size: Size, part: str, lang: str,
               ink: int) -> None:
    lay = setup_layout(size)
    if part in ("back", "back_ink"):
        _draw_back(draw, size, part == "back", ink)
        return
    if part == "keys":
        _draw_keys(draw, size, ink)
        return
    line = {"lines": LINES, "retry": RETRY_LINES, "hint": HINT_LINES}
    if part == "icon":
        draw_wifi(draw, lay.margin, lay.icon_y, lay.icon_px, lay.icon_stroke, ink)
    elif part == "title":
        _draw_title(draw, lay, TITLE, ink)
    elif part == "band":
        _draw_title(draw, lay, REFUSED_TITLE[lang], ink)
    elif part == "first":
        _draw_title(draw, lay, FIRST_TITLE[lang], ink)
    elif part in line:
        _text(draw, lay.text_x, lay.text_y, line[part][lang], fonts.inter_bold(lay.text_px), ink)
    elif part == "fallback":
        _draw_fallback(draw, lay, lang, ink)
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
    """The part's colour (`PART_INK`, White by default) wherever the
    part's flat canvas has ink, moved down by `dy`, as the firmware stamps
    a mask."""
    flat = part_canvas(size, part, lang)
    lut = [0] * 256
    lut[style.DIMMED_INK] = 255
    mask = flat.point(lut, mode="L").convert("1")
    if dy:
        moved = Image.new("1", size, 0)
        moved.paste(mask.crop((0, 0, size[0], size[1] - dy)), (0, dy))
        mask = moved
    canvas.paste(PART_INK.get(part, pf.IDX_WHITE), (0, 0), mask)


def _field(size: Size, flat: bool, failed: bool = False) -> Image.Image:
    if failed:
        return pf.new_canvas(pf.IDX_RED, size)
    if flat:
        return pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    field: Image.Image = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    return field


def compose_fixed(canvas: Image.Image, size: Size, lang: str, failed: bool,
                  first: bool = False) -> None:
    """The fixed parts on `canvas` (a field of `size`), as the firmware
    stamps them: the mark, the fallback block, then the title (the
    first-setup one when `first`) and the line under the QR code, or their
    refused versions on a failed screen."""
    _stamp_part(canvas, size, "icon", lang)
    _stamp_part(canvas, size, "fallback", lang)
    title = "first" if first else "title"
    for part in (("band", "retry") if failed else (title, "lines")):
        _stamp_part(canvas, size, part, lang)


def build_setup(size: Size, *, flat: bool = False, lang: str = DEFAULT_LANG,
                failed: bool = False, ssid_suffix: Optional[str] = None,
                passphrase: Optional[str] = None,
                window: Optional[Window] = None, first: bool = False) -> Image.Image:
    """"P"-mode setup screen of `size` in `lang`; `failed` after a refused
    password draws it white on solid red, titled REFUSÉ; `first` titles it
    for a frame's first setup (DÉMARRAGE). With `ssid_suffix`
    and `passphrase` the QR box and the run-time characters are drawn as
    the firmware draws them; with `window` the result is fitted into that
    visible window."""
    size = (int(size[0]), int(size[1]))
    canvas = _field(size, flat, failed)
    compose_fixed(canvas, size, lang, failed, first)
    if ssid_suffix is not None and passphrase is not None:
        _draw_runtime(canvas, size, ssid_suffix, passphrase)
    return fit_window(canvas, window) if window else canvas


def build_setup_hint(size: Size, *, flat: bool = False, lang: str = DEFAULT_LANG,
                     window: Optional[Window] = None) -> Image.Image:
    """"P"-mode canvas of the hint screen left after a setup window closed
    with no network saved (the QR code it replaces no longer works, each
    window has a new passphrase): the Wi-Fi mark, the title, how to open
    a new window, in `lang`, and the frame's back with its three keys
    ringed in red."""
    size = (int(size[0]), int(size[1]))
    canvas = _field(size, flat)
    for part in ("icon", "title", "hint", "back", "back_ink", "keys"):
        _stamp_part(canvas, size, part, lang)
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
                  passphrase: str) -> None:
    lay = setup_layout(size)
    atlas = glyph_atlas(size)
    _draw_qr(canvas, lay.join_qr, join_payload(ssid_suffix, passphrase))
    _stamp_text(canvas, suffix_x(size), lay.value_y, ssid_suffix, atlas)
    _stamp_text(canvas, lay.pass_x, lay.value_y, passphrase, atlas)
