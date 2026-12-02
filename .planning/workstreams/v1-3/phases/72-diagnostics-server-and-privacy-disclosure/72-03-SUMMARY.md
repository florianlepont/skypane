---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 03
subsystem: server
tags: [diagnostics, retention, history-db, nightly-maintenance, sqlite]
requires:
  - phase: 72-01
    provides: DIAG_COLUMNS, DIAG_RETENTION_DAYS, history.db step 3 (device_events, nine DIAG columns)
  - phase: 71
    provides: server/history_maintenance.py nightly roll-up job
provides:
  - history_maintenance.prune_diagnostics_file and DiagPruneStats
  - history_maintenance.dry_run_diagnostics
  - a "diagnostics" report line per file in run(), after the roll-up line, for every file including a gated live file
affects: [72-04, 72-05, 72-07]
status: complete
actuals:
  tokens: 7900     # chars/4 over the realized diff (31607 chars, git diff b3a15f76..6d161e90)
  tasks: 2
  commits: 2
plan_head_before: b3a15f76fd3b32369ccb4164aac950e32ef49ebe
plan_head_after: 6d161e90cc5b133c7bb3e69f4487578797763d14
tech-stack:
  added: []
  patterns:
    - second per-file step after the roll-up, own report line, own failure line, counted once per file
    - batched UPDATE ... WHERE id IN (SELECT ... LIMIT n) inside short BEGIN IMMEDIATE transactions with the shared batch pause
key-files:
  created:
    - server/test_diag_retention.py
  modified:
    - server/history_maintenance.py
    - server/test_history_maintenance.py
key-decisions:
  - "The prune only NULLs the nine DIAG columns and deletes device_events; a device_health row is never deleted"
  - "A ts that is not an ISO date (GLOB guard) is never pruned, in device_health and in device_events alike"
  - "A diagnostics failure counts the file as failed once: a done or skipped file is moved to failed, a file whose roll-up already failed is not counted twice"
requirements-completed: [DIAG-01]
---

# Phase 72 Plan 03: Diagnostics retention in the nightly job Summary

The nightly maintenance job now deletes diagnostic data 90 days after it was stored: after each file's battery roll-up it NULLs the DIAG columns of older `device_health` rows and deletes older `device_events`, without ever deleting a battery reading, and it does so for the live frame's file even while that file's battery roll-up is still gated.

## What was built

- **Task 1, f0b5d689.** `prune_diagnostics_file(state_dir, now, batch_rows, deadline) -> DiagPruneStats(rows_cleared, events_deleted)` in `server/history_maintenance.py`. The cut-off is `history_db.utc_text(now - DIAG_RETENTION_DAYS days)`; the loop is one `BEGIN IMMEDIATE` / `UPDATE device_health SET <DIAG columns> = NULL WHERE id IN (SELECT ... LIMIT :n)` / `COMMIT` per batch with `_BATCH_PAUSE_S` between batches, ending on a short batch or a passed `deadline` (no batch starts after it); then the same for `DELETE FROM device_events`. Column names come only from `diag_report.DIAG_COLUMNS`, all values are bound, an exception rolls back and re-raises. The file is opened with `history_db.connect`, so a file from an earlier release is migrated and reports zero. Module docstring gained the paragraph on the diagnostics step and its invariant.
- **Task 2, 6d161e90.** `dry_run_diagnostics(label, state_dir, now)` (read-only, missing column or table counts as zero), `_diagnostics_entry(...)` called from `run()` right after every `_run_entry(...)`, `_run_entry` now returns how the file was counted, and the CLI description mentions the diagnostics clean-up. Output: `<label> diagnostics cleared_rows=<n> events_deleted=<m>` live, `<label> diagnostics would_clear_rows=<n> would_delete_events=<m>` in a dry run, `<label> diagnostics failed: <ErrorClass>` on failure.

Neither the Phase 71 unit, timer, `deploy/activate.sh` nor `stub-server/byos_server.py` was touched (`git diff --quiet HEAD -- ...` exits 0). Every existing output line is byte-identical: a test runs the same seeded root with the diagnostics step disabled and compares all other lines.

## Verification (real outputs)

