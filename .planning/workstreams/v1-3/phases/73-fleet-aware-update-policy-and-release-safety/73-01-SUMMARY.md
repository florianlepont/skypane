---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 01
subsystem: firmware-offer
tags: [ota, update-policy, recommended-release, device-server, registry]
requires: []
provides:
  - "server/firmware/versions.py: typed version helpers and result tokens"
  - "server/firmware/offer_policy.py: OfferInputs, OfferDecision, REASONS, scheduled_rules, eligibility, decide_offer"
  - "policy object (recommended pointer) in every type registry document, and registry.set_recommended"
  - "device display path decides the offer through decide_offer"
affects: [73-02, 73-03, 73-04, 73-05, 73-06, 73-07]
tech-stack:
  added: []
  patterns:
    - "pure typed decision module with injected schedule rule set"
    - "expand-only storage: an empty policy is never written to disk"
key-files:
  created:
    - server/firmware/versions.py
    - server/firmware/offer_policy.py
    - server/firmware/test_offer_policy.py
    - server/firmware/test_recommended_pointer.py
    - stub-server/test_update_policy_offer.py
    - test-support/skypane_update_fleet.py
    - .planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-VALIDATION.md
  modified:
    - server/firmware/offer.py
    - server/firmware/registry.py
    - server/firmware/test_firmware_registry.py
    - stub-server/byos_server.py
    - stub-server/VENDOR.md
key-decisions:
  - "decide_offer takes an optional schedule rule set (default scheduled_rules); the device server passes one that calls firmware_registry.compute_offer, so the pinned lock-race test in test_ota_offer.py, which patches that function, still exercises the decision path and the file stays unchanged"
  - "a frame of unresolved hardware type has no target (no_target) for both sources"
  - "the recommended path reads a reported version as known for the floor check only when it parses; an unparsable one ends as not_newer, never an offer"
requirements-completed: [UPD-06, UPD-08]
duration: ~1h30
completed: 2026-12-03
status: complete
plan_head_before: 668adf2988712ab1eb9dd2d30dcc267921eb7dac
plan_head_after: 7caf6f09333f40594b6b1be917c901577e7b053c
actuals:
  tokens: 24800
  tasks: 3
  commits: 3
---

# Phase 73 Plan 01: Recommended-release pointer end to end Summary

A release recorded as the recommended release of a hardware type is now offered, through the real device server, to every automatic frame of that type that runs an older build; with no pointer recorded (the day-one state) nothing is offered to anybody, the live frame included.

## What was built

- `server/firmware/versions.py` (typed leaf): `FLOOR_VERSION`, `MAX_ATTEMPTS`, `VERSION_RE`, `VERSION_MAX_LEN`, `RESULT_TOKENS`, `COUNTED_FAILURES`, `parse_version`, `at_or_above_floor`, moved out of `offer.py` unchanged in value; `offer.py` and `registry.py` re-export them.
- `server/firmware/offer_policy.py` (typed, pure): the schedule rule set (`scheduled_rules`, a faithful port of the former `compute_offer` body with the reason of the first refusing rule), the recommended source (integrity, same version, floor, upgrade-only), `eligibility` and `decide_offer` (quiet hours then battery, only for the sources in `_POLICY_GATED_SOURCES`). `compute_offer` is now a delegate returning element 0.
- `server/firmware/registry.py`: the `policy` object in every normalised document (only `recommended` is parsed here; the four other keys stay at their empty default), omitted from disk while empty (`_serialisable`), and `set_recommended` (refuses `unknown`, `bench`, `below_floor`, `image_missing`; stores the pointer with `critical` False and summaries cut to 300 characters).
- `stub-server/byos_server.py`: `_record_device_report_and_offer` takes `battery_mv` and `battery_min_mv` (the profile recover level from the display handler), builds `OfferInputs`, evaluates the frame's saved quiet-hours window with the existing readers, and records the schedule id on the `offered` event only for the schedule source. The result-event append moved into a helper. `VENDOR.md` item 13 added, item 12 amended.
- Tests: pure offer table (`test_offer_policy.py`), pointer and storage tests (`test_recommended_pointer.py`), real-server tests (`stub-server/test_update_policy_offer.py`): three frames of one type, install by one frame leaves the others offered, day-one inertness with byte-identical legacy registry, quiet hours, battery boundary. Seeder `test-support/skypane_update_fleet.py`.
- `73-VALIDATION.md` for the phase.

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 | c955f524 | feat(73-01): offer the recommended release to every automatic frame of its type |
| 2 | 3385f7d3 | test(73-01): pin day-one inertness and the gates of the recommended path |
| 3 | 7caf6f09 | docs(73-01): validation contract for the fleet-aware update policy phase |

