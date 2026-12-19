---
phase: 88-frame-profile-and-mode
plan: 02
subsystem: fleet-ops, companion-activity
tags: [fleet-ops, prepare, audit, activity, i18n]

requires: [88-01]
provides:
  - fleet_ops.prepare_commit(..., profile=None) — validated, stored as frame_profile:<mac> in the commit transaction, named in the frame.prepare audit detail; refused (ValueError) on a Reset, which keeps the stored profile
  - audit_page.profiles_from_detail(action, detail) + AuditEvent.profiles — normalised profile names of frame.prepare / frame.profile rows
  - Activity label "Profile changed" / « Profil modifié » for frame.profile and a "Profile" detail line on both row kinds
affects: [88-03, 88-09, 88-10]

key-files:
  created:
    - companion/test_audit_frame_profile.py
  modified:
    - server/fleet_ops.py
    - server/test_fleet_ops_prepare.py
    - companion/pages/audit_page.py
    - companion/console/lifecycle.py

key-decisions:
  - "The profile line uses the Activity detail's label/value pair (dt 'Profile' / dd 'Photo'; dd 'Plane → Photo' for a change) like every other detail line, so frame_profile.audit_prepare ('Profile: %s') is not used by this page"
  - "A frame.prepare detail without a profile key shows no line; any profile/old/new value outside PROFILES (null, missing, wrong type) reads as Plane"
  - "Profile validation in prepare_commit runs before the transaction, so an unknown profile or a profile with replace=True writes nothing (no meta, pending row or audit row)"

requirements-completed: [PROF-01]

duration: ~25min
completed: 2026-12-19
---

# Phase 88 Plan 02: Profile at preparation and in Activity Summary

**`prepare_commit` stores an optional, validated profile atomically with the preparation and its audit row; Activity names the profile on Frame prepared rows and on the new Profile changed rows, in English and French.**

## Accomplishments
- `server/fleet_ops.py`: keyword-only `profile: str | None = None` on `prepare_commit`; ValueError before any write for a value outside `frame_profile.PROFILES` or any profile with `replace=True`; `_commit_in_transaction` calls `frame_profile.write_profile` right after the `frame_prep:` meta row; `_reset_detail` adds `"profile"` only when given. `_prior_result` unchanged (an identical retry writes nothing). Without a profile, behaviour is unchanged.
- `companion/pages/audit_page.py`: `ACTION_LABELS["frame.profile"]` = `frame_profile_text.ACTION_CHANGED`; `profiles_from_detail` parses only the `profile` / `old` / `new` keys and normalises them; `_profile_items` adds one `audit-event__item--profile` line (label "Profile" / « Profil », value the name or "old → new"), escaped.
- `companion/console/lifecycle.py` `_event` fills `AuditEvent.profiles` (new trailing field, default None).

## Task Commits
1. **Task 1: prepare_commit stores an optional, validated profile** — `3abea38`
2. **Task 2: Activity names the profile** — `18fad5e`

## Verification run
- Task 1 verify set (`test_fleet_ops_prepare.py`, `test_fleet_ops.py`, `test_prepare_contact.py`, `test_fleet_claim_and_names.py`, `test_frame_calibration.py`): 168 passed (12 new test cases over 7 new tests); `server/test_import_boundaries.py`: 326 passed
- Task 2 verify set (`test_audit_frame_profile.py`, `test_console_audit_page.py`, `test_i18n.py`): 120 passed (15 new cases over 8 tests); every companion test touching lifecycle/audit plus suite guards: 6168 passed; browser Activity/audit tests (`companion/browser/*audit*`, `*activity*`, real Chromium): 53 passed
- `ruff check .`, `python3 -m mypy` (353 files), `check_function_size.py check --max 80 …` (none over 80), `check_comment_history.py check`: clean

## Deviations from Plan
- **[Rule 3 - Blocking] `companion/console/lifecycle.py` modified** (not in files_modified): Activity events are built there from audit rows, so the parsed profiles had to be passed through a new `AuditEvent.profiles` field, following the existing `checks` / `margins` pattern.
- **Wording shape:** the prepare row's detail is the label/value pair "Profile" → "Photo" (FR « Profil » → « Photo ») rather than the single string "Profile: Photo" from `frame_profile.audit_prepare`; every Activity detail is a dt/dd pair and a "Profile" label with "Profile: Photo" beside it would repeat the word. `frame_profile.audit_prepare` stays declared (unused here). If the literal "Profile: Photo" text is wanted, swap the dd for `AUDIT_PREPARE % name`.

## Issues Encountered
None outstanding.

## Next Phase Readiness
Plan 03's route can write `frame.profile` rows with `frame_profile.set_profile` and they appear under the Frames chip as "Profile changed". Plan 09 can pass `profile=` to `prepare_commit`; plan 10 can make it required.
