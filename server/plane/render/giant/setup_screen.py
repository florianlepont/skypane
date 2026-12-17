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
server has said otherwise). In portrait every part is centred: the Wi-Fi
mark, the giant title WI-FI, the QR code, one line under it and the
fallback values; in landscape the QR code is on the right. A frame's first
setup adds the getting-started step bar ("step 1 of 8") and is titled
CONNEXION WI-FI. After a refused password ("failed") the screen is white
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
        "network": "Réseau",
        "password": "Mot de passe",
        "page": "Page",
    },
    "en": {
        "network": "Network",
        "password": "Password",
        "page": "Page",
    },
}
# The giant title of the screen; the same word in both languages.
TITLE = "WI-FI"
# The giant title on a frame's first setup (prepared for the
# getting-started wizard, no network yet), one entry per line: the first
# step of that wizard, under its step bar.
FIRST_TITLE: Dict[str, Tuple[str, ...]] = {
    "fr": ("CONNEXION", "WI-FI"),
    "en": ("CONNECT", "WI-FI"),
}
# The label under the first setup's step bar, as "%d" (step) and "%d" (count).
STEP_LABEL: Dict[str, str] = {"fr": "ÉTAPE %d SUR %d", "en": "STEP %d OF %d"}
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

# The fixed parts, each cut into its own mask. The hint screen's: its
# Wi-Fi mark ("icon"), giant title ("title"), line ("hint") and picture of
# the frame's back, its white ("back") and black ("back_ink") pixels and
# the red ring round the three keys ("keys"). The setup screen's: its
# mark ("mark"), title ("head"), the first setup's step bar, step label
# and title ("first") with the bar's black segments to come
# ("steps_ink"), the fallback block at the bottom, the line under the QR
# code, and the refused screen's title ("band") and line ("retry").
PARTS = ("icon", "title", "fallback", "lines", "band", "retry", "hint",
         "back", "back_ink", "keys", "first", "mark", "head", "steps_ink")
LANG_PARTS = ("fallback", "lines", "band", "retry", "hint", "first")
SHARED_PARTS = ("icon", "title", "back", "back_ink", "keys", "mark", "head", "steps_ink")
# The colour each part is stamped in; White when not listed.
PART_INK: Dict[str, int] = {
    "back_ink": pf.IDX_BLACK, "keys": pf.IDX_RED, "steps_ink": pf.IDX_BLACK}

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
    """Where the setup screen's parts go. Portrait (`centred`) puts every
    part on the panel's vertical axis: an x below is then the axis of that
    text, and the passphrase is centred on `values[1]` at run time.
    Landscape puts the QR code on the right and the rest flush left."""
    centred: bool
    margin: int
    mark: Tuple[int, int, int, int]  # x, y, size, stroke of the Wi-Fi mark
    head_x: int  # left edge (landscape) or axis (portrait) of the titles
    head_y: int  # cap top of a one-line title
    head_max_px: int
    head_width: int
    first_y: int  # cap top of the two-line first-setup title
    first_max_px: int
    bar: Tuple[int, int, int, int, int]  # x0, x1, y, thickness, gap
    step: Tuple[int, int, int]  # x, y (top), px of "STEP 1 OF 8"
    join_qr: QrBox
    text: Tuple[int, int, int]  # x, y (top), px of the line under the code
    labels: Tuple[Tuple[int, int], ...]  # network, password, page labels
    values: Tuple[Tuple[int, int], ...]  # network, password, page values
    small_px: int
    value_px: int

    @property
    def anchor(self) -> str:
        return "ma" if self.centred else "la"


@dataclass(frozen=True)
class HintLayout:
    """The hint screen's mark, title and line, flush left."""
    margin: int
    icon_y: int
    icon_px: int
    icon_stroke: int
    title_y: int  # cap top of the giant title
    title_max_px: int
    title_width: int
    text_y: int
    text_px: int


# Join payload "WIFI:T:WPA;S:SkyPane-XXXX;P:XXXXXXXX;;" is 38 bytes: version
# 3 (29 modules) at medium error correction.
JOIN_QR_MODULES = 29
STEP_COUNT = 8
# The Wi-Fi join is the first of the getting-started steps.
FIRST_STEP = 1
# Typical run-time values, used to centre the network and page columns.
_SAMPLE_VALUES = (SSID_PREFIX + "7B2C", "K4PQ9WZT", PORTAL_ADDRESS)


def _portrait_columns(w: int, label_px: int, value_px: int, lang_words) -> Tuple[
        Tuple[Tuple[int, int], ...], Tuple[Tuple[int, int], ...]]:
    small, big = fonts.inter_bold(label_px), fonts.inter_bold(value_px)
    widths = [max(big.getlength(v), max(small.getlength(words[k]) for words in lang_words))
              for v, k in zip(_SAMPLE_VALUES, ("network", "password", "page"))]
    gap = 70
    x = (w - sum(widths) - 2 * gap) / 2
    labels, values = [], []
    for i, width in enumerate(widths):
        axis = x + width / 2
        labels.append((round(axis), 1412))
        # The network and page values are drawn from their left edge; the
        # passphrase is centred on its axis at run time.
        left = axis if i == 1 else axis - big.getlength(_SAMPLE_VALUES[i]) / 2
        values.append((round(left), 1456))
        x += width + gap
    return tuple(labels), tuple(values)


