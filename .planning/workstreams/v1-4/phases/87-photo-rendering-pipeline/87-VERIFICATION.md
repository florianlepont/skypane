---
phase: 87-photo-rendering-pipeline
verified: 2026-12-19T13:30:00Z
status: passed
score: 3/4 success criteria met as written, 1/4 met with an owner-accepted limitation
requirements: [PHOTO-03, FIT-01, FIT-03, FIT-04]
overrides_applied: 1
overrides:
  - criterion: 2
    decision: "The 13.3-inch type has no per-frame calibrated window (frame_window refuses portrait margins), so a photo fills the whole panel there and the mat hides about 20 px each side; the owner reviewed every photo on that frame and approved the result (2026-12-19)"
covered_files:
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-01-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-02-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-03-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-04-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-05-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-06-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-07-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-08-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-09-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-10-SUMMARY.md
  - .planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-UAT.md
  - server/photo/ingest.py
  - server/photo/render.py
  - server/photo/palette.py
  - server/photo/tone.py
  - server/photo/test_render_golden.py
  - server/photo/test_isolation.py
  - scripts/check_image_files.py
  - hardware/PHOTO-PALETTE.md
---

# Phase 87 verification

UAT: 6/6 passed (87-UAT.md), tests 1-5 on the two real frames during the on-glass trial, test 6 (both frames back on planes) confirmed by the owner ("oui", 2026-12-19). CI green on the phase branch (draft PR 1178).

## Success criteria

1. **Ingest: upright, reduced, recompressed, no metadata, original never written.** Met. `server/photo/ingest.normalise()` (87-01): format allow-list JPEG/PNG/WebP (MPO accepted as JPEG), pixel cap before decode, EXIF transpose, ICC to sRGB, 1600 px long side, JPEG rebuilt from pixels so no EXIF, GPS, ICC or COM survives; works on bytes in memory. `server/photo/test_ingest.py` covers every orientation tag and each metadata field.
2. **Fills the visible window on both sizes, portrait and landscape, four orientations.** Met with the limitation above. `server/photo/test_render.py` checks no white band inside the window for every source shape and orientation on both types and with a custom 7.3-inch window; on glass, all eight owner photos filled both frames.
3. **Owner-approved pre-processing and dithering on a real panel with skin tones, pinned by goldens.** Met. Trial 87-07..09 on both frames with the owner's own photos (faces, backlit selfie, night, indoor); approval on the card "Oui, fige et remets les avions" after the French table (87-09). Values frozen in `palette.PHOTO_RGB_BY_TYPE` / `tone.natural_params`, documented in `hardware/PHOTO-PALETTE.md`, pinned by 17 golden hashes of synthetic images (`server/photo/test_render_golden.py`).
4. **Plane outputs byte-identical, no plane import, image-file guard.** Met. `git diff <merge-base>..HEAD` is empty for `server/fixtures/golden`, `server/panel_format.py`, `server/plane`, `stub-server/measured_fields_freeze.json` and `stub-server/test_measured_fields_freeze.py`; plane goldens, giant goldens and the freeze test pass; `server/photo/test_isolation.py` proves no `server.plane` import; `scripts/check_image_files.py` runs in CI ("Image file guard").

## Requirements

PHOTO-03 (criterion 1), FIT-01 (criterion 2), FIT-03 (criterion 3), FIT-04 (criterion 4): complete.

## Privacy of the trial

The owner's photos and photos of the frames were never committed, never in `.planning/`, never CI artifacts. Trial renders and temp files were deleted on the VPS (`/tmp/skypane-photo-trial`, the frames' trial `img/` copies) and in the container; both frames' display was turned back on and repainted the plane screen (87-10).

## Carried forward

- Render is fast enough to run live (0.26 s on 13.3-inch, 0.05 s on 7.3-inch): phases 89/90 need no pre-render cache.
- The trial CLI's variant JSON does not expose the adapted-brightness keys.
- A 2-cell trial sheet labels its cells A/B whatever variants they hold.
- SEED-028: let the admin or the frame's user adjust photo settings per frame (v1.5).
