---
phase: 85-global-audit-before-delivery
plan: 01
subsystem: security
tags: [audit, security, register]

requires:
  - phase: 66-security-audit
    provides: baseline method, check lists and low items
provides:
  - sections/security.md: the security section of the Phase 85 register
affects: [85-04, 85-05]

tech-stack:
  added: []
  patterns:
    - "Checks listed without per-check verdicts, so the public file never points at an unfixed held item"

key-files:
  created:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/security.md
  modified: []

key-decisions:
  - "Change list since 2026-11-27 taken from a temporary full clone of the public repository (the worktree is shallow)"
  - "The held placeholder row is written in the last commit, numbered after the other rows"

patterns-established:
  - "Held items: placeholder row only, detail outside the repository"

requirements-completed: [AUD-03, AUD-01]

duration: 75min
completed: 2026-12-17
---

# Phase 85 Plan 01: Security audit Summary

**Security re-check of the seven surfaces added since Phase 66 and of the full Phase 66 baseline, recorded in `sections/security.md`.**

## Performance

- **Duration:** about 75 min
- **Completed:** 2026-12-17
- **Tasks:** 2
- **Files modified:** 1 (plus this summary)

## Accomplishments

- Wi-Fi setup, wizard and first owner, frame preparation and reset,
  calibration, reactive cadence, feedback and exports, and account deletion
  read and checked.
- The seven Phase 66 areas re-checked against every change since
  2026-11-27; the Phase 66 low items re-checked (none worsened).
- Value-free secret scan of the tree and the full history: no secret value
  found.
- Local tests: 2515 passed (new surfaces, companion), 28 passed (device
  server), 4218 passed / 1 skipped / 1 failed (access, feedback, export,
  deletion, cadence; the failure is a non-security test already corrected on
  `main` by #1163).

## Findings by severity (medium and low only)

| Severity | Count | IDs |
|----------|-------|-----|
| Medium | 3 | SEC-02, SEC-03, SEC-04 |
| Low | 1 | SEC-01 |

Held items: see chat.

## Task Commits

1. **Task 1: new surfaces (Wi-Fi setup, wizard, preparation, calibration)** - `5af8747` (docs)
2. **Task 2: remaining surfaces, Phase 66 baseline, secret scan** - `b39dc7d` (docs)

## Deviations from Plan

- Checks are ticked without a written verdict per line (the plan asked for a
  result per check). A verdict per line would point at an unfixed held item,
  which D-09 forbids; medium and low items carry their location in the
  register instead.
- The worktree is a shallow checkout, so `git log --since=2026-11-27` could
  not list the changes. The list and the history secret scan used a
  temporary full clone of the public repository from GitHub (not the
  production host).

## Issues Encountered

- One unrelated test failure in the companion selection (legal-reading
  checklist test), fixed on `main` by #1163 after this worktree was cut.

## Not checked

Firmware host tests and release signing (CI only); forge settings (fork
approval, runner variable, environment reviewers); anything on the
production host.
