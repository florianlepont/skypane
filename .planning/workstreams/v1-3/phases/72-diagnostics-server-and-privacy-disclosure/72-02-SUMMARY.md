---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 02
subsystem: server
tags: [diagnostics, x-diag, sqlite, history-db, device-events, esp-idf-codes, compatibility]
requires:
  - phase: 72-01
    provides: X-Diag parser, history.db step 3 (DIAG columns, device_events table), store_diag_columns, latest_diag_row
provides:
  - server/history_diag.py store_events, recent_events, report_count (plus a tolerant latest_diag_row)
  - server/diag_codes.py (ESP-IDF 5.3.1 reset-reason and Wi-Fi disconnect-reason names, three classification helpers)
  - previous-release compatibility proofs on a migrated history.db, export-leak proofs
  - device-server boundary proofs that X-Diag changes no measured output
affects: [72-03, 72-04, 72-05, 72-07]
status: complete
actuals:
  tokens: 10700    # chars/4 over the realized diff (42942 chars, git diff b3a15f76..89df406f)
  tasks: 3
  commits: 3
plan_head_before: b3a15f76fd3b32369ccb4164aac950e32ef49ebe
plan_head_after: 89df406f6bd96a89ddd2a6005980b61c1177c20c
tech-stack:
  added: []
  patterns:
    - events deduplicated by a unique (day, kind, code, value, extra) index and INSERT OR IGNORE
    - readers take a stored-ts horizon and return their empty value on an unmigrated file
    - previous release emulated with the real HISTORY_STEPS[:2] and a literal copy of its insert
key-files:
  created:
    - server/diag_codes.py
    - server/test_history_diag.py
    - server/test_history_diag_compat.py
    - server/test_diag_codes.py
  modified:
    - server/history_diag.py
    - server/history_db.py
    - stub-server/test_diag_header.py
key-decisions:
  - "An unlisted reset or Wi-Fi code reads as its number alone (not 'code N'): the plan's behaviour list, risk note and threat T-72-11 say so, and it keeps the word out of the French UI"
  - "store_events runs for every valid report, also when the device_health row was ignored as a duplicate; events do not depend on the row id"
  - "No change to stub-server/byos_server.py in this plan (diff against HEAD is empty)"
requirements-completed: [DIAG-01]
---

# Phase 72 Plan 02: Diagnostics events, code tables and boundary proofs Summary

A valid `X-Diag` now stores its crash and its failed-wake ring as `device_events` rows (at most one row per distinct event per UTC day), readers return events and the newest report within a horizon, the code tables name ESP-IDF 5.3.1 reset and Wi-Fi reasons, and tests prove the previous release still runs on a migrated `history.db`, no battery export carries a DIAG value, and X-Diag changes nothing the device server measures or logs.

## What was built

