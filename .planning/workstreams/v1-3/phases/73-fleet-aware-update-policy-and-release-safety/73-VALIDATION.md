---
phase: "73"
slug: "fleet-aware-update-policy-and-release-safety"
# status lifecycle: draft (seeded by plan-phase) -> validated (set by validate-phase)
status: complete
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-03"
---

# Phase 73 - Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9 with xdist and cov, run through `server/.venv/bin/python3 -m pytest`; ruff; mypy; the repository gate scripts |
| **Config file** | `pyproject.toml` (test paths, coverage floor 96, mypy `files` list) |
| **Quick run command** | `server/.venv/bin/python3 -m pytest -q -n 4 -p no:cacheprovider server/firmware stub-server/test_ota_offer.py stub-server/test_ota_fleet_regression.py stub-server/test_update_policy_offer.py stub-server/test_measured_fields_freeze.py` |
| **Full suite command** | `./scripts/run-all-tests.sh` |
| **Gates** | `server/.venv/bin/ruff check .`, `server/.venv/bin/mypy`, `server/.venv/bin/python3 scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts`, `server/.venv/bin/python3 scripts/check_comment_history.py check`, `server/.venv/bin/python3 scripts/check_spdx_headers.py check`, coverage at least 96 |
| **Estimated runtime** | quick command about 20 seconds; full suite several minutes |

---

## Sampling Rate

- **After every task commit:** run the quick command above.
- **After every plan wave:** run the quick command plus `server/.venv/bin/python3 -m pytest companion -n auto -q -k "update or software or release_policy or access_matrix or i18n"`, and the gates.
- **Before `/gsd-verify-work`:** the full suite, mypy, ruff, the function-size, comment-history and SPDX gates and the coverage floor must all be green.
- **Max feedback latency:** about 30 seconds for the quick command.

---

## Per-Task Verification Map