- `pytest server/test_diag_retention.py server/test_history_maintenance.py server/test_history_maintenance_scale.py deploy/tests/test_units.py`: 96 passed, 5 skipped (`systemd-analyze not on PATH`, the one acceptable skip reason).
- `pytest server/test_diag_retention.py server/test_history_maintenance.py server/test_history_maintenance_scale.py server/test_diag_report.py server/test_diag_firmware_agreement.py server/test_sqlite_migrations.py stub-server/test_measured_fields_freeze.py stub-server/test_diag_header.py deploy/tests/test_units.py deploy/tests/test_backup.py -n auto`: 327 passed, 5 skipped, 1 failed (`deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived`, the case-insensitive filesystem `FileExistsError` already recorded for the base; the freeze test passes).
- Other users of the module (`server/test_history_archive.py`, `deploy/tests/test_docs.py`, `test_deploy.py`, `test_activate.py`): 63 failures, all macOS-only (BSD tools in `test_activate.py`, git-dependent deploy tests). The same four files on an extracted copy of the base commit b3a15f76 fail with the same 63 ids plus 7 more `test_deploy.py` ids that only fail because the extracted copy is not a git repository; the head set is a subset of the base set.
- `ruff check .`: All checks passed. `mypy` (project module list): Success, no issues in 74 source files. Strict flags on `server/history_maintenance.py`: Success, no issues in 1 source file.
- `scripts/check_function_size.py check --max 80` over `server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4092 functions scanned, none over 80. `scripts/check_comment_history.py check`: exit 0. `scripts/check_spdx_headers.py check`: exit 0.
- Not run: the whole `./scripts/run-all-tests.sh` (coverage gate) on this macOS host; the change is confined to one module whose every importer's suite was run above.

Mutation checks done by hand and reverted:

- the `UPDATE` turned into a `DELETE` of the row: 6 tests fail (cut-off, battery-safe, batch-size);
- the diagnostics call skipped for a gated live file: `test_the_prune_runs_on_the_live_file_while_its_battery_gate_is_closed` fails;
- the diagnostics call moved before the roll-up: 5 tests fail (line order, interplay, counts, dry run, failure).

## Deviations from Plan

**1. [Rule 1 - test adaptation] `test_dry_run_reports_each_file_and_changes_none` edited.** The test keyed its lines by the first token (the label), so the new second line per file overwrote the roll-up line in its dict. It now ignores lines containing ` diagnostics `; no expected roll-up text changed. This is the one existing test touched (the plan allowed extending tests that read whole output).

**2. [Design detail] Failure counting.** The plan says a failing diagnostics step is "counted as failed". To keep `done files=N failed=M skipped=K` summing to the number of files and to keep a corrupt file at `failed=1` (the existing `test_one_failing_file_does_not_stop_the_others` expects it), a file that already failed its roll-up is not counted twice and a file counted as done or skipped is moved to failed when only its diagnostics step fails. The corrupt file prints both `... failed: DatabaseError` and `... diagnostics failed: DatabaseError`.

**3. [Extra tests]** Beyond the plan's list: exact cut-off boundary (90 days plus 1 s cleared, exactly 90 days kept), a row without DIAG values is not counted, a deadline that stops between batches then a second run finishing, rollback on a failing batch, an unmigrated file in a dry run, and a real concurrent-writer thread (20000 rows, writer wait under 1 s, no row lost, DIAG values kept).

**4. [Process] Branch-namespace guard not applied.** As in the previous plan, the orchestrator dispatched this run onto the named branch `phase-72-03-diag-retention`, not an `agent-*` branch. The protected-branch and detached-HEAD checks held. `state.*`, `roadmap` and `requirements` commands were not run, as instructed.

## Auth gates

None.

## Notes for later plans

- **Dry-run semantics:** `would_clear_rows` counts the rows present in the file now. On a real run the roll-up of the same night may delete some of them first (the interplay test shows `cleared_rows=0` in that case), so the dry-run figure is an upper bound for the non-live files.
- **Event timestamps:** the prune compares the stored `ts` text; rows whose `ts` does not start with an ISO date are never pruned, so a readers' horizon (72-04, 72-05) remains the only guard for those.
- **Timer:** nothing is deleted until the owner enables the nightly timer; that is the rollout note for 72-07.
- **`server/test_history_diag.py`** named in the plan's verification section does not exist (72-01 put its tests in `server/test_diag_report.py` and `stub-server/test_diag_header.py`); those were run instead.

## Known Stubs

None.

## Threat Flags

None. No new network surface, auth path or schema; T-72-12 to T-72-15 are mitigated as the plan lists (battery safety test plus mutation, one short transaction per batch with the pause and a concurrent-writer test, names only from `DIAG_COLUMNS`).

## Self-Check: PASSED

- FOUND: server/test_diag_retention.py, server/history_maintenance.py (`prune_diagnostics_file`, `dry_run_diagnostics`, `_diagnostics_entry`)
- FOUND commits: f0b5d689, 6d161e90 (ancestors of HEAD)
