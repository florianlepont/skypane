---
phase: 67-project-and-code-optimisation
verified: 2026-11-29T00:00:00Z
status: passed
score: 5/5 criteria met; deployed to production on 2026-11-29 with the owner runbook applied
verdict: complete in code, CI and production
re_verification: false
open_points_owner_action:
  - "Open observation, not blocking: the per-frame history database of one frame stays at version 0 after the deploy; the runbook note explains the cases the code proves"
  - "Phase 67.1 (second audit) decides whether the coverage floor (96) rises further at its end"
---

# Phase 67: Project and Code Optimisation - Verification Report

**Phase goal:** The repository reads, builds, tests and ships like an industrial product, free of dead code and drift.
**Verified:** 2026-11-29 against `main` (last code commit a51c2457, SPDX headers; last green main run 46180225838, 17,717 tests, 0 skipped, coverage 96.20 %). Evidence: `67-BASELINE.md`, `67-AFTER.md`, `67-OWNER-DECISIONS.md`, `67-RETIREMENT-GATE.md`, the 25 plan summaries.

## Per-criterion result

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Measured before and after record | MET | `67-AFTER.md` repeats every baseline command: lines, modules, largest functions, mypy files (51 to 57), tests (17,598 to 17,717), wall time (10:24 to 8:33), branches (40 to 1). The largest production files did not shrink; the record says so |
| 2 | No behaviour change; nothing deleted only to pass | MET | Golden hashes and freeze tests pass in CI. 90 test ids vanished, all with code the owner retired (plans 19, 20, 24); the list is in `67-AFTER.md`. `MIN_EXECUTED` was lowered once, by 7, with the owner's decision R4 |
| 3 | Architecture document of the real modules, data flow and deploy path | MET | `ARCHITECTURE.md` rewritten claim by claim (plan 05), state map (plan 02), updated after the retirements (plan 23); referenced from `CLAUDE.md` |
| 4 | Small reviewable changes, each with its own check | MET | One pull request per plan (#641 to #678); none mixes a cleanup with a feature |
| 5 | No CI gate weakened; floors raised where safe | MET | Coverage floor 93 to 96 (plan 16), mypy list and strict list wider, function-size gate on 5 roots, SPDX header gate added, `MAX_SKIPPED` 0. The only lowering is the owner-approved 7 of `MIN_EXECUTED` |

## Requirement
QUAL-01 met.

## Known items of the roadmap
- Flaky picture-lightbox browser test: fixed in plan 04 (and two further waits in #663, #665); no skip.
- Databases and persistent state: one shared migration module (plan 17), fleet-only device identity, legacy files retired with an owner-run quarantine tool, `fleet.db` schema 5, `history.db` schema 2; documented in `ARCHITECTURE.md`.

## Production
Deployed by the owner on 2026-11-29 (workflow run 46242505820, commit 98216516, success) after the read-only checks and a state archive taken before the change. Result: `fleet.db` at schema 5, quarantine of the legacy files applied, services active, a frame receives its image. The archive is the way back to the state before schema 5 as long as the owner keeps it. No commit after that deploy changes code (only documents).

## What is written down, not done
- The per-frame history database that stays at version 0 (see the front matter); not blocking.
- Largest files (`poll_cycle.py`, `byos_server.py`, `fleet_db.py`) are unchanged in size; Phase 67.1 takes a second look.
- Annotation coverage of `companion` (1.0 %) and `stub-server` (0 %) did not move.
- Small leftovers listed in `67-AFTER.md` (`LocationInUse`, a few helpers in `companion/`, the race when a brand new `history.db` is opened).
