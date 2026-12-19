---
phase: 87-photo-rendering-pipeline
plan: 08
subsystem: photo
tags: [trial, on-glass, palette, kernel]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "measured palettes (87-07), trial sheets (87-06)"
provides:
  - "Round-1 picks: palette and kernel per panel type"
affects: [87-09, 87-10]

key-files:
  created: []
  modified: []

key-decisions:
  - "Kernel: Floyd-Steinberg on both types. Bayer8 dropped after the first sheet (broken green/pink banding with the measured palette); Atkinson never preferred and too slow for live render on the 13.3-inch panel (about 6.5-6.9 s in the container)."
  - "7.3-inch: nominal palette (owner picked A over the measured palette)."
  - "13.3-inch: the owner asked for a mix of nominal and measured; of 25 %, 50 % and 75 % blends of nominal toward the EE04 measurement he picked 50 %: 31,23,26 / 255,255,255 / 248,229,70 / 168,40,42 / 55,92,148 / 59,106,83."
  - "VPS-1 bench (Task 3) skipped: not covered by the owner's go-ahead, and container timings settle the question (Floyd-Steinberg render 0.26 s on 13.3-inch, 0.05 s on 7.3-inch, in-process)."

requirements-completed: []

duration: 1h (owner-paced)
completed: 2026-12-19
---

# Phase 87 Plan 08: Round 1 (Palette and Kernel) Summary

**Floyd-Steinberg on both panels; the 7.3-inch keeps the nominal inks, the 13.3-inch takes a 50 % blend toward the 7.3-inch measurement.**

## Notes

- Round-1 sheets used the owner's photos (a backlit selfie on the 13.3-inch, a portrait with a dog on the 7.3-inch), base tone gamma 1.0, s_curve 0.1, saturation 1.15.
- The 13.3-inch wall frame refreshes only on its 15-minute display-off check-in unless its frame page is opened (reactive window); the owner cannot unhook it to press the key. This paced the 13.3-inch rounds.
