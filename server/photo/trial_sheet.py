# SPDX-License-Identifier: AGPL-3.0-only
"""Comparison sheets for the on-glass photo trial, and a render bench.

A sheet shows the same photo crop rendered with up to four parameter sets
on one refresh: 2x2 cells on a portrait-tall window (the 13.3-inch frame),
2x1 on a landscape one (the 7.3-inch frame). Each cell is rendered by the
production photo render on a copy of the profile whose window is the
cell, so what the owner judges on glass is what the frame will get.

`bench` times the render and the ingest on the machine it runs on, to
tell whether a live render fits the fleet cycle's deadline there.
"""
from __future__ import annotations

import dataclasses
import functools
import io
import json
import statistics
import time
from collections.abc import Callable, Sequence
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from server import hardware, panel_format
from server.photo import ingest, palette, render, tone

# White space between cells, in panel pixels.
GUTTER = 8
# Side of the solid square behind a cell's letter, at the cell's top-left.
LABEL_BOX = 22
LABEL_BACK = panel_format.IDX_BLACK
LABEL_INK = panel_format.IDX_WHITE
_LABEL_FONT_SIZE = 16
LABELS = "ABCD"

VARIANT_KEYS = ("palette", "gamma", "s_curve", "saturation", "skin_saturation",
                "sharpen", "kernel")
PALETTE_NOMINAL = "nominal"
PALETTE_MEASURED = "measured"

