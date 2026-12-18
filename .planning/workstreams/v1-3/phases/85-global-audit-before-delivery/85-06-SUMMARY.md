---
phase: 85-global-audit-before-delivery
plan: 06
subsystem: ux-ui
tags: [audit, ux, ui, mockups, companion, console]

requires:
  - phase: 85-global-audit-before-delivery
    provides: "triaged UX/UI rows (85-04), security fixes deployed (85-05)"
provides:
  - "UX-01..09, UX-12..15 and UI-01..09, UI-11, UI-12 fixed in #1167 (main a1b4ef8)"
  - "Deploy run 50293755676 (with #1170), success"
affects: [85-08]

tech-stack:
  added: []
  patterns:
    - "Every visible fix shown as a mockup board and approved before code (D-15)"

key-files:
  created: []
  modified:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/ux-ui.md

key-decisions:
  - "Owner approved every board on 2026-12-18 ('je valide toutes les maquettes'); boards kept in the project-files folder mockups/audit-85/"
  - "UI-10 kept: not a defect (the different fill is the hover state)"
  - "UX-10 (frame screens in one language) moved to v1.4; UX-11 (offline frame screen next step) moved to v1.5 under D-08 since it is a firmware screen"

patterns-established: []

requirements-completed: [AUD-02, AUD-01]

duration: about a day
completed: 2026-12-18
---

# Phase 85 Plan 06: UX/UI fixes Summary

**24 UX/UI rows fixed in one batch (#1167) after the owner approved every mockup board, deployed with #1170 and confirmed by the owner on his iPhone ("tout est bon").**

## Performance

- **Completed:** 2026-12-18
- **Tasks:** all (mockups, owner approval, fixes, deploy)

## Accomplishments

- Mockup boards for every `to fix` UX/UI row, phone and desktop, light and
  dark where colours change; owner approval 2026-12-18.
- #1167 (`a1b4ef8`), "Audit fixes: consistent names, clearer counts and
  Console states": UX-01..UX-09, UX-12..UX-15, UI-01..UI-09, UI-11, UI-12,
  each with a behaviour test, EN/FR in parity.
- Deployed together with #1170 (wizard 3 s check-in) in deploy run
  50293755676, success (owner approved the production environment).
- iPhone confirmation on the deployed fixes, 2026-12-18 (see 85-02).

## Kept or moved

| ID | Decision |
|----|----------|
| UI-10 | kept: not a defect (hover state) |
| UX-10 | v1.4 |
| UX-11 | v1.5 (D-08) |

## Deviations from Plan

- One PR instead of several batches: the boards were approved together.
- No row needed a `doc handover:` text.
