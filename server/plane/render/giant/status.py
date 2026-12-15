# SPDX-License-Identifier: AGPL-3.0-only
"""The calm status screens: watching, quiet hours, display off, battery empty,
no connection, updating and retired.

One composition for all of them, in portrait and landscape: a large glyph
top-left, the giant Anton title flush left (two stacked lines on a portrait
panel, one line across a landscape panel), and one small body line
bottom-left, all in French. The watching screen is white with black ink; the
kinds that ask the owner to act (`RED_KINDS`) are a solid red field; the
others are the dithered dark field. Both carry white ink. Colour themes never
apply here. Geometry is derived from the canvas size, so any size of either
orientation renders.

Must not import `layout.py`: `layout.build_canvas` dispatches into this module.
"""
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from server import device_config, display_labels
from server import panel_format as pf
from server.plane import dither
from server.plane.render import glyphs, landscape_card, landscape_common, style
from server.plane.render.giant import fonts, icons

Size = Tuple[int, int]

KINDS = ("watching", "quiet_hours", "display_off", "battery_empty",
         "no_connection", "updating", "retired")

# Giant lines by kind: stacked on a portrait panel, joined on one line on a
# landscape panel. French, like the frame's own Wi-Fi screens.
_LINES = {
    "watching": ("EN", "ATTENTE"),
    "quiet_hours": ("HEURES", "CALMES"),
    "display_off": ("ÉCRAN", "ÉTEINT"),
    "battery_empty": ("BATTERIE", "VIDE"),
    "no_connection": ("HORS", "LIGNE"),
    "updating": ("MISE", "À JOUR"),
    "retired": ("CADRE", "RETIRÉ"),
}
WATCHING_BODY_LINES = ("Le prochain avion s'affichera ici.",)
NO_LOCATION_BODY_LINES = ("Choisissez un lieu dans l'app SkyPane.",)
QUIET_HOURS_BODY_TEMPLATE = "Retour à %s"
RETIRED_BODY_LINES = ("Réactivez-le dans la console.",)
PAIRING_LEAD = "CODE"
PAIRING_BODY_LINES = (
    "Saisissez ce code dans l'app SkyPane.",
    "Il change toutes les 30 minutes environ.",
)
_BODIES = {
    "display_off": ("Rallumez-le depuis l'app SkyPane.",),
    "battery_empty": ("Branchez le câble USB-C.",),
    "no_connection": ("Nouvel essai automatique.",),
    "updating": ("Le cadre redémarre tout seul.",),
    "retired": RETIRED_BODY_LINES,
}
# Kinds that ask the owner to act: a solid red field, white ink, never
# dithered (so the flat and dithered canvases are the same).
RED_KINDS = ("no_connection", "battery_empty", "retired")
# Kinds that show the battery-low glyph and source-fault badge, as before.
_MARKED = ("watching", "quiet_hours", "display_off")

# Share of a giant line's slot its font may fill, leaving a gap between lines.
_LINE_FILL = 0.8
_GIANT_MAX_FRACTION = 330 / 1200  # of the canvas width, portrait
# A landscape title is one line, at most this share of the canvas height.
_LANDSCAPE_GIANT_FRACTION = 0.30
# Cap height reference: lines are placed by the ink top of this letter, so
# an accent above a capital never pushes its line down.
_CAP_REFERENCE = "H"


@dataclass(frozen=True)
class _Geometry:
    margin: int
    icon_top: int
    icon_h: int
    giant_top: int
    giant_bottom: int
    giant_max_px: int
    body_y: int
    body_px: int
    body_step: int


