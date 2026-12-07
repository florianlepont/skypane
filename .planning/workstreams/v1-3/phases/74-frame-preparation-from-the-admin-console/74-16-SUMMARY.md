---
phase: 74-frame-preparation-from-the-admin-console
plan: 16
subsystem: planning-verification
tags: [verification, guard-parity, roadmap, human-needed]
requires: [74-15, 74-17]
provides:
  - 74-VERIFICATION.md with status human_needed: five criteria, TOOL-01 to TOOL-08, the eleven guard rows with verified test names, decisions, gates, CI, not-changed diff, what a deploy would change, open points
  - the roadmap names stub-server/test_measured_fields_freeze.py wherever it named the old file
affects: [74-14]
key-files:
  created:
    - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-VERIFICATION.md
  modified:
    - .planning/workstreams/v1-3/ROADMAP.md
requirements: [TOOL-01, TOOL-02, TOOL-03, TOOL-04, TOOL-05, TOOL-06, TOOL-07, TOOL-08]
status: complete
commits: 2
plan_head_before: b5531a848da9a77073a1077fe00ea26a361fe413
plan_head_after: 5afa3a0c64f085b51d39fb98cec3f417787997ab
actuals:
  tokens: 12000   # chars/4 over the two documents' added lines
  tasks: 2        # of 3; Task 3 deliberately not run
  commits: 2      # measured before this SUMMARY; the SUMMARY commit follows
---

# Phase 74 Plan 16: Verification record Summary

The phase is recorded as `human_needed`, not complete: the code is merged and green, but success criterion 5 needs the hardware session of plan 74-14, which has not been run (the owner has to be present at the bench).

## Commits (branch phase-74-16-verification, not pushed)

| Task | Commit | What |
|------|--------|------|
| 2 | a3ab3a5a | seven roadmap lines name `stub-server/test_measured_fields_freeze.py` instead of the old `test_phase47_freeze.py` (`grep -c test_phase47_freeze` now 0) |
| 1 | 5afa3a0c | `74-VERIFICATION.md` |

## Task 3 deliberately not run

Task 3 (`phase.complete`, `requirements.mark-complete`, STATE and REQUIREMENTS edits) has the precondition "the verification says `passed`, or the owner accepted the limits in writing". Neither holds: 74-14 was not run, so criterion 5 is "not yet" and the status is `human_needed`. The roadmap checkbox, the plan list ("16 plans (9 waves)", missing 74-17), `REQUIREMENTS.md` (TOOL-01 to TOOL-08 pending) and `STATE.md` are untouched. There is no `74-14-SUMMARY.md`; `scripts/frame_prep_bench.py` does not exist; `hardware/BRINGUP-LOG.md` has no preparation session.

## Result table (from 74-VERIFICATION.md)

| Item | Result |
|---|---|
| Criterion 1 | Met with a limit (simulated chip only; no first contact on hardware) |
| Criterion 2 | Met |
| Criterion 3 | Met in the owner-validated form |
| Criterion 4 | Met in the owner-validated form; label never printed |
| Criterion 5 | **Not met yet** (hardware session absent) |
| TOOL-01, TOOL-04, TOOL-05, TOOL-08 | Met with a limit |
| TOOL-02, TOOL-07 | Met |
| TOOL-03, TOOL-06 | Met in the form the owner validated (wording left to the owner) |
| Guard rows | 2, 4, 5, 6, 8, 10, 11 met (2 with the simulated-chip limit); row 1 accepted difference and its real-board proof not yet; row 3 met for Reset, accepted difference for a new frame; row 7 API base met, network validation accepted difference; row 9 accepted difference (modulus, not full signature) |

Plan names that did not exist were re-mapped: `duplicate_needs_replace` (to `test_a_pending_or_registered_mac_needs_the_replace_mode`, `test_a_retired_mac_is_refused_even_with_replace`) and `validation (74-04)` (to `test_bad_boot_files_are_refused`, `test_tampered_table_is_refused_and_nothing_is_stored`, `test_import_bench_refuses_another_signing_key_unless_explicitly_allowed`).

