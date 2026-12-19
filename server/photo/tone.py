# SPDX-License-Identifier: AGPL-3.0-only
"""The "natural" pre-processing a photo gets before it is dithered.

No automatic contrast stretch: the photo keeps its own exposure. In order:
a gentle tone curve (gamma, then a soft S that leaves pure black and pure
white fixed),
a saturation boost that is weaker in skin hues so faces do not speckle,
an optional light sharpen, and a range map of [0, 255] onto the palette's
black and white, so error diffusion never builds up error it cannot spend
at the ends. A pure function of a frozen RenderParams, Pillow C ops only.
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageEnhance, ImageFilter

from server import panel_format
from server.photo import palette

# Skin hues on Pillow's 0..255 hue scale: full weight from about 5 to 50
# degrees (bytes 4..36), fading to none over _SKIN_FADE bytes either side.
_SKIN_LOW = 4
_SKIN_HIGH = 36
_SKIN_FADE = 6


@dataclass(frozen=True)
class RenderParams:
    """Every knob of a photo render; one record gives one exact output."""

    palette: tuple[int, ...]
    gamma: float
    s_curve: float
    saturation: float
    skin_saturation: float
    sharpen: bool
    kernel: str

    def __post_init__(self) -> None:
        if len(self.palette) != len(palette.NOMINAL_RGB):
            raise ValueError("palette must be six RGB triples (18 ints)")
        if self.kernel not in palette.KERNELS:
            raise ValueError(f"kernel must be one of {palette.KERNELS}: {self.kernel!r}")
        if self.gamma <= 0:
            raise ValueError("gamma must be positive")
        # Below 1 the soft S keeps the curve monotonic.
        if not 0 <= self.s_curve < 1:
            raise ValueError("s_curve must be in [0, 1)")
        if self.saturation < 0 or self.skin_saturation < 0:
            raise ValueError("saturation factors must not be negative")


def _tone_level(value: int, gamma: float, s_curve: float) -> int:
    y: float = (value / 255) ** gamma
    y += s_curve * (y - 0.5) * (1 - abs(2 * y - 1))
    return max(0, min(255, round(y * 255)))


def _tone_curve(source: Image.Image, params: RenderParams) -> Image.Image:
    curve = [_tone_level(v, params.gamma, params.s_curve) for v in range(256)]
    return source.point(curve * 3)


def _skin_weight(hue: int) -> int:
    if _SKIN_LOW <= hue <= _SKIN_HIGH:
        return 255
    distance = _SKIN_LOW - hue if hue < _SKIN_LOW else hue - _SKIN_HIGH
    return max(0, round(255 * (1 - distance / _SKIN_FADE)))


def _skin_weighted_saturation(source: Image.Image, params: RenderParams) -> Image.Image:
    hue = source.convert("HSV").split()[0]
    mask = hue.point([_skin_weight(h) for h in range(256)])
    skin = ImageEnhance.Color(source).enhance(params.skin_saturation)
    rest = ImageEnhance.Color(source).enhance(params.saturation)
    return Image.composite(skin, rest, mask)


def _range_map(source: Image.Image, rgb: tuple[int, ...]) -> Image.Image:
    black = rgb[panel_format.IDX_BLACK * 3:panel_format.IDX_BLACK * 3 + 3]
    white = rgb[panel_format.IDX_WHITE * 3:panel_format.IDX_WHITE * 3 + 3]
    lut: list[int] = []
    for low, high in zip(black, white):
        lut += [round(low + v * (high - low) / 255) for v in range(256)]
    return source.point(lut)


def apply(source: Image.Image, params: RenderParams) -> Image.Image:
    """`source` (RGB) pre-processed for dithering with `params`; RGB out."""
    image = _tone_curve(source.convert("RGB"), params)
    image = _skin_weighted_saturation(image, params)
    if params.sharpen:
        image = image.filter(ImageFilter.UnsharpMask(radius=1, percent=50, threshold=2))
    return _range_map(image, params.palette)