def _geometry(size: Size) -> _Geometry:
    """Portrait scales the 1200-wide design by width; landscape is designed
    from the short side: 6.9% margin, an icon 24% of the height. The icon is
    large so a screen reads from across the room."""
    w, h = size
    if w < h:
        k = w / 1200
        return _Geometry(
            margin=round(110 * k), icon_top=round(110 * k), icon_h=round(240 * k),
            giant_top=round(430 * k), giant_bottom=round(1180 * k),
            giant_max_px=round(w * _GIANT_MAX_FRACTION),
            body_y=round(1290 * k), body_px=round(40 * k), body_step=round(58 * k))
    margin = round(h * 0.069)
    body_px = round(h * 20 / 480)
    step = round(h * 28 / 480)
    body_y = h - margin - step - body_px
    return _Geometry(
        margin=margin, icon_top=margin, icon_h=round(h * 0.24),
        giant_top=round(h * 189 / 480), giant_bottom=body_y - round(h * 20 / 480),
        giant_max_px=round(h * _LANDSCAPE_GIANT_FRACTION),
        body_y=body_y, body_px=body_px, body_step=step)


def _ink_box(font: ImageFont.FreeTypeFont, line: str) -> Tuple[int, int, int, int]:
    """Ink bounding box of `line` relative to its draw origin; unlike
    `font.getbbox` it includes the left side bearing."""
    mask, (off_x, off_y) = font.getmask2(line)
    left, top, right, bottom = mask.getbbox() or (0, 0, 0, 0)
    return off_x + left, off_y + top, off_x + right, off_y + bottom


def _ink_width(font: ImageFont.FreeTypeFont, line: str) -> int:
    box = _ink_box(font, line)
    return box[2] - box[0]


def _fit_anton(line: str, max_px: int, width: int) -> ImageFont.FreeTypeFont:
    """Anton at the largest size up to `max_px` whose `line` fits `width`."""
    px = max(1, max_px)
    font = fonts.anton(px)
    measured = _ink_width(font, line)
    if measured > width:
        px = max(1, int(px * width / measured))
        font = fonts.anton(px)
        while px > 1 and _ink_width(font, line) > width:
            px -= 1
            font = fonts.anton(px)
    return font


def _body_lines(kind: str, runway_id: str, quiet_hours_until: Optional[str]) -> Tuple[str, ...]:
    if kind == "watching":
        if runway_id == display_labels.NO_LOCATION_DISPLAY_ID:
            return NO_LOCATION_BODY_LINES
        return WATCHING_BODY_LINES
    if kind == "quiet_hours":
        if isinstance(quiet_hours_until, str) and quiet_hours_until:
            return (QUIET_HOURS_BODY_TEMPLATE % quiet_hours_until,)
        return ()
    return tuple(_BODIES[kind])


def _paint_text(canvas: Image.Image, geom: _Geometry, size: Size, lines: Tuple[str, ...],
                body: Tuple[str, ...], ink: int) -> None:
    """Giant lines and body, flush left at the margin. Portrait stacks the
    lines at one shared size (the largest every line fits); landscape joins
    them on one line across the width. Lines sit on the cap height of
    `_CAP_REFERENCE`, so accents rise above it instead of moving the line."""
    draw = ImageDraw.Draw(canvas)
    width = size[0] - 2 * geom.margin
    if size[0] > size[1]:
        lines = (" ".join(lines),)
        font = _fit_anton(lines[0], geom.giant_max_px, width)
        slot = 0.0
    else:
        slot = (geom.giant_bottom - geom.giant_top) / 2
        max_px = min(geom.giant_max_px, round(slot * _LINE_FILL))
        font = fonts.anton(min(int(_fit_anton(line, max_px, width).size) for line in lines))
    cap_top = _ink_box(font, _CAP_REFERENCE)[1]
    for i, line in enumerate(lines):
        draw.text((geom.margin - _ink_box(font, line)[0], round(geom.giant_top + slot * i) - cap_top),
                  line, font=font, fill=ink)
    body_font = fonts.inter_bold(geom.body_px)
    for i, line in enumerate(body):
        draw.text((geom.margin, geom.body_y + i * geom.body_step), line, font=body_font, fill=ink)


