---
phase: 87-photo-rendering-pipeline
plan: 10
subsystem: photo
tags: [freeze, golden, cleanup, palette]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "approved parameter table (87-09)"
provides:
  - "palette.MEASURED_RGB_BY_TYPE (measurement record) and palette.PHOTO_RGB_BY_TYPE (approved palettes), palette.blend()"
  - "tone.natural_params(hardware_key); RenderParams.dark_gamma/dark_mean/bright_mean and tone.photo_gamma()"
  - "render.render_canvas/render_panel default to natural_params(profile.key)"
  - "hardware/PHOTO-PALETTE.md, ARCHITECTURE.md entry for server/photo/"
  - "server/photo/test_render_golden.py + fixtures/photo_render_baseline.json (17 cases)"
affects: [89, 90, 91]

key-files:
  created:
    - hardware/PHOTO-PALETTE.md
    - server/photo/test_render_golden.py
    - server/photo/fixtures/photo_render_baseline.json
  modified:
    - server/photo/palette.py
    - server/photo/tone.py
    - server/photo/render.py
    - server/photo/test_palette_tone.py
    - ARCHITECTURE.md

key-decisions:
  - "MEASURED_RGB_BY_TYPE keeps the raw measurements; the palettes actually used live in PHOTO_RGB_BY_TYPE (7.3-inch nominal, 13.3-inch = blend(nominal, EE04 measurement, 0.5)), since neither type uses its own measurement."
  - "Adapted brightness is a RenderParams rule (dark_gamma None by default), so the 7.3-inch params stay the neutral record."
  - "Simulated types have no natural params: natural_params raises KeyError, so render with params=None does too."
  - "No pre-rendering needed: Floyd-Steinberg render 0.26 s (13.3-inch) and 0.05 s (7.3-inch) in-process."

requirements-completed: [FIT-01, FIT-03, FIT-04]

duration: 40min
completed: 2026-12-19
---

# Phase 87 Plan 10: Restore, Clean Up and Freeze Summary

**Both frames are back on planes with no trial trace, and the approved look is the photo render's default, pinned by 17 golden hashes of synthetic images.**

## Task 1: restore and clean

- 12:15 UTC: display_enabled true on both frames (same tool as the switch-off). Next poll (12:16) repainted the plane screens; hashes back to the pre-trial values (EE02 1181a3bb..., EE04 1b22516d..., same held flights). The wall frame fetched it at 12:16:17.
- Deleted from each frame's `img/` the 7 (EE02) and 8 (EE04) trial copies (every file there written after the 06:46 switch-off and before the new panel); `panel.bin.trial-tmp` removed; VPS `/tmp/skypane-photo-trial` removed.
- Container `/tmp/skypane-photo-trial` removed (photos, shots, renders). Only parameter JSON files (numbers) kept outside the repo until the phase closes.
- The gallery PNGs were not touched: none was written during the hold.
- The owner's uploads remain in the project thread (platform-managed), as agreed in D-03.

## Tasks 2-3: freeze

- Values match the 87-09 table; tests assert them, the plane palette literal, the 50 % blend, adapted gamma at 20/60/85/110/200, and refusal of simulated keys.
- Goldens: both real types x 4 orientations x {test_card 1600x1200, skin_gradient 1200x1600} + EE04 with a custom window = 17; two consecutive runs pass.
- Checks: server/photo 469 tests, plane goldens + giant goldens + measured-fields freeze pass; mypy, ruff, function size, comment history, image files, SPDX clean; no image or .bin under server/photo; no diff in server/panel_format.py, server/plane, server/fixtures/golden.

## Deviations

- Plan named only MEASURED_RGB_BY_TYPE; PHOTO_RGB_BY_TYPE added because the approved palettes are not the measured ones.
- The adapted-brightness rule is new (owner's card choice in 87-09).
- The trial CLI's variant JSON does not expose the adapted-brightness keys (not needed once frozen).
