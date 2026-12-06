---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 12
subsystem: docs-and-type-gate
tags: [ota, update-policy, runbook, architecture, mypy, docs-test]
requires: ["73-11"]
provides:
  - "pyproject.toml: versions.py, offer_policy.py, frame_update.py, update_settings.py and companion/firmware_frames.py in the mypy files list and the strict per-flag override"
  - "ARCHITECTURE.md: module list, the two companion surfaces, the two offer sources, the brakes, and where the registry policy object and the two device_config.json keys live"
  - "deploy/README.md: Recommended release, pause and breaker (order for a release, brakes, Frames in error, pre-deploy check, rollback consequences, nothing deployed)"
  - "73-ROLLOUT.md: the owner's runbook (gate, caveats, migration notes, ship-day and rollback steps, verification checklist)"
  - "deploy/tests/test_docs.py: eight tests pinning the runbook, the rollout checklist and the architecture wording"
affects: [73-13]
key-files:
  created:
    - .planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-ROLLOUT.md
  modified:
    - pyproject.toml
    - companion/firmware_frames.py
    - ARCHITECTURE.md
    - deploy/README.md
    - deploy/tests/test_docs.py
key-decisions:
  - "No behaviour change: the only code edit is type annotations in companion/firmware_frames.py, and one private argument (registry) that always equalled loaded.registry was dropped from _attempts_version so the None case is narrowed in one place"
  - "The runbook is written for the shipped design, not the plan text: no Software page, no postponement or Later, the owner page is Frame settings, and the owner can Install, switch Install automatically and cancel an accepted update"
  - "The operator README cannot name the Phase 47.1 gate (the comment-history gate scans Markdown for phase words), so it says 'the baseline-measurement gate'; 73-ROLLOUT.md, which is a planning artefact, names Phase 47.1 and 47.1-09"
  - "There is no typed owner summary on the promote form (the shipped promote form shows the release's first note read-only), so the runbook does not tell the operator to type English and French summaries"
requirements-completed: [UPD-01, UPD-03, UPD-05, UPD-06]
completed: 2026-12-06
status: complete
plan_head_before: 25e6e603d1337fc2716b58b9cd953f572119ccaf
plan_head_after: 0f6d7601f2df9651c66e10f04847a14e467ea695
actuals:
  tokens: 21000
  tasks: 3
  commits: 3
---
# Phase 73 Plan 12: Rollout runbook, architecture notes and mypy coverage Summary

The update policy now has its operator runbook, its owner rollout checklist and its architecture description, its decision core is under the strict type gate, and a docs test pins the parts an operator must not lose (nothing is deployed, what a rollback drops, the breaker and the brakes).

