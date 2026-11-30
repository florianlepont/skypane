---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 06
subsystem: database
tags: [sqlite, history-db, retention, battery, guard-test]
status: complete

requires:
  - phase: 71-01
    provides: device_health_hourly, RAW_RETENTION_DAYS, rollup_file
provides:
  - daily_battery_averages merges the hourly roll-ups by Europe/Paris day
  - ENERGY_BASELINE_WINDOW_DAYS = 28
  - companion/test_battery_retention_window.py guard
affects: [71-07, 71-08, 71-10]

plan_head_before: def20a4792db3c3d4782847bbdbf1a55b327d65e
plan_head_after: 87d1d237efb0eefe7fbe46c8f290f9f9e66ddc48
actuals:
  tokens: 9000
  tasks: 2
  commits: 2

key-files:
  created:
    - server/test_history_readers.py
    - companion/test_battery_retention_window.py
  modified:
    - server/history_db.py
    - companion/health_signals.py
    - hardware/BATTERY-RUN.md

key-decisions:
  - "The hourly merge compares hour_start with the same `since` text as the raw query; an hour-aligned since is exact, and the 90-day chart window never reaches the roll-ups because the horizon is floored to the hour"
  - "The guard is built from a helper that names the uncovered windows, so the bite test asserts which window a short retention misses instead of re-stating the comparison"

requirements-completed: [BAT-01]
---

# Phase 71 Plan 06: Readers unchanged after a prune

`daily_battery_averages` now adds the hourly roll-ups to the raw readings, so the unbounded and long-window daily means are identical before and after the nightly prune, and a guard test fails if the raw retention is ever shorter than a window that reads raw rows.

## What was built

- **`daily_battery_averages(conn, since=None)`** (`server/history_db.py`): after the raw buckets, `_hourly_battery_rows` reads `hour_start, battery_sum_mv, battery_count` (battery_count > 0, `hour_start >= since` when given); each hour's sum and count go to its Paris day. A missing `device_health_hourly` table contributes nothing. Rounding unchanged. `check_in_gaps` docstring says gaps cover the raw window only.
- **`ENERGY_BASELINE_WINDOW_DAYS = 28`** with a plain-words comment, and a module-docstring paragraph describing raw retention and the hourly roll-ups.
- **`server/test_history_readers.py`** (5 tests, a 300-day series at three readings per hour with NULL readings across both 2026 Paris clock changes): unbounded daily averages, hour-aligned older `since`, the two DST days, chart window plus `recent_device_health(limit=200)` plus `latest_device_health` unchanged after `rollup_file`, and a file without the hourly table opened read-only.
- **`companion/test_battery_retention_window.py`** (6 tests): `RAW_RETENTION_DAYS` is at least the chart window, the wake-interval window and the energy baseline window (one assertion and message each), plus two bite tests that monkeypatch it to 30 and 7.
- **Docs**: `battery_trend_rows` docstring and `hardware/BATTERY-RUN.md` (dated note under "Retention", earlier text kept) no longer say nothing is deleted.

## Verification

- `pytest server/test_history_readers.py companion/test_battery_retention_window.py server/test_config_history.py companion/test_suite_guards.py stub-server/test_phase47_freeze.py`: all pass; `-k unchanged` selects 3.
- Mutations: with no hourly merge the three unchanged tests failed (red run before the implementation); with `RAW_RETENTION_DAYS = 30` the chart-window guard fails (reverted).
- ruff, mypy (58 files), function-size gate (3507 functions, none over 80), `check_comment_history.py check`: clean.
- Wider run (`server`, battery and health companion tests, console export, freeze), 94 failures, all in render/mask/golden/pairing tests (macOS raqm and font drift, pre-existing on the base); none outside that family.

## Deviations from Plan

None - plan executed as written. The bite test uses a retention of 30 as the plan says, which still covers the 28-day baseline window; a second bite test at 7 days shows all three windows named.

## Known Stubs

None.

## Threat Flags

None. T-71-26 and T-71-27 are mitigated by the guard test and the before/after equality tests.

## Self-Check: PASSED

Files exist: `server/test_history_readers.py`, `companion/test_battery_retention_window.py`. Commits present: d3f16f47, 87d1d237.
