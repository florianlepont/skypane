---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 06
subsystem: device-server-offer
tags: [ota, update-policy, device-server, update-mode, quiet-hours]
requires: ["73-02", "73-03", "73-04", "73-05"]
provides:
  - "stub-server/byos_server.py: one fail-open read of the frame's device_config.json per poll (before any lock), passed through update_settings.offer_settings() to decide_offer as update_mode, accepted_version and in_quiet_hours"
  - "stub-server/test_update_policy_offer.py: HTTP proof of automatic by default (live frame included), ask me, accept, critical, pause and resume, unrecognised and unreadable config, schedule unchanged"
  - "stub-server/VENDOR.md: item 13 extended with the per-poll settings read"
affects: [73-07, 73-12]
tech-stack:
  added: []
  patterns:
    - "the frame directory is the device_state_dir argument when given, else the state root; the settings are read once per poll before registry_lock, as the other reads"
key-files:
  created: []
  modified:
    - stub-server/byos_server.py
    - stub-server/VENDOR.md
    - stub-server/test_update_policy_offer.py
key-decisions:
  - "Postponement is not wired anywhere: the owner's decision of 2026-12-03 removed it, so OfferInputs and offer_settings have no postponed field and the plan's postponement scenarios were dropped. Only the update mode, the accepted version and the quiet-hours state reach the offer decision"
  - "The injected _schedule_rules seam in byos_server.py is kept unchanged: it calls compute_offer and relies on offer_policy._scheduled_for_frame for per-frame attempts"
  - "The local quiet-hours helper (_in_quiet_hours, which read the window through byos_sleep) is removed; offer_settings evaluates the same saved window and zone through server.device_policy. byos_sleep.py is untouched and its re-exports stay"
requirements-completed: [UPD-01, UPD-02, UPD-03, UPD-04]
duration: ~25min
completed: 2026-12-03
status: complete
plan_head_before: fe8814d353dd14c88576f5b585f65c2051269bd2
plan_head_after: afe706449f7d20a421282093ce5484601b6b5a02
actuals:
  tokens: 2200
  tasks: 2
  commits: 3
---

# Phase 73 Plan 06: Device server reads each frame's update settings Summary

The device server now applies each frame's own update settings at every poll: a frame on automatic updates (the default, the live frame included) follows the recommended release of its type, an "ask me" frame waits for its owner to accept exactly that version, and a critical release lifts only that wait.

## What was built

- `stub-server/byos_server.py`: `_record_device_report_and_offer` loads the frame's `device_config.json` once (`device_config.load_device_config`, fail-open to the defaults) and calls `update_settings.offer_settings(cfg, time.time())` before `registry_lock` is taken; `update_mode`, `accepted_version` and `in_quiet_hours` go to `OfferInputs`. The `_in_quiet_hours` helper is gone. The display response, lock order and the injected `_schedule_rules` are unchanged.
- `stub-server/VENDOR.md`: item 13 describes the read in plain English.
- `stub-server/test_update_policy_offer.py` (nine new tests over a real device-server subprocess, written and committed before the change), every response also checked for exactly the six keys:
  - the live frame (legacy type) gets nothing before promotion and the promoted release after, without battery or mode set; a frame of another type is untouched;
  - ask me: nothing until the owner's accepted version equals the pointer; another accepted version offers nothing and does not affect other frames;
  - critical on an ask-me frame is offered without accept, but not inside quiet hours, not at 3650 mV, not with no battery header;
  - pause after an acknowledged offer: the offered event is recorded, then both the acknowledging frame and another frame get `firmware: null` and no new offered event; resume offers both again;
  - raw `update_mode: "never"` is not offered anything; invalid JSON reads as automatic and is offered;
  - the administrator's schedule of another release still reaches an ask-me frame inside quiet hours with no battery header.

## Verification

- `stub-server/test_update_policy_offer.py test_ota_offer.py test_ota_fleet_regression.py test_measured_fields_freeze.py test_wake_interval_delivery.py`: 142 passed.
- `test_ota_offer.py`, `test_measured_fields_freeze.py`, `measured_fields_freeze.json` and `byos_sleep.py` have no diff against the base; golden hashes untouched.
- Full `scripts/run-all-tests.sh`: 168 failed, 14668 passed, 4799 skipped, coverage 96.42 percent (floor 96). The 168 failures are the known baseline set (deploy/tests, golden renders, screen masks, a few companion and server tests) and none is in stub-server or server/firmware.
- ruff, mypy, `check_function_size.py` (80), `check_comment_history.py`, `check_spdx_headers.py`: exit 0.

## Deviations from Plan

### Owner decision applied
**1. [Plan superseded - postponement dropped]** The plan's postponement scenarios (ask-me with an active postponement, `postponed` input) were not implemented: the owner's decision removed postponement. `OfferInputs` and `update_settings.offer_settings` carry no postponed field, so the wiring covers mode, accepted version and quiet hours only. No code change was needed beyond the plan's remaining scope.

### Auto-fixed Issues
None - plan executed as written apart from the item above.

## Known Stubs
None.

## Threat Flags
None. The only new read is the frame's own `device_config.json`, already read on every poll for quiet hours.

## Self-Check: PASSED

- stub-server/test_update_policy_offer.py, stub-server/byos_server.py, stub-server/VENDOR.md exist and are committed.
- Commits 55bc74aa (tests), 7f61e068 (feature), afe70644 (notice) are ancestors of HEAD.
