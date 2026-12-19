---
phase: 88-frame-profile-and-mode
plan: 06
subsystem: companion
tags: [access, navigation, wizard, photo-frame]

requires: [88-01]
provides:
  - companion/photo_gate.py — PLANE_ONLY_PAGE_KEYS (13 GETs), PLANE_ONLY_ACTION_KEYS (15 POSTs), refusal(handler, route, device), home_of(device)
  - device dispatch closes a photo frame's plane-only pages (303 Home) and writes (303 Home, nothing read or written) for every principal
  - POST /settings on a photo frame keeps only the Console's device scope (wake interval, image refresh, LED)
  - nav._personal_routes keeps Home alone for a photo frame (sidebar, phone bar and space destinations share it)
  - wizard steps.State.photo, steps.PLANE_STEP_KEYS, previous_route/next_route(key, photo=False)
affects: [88-07, 91, 93]

tech-stack:
  added: []
  patterns:
    - "One server-side gate on (method, matcher) keys after device resolution, before the handler and before fast check-in arming"

key-files:
  created:
    - companion/photo_gate.py
    - companion/test_photo_frame_access.py
    - companion/test_photo_frame_nav.py
    - companion/browser/test_browser_photo_frame_nav.py
    - companion/test_photo_frame_wizard.py
  modified:
    - companion/device_dispatch.py
    - companion/app.py
    - companion/ui/nav.py
    - companion/wizard/steps.py
    - companion/wizard/flow.py
    - companion/wizard/frame_name.py
    - companion/wizard/place.py
    - companion/wizard/choices.py

key-decisions:
  - "The gate runs before fast check-in arming, so a refused request does not wake the frame either"
  - "The wizard does not note a plane step on the frame's screen for a photo frame (open_wizard notes the step before the page handler runs)"
  - "Illustration GET (served images) stays open; only the illustration replace POST is closed"

requirements-completed: [PROF-02, PROF-04]

duration: ~60min
completed: 2026-12-19
---

# Phase 88 Plan 06: Photo frame companion gate, navigation and wizard Summary

**A frame that shows photos has its plane-only pages and writes closed on the server for every principal, lists only Home in its navigation (EN/FR), and its getting-started wizard goes name → frame name → ready; nobody sees or can force a mode switch; Plane and Both frames are unchanged**

## Performance
- **Tasks:** 3 of 3
- **Files:** 5 created, 8 modified

## Accomplishments
- `companion/photo_gate.py`: GET Flights, Airlines, Manage airlines, Place, `/settings` and all eight Style views; POST Place, rules add/delete, calendar connect/disconnect, the nine airline admin POSTs and the illustration replace POST. `refusal()` answers a 303 to the frame's own Home only when `device_scope.photo_mode(device)`; wired in `_dispatch_for_device` after the switch redirect.
- `_handle_settings_post`: a photo frame's display or whole-page save is a 303 to Home with nothing saved; `scope=device` from the Console saves as before.
- `nav._personal_routes`: one filter, so phone bar = Home + Account (user) or Home + More (admin), sidebar = Home (· Console link) · Account.
- Wizard: plane steps count as done for a photo frame; Continue from frame name goes to ready, Back from ready to frame name; place/style/colour GET and POST answer `/start` with nothing saved and no step noted.

## Task Commits
1. **Task 1: server-side gate + forged-mode proof** — `46d5195`
2. **Task 2: navigation Home only** — `fc51bd6`
3. **Task 3: wizard skips plane steps** — `2653b8a`

## Verification run
- `companion/test_photo_frame_access.py` (incl. forged `display_mode` matrix: 3 frames × 2 roles × 5 routes, byte-identical device_config.json) + `test_access_matrix.py` + `test_route_table.py`: 3660 passed
- `test_photo_frame_nav.py` + browser `test_browser_photo_frame_nav.py` (390px and 320px, not skipped) + `test_nav_spaces.py` + `test_nav_personal_console.py` + `test_suite_guards.py`: 950 passed
- `test_photo_frame_wizard.py` + existing wizard tests (flow, frame name, place, choices): 70 passed
- Full companion suite without browser tests (`-n auto`, after all three tasks): 12134 passed, 3 skipped (root permission-bit skips)
- Browser tests for navigation, the console link, the More panel, the tab bar and the wizard (9 files incl. the new one): 176 passed. The whole browser suite in one run did not finish inside a 30-minute limit here and was stopped; it was not run in full
- `ruff check .`, `python3 -m mypy` (353 files), function-size gate (none over 80), `check_comment_history.py check`: clean

## Deviations from Plan
- **[Rule 2 - Missing critical] Wizard step note:** `flow.open_wizard` records the opened step for the frame's screen before the page handler runs, so the place/style/colour redirect alone would still have written `wizard.json`'s step. `_note_step` now skips a plane step for a photo frame, so those requests write nothing.
- **Test shape:** the illustration replace POST is covered by the closed-key consistency test, not over HTTP (a plain form post to it is refused 403 by its upload check before dispatch). Byte comparisons of the frame directory leave out `history.db*` and the fast check-in window file, which other visits arm.
- The plan's "`/frame/name` reachable" check holds for owner and admin; a co-manager gets 404 there as before (owner-only route), so the test covers it for those two.

## Issues Encountered
None outstanding.

## Known follow-ups (not in this plan)
- The wizard's ready page still shows the plane preview picture for a photo frame; the wizard's real photo path is phase 93.
- Home of a photo frame (B2 empty card) is plan 07.

## Next Phase Readiness
Plan 07 can render the photo Home knowing every other personal page is closed and the navigation lists Home alone.