- **Task 1, 4ff761de.** `store_events(conn, ts, report)` in `server/history_diag.py`: a `crash` row (`code` the stage, `value` the reset reason, `extra` the reset count, 0 when absent) unless the stage is `none`, and one `failed_wake` row per ring entry (`code` the step, `value` the backoff, `extra` 0), written with `INSERT OR IGNORE` against the existing unique index. `recent_events(conn, since, limit=20)`, `report_count(conn, since)` and a tolerant `latest_diag_row` return their empty value on a file without the table or columns. In `server/history_db.py` only `record_device_health` changed: one call, `history_diag.store_events(conn, ts, report)`, for every valid report (also when the row insert was ignored), plus a docstring sentence.
- **Task 2, faf7075d.** `server/diag_codes.py`: `RESET_REASONS` (all 16 `esp_reset_reason_t` values), `WIFI_REASONS` (every `wifi_err_reason_t` value: 1 to 39, 46 to 51, 67, 68, 200 to 212), `reset_reason_name`, `wifi_reason_name`, `is_unexpected_reset` (panic, interrupt/task/other watchdog, CPU lock-up), `is_power_reset` (brownout, power glitch), `is_association_failure` (2, 15, 200 to 205, 210 to 212). `server/test_history_diag_compat.py`: the previous release's `HISTORY_STEPS[:2]` run on a file stamped 3 changes no row, schema or stamp; the previous insert (literal 18-column statement) stores NULL DIAG columns; the Phase 71 roll-up folds exactly the old rows and leaves `device_events` untouched; raw and hourly export lines keep exactly the Phase 71 key set with no `diag_` key and no DIAG value, and `export_device_health` keeps its 18-column width; a file stamped 2 copied over a migrated one (same inode) is repaired on the next connect with rows intact. `server/test_diag_codes.py` pins the names and classes against literal values.
- **Task 3, 89df406f.** `stub-server/test_diag_header.py` extended (shared helpers once at the top): response identity (keys, image hash, image path shape, sleep, reset, firmware, LED) for no header, valid, distinct valid, invalid and oversize on a fleet frame and the live frame; live state files equal apart from timestamps and no new file in the state root; stdout carries no header value, fragment, large number or `X-Diag` name; each frame's events land only in its own database (root for the live frame, `devices/<id>/` for fleet frames); `X-Wake-Stats` columns identical for every X-Diag variant; unwritable history never changes the response; 20 repeated headers and a 64000-byte header are answered like any poll. `stub-server/test_measured_fields_freeze.py`, `stub-server/measured_fields_freeze.json` and `stub-server/byos_server.py` are untouched.

## Verification (real outputs)

