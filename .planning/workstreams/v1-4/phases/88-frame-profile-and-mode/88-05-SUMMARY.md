---
phase: 88-frame-profile-and-mode
plan: 05
subsystem: polling
tags: [fleet-cycle, poll-cycle, byos, photo-frame]

requires: [88-01]
provides:
  - poll_cycle.run_once(photo=False) and run_photo_keep_cycle(ctx) — no ADS-B request, no panel/gallery write, heartbeat and battery-low latch kept; wins over every hold and the calibration screen
  - FleetDevice.photo, profiles read in fleet_cycle._fleet_rows (4-tuple), plan_zones holds photo frames first, run_device adds photo=True only for photo frames
affects: [88-07, 90]

tech-stack:
  added: []
  patterns:
    - "Early cycle branch before the hold decision that writes nothing but the heartbeat"

key-files:
  created:
    - server/test_poll_cycle_photo_keep.py
    - stub-server/test_byos_photo_frame.py
  modified:
    - server/poll_cycle.py
    - server/polling/fleet_cycle.py
    - server/polling/test_fleet_cycle.py

key-decisions:
  - "The photo branch runs right after load_cycle_context, before decide_hold: no hold screen replaces the kept image and the hold latch is left as stored"
  - "_photo_of reads device_config only for a Both frame; a Plane or unprofiled frame costs no extra read"

requirements-completed: [PROF-02, PROF-04]

duration: ~25min
completed: 2026-12-19
---

# Phase 88 Plan 05: Photo frames leave the ADS-B poll Summary

**A frame that shows photos joins no zone, costs no request and keeps its panel byte-for-byte (same hash on the device server), while its pipeline heartbeat keeps advancing; plane frames run with exactly the keywords they had before**

## Performance
- **Tasks:** 2 of 2
- **Files:** 2 created, 3 modified

## Accomplishments
- `run_once(..., photo=True)` returns `run_photo_keep_cycle(ctx)` before the hold decision: `update_battery_low`, carried-forward source fault, `_record_history` heartbeat, `persist_poll_state_if_changed`, one log line; result `state: "photo"`, `panel_changed: False`, same eight keys. No panel, gallery, hold latch or calibration marker touched.
- `fleet_cycle`: `FleetDevice.photo`; `_fleet_rows` reads `frame_profile.fleet_profiles` in its own try (failure ⇒ `{}` ⇒ every frame plane, rows kept); `_photo_of` applies `effective_mode`; `plan_zones` holds a photo frame before peek/calibration/resolver; `run_device` sets `extra["photo"] = True` only for photo frames.
- Device-server integration test: two `/device/v1/display` calls around a real `run_once(photo=True)` return the same `image_url`; panel bytes and mtime unchanged.

## Task Commits
1. **Task 1: run_once photo-keep branch** — `2e8f93b`
2. **Task 2: fleet loop holds photo frames; byos same image** — `60fcac3`

## Verification run
- `server/test_poll_cycle_photo_keep.py` (11 tests incl. display-off / quiet-hours / battery-empty, each with a control run proving the hold would otherwise fire), profile, steps, redraw-period, golden render, production file ceiling: 97 passed
- `server/polling/` + `stub-server/test_byos_photo_frame.py` + `stub-server/test_measured_fields_freeze.py`: 196 passed
- Full `server/ stub-server/ test-support/` with `-n auto`: 7105 passed; the 51 errors in that run were browser tests launched without `PLAYWRIGHT_BROWSERS_PATH`; `test-support/` re-run with it: 586 passed
- `ruff check .`, `python3 -m mypy` (353 files), function-size gate (none over 80), `check_comment_history.py check`: clean

## Deviations from Plan
None — plan executed as written. (`server/poll_cycle.py` is now 1803 lines; it is a tracked exception to the 1500-line ceiling and the ceiling test passes.)

## Issues Encountered
None.

## Next Phase Readiness
Phase 90's photo cycle can replace `run_photo_keep_cycle` behind the same `photo=True` keyword the fleet loop already passes.
