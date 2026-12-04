---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 03
subsystem: firmware-offer
tags: [ota, update-policy, offer-decision, pause, critical, ask-me]
requires: ["73-01", "73-02"]
provides:
  - "server/firmware/offer_policy.py: complete gate order (integrity, paused, same_version, below_floor, not_newer, attempts, trial_pending, ask_not_accepted, then quiet_hours and battery in decide_offer)"
  - "OfferInputs.update_mode and accepted_version drive the mode gate; critical pointer lifts the mode gate only"
  - "named offer table, several-frames table, pointer-move cases and a nine-invariant sweep in server/firmware/test_offer_policy.py"
affects: [73-06, 73-07, 73-08, 73-10]
tech-stack:
  added: []
  patterns:
    - "pure decision reading only the requesting frame's rows and the type document"
    - "defensive reads of the policy maps (missing map, non-mapping row, non-int attempts read as empty or 0)"
key-files:
  created: []
  modified:
    - server/firmware/offer_policy.py
    - server/firmware/test_offer_policy.py
key-decisions:
  - "No postponement: the owner superseded the postpone design. There is no `postponed` reason, no `postponed` field on `OfferInputs`, no postponement rule in the mode gate and no postponement test or sweep axis. Ask me means: offered only once the owner accepted exactly the target version (or the release is critical); the release otherwise stays unoffered until the owner accepts or switches automatic updates on"
  - "Any update_mode other than auto reads as ask me inside the decision as well (defence in depth next to the settings normaliser)"
  - "The schedule keeps the injected schedule_rules seam from 73-01; scheduled_rules is unchanged in behaviour and its type-wide attempts stay until the per-device plan"
requirements-completed: [UPD-02, UPD-03, UPD-04, UPD-06, UPD-08]
duration: ~50min
completed: 2026-12-03
status: complete
plan_head_before: f15c075db1ffd4a6e6eb2df6083421650a99be5f
plan_head_after: 2590541fec03ac190608498f93597012a779202a
actuals:
  tokens: 22000
  tasks: 2
  commits: 3
---

# Phase 73 Plan 03: Complete offer decision Summary

The pure offer decision now carries every brake and owner choice as one tested rule: a paused release is never offered through either source, a frame that used up 3 attempts on a release or whose newest result is a trial of the build it runs is held, an ask-me frame is offered the recommended release only after its owner accepted exactly that version, and a critical release lifts that one gate and nothing else (quiet hours, battery, pause, attempts, trial and upgrade-only still hold it).

## Scope change recorded

The plan text specified a bounded postponement (a `postponed` reason, `OfferInputs.postponed`, "ask again once it ends", expired and active postponement rows and a postponed sweep axis). The owner superseded that design and 73-02 already dropped the stored key. All postponement requirements, interfaces and tests were dropped, not stubbed: `REASONS` loses `postponed`, `OfferInputs` loses `postponed`, the mode gate is `auto` passes, `ask` passes on an exact accept or a critical pointer, else `ask_not_accepted`; the sweep has no postponed axis (product of 3 x 2 x 3 x 3 x 7 x 2 x 4 x 6 x 2 = 36288 cases). The `critical` invariant I8 therefore reads: switching critical on changes a decision only when the non-critical reason was `ask_not_accepted`.

## What was built

