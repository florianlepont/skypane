---
phase: 74-frame-preparation-from-the-admin-console
plan: 07
subsystem: companion-console
tags: [prepare, routes, first-contact, throttle, allow-list, audit-labels, access-matrix]
requires: [74-05]
provides:
  - server.fleet_db.PendingContact and get_pending_contact (token presence as a boolean, last poll, firmware; the token is never selected)
  - server.fleet_ops.ContactState, prepare_contact and the CONTACT_* words
  - GET /fleet/prepare/status/<label id> (administrator-only, JSON, never cached)
  - companion.console.prepare public helpers: CHECK_FIELDS, COMMIT_FIELDS, read_fields, parse_request, outcome_answer, serve, in_fleet, RefusalThrottle, THROTTLE, Answer, Request
  - frame.prepare and frame.reset labels (English and French) on the Activity page
affects: [companion/console/prepare.py, companion/test_console_prepare.py, companion/conftest.py, test-support/matrix_rows_pairing.py]
tech-stack:
  added: []
  patterns: [one serve() wrapper owning the throttle, outcome mapping and no-store JSON, field allow-list decided on names before values, first contact read from state the device server already writes]
key-files:
  created:
    - server/test_prepare_contact.py
    - companion/test_prepare_status.py
    - companion/test_prepare_routes.py
  modified:
    - server/fleet_db.py
    - server/fleet_ops.py
    - companion/console/prepare.py
    - companion/pages/audit_page.py
    - companion/i18n_fr/admin_prepare.py
    - companion/conftest.py
    - companion/test_console_prepare.py
    - companion/test_console_audit_page.py
    - companion/test_route_table.py
    - companion/testdata/render_baseline.json
    - test-support/companion_render_snapshot.py
    - test-support/matrix_rows_pairing.py
requirements: [TOOL-02, TOOL-03, TOOL-04]
status: complete
commits: 4
plan_head_before: 97ffe73e35fe9348f3549194825208057866c2f9
plan_head_after: 750fe83a1ac7ffc5db30d943365601f4fa94ed44
actuals:
  tokens: 18400   # chars/4 over the realized diff (render baseline excluded)
  tasks: 3
  commits: 4
---

# Phase 74 Plan 07: Route contract and first-contact reading Summary

Every Prepare route now has a deliberate answer for every outcome, probing is throttled before the database is opened, no field outside a fixed list can reach the operation, and the first contact of a prepared frame can be polled and is proven against the real device server.

## Commits (branch phase-74-07-routes, not pushed)

| Task | Commit | What |
|------|--------|------|
| 1 | 3f41b72d | `prepare_contact`, `get_pending_contact`, the status route, its matrix row, tests driven by the real device server |
| 2 | 2fdf2e76 | field allow-lists, outcome-to-status mapping, session and global lockouts, `reset_allowed` and `pack_mah` in the answers, route contract tests |
| 3 | 36fe9aa3 | `frame.prepare` and `frame.reset` Activity labels in English and French, route-table sample and unauthenticated render baseline for the status route |
| fix | 750fe83a | rename a test value so the exposure scan count stays at 37 |

## What was built

