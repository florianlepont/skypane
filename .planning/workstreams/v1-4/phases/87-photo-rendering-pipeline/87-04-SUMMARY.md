---
phase: 87-photo-rendering-pipeline
plan: 04
subsystem: photo
tags: [pillow, render, isolation, mypy]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "ingest (87-01); geometry, palette, tone (87-02)"
provides:
  - "server.photo.render: render_canvas(source, profile, orientation, params, centering) -> P canvas; render_panel(...) -> packed bytes"
  - "test-support/photo_synthetic.py: test_card, skin_gradient, sky_gradient, green_field, SOURCES, SOURCE_SIZES, unpack"
  - "Two-way child-interpreter import isolation test (server/photo/test_isolation.py)"
  - "Every photo module in pyproject mypy files + strict overrides; photo tests omitted from coverage"
affects: [87-05 trial CLI, 87-06 goldens, 90 photo cycle, 91 orientation]

tech-stack:
  added: []
  patterns:
    - "ImageOps.fit(LANCZOS, centering) -> tone.apply -> palette.dither in viewer space, then transpose and visible_window.place"
    - "Import the synthetic helper as a module (`import photo_synthetic`) so pytest never collects its `test_card` function"

key-files:
  created:
    - server/photo/render.py
    - server/photo/test_render.py
    - server/photo/test_isolation.py
    - test-support/photo_synthetic.py
  modified:
    - pyproject.toml

key-decisions:
  - "The photo path loads only server, server.photo.*, panel_format, hardware, device_policy, visible_window (frame_window is allowed but not loaded)"
  - "Marker test uses a source of the exact viewer-space target size, so the fit crops nothing and the corner marker cannot be cropped away"

requirements-completed: [FIT-01, FIT-04]

duration: 25min
completed: 2026-12-19
---

# Phase 87 Plan 04: Photo Render and Isolation Summary

**`render_panel` fills the calibrated window edge to edge on both panel sizes, in all four orientations and for every aspect ratio tested, and is byte-identical across runs. Child-interpreter tests show that neither the photo path nor the plane path imports the other.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-19
- **Tasks:** 2/2
- **Files:** 4 created, 1 modified

## Accomplishments

- `render.py`: converts to RGB, `ImageOps.fit` to the viewer-space target (LANCZOS, `centering`), `tone.apply`, `palette.dither`, lossless transpose, `visible_window.place`; `render_panel` packs it. No file I/O and no `publish_canvas`.
- `test_render.py` (234 cases): packed size 960000/192000 in every orientation; 192 cases with no all-white window edge (4 sources x 4 sizes x EE02/EE04/EE04-custom x 4 orientations); mat strips repeat the window edges; the red top-left marker lands in the named corner and in no other; the output is deterministic; centering (0,0.5) vs (1,0.5) moves a panorama's red end in and out of view; an invalid orientation raises; L/RGBA/P/CMYK sources are converted.
- `test_isolation.py`: the photo side loads only the allowed `server.*` set and nothing from `server.plane*`. The plane side walks all 88 `server.*` modules it loads and none of them is `server.photo*`.

## Render timings (this container: 4 cores, Python 3.13.18, Pillow 13.0.0)

4000x3000 synthetic skin gradient, nominal palette, full `render_panel`:

| Profile | Kernel | 0° | 90° |
|---------|--------|----|-----|
| EE02 1200x1600 | floyd-steinberg | 0.21 s | 0.26 s |
| EE02 1200x1600 | bayer8 | 0.22 s | 0.26 s |
| EE04 800x480 | floyd-steinberg | 0.13 s | 0.09 s |
| EE04 800x480 | bayer8 | 0.13 s | 0.08 s |

Atkinson was not re-timed here (87-02 measured 6.9 s at 1200x1600).

## Task Commits

1. **Task 1 RED: synthetic sources and render tests**: `e7cebd8` (test)
2. **Task 1 GREEN: render.py**: `5de6099` (feat)
3. **Task 2: isolation tests and pyproject registration**: `2498d16` (test)

## Verification

- `pytest server/photo`: 347 passed
- Plane goldens (both), `stub-server/test_measured_fields_freeze.py`, `server/test_import_boundaries.py`: 437 passed
- `mypy` (config-driven): no issues in 358 source files
- `ruff check .`, `check_function_size.py --max 80` (all trees), `check_comment_history.py`, `check_spdx_headers.py`, `check_image_files.py`: pass
- `git diff` on server/fixtures/golden, server/panel_format.py, server/plane, the freeze JSON and test: empty
- `grep -cE "publish_canvas|open\(|server\.plane" server/photo/render.py` = 0; no save/write/open in photo_synthetic.py; no image file committed

## Deviations from Plan

- **The marker test uses a source sized to the target.** Rendering at the target size keeps the corner marker from being cropped. Aspect-ratio coverage comes from the no-white-band matrix.
- `test-support` tests: 51 setup errors in `test_frame_prep_leak_scan.py` because no browser is installed in this container. The same errors appear with this plan's changes stashed, so they were there before.

## Known Stubs

None. Golden hashes for photo renders wait for the owner's on-glass approval (later plan).

## Self-Check: PASSED

- server/photo/render.py, test_render.py, test_isolation.py, test-support/photo_synthetic.py exist
- Commits e7cebd8, 5de6099, 2498d16 exist on claude/project-thread-3iexwt
