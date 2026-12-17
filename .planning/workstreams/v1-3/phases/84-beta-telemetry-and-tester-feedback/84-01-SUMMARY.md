---
phase: 84-beta-telemetry-and-tester-feedback
plan: 01
subsystem: database
tags: [sqlite, fleet-db, feedback, retention, account-deletion]

requires: []
provides:
  - "fleet.db schema 8: tables feedback, feedback_prompts; indexes feedback_created, feedback_user"
  - "server/feedback.py store: check_message/normalise_message, add (5/person/24 h, 200 global/24 h, in BEGIN IMMEDIATE), get, list_page, all_kept, count_unread, frames_with_feedback, mark_opened/set_done/reopen/mark_unread, dismiss_prompt/prompt_done, count_expired, prune"
  - "Feedback and invitation dismissals erased with their author in delete_user_guarded"
  - "Nightly 365-day prune in history_maintenance.run"
affects: [84-02, 84-03, 84-04, 84-05, 84-06, 84-07, 84-08]

tech-stack:
  added: []
  patterns:
    - "Readers filter created_at >= now - retention, so a missed prune changes nothing visible"
    - "Status moves via one _transition helper: False only for an unknown or expired id"

key-files:
  created:
    - server/feedback.py
    - server/test_fleet_schema8.py
    - server/test_feedback_store.py
  modified:
    - server/fleet_db_migrations.py
    - server/fleet_db.py
    - server/history_maintenance.py
    - pyproject.toml
    - deploy/README.md
    - server/test_account_deletion.py
    - server/test_history_maintenance.py
    - server/test_fleet_schema4.py
    - server/test_fleet_schema5.py
    - server/test_fleet_claim_and_names.py
    - server/test_sqlite_migrations.py
    - server/test_audit_redaction.py
    - server/test_frame_calibration.py
    - deploy/tests/test_backup.py

key-decisions:
  - "add() validates the message itself and raises InvalidMessage(error word) so no caller can store an unnormalised text"
  - "All status moves take `now` and ignore rows past the retention"
  - "The nightly prune never creates or migrates fleet.db: readiness is checked read-only; a missing, unreadable, older or newer file prints `feedback pruned=0` and does not fail the run (keeps the existing contract that fleet.db never stops the roll-up)"

patterns-established:
  - "feedback.count_expired + prune: dry-run count and real delete share one cutoff"

requirements-completed: [FBK-01, FBK-02, FBK-03]

duration: 35min
completed: 2026-12-17
---

# Phase 84 Plan 01: Feedback store Summary

**fleet.db schema 8 with a typed feedback store (message rules, per-person and global daily limits, status moves, invitation dismissals), erased with its author and pruned after 365 days**

## Performance

- **Duration:** ~35 min
- **Completed:** 2026-12-17T12:52Z
- **Tasks:** 3
- **Files modified:** 17

## Accomplishments
- Schema step 8 (`feedback-and-prompts`, impact `creates-tables:feedback,feedback_prompts,indexes:2`), expand-only, idempotent; a schema 9 file is refused.
- `server/feedback.py` with constants `FEEDBACK_RETENTION_DAYS=365`, `MAX_MESSAGE_CHARS=1000`, `PER_DAY=5`, `GLOBAL_PER_DAY=200`, `PAGE_SIZE=50`; added to the mypy list.
- `delete_user_guarded` deletes feedback and feedback_prompts rows before the user row (self and Console paths).
- `history_maintenance.run` prints `feedback pruned=N` / `feedback would-prune=N` before the `done` line; a sqlite error during the prune prints `feedback failed error=<Class>` and counts as one failure.
- deploy/README.md: "Schema v8 and rollback" (not rollback-safe; pre-migration backup is the way back).

## Task Commits

1. **Task 1: schema step 8** - `6b60677` (feat)
2. **Task 2: feedback store** - `5f537c9` (feat)
3. **Task 3: deletion and nightly prune** - `a8ea962` (feat)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Tests pinned to schema 7 updated to 8**
- Files: server/test_fleet_schema4.py, test_fleet_schema5.py, test_fleet_claim_and_names.py, test_sqlite_migrations.py (incl. FLEET_TABLES, pending-step lists, "newer" probes moved from 8 to 9), test_audit_redaction.py, test_frame_calibration.py, deploy/tests/test_backup.py.
- Committed with Task 1.

**2. [Rule 1 - Bug avoided] Prune readiness is read-only and tolerant of an unreadable fleet.db**
- The plan said to open with `fleet_db.connect(create=False)`, which migrates. The job now checks the version through `connect_readonly` first so it never migrates fleet.db, and an unreadable fleet.db counts as `pruned=0`; the existing test `test_a_missing_or_unreadable_fleet_db_stops_no_file` requires exit 0 in that case.

**3. Additions:** `InvalidMessage` exception and `count_expired()` (dry-run count) in feedback.py; `normalise_message` and `check_message` both exist (the behaviour list named one, the action the other).

## Verification

- `pytest server/test_fleet_schema*.py server/test_sqlite_migrations.py server/test_audit_redaction.py server/test_fleet_claim_and_names.py server/test_frame_calibration.py deploy/tests/test_backup.py` — 217 passed.
- `pytest server/test_feedback_store.py server/test_account_deletion.py server/test_history_maintenance.py server/test_fleet_schema8.py` — 93 passed.
- Every test file referencing deletion or history maintenance (companion console delete/export, deploy activate/deploy/docs/units, history readers/export/archive/retention) — 328 passed.
- `ruff check .`, `mypy` (102 files), `check_function_size.py check --max 80 ...`, `check_comment_history.py check` — all clean.
- `deploy/skypane-history-maintenance.service` has `ReadWritePaths=/opt/skypane/state`, which covers fleet.db; no unit change needed.

## Next Phase Readiness
- Plans 02-08 can build on `server.feedback`. The state_json allow-list builder and its no-leak test remain for plan 05 (the store only stores the caller's string).
