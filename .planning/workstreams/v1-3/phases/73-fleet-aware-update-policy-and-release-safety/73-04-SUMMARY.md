---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 04
subsystem: firmware-registry
tags: [ota, update-policy, registry, pause, critical, expand-only]
requires: ["73-01"]
provides:
  - "server/firmware/registry.py: bounded policy normaliser (paused, devices, last_result, breaker) and the locked setters clear_recommended, pause_release, resume_release, set_critical, reset_attempts"
  - "set_recommended refuses a paused release; schedule_release gives every frame fresh attempts on the scheduled release"
  - "test-support/skypane_legacy_registry.py: PREVIOUS_RELEASE_KEYS and previous_release_rewrite"
affects: [73-05, 73-07, 73-08, 73-09, 73-12]
tech-stack:
  added: []
  patterns:
    - "one small normaliser per policy map with shared _capped_versions and _capped_rows bounds"
    - "previous-release emulation: the old key set written out and applied to a policy-bearing document"
key-files:
  created:
    - server/firmware/test_registry_policy.py
    - server/firmware/test_policy_compat.py
  modified:
    - server/firmware/registry.py
    - test-support/skypane_legacy_registry.py
key-decisions:
  - "A malformed pause row is dropped like every other wrong-typed row (the plan's rule), so the normaliser is uniform; the only writers of a pause are the setters, which store well-formed rows"
  - "pause_release raises ValueError for an actor or reason outside the two vocabularies (a programming error, never reachable from a file)"
  - "reset_attempts keeps a row that records an install time (attempts set to 0, last token and time kept) and removes any other row, dropping a version left with no rows"
  - "resume_release of an unpaused version returns not_paused and writes nothing, even when stray breaker evidence exists for it"
requirements-completed: [UPD-03, UPD-04, UPD-05, UPD-06]
duration: ~40min
completed: 2026-12-03
status: complete
plan_head_before: ebe57e30bce02c35055595fc7ca95b50171fc409
plan_head_after: df7b2767ce4d538448148d15f6f75e3bf99c657f
actuals:
  tokens: 21000
  tasks: 2
  commits: 2
---

# Phase 73 Plan 04: Registry policy storage and brake setters Summary

Each per-type registry document now carries a complete, bounded policy object, and every administrator brake has one locked setter with tested return values; a policy-bearing document is proven readable by the previous release, and a rewrite by the previous release leaves every frame without an automatic offer.

## What was built

- `server/firmware/registry.py`: `_normalise_policy` now parses all five maps. Version keys must match `VERSION_RE` within `VERSION_MAX_LEN`; at most 64 versions per map are kept (newest by parsed version, ties broken by key); at most 512 frame rows per version and in `last_result` (first ids in sorted order); device ids are 1 to 64 characters; wrong-typed rows, out-of-range attempts, unknown actors, reasons, kinds and tokens are dropped; a version left with no rows is omitted, so a policy equal to the default is still never written.
- Setters (all `_checked_type` first, under `registry_lock`, `_load_registry_for_write`, `_save_registry` only on change): `clear_recommended` (`cleared` / `none`), `pause_release` (`paused` / `already_paused` / `unknown`, ignores acknowledgement), `resume_release` (`resumed` / `not_paused`; always clears `breaker[version]`, and `devices[version]` when the breaker paused it), `set_critical` (`critical` / `not_critical` / `not_recommended`), `reset_attempts` (`reset` / `none`).
- `set_recommended` also returns `paused` for a paused version (the 73-01 reset of `critical` on every move already held); `schedule_release` pops `devices[version]` when it schedules.
- `test-support/skypane_legacy_registry.py`: `PREVIOUS_RELEASE_KEYS` and `previous_release_rewrite(path)`.
- Tests: `test_registry_policy.py` (61 tests: bounds, malformed rows, round trip, every setter table, corrupt file for every setter, another type's document) and `test_policy_compat.py` (11 tests).

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 | 5d7907c9 | feat(73-04): bounded policy normaliser and the administrator brake setters |
| 2 | df7b2767 | test(73-04): a policy-bearing registry document is readable by the previous release |

## Verification

- Task 1 command set (`test_registry_policy`, `test_recommended_pointer`, `test_firmware_registry`, `test_firmware_cli`): 332 passed.
- Plan verification set (`server/firmware`, `test_ota_offer`, `test_ota_fleet_regression`, `test_measured_fields_freeze`, `test_update_policy_offer`): 662 passed.
- `./scripts/run-all-tests.sh`: 14604 passed, 4799 skipped, 168 failed, coverage 96.42 (floor 96 reached). The 168 failures are the known baseline (deploy shell tests, golden and screen-mask renders, history maintenance, a few companion fixtures); the count is identical to the base and none is in `server/firmware` or touches this plan.
- ruff over the repository, mypy (85 files), 80-line function gate (server and test-support), comment-history and SPDX checks: clean.
- `git diff main` on `server/firmware/cli.py` and `server/firmware/frame_set.py`: empty. `stub-server/test_measured_fields_freeze.py`, golden hashes and the v1.2 tests untouched.
- Mutation, tried once and reverted: making `_serialisable` keep an empty policy on disk fails `test_a_policy_back_at_its_default_leaves_a_document_the_previous_release_rewrites_unchanged` (and the default-omission test in `test_registry_policy.py`).

## Deviations from Plan

None - plan executed as written. Two judgement notes:

- The plan's task 2 mutation criterion names "the rewrite test"; the test that catches it is the one above (a document whose policy returned to the default must contain only previous-release keys, so the previous release's rewrite is a no-op on it). The tests that rewrite a policy-bearing document cannot fail on that mutation by construction, since the rewrite drops the key either way.
- `test_a_pause_on_the_scheduled_release_is_lost_by_the_rewrite` pins a consequence 73-12's runbook must state: a rollback to the previous release loses the pause of a release that is also the explicit schedule's target, and that schedule is then offered again (exactly what the previous release itself does). Pointer and pauses on non-scheduled releases fail safe (nothing automatic is offered).

## Notes for later plans

- 73-05 writes `devices`, `last_result` and `breaker` through the same normaliser; rows it writes must satisfy the typed contract (attempts at most 12, tokens in `RESULT_TOKENS`) or they are dropped on the next load.
- `resume_release` and `reset_attempts` expect the companion handlers (73-08, 73-09) to write the audit row; the setters store only `by` and `at` for pauses.
- No state files were advanced (STATE.md, ROADMAP.md, REQUIREMENTS.md): earlier plans of this phase leave tracking to 73-13.

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or file-access pattern; mitigations T-73-12 (bounded normaliser tests), T-73-13 (previous-release rewrite tests) and T-73-14 (corrupt file for every setter) are covered by the tests above.

## Self-Check: PASSED

Created files exist (`test_registry_policy.py`, `test_policy_compat.py`, this summary); commits 5d7907c9 and df7b2767 are ancestors of HEAD.
