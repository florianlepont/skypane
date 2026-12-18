---
phase: 85-global-audit-before-delivery
plan: 02
subsystem: ux-ui
tags: [audit, ux, ui, register, iphone]

requires:
  - phase: 77-getting-started-wizard-and-gift-frames
    provides: the wizard and gift-frame journey walked here
provides:
  - "sections/ux-ui.md: walk matrix, UX-01..UX-15 and UI-01..UI-12, deployed walk, local seeded walk, frame screens, iPhone confirmation"
affects: [85-04 compile and triage, 85-06 UX/UI fixes]

tech-stack:
  added: []
  patterns:
    - "Account- and frame-creating steps walked on a local seeded copy of the same release, never on the live fleet (D-06)"

key-files:
  created:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/ux-ui.md
  modified: []

key-decisions:
  - "Frame screens audited from renders of the current code, not from the older project-files captures (D-07)"
  - "Screenshots stay in the project-files folder audit-85/; none is committed"

patterns-established: []

requirements-completed: [AUD-02, AUD-01]

duration: two sessions (2026-12-17 and 2026-12-18)
completed: 2026-12-18
---

# Phase 85 Plan 02: UX/UI walk Summary

**The tester journey and every Console page walked at 390 and 1440 px, EN/FR, light/dark, on a local seeded copy and on the deployed site, frame screens read from renders, and 12 key checks confirmed by the owner on his iPhone: 27 rows (UX-01..UX-15, UI-01..UI-12), none held.**

## Performance

- **Completed:** 2026-12-18
- **Tasks:** 3 of 3 (deployed walk, local seeded walk and frame screens, iPhone check)
- **Files created:** 1 section file and this summary

## Accomplishments

- Local seeded walk (commit `22b6bba`, companion tree equal to main `6f88b6e`):
  welcome QR link, e-mail, sign-up and sign-in through the fake Auth0, claim,
  every wizard page, Home, feedback, Account and the delete dialog, 8 times
  (390/1440 x EN/FR x light/dark); Prepare a frame and Factory reset through
  the simulated chip 4 times; every Console page at all 8 combinations.
  Automated overflow, emoji, broken-image, English-on-French, 44px target,
  contrast and focus checks on every captured page.
- Deployed walk (build `7506efb`, 2026-12-18) in the built-in browser of the
  owner's Mac, normal use only: Home, Flights, Account (390 FR light),
  Console Fleet and a frame page (1440 FR dark). It added UX-13, UX-14, UX-15,
  UI-11 and UI-12.
- Frame screens rendered from the current code at 1200x1600 and 800x480:
  16 screens listed with their render source (UX-01, UX-03, UX-10, UX-11).
- iPhone (D-05): on 2026-12-18 at 13:37 UTC the owner answered "tout est bon"
  to 12 checks covering UX-05, UX-06, UX-08, UX-12, UX-13, UX-14, UX-15 (via
  Home), UI-03, UI-04, UI-06, UI-08/UI-11, UI-09, UI-12, UX-09, UI-01/UI-02,
  UX-01, a native select (Frame settings, wake interval) and Home spot checks.
  The checks ran after the 85-06 fix deploy, so they confirm the fixes; each
  row carries "iPhone: confirmed 2026-12-18".

## Findings by severity

| Severity | Count | IDs |
|----------|-------|-----|
| Medium | 5 | UX-01, UX-02, UX-03, UX-13, UI-01 |
| Low | 22 | the other UX- and UI- rows |

No high or critical finding; no held item.

## Deviations from Plan

- The iPhone check (Task 3) was run after the fixes were deployed rather than
  before triage, so it confirms the fixed state; no row was re-graded.
- The deployed walk covered the owner's own pages at two width/theme/language
  combinations; the other combinations rest on the local walk of the same
  companion code.

## Not checked

Map tiles (blocked network on the audit host; the fallback note showed),
anything that would create an account or a frame on the live fleet.