- `pytest server/test_history_diag.py server/test_history_diag_compat.py server/test_diag_codes.py server/test_diag_report.py server/test_diag_firmware_agreement.py stub-server/test_diag_header.py stub-server/test_measured_fields_freeze.py server/test_sqlite_migrations.py server/test_history_maintenance.py server/test_history_export.py server/test_config_history.py server/test_history_archive.py stub-server/test_wake_stats_header.py -n auto`: 406 passed.
- Plan verify commands: `test_history_diag.py + test_diag_header.py` 28 passed (before Task 3); `test_diag_header.py + test_wake_stats_header.py + test_measured_fields_freeze.py + test_ota_fleet_regression.py`: 68 passed; compat + diag + maintenance + export: 87 passed.
- `./scripts/run-all-tests.sh` on macOS: 166 failed, 13612 passed, 4698 skipped; "Required test coverage of 96.0% reached. Total coverage: 96.36%". The 166 failures are the same macOS-only set as plan 72-01 recorded (golden renders and masks, `deploy/tests/test_activate.py`, `test_install_backup_key.py`, `test_mac_pull.py`, `test_backup.py` case-insensitive FS, theme preview, pairing image); the count is identical to the base (166), the passed count rose by 48 (the new tests), and the two `companion/test_app_server_fixture.py` failures were re-run on an extracted copy of base `b3a15f76` and fail identically. No failing file is one this plan touches.
- `ruff check .`: All checks passed. `mypy` (project module list): Success, no issues in 74 source files. Strict-flag mypy on `server/diag_codes.py server/history_diag.py server/diag_report.py`: Success, no issues in 3 source files.
- `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4096 functions scanned, none over 80. `scripts/check_comment_history.py check`: exit 0. `scripts/check_spdx_headers.py check`: exit 0.
- `git diff --quiet HEAD -- stub-server/test_measured_fields_freeze.py stub-server/measured_fields_freeze.json stub-server/byos_server.py`: exit 0.
- Mutations done by hand and reverted: dropping the unique index from `apply_diag_schema` fails `test_crash_event_is_stored_once_per_day` and `test_same_report_repeated_stores_each_event_once`; adding `NOT NULL` to the step 3 columns fails 5 of the 6 compatibility tests; adding `X-Diag` to `log_telemetry` fails both stdout tests; a `raise` in the display handler for a request with `X-Diag` fails 27 of the 28 `test_diag_header.py` tests, the response-identity ones included.
- ESP-IDF source check: the names were verified against `esp_system.h` (`esp_reset_reason_t`) and `esp_wifi_types_generic.h` (`wifi_err_reason_t`) at tag `v5.3.1` (raw files from the espressif/esp-idf repository, md5 `d144cae47d1909d5798f29831eca9552` and `28d2775cd62b1bacef9e1c4f9f8faa74`), because the Docker daemon was not running for the pinned container.

## Deviations from Plan

**1. [Plan ambiguity] Unlisted code reads as its number alone.** The Action text says an unlisted code reads as `code N`; the Behavior list, the Risks note and T-72-11 say "its number alone". I followed the three and returned `"31"`; `None` and non-integers (a bool included) return `""`. Plan 72-04 prints `(code N)` itself next to the name, so for an unlisted code it will read `31 (code 31)`; 72-04 may want to omit the parenthesis when the name equals the number.

**2. [Plan expectation not met, root cause known] Repeated X-Diag headers.** The plan's behaviour says a request with 20 `X-Diag` headers stores no DIAG column. The device server reads `headers.get("X-Diag")`, which returns the first header, so 20 valid headers store the first one's report (probe confirmed before writing the test). I did not change `byos_server.py` (the plan keeps that diff minimal). The tests assert the safe property that holds: 20 invalid headers store no column and count one drop; 20 distinct valid headers store exactly one report and at most five events, never a merge. If the owner wants duplicate headers refused, that is a one-line change in the device server (`get_all`), for a later plan.

**3. [Test construction] 64 KB value is 64000 bytes.** `http.server` answers a header line over 65536 bytes with 431 before the handler runs (probed: 65600 bytes gives 431), so a literal 64 KiB value would test the framework, not X-Diag. The test sends 64000 bytes: answered 200, no column, one drop counted.

**4. [Scope] One extra test file.** The code-table behaviours live in `server/test_diag_codes.py`, which is not in the plan's file list; it keeps the table tests apart from the history compatibility tests.

**5. [Scope] Association failures include 210 to 212.** The three "no AP found" variants (compatible security, authmode threshold, RSSI threshold) join the plan's list because their ESP-IDF names say the same thing as `no-ap-found`; the table and test document the set.

**6. [Process] Branch-namespace guard not applied.** As in 72-01, the orchestrator dispatched this run onto the named branch `phase-72-02-diag-events` in the shared worktree, so the per-agent `agent-*` allow-list was not enforced. The protected-branch and detached-HEAD checks held.

**7. [Process, no effect on the result]** `state.*` / `roadmap` / `requirements` commands were not run (the orchestrator owns shared workstream state); `requirements-completed: [DIAG-01]` is recorded above. Four times I temporarily edited a tracked file for a mutation check and restored it from a backup copy; each time `git status` showed it unmodified afterwards.

No other changes. `server/history_maintenance.py`, `server/wake_stats.py`, `pyproject.toml`, `ARCHITECTURE.md` and the Caddyfile were not touched.

## Auth gates

None.

## Notes for later plans

- **72-03:** `device_events.ts` is indexed and the retention constant is `history_diag.DIAG_RETENTION_DAYS`; the prune must delete events and null the DIAG columns older than 90 days (readers already apply a horizon).
- **72-04 and 72-05:** import `recent_events`, `report_count`, `latest_diag_row` and the `diag_codes` helpers; `since` is the stored `ts` spelling (`YYYY-MM-DDTHH:MM:SS+00:00`, `history_db.utc_text`).
- **72-07:** `server/diag_codes.py`, `server/diag_report.py` and `server/history_diag.py` are not yet in the `[tool.mypy]` module list; all three pass the strict flags when run directly.
- **Freeze list:** `X-Diag` stays out of `measured_fields_freeze.json` (owner decision, recommended for when the first firmware sends the header).

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-72-07 to T-72-11 mitigated as listed; the repeated-header behaviour in deviation 2 is bounded by the same grammar and index).

## Self-Check: PASSED

- FOUND: server/diag_codes.py, server/test_history_diag.py, server/test_history_diag_compat.py, server/test_diag_codes.py, server/history_diag.py, stub-server/test_diag_header.py
- FOUND commits: 4ff761de, faf7075d, 89df406f (ancestors of HEAD)
