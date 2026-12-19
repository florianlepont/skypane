---
phase: 87-photo-rendering-pipeline
plan: 09
subsystem: photo
tags: [trial, on-glass, tone, approval]

requires:
  - phase: 87-photo-rendering-pipeline
    provides: "round-1 picks (87-08)"
provides:
  - "Owner-approved parameter table per panel type (below), frozen in 87-10"
affects: [87-10, 89, 90]

key-files:
  created: []
  modified: []

key-decisions:
  - "Approved 2026-12-19 12:15 UTC on the card \"Je fige ces réglages et je remets les deux cadres sur les avions ?\" -> \"Oui, fige et remets les avions\", after the French table was shown in the thread."
  - "13.3-inch brightness adapted per photo (owner's card choice \"Adaptée à chaque photo\"): a new RenderParams rule, not in the original plan."

requirements-completed: [FIT-03]

duration: 1h15 (owner-paced)
completed: 2026-12-19
---

# Phase 87 Plan 09: Round 2, Full-Frame Review and Approval Summary

**The owner reviewed eight of his photos full frame on both panels and approved one look per panel type.**

## Approved parameter table

| Setting | 7.3-inch (seeed-ee04-7in3-spectra6) | 13.3-inch (xiao-ee02-13in3-spectra6) |
|---------|-----------------------------------|--------------------------------------|
| Palette | nominal (= PALETTE_RGB) | 31,23,26, 255,255,255, 248,229,70, 168,40,42, 55,92,148, 59,106,83 |
| Gamma | 1.0 | 1.0, with dark_gamma 0.75: mean luma <= 60 -> 0.75, >= 110 -> 1.0, linear between |
| S-curve | 0.0 | 0.15 |
| Saturation | 1.0 | 0.80 |
| Skin saturation | 1.0 | 1.05 |
| Sharpen | no | yes |
| Kernel | floyd-steinberg | floyd-steinberg |

## How the 13.3-inch settled (all on the glass)

1. Round 2 (tone A-D on a daylight portrait): picked D (gamma 0.95, s 0.30, sat 1.30, skin 1.05).
2. Full frame: night street scene "zones trop sombres" -> shadow sheet on a night scene, picked the lightest (gamma 0.75, s 0.15): "beaucoup mieux".
3. Daylight portrait then "trop clair" -> brightness sheet, best gamma 1.0. The owner chose brightness adapted per photo (his eight photos split cleanly: two night scenes at mean luma 32-36, six daylight at 119-166).
4. A saturated blue object became a flat block -> saturation sheets; picked 0.80 with sharpen.
5. Backlit selfie with the final settings: "Ça m'a l'air bon".

## 7.3-inch

Round 2: A (no correction) beat B, D beat C, then A beat D. Full-frame review of all eight photos: faces natural, night scenes readable, colours "un peu terne" but accepted ("Non laisse").

## Per-photo verdicts (no images, no file names)

Night ride: hard to judge, dark as the original. Night street figure: good on 7.3-inch; 13.3-inch fixed by the shadow lift. Dog in snow: good, slightly greyer on 13.3-inch. Man and dog in a park: good on both. Dog indoors: good on 7.3-inch, pale on 13.3-inch before the adapted gamma. Portrait at a cathedral: natural faces. Dog on a blue block: vivid on 7.3-inch; 13.3-inch fixed by lower saturation. Backlit selfie: natural faces on both.

## Deviations

- Three adjustment loops on the 13.3-inch instead of at most two, at the owner's request each time.
- Known tool issue: a 2-cell sheet always labels its cells A and B, so the second 7.3-inch sheet showed C/D as A/B; caught and resolved with a head-to-head sheet.
- SEED-028 (per-frame user/admin photo settings) planted at the owner's request.
