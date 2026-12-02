---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 07
subsystem: docs
tags: [documentation, architecture, runbook, mypy, rollout, diagnostics]
requires:
  - phase: 72-01 to 72-06, 72-08
    provides: the modules, schema step, nightly prune, admin block, plain note, /frame-data page, Caddy access-log filter
provides:
  - ARCHITECTURE.md record of the X-Diag path, history.db step 3 (user_version 3), the three companion surfaces and the filtered access log
  - deploy/README.md runbook lines for the diagnostics clean-up and the filtered device access log
  - nine more modules under mypy (three of them also strict)
  - 72-ROLLOUT.md, the no-deploy note with the owner's steps, gates and hand-overs
affects: [phase-73, phase-74, phase-75, phase-77]
status: complete
actuals:
  tokens: 8300     # chars/4 over the realized diff (33251 chars, git diff 6e4f2b81..2662e301), the summary excluded
  tasks: 2
  commits: 2
plan_head_before: 6e4f2b815ecc6c1e17231c477f2e642ae75a7269
plan_head_after: 2662e301aee751f8e82bd394df40b7dfb2d339f9
key-files:
  created:
    - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-ROLLOUT.md
  modified:
    - ARCHITECTURE.md
    - deploy/README.md
    - pyproject.toml
key-decisions:
  - "ARCHITECTURE.md and the runbook describe the access log as filtered (the format filter in deploy/Caddyfile deletes X-Diag and X-Wake-Stats), and say the filter reaches the host with the deploy, not before"
  - "All nine new modules went into the mypy file list, not only the three server ones: the six companion modules (diag_view, diag_plain, frame_data, pages/diag_card, pages/home_diag_note, pages/frame_data_page) are clean under the global settings"
requirements-completed: [DIAG-01, DIAG-03, DIAG-04]
---

# Phase 72 Plan 07: Documentation, type-check list and rollout note Summary

The architecture record and the deploy runbook now match the code of the whole phase, nine more modules are type-checked, and `72-ROLLOUT.md` says in one place that nothing is deployed, why, what a deploy changes, what the owner does after the Phase 47.1 gate and what Phases 73, 74, 75 and 77 inherit.

## What was built

