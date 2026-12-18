# SPDX-License-Identifier: AGPL-3.0-only
"""Portrait compositor for layout C: the giant lettering compressed into the
top of the frame and the whole aircraft below it at the bottom. No band is
drawn; the field is the same plain pattern as the other layouts.
"""
from typing import Optional, Tuple

from PIL import Image

from server.pairing.pairings import Pairing
from server.plane.render.giant import lettering
from server.plane.render.giant.compose import (
    _aircraft_path, _paint_small_text, _paint_status_marks,
    _paint_whole, lettering_box, lettering_split)
from server.plane.render.giant.field import field_pattern, ink_index

Size = Tuple[int, int]

# Lettering box as fractions of (width, height, width, height); it ends above
# the aircraft's tail fin.
LETTERING_BOX_FRAC = (40 / 1200, 138 / 1600, 1160 / 1200, 888 / 1600)
# Whole aircraft: painted width and centre.
AIRCRAFT_WIDTH_FRAC = 1116 / 1200
AIRCRAFT_CENTER_X_FRAC = 0.5
AIRCRAFT_CENTER_Y_FRAC = 1072 / 1600


def compose_c(size: Size, flight: object, state: str, route: object, pairing: Pairing,
              state_dir: Optional[str] = None, source_fault: bool = False,
              battery_low: bool = False) -> Image.Image:
    """Layout C: lettering on top, the whole aircraft at the bottom."""
    canvas = field_pattern(pairing, size)
    result, is_airline = lettering_split(route, state, flight=flight)
    lettering.paint_lines(canvas, result.lines, lettering_box(size, result.shrink_block, LETTERING_BOX_FRAC),
                          ink_index(pairing.lettering_ink))
    _paint_whole(canvas, _aircraft_path(flight, route, state_dir), AIRCRAFT_WIDTH_FRAC,
                 AIRCRAFT_CENTER_X_FRAC, AIRCRAFT_CENTER_Y_FRAC)
    _paint_small_text(canvas, pairing, state, flight, route, is_airline, None)
    _paint_status_marks(canvas, pairing, source_fault, battery_low)
    return canvas
