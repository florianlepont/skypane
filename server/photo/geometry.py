# SPDX-License-Identifier: AGPL-3.0-only
"""Where a photo goes on a frame's panel, for one orientation.

Orientation is the number of degrees, clockwise, the picture is turned on
the physical panel: at 90 the viewer-space top-left lands at the physical
top-right of the window, at 180 at the bottom-right, at 270 at the
bottom-left. The photo is fitted, pre-processed and dithered in viewer
space at `target_size`, then transposed losslessly (`transpose`) to the
physical window, so the dither pattern follows the photo.

The window comes from the profile as already resolved for the frame
(`frame_window.resolve_profile`); a type with no window uses the whole
panel.
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from server import hardware

ORIENTATIONS = (0, 90, 180, 270)

# Viewer space to physical panel. Pillow's ROTATE_90 turns the image
# counter-clockwise, so a clockwise turn of 90 is ROTATE_270.
_TO_PHYSICAL: dict[int, Image.Transpose | None] = {
    0: None,
    90: Image.Transpose.ROTATE_270,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_90,
}


@dataclass(frozen=True)
class PhotoLayout:
    """Physical window, viewer-space target size and the transpose between."""

    panel_size: tuple[int, int]
    window: hardware.VisibleWindow
    target_size: tuple[int, int]
    transpose: Image.Transpose | None


def layout(profile: hardware.HardwareProfile, orientation: int) -> PhotoLayout:
    """The layout of a photo on `profile`'s panel turned by `orientation`.

    Raises ValueError for an orientation outside ORIENTATIONS.
    """
    if orientation not in _TO_PHYSICAL:
        raise ValueError(f"orientation must be one of {ORIENTATIONS}: {orientation!r}")
    window = profile.visible_window or hardware.VisibleWindow(
        x=0, y=0, width=profile.width, height=profile.height)
    if orientation in (90, 270):
        target = (window.height, window.width)
    else:
        target = (window.width, window.height)
    return PhotoLayout(
        panel_size=(profile.width, profile.height),
        window=window,
        target_size=target,
        transpose=_TO_PHYSICAL[orientation],
    )
