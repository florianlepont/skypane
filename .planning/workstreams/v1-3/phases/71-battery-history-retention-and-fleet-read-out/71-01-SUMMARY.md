---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 01
subsystem: database
tags: [sqlite, history-db, rollup, ndjson, export, incremental-auto-vacuum]
status: complete

requires:
  - phase: 47.1
    provides: device_health columns frozen; battery method baseline window
provides:
  - history.db step 2 (device_health_hourly), RAW_RETENTION_DAYS = 90
  - server/history_maintenance.py rollup_file (atomic, idempotent, merging)
  - server/history_export.py resolve_frame / stream_lines (one WAL snapshot per frame)
  - admin-only GET /fleet/export/battery-history?frame=<id>
  - new history.db files are incremental auto_vacuum from birth
affects: [71-02, 71-03, 71-04, 71-05, 71-06, 72, 75, 78]

plan_head_before: 1c347bdf41e27d538245a021cf1cd108baecfbf1
plan_head_after: 7d09d2d68c89b413c53de433fd97de37a6ba2c65
actuals:
  tokens: 12700
  tasks: 3
  commits: 4

tech-stack:
  added: []
  patterns:
    - "roll up then delete in one BEGIN IMMEDIATE transaction per batch, keyset cursor, merge upsert"
    - "one read transaction per frame for a consistent stream across a concurrent prune"
    - "schema tests derive their expected version from HISTORY_STEPS, not from a literal"

key-files:
  created:
    - server/history_maintenance.py
    - server/history_export.py
    - companion/console_export.py
    - companion/test_console_export.py
    - server/test_history_maintenance.py
  modified:
    - server/history_db.py
    - companion/console_routes.py
    - test-support/matrix_rows_lifecycle.py
    - server/test_sqlite_migrations.py
    - server/test_config_history.py
    - deploy/tests/test_backup.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json

key-decisions:
  - "history_maintenance.horizon_for returns the horizon as utc_text (hour-aligned); horizon_cap is floored to the hour so a partly covered hour is never rolled"
  - "A full batch spanning several hours is truncated at the first row of its newest hour; the prefix is processed, the rest is re-read by the next batch (rows left raw are therefore counted once)"
  - "last_ts is stored normalised to UTC text so the merge comparison is exact across offsets"
  - "A HEAD request gets the headers and no body (no stream is opened)"

requirements-completed: [BAT-01, BAT-02]
---

# Phase 71 Plan 01: Roll up raw battery history and serve it to administrators

An administrator downloads one frame's whole battery history (hourly rows, then raw rows, then one `end` line) from `GET /fleet/export/battery-history?frame=<id>`, with no row cap, and a nightly-ready `rollup_file` folds raw readings older than 90 days into `device_health_hourly` without losing one.

## What was built

- **history.db step 2** (`server/history_db.py`): `device_health_hourly` (WITHOUT ROWID, keyed by the UTC hour) with min, max, sum, last `battery_mv`, row and battery counts, last `fw_version`, and count, sum and max of ten wake timing columns. `HISTORY_SCHEMA_VERSION = 2`, step 1 pinned to the literal 1, `RAW_RETENTION_DAYS`, `DEVICE_HEALTH_COLUMNS`, `HOURLY_WAKE_COLUMNS`, `utc_text`, `utc_hour_start`. `connect()` sets `auto_vacuum=INCREMENTAL` before WAL on a zero-size file.
- **Roll-up** (`server/history_maintenance.py`): `rollup_file(state_dir, now, batch_rows, deadline, horizon_cap)` returns `RollupStats(rows_rolled, hours_written, rows_left)`. Upsert (merge) and delete of exactly the aggregated ids share one `BEGIN IMMEDIATE` transaction; an unparseable `ts` or a row whose UTC hour is not strictly before the horizon stays raw.
- **Read-out** (`server/history_export.py`, `companion/console_export.py`): `resolve_frame` (fleet.db lookup, canonical-path rule, `resolve_state_dir`), `stream_lines` (read-only, one transaction per frame, `fetchmany` chunks, a missing hourly table or wake columns tolerated), the admin-only route written chunk by chunk with `Connection: close`, no `Content-Length`.
- **Route table**: `console_routes.ROUTES` includes `console_export.ROUTES`; access-matrix row `admin-only`.
- **Tests**: end-to-end roll-up then download (raw + sum(row_count) == seeded, hourly before raw, no MAC/owner/name/token key, 400 and 404 refusals, anonymous and plain-user refusal); 13 roll-up tests (values, no reading lost at batch sizes 1, 7, 100, 5000, single-hour batch, atomic, idempotent, straggler merge, left in place, quiet frame, horizon cap); schema contract tests (contiguity, fresh file auto_vacuum 2 + WAL, version-1 file reports step 2 then gains the table, two processes opening a new file).

