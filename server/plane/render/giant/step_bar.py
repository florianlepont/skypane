# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started step bar the frame's wizard screens share: eight
segments across the top, the done ones in ink and the rest grey (a
white-and-black checker on the black field), and
"ÉTAPE n SUR 9" under it, centred on a portrait panel and flush left on a
landscape one. The same bar heads the phone's wizard pages."""
from typing import Dict, NamedTuple, Optional, Tuple

from PIL import ImageDraw

from server import panel_format as pf
from server.plane.render.giant import fonts

Size = Tuple[int, int]

STEP_COUNT = 9
LABELS: Dict[str, str] = {"fr": "ÉTAPE %d SUR %d", "en": "STEP %d OF %d"}


class Geometry(NamedTuple):
    centred: bool
    x0: int
    x1: int
    y: int
    thickness: int
    gap: int
    label_x: int
    label_y: int  # top of the label
    label_px: int


def geometry(size: Size) -> Geometry:
    """Where the bar and its label go on a panel of `size`."""
    w, h = size
    if w < h:
        m = 110
        return Geometry(True, m, w - m, 62, 14, 16, w // 2, 104, 40)
    m = 34
    return Geometry(False, m, w - m, 26, 7, 8, m, 52, 19)


def _segments(geom: Geometry):
    seg = (geom.x1 - geom.x0 - geom.gap * (STEP_COUNT - 1)) / STEP_COUNT
    for i in range(STEP_COUNT):
        x = round(geom.x0 + i * (seg + geom.gap))
        yield i, (x, geom.y, round(x + seg) - 1, geom.y + geom.thickness - 1)


def draw_done(draw: ImageDraw.ImageDraw, size: Size, step: int, lang: str, ink: int) -> None:
    """The segments up to `step` and the label, in `ink`."""
    geom = geometry(size)
    for i, box in _segments(geom):
        if i < step:
            draw.rectangle(box, fill=ink)
    draw.text((geom.label_x, geom.label_y), LABELS[lang] % (step, STEP_COUNT),
              font=fonts.inter_bold(geom.label_px), fill=ink,
              anchor="ma" if geom.centred else "la")


def draw_todo(draw: ImageDraw.ImageDraw, size: Size, step: int, ink: int) -> None:
    """The segments after `step` as grey on the black field: `ink` on every
    other pixel, in a checker, so the panel's two inks read as a mid tone."""
    for i, (x0, y0, x1, y1) in _segments(geometry(size)):
        if i >= step:
            for y in range(y0, y1 + 1):
                draw.point([(x, y) for x in range(x0 + (x0 + y) % 2, x1 + 1, 2)], fill=ink)


def draw(draw_: ImageDraw.ImageDraw, size: Size, step: int, lang: str, ink: int,
         todo_ink: Optional[int] = pf.IDX_WHITE) -> None:
    """The whole bar and its label."""
    draw_done(draw_, size, step, lang, ink)
    if todo_ink is not None:
        draw_todo(draw_, size, step, todo_ink)