Status values: pending, green, red. All rows are green as of 73-13 (2026-12-06; see 73-VERIFICATION.md). Plans 73-08 to 73-11 carried owner design changes: the rows of 73-10 and 73-11 name the plan's original files, and the "Superseded file mapping" below gives the files that exist and were run.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 73-01-01 | 01 | 1 | UPD-06, UPD-08 | T-73-01, T-73-02, T-73-05 | A recorded release reaches every automatic frame of its type; no pointer offers nothing | HTTP (real device server) | `server/.venv/bin/python3 -m pytest stub-server/test_update_policy_offer.py stub-server/test_ota_offer.py stub-server/test_ota_fleet_regression.py stub-server/test_hw_claim.py stub-server/test_measured_fields_freeze.py server/firmware/test_firmware_registry.py -q -p no:cacheprovider` | done in 73-01 | green |
| 73-01-02 | 01 | 1 | UPD-06, UPD-08 | T-73-01, T-73-03, T-73-04 | Day-one inertness, upgrade-only, integrity, floor, battery and quiet-hours gates | unit + HTTP | `server/.venv/bin/python3 -m pytest server/firmware/test_offer_policy.py server/firmware/test_recommended_pointer.py stub-server/test_update_policy_offer.py stub-server/test_ota_fleet_regression.py -q -p no:cacheprovider` | done in 73-01 | green |
| 73-01-03 | 01 | 1 | UPD-01 to UPD-08 | - | This validation contract exists | document | `grep -c "^nyquist" .planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-VALIDATION.md` | done in 73-01 | green |
| 73-02-01 | 02 | 2 | UPD-01, UPD-02 | T-73-06, T-73-07 | Unknown mode reads as "ask me"; malformed accepted version and postpone read as unset | unit | `server/.venv/bin/python3 -m pytest server/test_update_settings.py -q -p no:cacheprovider` | W0 (73-02) | green |
| 73-02-02 | 02 | 2 | UPD-01, UPD-02 | T-73-08 | The three settings keys carry through load and save without being lost | unit | `server/.venv/bin/python3 -m pytest server/test_update_settings.py server/test_retired_notifications.py server/test_device_config_layout.py companion/test_export_battery_device.py -q -p no:cacheprovider` | W0 (73-02) | green |
| 73-03-01 | 03 | 2 | UPD-02, UPD-03, UPD-04, UPD-06, UPD-08 | T-73-09, T-73-10, T-73-11 | Named offer table: pause first, critical skips only the mode gate | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_offer_policy.py server/firmware/test_firmware_registry.py stub-server/test_ota_offer.py -q -p no:cacheprovider` | extends 73-01 file | green |
| 73-03-02 | 03 | 2 | UPD-03, UPD-04, UPD-06 | T-73-09, T-73-10 | Exhaustive invariant sweep over the decision space | unit (sweep) | `server/.venv/bin/python3 -m pytest server/firmware/test_offer_policy.py -q -p no:cacheprovider -k invariant --durations=5` | extends 73-01 file | green |
| 73-04-01 | 04 | 2 | UPD-03, UPD-04, UPD-05, UPD-06 | T-73-12, T-73-14, T-73-15 | Bounded policy normaliser; brake setters under the registry lock | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_registry_policy.py server/firmware/test_recommended_pointer.py server/firmware/test_firmware_registry.py server/firmware/test_firmware_cli.py -q -p no:cacheprovider` | W0 (73-04) | green |
| 73-04-02 | 04 | 2 | UPD-03, UPD-05, UPD-06 | T-73-13 | The previous release reads and safely rewrites a policy-bearing document | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_policy_compat.py stub-server/test_ota_fleet_regression.py -q -p no:cacheprovider` | W0 (73-04) | green |
| 73-05-01 | 05 | 3 | UPD-05, UPD-08 | T-73-16, T-73-19 | Attempts and last results are kept per frame and per release | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_reconcile_policy.py server/firmware/test_firmware_registry.py server/test_firmware_reconcile.py server/firmware/test_offer_policy.py -q -p no:cacheprovider` | W0 (73-05) | green |
| 73-05-02 | 05 | 3 | UPD-05 | T-73-17, T-73-18 | The breaker pauses a release after two distinct frames fail early; one frame never does | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_reconcile_policy.py server/firmware/test_registry_policy.py server/firmware/test_firmware_registry.py server/test_firmware_reconcile.py -q -p no:cacheprovider` | W0 (73-05) | green |
| 73-05-03 | 05 | 3 | UPD-05, UPD-08 | T-73-16, T-73-17 | Several frames of one type through the real device server | HTTP | `server/.venv/bin/python3 -m pytest stub-server/test_update_policy_fleet.py stub-server/test_update_policy_offer.py stub-server/test_ota_offer.py stub-server/test_ota_fleet_regression.py stub-server/test_measured_fields_freeze.py -q -p no:cacheprovider` | W0 (73-05) | green |
| 73-06-01 | 06 | 3 | UPD-01, UPD-02, UPD-03, UPD-04 | T-73-20, T-73-21, T-73-22, T-73-23 | The device server reads each frame's settings; ask-me frames never install unasked | HTTP | `server/.venv/bin/python3 -m pytest stub-server/test_update_policy_offer.py stub-server/test_ota_offer.py stub-server/test_ota_fleet_regression.py stub-server/test_measured_fields_freeze.py stub-server/test_wake_interval_delivery.py -q -p no:cacheprovider` | extends 73-01 file | green |
| 73-06-02 | 06 | 3 | UPD-01 | - | The vendored-code notice records the change | document | `grep -c "update_settings" stub-server/VENDOR.md` | exists | green |
| 73-07-01 | 07 | 4 | UPD-07, UPD-02, UPD-05 | T-73-24, T-73-25, T-73-26 | Pure per-frame update state and admin rows | unit | `server/.venv/bin/python3 -m pytest server/firmware/test_frame_update.py -q -p no:cacheprovider` | W0 (73-07) | green |
| 73-07-02 | 07 | 4 | UPD-07 | T-73-25, T-73-26 | Per-frame update view; policy flags on release rows | unit + page | `server/.venv/bin/python3 -m pytest server/firmware/test_firmware_registry.py companion/test_update_page.py -q -p no:cacheprovider` | exists | green |
| 73-07-03 | 07 | 4 | UPD-07 | T-73-24 | The MAC stays inside one companion helper | unit | `server/.venv/bin/python3 -m pytest companion/test_firmware_frames.py -q -p no:cacheprovider` | W0 (73-07) | green |
| 73-08-01 | 08 | 5 | UPD-03, UPD-04, UPD-05, UPD-06 | T-73-27, T-73-28, T-73-29 | Admin-only routes with default-deny matrix rows | route + matrix | `server/.venv/bin/python3 -m pytest companion/test_release_policy_routes.py companion/test_access_matrix.py companion/test_route_table.py -q -p no:cacheprovider` | W0 (73-08) | green |
| 73-08-02 | 08 | 5 | UPD-03, UPD-04, UPD-06 | T-73-29, T-73-31 | Release policy card, confirmation pages, escaped text, bilingual strings | page + i18n | `server/.venv/bin/python3 -m pytest companion/test_release_policy_card.py companion/test_update_page.py companion/test_i18n.py -q -p no:cacheprovider` | W0 (73-08) | green |
| 73-08-03 | 08 | 5 | UPD-03, UPD-05 | T-73-30 | Every admin brake leaves an Activity row | page | `server/.venv/bin/python3 -m pytest companion -q -n auto -p no:cacheprovider -k "audit or activity"` | exists | green |
| 73-09-01 | 09 | 6 | UPD-07, UPD-08 | T-73-34 | A frame's Software tile and Versions view describe that frame | page | `server/.venv/bin/python3 -m pytest companion/test_versions_per_frame.py companion/test_update_page.py -q -p no:cacheprovider` | W0 (73-09) | green |
| 73-09-02 | 09 | 6 | UPD-05, UPD-08 | T-73-32, T-73-33, T-73-35 | Per-frame table and the administrator's Retry this frame | route + page | `server/.venv/bin/python3 -m pytest companion/test_release_policy_routes.py companion/test_release_policy_card.py companion/test_access_matrix.py -q -p no:cacheprovider` | W0 (73-08) | green |
| 73-09-03 | 09 | 6 | UPD-05, UPD-07 | T-73-35 | Browser proof of the admin controls; Activity label | browser | `server/.venv/bin/python3 -m pytest companion/browser/test_browser_release_policy.py companion/test_console_audit_page.py -q -p no:cacheprovider` | W0 (73-09) | green |
| 73-10-01 | 10 | 7 | UPD-01, UPD-07 | T-73-36, T-73-37 | Owner routes with matrix rows; the mode is a closed set | route + matrix | `server/.venv/bin/python3 -m pytest companion/test_software_routes.py companion/test_access_matrix.py companion/test_route_table.py -q -p no:cacheprovider` | W0 (73-10) | green |
| 73-10-02 | 10 | 7 | UPD-01, UPD-07 | T-73-38, T-73-39 | Page content in both languages and the Home pill | page + i18n | `server/.venv/bin/python3 -m pytest companion/test_software_page.py companion/test_home_title.py companion/test_home_state_card.py companion/test_i18n.py -q -p no:cacheprovider` | W0 (73-10) | green |
| 73-10-03 | 10 | 7 | UPD-07 | T-73-38, T-73-39 | No MAC, token or other frame's data on an owner page | leakage | `server/.venv/bin/python3 -m pytest companion/test_software_leakage.py companion/test_diag_no_leak.py -q -p no:cacheprovider` | W0 (73-10) | green |
| 73-11-01 | 11 | 8 | UPD-02, UPD-07 | T-73-40, T-73-41 | Accept only the current recommended release; no postponement beyond the allowed set | route + matrix | `server/.venv/bin/python3 -m pytest companion/test_software_routes.py companion/test_access_matrix.py companion/test_route_table.py -q -p no:cacheprovider` | W0 (73-10) | green |
| 73-11-02 | 11 | 8 | UPD-02, UPD-07 | T-73-42, T-73-43 | The ask-me card, critical wording and the Home note; summary text escaped | page + i18n | `server/.venv/bin/python3 -m pytest companion/test_software_page.py companion/test_home_diag_note.py companion/test_home_notice.py companion/test_i18n.py -q -p no:cacheprovider` | W0 (73-10) | green |
| 73-11-03 | 11 | 8 | UPD-02, UPD-07 | T-73-43 | Browser proof of the owner page; leakage test extended | browser + leakage | `server/.venv/bin/python3 -m pytest companion/browser/test_browser_software_page.py companion/test_software_leakage.py -q -p no:cacheprovider` | W0 (73-11) | green |
| 73-12-01 | 12 | 9 | UPD-01, UPD-03, UPD-05, UPD-06 | - | The new typed modules are inside the strict mypy gate | static | `server/.venv/bin/mypy` | exists | green |
| 73-12-02 | 12 | 9 | UPD-01, UPD-06 | T-73-44 | ARCHITECTURE.md names the offer policy module and the new state | document | `grep -c "offer_policy" ARCHITECTURE.md` | exists | green |
| 73-12-03 | 12 | 9 | UPD-03, UPD-05, UPD-06 | T-73-44, T-73-45 | Operator runbook and owner rollout checklist without hostnames or MACs | docs test | `server/.venv/bin/python3 -m pytest deploy/tests/test_docs.py -q -p no:cacheprovider` | exists | green |
| 73-13-01 | 13 | 10 | UPD-01 to UPD-08 | T-73-01, T-73-45, T-73-46 | Every gate run and recorded in the verification report | document | `grep -c "UPD-0[1-8]" .planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-VERIFICATION.md` | W0 (73-13) | green |
| 73-13-02 | 13 | 10 | UPD-01 to UPD-08 | T-73-46 | Tracking files updated only through the GSD tools | tooling | `node $HOME/.claude/gsd-core/bin/gsd-tools.cjs query roadmap get-phase 73 --ws v1-3` | exists | green |

---

## Requirement Map

| Req ID | Behavior | Test Type | Automated Command | File Exists |
|--------|----------|-----------|-------------------|-------------|
| UPD-01 | Mode defaults to automatic including the live frame; "ask me" stored only when chosen; settings save carries the keys; fail-open reader | unit + route | `pytest server/test_update_settings.py companion/test_software_routes.py` | W0 (73-02, 73-10) |
| UPD-02 | The ask-me card shows the EN and FR summary; accept requires the current recommended release; an unaccepted release is never installed | pure + page | `pytest server/firmware/test_offer_policy.py server/firmware/test_frame_update.py companion/test_software_page.py` | W0 (73-03, 73-07, 73-10) |
| UPD-03 | Paused is checked first, withholds even after acknowledgement, per release and type; resume restores | pure + HTTP | `pytest server/firmware/test_offer_policy.py server/firmware/test_registry_policy.py stub-server/test_update_policy_offer.py` | W0 (73-03, 73-04) |
| UPD-04 | Critical skips only the mode gate, never the battery level or quiet hours | pure sweep | `pytest server/firmware/test_offer_policy.py -k invariant` | W0 (73-03) |
| UPD-05 | One frame's three failures never pause the type; two distinct frames inside 72 hours do; the boundary at 72 hours; resume clears the evidence | pure | `pytest server/firmware/test_reconcile_policy.py` | W0 (73-05) |
| UPD-06 | No recommended release gives no offer; the pointer offers automatic frames only; bench, below-floor and missing-image releases are refused at promotion | pure + registry + HTTP | `pytest server/firmware/test_offer_policy.py server/firmware/test_recommended_pointer.py server/firmware/test_registry_policy.py stub-server/test_update_policy_offer.py` | done (73-01), W0 (73-04) |
| UPD-07 | The owner page shows the installed version, the last result and "stays on" after a failed install; the per-frame view; no MAC or other frame's data on non-admin pages | page + leakage + browser | `pytest companion/test_software_page.py companion/test_software_leakage.py companion/test_firmware_frames.py companion/browser/test_browser_software_page.py` | W0 (73-07, 73-10, 73-11) |
| UPD-08 | Frame A installs, frame B and a never-reported frame C are still offered; the schedule path is unchanged | pure + HTTP | `pytest server/firmware/test_offer_policy.py stub-server/test_update_policy_offer.py stub-server/test_update_policy_fleet.py` | done (73-01), W0 (73-05) |
| Storage compatibility | The previous release reads new documents; new code reads old documents byte-identically; the previous writer drops unknown keys safely | unit | `pytest server/firmware/test_policy_compat.py` | W0 (73-04) |
| Day one | A legacy registry, a live-like frame and a config without the new keys give `firmware: null` and unchanged registry bytes | HTTP | `pytest stub-server/test_update_policy_offer.py stub-server/test_measured_fields_freeze.py` | done (73-01) |
| Admin controls | Pointer, pause, critical, resume and retry are administrator-only with default-deny matrix rows | route + browser | `pytest companion/test_release_policy_routes.py companion/test_release_policy_card.py companion/browser/test_browser_release_policy.py` | W0 (73-08, 73-09) |

---

## Wave 0 Requirements

- [x] `server/firmware/test_offer_policy.py` - offer table for the recommended path and the schedule (73-01); sweep and remaining gates extend it in 73-03
- [x] `server/firmware/test_recommended_pointer.py` - `set_recommended` and the stored pointer (73-01)
- [x] `stub-server/test_update_policy_offer.py` - several frames of one type, day-one inertness, quiet hours and battery (73-01); settings cases in 73-06
- [x] `test-support/skypane_update_fleet.py` - the live frame plus several same-type frames, a published release, frame headers (73-01)
- [x] `server/test_update_settings.py` - settings keys and carry-forward (73-02)
- [x] `server/firmware/test_registry_policy.py`, `server/firmware/test_policy_compat.py` (73-04)
- [x] `server/firmware/test_reconcile_policy.py`, `stub-server/test_update_policy_fleet.py` (73-05)
- [x] `server/firmware/test_frame_update.py`, `companion/test_firmware_frames.py` (73-07)
- [x] `companion/test_release_policy_routes.py`, `companion/test_release_policy_card.py` (73-08)
- [x] `companion/test_versions_per_frame.py`, `companion/browser/test_browser_release_policy.py` (73-09)
- [x] `companion/test_software_routes.py`, `companion/test_software_page.py`, `companion/test_software_leakage.py` (73-10): superseded by the owner's Frame settings design; the equivalents `companion/test_update_settings_routes.py`, `test_update_settings_page.py`, `test_update_settings_leakage.py` exist (see mapping)
- [x] `companion/browser/test_browser_software_page.py` (73-11): superseded; the equivalent `companion/browser/test_browser_update_settings.py` exists (see mapping)
- [x] `73-VERIFICATION.md` (73-13)

---

## Manual-Only Verifications

All phase behaviors have automated verification. There is no hardware step in this phase: promotion of a release on the production frames happens after the Phase 47.1 gate or the owner's explicit release, outside this phase.

---

## Validation Sign-Off

- [x] All tasks have an automated verify or a Wave 0 dependency
- [x] Sampling continuity: no 3 consecutive tasks without an automated verify
- [x] Wave 0 covers all missing references
- [x] No watch-mode flags
- [x] Feedback latency under 30 seconds for the quick command
- [x] The compliance flag in the frontmatter is set to true

**Approval:** complete, 2026-12-06 (plan 73-13; verification status passed)

---

## Superseded file mapping (73-13)

The owner replaced the Software page, the Home pill and the postponement by a per-frame Frame settings page (73-10, 73-11), and dropped postponement everywhere (D-07). Rows above that name the original files are satisfied by these files, all run green on 2026-12-06:

| Plan row | Original file | File that exists |
|----------|---------------|------------------|
| 73-02-01, 73-02-02 | postponement cases in `server/test_update_settings.py` | the same file, without postponement: the retired key never reaches a caller, there is no postponement keyword |
| 73-10-01, 73-11-01 | `companion/test_software_routes.py` | `companion/test_update_settings_routes.py` (mode, accept, cancel; matrix rows in `test-support/matrix_rows_update_settings.py`) |
| 73-10-02, 73-11-02 | `companion/test_software_page.py`, `test_home_diag_note.py`, `test_home_notice.py` (Home pill and note) | `companion/test_update_settings_page.py`, `companion/test_frame_settings_page.py`, `companion/test_account_frame_settings_link.py`; Home is unchanged and a test pins that (`test_home_carries_no_way_to_the_settings_or_the_dialogs`) |
| 73-10-03, 73-11-03 | `companion/test_software_leakage.py`, `companion/browser/test_browser_software_page.py` | `companion/test_update_settings_leakage.py`, `companion/browser/test_browser_update_settings.py`, `companion/browser/test_browser_frame_settings.py` |
| Requirement map UPD-01, UPD-02, UPD-07 | `companion/test_software_routes.py`, `test_software_page.py`, `test_software_leakage.py`, `browser/test_browser_software_page.py` | as above |
| Requirement map UPD-02 | "accept or postpone" | accept only (D-07) |

Closing run (73-13): quick set 870 passed, offer table and sweep 80 passed, companion phase files 2925 passed, browser 50 passed, `./scripts/run-all-tests.sh` 15613 passed with the known 168 local-only failures and coverage 96.48. Details and the open owner-review items are in `73-VERIFICATION.md`.