# Bench sources are drawn at the size of a stored photo's long side.
BENCH_SIZE = (ingest.STORED_LONG_SIDE, ingest.STORED_LONG_SIDE * 3 // 4)
BENCH_INGEST_SIZE = (8000, 6000)
BENCH_REPEATS = 3


def _grid(window: hardware.VisibleWindow) -> tuple[int, int]:
    """(columns, rows) of the sheet for a window."""
    return (2, 2) if window.height > window.width else (2, 1)


def _window(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    return profile.visible_window or hardware.VisibleWindow(
        x=0, y=0, width=profile.width, height=profile.height)


def cell_windows(profile: hardware.HardwareProfile, count: int) -> list[hardware.VisibleWindow]:
    """Every cell of `profile`'s sheet, row by row, all the same size, inside
    its window and separated by GUTTER white pixels.

    Raises ValueError when `count` variants do not fit (or `count` < 1).
    """
    window = _window(profile)
    columns, rows = _grid(window)
    if not 1 <= count <= columns * rows:
        raise ValueError(f"a {profile.key} sheet holds 1 to {columns * rows} variants: {count}")
    width = (window.width - (columns - 1) * GUTTER) // columns
    height = (window.height - (rows - 1) * GUTTER) // rows
    return [
        hardware.VisibleWindow(
            x=window.x + column * (width + GUTTER),
            y=window.y + row * (height + GUTTER),
            width=width,
            height=height,
        )
        for row in range(rows)
        for column in range(columns)
    ]


def _label(sheet: Image.Image, cell: hardware.VisibleWindow, letter: str) -> None:
    draw = ImageDraw.Draw(sheet)
    draw.rectangle((cell.x, cell.y, cell.x + LABEL_BOX - 1, cell.y + LABEL_BOX - 1),
                   fill=LABEL_BACK)
    font = ImageFont.load_default(size=_LABEL_FONT_SIZE)
    # A "P" canvas draws text without smoothing, so only the two indices land.
    draw.text((cell.x + LABEL_BOX // 2, cell.y + LABEL_BOX // 2), letter,
              fill=LABEL_INK, font=font, anchor="mm")


def contact_sheet(
    source: Image.Image,
    profile: hardware.HardwareProfile,
    variants: Sequence[tone.RenderParams],
) -> Image.Image:
    """A panel-sized "P" canvas with `source` rendered once per variant.

    Every cell shows the same centred crop of `source` fitted to the cell,
    labelled A, B, C, D in order. Cells without a variant, the gutters and
    everything outside the window stay white. Raises ValueError for more
    variants than the sheet has cells.
    """
    cells = cell_windows(profile, len(variants))
    sheet = Image.new("P", (profile.width, profile.height), panel_format.IDX_WHITE)
    sheet.putpalette(panel_format.padded_palette())
    for cell, params, letter in zip(cells, variants, LABELS):
        cell_profile = dataclasses.replace(profile, visible_window=cell)
        canvas = render.render_canvas(source, cell_profile, 0, params)
        box = (cell.x, cell.y, cell.x + cell.width, cell.y + cell.height)
        sheet.paste(canvas.crop(box), box[:2])
        _label(sheet, cell, letter)
    return sheet


def _variant_palette(value: Any, measured: Sequence[int] | None) -> tuple[int, ...]:
    if value == PALETTE_NOMINAL:
        return palette.NOMINAL_RGB
    if value == PALETTE_MEASURED:
        if measured is None:
            raise ValueError("palette 'measured' needs a measured palette file (--palette)")
        return tuple(int(v) for v in measured)
    if isinstance(value, list) and all(isinstance(v, int) for v in value):
        return tuple(value)
    raise ValueError(f"palette must be 'nominal', 'measured' or 18 ints: {value!r}")


def _variant(item: Any, measured: Sequence[int] | None) -> tone.RenderParams:
    if not isinstance(item, dict):
        raise ValueError("a variant must be a JSON object")
    for key in VARIANT_KEYS:
        if key not in item:
            raise ValueError(f"missing key {key!r}")
    unknown = sorted(set(item) - set(VARIANT_KEYS))
    if unknown:
        raise ValueError(f"unknown key {unknown[0]!r}")
    if item["kernel"] not in palette.KERNELS:
        raise ValueError(f"kernel must be one of {palette.KERNELS}: {item['kernel']!r}")
    if not isinstance(item["sharpen"], bool):
        raise ValueError(f"sharpen must be true or false: {item['sharpen']!r}")
    numbers = {}
    for key in ("gamma", "s_curve", "saturation", "skin_saturation"):
        value = item[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a number: {value!r}")
        numbers[key] = float(value)
    return tone.RenderParams(
        palette=_variant_palette(item["palette"], measured),
        sharpen=item["sharpen"],
        kernel=item["kernel"],
        **numbers,
    )


def parse_variants(text: str, measured: Sequence[int] | None) -> list[tone.RenderParams]:
    """Render parameter sets from JSON: a list of objects, or one object.

    Each object has every key of VARIANT_KEYS. `palette` is "nominal",
    "measured" (resolved to `measured`) or 18 ints. Raises ValueError,
    naming the variant and the key, for anything that is not a valid set.
    """
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"variants are not JSON: {exc}") from exc
    items = data if isinstance(data, list) else [data]
    if not items:
        raise ValueError("no variant given")
    variants = []
    for index, item in enumerate(items):
        try:
            variants.append(_variant(item, measured))
        except ValueError as exc:
            raise ValueError(f"variant {index}: {exc}") from exc
    return variants


def _gradient(size: tuple[int, int], start: tuple[int, int, int],
              end: tuple[int, int, int], radial: bool = False) -> Image.Image:
    base = Image.radial_gradient("L") if radial else Image.linear_gradient("L")
    weight = base.resize(size, Image.Resampling.BILINEAR)
    return Image.merge("RGB", [
        weight.point([round(low + (high - low) * v / 255) for v in range(256)])
        for low, high in zip(start, end)])


def _card(size: tuple[int, int]) -> Image.Image:
    card = Image.new("RGB", size, (128, 124, 120))
    draw = ImageDraw.Draw(card)
    bar = size[0] // 6
    for i, colour in enumerate(((90, 90, 90), (170, 160, 150), (60, 110, 160),
                                (160, 110, 70), (80, 140, 90), (210, 30, 35))):
        draw.rectangle((i * bar, size[1] * 3 // 8, (i + 1) * bar - 1, size[1] * 5 // 8),
                       fill=colour)
    return card


BENCH_SOURCES: dict[str, Callable[[tuple[int, int]], Image.Image]] = {
    "test_card": _card,
    "skin_gradient": lambda size: _gradient(size, (225, 180, 150), (120, 75, 55), radial=True),
    "sky_gradient": lambda size: _gradient(size, (70, 120, 200), (185, 205, 230)),
    "green_field": lambda size: _gradient(size, (120, 170, 80), (40, 90, 35)),
}


def _seconds(action: Callable[[], object]) -> float:
    start = time.perf_counter()
    action()
    return time.perf_counter() - start


def bench(profile: hardware.HardwareProfile, kernel: str) -> list[tuple[str, float]]:
    """(name, seconds) per bench source: the median of BENCH_REPEATS renders
    of the whole frame, then one ingest of a BENCH_INGEST_SIZE JPEG.
    Writes nothing."""
    params = tone.RenderParams(palette=palette.NOMINAL_RGB, gamma=1.0, s_curve=0.15,
                               saturation=1.15, skin_saturation=1.0, sharpen=False,
                               kernel=kernel)
    rows = []
    for name, build in BENCH_SOURCES.items():
        source = build(BENCH_SIZE)
        times = [_seconds(functools.partial(render.render_panel, source, profile, 0, params))
                 for _ in range(BENCH_REPEATS)]
        rows.append((name, statistics.median(times)))
    buffer = io.BytesIO()
    _gradient(BENCH_INGEST_SIZE, (70, 120, 200), (185, 205, 230)).save(
        buffer, "JPEG", quality=90)
    upload = buffer.getvalue()
    width, height = BENCH_INGEST_SIZE
    rows.append((f"ingest {width}x{height} jpeg",
                 _seconds(functools.partial(ingest.normalise, upload))))
    return rows
