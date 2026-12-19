---
phase: 87-photo-rendering-pipeline
plan: 02
subsystem: photo
tags: [pillow, dithering, geometry, tone, palette]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "server/photo package (87-01)"
provides:
  - "server.photo.geometry: ORIENTATIONS, PhotoLayout, layout(profile, orientation)"
  - "server.photo.palette: NOMINAL_RGB, KERNELS (floyd-steinberg, atkinson, bayer8), palette_image(rgb), dither(source, rgb, kernel)"
  - "server.photo.tone: RenderParams (frozen), apply(source, params)"
affects: [87-04 pyproject registration, 87-05 trial CLI, 87-06 render/goldens, 90 photo cycle, 91 orientation]

tech-stack:
  added: []
  patterns:
    - "Orientation = clockwise degrees in viewer space; dither in viewer space, then lossless transpose"
    - "Quantize against a 6-entry palette image, then frombytes + padded_palette() so indices stay IDX order"
    - "Range map [0,255] onto the palette's black and white as the last pre-processing step"

key-files:
  created:
    - server/photo/geometry.py
    - server/photo/test_geometry.py
    - server/photo/palette.py
    - server/photo/tone.py
    - server/photo/test_palette_tone.py
  modified: []

key-decisions:
  - "The soft S is applied to the gamma output, so the curve is a composition of two monotonic maps"
  - "RenderParams also validates gamma > 0, 0 <= s_curve < 1 (keeps the curve monotonic) and non-negative saturations"
  - "Bayer 8x8 threshold spans the full 0..255 range: with six far-apart inks a smaller spread leaves mid greys on one ink"

patterns-established:
  - "Photo tests build every image in the test; no image file read or committed"

requirements-completed: [FIT-01, FIT-03]

duration: 30min
completed: 2026-12-19
---

# Phase 87 Plan 02: Geometry, Palette/Kernels and Natural Tone Summary

**One pure `layout()` maps a resolved profile and orientation to window, viewer-space target and transpose; three deterministic kernels dither onto any six RGB triples in IDX order; the natural pre-processing is a pure function of a frozen `RenderParams`.**

## Performance

- **Duration:** about 30 min
- **Completed:** 2026-12-19
- **Tasks:** 2/2
- **Files created:** 5

## Accomplishments

- `geometry.layout`: EE02 whole 1200x1600 panel, EE04 type window (48, 30, 702x448) or a frame's resolved window; target (w, h) at 0/180 and (h, w) at 90/270; ValueError outside ORIENTATIONS. A marker test pins the convention (viewer top-left lands at physical top-left / top-right / bottom-right / bottom-left for 0/90/180/270) over 3 profiles x 4 orientations.
- `palette`: `NOMINAL_RGB` is a copy of `PALETTE_RGB`; `palette_image` holds exactly six entries (ValueError otherwise); `dither` returns a P image with indices 0..5 and `padded_palette()` attached, for Floyd-Steinberg (`quantize`), Atkinson (pure Python) and Bayer 8x8 (ImageChops + `quantize(NONE)`); unknown kernel raises.
- `tone`: tone LUT (gamma then soft S), skin-weighted saturation (HSV hue mask about 5-50 degrees with soft edges, `Image.composite`), optional `UnsharpMask(1, 50, 2)`, per-channel range map onto the palette's black/white. No automatic contrast stretch.

## Measurements (this container: 4 cores, Python 3.13.18, Pillow 13.0.0)

Synthetic gradient+noise source, nominal palette, params gamma 0.95 / s 0.15 / sat 1.15 / skin 1.0:

| Step | 1200x1600 | 702x448 |
|------|-----------|---------|
| tone.apply | 0.081 s | 0.012 s |
| floyd-steinberg | 0.043 s | 0.006 s |
| atkinson | 6.86 s | 1.22 s |
| bayer8 | 0.055 s | 0.007 s |

Atkinson stays a trial candidate only: if it wins, phases 89/90 must render at crop-save time and cache the packed file (T-87-08).

## Task Commits

1. **Task 1 RED: geometry tests** - `8793089` (test)
2. **Task 1 GREEN: geometry.layout** - `eda3e4a` (feat)
3. **Task 2 RED: palette/kernel/tone tests** - `f1b0deb` (test)
4. **Task 2 GREEN: palette.py, tone.py** - `cc18381` (feat)
5. **Atkinson docstring states measured cost** - `f5664a7` (docs)

## Verification

- `pytest server/photo -q`: 111 passed (geometry 35, palette/tone 43, ingest 33)
- `mypy --strict --follow-imports=silent` on geometry.py, palette.py, tone.py and both test files: no issues
- `ruff check server/photo`, `check_function_size.py check --max 80 server`, `check_comment_history.py check`, `check_spdx_headers.py check`: pass
- `pytest server/test_golden_render.py server/test_golden_giant_render.py server/test_dither.py server/test_import_boundaries.py`: 423 passed
- No `server.plane` import in the new modules; no `autocontrast` in tone.py; `git diff --stat HEAD -- server/panel_format.py server/plane server/fixtures/golden`: empty

## Deviations from Plan

- **[Rule 1 - test correctness] Mid-grey and solid-ink expectations adjusted.** With the nominal palette, FS mixes mid grey from the coloured inks (blue/green are mid-tones), not black+white, and Bayer ordered dithering perturbs solid inks by design. Replaced with: FS keeps the mean colour of grey and skin within 4 levels, every kernel mixes mid grey from at least 3 inks, and Atkinson (like FS) keeps solid inks. The plan's listed behaviours are all covered.
- **[Rule 2] Extra RenderParams validation** (gamma > 0, 0 <= s_curve < 1, non-negative saturations) beyond palette length and kernel.
- **Atkinson cost:** measured 6.9 s at 1200x1600 here, not the 20 s the plan assumed; the docstring states the measured figure.
- The new modules are not yet in `pyproject.toml`'s mypy list or coverage settings: plan 87-04 owns that registration.

## Known Stubs

None. `MEASURED_RGB` is intentionally absent until the owner approves the measured palette (later plan).

## Self-Check: PASSED

- server/photo/geometry.py, palette.py, tone.py, test_geometry.py, test_palette_tone.py exist
- Commits 8793089, eda3e4a, f1b0deb, cc18381, f5664a7 exist on claude/project-thread-3iexwt
