---
phase: 85-global-audit-before-delivery
plan: 03
subsystem: audit
tags: [audit, code-quality, docs, firmware, ci-gates]

requires: []
provides:
  - "sections/code.md: measured gate baseline and CODE-01..CODE-17"
  - "sections/docs.md: DOC-01..DOC-15 with the documents-read list"
  - "sections/firmware.md: all 62 firmware/main/*.c modules read, FW-01..FW-08"
affects: [85-04 triage and compile, 85-07 docs and firmware fixes, 85-08 tidiness and gate tightening]

tech-stack:
  added: []
  patterns: []

key-files:
  created:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/code.md
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/docs.md
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/firmware.md
  modified: []

key-decisions:
  - "Coverage of record is the latest green push run on main (CI run 50150946195, 96.37 %): a local full run on the 4-core audit host reached 23 % in about 100 minutes and was stopped."
  - "No high or critical security weakness was found in code, documents or firmware, so no held-file entry was written."

patterns-established: []

requirements-completed: [AUD-01, AUD-04]

duration: about 3h
completed: 2026-12-17
---

# Phase 85 Plan 03: Code, docs and firmware audit Summary

**Gate baseline measured (coverage 96.37 % on CI, 243 mypy candidates, 531 unused noqa, all gates green except one red push run on main) and 40 register rows across code, docs and firmware, none held.**

## Performance

- **Duration:** about 3h
- **Completed:** 2026-12-17
- **Tasks:** 3 of 3
- **Files created:** 3 section files and this summary

## Accomplishments

- Gate baseline for 85-08: coverage 96.37 % (42,781 statements, 1,554
  missed, CI run 50150946195) and the 15 least covered modules; function
  size green, two functions at exactly 80 lines; mypy green on 106 files,
  243 more modules pass alone; ruff green, 531 unused `noqa` (517 inert
  `E402`); comment-history and SPDX guards green.
- 17 code rows: the red push run on main at the audit base (CODE-01, high,
  fix commit already on main with CI pending), mypy and ruff configuration
  slips, dead functions and CSS, duplicated helpers, source-text tests
  outside the companion guard, history-narrating comments, and a backup
  include list that misses six newer per-frame files (CODE-16).
- 15 docs rows: README status, deploy and Wi-Fi claims, schema 5 vs 8 in
  ARCHITECTURE and the deploy runbook, backup claims, no wizard and gift
  frame documentation, stale names.
- All 62 firmware modules listed with their depth of reading and host
  test; 8 rows (2 medium, 6 low), all `v1.5: D-08`.

## Findings by severity

| Section | critical | high | medium | low | held |
|---|---|---|---|---|---|
| code | 0 | 1 | 2 | 14 | 0 |
| docs | 0 | 0 | 7 | 8 | 0 |
| firmware | 0 | 0 | 2 | 6 | 0 |

## Task Commits

1. **Task 1: code quality and gate baseline** - `1cb3922`
2. **Task 2: architecture and documents** - `2daad59`
3. **Task 3: firmware code reading** - `936d908`

## Deviations from Plan

- Coverage taken from CI rather than a local run: the local full suite was
  too slow on the audit host (23 % after about 100 minutes) and was
  stopped. The protocol allows CI as the source of truth.
- Firmware modules were read at two depths (full for the network, OTA,
  portal, parser, power and entry modules; a targeted scan for the small
  pure or glue modules); the depth is stated per module.

## Issues Encountered

- `ci.yml` on main was red at the audit base commit `fae0386` (CODE-01).

## Next Phase Readiness

- 85-04 can compile the three sections; there is no `SEC id: pending`
  entry from this plan.

## Self-Check: PASSED

- The three section files exist with the register header; no `held` row;
  every `firmware/main/*.c` name appears in firmware.md; every medium or
  low FW row is `v1.5: D-08`; `scripts/check_comment_history.py check`
  exits 0; only the phase directory changed.