- **Task 1, 02ae8369.** `ARCHITECTURE.md`: the display-request step names `X-Diag` beside `X-Wake-Stats` (separate, counters and codes only, 256-byte cap, whole-header drop and count, no firmware sends it yet); the module map gains `server/diag_report.py`, `server/history_diag.py`, `server/diag_codes.py` and the compiled agreement test; the retention bullet says the nightly job also clears diagnostic data older than 90 days; a paragraph after the companion list names the Diagnostics block, the Home note and `/frame-data` with their modules and `COMPLIANCE.md` as the written record; the Caddy paragraph says the access log still records the connecting address but its format filter deletes the two telemetry headers once the deploy carrying it has happened, and that the log is rolled by size; the "who writes what" paragraph and the `history.db` row of the state table list the diagnostic columns, `device_events`, the `diag_dropped` counter and the 90-day clean-up; the migrations paragraph describes step 3 (additive, so the previous release runs on a migrated file) and says the next step is step 4; both statements of the old version are now `user_version` 3. No plan or phase identifiers in the file. `deploy/README.md`: a bullet in "History maintenance" for the 90-day diagnostics clean-up (never a battery reading, also on the live frame's file while its roll-up waits for the cut-off, readers already hide older data), the per-file `diagnostics would_clear_rows=... would_delete_events=...` line in the dry run and `diagnostics cleared_rows=... events_deleted=...` the next morning, the unit-table row, and a paragraph under "Battery history source" on the filtered device access log. The pinned runbook order is untouched. `pyproject.toml`: `server/diag_report.py`, `server/history_diag.py`, `server/diag_codes.py` in `files` and in the strict override list, and the six companion modules in `files` (global settings only).
- **Task 2, 2662e301.** `72-ROLLOUT.md` with the eight planned sections: status and the Phase 47.1 gate; what any release containing the phase changes (history file migrated to step 3 by whichever process opens it first, so a companion-only deploy also migrates the live frame's file; the Caddy filter ships with it); why the previous release still runs, with the tests by name; order (server before any firmware sends the header); the owner's steps after the gate, including the migration report and the nightly timer; hand-over gates before the first frame leaves home (deploy first, then the owner's review of the page in both languages and the `COMPLIANCE.md` draft); hand-overs to Phases 73, 74, 75 and 77; the checks that were run.

## Verification (real outputs)

- `server/.venv/bin/mypy`: Success, no issues found in 83 source files (74 before). Each of the nine modules was also checked alone first: strict flags on the three server modules, global settings on the six companion modules, all clean, so no annotation had to change.
- `pytest deploy/tests/test_docs.py deploy/tests/test_units.py`: 57 passed, 5 skipped (`systemd-analyze` not on PATH). `pytest deploy/tests/test_caddyfile.py`: 20 passed.
- `ruff check .`: All checks passed. `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4141 functions scanned, none over 80. `scripts/check_comment_history.py check` and `scripts/check_spdx_headers.py check`: exit 0.
- Core test group (`SKYPANE_COVERAGE=off SKYPANE_TEST_GROUP=core ./scripts/run-all-tests.sh -q -rf`) on the tip: 167 failed, 13783 passed, 8 skipped. Same group on a clean checkout of `ec7d235a` (the commit before the phase, as a detached worktree in the scratchpad, removed afterwards): 166 failed, 13373 passed, 8 skipped. The 166 failing ids are identical (`comm` of the sorted id lists: nothing only at base). The one extra id on the tip is `server/test_history_maintenance.py::test_concurrent_writer_loses_no_row_and_never_waits_over_a_second` (a Phase 71 timing assertion, writer wait under one second): it passed in 8 of 8 serial runs on the tip and 8 of 8 on the base, so it is a load flake of the parallel run (see deviation 3).
- Guards: `git diff --quiet HEAD -- .github deploy/deploy.sh deploy/activate.sh deploy/skypane-history-maintenance.service deploy/skypane-history-maintenance.timer stub-server/measured_fields_freeze.json deploy/Caddyfile stub-server` exits 0 for this plan; over the whole phase (`ec7d235a..HEAD`) workflows, deploy scripts, both units and the freeze file and its test are unchanged, and the only changes in `deploy/` and `stub-server/` outside tests are the Caddyfile filter (72-08) and the six-line `byos_server.py` change (72-01).
- Acceptance greps: `history_diag` in `ARCHITECTURE.md` 1 line; `user_version. 2` 0; `clears diagnostic data` in `deploy/README.md` 1; `diag_report` in `pyproject.toml` 2; `Phase 47.1` in the rollout note 6, `workflow` 5; host or hardware-address pattern 0; `scripts/exposure_scan.py tree` reports nothing for the four files this plan touched (it reports e-mail-like strings in three older test-support files, unchanged by this phase).
- Not run: the coverage floor of `./scripts/run-all-tests.sh` (macOS has 166 known failures; run on CI or a Linux image) and the browser group (no browser test or companion page is touched here).

## Deviations from Plan

**1. [Instruction change, applied] Access log.** The plan wrote that the access log records the telemetry headers. Since 72-08 the Caddyfile filters them out, so `ARCHITECTURE.md`, the runbook and the rollout note say the filter ships with the post-gate deploy and the headers are not recorded after it. The plan's guard on `deploy/Caddyfile` was applied as "do not edit it here" (it is unchanged by this plan).

**2. [Instruction change, applied] mypy list extended to the companion modules.** The plan asked for the two companion modules `diag_view` and `diag_plain` only if clean; on instruction all six new companion modules were tried and all are clean, so all six are in `files`. None is in the strict override (the companion modules are not in it).

**3. [Process] Test comparison.** The base comparison used a temporary detached worktree of `ec7d235a` under the scratchpad (removed after the run), with the branch's venv interpreter; the working branch was never switched. The macOS failures are identical on both sides; the single extra failing id is the load flake above and was not edited, skipped or deleted. Run it on a quiet host before the deploy.

**4. [Scope] Extra runbook paragraph.** The plan listed only the History maintenance edits for `deploy/README.md`; a short paragraph on the filtered device access log was added under "Battery history source" because the instruction requires the runbook to say it, and the existing sentence there called the access log an operational record.

**5. [Process] Branch-namespace guard not applied.** The orchestrator dispatched this run onto the named branch `phase-72-07-docs-rollout`; the protected-branch and detached-HEAD checks held. No `state.*`, `roadmap` or `requirements` command was run (the orchestrator owns shared workstream state); `requirements-completed: [DIAG-01, DIAG-03, DIAG-04]` is recorded above.

## Auth gates

None.

## Leftovers for the owner

- No deploy was done and none may happen before the Phase 47.1 gate or the owner's written release (`72-ROLLOUT.md` section 1).
- Review of `/frame-data` in both languages and of the `COMPLIANCE.md` draft before the first frame leaves home (D-04).
- Open points, all in section 6 of the rollout note: journald retention of the device server's own log, confirming the datacenter, the pulled-copy retention figure, the archive disclosure (D-06), an end date for the hourly summary, and whether duplicate `X-Diag` headers should be refused instead of taking the first.
- Enable the nightly maintenance timer of Phase 71 (deletion at 90 days depends on it; readers hide older data regardless).
- Links to `/frame-data` from the identity label (Phase 74) and the wizard (Phase 77).

## Known Stubs

None.

## Threat Flags

None. The plan adds documentation and a type-check list only; T-72-31 (no host, address, hardware identifier or secret: grep gate and exposure scan clean), T-72-32 (no workflow, deploy script, unit or freeze file edited: guard exits 0, the gate is stated first) and T-72-33 (statements checked against the code and the earlier summaries; mypy and docs tests green) are mitigated as listed.

## Self-Check: PASSED

- FOUND: ARCHITECTURE.md, deploy/README.md, pyproject.toml (modified), 72-ROLLOUT.md
- FOUND commits: 02ae8369, 2662e301 (ancestors of HEAD)
