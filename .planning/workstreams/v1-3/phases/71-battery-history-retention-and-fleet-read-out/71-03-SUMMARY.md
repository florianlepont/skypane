---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 03
subsystem: database
tags: [sqlite, history-db, maintenance-cli, auto-vacuum, live-gate, dry-run]
status: complete

requires:
  - phase: 71-01
    provides: rollup_file, history.db step 2, incremental auto_vacuum on new files
  - phase: 71-02
    provides: fleet_db.live_battery_clean_since (the cut-off the live file waits for)
provides:
  - server/history_maintenance.py run(), main() CLI (--state-dir, --dry-run, --max-seconds)
  - history_maintenance.live_clean_gate, effective_horizon, dry_run_file, reclaim_file
  - rollup_file(clean_since=...) floor parameter
  - device_dirs.history_state_dirs(root)
affects: [71-09, 71-10]

plan_head_before: f18ca10bc762fd882ebc7c7bd5f4d9c5b25bf854
plan_head_after: 6b3fb911370a65b321771690c6d712b3f5350c21
actuals:
  tokens: 21000
  tasks: 2
  commits: 2

key-files:
  created:
    - server/test_history_maintenance_scale.py
  modified:
    - server/history_maintenance.py
    - server/device_dirs.py
    - server/test_history_maintenance.py
    - server/test_device_dirs.py

key-decisions:
  - "The live file's gate is a floor, not a cap: rows earlier than the recorded cut-off instant stay raw forever, rows from it on are rolled when older than the horizon (new rollup_file parameter clean_since); horizon_cap from 71-01 is kept unchanged but the job does not use it"
  - "A closed gate skips the root file entirely (no roll-up, no conversion, no reclaim); the dry run still reports its auto_vacuum, freelist and size with nothing to roll"
  - "The mode after a conversion is read from a fresh connection, never from the pragma just set"
  - "The per-file line is `<label> rolled= hours= left= auto_vacuum= converted= freed_pages= checkpoint=` plus `convert_seconds=` after a conversion; failures print label and exception class only"

requirements-completed: [BAT-01]
---

# Phase 71 Plan 03: The complete nightly history maintenance job

One run of `python3 -I server/history_maintenance.py --state-dir <root>` bounds every frame's history (the live one only from the owner's cut-off), converts a populated file to incremental auto_vacuum once, hands freed pages back to the disk and truncates the write-ahead log; `--dry-run` reports the same work without writing.

## What was built

- **`device_dirs.history_state_dirs(root)`**: `("history.db", root)` first when it is a real file, then `("devices/<id>/history.db", dir)` in id order for valid ids with a real directory and a real file; never follows a symlink (devices dir, frame dir or history file), skips bad names and directories without a file.
- **`history_maintenance.run()` / `main()`**: header with SQLite version and free bytes; one file at a time, filesystem-driven; per-file `try/except` (`sqlite3.Error`, `OSError`, `ValueError`) prints `<label> failed: <ClassName>` and continues; `--max-seconds` stops starting new files and names the ones left; final `done files= failed= skipped=`; exit 1 when a file failed, 2 for a missing or non-directory `--state-dir`; runs under `python3 -I` from any cwd.
- **Live gate**: `live_clean_gate(root)` reads fleet.db read-only; no recorded instant, absent, unreadable or too-new fleet.db leaves the root file untouched and prints `history.db skipped: no clean cut-off instant recorded`; once recorded, `rollup_file(..., clean_since=instant)` rolls only readings from the instant on. Device files run from the first night.
- **Horizon**: `effective_horizon` (shared by the run and the dry run) keeps `min(now, newest reading) - 90 days`: a dormant frame keeps its last window, a future-dated row cannot advance it.
- **Conversion and reclaim** (`reclaim_file`): a populated `auto_vacuum=0` file is converted once (`busy_timeout` 30 s, `PRAGMA auto_vacuum=INCREMENTAL`, `VACUUM`, timeout restored, mode 2 re-read on a fresh connection or the file is reported failed), only when `shutil.disk_usage` shows at least 2.5 times main file plus WAL free (else `converted=skipped-space`, not a failure); then `PRAGMA incremental_vacuum(2000)` with `.fetchall()` while the freelist is non-empty and time remains; then `wal_checkpoint(TRUNCATE)`, a busy result reported as `checkpoint=deferred`. Order per file: roll up, convert, reclaim, checkpoint. A full `VACUUM` runs nowhere else.
- **Dry run**: `mode=ro` URI plus `PRAGMA query_only=ON`; header, `dry run: no file is changed`, the live gate state, and per file `auto_vacuum= freelist= bytes= hourly_table=present|would-be-created to_roll_hours= to_delete_rows=`.