def _paint_marks(canvas: Image.Image, size: Size, ink: int, source_fault: bool,
                 battery_low: bool) -> None:
    """Battery-low glyph and source-fault badge, drawn in the screen's ink:
    bottom of the portrait canvas, top right of the landscape one."""
    if size[0] < size[1]:
        draw = ImageDraw.Draw(canvas)
        if source_fault:
            glyphs.draw_source_fault_badge(canvas, ink, weight="bold")
        if battery_low:
            glyphs.draw_battery_icon(canvas, draw, ink)
        return
    # Top right, right-aligned to the margin, stacked: the corner above the
    # giant lines is the only free area; the bottom left holds the body text.
    margin = landscape_common.margin_for(size)
    right, y = size[0] - margin, margin
    if battery_low:
        landscape_card.draw_battery_low(canvas, size, ink, top_right=(right, y))
        y += landscape_card.battery_low_extent(size)[1] + margin // 2
    if source_fault:
        geom = SimpleNamespace(margin=margin, overlay_right=right)
        landscape_card.draw_source_fault(canvas, size, geom, ink, "bold", top_right=(right, y))


def build_status(kind: str, size: Size, *, quiet_hours_until: Optional[str] = None,
                 source_fault: bool = False, battery_low: bool = False,
                 runway_id: str = device_config.DEFAULT_RUNWAY_ID,
                 flat: bool = False) -> Image.Image:
    """"P"-mode calm status canvas of `size` for `kind` (one of `KINDS`).

    `flat` gives a two-colour canvas (black field, white ink, no dither) so
    the firmware ink masks can be extracted exactly. `battery_empty` ignores
    every other argument: its bytes depend on `size` and `flat` alone.
    """
    return _build(kind, size, quiet_hours_until, source_fault, battery_low,
                  runway_id, flat)


def build_retired(size: Size) -> Image.Image:
    """The retired frame screen of `size`, the "retired" status kind."""
    return _build("retired", size, None, False, False, device_config.DEFAULT_RUNWAY_ID, False)


def _field(kind: str, size: Size, flat: bool) -> Image.Image:
    if kind == "watching":
        return pf.new_canvas(pf.IDX_WHITE, size)
    if kind in RED_KINDS:
        return pf.new_canvas(pf.IDX_RED, size)
    if flat:
        return pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    field: Image.Image = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    return field


def _build(kind: str, size: Size, quiet_hours_until: Optional[str], source_fault: bool,
           battery_low: bool, runway_id: str, flat: bool) -> Image.Image:
    if kind not in KINDS:
        raise ValueError("unknown status kind: %r" % (kind,))
    size = (int(size[0]), int(size[1]))
    if kind == "battery_empty":
        source_fault = battery_low = False
        quiet_hours_until = None
        runway_id = device_config.DEFAULT_RUNWAY_ID
    ink = style.EMPTY_INK if kind == "watching" else style.DIMMED_INK
    canvas = _field(kind, size, flat)
    geom = _geometry(size)
    canvas.paste(ink, (geom.margin, geom.icon_top), icons.icon_mask(kind, geom.icon_h))
    _paint_text(canvas, geom, size, _LINES[kind],
                _body_lines(kind, runway_id, quiet_hours_until), ink)
    if kind in _MARKED:
        _paint_marks(canvas, size, ink, source_fault, battery_low)
    return canvas


def build_pairing(size: Size, code: str, *, flat: bool = False) -> Image.Image:
    """"P"-mode pairing canvas of `size` showing `code` (already in its
    XXXX-XXXX display form), in the calm status composition: the link glyph,
    a giant lead word, the code as the second giant line and the
    instructions bottom-left.

    `flat` gives the two-colour canvas of `build_status`. Not a status kind:
    `build_status` still refuses "pairing", and the portrait pairing screen
    keeps its own pinned composition in `pairing_image`.
    """
    size = (int(size[0]), int(size[1]))
    if flat:
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    else:
        canvas = dither.dithered_state_background(style.DIMMED_FIELD_IDX, size=size)
    geom = _geometry(size)
    ink = style.DIMMED_INK
    # The link glyph is wide: half the icon height gives it a similar weight.
    canvas.paste(ink, (geom.margin, geom.icon_top), icons.icon_mask("pairing", geom.icon_h // 2))
    _paint_text(canvas, geom, size, (PAIRING_LEAD, code), PAIRING_BODY_LINES, ink)
    return canvas
