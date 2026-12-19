---
phase: 88-frame-profile-and-mode
plan: 10
subsystem: server
tags: [fleet-ops, prepare, frame-profile, tests]

requires:
  - phase: 88-02
    provides: prepare_commit(profile=...) validation and storage
  - phase: 88-09
    provides: the Prepare route always sends a profile
provides:
  - server/fleet_ops.prepare_commit refuses a preparation (replace False) without a known profile, before any write
affects: [88-verify]

key-files:
  modified:
    - server/fleet_ops.py
    - server/test_fleet_ops_prepare.py
    - server/test_prepare_contact.py
    - server/test_fleet_claim_and_names.py
    - companion/test_prepare_label.py
    - companion/test_prepare_page.py
    - companion/test_console_fleet_view.py
    - companion/test_console_audit_page.py
    - companion/browser/test_browser_console_pages.py
    - companion/browser/test_browser_frame_prep_progress.py
    - companion/browser/test_browser_frame_prep_progress_failure.py
    - companion/browser/test_browser_frame_prep_label.py
    - companion/browser/test_browser_frame_reset.py
    - test-support/console_phone_snapshot.py
    - test-support/console_sweep_support.py
    - test-support/frame_prep_calibration_support.py
    - test-support/console_screenshots.py

key-decisions:
  - "One validation line: `(profile is not None or not replace) and profile not in PROFILES` → the existing ValueError message; the Reset refusal of a profile is unchanged"
  - "Shared test helpers that forward **options (server/test_fleet_ops_prepare._commit, server/test_prepare_contact._prepare, server/test_fleet_claim_and_names._commit) add profile=\"plane\" with setdefault unless replace is set, so an explicit profile (or None) still reaches prepare_commit"

requirements-completed: [PROF-01]

duration: ~35min
completed: 2026-12-19
---

# Phase 88 Plan 10: prepare_commit requires a profile Summary

**D-02 now holds at the storage boundary: `fleet_ops.prepare_commit` refuses any preparation without a chosen profile before writing anything, while a Reset still takes none and keeps the stored profile.**

## Accomplishments
- `prepare_commit`: a preparation with no profile or an unknown one raises `ValueError("profile must be one of photo, plane, both")` in the validation block, before the transaction; docstring updated (a preparation must carry one, a Reset must not).
- Every direct non-Reset caller passes `profile="plane"` (the profile every frame had before this phase): 16 plain calls across tests and the four test-support seeders, plus the three `**options` helpers. Reset callers (`companion/console/reset.py`, `server/test_frame_calibration.py`, `companion/test_prepare_status.py` ×2, `server/test_prepare_contact.py` lines ~133/136, one `test_console_audit_page.py` call) are untouched; `companion/console/prepare.py` already passes the route's value; `companion/test_audit_frame_profile.py` already passed its profile.
- The plan-02 test "a preparation without a profile stores none" is replaced by `test_a_preparation_without_profile_is_refused_before_any_write` (through the helper with `profile=None` and through a direct call with no keyword): no pending row, no `frame_prep:` meta, no profile meta, no audit row, logical dump unchanged. The existing `test_a_reset_keeps_the_stored_profile_and_its_audit_row_names_none` covers the Reset path.

## Task Commits
1. **Task 1: every direct non-Reset caller passes a profile** — `6433886`
2. **Task 2: prepare_commit requires a profile for a preparation** — `7e9a97f`

## Verification run
- Task 1 verify set: 373 passed.
- `python3 -m pytest -q server/test_fleet_ops_prepare.py -k without_profile`: 1 passed.
- `server/` + prepare/reset/status/label/page/fleet-view/audit-page companion tests: 6674 passed, 3 skipped.
- Browser (SKYPANE_REQUIRE_BROWSER=1): console_pages, frame_prep_progress, frame_prep_progress_failure, frame_prep_label, frame_reset, frame_prep_flow: 196 passed; seeder users (console_sweep, console_phone_sweep, csv_menus, old_look, retours, frame_prep_calibration_photo, frame_prep_no_secret, frame_reset_calibration, test-support console_screenshots guard): 75 passed.
- Whole non-browser companion suite + test-support: 12788 passed, 3 skipped.
- `ruff check .`, `python3 -m mypy` (354 files), function-size gate, comment-history guard: clean.

## Deviations from Plan
- **[Rule 3 - Blocking] Two audit-detail assertions in Task 1:** `test_commit_registers_a_pending_frame_with_the_posted_hash_and_one_audit_row` and `test_audit_rows_carry_allow_listed_facts_and_no_secret` (server/test_fleet_ops_prepare.py) compared the exact preparation audit detail; with the helper now passing a profile, the detail names it, so both expectations gained `"profile": "plane"` / `"profile"`. The plan said no assertion changes in Task 1; these two follow directly from giving the helper a profile.
- In Task 1 the plan-02 "no profile" test passed `profile=None` explicitly so it kept its meaning until Task 2 replaced it.
- No caller outside the plan's list was found by the grep.

## Issues Encountered
None.
