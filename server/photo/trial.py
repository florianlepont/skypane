# SPDX-License-Identifier: AGPL-3.0-only
"""Owner-run tool for the on-glass photo trial.

`python3 -m server.photo.trial chart --profile <key> --out <dir>` writes the
six-ink chart a frame shows; `measure` turns the owner's photos of that
chart into a measured palette.

Outputs go only to a directory outside the repository: every command
resolves `--out` (following symlinks) and refuses it when it is the
repository root or lies under it. The owner's photos and everything
derived from them stay off git, `.planning/`, project files and CI.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from collections.abc import Callable

from server import frame_window, hardware, panel_format
from server.photo import trial_chart

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
# Both real frame types, including the gated EE04.
_PROFILE_ENV = {hardware.SECOND_ENV_VAR: "1"}

EXIT_REFUSED = 2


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m server.photo.trial", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    chart = commands.add_parser("chart", help="write the six-ink chart for a frame type")
    chart.add_argument("--profile", required=True, help="hardware type key")
    chart.add_argument("--margins", help="the frame's hidden margins as l,t,r,b")
    chart.add_argument("--out", required=True, help="output directory outside the repository")
    chart.set_defaults(run=_run_chart)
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
