---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 02
subsystem: database
tags: [fleet-db, meta, audit-log, repair-tool, runbook]
status: complete

requires:
  - phase: 71-01
    provides: history.db step 2 and the roll-up core (the nightly job that 71-03 gates on this instant)
provides:
  - fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, ACTION_BATTERY_CLEAN_SINCE, parse_clean_since, format_clean_since, live_battery_clean_since
  - repair_live_battery_history.py report with first/last matching ts per frame and own_first= per other frame
  - repair_live_battery_history.py --record-clean-since INSTANT (validated, audited, no schema step)
  - deploy/README.md "Recording the clean cut-off date" runbook
affects: [71-03, 71-05, 71-10]

plan_head_before: e82d5ae2fbaa396b3b03c3a408c834c2aedf0fb0
plan_head_after: e6259c2e6596bd81b1bc7ff1459643faebca598a
actuals:
  tokens: 14000
  tasks: 2
  commits: 2

key-files:
  created: []
  modified:
    - server/fleet_db.py
    - server/repair_live_battery_history.py
    - server/test_repair_live_battery_history.py
    - deploy/README.md
    - deploy/tests/test_docs.py

key-decisions:
  - "The stored form is the canonical UTC text YYYY-MM-DDTHH:MM:SSZ; both the Z and +00:00 spellings are accepted and normalised, so re-recording the same instant in the other spelling is 'unchanged'"
  - "A refusal prints only the refusal line (stderr, exit 2); a success prints the report followed by the recorded/unchanged line"
  - "The live device is the devices row with state_path '.' (lowest id if a legacy import left several)"

requirements-completed: [BAT-03]
---

# Phase 71 Plan 02: Record the live frame's clean cut-off instant

The owner can read, per frame, when the matching live rows start and end and where every other frame's own history starts, then record one validated ISO 8601 UTC instant in `fleet.db` with one audit row, without a schema change.

## What was built

- **`server/fleet_db.py`**: `META_LIVE_BATTERY_CLEAN_SINCE` (`live_battery_clean_since`), `ACTION_BATTERY_CLEAN_SINCE` (`device.battery_clean_since`, filed under the Activity "frames" chip by its `device.` prefix), `CLEAN_SINCE_RE` (anchored, seconds, `Z` or `+00:00` only), `parse_clean_since`, `format_clean_since`, `live_battery_clean_since(conn)` (None when absent or malformed). `SCHEMA_VERSION` untouched, `fleet.db` stays at `user_version` 5.
- **`server/repair_live_battery_history.py`**: `find_foreign_rows` now returns `FrameMatch(ids, stamps)` with `first`/`last` by parsed instant. The report prints `<frame>: N rows first=.. last=..`, an overall `matching live rows span A .. B` (or `no matching live rows`), and under a heading `<frame>: own_first=<ts>` for every other frame (also with 0 matches; `own_first=none` for an empty history; earliest by parsed instant, so `+05:00` text beats a lexically smaller `+00:00` one). `--record-clean-since` is mutually exclusive with `--apply` (argparse group, exit 2). It refuses (exit 2, nothing written) a value that does not parse, lies in the future, is not strictly later than the latest matching live row, a missing `fleet.db`, a fleet with no live device, or an unopenable `fleet.db`. It stores the value and one `audit_append` row (actor `cli`, target `device`/live id, detail `clean_since` and `previous`) in one `fleet_db.transaction`; the same value again prints `unchanged` and adds no row. `run()` gained `record_clean_since` and an injectable `now`.
- **`deploy/README.md`**: `### Recording the clean cut-off date` after the repair steps (grey zone, instant not date, backup first, the exact `sudo -u skypane ... -I ...` command with a placeholder, refusals, unchanged repeat, nothing deleted, nightly job waits, read-out starts there, value recorded in `hardware/BATTERY-MODEL.md`). `deploy/tests/test_docs.py` pins the heading, the four needles and "backup" before the flag.

## Verification

- `pytest server/test_repair_live_battery_history.py server/test_fleet_db.py server/test_fleet_schema5.py deploy/tests/test_docs.py stub-server/test_phase47_freeze.py`: 145 passed. The repair file has 26 tests; every CLI case runs as a subprocess `python3 -I server/repair_live_battery_history.py --state-dir <tmp> ...` (past-dated seeds, since the clock is real); the literal 2026-11-29T12:08:00Z / `+00:00` spellings and the future refusal are exercised through `run()` with an injected `now`.
- `-k "clean_since or report_dates or own_first"` selects 22 tests.
- `ruff check .`, `mypy` (58 files), `check_function_size.py check --max 80 server stub-server companion deploy scripts` (3460 functions), `check_comment_history.py check`: clean.
- Mutation check (reverted): disabling the future and not-later-than-latest refusals fails 6 tests.
- Core group (`SKYPANE_TEST_GROUP=core SKYPANE_COVERAGE=off ./scripts/run-all-tests.sh`): 12903 passed, 146 failed, 7 skipped; the 146 are the same macOS-only set recorded in 71-01 (BSD `mv`, no `/proc`, raqm render goldens, case-insensitive filesystem); none is in this plan's files. Browser group not run.

## Deviations from Plan

None - plan executed as written. Interpretation notes: `find_foreign_rows` changed its return type (internal; the only caller is `run`); the overall span line and the `own_first=` section are produced by a new `_report` helper to keep functions under the size gate.

## Deferred Issues

- `deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived` fails on macOS only (pre-existing, see 71-01).

## Known Stubs

None.

## Threat Flags

None beyond the register: T-71-06 (strict regex, future and not-later refusals, grey zone shown, one transaction), T-71-07 (one audit row with the CLI actor, live device target, previous value), T-71-08 (a test asserts MAC, secret hash, token and owner email never appear in the output), T-71-09 (a test asserts `user_version` stays 5).

## Self-Check: PASSED

Files exist: server/fleet_db.py, server/repair_live_battery_history.py, server/test_repair_live_battery_history.py, deploy/README.md, deploy/tests/test_docs.py. Commits present: 520df2dc, e6259c2e.