## What was built
- **Type gate.** `server/firmware/versions.py`, `offer_policy.py`, `frame_update.py`, `server/update_settings.py` and `companion/firmware_frames.py` are in `[tool.mypy] files` and in the strict override list. The first four already passed; `firmware_frames.py` had no annotations, so its functions are now typed (`Any` only for the request context and the device tuple, which come from untyped companion modules). `mypy` reports no issues in 90 files. No `ignore` was added.
- **ARCHITECTURE.md.** The module list names the new server modules and the two companion surfaces (the administrator's Versions page and the owner's per-frame Frame settings page, Home untouched). The OTA paragraph now states the two offer sources (the administrator's schedule keeps ignoring quiet hours and the battery gate; the recommended release waits for a wake outside quiet hours with a reading of at least 3700 mV on that request), the per-frame mode and accept and cancel actions, that there is no postponement, what critical lifts and what it never lifts, pause, per-frame attempts, the breaker, and that one frame does not affect another. The blanket sentence "An offer is not subject to quiet hours or display-off." is gone. The stores table records the registry's `policy` object (writers, bounds, private keys, dropped by a previous release) and the two update keys of `device_config.json`.
- **deploy/README.md.** A subsection "Recommended release, pause and breaker" under the firmware section, and a pointer from "Rolling back". It says nothing is deployed by the change and that a production deploy waits for the baseline-measurement gate or the owner's explicit release; gives the order for a release; documents promote, cancel promotion, pause, resume, critical (never reaches quiet hours or a low-battery frame), the 3 attempts, Retry, the breaker (two frames, 72 hours, resume clears evidence) and how to read Frames in error; the pre-deploy check for an administrator's install in progress (3 fresh attempts after the upgrade); and the rollback consequences.
- **73-ROLLOUT.md.** Ten sections: nothing deployed and when a deploy would be next; what the phase adds; five caveats; migration notes; operator steps for ship day; pause, breaker and critical; rollback; Frames in error and Retry; a verification checklist for a local or staging instance; the decisions left to the owner.
- **deploy/tests/test_docs.py.** Eight tests: runbook names every brake, rollback and gate coverage and the pointer from "Rolling back", no postponement words, placeholder-only hosts and no MAC, the no-deploy statement, the rollout file's sections, its gate and caveats, and the ARCHITECTURE wording. Needles are compared after whitespace normalisation so wrapping cannot break them.

## Task commits
| Task | Commit | Subject |
|------|--------|---------|
| 1 | 78fa0892 | chore(update-policy): put the update policy modules under the strict type gate |
| 2 | 5814c29e | docs(update-policy): describe the release policy, its state and its offer rules |
| 3 | 0f6d7601 | docs(update-policy): operator runbook, owner rollout checklist and their docs tests |

## Verification
- `deploy/tests/test_docs.py`: 34 passed. Mutation check, reverted: replacing "Nothing in this change deploys anything" and "3 fresh attempts" in the README fails two of the new tests.
- `mypy` (90 files), `ruff check .`, `check_function_size.py` (3521 functions, none over 80), `check_comment_history.py check`, `check_spdx_headers.py check`: all clean.
- `server/firmware`, `stub-server` policy and OTA tests (including `test_measured_fields_freeze.py`), `companion/test_firmware_frames.py`, `test_versions_per_frame.py`, `test_frame_settings_page.py`, `test_update_settings_routes.py`, the release-policy route and card tests: 876 passed.
- `deploy/tests`: 67 failures, all in `test_activate.py` (63), `test_backup.py`, `test_install_backup_key.py`, `test_mac_pull.py`: the known local-only environmental set; none is in `test_docs.py`.
- The full `run-all-tests.sh` with the 96 coverage floor was not run locally; the plan changes no executable behaviour beyond annotations.

## Deviations from Plan
**1. [Owner decisions supersede the plan text]** The plan's wording about a Software page, postponement and a typed English and French owner summary was not followed. The runbook describes Frame settings, Install, Install automatically and Cancel, no Later, and the read-only release note shown when promoting.
**2. [Rule 1 - Type] `companion/firmware_frames.py` annotations.** Needed to put the module under the strict override. The `registry` argument of the private `_attempts_version` was removed because every caller passed `loaded.registry`; behaviour is unchanged and the 138 tests of the module and its callers pass.
**3. [Judgement] `companion.firmware_frames` added to the gate.** The plan listed four modules; the instruction for this run added `firmware_frames.py` as the fifth.
**4. [Judgement] "Phase 47.1" in the operator README.** The comment-history scan applies the "Phase N" pattern to Markdown, so the README says "baseline-measurement gate"; the planning-side rollout file names the phase and the 47.1-09 window.

## Notes for the next plan
- 73-13 should record in the verification file that this phase deployed nothing and point at `73-ROLLOUT.md`.
- Shared files touched with Phase 74 owners: `pyproject.toml` (added entries next to `server/firmware/image.py`, nothing reordered), `ARCHITECTURE.md`, `deploy/README.md` (added text and one sentence in "Rolling back"). `origin/main` had no newer commits when the branch was cut.

## Known Stubs
None.

## Threat Flags
None. Documentation only; T-73-44 (hosts and addresses) is covered by the placeholder and MAC checks in the docs tests and the exposure scan found nothing in the new text; T-73-45 (trusting a lost pause after a rollback) is covered by the runbook steps and the existing compat tests.

## Self-Check: PASSED
`73-ROLLOUT.md` exists; commits 78fa0892, 5814c29e and 0f6d7601 are ancestors of HEAD.
