---
phase: 88-frame-profile-and-mode
plan: 09
subsystem: companion
tags: [console, prepare, frame-profile, app-js, i18n, browser-tests]

requires:
  - phase: 88-01
    provides: server.frame_profile (PROFILES), companion.frame_profile_text
  - phase: 88-02
    provides: fleet_ops.prepare_commit(profile=...)
provides:
  - console/prepare.py PROFILE_FIELD, PREPARE_COMMIT_REQUIRED, PREPARE_COMMIT_FIELDS, PROFILE_REFUSED; 400 {"error":"profile"} for a missing/unknown profile, before any database work
  - prepare_page.PROFILE_ID, profile_field_html(disabled), type_step_html(..., with_profile=False)
  - app.js profile gating, summary line, commit field, next-frame reset, profile refusal text
  - test-support/frame_prep_browser_support.py TEST_PROFILE, choose_profile(page, profile), press_continue(page, profile="plane"), next_frame(page, profile)
affects: [88-10]

tech-stack:
  added: []
  patterns:
    - "Prepare-only field: allowed by the names check, then required on its own so the refusal has its own word"
    - "Commit post reads the refusal body's `error` word (postNamed) without trusting any other field"

key-files:
  created:
    - companion/browser/test_browser_frame_prep_profile.py
  modified:
    - companion/console/prepare.py
    - companion/pages/prepare_page.py
    - companion/i18n_fr/admin_prepare.py
    - companion/static/frame-prep/app.js
    - test-support/frame_prep_browser_support.py
    - companion/test_prepare_routes.py, test_reset_routes.py, test_prepare_page.py, test_reset_page.py, test_console_prepare.py, test_prepare_calibration_routes.py, test_prepare_status.py, test_i18n.py
    - companion/browser/test_browser_frame_prep_{batch,calibration,calibration_photo,calibration_step,flow,no_secret,page,selftest,states,tracer}.py

key-decisions:
  - "COMMIT_REQUIRED / COMMIT_FIELDS (shared with reset.py) unchanged; a profile posted to /fleet/reset/commit is refused as an unknown field (400 invalid_request)"
  - "Prepare the next frame now reopens step 1 (Prepare page only); the reset page keeps going straight back to step 2"
  - "Profile options carry data-short (the plain name) for the collapsed line; the Both option text keeps the early-testers qualifier"

requirements-completed: [PROF-01, PROF-04]

duration: ~70min
completed: 2026-12-19
---

# Phase 88 Plan 09: Profile at preparation Summary

**Every frame prepared now gets a profile someone clicked: a required "Profile" select in Prepare step 1 (Choose… / Photo / Plane / Both – early testers only, no default), sent with the commit, refused by the route when missing and stored through `prepare_commit(profile=...)`; Factory reset is unchanged and keeps the stored profile.**

## Accomplishments
- Route: `_commit_answer` parses with `PREPARE_COMMIT_FIELDS`; missing or unknown profile → `400 {"error": "profile"}` (counted by the throttle) before any write; valid profile passed to `fleet_ops.prepare_commit`.
- Page: `select#prepare-profile[name=profile][required]` after Release, above Continue, first option `value="" selected disabled` "Choose…"; disabled with the pickers; new help sentence for Prepare (and its noscript listing); Reset keeps its own help and has no field. New ids `admin_prepare.step_type_help_profile`, `profile_placeholder`, `summary_type_profile`, `profile_refused` (EN + FR per UI-SPEC); label reuses `frame_profile.row_name`.
- Script: Continue disabled until a profile is chosen; collapsed line "Setup · 13.3 in frame (EE02), Plane, version 1.2.2" (FR « Configuration · Cadre 13,3 pouces (EE02), Avion, … »); Back keeps the choice; commit sends `profile`; next frame resets to Choose… and reopens step 1; a 400 `profile` answer shows "Not prepared" + "Choose the frame's profile, then try again.". `textContent` only, innerHTML count still 0.

## Task Commits
1. **Task 1: route requires the profile; select; HTTP callers send it** — `3c0db33`
2. **Task 2: script gating/summary/payload/next frame/refusal; browser helper and flows** — `1c8b367`

## Verification run
- Task 1 set (prepare/reset routes and pages, console_prepare, calibration routes, status, access matrix, i18n): 3946 passed. New: 400 for none/""/x/"Plane"/"photo " with nothing written and no frame.prepare row; 200 stores photo/plane/both and names it in the audit detail; reset keeps the stored profile and refuses a posted one; select markup/order/texts EN+FR, no pre-selection, disabled without address, help + noscript sentence, script texts; reset page has no field.
- `SKYPANE_REQUIRE_BROWSER=1` every `companion/browser/test_browser_frame_prep_*.py` + `test_browser_frame_reset*.py` + `test-support/test_frame_prep_leak_scan.py` + `test_console_prepare.py` + `test_reset_page.py`: 1166 passed (covers the whole `-k frame_prep` selection, 965 tests). New `test_browser_frame_prep_profile.py`: 11 passed.
- `ruff check .`, `python3 -m mypy` (353 files), function-size gate, comment-history guard, render baseline, suite guards: clean.
- Acceptance one-liner (`'profile' not in reset.COMMIT_FIELDS and 'profile' in prepare.PREPARE_COMMIT_REQUIRED`): ok.

## Deviations from Plan
- **[Rule 3 - Blocking] Next-frame ripple**: because "Prepare the next frame" now reopens step 1, the existing flows that pressed it and expected step 2 (batch, calibration, calibration_photo, no_secret, selftest ×5, states, tracer) use a new `fp.next_frame(page)` helper (click, wait idle, choose a profile and Continue when step 1 shows). `test_back_to_step_two_keeps_only_the_type_and_release` now also asserts step 1 opens with no profile and Continue disabled before continuing; `test_no_network_inputs_the_page_has_only_the_two_selects` renamed `..._only_its_three_selects` with `prepare-profile` in the expected list.
- **[Rule 3 - Blocking] i18n**: `admin_prepare.summary_type_profile` ("%s, %s, version %s") is identical in French; added to the same-in-French lists of `test_i18n.py`, `test_prepare_page.py` and `test_console_prepare.py`.
- **app.js**: a `postNamed` variant of `post` (used for the commit only) reads the refusal's `error` word into `HttpError.reason`/`StepError.reason`, so the refusal text can be chosen; other posts are unchanged.
- `test-support/matrix_rows_pairing.py` and `test-support/frame_prep_leak_scan.py` unchanged (the matrix row stays admin-only; the leak scan drives the page through the helper and passed).
- The "Choose…" option is `disabled` but not `hidden` after a choice (the plan's markup; UI-SPEC mentioned hiding it).

## Issues Encountered
None outstanding. Between the two task commits the Prepare browser flows would not have committed (server required the profile before the script sent it); both commits are pushed together.
