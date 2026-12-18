# Phase 85 audit: architecture and documents (area `docs`)

Read-only audit of plan 85-03, 2026-12-17, branch `wt-85-03` (main at
`fae0386`). Each document was checked against the code: file and module
names (every backticked repository path was resolved on disk), routes,
systemd units, schema versions (`server/fleet_db_migrations.py`,
`server/history_db.py`), retention constants, the backup lists, deploy steps,
CI jobs, firmware release steps and the hardware list. Nothing is fixed here
(plan 85-07). Severity: misleading an operator or a tester is medium, a
stale name or count low.

## Documents read

- [x] `ARCHITECTURE.md`: data flow and firmware sections skimmed for names;
  "Deployment topology", "Persistent state" (stores table, migrations,
  duplicated data, schema 5 note, backup coverage, locking) and "Deliberate
  constraints" read line by line.
- [x] `deploy/README.md`: file table, "Ship the code", "Production deploy",
  "Which commits start CI", schema rollback sections; the rest checked by
  path and name.
- [x] `COMPLIANCE.md`: runtime behaviour, fleet request budget, telemetry
  and privacy (headers, retention table, feedback) read and every constant
  checked (`DIAG_RETENTION_DAYS` 90, `RAW_RETENTION_DAYS` 90,
  `FEEDBACK_RETENTION_DAYS` 365, feedback limits 1000/5/200, `DEFAULT_KEEP`
  14, Caddy roll 10 MiB / 5, `MIN_SECONDS_BETWEEN_CALLS` 1.1,
  `PROVIDER_PAUSE_S` 60): all match.
- [x] `SECURITY.md`: read in full.
- [x] `README.md`: read in full.
- [x] `CONTRIBUTING.md`: read in full.
- [x] `firmware/SIGNING.md`: configuration block checked against
  `firmware/sdkconfig.defaults` and `firmware/tests/check_production_config.sh`
  (match); release steps checked by name against `firmware-release.yml`.
- [x] `firmware/VENDOR.md`: every `firmware/main/*.c` and non-generated
  header is described (the generated `*_mask*.h` headers by pattern).
- [x] `hardware/BOM.md`: read in full.
- [x] `.claude/CLAUDE.md` "Technology Stack" table: nine systemd units
  confirmed (`deploy/*.service`, `deploy/*.timer`), runtime requirements
  (Pillow, requests and their dependencies only), Auth0 sign-in, CI gates.