## Verification

- Quick set (`server/firmware`, `test_ota_offer.py`, `test_ota_fleet_regression.py`, `test_hw_claim.py`, `test_update_policy_offer.py`, `test_measured_fields_freeze.py`): 521 passed.
- `./scripts/run-all-tests.sh`: 14381 passed, 4799 skipped, 168 failed, coverage 96.39 (floor 96, reached). The 168 failures are in deploy shell tests, golden and screen-mask renders, history maintenance, pairing image and two companion fixture tests; the same 168 fail identically on the base commit (checked in a detached worktree of 668adf29 on this macOS host). None touches this plan.
- ruff over the repository, `mypy` (85 files) and the strict-flag mypy of `versions.py` and `offer_policy.py`, the 80-line function gate, the comment-history and SPDX checks: all clean.
- Mutation checks, each reverted: dropping the empty-policy omission in `_serialisable` fails the day-one HTTP test and two pointer tests; emptying `_POLICY_GATED_SOURCES` fails seven battery and quiet-hours tests.
- `stub-server/test_ota_offer.py`, `test_measured_fields_freeze.py` and the freeze list: no diff against `main`.

## Deviations from Plan

**1. [Rule 3 - Blocking] Injected schedule rule set in `decide_offer`**
- **Found during:** Task 1 verification.
- **Issue:** `test_ota_offer.py::test_cancel_cannot_race_the_offer_decision` (pinned, must stay unchanged) patches `firmware_registry.compute_offer` on the device-server module to hold the offer decision open while a cancel runs. With the decision moved to `offer_policy`, the patch was no longer reached and the test hung until its join timeout.
- **Fix:** `eligibility` and `decide_offer` accept an optional `schedule_rules` callable (default `scheduled_rules`); the device server passes `_schedule_rules`, which calls `firmware_registry.compute_offer`. Behaviour is identical; the server's reason for a schedule decision is coarse (`offered` or `no_target`) because the device response carries no reason.
- **Files:** `server/firmware/offer_policy.py`, `stub-server/byos_server.py`.
- **Commit:** c955f524.

**2. [Rule 1 - Test shape] Existing default-document assertion**
- `server/firmware/test_firmware_registry.py::test_load_registry_missing_dir_returns_defaults` compared the loaded default document with a literal dict; it now lists the `policy` key (the plan's contract says all five policy keys are present after load). The assertion is otherwise unchanged; every other existing test passes unmodified.
- **Commit:** c955f524.

**3. [Judgement] Unparsable reported version on the recommended path**
- The plan's floor rule ("reported version known and below it") and its behaviour list (`garbage` gives `not_newer`) only agree when "known" means "parses". Implemented that way; the schedule path keeps its original rule (unparsable reads as below the floor).

## Notes for later plans

- The previous in-memory `compute_offer` is untouched in behaviour; 73-05 adds the per-frame attempts to `scheduled_rules` and will need to keep the seam above.
- `server/firmware/versions.py` and `offer_policy.py` are not yet in the `pyproject.toml` mypy `files` list (73-12 owns that); they pass the strict flags when checked explicitly.
- The battery gate applies to the recommended source only; the schedule keeps today's latch and the device's own 3500 mV refusal (constant `_POLICY_GATED_SOURCES`).

## Known Stubs

None.

## Threat Flags

None. No new network endpoint, auth path or file-access pattern; no new log line (T-73-05); mitigations T-73-01 to T-73-04 are covered by the tests above.

## Self-Check: PASSED

Created files exist (versions.py, offer_policy.py, the three test files, the seeder, 73-VALIDATION.md); commits c955f524, 3385f7d3 and 7caf6f09 are ancestors of HEAD.
