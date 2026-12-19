---
phase: 87-photo-rendering-pipeline
plan: 05
subsystem: photo
tags: [pillow, trial, palette, measurement, cli]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "server.photo.ingest (87-01), server.photo.palette NOMINAL_RGB (87-02)"
provides:
  - "server.photo.trial_chart: chart_layout(profile) -> ChartLayout, chart_canvas(profile) -> P canvas"
  - "server.photo.trial_measure: measure(photos, boxes, checker_box=None) -> MeasuredPalette, BoxStat, GlareRejected"
  - "server.photo.trial: owner-run CLI (chart, measure), checked_out_dir / OutDirRefused output guard"
affects: [87 trial-sheets plan (extends trial.py, registers mypy modules), D-05 palette measurement]

tech-stack:
  added: []
  patterns:
    - "Every trial command resolves --out (symlinks followed) and exits 2 when it is the repo root or under it, before writing anything"
    - "Chart photos decoded through ingest.normalise(); patch boxes are in the coordinates of that <=1600 px copy"

key-files:
  created:
    - server/photo/trial.py
    - server/photo/trial_chart.py
    - server/photo/trial_measure.py
    - server/photo/test_trial_chart_measure.py
  modified: []

key-decisions:
  - "Chart grid: 20 px content margin, 40 px gutters, 3 columns; two patch rows and a half-height third row holding the black/white and blue/white checkerboards"
  - "Ticks: 4 px every 5 px, 10 px every 25 px, blue, inside a 1-px red window border"
  - "Checkerboard check is reported in white-normalised linear light, averaged over the three channels: (measured, expected, measured - expected)"
  - "Glare refusal is an exception (GlareRejected with .rejected and .box_stats); the CLI exits 1 and writes nothing"

requirements-completed: []

duration: 35min
completed: 2026-12-19
---

# Phase 87 Plan 05: Six-Ink Chart and Palette Measurement Summary

**The trial tool now writes a measurable six-ink chart for either frame type and turns one to three photos of it into a white-normalised palette, with glare rejection and a linearity check, and it cannot write inside the repository.**

## Accomplishments

- `trial_chart.chart_canvas(profile)`: panel-sized P canvas; 3x2 solid patches in IDX order inside the window with >= 40 px white gutters, index digit (default bitmap font, enlarged without smoothing) in a contrasting ink, 1-px black/white and blue/white checkerboards, red 1-px window border, blue rulers every 5 px (long every 25 px), white outside the window. `chart_layout()` exposes the boxes.
- `trial_measure.measure()`: central-50% means, per-channel median across shots, refusal above sd 8, sRGB linearisation, per-channel white gains, re-encode; white is (255, 255, 255). Stdlib `statistics` + `ImageStat`, no numpy.
- `python3 -m server.photo.trial chart --profile <key> [--margins l,t,r,b] --out <dir>` writes `chart-<key>.bin` + `.png`; margins are validated with `frame_window.validate` (refused on EE02). `measure --photo ... --boxes boxes.json --out <dir>` prints the 18 values, per-box stats and the checker check, writes `palette.json` and `swatch.png` (measured row over nominal row).

## Task Commits

1. Task 1 RED - `0e85af1` (test); GREEN - `c5dd310` (feat)
2. Task 2 RED - `7fe8eee` (test); GREEN - `41dfc9f` (feat)

## Verification

- `pytest server/photo/test_trial_chart_measure.py`: 52 passed; `pytest server/photo server/test_import_boundaries.py -n auto`: 722 passed (isolation test still passes with the new modules)
- CLI: EE02 chart 960000 bytes, EE04 chart 192000 bytes under /tmp; `--out ./x` exits 2 and creates nothing
- mypy --strict (3 modules + test), ruff, function size (max 80), comment-history, SPDX, image-file guard: pass
- No `server.plane` import, no image file committed, PALETTE_RGB/plane/goldens untouched

## Deviations from Plan

- **[Rule 1 - test correctness]** The ruler test checks the edges away from the corners (LONG_TICK + 2 px), where a tick of the perpendicular edge legitimately occupies the first rows/columns.
- **[Rule 1 - interface]** `MeasuredPalette` has no `rejected` field: a palette is never returned while a box is rejected, so the indices travel on `GlareRejected.rejected` (with `box_stats`). The checkerboard test fills the box per channel so the synthetic "linear camera" matches the per-channel white normalisation.
- boxes.json is an object `{"patches": [...6], "checker_bw": [...]}`; the plan did not fix the shape.
- The white patch is white on white on the chart (no outline), so its box is placed from the grid; the photo instructions should mention this.
- mypy registration of the trial modules is left to the trial-sheets plan, as the plan says.

## Known Stubs

None.

## Self-Check: PASSED

- server/photo/trial.py, trial_chart.py, trial_measure.py, test_trial_chart_measure.py exist
- Commits 0e85af1, c5dd310, 7fe8eee, 41dfc9f exist on claude/project-thread-3iexwt
