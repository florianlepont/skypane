---
phase: 88-frame-profile-and-mode
plan: 03
subsystem: companion-console
tags: [console, route, audit, access-matrix, calibration, i18n]

requires: [88-01]
provides:
  - POST /fleet/frames/<d_ or p_ id>/profile (companion/console/profile.py) — admin-only, CSRF, closed field list, one frame.profile audit row per effective change, "Profile changed" toast
  - companion.console.profile.shows_photos(profile, root, state_path) / frame_config(root, state_path) — whether a frame draws photos (Both reads device_config display_mode)
  - FleetRow.frame_profile (trailing, default "plane") filled for live and pending rows
  - Calibration screen refused for a photo frame (Console dialog "calibration.refused_photo"; Prepare/Reset step code "held_photo")
affects: [88-04, 88-09, 88-10, 90]

key-files:
  created:
    - companion/console/profile.py
    - companion/i18n_fr/frame_profile_console.py
    - companion/test_console_profile.py
  modified:
    - companion/console/routes.py
    - companion/console/pairing.py
    - companion/pages/fleet_page.py
    - companion/console/calibration.py
    - companion/console/prepare_calibration.py
    - companion/pages/prepare_calibration_step.py
    - companion/static/frame-prep/calibration-step.js
    - companion/i18n_fr/frame_calibration.py
    - companion/test_console_calibration.py
    - companion/test_prepare_calibration_routes.py
    - companion/browser/test_browser_frame_prep_calibration_step.py
    - companion/test_route_table.py
    - companion/testdata/render_baseline.json
    - test-support/companion_render_snapshot.py
    - test-support/matrix_rows_lifecycle.py

key-decisions:
  - "Pending frame label in the toast is its MAC, as the pending frame's page title shows it"
  - "Failed requests (unknown value, extra/repeated/missing field) are audited with the resolved target type (device or pending), after the frame lookup"
  - "The photo check is one shared helper (console/profile.shows_photos), used by the profile route's calibration guard and both calibration-start paths"
  - "Prepare/Reset calibration step answers 409 {error: held_photo}; the step script shows it like the other hold notices, worded by frame_calibration.refused_photo"

requirements-completed: [PROF-01]

duration: ~35min
completed: 2026-12-19
---

# Phase 88 Plan 03: Change a profile from the Console Summary

**Admin-only, CSRF-checked, audited POST that changes a live or pending frame's profile without touching its configuration or history; every Fleet row carries its profile; the calibration screen and photos never meet.**

## Accomplishments
- `companion/console/profile.py`: `handle_profile` — id shape check (`DEVICE_ID_RE` or `PENDING_ID_RE`) before lookup; pending accepted only with status pending (retired ⇒ "Frame not found"); closed field list `{profile, csrf_token}`, repeated names refused; value outside `PROFILES` ⇒ "Action failed" + failed audit row; calibration guard (record active and the new value would draw photos ⇒ "Profile not changed" flash, nothing written); `set_profile` writes the meta row + one audit row; stored value ⇒ redirect, no toast. Live frames return to `/fleet?frame=<id>&tab=settings`, pending to `/fleet?frame=<p_id>`.
- `FleetRow.frame_profile` filled in `pairing.build_view` from one read-only `fleet_profiles` query (`{}` on any error); retired rows keep "plane".
- Route table, access matrix (ROWS + SAMPLES), and render baseline updated: the baseline diff is exactly one new `unauthenticated` key `POST /fleet/frames/d_00000000/profile`.
- Calibration start refused for a photo frame in the Console (`calibration.refused_photo`, title "Calibration screen not shown", EN/FR) and in the Prepare/Reset step (`held_photo`).

## Task Commits
1. **Task 1: Admin-only audited profile route and FleetRow.frame_profile** — `a5be249`
2. **Task 2: Calibration screen refused for a frame that shows photos** — `00c6966`

## Verification run
- `companion/test_console_profile.py` (27, including `test_profile_change_keeps_settings`, `test_pending_frame_profile_change`, `test_photo_refused_while_calibrating`), access matrix, route table, render baseline, i18n, fleet page, lifecycle: 3589 passed
- Task 2 set (`test_console_calibration.py`, `test_prepare_calibration_routes.py`, `test_prepare_calibration_step.py`, i18n, baseline, profile): 218 passed
- Browser (real Chromium): frame-prep calibration, frame-reset calibration, console calibration: 159 passed; held-notice test incl. `held_photo`: 4 passed
- Whole companion suite without browser dir: 11882 passed, 15 skipped (Chromium-launch skips from an unset PLAYWRIGHT_BROWSERS_PATH in that run, and a root-euid skip)
- `ruff check .`, `python3 -m mypy` (353 files), `check_function_size.py check --max 80 …` (none over 80), `check_comment_history.py check`: clean

## Deviations from Plan
- **[Rule 2 - Missing functionality] Prepare/Reset step wording:** refusing `_start` in `prepare_calibration.py` needed a code the step script can show; added `held_photo` to the script's `HOLD_NOTICES`, a `calibration_held_photo` text in `companion/pages/prepare_calibration_step.py` (same message id `frame_calibration.refused_photo`), and extended the browser held-notice test. Files not in the plan's list: `prepare_calibration_step.py`, `calibration-step.js`, `test_prepare_calibration_routes.py`, `test_browser_frame_prep_calibration_step.py`.
- **FleetRow fill location:** profiles are applied in `build_view` (one `_replace` pass over live and pending rows) rather than inside `_device_rows` / `_pending_rows`; same result, no signature change.
- **Audit target type of a failed request** is the resolved one ("pending" for a `p_` id) rather than always "device".

## Issues Encountered
None outstanding.

## Next Phase Readiness
Plan 04 can draw the Profile row from `FleetRow.frame_profile` and post `profile=<value>` to `/fleet/frames/<id>/profile` (CSRF form). `console_profile.shows_photos` is reusable wherever "does this frame draw photos" is needed.
