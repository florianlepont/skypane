# SPDX-License-Identifier: AGPL-3.0-only
"""The welcome screen a frame prepared for the getting-started wizard draws by
itself at the end of its preparation, before it is switched off and given.

The frame has no network yet, so like the Wi-Fi setup screen
(`setup_screen.py`) the firmware stamps ink masks cut from flat canvases
(`part_canvas`) onto its own plain black field. The composition of the status
screens: a plane mark, the giant title BIENVENUE, the frame's back seen
straight on with its power switch in yellow inside a red ring, and one line
asking to flip that switch. No QR code: switching the frame on opens its
Wi-Fi setup screen, which carries it. French only: the frame has never
talked to the server, which is what sets its language.

The back reuses the setup hint's picture and masks (`setup_screen.py`
"back" and "back_ink"), moved to `back_origin(size)`; the firmware moves its
copies of those masks the same way. It hangs like a framed photo: a white
frame, a thin black edge and a light grey mat around the casing's body,
drawn over the picture's margin; the firmware draws the same frame from the
same numbers (`frame_spec`).
"""
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw

from server import panel_format as pf
from server.plane.render import style
from server.plane.render.giant import fonts, setup_screen, status

Size = Tuple[int, int]
Box = Tuple[int, int, int, int]

TITLE = "BIENVENUE"
LINE = "Basculez l’interrupteur au dos."
# Landscape breaks the line in two beside the picture.
LANDSCAPE_LINES = ("Basculez l’interrupteur", "au dos.")

# The welcome's own parts; "back" and "back_ink" are the setup hint's.
PARTS = ("icon", "title", "line", "switch", "ring")
PART_INK: Dict[str, int] = {"switch": pf.IDX_YELLOW, "ring": pf.IDX_RED}
# Stamping order on the field: the white of the back, its black, the frame
# over the picture's margin (its white, then its black), then the switch and
# the ring. The frame has no mask: the firmware draws it.
STAMP_ORDER = ("icon", "title", "line", "back", "back_ink", "frame", "frame_ink",
               "switch", "ring")

# Where the power switch sits in the back's picture
# (server/assets/setup/casing-back-<size>.png): its body, inclusive corners.
SWITCH_BOXES: Dict[Size, Box] = {
    (1200, 1600): (241, 338, 262, 354),
    (800, 480): (146, 205, 159, 215),
}

# The plane mark, pointing up, in units of its square side; drawn turned a
# quarter to the right of up-right, like a departure.
_PLANE = (
    (0, -0.48), (0.05, -0.42), (0.05, -0.12), (0.46, 0.1), (0.46, 0.18), (0.05, 0.06),
    (0.04, 0.3), (0.16, 0.4), (0.16, 0.46), (0, 0.42), (-0.16, 0.46), (-0.16, 0.4),
    (-0.04, 0.3), (-0.05, 0.06), (-0.46, 0.18), (-0.46, 0.1), (-0.05, -0.12), (-0.05, -0.42),
)
_SUPERSAMPLE = 4

# The casing's body in the back's picture, inclusive corners: what the mat
# surrounds. The picture's margin around it is covered by the frame.
BODY_BOXES: Dict[Size, Box] = {
    (1200, 1600): (26, 29, 433, 590),
    (800, 480): (17, 19, 260, 356),
}
# (mat, edge, frame) widths in pixels, from the body outwards.
FRAME_WIDTHS: Dict[bool, Tuple[int, int, int]] = {True: (24, 3, 34), False: (10, 2, 14)}
# Top of the portrait line under the picture.
_LINE_TOP = 1440
# Room between the frame and the right edge of a landscape panel.
_LANDSCAPE_EDGE = 24


def _portrait(size: Size) -> bool:
    return size[0] < size[1]


def _geometry(size: Size) -> status._Geometry:
    return status._geometry(size)


def _frame_pad(size: Size) -> int:
    return sum(FRAME_WIDTHS[_portrait(size)])


