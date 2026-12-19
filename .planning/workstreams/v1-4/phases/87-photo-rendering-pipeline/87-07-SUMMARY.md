---
phase: 87-photo-rendering-pipeline
plan: 07
subsystem: photo
tags: [trial, on-glass, measurement, palette]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "server.photo.trial chart/measure (87-05)"
provides:
  - "Measured six-ink values for both real panel types (numbers only)"
  - "Edge report of the 13.3-inch mat"
affects: [87-08, 87-09, 87-10]

key-files:
  created: []
  modified: []

key-decisions:
  - "Trial on the two production frames, held with display_enabled false (owner's go-ahead card \"Oui, tu fais tout\", 2026-12-19): wall EE02 d_64edfdd2, production EE04 d_ecbf0dc0 (window l48 t30 r50 b0). The retired id d_3f63502b and the bench id were not used."
  - "Trial images reached the frames by writing panel.bin atomically (install + mv) through scripts/vps_exec.py; the display-off hold leaves panel.bin alone after its first render."
  - "13.3-inch chart re-shot at an angle to avoid reflections: no glare but washed out, so its measurement is recorded but not used."

requirements-completed: []

duration: 3h (owner-paced)
completed: 2026-12-19
---

# Phase 87 Plan 07: Ink Chart and Measurement Summary

**Both frames showed the six-ink chart; the owner's daylight photos gave a usable measurement on the 7.3-inch panel and a washed-out one on the 13.3-inch.**

## What happened

- 06:46 UTC: display_enabled set false on both frames via `device_config.save_device_config` (as skypane, release dir). Pre-trial panel hashes: EE02 1181a3bb..., EE04 1b22516d...
- Charts written to both `panel.bin`; the owner sent photos, first with reflections, then re-shot.
- Measured (white normalised, central half of each patch):
  - EE04: 62,46,52 / 255,255,255 / 255,234,59 / 177,49,51 / 65,88,142 / 68,106,101
  - EE02: 121,118,125 / 255,255,255 / 255,247,146 / 187,116,120 / 129,153,205 / 145,160,154
  - Checkerboard check about -0.23 on both (phone tone curve, flare): black reads too light.
- Edge report: the 13.3-inch mat hides about 20 px each side (a little more on the right); the 7.3-inch window matched its stored margins.
- No published measured Spectra 6 values were found to cross-check (web search).

## Deviations

- The owner's photos of the frames stayed in the thread uploads and `/tmp/skypane-photo-trial/` only, deleted in 87-10.