## Verification

- `pytest server/test_history_maintenance.py server/test_history_maintenance_scale.py server/test_device_dirs.py stub-server/test_phase47_freeze.py`: 104 passed. `-k "live_gate or live_frame_included or horizon or dry_run"` selects 10; `-k "auto_vacuum or reclaim or concurrent_writer or checkpoint"` selects 6; `-m slow` runs the scale test (one year, 525,600 rows, about 8 s: under the 60 s bound, file under 0.6 of its size, raw plus sum(row_count) equals the seeded rows, integrity ok, `skypane_backup.backup()` succeeds and the archive restores the history file with the same counts).
- Concurrent-writer test: a thread inserting every 10 ms through `history_db.connect()` during a conversion and 2,000-row batches loses no row and no insert waits 1 s.
- `ruff check .`, `mypy` (58 files), strict mypy flags on `server/history_maintenance.py` and `server/device_dirs.py`, `check_function_size.py check --max 80 ...` (3480 functions), `check_comment_history.py check`: clean.
- Mutations (reverted): dropping `clean_since` in the job fails three tests; dropping `.fetchall()` on `incremental_vacuum` fails the cursor test.
- `server stub-server deploy` with `-n auto`: 141 failed, 4783 passed; all failures are in `test_golden_giant_render`, `test_golden_render`, `test_*_mask`, `test_pairing_image` (raqm goldens), `deploy/tests/test_activate.py`, `test_install_backup_key.py`, `test_mac_pull.py` (BSD `mv`, no `/proc`), `test_backup.py` (case-insensitive filesystem): the macOS-only set recorded in 71-01, none in this plan's files.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The plan's live-gate semantics roll the wrong rows**
- **Found during:** Task 1
- **Issue:** The task text and 71-RESEARCH Pattern 8 say to pass `horizon_cap=<instant>` so the horizon is "the earlier of the two". With the 71-01 `horizon_cap` that rolls up and deletes exactly the rows before the cut-off (the contaminated ones) and keeps the clean ones raw. That contradicts the plan's own truth ("no live row older than the instant is rolled up or deleted; rows after it older than the horizon are") and D-11/D-12.
- **Fix:** added a floor parameter `rollup_file(..., clean_since=...)` (a reading earlier than the instant stays raw, the rest of its hour is rolled); the job uses it for the root file. `horizon_cap` and its 71-01 test are untouched. Tests cover a cut-off inside an hour, readings before it staying raw, and the mutation above.
- **Files modified:** `server/history_maintenance.py`, `server/test_history_maintenance.py`
- **Commit:** 42617cc3

Interpretation notes (no behaviour change against the plan): `live_horizon_cap` is named `live_clean_gate` because it returns the floor instant; the dry run of a closed-gate root file reports its state with `to_roll_hours=0 to_delete_rows=0` instead of omitting it; a dry run and any WAL reader may create `-wal`/`-shm` side files (the test compares file names without them and the database bytes).

## Deferred Issues

- The macOS-only failures above (pre-existing, see 71-01).
- 71-09 still has to add `server.history_maintenance` to the `[tool.mypy]` module list (strict flags pass on it already).

## Known Stubs

None.

## Threat Flags

None beyond the register: T-71-10 (5,000-row batches, 20 ms pause, concurrent-writer test), T-71-11 (live floor and closed gate, tests), T-71-12 (2.5 times free-space check, refusal test), T-71-13 (`history_state_dirs` symlink and name tests), T-71-14 (a CLI test asserts no reading value, fleet.db name or path in the output).

## Self-Check: PASSED

Files exist: server/history_maintenance.py, server/device_dirs.py, server/test_history_maintenance.py, server/test_history_maintenance_scale.py, server/test_device_dirs.py. Commits present: 42617cc3, 6b3fb911.
