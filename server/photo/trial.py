# SPDX-License-Identifier: AGPL-3.0-only
"""Owner-run tool for the on-glass photo trial.

`python3 -m server.photo.trial chart --profile <key> --out <dir>` writes the
six-ink chart a frame shows; `measure` turns the owner's photos of that
chart into a measured palette; `sheet` renders one photo with up to four
parameter sets side by side; `full` renders one photo over the whole
frame; `bench` times the render on the machine it runs on and writes
nothing.

Outputs go only to a directory outside the repository: every command
resolves `--out` (following symlinks) and refuses it when it is the
repository root or lies under it. The owner's photos and everything
derived from them stay off git, the planning documents, project files
and CI.
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import sys
from collections.abc import Callable
from typing import Any

from PIL import Image

from server import frame_window, hardware, panel_format
from server.photo import ingest, palette, render, tone, trial_chart, trial_measure, trial_sheet

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
# Both real frame types, including the gated EE04.
_PROFILE_ENV = {hardware.SECOND_ENV_VAR: "1"}

EXIT_FAILED = 1
EXIT_REFUSED = 2

INK_NAMES = ("black", "white", "yellow", "red", "blue", "green")
_SWATCH_SIDE = 60


class OutDirRefused(ValueError):
    """The output directory lies inside the repository."""


class UsageRefused(ValueError):
    """An argument the command cannot use (unknown profile, bad margins)."""


def checked_out_dir(path: str) -> pathlib.Path:
    """`path` resolved, or OutDirRefused when it is inside the repository."""
    resolved = pathlib.Path(path).expanduser().resolve()
    if resolved == REPO_ROOT or REPO_ROOT in resolved.parents:
        raise OutDirRefused(
            f"refused: {resolved} is inside the repository {REPO_ROOT}; "
            "trial outputs must go outside it (for example under /tmp)")
    return resolved


def _profile(key: str, margins_text: str | None) -> hardware.HardwareProfile:
    try:
        profile = hardware.get_profile(key, _PROFILE_ENV)
    except hardware.UnknownHardwareType as exc:
        raise UsageRefused(str(exc)) from exc
    if margins_text is None:
        return profile
    try:
        margins = frame_window.Margins(*(int(v) for v in margins_text.split(",")))
    except (TypeError, ValueError) as exc:
        raise UsageRefused(f"margins must be four integers l,t,r,b: {margins_text!r}") from exc
    problems = frame_window.validate(profile, margins)
    if problems:
        raise UsageRefused(f"margins refused for {key}: {problems}")
    return frame_window.resolve_profile(profile, margins)


def _run_chart(args: argparse.Namespace) -> int:
    profile = _profile(args.profile, args.margins)
    out = checked_out_dir(args.out)
    canvas = trial_chart.chart_canvas(profile)
    packed = panel_format.pack_panel(canvas)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"chart-{args.profile}.bin").write_bytes(packed)
    canvas.save(out / f"chart-{args.profile}.png", "PNG")
    print(f"wrote {out / f'chart-{args.profile}.bin'} ({len(packed)} bytes) and its preview")
    return 0


def _load_photo(path: str) -> Image.Image:
    """A photo decoded through the ingest path: allow-listed formats, pixel
    cap, upright, sRGB. The ingest copy is at most 1600 px on its long
    side, which is plenty for patch averages; boxes are given in the
    coordinates of that copy."""
    try:
        stored = ingest.normalise(pathlib.Path(path).read_bytes())
    except (OSError, ingest.PhotoRefused) as exc:
        raise UsageRefused(f"cannot use photo {path}: {exc}") from exc
    with Image.open(io.BytesIO(stored)) as im:
        return im.convert("RGB")


def _load_boxes(path: str) -> tuple[list[list[int]], list[int] | None]:
    """The six patch boxes and the optional black/white checkerboard box
    from a JSON object {"patches": [[x0, y0, x1, y1] x 6], "checker_bw": [...]}."""
    try:
        data = json.loads(pathlib.Path(path).read_text())
        patches = [[int(v) for v in box] for box in data["patches"]]
        checker = data.get("checker_bw")
        return patches, None if checker is None else [int(v) for v in checker]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise UsageRefused(f"cannot read boxes from {path}: {exc}") from exc


def _swatch(rgb: tuple[int, ...]) -> Image.Image:
    """Measured inks on the top row, the nominal palette below."""
    side = _SWATCH_SIDE
    strip = Image.new("RGB", (side * trial_measure.INKS, 2 * side))
    for row, values in enumerate((rgb, tuple(palette.NOMINAL_RGB))):
        for i in range(trial_measure.INKS):
            colour = (values[3 * i], values[3 * i + 1], values[3 * i + 2])
            strip.paste(colour, (i * side, row * side, (i + 1) * side, (row + 1) * side))
    return strip


def _report(result: trial_measure.MeasuredPalette) -> dict[str, Any]:
    return {
        "order": list(INK_NAMES),
        "rgb": list(result.rgb),
        "box_stats": [{"index": s.index, "mean": [round(v, 2) for v in s.mean],
                       "stddev": round(s.stddev, 2)} for s in result.box_stats],
        "checker_bw": None if result.checker is None else dict(zip(
            ("measured", "expected", "difference"), (round(v, 4) for v in result.checker))),
    }


def _print_report(report: dict[str, Any]) -> None:
    print("palette (IDX order): " + ", ".join(str(v) for v in report["rgb"]))
    for name, stat in zip(INK_NAMES, report["box_stats"]):
        print(f"  {stat['index']} {name:<6} mean {stat['mean']} sd {stat['stddev']}")
    checker = report["checker_bw"]
    if checker is None:
        print("checker black/white: not measured")
    else:
        print(f"checker black/white (linear light): measured {checker['measured']} "
              f"expected {checker['expected']} difference {checker['difference']}")


def _run_measure(args: argparse.Namespace) -> int:
    out = checked_out_dir(args.out)
    photos = [_load_photo(path) for path in args.photo]
    patches, checker = _load_boxes(args.boxes)
    try:
        result = trial_measure.measure(photos, patches, checker)
    except trial_measure.GlareRejected as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_FAILED
    except ValueError as exc:
        raise UsageRefused(str(exc)) from exc
    report = _report(result)
    _print_report(report)
    out.mkdir(parents=True, exist_ok=True)
    (out / "palette.json").write_text(json.dumps(report, indent=2) + "\n")
    _swatch(result.rgb).save(out / "swatch.png", "PNG")
    print(f"wrote {out / 'palette.json'} and {out / 'swatch.png'}")
    return 0


def _measured_palette(path: str | None) -> list[int] | None:
    """The 18 values of a palette file written by `measure` (or a bare list)."""
    if path is None:
        return None
    try:
        data = json.loads(pathlib.Path(path).read_text())
        values = data["rgb"] if isinstance(data, dict) else data
        rgb = [int(v) for v in values]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise UsageRefused(f"cannot read the palette from {path}: {exc}") from exc
    if len(rgb) != 3 * trial_measure.INKS or any(not 0 <= v <= 255 for v in rgb):
        raise UsageRefused(f"the palette in {path} is not 18 values in 0..255")
    return rgb


def _variants(path: str, palette_path: str | None) -> list[tone.RenderParams]:
    measured = _measured_palette(palette_path)
    try:
        return trial_sheet.parse_variants(pathlib.Path(path).read_text(), measured)
    except (OSError, ValueError) as exc:
        raise UsageRefused(f"cannot use the parameters in {path}: {exc}") from exc


def _write_render(out: pathlib.Path, name: str, canvas: Image.Image) -> None:
    packed = panel_format.pack_panel(canvas)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.bin").write_bytes(packed)
    canvas.save(out / f"{name}.png", "PNG")
    print(f"wrote {out / f'{name}.bin'} ({len(packed)} bytes) and its preview")


def _run_sheet(args: argparse.Namespace) -> int:
    profile = _profile(args.profile, args.margins)
    out = checked_out_dir(args.out)
    variants = _variants(args.variants, args.palette)
    photo = _load_photo(args.photo)
    try:
        canvas = trial_sheet.contact_sheet(photo, profile, variants)
    except ValueError as exc:
        raise UsageRefused(str(exc)) from exc
    _write_render(out, f"sheet-{pathlib.Path(args.photo).stem}-{args.profile}", canvas)
    return 0


def _run_full(args: argparse.Namespace) -> int:
    profile = _profile(args.profile, args.margins)
    out = checked_out_dir(args.out)
    variants = _variants(args.params, args.palette)
    if len(variants) != 1:
        raise UsageRefused(f"full takes one parameter set, {args.params} has {len(variants)}")
    photo = _load_photo(args.photo)
    try:
        canvas = render.render_canvas(photo, profile, args.orientation, variants[0])
    except ValueError as exc:
        raise UsageRefused(str(exc)) from exc
    stem = pathlib.Path(args.photo).stem
    _write_render(out, f"full-{stem}-{args.profile}-{args.orientation}", canvas)
    return 0


def _run_bench(args: argparse.Namespace) -> int:
    profile = _profile(args.profile, args.margins)
    if args.kernel not in palette.KERNELS:
        raise UsageRefused(f"kernel must be one of {palette.KERNELS}: {args.kernel!r}")
    print(f"bench {args.profile}, kernel {args.kernel}, on this machine "
          f"(render: median of {trial_sheet.BENCH_REPEATS})")
    for name, seconds in trial_sheet.bench(profile, args.kernel):
        print(f"  {name:<24} {seconds:8.3f} s")
    return 0


def _add_photo_commands(commands: Any) -> None:
    sheet = commands.add_parser("sheet", help="render one photo with up to four parameter sets")
    full = commands.add_parser("full", help="render one photo over the whole frame")
    for sub, params_flag in ((sheet, "--variants"), (full, "--params")):
        sub.add_argument("--profile", required=True, help="hardware type key")
        sub.add_argument("--margins", help="the frame's hidden margins as l,t,r,b")
        sub.add_argument("--photo", required=True, help="the photo to render")
        sub.add_argument(params_flag, required=True, help="JSON file of render parameters")
        sub.add_argument("--palette", help="palette.json written by measure")
        sub.add_argument("--out", required=True, help="output directory outside the repository")
    sheet.set_defaults(run=_run_sheet)
    full.add_argument("--orientation", type=int, default=0, help="clockwise degrees")
    full.set_defaults(run=_run_full)
    bench = commands.add_parser("bench", help="time ingest and render here; writes nothing")
    bench.add_argument("--profile", required=True, help="hardware type key")
    bench.add_argument("--margins", help="the frame's hidden margins as l,t,r,b")
    bench.add_argument("--kernel", default=palette.KERNEL_FLOYD_STEINBERG,
                       help=f"one of {', '.join(palette.KERNELS)}")
    bench.set_defaults(run=_run_bench)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m server.photo.trial", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    chart = commands.add_parser("chart", help="write the six-ink chart for a frame type")
    chart.add_argument("--profile", required=True, help="hardware type key")
    chart.add_argument("--margins", help="the frame's hidden margins as l,t,r,b")
    chart.add_argument("--out", required=True, help="output directory outside the repository")
    chart.set_defaults(run=_run_chart)
    measure = commands.add_parser("measure", help="measure the inks from photos of the chart")
    measure.add_argument("--photo", action="append", required=True,
                         help="a photo of the chart; give one to three")
    measure.add_argument("--boxes", required=True, help="JSON file of the patch boxes")
    measure.add_argument("--out", required=True, help="output directory outside the repository")
    measure.set_defaults(run=_run_measure)
    _add_photo_commands(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    run: Callable[[argparse.Namespace], int] = args.run
    try:
        return run(args)
    except (OutDirRefused, UsageRefused) as exc:
        print(str(exc), file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