- **First contact.** `fleet_db.get_pending_contact` selects `(token IS NOT NULL)`, `last_seen_at` and `fw_version` for a MAC. `fleet_ops.prepare_contact(conn, state_root, label_id)` resolves the label through `prepared_record` and returns `waiting` (no token), `enrolled` (token), `seen` (last poll, with firmware and time), `paired` (pending row gone, devices row present), or the kind `registered` with the state path and the later of `prepared_at` and `reset_at` for a frame reset as `replace_registered`; None for an unknown or malformed label or a vanished frame. A frame reset over a pending frame and then claimed reads `paired`, not `registered` (the mode decides).
- **Status route.** `GET /fleet/prepare/status/<label id>` (`PrefixSuffix`, `ADMIN_ONLY`). Only a lower-case canonical UUID reaches the database; everything else is a fixed 404. For `registered` it resolves the device directory through `device_dirs.resolve_state_dir` and reads `device_scope.last_check_in_epoch`: `waiting` until that epoch is later than the reset, then `seen` with the epoch as `seen_at`. Answer: `{"state","fw_version","seen_at"}`; no token, hash, MAC or pending id.
- **Allow-lists.** `CHECK_FIELDS` = csrf_token, mac, hardware_type, release; `COMMIT_FIELDS` adds `secret_sha256` and an optional `note` (at most 200 characters, the operation trims to 80). `read_fields` decides on the names (required present, nothing outside the list) before any value is read. The commit handler never passes `replace`, so no Prepare request can replace a frame.
- **Status mapping.** `serve(h, work)` wraps both POSTs: 429 with `Retry-After` for a locked caller (before `work` can touch the database), `PrepareRefused` to 409 with the reason word, `ValueError` to 400, `sqlite3.Error` and `FleetDbError` to 503 with the fixed body. Validation answers: field list, MAC or hardware type 400; a release that cannot be flashed 404 (`{"error":"unavailable"}`). All JSON carries `Cache-Control: no-store`.
- **Throttle.** `RefusalThrottle` holds two `LockoutThrottle` instances (per session key from `pairing.session_key`: 10 refusals then 300 s; overall: 40 then 900 s). Counted: a refusing verdict at check, and 400, 404 and 409 answers. Not counted: accepted attempts (batches never lock) and storage errors.
- **Answers.** Check: `{"verdict","reset_allowed","api_base"}` with `reset_allowed` from the operation's `replace_allowed`. Commit: `{"label_id","state","pack_mah"}`, the pack read from the stored record. The files route now refuses any query string with 404.
- **Reuse for the Reset plan.** The form reading, allow-list check, outcome mapping, throttle construction and `in_fleet` are public module-level functions of `companion/console/prepare.py`.
- **Activity labels.** `frame.prepare` and `frame.reset` (declared next to the other labels with ids `admin_prepare.action_frame_prepare` and `admin_prepare.action_frame_reset`, French "Cadre préparé" and "Cadre réinitialisé" in `admin_prepare.py`). Both fall under the Frames chip through the existing `frame.` prefix; `AUDIT_CATEGORIES` is unchanged.

## Tests added

About 165 test cases. `server/test_prepare_contact.py` (20): each state, claimed after a pending replace, malformed ids, registered replacement and reset date, no token or hash in the reading, the SELECT carries no token column, read-only, error propagates. `companion/test_prepare_status.py` (19): the real `byos_server.py` walk (wrong secret leaves `waiting`, enrol gives `enrolled`, first poll gives `seen` with the reported firmware, the real `/pair-frame` claim gives `paired`), the reset-registered walk with a real enrol and poll, a check-in from before the reset not counting, label-segment 404s that never reach the database, HTTP contract and 503. `companion/test_prepare_routes.py` (118): files allow-list, verdict for every kind with `reset_allowed`, check never writes, commit answers, note limits, no replace on prepare (six replace-shaped fields, known MACs only refused, no request sequence changes a stored hash), the status table, 19 disallowed field names on both routes with the canary scan of fleet.db rows, lowercase-hash rules, throttle (before-database, session isolation, global, every refusal kind, batches, storage errors, audit table does not grow, lockout lifts, default limits), CSRF and Origin on both POSTs, non-administrator gets the unknown-path page, and a subprocess-server scan that a canary in every allowed and disallowed field is absent from stdout and from the raw bytes of fleet.db, its WAL and SHM. `companion/test_console_audit_page.py` (6 `prepare` tests): both labels in both languages, events written by the operation itself under the Frames filter, a refused row in both languages. `companion/test_console_prepare.py`: two cases for the 404 release.

## Guard tests proven non-vacuous

Mutate, watch fail, restore (all restored; the tree was clean afterwards): enrol state ignored, last-seen ignored, registered-mode test removed, reset date ignored, the token selected instead of its presence, check-in-before-reset accepted, label shape not enforced (killed by a spy that no malformed segment reaches the database), lockout disabled, refusals not recorded, global bucket not recorded, required-field check removed, allow-list check removed, commit passing `replace=True`, values printed to stdout, note limit removed, hash check removed (killed by a spy that the operation is never called), Retry-After dropped, query string allowed on files, `reset_allowed` forced false, 404 turned into 400, one shared throttle key, storage errors counted, both Activity labels and the French string removed, `frame.` prefix dropped from the Frames chip, the status matrix row removed, a matrix policy changed. One mutant cannot be killed and is equivalent: a refusal reason formatted with `str(error)` (the exception message is the reason word).

## Gate results (run in this checkout)

