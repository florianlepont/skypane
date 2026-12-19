# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the photo palette, the dithering kernels and the "natural"
pre-processing, on synthetic images built inside the tests.

Dithering against any six RGB triples must give panel indices 0..5 in
IDX order with the wire palette attached, so pack_panel() receives the
same six inks; the pre-processing is a pure function of a frozen record.
"""
from __future__ import annotations

import dataclasses

import pytest
from PIL import Image, ImageStat

from server import panel_format
from server.photo import palette, tone

DARK_PALETTE = (
    20, 20, 25,
    110, 112, 105,
    100, 95, 30,
    80, 15, 15,
    20, 40, 80,
    25, 55, 30,
)


def gradient(size: tuple[int, int], start: tuple[int, int, int],
             end: tuple[int, int, int]) -> Image.Image:
    """A horizontal gradient from `start` to `end`."""
    width, height = size
    row = bytearray()
    for x in range(width):
        t = x / max(1, width - 1)
        row += bytes(round(a + (b - a) * t) for a, b in zip(start, end))
    return Image.frombytes("RGB", size, bytes(row) * height)


def sample_image() -> Image.Image:
    """A mixed test image: a grey ramp on top, a hue ramp below."""
    image = Image.new("RGB", (64, 32))
    image.paste(gradient((64, 16), (0, 0, 0), (255, 255, 255)), (0, 0))
    hues = Image.merge("HSV", (
        gradient((64, 16), (0, 0, 0), (255, 255, 255)).split()[0],
        Image.new("L", (64, 16), 160),
        Image.new("L", (64, 16), 200),
    )).convert("RGB")
    image.paste(hues, (0, 16))
    return image




def indices(image: Image.Image) -> set[int]:
    return set(image.tobytes())


def params(**overrides: object) -> tone.RenderParams:
    base: dict[str, object] = {
        "palette": palette.NOMINAL_RGB,
        "gamma": 1.0,
        "s_curve": 0.0,
        "saturation": 1.0,
        "skin_saturation": 1.0,
        "sharpen": False,
        "kernel": palette.KERNEL_FLOYD_STEINBERG,
    }
    base.update(overrides)
    return tone.RenderParams(**base)  # type: ignore[arg-type]


def test_nominal_palette_is_the_panel_palette() -> None:
    assert palette.NOMINAL_RGB == tuple(panel_format.PALETTE_RGB)
    assert palette.KERNELS == ("floyd-steinberg", "atkinson", "bayer8")


@pytest.mark.parametrize("rgb", [palette.NOMINAL_RGB, DARK_PALETTE])
def test_palette_image_holds_exactly_six_entries(rgb: tuple[int, ...]) -> None:
    image = palette.palette_image(rgb)
    assert image.mode == "P"
    assert image.getpalette() == list(rgb)


@pytest.mark.parametrize("length", [0, 15, 17, 19, 21, 768])
def test_palette_image_refuses_wrong_length(length: int) -> None:
    with pytest.raises(ValueError):
        palette.palette_image([0] * length)


@pytest.mark.parametrize("ink", range(6))
def test_solid_ink_dithers_to_its_own_index(ink: int) -> None:
    colour = tuple(palette.NOMINAL_RGB[ink * 3:ink * 3 + 3])
    source = Image.new("RGB", (32, 24), colour)
    result = palette.dither(source, palette.NOMINAL_RGB, palette.KERNEL_FLOYD_STEINBERG)
    assert indices(result) == {ink}


def test_inks_follow_panel_index_order() -> None:
    order = (panel_format.IDX_BLACK, panel_format.IDX_WHITE, panel_format.IDX_YELLOW,
             panel_format.IDX_RED, panel_format.IDX_BLUE, panel_format.IDX_GREEN)
    assert order == (0, 1, 2, 3, 4, 5)


def test_dark_palette_keeps_palette_order_and_wire_palette() -> None:
    skin = gradient((96, 32), (225, 180, 150), (120, 75, 55))
    result = palette.dither(skin, DARK_PALETTE, palette.KERNEL_FLOYD_STEINBERG)
    assert result.mode == "P"
    assert indices(result) <= set(range(6))
    assert len(indices(result)) > 1
    assert result.getpalette() == panel_format.padded_palette()


@pytest.mark.parametrize("kernel", palette.KERNELS)
@pytest.mark.parametrize("rgb", [palette.NOMINAL_RGB, DARK_PALETTE])
def test_every_kernel_gives_panel_indices_deterministically(
        kernel: str, rgb: tuple[int, ...]) -> None:
    source = sample_image()
    first = palette.dither(source, rgb, kernel)
    second = palette.dither(source, rgb, kernel)
    assert first.mode == "P"
    assert first.size == source.size
    assert indices(first) <= set(range(6))
    assert len(indices(first)) > 1
    assert first.getpalette() == panel_format.padded_palette()
    assert first.tobytes() == second.tobytes()


def test_atkinson_keeps_solid_inks() -> None:
    for ink in range(6):
        colour = tuple(palette.NOMINAL_RGB[ink * 3:ink * 3 + 3])
        source = Image.new("RGB", (16, 16), colour)
        result = palette.dither(source, palette.NOMINAL_RGB, palette.KERNEL_ATKINSON)
        assert indices(result) == {ink}


def as_rgb(dithered: Image.Image, rgb: tuple[int, ...]) -> Image.Image:
    """The dithered indices seen through `rgb` (what the inks would show)."""
    view = dithered.copy()
    view.putpalette(list(rgb))
    return view.convert("RGB")


@pytest.mark.parametrize("colour", [(128, 128, 128), (200, 150, 120)])
def test_floyd_steinberg_keeps_mean_colour(colour: tuple[int, int, int]) -> None:
    source = Image.new("RGB", (64, 64), colour)
    result = palette.dither(source, palette.NOMINAL_RGB, palette.KERNEL_FLOYD_STEINBERG)
    assert len(indices(result)) > 1
    mean = ImageStat.Stat(as_rgb(result, palette.NOMINAL_RGB)).mean
    assert max(abs(m - c) for m, c in zip(mean, colour)) <= 4


@pytest.mark.parametrize("kernel", palette.KERNELS)
def test_mid_grey_mixes_several_inks(kernel: str) -> None:
    source = Image.new("RGB", (32, 32), (128, 128, 128))
    assert len(indices(palette.dither(source, palette.NOMINAL_RGB, kernel))) >= 3


def test_unknown_kernel_is_refused() -> None:
    with pytest.raises(ValueError):
        palette.dither(sample_image(), palette.NOMINAL_RGB, "jarvis")


def test_render_params_are_frozen_and_hashable() -> None:
    record = params()
    assert hash(record) == hash(params())
    assert {f.name for f in dataclasses.fields(tone.RenderParams)} == {
        "palette", "gamma", "s_curve", "saturation", "skin_saturation", "sharpen", "kernel"}
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.gamma = 0.9  # type: ignore[misc]


@pytest.mark.parametrize("overrides", [
    {"palette": (0,) * 17},
    {"palette": (0,) * 21},
    {"kernel": "jarvis"},
])
def test_render_params_refuse_bad_palette_or_kernel(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        params(**overrides)


def test_neutral_params_leave_image_unchanged() -> None:
    source = sample_image()
    result = tone.apply(source, params())
    assert result.mode == "RGB"
    assert result.size == source.size
    diffs = [abs(a - b) for a, b in zip(source.tobytes(), result.tobytes())]
    assert max(diffs) <= 1


def test_range_map_lands_on_palette_black_and_white() -> None:
    rgb = (30, 30, 40, 230, 225, 215) + palette.NOMINAL_RGB[6:]
    source = Image.new("RGB", (2, 1))
    source.putpixel((0, 0), (0, 0, 0))
    source.putpixel((1, 0), (255, 255, 255))
    result = tone.apply(source, params(palette=rgb))
    for pixel, expected in (((0, 0), (30, 30, 40)), ((1, 0), (230, 225, 215))):
        got = result.getpixel(pixel)
        assert isinstance(got, tuple)
        assert max(abs(a - b) for a, b in zip(got, expected)) <= 2


def chroma(image: Image.Image) -> float:
    r, g, b = ImageStat.Stat(image).mean
    return max(r, g, b) - min(r, g, b)


def test_skin_hues_gain_less_saturation_than_blue() -> None:
    record = params(saturation=1.3, skin_saturation=1.0)
    skin = Image.new("RGB", (16, 16), (200, 150, 120))
    blue = Image.new("RGB", (16, 16), (60, 90, 180))
    skin_gain = chroma(tone.apply(skin, record)) - chroma(skin)
    blue_gain = chroma(tone.apply(blue, record)) - chroma(blue)
    assert blue_gain > 0
    assert abs(skin_gain) < blue_gain


@pytest.mark.parametrize("strength", [0.15, 0.3])
@pytest.mark.parametrize("gamma", [1.0, 0.9])
def test_tone_curve_fixes_ends_and_is_monotonic(strength: float, gamma: float) -> None:
    ramp = Image.frombytes("RGB", (256, 1), bytes(v for v in range(256) for _ in range(3)))
    result = tone.apply(ramp, params(s_curve=strength, gamma=gamma)).tobytes()[0::3]
    assert result[0] == 0
    assert result[255] == 255
    assert all(b >= a for a, b in zip(result, result[1:]))


def test_s_curve_spreads_mid_tones() -> None:
    ramp = Image.frombytes("RGB", (256, 1), bytes(v for v in range(256) for _ in range(3)))
    curved = tone.apply(ramp, params(s_curve=0.3)).tobytes()[0::3]
    assert curved[64] < 64
    assert curved[192] > 192
    assert abs(curved[128] - 128) <= 1


def test_sharpen_changes_edges_only_when_asked() -> None:
    source = sample_image()
    plain = tone.apply(source, params())
    sharp = tone.apply(source, params(sharpen=True))
    assert plain.tobytes() != sharp.tobytes()
    assert tone.apply(source, params(sharpen=True)).tobytes() == sharp.tobytes()
