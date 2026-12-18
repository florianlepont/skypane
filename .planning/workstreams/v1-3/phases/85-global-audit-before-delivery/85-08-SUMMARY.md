---
phase: 85-global-audit-before-delivery
plan: 08
subsystem: code
tags: [audit, tidiness, dead-code, ci-gates, ruff, mypy]

requires:
  - phase: 85-global-audit-before-delivery
    provides: "sections/code.md gate baseline and CODE- rows (85-03), owner triage (85-04)"
provides:
  - "CODE-02..09, CODE-11..17 fixed in #1171 with the gates tightened"
  - "CODE-10 fixed in #1172: the behaviour-over-source guard covers every test root"
  - "85-AUDIT.md recompiled with its closing note"
affects: [v1.3 milestone close]

tech-stack:
  added: []
  patterns:
    - "Production files outside the companion bounded at 1500 lines with named exceptions (test-support/test_production_file_ceiling.py)"

key-files:
  created:
    - test-support/test_production_file_ceiling.py
  modified:
    - pyproject.toml
    - scripts/check_comment_history.py
    - deploy/backup/skypane_backup.py
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/code.md
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/85-AUDIT.md

key-decisions:
  - "Coverage floor stays 96: measured 96.35 %, whole-number part 96"
  - "E402 stays ignored and declared external; the 517 deliberate `# noqa: E402` stay; RUF100 gated"
  - "Function-size gate stays at 80: the largest function is 80 lines"
  - "CODE-10's guard extended to every test root now (owner choice, 2026-12-18)"

patterns-established: []

requirements-completed: [AUD-04, AUD-01]

duration: about a day
completed: 2026-12-18
---

# Phase 85 Plan 08: Tidiness, gates and closing note Summary

**All 16 remaining code rows fixed (#1171, #1172), ruff and mypy gates tightened to the measured state, and the register closed with 60 fixed, 1 kept, 1 to v1.4 and 11 to v1.5.**

Status: complete; the run id of the final deploy of #1171 and #1172 is
filled in at closure (`Final deploy: run PENDING` in sections/code.md and in
the closing note of 85-AUDIT.md).

## Performance

- **Completed:** 2026-12-18
- **Tasks:** 4 (tidiness, gates, final deploy, closing note)

## Accomplishments

- #1171 (`8a6b609`), "Tidy the code and tighten the CI gates": dead
  functions and CSS removed, duplicated helpers merged, history-narrating
  comments reworded and the comment-history guard widened, source-free test
  names, seeded-state skips replaced, backup list completed (CODE-16), file
  ceiling outside the companion (CODE-15), `ruff` B017/B018/B023 sites fixed.
- #1172 (`0124e7b`), "Tests: the behaviour-over-source guard covers every
  test root" (CODE-10).
- CODE-01 had already been fixed by #1163 (main CI green on `7506efb`).
- No `doc handover:` text was pending.

## Gates

| Gate | Before | After |
|------|--------|-------|
| coverage `fail_under` | 96 (96.37 %) | 96 (measured 96.35 %) |
| mypy `files` | 106 modules | 352 modules |
| ruff rules | E4, E7, E9, F | + B017, B018, B023, RUF100 (E402 external) |
| unused `noqa` | 531 reported, not gated | 0, gated |
| function size | max 80, largest 80 | unchanged |
| file size outside the companion | no gate | 1500 lines, four named exceptions |

## Final deploy

Deploy run: PENDING (the run that contains #1171 and #1172; recorded by the
main session at closure).

## Deviations from Plan

- Coverage and function-size gates could not be raised: the measured values
  are at the current floors.
- The closing note was written before the final deploy run id was known; the
  id is a placeholder filled in at closure.
