---
phase: 87-photo-rendering-pipeline
plan: 06
subsystem: photo
tags: [pillow, trial, contact-sheet, bench, mypy, cli]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "server.photo.render (87-04), server.photo.trial chart/measure and the out-dir guard (87-05)"
provides:
  - "server.photo.trial_sheet: contact_sheet(source, profile, variants), cell_windows(profile, count), parse_variants(text, measured), bench(profile, kernel)"
  - "server.photo.trial: subcommands sheet, full, bench (beside chart and measure)"
  - "All four trial modules in the CI mypy file list and strict overrides"
affects: [FIT-03 on-glass trial rounds, render-speed decision (pre-render or not)]

tech-stack:
  added: []
  patterns:
    - "A sheet cell is rendered by render.render_canvas on dataclasses.replace(profile, visible_window=cell), then the cell region is copied onto a white panel canvas"
    - "Variant JSON: a list of objects (or one object) with exactly palette, gamma, s_curve, saturation, skin_saturation, sharpen, kernel; palette is \"nominal\", \"measured\" (from --palette palette.json) or 18 ints"

key-files:
  created:
    - server/photo/trial_sheet.py
    - server/photo/test_trial_sheet.py
  modified:
    - server/photo/trial.py
    - pyproject.toml

key-decisions:
  - "Grid: 2x2 when the window is taller than wide (EE02), 2x1 otherwise (EE04); 8 px white gutters; equal cells; unused cells, gutters and the area outside the window stay white"
  - "Label: 22 px black square at each cell's top-left with a white letter A-D (Pillow default font at 16 px, no smoothing on a P canvas)"
  - "Bench sources are drawn inline at 1600x1200 (production code never imports test-support); render is the median of 3 full-frame renders; ingest is one normalise() of an 8000x6000 JPEG"
  - "full writes full-<stem>-<profile>-<orientation>.bin/.png and takes exactly one parameter set; sheet writes sheet-<stem>-<profile>.bin/.png"

requirements-completed: []

duration: 25min
completed: 2026-12-19
---

# Phase 87 Plan 06: Trial Sheets, Full Renders and Bench Summary

**The trial tool can now put four (13.3") or two (7.3") render variants of the same crop on one refresh, render any photo full-frame in any orientation, and time the pipeline on whatever machine runs it.**

## Accomplishments

- `trial_sheet.contact_sheet()` renders every cell through the production `render.render_canvas` on a cell-window profile copy, so a cell is exactly what the frame would show at that size. Same params in every cell give byte-identical cells (tested).
- `parse_variants()` names the variant and the missing/unknown key, refuses an unknown kernel, a non-bool `sharpen`, a non-number knob, a short palette, and `"measured"` without a palette file.
- CLI: `sheet --profile K [--margins] --photo P --variants V.json [--palette F] --out D`, `full ... --params V.json --orientation N`, `bench --profile K [--margins] [--kernel NAME]`. Photos go through `ingest.normalise`; sheet and full use the out-dir guard (tested, including through a symlink); bench writes nothing (tested).

## Bench (build container, 4 cores, render median of 3, seconds)

| Profile | Kernel | test_card | skin | sky | field | ingest 8000x6000 |
|---------|--------|-----------|------|-----|-------|------------------|
| EE02 1200x1600 | floyd-steinberg | 0.119 | 0.139 | 0.145 | 0.147 | 0.082 |
| EE02 | bayer8 | 0.158 | 0.158 | 0.134 | 0.137 | 0.083 |
| EE02 | atkinson | 6.67 | 6.56 | 6.50 | 5.96 | 0.080 |
| EE04 702x448 window | floyd-steinberg | 0.038 | 0.036 | 0.035 | 0.036 | 0.099 |
| EE04 | bayer8 | 0.039 | 0.040 | 0.038 | 0.037 | 0.095 |
| EE04 | atkinson | 1.05 | 1.12 | 1.11 | 1.00 | 0.098 |

Floyd-Steinberg and Bayer are far inside the 25 s fleet deadline even at a few times slower on VPS-1; Atkinson (pure Python) on EE02 is ~6.5 s here and would need pre-rendering/caching if chosen. The synthetic ingest JPEG is a smooth gradient and decodes faster than a real 48 MP photo; run `bench` on VPS-1 to decide.

## Task Commits

1. Task 1 RED - `64af32b` (test); GREEN - `0832d93` (feat)
2. Task 2 - `cdc8273` (chore)

## Verification

- `pytest server/photo/test_trial_sheet.py`: 35 passed
- `pytest server/photo server/test_golden_render.py server/test_golden_giant_render.py stub-server/test_measured_fields_freeze.py server/test_import_boundaries.py -n auto`: 871 passed
- `mypy` (config, 362 files), `ruff check .`, function size (max 80, 6169 functions), comment-history, SPDX: pass
- `grep -cE "skypane_test_support|photo_synthetic"` on trial.py and trial_sheet.py: 0 and 0
- No `server.plane` import, no image file committed, PALETTE_RGB/plane/goldens untouched

## Deviations from Plan

- **[Rule 2 - interface]** Added a public `cell_windows(profile, count)` so tests and the owner's instructions can locate cells; it returns every cell of the grid, `count` only validates.
- `parse_variants` also accepts a single object (used by `full --params`), and refuses unknown keys.
- `bench` also accepts `--margins`, and refuses an unknown kernel with exit 2 instead of an argparse choice error.
- The new test file follows `test_render.py` in importing `photo_synthetic` directly (test-support on the path); it is not in the mypy file list, like the other photo tests.

## Known Stubs

None.

## Self-Check: PASSED

- server/photo/trial_sheet.py, server/photo/test_trial_sheet.py exist; trial.py and pyproject.toml modified
- Commits 64af32b, 0832d93, cdc8273 exist on claude/project-thread-3iexwt