def back_origin(size: Size) -> Tuple[int, int]:
    """Top-left corner of the back's picture on the full panel, placed so its
    framed body sits centred between the title and the line in portrait, and
    at the right, centred top to bottom, in landscape."""
    width, height = size
    left, top, right, bottom = BODY_BOXES[size]
    pad = _frame_pad(size)
    framed_h = bottom - top + 1 + 2 * pad
    if _portrait(size):
        title_bottom = _draw_title(ImageDraw.Draw(Image.new("P", size)), size, 0)
        line_top = round(_LINE_TOP * width / 1200)
        frame_top = title_bottom + (line_top - title_bottom - framed_h) // 2
        return width // 2 - (left + right + 1) // 2, frame_top + pad - top
    frame_right = width - _LANDSCAPE_EDGE
    return frame_right - pad - right, (height - framed_h) // 2 + pad - top


def back_shift(size: Size) -> Tuple[int, int]:
    """How far the welcome moves the setup hint's back masks."""
    x, y = back_origin(size)
    cas = setup_screen.CASINGS[size]
    return x - cas.x, y - cas.y


def body_box(size: Size) -> Box:
    """The casing's body on the full panel, inclusive corners."""
    x, y = back_origin(size)
    left, top, right, bottom = BODY_BOXES[size]
    return x + left, y + top, x + right, y + bottom


def frame_spec(size: Size) -> Tuple[Box, Tuple[int, int, int]]:
    """What the firmware needs to draw the frame: the body box on the panel
    and the (mat, edge, frame) widths."""
    return body_box(size), FRAME_WIDTHS[_portrait(size)]


def _frame_white(x: int, y: int, body: Box, widths: Tuple[int, int, int]) -> Optional[bool]:
    """Whether the frame round `body` paints (x, y) white (True) or black
    (False); None outside the frame. The mat is grey: one black pixel in
    four, on even rows and columns."""
    left, top, right, bottom = body
    mat, edge, frame = widths
    d = max(left - x, x - right, top - y, y - bottom)
    if d <= 0 or d > mat + edge + frame:
        return None
    if d <= mat:
        return not (x % 2 == 0 and y % 2 == 0)
    return d > mat + edge


def _plane_mask(height: int) -> Image.Image:
    side = height * _SUPERSAMPLE
    work = Image.new("L", (side, side), 0)
    ImageDraw.Draw(work).polygon(
        [(side * (0.5 + x), side * (0.5 + y)) for x, y in _PLANE], fill=255)
    work = work.rotate(-45, resample=Image.Resampling.BICUBIC)
    return work.resize((height, height), Image.Resampling.LANCZOS).point(
        lambda v: 255 if v > 128 else 0)


def _title_place(size: Size) -> Tuple[int, int, int]:
    """(font size, x, top of the cap height) of the title."""
    geom = _geometry(size)
    width, height = size
    if _portrait(size):
        font = status.fit_anton(TITLE, geom.giant_max_px, width - 2 * geom.margin)
        return int(font.size), geom.margin, geom.giant_top
    font = status.fit_anton(TITLE, round(height * 0.25), round(width * 0.56) - geom.margin)
    return int(font.size), geom.margin, round(height * 170 / 480)


def _draw_title(draw: ImageDraw.ImageDraw, size: Size, ink: int) -> int:
    """Draws the title; returns the bottom of its ink."""
    px, x, top = _title_place(size)
    font = fonts.anton(px)
    cap_top = status.ink_box(font, status.CAP_REFERENCE)[1]
    origin_y = top - cap_top
    draw.text((x - status.ink_box(font, TITLE)[0], origin_y), TITLE, font=font, fill=ink)
    return origin_y + status.ink_box(font, TITLE)[3]