## Gates (run on b5531a84, macOS)

- `ruff check .`: passed. `mypy`: no issues, 91 source files. Function size: 4892 functions, none over 80. `check_comment_history.py check` and `check_spdx_headers.py check`: exit 0 (again after the two commits).
- Freeze tests `test_measured_fields_freeze.py` and `test_pairing_freeze.py`: 23 passed, before and at the closing commit `5afa3a0c`.
- Exposure scan, rows other than `email-non-noreply`: **39** (the plan said 37; 74-15 reported 39 before and after).
- `./scripts/run-all-tests.sh` with `SKYPANE_COVERAGE=off`: 205 failed, 21442 passed, 8 skipped, 24 min. 94 picture goldens and mask headers (no libraqm), 67 deploy shell tests, 5 Linux-only `/proc` tests, 39 in `companion/browser/`; re-running those 13 browser files: 26 still fail (24 font-stack type-scale cases in `test_browser_foundations.py`, 2 in `test_browser_ux_04.py`), 13 passed (load). None is a frame-preparation file. CI on `main` is the authority; its latest run (`b5531a84`) is green. Three earlier `main` pushes had one failing timing test each (`test_diag_retention`, `test_provider_rate`), other phases. An earlier attempt of the full run was discarded because I killed leftover test servers while it ran; the numbers above are from the clean second run.
- Docker-backed `check_nvs_golden.sh` and `check_prepare_validation_parity.sh`: **skipped** (Docker daemon not running). CI jobs "NVS vectors equal the real generator's output" and "Address rule equals the real provision.sh" passed (Frame preparation tools, run 47833794980 on main), and `gh pr checks` is all-pass for the 17 Phase 74 pull requests (#756 to #820).

## Not changed (explicit ranges)

- Per Phase 74 commit (the 20 commits `f775b9c8`..`ba8c20fe`): `git diff --name-only <c>^ <c> -- firmware stub-server server/poll_cycle.py` is empty except three new CI shell scripts under `firmware/tests/`; nothing in `firmware/main/`, `stub-server/` or `server/poll_cycle.py`.
- Range `fbea3968..HEAD` (parent of the first Phase 74 commit): `firmware/main` 13 files, +635 -64 (Phase 47.2 commits `9ff267dd`, `e03fbf04`, `bc2d0c0b`); `stub-server` 6 files, +731 -66 (47.2 and Phase 73 commits); `server/poll_cycle.py` 1 file, +59 -19 (`b5531a84`). None belongs to Phase 74.

## Deviations from Plan

**1. [Owner direction] Task 3 not run; status `human_needed`.** See above.

**2. [Stale plan text] Reset detaches the owner.** The plan listed "should Reset detach the owner's account" as an open point; the merged code (`server/fleet_ops.py` `_detach_registered`, `companion/console/reset.py`, 74-17-SUMMARY) detaches the frame and its co-managers by owner decision. Recorded as resolved. The old data directory staying on disk is recorded as a limit.

**3. [Stale plan text] Pack note, Prepare page, Fleet button, docs plan.** The pack note was removed (#810, the type's capacity stays), Prepare is one step at a time and Fleet shows "Prepare a frame" as the primary button for an administrator and no "Add a frame" (#803), and docs plan 74-15 is merged (#820). The record states the merged state.

**4. [Stale plan text] Counts.** The roadmap had seven (not eight) lines with the old test name; the exposure-scan baseline is 39 (not 37).

**5. [Interpretation] Phase 47.1.** The record notes that the owner closed Phase 47.1 on 2026-12-06 (`.planning/STATE.md`) while a blocker line in the v1.3 STATE.md still says deploys wait; it leaves that line alone and leaves the deploy decision to the owner. Nothing was deployed.

## Known Stubs

None.

## Threat Flags

None. Docs only; no hostname, address of a frame, secret or key is written in the record (checked by grep for MAC-like strings, `.ovh`, `.net`, key blocks).

## Self-Check: PASSED

`74-VERIFICATION.md` exists; commits a3ab3a5a and 5afa3a0c are ancestors of HEAD; every test name in the guard table was grepped in the test sources.