def setup_layout(size: Size) -> SetupLayout:
    """Every position of the setup screen at `size`, portrait 1200x1600 or
    landscape 800x480, before it is fitted into the visible window."""
    w, h = size
    if w < h:
        m = 110
        module = 14
        side = (JOIN_QR_MODULES + 8) * module
        labels, values = _portrait_columns(w, 30, 42, WORDS.values())
        return SetupLayout(
            centred=True, margin=m, mark=(w // 2 - 70, 190, 140, 20),
            head_x=w // 2, head_y=420, head_max_px=230, head_width=w - 2 * m,
            first_y=375, first_max_px=150,
            bar=(m, w - m, 62, 14, 16), step=(w // 2, 104, 40),
            join_qr=QrBox((w - side) // 2, 738, module, JOIN_QR_MODULES),
            text=(w // 2, 1322, 40), labels=labels, values=values,
            small_px=30, value_px=42)
    m = 34
    module = 9
    side = (JOIN_QR_MODULES + 8) * module
    top = 58
    join = QrBox(w - m - side, top + ((h - top - m) - side) // 2, module, JOIN_QR_MODULES)
    room = join.x - m - 24
    rows = tuple((m, 306 + i * 40) for i in range(3))
    return SetupLayout(
        centred=False, margin=m, mark=(m, 106, 78, 11),
        head_x=m + 112, head_y=116, head_max_px=108, head_width=room - 112,
        first_y=100, first_max_px=62,
        bar=(m, w - m, 26, 7, 8), step=(m, 52, 19),
        join_qr=join, text=(m, 252, 21),
        labels=tuple((x, y + 5) for x, y in rows),
        values=tuple((m + 138, y) for _x, y in rows),
        small_px=17, value_px=25)


def hint_layout(size: Size) -> HintLayout:
    """The hint screen's positions at `size` (portrait or landscape)."""
    w, h = size
    if w < h:
        return HintLayout(margin=110, icon_y=110, icon_px=240, icon_stroke=34,
                          title_y=430, title_max_px=240, title_width=w - 220,
                          text_y=1322, text_px=40)
    join_x = w - 33 - (JOIN_QR_MODULES + 8) * 9
    return HintLayout(margin=34, icon_y=34, icon_px=115, icon_stroke=16,
                      title_y=175, title_max_px=120, title_width=join_x - 68,
                      text_y=300, text_px=20)


def suffix_x(size: Size) -> int:
    """Left edge of the four run-time hex digits, right after the fixed
    "SkyPane-" prefix at the value size."""
    lay = setup_layout(size)
    return lay.values[0][0] + round(fonts.inter_bold(lay.value_px).getlength(SSID_PREFIX))


def draw_wifi(draw: ImageDraw.ImageDraw, x: int, y: int, px: int, stroke: int,
               ink: int) -> None:
    """Three arcs and a dot, the same Wi-Fi mark as the companion's rows."""
    cx, cy = x + px / 2, y + px * 0.92
    for r in (px * 0.92, px * 0.62, px * 0.32):
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=225, end=315, fill=ink,
                 width=stroke)
    dot = px * 0.08
    draw.ellipse((cx - dot, cy - dot, cx + dot, cy + dot), fill=ink)


def _draw_lines(draw: ImageDraw.ImageDraw, lines: Tuple[str, ...], x: int, top: int,
                max_px: int, width: int, centred: bool, ink: int) -> None:
    """Giant Anton lines at one size, the first cap top at `top`, each
    flush left at `x` or centred on it."""
    font = fonts.anton(min(int(status.fit_anton(t, max_px, width).size) for t in lines))
    cap_top, cap_bottom = status.ink_box(font, status.CAP_REFERENCE)[1::2]
    step = round((cap_bottom - cap_top) * 1.22)
    for i, line in enumerate(lines):
        left, _t, right, _b = status.ink_box(font, line)
        lx = x - (right - left) / 2 - left if centred else x - left
        draw.text((lx, top + i * step - cap_top), line, font=font, fill=ink)


def _draw_title(draw: ImageDraw.ImageDraw, lay: HintLayout, title: str, ink: int) -> None:
    """The hint screen's giant title, flush left, its cap top at `lay.title_y`."""
    font = status.fit_anton(title, lay.title_max_px, lay.title_width)
    left, _top, _r, _b = status.ink_box(font, title)
    cap_top = status.ink_box(font, status.CAP_REFERENCE)[1]
    draw.text((lay.margin - left, lay.title_y - cap_top), title, font=font, fill=ink)


def _draw_steps(draw: ImageDraw.ImageDraw, lay: SetupLayout, lang: str, ink: int) -> None:
    """The done segments of the step bar and its label (the segments to
    come are the black "steps_ink" part)."""
    x0, x1, y, t, gap = lay.bar
    seg = (x1 - x0 - gap * (STEP_COUNT - 1)) / STEP_COUNT
    for i in range(FIRST_STEP):
        sx = round(x0 + i * (seg + gap))
        draw.rectangle((sx, y, round(sx + seg) - 1, y + t - 1), fill=ink)
    x, top, px = lay.step
    draw.text((x, top), STEP_LABEL[lang] % (FIRST_STEP, STEP_COUNT),
              font=fonts.inter_bold(px), fill=ink, anchor=lay.anchor)


def _draw_fallback(draw: ImageDraw.ImageDraw, lay: SetupLayout, lang: str, ink: int) -> None:
    words = WORDS[lang]
    small = fonts.inter_bold(lay.small_px)
    for (x, y), key in zip(lay.labels, ("network", "password", "page")):
        draw.text((x, y), words[key], font=small, fill=ink, anchor=lay.anchor)
    value_font = fonts.inter_bold(lay.value_px)
    _text(draw, lay.values[0][0], lay.values[0][1], SSID_PREFIX, value_font, ink)
    _text(draw, lay.values[2][0], lay.values[2][1], PORTAL_ADDRESS, value_font, ink)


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


def _draw_setup_part(draw: ImageDraw.ImageDraw, lay: SetupLayout, part: str, lang: str,
                     ink: int) -> None:
    line = {"lines": LINES, "retry": RETRY_LINES}
    if part == "mark":
        x, y, px, stroke = lay.mark
        draw_wifi(draw, x, y, px, stroke, ink)
    elif part in ("head", "band"):
        title = TITLE if part == "head" else REFUSED_TITLE[lang]
        _draw_lines(draw, (title,), lay.head_x, lay.head_y, lay.head_max_px,
                    lay.head_width, lay.centred, ink)
    elif part == "first":
        _draw_steps(draw, lay, lang, ink)
        _draw_lines(draw, FIRST_TITLE[lang], lay.head_x, lay.first_y, lay.first_max_px,
                    lay.head_width, lay.centred, ink)
    elif part == "steps_ink":
        x0, x1, y, t, gap = lay.bar
        seg = (x1 - x0 - gap * (STEP_COUNT - 1)) / STEP_COUNT
        for i in range(FIRST_STEP, STEP_COUNT):
            sx = round(x0 + i * (seg + gap))
            draw.rectangle((sx, y, round(sx + seg) - 1, y + t - 1), fill=ink)
    elif part in line:
        x, y, px = lay.text
        draw.text((x, y), line[part][lang], font=fonts.inter_bold(px), fill=ink,
                  anchor=lay.anchor)
    elif part == "fallback":
        _draw_fallback(draw, lay, lang, ink)
    else:
        raise ValueError("unknown setup part %r" % (part,))


def _draw_part(draw: ImageDraw.ImageDraw, size: Size, part: str, lang: str,
               ink: int) -> None:
    if part in ("back", "back_ink"):
        _draw_back(draw, size, part == "back", ink)
        return
    if part == "keys":
        _draw_keys(draw, size, ink)
        return
    hint = hint_layout(size)
    if part == "icon":
        draw_wifi(draw, hint.margin, hint.icon_y, hint.icon_px, hint.icon_stroke, ink)
    elif part == "title":
        _draw_title(draw, hint, TITLE, ink)
    elif part == "hint":
        _text(draw, hint.margin, hint.text_y, HINT_LINES[lang], fonts.inter_bold(hint.text_px),
              ink)
    else:
        _draw_setup_part(draw, setup_layout(size), part, lang, ink)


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
    first setup's step bar and title when `first`) and the line under the
    QR code, or their refused versions on a failed screen."""
    _stamp_part(canvas, size, "mark", lang)
    _stamp_part(canvas, size, "fallback", lang)
    if failed:
        parts: Tuple[str, ...] = ("band", "retry")
    elif first:
        parts = ("first", "steps_ink", "lines")
    else:
        parts = ("head", "lines")
    for part in parts:
        _stamp_part(canvas, size, part, lang)


def build_setup(size: Size, *, flat: bool = False, lang: str = DEFAULT_LANG,
                failed: bool = False, ssid_suffix: Optional[str] = None,
                passphrase: Optional[str] = None,
                window: Optional[Window] = None, first: bool = False) -> Image.Image:
    """"P"-mode setup screen of `size` in `lang`; `failed` after a refused
    password draws it white on solid red, titled REFUSÉ; `first` titles it
    for a frame's first setup (step bar, CONNEXION WI-FI). With `ssid_suffix`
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
    _stamp_text(canvas, suffix_x(size), lay.values[0][1], ssid_suffix, atlas)
    _stamp_text(canvas, pass_x(size, passphrase), lay.values[1][1], passphrase, atlas)


def pass_x(size: Size, passphrase: str) -> int:
    """Left edge of the run-time passphrase: centred on its column's axis
    in portrait (the sum of its glyph advances, as the firmware measures
    it), flush left in landscape."""
    lay = setup_layout(size)
    x = lay.values[1][0]
    if not lay.centred:
        return x
    atlas = glyph_atlas(size)
    return x - sum(atlas[c].advance for c in passphrase) // 2