## Verification

- `pytest companion/test_console_export.py companion/test_access_matrix.py stub-server/test_phase47_freeze.py` pass (access matrix and Phase 47.1 freeze green).
- `pytest server/test_history_maintenance.py` 13 passed; strict mypy flags on `server/history_maintenance.py` clean; `-k "no_reading_lost or atomic or idempotent"` selects 6.
- Task 3 command (`server/test_sqlite_migrations.py server/test_config_history.py deploy/tests/test_backup.py server/test_history_maintenance.py companion/test_console_export.py stub-server/test_phase47_freeze.py`): all pass except the pre-existing macOS-only failure below.
- `ruff check`, `mypy` (58 files), `check_function_size.py` (3448 functions, none over 80), `check_comment_history.py check`: clean.
- Mutation checks (reverted): committing between upsert and delete fails the atomic test; merge replacing instead of adding fails three tests; editing a step number to 3 fails the contiguity test.
- Two-process fresh-file open: 15/15 repeated runs green.
- Core test group (`SKYPANE_TEST_GROUP=core SKYPANE_COVERAGE=off ./scripts/run-all-tests.sh`): 147 failures, of which 146 reproduce identically on the base commit `1c347bdf` (macOS host: BSD `mv` without `-T`, no `/proc`, font/raqm render goldens, case-insensitive filesystem) and 1 was caused by this plan and fixed (see deviations). The browser group was not run here.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Unauthenticated render baseline lacked the new route**
- **Found during:** full core test run after Task 3
- **Issue:** `companion/test_route_table.py::test_every_gated_route_redirects_an_anonymous_request[GET_fleet_export_battery-history]` raised `KeyError`: every gated route needs an entry in the committed unauthenticated baseline.
- **Fix:** added `/fleet/export/battery-history` to the unauthenticated GET sample list and the baseline entry (303 to `/login?next=%2Ffleet%2Fexport%2Fbattery-history`).
- **Files modified (outside the plan's list):** `test-support/companion_render_snapshot.py`, `companion/testdata/render_baseline.json`
- **Commit:** 7d09d2d6

**2. [Rule 3 - Blocking] `exactly_six` CREATE TABLE guard**
- `server/test_config_history.py::test_every_create_table_is_guarded_and_there_are_exactly_six` counted source `CREATE TABLE` statements; renamed to `..._exactly_seven` and the expected list extended (file is in the plan's list; the test was not named by the plan).

**3. Environment: venv created**
- `server/.venv` did not exist in the worktree; created from the hash-locked `server/requirements-dev.txt` as the task precondition prescribes (git-ignored, nothing committed).

Plan wording interpretations (no behaviour change): `horizon_for` returns the horizon as `utc_text`; `rollup_file(..., horizon_cap)` takes a datetime and floors it to the hour; the stream yields byte chunks of up to `chunk_rows` lines rather than single lines.

## Deferred Issues

- `deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived` fails on macOS only (creates `d_1a2b3c4d` and `D_1A2B3C4D` in one directory on a case-insensitive filesystem). Pre-existing, unrelated, left alone.
- The other 145 core-group failures on this host (listed above) are pre-existing and environmental.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: T-71-01 (admin-only route plus matrix row and baseline entry), T-71-02 (`DEVICE_ID_RE`, fleet.db lookup, canonical path, `resolve_state_dir`), T-71-03 (`fetchmany` chunks, no whole-body buffer), T-71-04 (upsert and delete in one transaction, atomicity and no-loss tests), T-71-05 (fixed key set, test asserts no MAC/owner/name/token key).

## Next

71-02 and later plans build on `rollup_file`, `stream_lines`, `RAW_RETENTION_DAYS`; Phase 72's history.db step must be numbered 3 (the contiguity test guards it).

## Self-Check: PASSED

Files exist: `server/history_maintenance.py`, `server/history_export.py`, `companion/console_export.py`, `companion/test_console_export.py`, `server/test_history_maintenance.py`. Commits present: 5dc3a462, 0b251eb6, 91f1822a, 7d09d2d6.
