---
phase: 85-global-audit-before-delivery
plan: 07
subsystem: docs
tags: [audit, docs, consistency-tests, firmware-triage]

requires:
  - phase: 85-global-audit-before-delivery
    provides: "sections/docs.md DOC-01..DOC-15, sections/firmware.md FW-01..FW-09, owner triage of 2026-12-18 (85-AUDIT.md)"
provides:
  - "Every DOC- row fixed in one docs change (PR number pending: #TBD-docs)"
  - "deploy/tests/test_docs.py: 15 doc-vs-code consistency tests deriving each value from the code, the deploy tree or the workflows"
  - "sections/firmware.md: every FW- row kept for v1.5 (D-08), no high or critical row, no firmware change"
affects: [85-08 tidiness and gate tightening, the code fix of CODE-16 (backup list)]

tech-stack:
  added: []
  patterns:
    - "A document value tied to code is checked by a test that imports the constant (schema versions, backup lists, hardware registry, migration step names) or parses the workflow, never a literal copied from the document"

key-files:
  created:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/85-07-SUMMARY.md
  modified:
    - ARCHITECTURE.md
    - deploy/README.md
    - README.md
    - SECURITY.md
    - CONTRIBUTING.md
    - COMPLIANCE.md
    - hardware/BOM.md
    - .claude/CLAUDE.md
    - deploy/tests/test_docs.py
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/docs.md
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/firmware.md

key-decisions:
  - "DOC-10: the stores table now states what the code does (the six newer per-frame files are not archived and show as drift). CODE-16 is still open; the new test ties the table to DEVICE_INCLUDE_FILES, so the CODE-16 fix must update the table in the same change."
  - "DOC-11: the wizard and gift frames are documented as they are on main today (ARCHITECTURE.md 'Getting-started wizard and gift frames', deploy/README.md 'Handing the frame over (gift frames)'), without waiting for Phase 77 to close."
  - "DOC-08: the schema rollback sections of deploy/README.md now run v2 to v8 in order, with new v6 and v7 sections; the retirement runbook keeps its schema 4 to 5 outputs and says which step still applies on today's state."
  - "FW-09 (medium) moved from 'to fix' to 'v1.5: D-08' as instructed: no FW- row is high or critical."
  - "No 'doc handover:' text existed when this plan ran; recorded under 'Handovers' in sections/docs.md."

patterns-established:
  - "Root documents may cite only repository paths that exist (git-ignored local paths and state-root firmware/*.json excepted)"

requirements-completed: [AUD-01]

duration: about 1h 30m
completed: 2026-12-18
---

# Phase 85 Plan 07: Documentation and firmware fixes Summary

**All 15 DOC- rows fixed in one docs change, with 15 new consistency tests that each fail on the old text. No firmware change: no FW- row is high or critical.**

## Performance

- **Duration:** about 1h 30m
- **Completed:** 2026-12-18
- **Tasks:** 2 of 3 run (Task 3, the signed release, was skipped because Task 2 changed no firmware)
- **Files modified:** 11

## Accomplishments

- ARCHITECTURE.md: fleet.db schema 8 and history.db 4 throughout. Steps 6 to 8 are named. Per-frame backup coverage matches the backup script, and `wizard.json` has a row. New section on the getting-started wizard and gift frames. The RER citation points to a file that exists.
- deploy/README.md: the deploy brings fleet.db to schema 8. Rollback sections run v2 to v8, with v6 and v7 added. The claim token and handing a prepared frame over are explained. The first-contact text no longer says a later firmware is needed.
- README.md, SECURITY.md and CONTRIBUTING.md now match the code and the workflows: fleet status, Auth0, manual deploy, Wi-Fi on the frame's own setup page, the EE04 frame, a public repository, secrets in the `production` environment and the full list of CI gates.
- COMPLIANCE.md, hardware/BOM.md and .claude/CLAUDE.md: corrected names and both hardware types.

## Task Commits

1. **Task 1: fix every DOC- row, with consistency tests:** `e60bf1a` (docs and tests)
2. **Task 1/2: close the rows in sections/docs.md and sections/firmware.md:** `1642f62`
3. **Task 3:** skipped (no firmware fix, so there is nothing to sign or release)

## DOC- rows

| Row | Test or prose |
|---|---|
| DOC-01 | prose |
| DOC-02 | test_readme_describes_how_a_deploy_starts |
| DOC-03 | test_wifi_docs_name_the_frame_setup_page |
| DOC-04 | test_readme_describes_the_auth0_sign_in_not_a_password_gate (feature list is prose) |
| DOC-05 | test_root_documents_agree_on_the_repository_visibility, test_security_md_puts_the_deploy_secrets_where_the_workflow_reads_them, test_documents_cite_only_repository_paths_that_exist |
| DOC-06 | test_documents_cite_only_repository_paths_that_exist (README status is prose) |
| DOC-07 | test_architecture_states_the_schema_versions_of_the_code |
| DOC-08 | test_deploy_readme_brings_fleet_db_to_the_code_schema, test_deploy_readme_has_a_rollback_section_per_schema_step_in_order |
| DOC-09 | test_architecture_states_the_schema_versions_of_the_code, test_architecture_names_every_fleet_schema_step |
| DOC-10 | test_architecture_backup_column_matches_the_per_frame_backup_list |
| DOC-11 | test_architecture_and_deploy_readme_describe_the_getting_started_claim |
| DOC-12 | test_compliance_names_functions_that_exist, test_documents_cite_only_repository_paths_that_exist |
| DOC-13 | test_documents_cite_only_repository_paths_that_exist, test_hardware_docs_name_every_real_hardware_type |
| DOC-14 | test_hardware_docs_name_every_real_hardware_type |
| DOC-15 | test_contributing_names_every_script_gate_of_the_static_job |

"Prose" is allowed by the owner's triage of 2026-12-18 ("Prose-only doc fixes without a test: yes"). No changed COMPLIANCE.md wording appears on `/frame-data` or the credits page, so no change was needed in `companion/test_frame_data_page.py` or `companion/test_compliance_credits.py`.

## Firmware

Firmware fixes: none needed (no high or critical row). FW-01, FW-02 and FW-09 are medium, and the rest are low. All are marked `v1.5: D-08`.

## Verification

- The 15 new tests fail on the old documents (15 failed with the document changes stashed) and pass with the changes.
- `pytest -n 8 deploy/tests companion/test_frame_data_page.py companion/test_compliance_credits.py companion/test_suite_guards.py server/test_hardware.py scripts`: 1412 passed, 1 skipped (local openssl cannot backdate a certificate).
- `pytest -n 8 hardware test-support`: 933 passed.
- ruff, mypy (106 files), comment-history guard, SPDX gate, function-size gate (max 80): all clean.

## Deviations from Plan

- The PR is not opened or merged here, as the orchestrator instructed. Rows carry `#TBD-docs` until the main session opens the PR.
- 85-AUDIT.md's consolidated register still shows the DOC- rows and FW-09 as "to fix". This plan's file list does not include that file, so 85-08 or the main session updates it.

## Issues Encountered

None.

## Next Phase Readiness

- The CODE-16 fix (backup list) must also update the per-frame "Backed up" cells and the "Noted gaps" bullet in ARCHITECTURE.md. `test_architecture_backup_column_matches_the_per_frame_backup_list` will fail until it does.