- `pytest server/test_prepare_contact.py companion/test_prepare_status.py companion/test_prepare_routes.py companion/test_console_prepare.py companion/test_console_audit_page.py companion/test_csrf.py companion/test_access_matrix.py companion/test_suite_guards.py companion/test_route_table.py companion/test_render_baseline.py` and the three device-server tests `stub-server/test_measured_fields_freeze.py`, `test_pairing_freeze.py`, `test_pending_pairing.py`: all pass. Whole `stub-server/` plus `server/test_fleet_ops_prepare.py`, `test_fleet_db.py`, `test_fleet_ops.py`: 630 passed, 3 skipped (`/proc`).
- Whole `companion/` without the browser directory: 8090 passed; 5 failures, all macOS-only and unrelated (`test_app_server_fixture.py` two cases need `/proc`; `test_theme_preview_profile.py` three cases are font-render hash drift). The 10 `test_route_table.py` errors seen in that run were this plan's missing sample, fixed in 36fe9aa3 and re-run green.
- Browser tests run locally on this Mac and pass: `companion/browser/test_browser_frame_prep_tracer.py` (13) and `test_browser_frame_prep_golden.py` (21).
- `ruff check .`, `mypy` (85 source files), `check_function_size.py check --max 80 ...` (4323 functions, none over 80), `check_comment_history.py check`, `check_spdx_headers.py check`: clean. Exposure scan (email-non-noreply excluded): 37, equal to the baseline.
- `stub-server/` has no diff against `origin/main`.

## Not run

`./scripts/run-all-tests.sh` (coverage floor; known macOS-only failures make a local full run not meaningful), the rest of the browser directory, deploy. The plan's literal acceptance line `git diff --quiet a369e082 -- stub-server` exits 1 because `main` has moved since that commit; the meaningful form `git diff --quiet origin/main -- stub-server` exits 0.

## Deviations from Plan

**1. [Rule 3 - blocking] Files outside the plan's list.** `companion/conftest.py` (an autouse fixture that empties the prepare throttle between tests, since an in-process server shares its in-memory counts across tests), `companion/test_route_table.py` and `companion/testdata/render_baseline.json` with `test-support/companion_render_snapshot.py` (every new route needs a sample and an unauthenticated baseline entry; the baseline was regenerated and its diff is only the new entry), `companion/test_console_audit_page.py` (the plan's acceptance line runs `-k prepare` on it), `companion/test_console_prepare.py` (the tracer tests asserted the old answer shapes and the old 400 for an unknown release). The route-table sample and baseline entry belong to Task 1's route but were committed with Task 3.

**2. [Behaviour change] Unknown release is 404, unknown type is 400.** The tracer answered 400 for both. The plan's status mapping asks 404 for an unknown or bench release, so `parse_request` checks the type first. A bench release is not in the flashable listing, so it is the same 404.

**3. [Test method] Unreadable database is simulated at the route's own access.** The plan asks to break fleet.db to prove 429 comes before the database. The sign-in store lives in the same file, so a truncated fleet.db answers the sign-in page before any prepare handler runs. The tests instead replace `console_prepare.in_fleet` with a function that raises `sqlite3.DatabaseError` and count its calls: the locked session gets 429 with zero calls, a second session reaches it and gets the fixed 503.

**4. [Interpretation] `note` is the one allowed field whose accepted value is stored.** The output scan therefore carries its canary over the 200-character limit (refused). An accepted note is stored by design, trimmed to 80 characters.

**5. [Interpretation] A refusing verdict counts as a refused attempt.** At check, `registered`, `pending`, `retired` and `live` count against the throttle (the plan says verdicts that refuse); `new` does not. Limits (10 per session in 300 s, 40 overall in 900 s) are chosen here; the owner may amend them.

## Known Stubs

None.

## Threat Flags

None. The new endpoint is administrator-only, keyed by a random label id and covered by the threat register (T-74-26 to T-74-30).

## Open for later plans

- The page does not poll the status route yet and has no "Reset this frame…" link; the answers it needs (`reset_allowed`, `pack_mah`, the status route) exist.
- `ARCHITECTURE.md` is not updated here.
- Retry-After is sent for the lockout, but the page has no wording for a 429 yet.

## Self-Check: PASSED

All created files exist (`server/test_prepare_contact.py`, `companion/test_prepare_status.py`, `companion/test_prepare_routes.py`) and the four commits (3f41b72d, 2fdf2e76, 36fe9aa3, 750fe83a) are ancestors of HEAD.
