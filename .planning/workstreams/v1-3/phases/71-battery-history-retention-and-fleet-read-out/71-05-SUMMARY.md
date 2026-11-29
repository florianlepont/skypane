---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 05
subsystem: companion
tags: [ndjson, export, audit, battery-history, read-out]
status: complete

requires:
  - phase: 71-01
    provides: stream_lines, the admin-only read-out route, device_health_hourly
  - phase: 71-02
    provides: fleet_db.live_battery_clean_since, parse_clean_since, format_clean_since
provides:
  - history_export.list_export_frames, Selection, select_frames
  - stream_lines bounds (since inclusive, until exclusive), clean flag, per-frame error line, end line with frames and errors
  - GET /fleet/export/battery-history with frame | type | since | until, live default start, audit row per accepted read
  - ACTION_HISTORY_EXPORT = "device.history_export"
affects: [71-07, 71-08, 78]

plan_head_before: 6bc311397bb5ab5ad59513b5d7005a70e5696762
plan_head_after: e5037f07
actuals:
  tokens: 12700
  tasks: 2
  commits: 2

key-files:
  created:
    - server/test_history_export.py
  modified:
    - server/history_export.py
    - companion/console_export.py
    - companion/test_console_export.py

key-decisions:
  - "The end line is {kind, rows, frames, errors}; frames is the number of frames in the selection, errors the number of error lines"
  - "clean is true for every non-live frame; for the live frame true at or after the cut-off instant (text comparison to the second), false before it, null with no instant recorded; an hourly line is clean when its hour starts at or after the instant, so the hour containing it is false"
  - "A HEAD request gets the headers and writes no audit row (no reading leaves the server)"
  - "Retired frames are listed from the newest retired pending row per previous id, unless that id is registered again"

requirements-completed: [BAT-02, BAT-03]
---

# Phase 71 Plan 05: Fleet read-out with filters, live clean start and audit

An administrator reads the battery history of one frame, one hardware type or the whole fleet, bounded by a date range, as one NDJSON stream with no row cap. The live frame starts at its recorded clean cut-off instant by default, and each accepted read writes one audit row naming its scope.

## What was built

- **`server/history_export.py`**: `ExportFrame` gains `hardware_label`, `name` (console list only, never in a line) and `retired`. `list_export_frames(root)` lists registered frames plus retired frames whose data is kept (a retired row whose id is registered again is dropped), ordered by id, each path through the canonical-path rule and `resolve_state_dir`. `Selection(frame_id, hardware_type, since, until)` and `select_frames`. `stream_lines(frames, chunk_rows, *, selection, clean_since)` reads each frame inside one transaction, bounds hourly rows by `hour_start` and raw rows by `ts` as stored text (no 400-day limit), adds `clean` after `hardware_type` to every data line, turns a `sqlite3.Error` of one frame into `{"kind":"error","frame":id}` and continues, and ends with `{"kind":"end","rows","frames","errors"}`. The unused `resolve_frame` and its helper were removed.
- **`companion/console_export.py`**: `parse_selection` (allow-list `frame`, `type`, `since`, `until`, each at most once; `frame` and `type` exclusive; `DEVICE_ID_RE`; `hardware.REGISTRY` membership; anchored `YYYY-MM-DDTHH:MM:SSZ` then `fleet_db.parse_clean_since`; `until` after `since`; `max_num_fields=8`). Handler order: parse (400), list and select (503 on storage error, 404 for an unlisted frame id), read the cut-off, write the audit row (503 on failure, nothing sent), then headers and the stream. Audit action `device.history_export`; target `device/<id>` for a frame, `fleet` with no id otherwise; detail has frame, type, since, until only. Filename scope comes from validated values (`<frame id | type key | fleet>`).
- **Tests**: `server/test_history_export.py` (16 tests: frame list, selection, 100,001 raw rows plus rolled hours and duplicate timestamps exactly once, snapshot during a prune, bounds with until exclusive and a since over 400 days old, live clean true/false/null, hourly clean, key set, error line, missing history file); `companion/test_console_export.py` extended to 33 tests (parameter refusals writing no audit row, fleet, type and retired selections, date bounds with audit detail, live default and earlier since, 503 and no line when the audit row fails, headers without Content-Length, anonymous and plain user write no row).

## Verification

- `pytest server/test_history_export.py companion/test_console_export.py companion/test_export_battery_history.py companion/test_export_battery_device.py companion/test_access_matrix.py stub-server/test_phase47_freeze.py`: 2132 passed (old bearer routes unchanged: token, 413 past 100,000 rows, 400 on a bad since).
- `-k "exactly_once or snapshot_during_prune or live_clean"` selects 3 or more tests; the plan's strict mypy flags on `server/history_export.py`, `mypy` (58 files), `ruff check .`, `check_function_size.py` (3506 functions, none over 80) and `check_comment_history.py check`: clean.
- Mutation check (reverted): removing the `BEGIN`/`COMMIT` of the per-frame snapshot fails the snapshot test (the first version of that test passed without the transaction, so it was rewritten so the prune lands between the hourly part and the raw part).
- Core group (`SKYPANE_TEST_GROUP=core SKYPANE_COVERAGE=off ./scripts/run-all-tests.sh`): 13007 passed, 146 failed, 7 skipped. 146 is the same macOS-only count recorded in 71-01 and 71-02 (BSD `mv`, no `/proc`, raqm render goldens, case-insensitive filesystem); the visible failures are in pairing image and updating-screen mask tests, none in this plan's files. Browser group not run.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_mean` returned Any under the strict mypy flags**
- **Found during:** Task 1 verification (`--warn-return-any` on `server/history_export.py`)
- **Fix:** `float(round(total / count, 1))` (same value)
- **Commit:** 206c729b

**2. [Rule 3 - Blocking] Existing end-line expectation**
- `companion/test_console_export.py` asserted `{"kind": "end", "rows": 0}`; updated to the new end line with `frames` and `errors` in the Task 1 commit (the file is in the plan's list).

Plan wording interpretation: `resolve_frame` was removed in Task 2 as the plan allowed once the route goes through `list_export_frames` and `select_frames`.

## Deferred Issues

- The 146 macOS-only core failures and `deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived` (pre-existing, see 71-01).
- The Activity page has no label yet for `device.history_export`; that is 71-07's scope.

## Known Stubs

None.

## Threat Flags

None beyond the register: T-71-21 (admin-only route, access-matrix row, key-set test), T-71-22 (allow-list, anchored regexes, registry membership, bound SQL values, paths from fleet.db only), T-71-24 (one audit row before the body, 503 and no line when it cannot be written, tests for both), T-71-23 and T-71-25 accepted as planned.

## Self-Check: PASSED

Files exist: server/history_export.py, server/test_history_export.py, companion/console_export.py, companion/test_console_export.py. Commits present: 206c729b, e5037f07.