v1.3 features: `ARCHITECTURE.md` covers Wi-Fi setup, frame preparation,
calibration, fast check-ins, feedback, telemetry and account deletion;
`COMPLIANCE.md` covers telemetry, feedback and deletion; `README.md` and
`SECURITY.md` cover none of them (DOC-03, DOC-05); the getting-started
wizard and gift frames have no section anywhere (DOC-11).

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| DOC-01 | docs | medium | `README.md:23-26` says one frame on one wall, not a product; the code is a fleet with invited testers, a Console and gift frames (`companion/console/`, `companion/wizard/`, `server/fleet_db.py`). Fixed: prose (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-02 | docs | medium | `README.md:192-195` says CI deploys on every push to main after an approval; deploy is started by hand only (`.github/workflows/deploy.yml:3,15`, `deploy/README.md:867-877`). Fixed: `test_readme_describes_how_a_deploy_starts` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-03 | docs | medium | `README.md:158-166` and `SECURITY.md:44-47` say the Wi-Fi password is written only by `firmware/provision.sh` over USB; since v1.3 the frame's own setup page takes it and keeps it in the main NVS namespace (`firmware/main/wifi_setup.c`, `firmware/main/wifi_overlay.c`). Fixed: `test_wifi_docs_name_the_frame_setup_page` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-04 | docs | low | `README.md:41,63` call the companion password-gated / password-protected; sign-in is Auth0 (`companion/oidc.py`, `.claude/CLAUDE.md:35`). `README.md:63` also lists none of the v1.3 features (Console, wizard, feedback, account deletion). Fixed: `test_readme_describes_the_auth0_sign_in_not_a_password_gate`; the feature list is prose (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-05 | docs | low | `SECURITY.md:8` says the repository is private; `README.md:224` and `CONTRIBUTING.md:4` say public. `SECURITY.md:41-43` says the deploy secrets are repository-level; `deploy/README.md:925-948` moves them to the `production` environment. `SECURITY.md:52-54` points only to the Phase 66 audit. Fixed: `test_root_documents_agree_on_the_repository_visibility`, `test_security_md_puts_the_deploy_secrets_where_the_workflow_reads_them`, `test_documents_cite_only_repository_paths_that_exist` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-06 | docs | low | `README.md:28-31` says the RER view and button are planned for v2; `ARCHITECTURE.md:1606-1610` says they were dropped on 2026-10-28. `ARCHITECTURE.md:1609` cites `.planning/workstreams/v1-2/REQUIREMENTS.md`, which does not exist. Fixed: `test_documents_cite_only_repository_paths_that_exist`; the README status is prose (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-07 | docs | medium | `ARCHITECTURE.md:1345-1347`, `:1453`, `:1525-1541` describe the rollback limit as `fleet.db` at schema 5; the code is at schema 8 (`server/fleet_db_migrations.py:314`, `SCHEMA_VERSION = len(MIGRATIONS)`, 8 steps), and the table at `ARCHITECTURE.md:1368` already says 8. An operator planning a rollback reads the wrong version. Fixed: `test_architecture_states_the_schema_versions_of_the_code` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-08 | docs | medium | `deploy/README.md:325,377-381,474,804-805,842,854,1390` say the deploy brings `fleet.db` to schema 5; it brings it to 8 (`server/fleet_db_migrations.py:314`). The rollback sections cover v2, v3, v4, v5 and v8 (`deploy/README.md:1675-1760`, out of order) but not v6 (claim token and names) or v7 (audit redaction) (`server/fleet_db_migrations.py:237-273`). Fixed: `test_deploy_readme_brings_fleet_db_to_the_code_schema`, `test_deploy_readme_has_a_rollback_section_per_schema_step_in_order` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-09 | docs | low | `ARCHITECTURE.md:1420-1421` says the next `history.db` step will be step 4, and `:1432` says `history.db` is at `user_version` 3; the code is at 4 (`server/history_db.py:122`) and the table at `:1369` says 4. The Migrations section names no `fleet.db` step after 5. Fixed: `test_architecture_states_the_schema_versions_of_the_code`, `test_architecture_names_every_fleet_schema_step` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-10 | docs | medium | `ARCHITECTURE.md:1372-1376` mark `fast_checkins.json`, `wifi_setup_request.json`, `wifi_setup_handed.json`, `wifi_setup_result.json` and `update_result.json` as backed up; the per-frame list `deploy/backup/skypane_backup.py:118-125` does not include them (see CODE-16). `wizard.json` (`server/wizard_state.py:33`) is not in the stores table. Fixed: `test_architecture_backup_column_matches_the_per_frame_backup_list` (the stores table now says these files are not archived; when CODE-16 adds them to the backup, this test makes the same change update the table) (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-11 | docs | medium | No document describes the getting-started wizard and gift frames (first-owner claim by a single-use token hashed in `pending_devices.claim_sha256`, `server/fleet_db_migrations.py:237-245`; `companion/wizard/`, `stub-server/byos_wizard.py`, `server/wizard_state.py`); `ARCHITECTURE.md:1167` mentions the wizard only as a fast-check-in window, `deploy/README.md` "Preparing a frame from the console" (`:550`) does not explain the claim. Phase 77 is still open; document at its close. Fixed: `test_architecture_and_deploy_readme_describe_the_getting_started_claim` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-12 | docs | low | `COMPLIANCE.md:508` names `server/plane/render.py` (now the package `server/plane/render/`) and `:510` names `select_runway3_aircraft()`, which no longer exists (`server/plane/detect.py:511` `select_aircraft_for_runway`). Fixed: `test_compliance_names_functions_that_exist`, `test_documents_cite_only_repository_paths_that_exist` (wording not shown on a served page) (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-13 | docs | low | `hardware/BOM.md:1-5` is titled the initial bench BOM and `:141-151` keeps an "Unblock Date" status from v1 that cites `.planning/phases/01-foundation-hardware-bring-up-ads-b-validation/01-05-SUMMARY.md`, which does not exist; the 7.3 inch frame sections (`:75-125`) are current. Fixed: `test_documents_cite_only_repository_paths_that_exist`, `test_hardware_docs_name_every_real_hardware_type` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-14 | docs | low | `.claude/CLAUDE.md:30` names only the EE02 kit as the device; the EE04 7.3 inch frame is a supported type (`server/hardware.py:279`) and the testers' frame (`hardware/BOM.md:94-107`). `README.md:180-188` still presents it as a provisional second board behind a switch. Fixed: `test_hardware_docs_name_every_real_hardware_type` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |
| DOC-15 | docs | low | `CONTRIBUTING.md:21-23` lists the checks to run without the SPDX header gate, and `:30-31` lists the static job without the SPDX gate and the shard check (`.github/workflows/ci.yml:154-157,190-193`). Fixed: `test_contributing_names_every_script_gate_of_the_static_job` (`deploy/tests/test_docs.py`). | fixed | #TBD-docs |

## Handovers

None applied: when this plan ran (2026-12-18), no `doc handover:` text was
present in `sections/ux-ui.md`, and the security plan handed no text change
to the documents. A later handover is picked up by plan 85-08.
