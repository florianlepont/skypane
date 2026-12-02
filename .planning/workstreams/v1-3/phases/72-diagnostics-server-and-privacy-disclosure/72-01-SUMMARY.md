---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 01
subsystem: server
tags: [diagnostics, x-diag, sqlite, history-db, strict-parser, byos]
requires:
  - phase: 71
    provides: history.db step 2 (device_health_hourly), HISTORY_SCHEMA_VERSION 2
provides:
  - server/diag_report.py (X-Diag grammar v1, DIAG_MAX_BYTES, DIAG_COLUMNS, parse_diag)
  - history.db step 3 "diagnostics" (nine nullable DIAG columns on device_health, device_events table), HISTORY_SCHEMA_VERSION 3
  - server/history_diag.py (store_diag_columns, record_dropped, dropped_count, latest_diag_row, DIAG_RETENTION_DAYS)
  - record_device_health(diag_header=) and the one-argument change in the device server
  - compiled C formatter agreement test for the grammar
affects: [72-02, 72-03, 72-04, 72-05, 72-06, 72-07, phase-73, phase-75]
status: complete
actuals:
  tokens: 13600    # chars/4 over the realized diff (54349 chars, git diff ec7d235a..cd5b9e14)
  tasks: 3
  commits: 3
plan_head_before: ec7d235ad7966c1a20f959b3ae3f00ede30f0a7f
plan_head_after: cd5b9e14e4fe2a78858df386010a54d0bc26b21b
tech-stack:
  added: []
  patterns:
    - leaf parser with closed allow-list, whole-header drop and a compiled cross-language agreement test (same shape as the X-Wake-Stats pair)
    - diagnostic columns in their own tuple, never in WAKE_COLUMNS
key-files:
  created:
    - server/diag_report.py
    - server/history_diag.py
    - server/test_diag_report.py
    - server/test_diag_firmware_agreement.py
    - stub-server/test_diag_header.py
  modified:
    - server/history_db.py
    - stub-server/byos_server.py
    - server/test_sqlite_migrations.py
key-decisions:
  - "X-Diag grammar v1 is a closed allow-list (nine scalar keys, fw ring of at most 4 step:backoff entries), 256-byte cap, worst case 147 bytes; any violation drops the whole header"
  - "A dropped header is counted in the frame's meta row diag_dropped by one atomic upsert, also when its device_health row is ignored as a duplicate"
  - "X-Diag is parsed inside record_device_health independently of parse_wake_stats; the device server passes only the raw value"
requirements-completed: [DIAG-01]
---

# Phase 72 Plan 01: X-Diag parser, storage and dropped counter Summary

A valid `X-Diag` header on a display request now reaches a strict leaf parser and lands in nullable DIAG columns of that wake's `device_health` row (history.db step 3), next to the unchanged `X-Wake-Stats` columns; any invalid header is dropped whole, counted once, and cannot affect wake statistics, the response or the freeze list.

## What was built

- **Task 1 (tracer), 09dceae7.** `server/diag_report.py` (grammar v1: `v`, nine scalar keys `cs rr rc hi hp wr ch pb pd`, ring `fw`; `DIAG_MAX_BYTES = 256`; strict `parse_diag`, never raises), `server/history_diag.py` (step 3 schema, `store_diag_columns`, `latest_diag_row`, `DIAG_RETENTION_DAYS = 90`), history.db step 3 and `HISTORY_SCHEMA_VERSION = 3`, `record_device_health(diag_header=)`, and the device-server change. End-to-end test through the real device server subprocess.
- **Task 2, 4104bfb7.** `server/test_diag_report.py` (89 tests: allow-list, closed tokens, bounds, structure, size, non-ASCII, quote-bearing values, seeded 2000-string never-raises fuzz, column separation from `WAKE_COLUMNS`, field table pinned against the written contract) and `server/test_diag_firmware_agreement.py` (a C reference formatter compiled with the host `cc`; cap and ring constants, both token vocabularies, the 147-byte clamped worst case, the newest-4 ring limit, out-of-vocabulary tokens never emitted, nothing-to-report header `v=1`).
- **Task 3, cd5b9e14.** `record_dropped` / `dropped_count` (meta key `diag_dropped`, value count as text, `updated_at` the request timestamp, one `INSERT ... ON CONFLICT DO UPDATE` so concurrent writers cannot lose a count); `record_device_health` counts a sent-but-invalid header even when the row is an ignored duplicate, and an absent header is not a drop. Byos-level tests for every drop reason, independence in both directions, quote-bearing header, live frame. `server/test_sqlite_migrations.py` now builds every expected report line from `HISTORY_STEPS` / `HISTORY_SCHEMA_VERSION`, adds `device_events` to the table set, and covers fresh, version-1 and version-2 files for step 3 (`step=3:diagnostics:creates-tables:1,adds-columns:9`).

The diff to `stub-server/byos_server.py` is six lines: one keyword argument (`diag_header=headers.get("X-Diag")`) and a two-line docstring clause in `_record_device_health`. `_handle_display`, `log_telemetry`, the response, the freeze list and the freeze test are untouched.

## Verification (real outputs)