- `server/firmware/offer_policy.py`
  - Recommended source: `integrity`, `paused`, `same_version`, `below_floor`, `not_newer` (`_version_gate`), `attempts` (`_device_attempts`: persisted `policy.devices[target][device].attempts` plus this frame's own result events with `seq > reconciled_seq`, a counted token and `version == target`; a missing or unreadable map reads as 0), `trial_pending` (`_trial_pending`: newest result by seq is `trial` for the running version), then `_mode_gate`.
  - Schedule source: `integrity`, `paused`, `scheduled_rules` (unchanged), then `trial_pending`; it still ignores the mode, quiet hours and the server battery gate and may downgrade.
  - `decide_offer` is unchanged: quiet hours then battery, only for the recommended source. The `schedule_rules` seam is preserved.
  - Every helper stays under the 80-line gate; every reason is a member of `REASONS`.
- `server/firmware/test_offer_policy.py`: 64 named table rows (`test_offer_table`), six-frame table plus the independence test, two pointer-move cases, and a 36288-case invariant sweep (nine invariants plus size and timing checks).

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 (RED) | e0fca47b | test(73-03): named offer table, several-frames table and pointer moves |
| 1 (GREEN) | 048d04b4 | feat(73-03): pause, attempts, trial and ask-me gates in the offer decision |
| 2 | 2590541f | test(73-03): invariant sweep over the whole offer decision space |

## Verification

- RED run before the implementation: 28 failures in the new file; after the implementation 124 passed.
- `pytest server/firmware/test_offer_policy.py -k table`: 70 passed (64 offer-table rows, 6 frames); `-k invariant`: 10 passed; the whole sweep builds and decides in about 0.55 s, the slowest invariant walk 0.16 s (limit 10 s).
- Quick set (`server/firmware`, `stub-server/test_ota_offer.py`, `test_ota_fleet_regression.py`, `test_update_policy_offer.py`, `test_measured_fields_freeze.py`): 579 passed.
- `./scripts/run-all-tests.sh`: 14532 passed, 4799 skipped, 168 failed, coverage 96.40 (floor 96, reached). The 168 failures are the same known baseline set (deploy shell tests, golden renders, screen masks, pairing image, history maintenance, a few companion/server ones on this host); none is in a file this plan touches, and the failure count is identical to the base (168).
- ruff (repository), `mypy` (85 files), strict-flag mypy of `server/firmware/offer_policy.py`, `scripts/check_function_size.py check --max 80 server` (1399 functions), `check_comment_history.py check` and `check_spdx_headers.py check`: clean.
- `git diff --quiet main -- stub-server/test_ota_offer.py stub-server/test_measured_fields_freeze.py` exits 0; golden hashes and v1.2 tests untouched.
- Mutation checks (each applied by hand to `offer_policy.py`, seen to fail the named invariant, reverted; the file is clean at HEAD): critical skipping quiet hours fails I4 (and I8); no battery gate fails I5; no pause check on the recommended path fails I6; ask passing on any accept fails I7; critical also lifting the attempts gate fails I8; a tie on the version number allowed fails I3; the quiet-hours withhold keeping its offer fails I1, I4 and I5; another frame's persisted attempts read into this frame's count fails I9; a wrong size in the offer fails I2.

## Deviations from Plan

**1. [Owner decision] Postponement dropped** (see Scope change above). No test, field or reason was kept for it.

**2. [Judgement] Invariant I9 and other frames' events**
- The decision receives only the requesting frame's report entry, so another frame's events cannot reach it by construction. I9 varies everything of other frames that does reach the decision through the type document: their persisted attempts (for the target and another version), `last_result`, breaker evidence, and an installation of the open schedule.

**3. [Judgement] Order of integrity and the schedule rules**
- The schedule source checks the release's integrity and type before the pause and before `scheduled_rules`, as the plan's gate order states. For an open schedule whose release is missing or of another type the reason is therefore `integrity` even when the frame already runs that version (it was `same_version`); the offer is None either way, and `scheduled_rules` itself is unchanged, so `compute_offer` and its tests are byte-for-byte in behaviour.

No auto-fix of `offer_policy.py` was triggered by the sweep: every invariant held on the first run.

## Notes for later plans

- The per-device attempts reading uses the registry-level `reconciled_seq`; the per-device reconcile plan will persist `policy.devices[...].attempts` and this reading will then see the persisted value plus an empty tail.
- The device server (not touched here) still builds `OfferInputs` without `update_mode` and `accepted_version`, so every frame reads as automatic until the device-server plan passes `offer_settings(...)`.
- `server/firmware/offer_policy.py` is still outside the `pyproject.toml` mypy `files` list (owned by the documentation plan); it passes the strict flags when checked explicitly.
- STATE.md and ROADMAP.md progress were not updated here (the caller owns tracking for this stacked branch).

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path, file-access pattern or log line. Mitigations T-73-09 (critical lifts only the mode gate: I4, I5, I8 and named rows), T-73-10 (pause checked before every other rule on both sources, also after acknowledgement: I6 and named rows) and T-73-11 (decision reads only the requesting frame's rows: I9 and the six-frame table) are covered by the tests above.

## Self-Check: PASSED

`server/firmware/offer_policy.py` and `server/firmware/test_offer_policy.py` exist; commits e0fca47b, 048d04b4 and 2590541f are ancestors of HEAD.
