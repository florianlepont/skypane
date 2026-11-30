#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
"""Contract tests for the UPDATING hold screen's copy constants and
`glyphs.py`'s `draw_updating_icon()`. The firmware mask of this screen is
cut from `build_status("updating")` of
`server/plane/render/giant/status.py` by
`firmware/tools/gen_fault_screen.py --screen updating` into
`firmware/main/updating_screen_mask.h` (see
server/test_updating_screen_mask.py for the byte-for-byte drift proof).

Runs under server/.venv's interpreter - render transitively imports Pillow.
Mirrors server/test_render.py's NO CONNECTION constant and glyph tests,
scoped to the one new screen this file owns.
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import server.panel_format as panel_format  # noqa: E402
import server.plane.render as render  # noqa: E402
from PIL import ImageDraw  # noqa: E402

pytestmark = pytest.mark.slow

IDX_BLACK, IDX_WHITE = 0, 1


def test_updating_copy_constants_match_locked_strings():
    """UPDATING_HEADING_TEXT == 'UPDATING' and UPDATING_BODY_LINES == the two locked authored sentences, asserted by exact equality"""
    if render.UPDATING_HEADING_TEXT != "UPDATING":
        pytest.fail("UPDATING_HEADING_TEXT is %r, expected 'UPDATING'" % (render.UPDATING_HEADING_TEXT,))
    expected_lines = ("Installing a firmware update.", "The frame will restart when it's ready.")
    if render.UPDATING_BODY_LINES != expected_lines:
        pytest.fail("UPDATING_BODY_LINES is %r, expected %r" % (render.UPDATING_BODY_LINES, expected_lines))
    if render.UPDATING_BODY_TEXT != " ".join(expected_lines):
        pytest.fail("UPDATING_BODY_TEXT is %r, expected the joined body lines" % (render.UPDATING_BODY_TEXT,))


def test_draw_updating_icon_height_and_stroke_budget():
    """draw_updating_icon() returns a height of at most POWER_ICON_BAR_RISE_PX + POWER_ICON_DIAMETER_PX (86px, the largest existing hold-glyph sibling's total footprint), UPDATING_ICON_STROKE_PX == POWER_ICON_STROKE_PX, draws only ink_idx, and leaves visible ink on the canvas"""
    canvas = panel_format.new_canvas(IDX_BLACK)
    draw = ImageDraw.Draw(canvas)
    top_y = 200
    center_x = 600
    returned = render.draw_updating_icon(draw, center_x, top_y, IDX_WHITE)

    max_height = render.POWER_ICON_BAR_RISE_PX + render.POWER_ICON_DIAMETER_PX
    if returned > max_height:
        pytest.fail("draw_updating_icon returned height %r, expected at most %r" % (returned, max_height))
    if render.UPDATING_ICON_STROKE_PX != render.POWER_ICON_STROKE_PX:
        pytest.fail("UPDATING_ICON_STROKE_PX is %r, expected POWER_ICON_STROKE_PX (%r)"
            % (render.UPDATING_ICON_STROKE_PX, render.POWER_ICON_STROKE_PX))

    colors = canvas.getcolors()
    idx_set = {value for _count, value in colors} if colors else set()
    stray = idx_set - {IDX_BLACK, IDX_WHITE}
    if stray:
        pytest.fail("canvas contains index(es) other than the field/ink pair: %r" % (sorted(stray),))
    if canvas.getbbox() is None:
        pytest.fail("draw_updating_icon drew nothing (getbbox() is None)")


@pytest.mark.parametrize("top_y, center_x", [(200, 600), (60, 300), (10, 100), (300, 1000)])
def test_draw_updating_icon_ink_stays_within_declared_bounds(top_y, center_x):
    """draw_updating_icon()'s full ink (ring plus both arrowheads) never extends past the
    bare ring's own vertical ink bounds, at several center/top_y positions -- the arrowheads
    read as inside the glyph's declared radius, never a spike past it. Compares against a
    bare-ring reference built with the same box/arc-span primitives, rather than a magic pixel
    margin, so this stays correct if the ring's own footprint (a pre-existing PIL
    box-inclusive convention) ever changes. Multiple positions matter here specifically: a
    diagonal line's own sub-pixel rounding shifts by a row depending on where its endpoints
    land, so a fix proven at one position only can still regress at another."""
    ring_only = panel_format.new_canvas(IDX_BLACK)
    ring_draw = ImageDraw.Draw(ring_only)
    radius = render.UPDATING_ICON_DIAMETER_PX / 2.0
    box = (
        center_x - radius, top_y, center_x + radius, top_y + render.UPDATING_ICON_DIAMETER_PX)
    half_span = render.UPDATING_ICON_ARC_SPAN_DEGREES / 2.0
    for center_deg in (45, 225):
        ring_draw.arc(
            box, center_deg - half_span, center_deg + half_span,
            fill=IDX_WHITE, width=render.UPDATING_ICON_STROKE_PX)
    ring_bbox = ring_only.getbbox()

    full = panel_format.new_canvas(IDX_BLACK)
    full_draw = ImageDraw.Draw(full)
    render.draw_updating_icon(full_draw, center_x, top_y, IDX_WHITE)
    full_bbox = full.getbbox()

    if full_bbox[1] < ring_bbox[1] or full_bbox[3] > ring_bbox[3]:
        pytest.fail(
            "draw_updating_icon's ink extends past the bare ring's own vertical bounds at "
            "top_y=%r/center_x=%r: ring %r, full glyph (ring + arrowheads) %r"
            % (top_y, center_x, ring_bbox, full_bbox))
