---
phase: 84-beta-telemetry-and-tester-feedback
plan: 02
subsystem: telemetry
tags: [history-db, device-events, ota, read-model, field-inventory]

requires: []
provides:
  - "history_diag: EVENT_UPDATE_OK, EVENT_UPDATE_FAILED, DIAG_EVENT_KINDS, store_update_event, count_events, events_in"
  - "byos_server._record_device_health stores each well-formed X-Ota-Result as an update event (same connection and ts as the check-in row)"
  - "companion/frame_health.py: PERIODS, DEFAULT_PERIOD, parse_period, OK/NO_CONTACT/UNAVAILABLE, PeriodSummary, period_bounds, summarize, FIELD_USE, FIELD_USE_KINDS, LEFT_OUT, field_use_gaps"
  - "test-support/health_seed.py: seed_rows, seed_checkins, seed_burst, seed_epoch, seed_event"
affects: [84-03, 84-04, 84-05, 84-06, 84-08]

tech-stack:
  added: []
  patterns:
    - "Rows and events fetched with a one-day margin in the stored spelling, then filtered on parsed instants"
    - "Check-ins counted as whole cadence slots; quiet-hours overlap by arithmetic per local day, slot test by bisect"
    - "history.db opened read-only by the read model; a missing file is no_contact, never created"

key-files:
  created:
    - companion/frame_health.py
    - test-support/health_seed.py
    - companion/test_frame_health.py
    - companion/test_frame_health_fields.py
    - server/test_history_diag_counts.py
    - stub-server/test_update_events.py
  modified:
    - server/history_diag.py
    - stub-server/byos_server.py
    - pyproject.toml

key-decisions:
  - "recent_events now returns only crash and failed_wake rows, so update events can never crowd failed wakes out of its 20-row cap (diag card, plain-state reader)"
  - "Expected check-ins count whole slots only: the slot still running at the period end is not expected yet"
  - "Display-off minutes = time in segments whose interval equals DISPLAY_OFF_SLEEP_S (900 s)"
  - "Update counts are always ints (0 before any event), never None; diagnostic counts are None when no row in range carries any diag column"
  - "Explicit start/end (CSV per day) is clipped like a period: not before the first check-in nor before now - 90 d"

requirements-completed: [TEL-01, TEL-02]

duration: 40min
completed: 2026-12-17
---

# Phase 84 Plan 02: Period counts and update events Summary

**One read model, `frame_health.summarize`, counts check-ins (slots, quiet hours and display off taken into account), crashes, failed wakes, Wi-Fi failures, update results and redraws per period. Every X-Ota-Result is now recorded as an event in the frame's history.db.**

## Performance

- **Duration:** ~40 min
- **Completed:** 2026-12-17
- **Tasks:** 2
- **Files:** 9

## Accomplishments
- Update results: `store_update_event` maps the token through `update_result.kind_for` (installed -> `update_ok`, rollback/fail-* -> `update_failed`, trial/deferral -> nothing). Code is the version, value/extra 0, so the unique key stores it once per version per UTC day. The device server writes it inside the same `open_db` block as the `device_health` row and commits it there. A malformed header writes nothing and the response does not change (tested). `_note_results` and the band logic are unchanged.
- Retention: `history_maintenance` deletes `device_events` rows by `ts` only, whatever their kind, so update events are pruned after 90 days along with crashes and failed wakes.
- `frame_health.summarize(state_dir, now, period=None, start=None, end=None, cfg=None)` never raises. Its docstring states the approximations: today's quiet hours, slot counting, cadence fallback, the failed-wake undercount, and that update counts start at this deploy.
- `FIELD_USE` covers all 29 stored columns (`DEVICE_HEALTH_COLUMNS + DIAG_COLUMNS`). `field_use_gaps` reports columns with no use and uses with no column. A test passes an extra column to it and expects it reported.

## Task Commits

1. **Task 1: event counting reader and update-result events** - `4f779e2` (feat)
2. **Task 2: frame_health period summary and FIELD_USE** - `1c84a71` (feat)

Each task's tests were committed with its code. The RED run was checked before Task 1's implementation (13 failing).

## Deviations from Plan

**1. [Rule 1 - Bug avoided] `recent_events` restricted to the X-Diag kinds**
- Update rows would have shared `recent_events`' 20-row cap with failed wakes. `diag_view` filters failed wakes after that cap and `diag_plain` reads its events through it, so update rows could have pushed failed wakes out of the cap. The function now selects `kind IN ('crash', 'failed_wake')`, and a test covers it.

**2. [Rule 2] `companion/frame_health.py` added to the mypy module list** (pyproject.toml), like `diag_view.py`.

**3. Read-only open.** `summarize` opens history.db read-only and does not go through `history_db.open_db`, which creates and migrates the file. A frame with no file is `no_contact`.

**4. `health_seed` is built on `history_db`'s public writers** (`record_device_health`, `record_wake_epoch`, `write_batch`). It does not go through `diag_seed`, which is only a thin wrapper over the same writer. Tests use `diag_seed.HEALTHY_HEADER` for diagnostic rows.

## Follow-up for later plans
- The `/frame-data` disclosure still describes the update result as kept only in the frame's update record. It is now also kept 90 days in history.db as an `update_ok`/`update_failed` event. Plan 08 (COMPLIANCE/ARCHITECTURE/frame-data) should declare these kinds and their retention.

## Verification

- `scripts/run-all-tests.sh -- server/test_history_diag_counts.py stub-server/test_update_events.py companion/test_frame_health.py companion/test_frame_health_fields.py stub-server/test_measured_fields_freeze.py server/test_history_diag.py companion/test_frame_data_page.py`: 136 passed.
- Also run: `stub-server/test_update_band.py`, `stub-server/test_diag_header.py` and `companion/test_diag_*.py` (195 passed together with Task 1's files), plus `companion/test_suite_guards.py` (577 passed).
- `ruff check .`, `mypy` (103 files), `check_comment_history.py check`, `check_function_size.py check --max 80 ...` (none over 80): all clean.

## Self-Check: PASSED
