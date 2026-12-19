# SPDX-License-Identifier: AGPL-3.0-only
"""Render a photo for one frame: fit, pre-process and dither in viewer space,
then turn it losslessly to the physical window and place it on the panel.

Shares only `panel_format`, `hardware` and `visible_window` with the plane
path, and only calls them, so a photo render can never move a plane pixel.
Returns a canvas or packed bytes; never writes a file or publishes a frame.
"""
from __future__ import annotations

from PIL import Image, ImageOps

from server import hardware, panel_format, visible_window
from server.photo import geometry, palette, tone


def render_canvas(
    source: Image.Image,
    profile: hardware.HardwareProfile,
    orientation: int,
    params: tone.RenderParams | None = None,
    centering: tuple[float, float] = (0.5, 0.5),
) -> Image.Image:
    """`source` as a "P" canvas of `profile`'s panel size, indices 0..5.

    The photo is cropped to fill the visible window (no band is left
    empty); `centering` gives the crop position as fractions of the spare
    width and height, (0.5, 0.5) keeping the middle. Raises ValueError for
    an orientation outside geometry.ORIENTATIONS. `params` None means
    the approved look for the panel type, `tone.natural_params`, which
    raises KeyError for a simulated type.
    """
    if params is None:
        params = tone.natural_params(profile.key)
    plan = geometry.layout(profile, orientation)
    fitted = ImageOps.fit(
        source.convert("RGB"), plan.target_size, Image.Resampling.LANCZOS, centering=centering)
    inner = palette.dither(tone.apply(fitted, params), params.palette, params.kernel)
    if plan.transpose is not None:
        inner = inner.transpose(plan.transpose)
    return visible_window.place(inner, plan.panel_size, plan.window)


def render_panel(
    source: Image.Image,
    profile: hardware.HardwareProfile,
    orientation: int,
    params: tone.RenderParams | None = None,
    centering: tuple[float, float] = (0.5, 0.5),
) -> bytes:
    """`render_canvas` packed into the panel wire format."""
    return panel_format.pack_panel(
        render_canvas(source, profile, orientation, params, centering))