def _draw_line(draw: ImageDraw.ImageDraw, size: Size, ink: int) -> None:
    geom = _geometry(size)
    font = fonts.inter_bold(geom.body_px)
    if _portrait(size):
        # Centred under the casing drawing, which is centred too.
        draw.text((size[0] // 2, round(_LINE_TOP * size[0] / 1200)), LINE, font=font, fill=ink,
                  anchor="ma")
        return
    scratch = ImageDraw.Draw(Image.new("P", size))
    y = _draw_title(scratch, size, ink) + 28
    for i, line in enumerate(LANDSCAPE_LINES):
        draw.text((geom.margin, y + i * (geom.body_px + 8)), line, font=font, fill=ink)


def switch_box(size: Size) -> Box:
    """The switch body on the full panel, inclusive corners."""
    x, y = back_origin(size)
    left, top, right, bottom = SWITCH_BOXES[size]
    return x + left, y + top, x + right, y + bottom


def _draw_ring(draw: ImageDraw.ImageDraw, size: Size, ink: int) -> None:
    left, top, right, bottom = switch_box(size)
    cx, cy = (left + right) / 2, (top + bottom) / 2
    pic_h = setup_screen.casing_size(size)[1]
    radius = pic_h * 0.05
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                 outline=ink, width=max(5, round(pic_h * 0.012)))


def _draw_frame(canvas: Image.Image, size: Size, white: bool, ink: int) -> None:
    """`ink` on the frame's white pixels (`white`) or on its black ones."""
    body, widths = frame_spec(size)
    left, top, right, bottom = body
    pad = sum(widths)
    px = canvas.load()
    assert px is not None
    for y in range(top - pad, bottom + pad + 1):
        for x in range(left - pad, right + pad + 1):
            if _frame_white(x, y, body, widths) is white:
                px[x, y] = ink


def _draw_part(canvas: Image.Image, size: Size, part: str, ink: int) -> None:
    draw = ImageDraw.Draw(canvas)
    geom = _geometry(size)
    if part == "icon":
        canvas.paste(ink, (geom.margin, geom.icon_top), _plane_mask(geom.icon_h))
    elif part == "title":
        _draw_title(draw, size, ink)
    elif part == "line":
        _draw_line(draw, size, ink)
    elif part == "switch":
        draw.rectangle(switch_box(size), fill=ink)
    elif part == "ring":
        _draw_ring(draw, size, ink)
    elif part in ("frame", "frame_ink"):
        _draw_frame(canvas, size, part == "frame", ink)
    else:
        raise ValueError("unknown welcome part %r" % (part,))


def part_canvas(size: Size, part: str) -> Image.Image:
    """Two-colour "P" canvas of one part at its place on the full panel: the
    canvas the firmware's mask of that part is cut from. "back" and
    "back_ink" are the setup hint's, moved by `back_shift`."""
    size = (int(size[0]), int(size[1]))
    if part in ("back", "back_ink"):
        hint = setup_screen.part_canvas(size, part)
        canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
        canvas.paste(hint, back_shift(size))
        return canvas
    canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)
    _draw_part(canvas, size, part, style.DIMMED_INK)
    return canvas


def _ink(part: str) -> int:
    if part in ("back_ink", "frame_ink"):
        return pf.IDX_BLACK
    return PART_INK.get(part, pf.IDX_WHITE)


def build_welcome(size: Size, *, flat: bool = False) -> Image.Image:
    """"P"-mode welcome screen of `size`, every part stamped on the field in
    `STAMP_ORDER` as the firmware stamps its masks. The field is plain black,
    so `flat` changes nothing."""
    size = (int(size[0]), int(size[1]))
    canvas = pf.new_canvas(style.DIMMED_FIELD_IDX, size)  # plain black, flat or not
    lut = [0] * 256
    lut[style.DIMMED_INK] = 255
    for part in STAMP_ORDER:
        mask = part_canvas(size, part).point(lut, mode="L").convert("1")
        canvas.paste(_ink(part), (0, 0), mask)
    return canvas