- `pytest stub-server/test_diag_header.py server/test_sqlite_migrations.py server/test_config_history.py server/test_history_maintenance.py server/test_history_archive.py deploy/tests/test_backup.py stub-server/test_measured_fields_freeze.py -n auto`: 282 passed, 1 failed (`deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived`, a case-insensitive filesystem `FileExistsError`; fails identically on the base commit).
- `pytest server/test_diag_report.py server/test_diag_firmware_agreement.py`: 98 passed (after the contract-pin test; 97 before it).
- `stub-server/test_diag_header.py` + `stub-server/test_wake_stats_header.py`: 25 passed; `stub-server/test_measured_fields_freeze.py` passed in every run.
- `./scripts/run-all-tests.sh` on macOS: 166 failed, 13564 passed, 4698 skipped; coverage gate "Required test coverage of 96.0% reached. Total coverage: 96.34%". The 166 failures are macOS-only (golden render fonts, BSD tools in `deploy/tests/test_activate.py`, `test_install_backup_key.py`, `test_mac_pull.py`, theme preview, pairing image, one case-insensitive FS test). The same 11 test files were run on an extracted copy of the base commit `ec7d235a`: the failing test ids are identical (166 against 166, `diff` empty). None are in a file this plan touches.
- `ruff check .`: All checks passed. `mypy` (the project's module list): Success, no issues in 74 source files; strict-flag mypy on `server/diag_report.py` and `server/history_diag.py`: Success.
- `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts`: 3506 functions scanned, none over 80. `scripts/check_comment_history.py check`: exit 0. `scripts/check_spdx_headers.py check`: exit 0.
- Acceptance checks: `diag_header=` present in `byos_server.py`; `HISTORY_SCHEMA_VERSION = 3`; three `sqlite_migrations.Step(` in `history_db.py`; `server/wake_stats.py` and its agreement test unchanged; `len(WAKE_COLUMNS) == 13`; `grep -c 'target=1 pending=0' server/test_sqlite_migrations.py` is 0; `grep -c diag_dropped server/history_diag.py` is 2.
- Mutations done by hand and reverted: step version edited to 4 fails the contiguity test; removing the `record_dropped` call fails 10 byos tests; making X-Diag depend on X-Wake-Stats fails 3; changing the cap, the ring limit, an unknown-key rule, the length-before-parse order and the `ch` bound each fail a test (the `ch` bound only after a contract-pin test was added, see deviations).

## Deviations from Plan

**1. [Rule 2 - missing coverage] Bounds pinned against a written contract.** The first version of the grammar tests derived every bound from the field table, so changing a bound in `server/diag_report.py` (mutation: `ch` 14 to 15) passed. Added `test_field_table_matches_the_written_contract` with the contract written out literally. Commit 4104bfb7.

**2. [Scope, test additions] Extra tests beyond the plan list:** a test that a valid header over a shrunken cap is refused on length alone (no valid header can exceed the real cap), vocabulary equality between the C formatter and `STEP_TOKENS`/`STAGE_TOKENS`, a step-3 "only nullable columns, idempotent re-open changes no byte" test, and a live-frame test.

**3. [Sequencing] Task 1 commit leaves schema tests red.** As the plan assigns the schema-test updates to Task 3, commit 09dceae7 has 13 failing tests in `server/test_sqlite_migrations.py` and `deploy/tests/test_backup.py` (the second is the macOS one) until cd5b9e14. The branch tip is green apart from the macOS failures.

**4. [Process] Branch-namespace guard not applied.** The task protocol's per-agent branch allow-list (`agent-*`) was not enforced, because the orchestrator explicitly dispatched this run onto the named branch `phase-72-01-diag-parser` in its own worktree. The protected-branch check (not main, master, develop, trunk, release/*) and the no-detached-HEAD check held.

**5. [Process slip, no effect on the result]** During a mutation check I ran `git checkout -- stub-server/byos_server.py` which reverted the committed-pending edit to HEAD; I restored it from the backup copy immediately and the final diff is the intended six lines.

No other changes. `server/wake_stats.py`, `server/test_wake_stats_firmware_agreement.py`, `pyproject.toml`, `ARCHITECTURE.md`, the freeze file and the freeze test were not touched.

## Auth gates

None. `server/.venv` was created per the plan's precondition with the hash-locked `server/requirements-dev.txt` (it is git-ignored; no package outside the lock was installed).

## Owner questions and notes for later plans

- **T-72-06 (access log), recorded as the plan asks:** the reverse proxy's access log records request headers for the telemetry headers, so `X-Diag` would be written there once a frame sends it. The server's own stdout does not contain the value (test asserts it). The Caddy header filter is the post-gate item of decision D-05 and is handled by 72-07; nothing here changes the Caddyfile.
- **Freeze list:** `X-Diag` is not in `stub-server/measured_fields_freeze.json` and this plan did not add it (owner decision, 72-02 open question). The freeze test passes unchanged.
- **72-02 hand-off:** the ring (`DiagReport.failed_wakes`) is parsed and validated but not stored yet; `device_events` exists (unique index on `day, kind, code, value, extra`) and is empty. `history_db.py` is edited again there.
- **72-07:** the new modules `server/diag_report.py` and `server/history_diag.py` are not yet in the `[tool.mypy]` file list (the plan keeps `pyproject.toml` untouched); both pass the strict flags when run directly.
- `state.*` / `roadmap` / `requirements` updates were not run by this executor (the orchestrator owns the shared workstream state); `requirements-completed: [DIAG-01]` is recorded above for it to apply.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-72-01 to T-72-06 are mitigated as listed in the plan; the new input is the X-Diag header on an already authenticated request).

## Self-Check: PASSED

- FOUND: server/diag_report.py, server/history_diag.py, server/test_diag_report.py, server/test_diag_firmware_agreement.py, stub-server/test_diag_header.py
- FOUND commits: 09dceae7, 4104bfb7, cd5b9e14 (ancestors of HEAD)
