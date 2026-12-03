---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 05
subsystem: firmware-reconcile
tags: [ota, update-policy, reconcile, breaker, per-frame-attempts]
requires: ["73-03", "73-04"]
provides:
  - "server/firmware/offer.py: reconcile split into per-event folding (_fold_event, _fold_installed, _fold_failure), per-frame rows (_record_install, _record_failure) and the schedule settlement (_settle_schedule); BREAKER_EARLY_WINDOW_S and BREAKER_DISTINCT_FRAMES with _note_early_failure and _trip_breakers"
  - "compute_offer and scheduled_rules take device_id=None; the schedule's attempts rule is per frame when a device id is given, through the injected schedule_rules seam as well"
  - "server/firmware/registry.py: apply_reconcile writes whenever reconcile changed the document and logs a breaker pause by version and type only"
affects: [73-06, 73-07, 73-08, 73-09, 73-12]
tech-stack:
  added: []
  patterns:
    - "the schedule rule set is judged on a per-frame view of the document (the schedule's attempts replaced by the frame's own persisted count), so an injected rule set needs no new parameter"
    - "rows written by reconcile respect the loader's typed bounds (attempts at most 12, tokens in RESULT_TOKENS, device ids 1 to 64 characters)"
key-files:
  created:
    - server/firmware/test_reconcile_policy.py
    - stub-server/test_update_policy_fleet.py
  modified:
    - server/firmware/offer.py
    - server/firmware/offer_policy.py
    - server/firmware/registry.py
    - server/firmware/test_firmware_registry.py
key-decisions:
  - "Per-frame attempts reach the injected schedule_rules seam without changing its signature: offer_policy._scheduled_for_frame hands the rule set a document whose schedule.attempts is the frame's own persisted count, and the rule set's existing tail of the frame's unreconciled events then completes it. The device server's own rule set (compute_offer without a device id) therefore already judges each frame separately; stub-server/byos_server.py needed no edit"
  - "The schedule's own attempts and last_result are still written (read by the previous release) but never fail the schedule alone; with a device id they are ignored by the offer rule"
  - "The breaker evidence is keyed by the event's version and recorded only for a release that is the recommended pointer (anchor: set_at, which wins) or the scheduled version (anchor: scheduled_at); the window is half open, [anchor, anchor + 72 h)"
  - "An unreadable event time counts as the reconcile time; an unreadable anchor leaves no evidence; a naive ISO time reads as UTC"
  - "A schedule install that completes after another frame exhausted its attempts earlier clears the schedule and reports only the installed outcome (the exhaustion's failed outcome is reported in the batch that observed it)"
requirements-completed: [UPD-05, UPD-08]
duration: ~60min
completed: 2026-12-03
status: complete
plan_head_before: a46d5bc80ed71db29d2516be4a2224c115d81204
plan_head_after: 9efeecaad3d769d1ffd4cd978815a7475a455a15
actuals:
  tokens: 24000
  tasks: 3
  commits: 5
---

# Phase 73 Plan 05: Failure accounting per frame and the breaker Summary

Failures are now accounted per frame and release: reconcile keeps each frame's attempts, last result and early-failure evidence in the type document's policy, one frame's third failure stops only that frame (a schedule fails only when a frame used up its attempts and no other frame of the type is still due), and a release pauses itself for the type when two different frames fail or roll back from it within 72 hours of its promotion or schedule.

## What was built

- `server/firmware/offer.py`
  - `reconcile` keeps its signature and return shape and is now a short driver over `_fold_event`, `_fold_installed`, `_fold_failure`, `_record_install`, `_record_failure`, `_trip_breakers` and `_settle_schedule` (all under the 80-line gate).
  - Installed: the frame's row gets `installed_at` (first time only, then the release's `installed_at` list gets the time once), `last_result` is `installed`; `installed_by` and the type-level outcome are exactly as before for the current schedule id.
  - Counted failure: the frame's row gets `attempts + 1` (capped at 12), `last_token`, `last_at`; `last_result` is `failed` or `rollback`; the schedule's `attempts` and `last_result` stay informational; the type-level `last_outcome` rollback behaviour is unchanged.
  - Only a release of the document, and a device id of 1 to 64 characters, is accounted (bounds growth).
  - `_settle_schedule`: when no frame of the type is still due (the per-frame rule decides), the schedule is cleared if a frame installed it in the batch, else marked `failed` with `failed_at` and the `failed` outcome when a frame used up its attempts in the batch; otherwise it is left alone. The `failed` outcome is also reported when the same batch cleared the schedule (as before).
  - `compute_offer(..., device_id=None)`; `_a_frame_is_still_due` passes the frame's id.
  - Constants `BREAKER_EARLY_WINDOW_S = 72 * 3600` and `BREAKER_DISTINCT_FRAMES = 2`, `_note_early_failure` (evidence `{"token", "at"}` per version and frame) and `_trip_breakers` (`policy.paused[V] = {"by": "breaker", "at": now, "reason": "early_failures", "frames": n, "tokens": sorted distinct}`, outcome `("paused", V, "early_failures")`; an existing pause, administrator's included, is never replaced).
- `server/firmware/offer_policy.py`: `scheduled_rules(..., device_id=None)` and `_scheduled_for_frame`; `_scheduled_decision` hands the (default or injected) rule set the per-frame view. The `schedule_rules` seam and `ScheduleRules` type are unchanged.
- `server/firmware/registry.py`: `apply_reconcile` saves when `new_registry != registry` and prints `firmware_registry: release <version> paused for type <type> (early_failures)` to stderr for each `paused` outcome; no device id, no MAC.
- Tests: `server/firmware/test_reconcile_policy.py` (52 tests: per-frame schedule and recommended accounting, the half-open window, anchors and their priority, cross-batch evidence, admin pause kept, replay, the loader round trip of every written row, wrapper, log line, resume) and `stub-server/test_update_policy_fleet.py` (three scenarios over the real device server).

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 (RED) | 44bf1ee8 | test(73-05): per-frame attempts and last results in reconcile |
| 1 (GREEN) | 3b920862 | feat(73-05): failure accounting per frame and release in reconcile |
| 2 (RED) | 0d22933f | test(73-05): breaker over two frames, its window and its resume |
| 2 (GREEN) | 60f6ca41 | feat(73-05): early-failure breaker and whole-document reconcile write |
| 3 | 9efeecaa | test(73-05): several frames of one type through the device server |

## Verification

- Plan verification set (`server/firmware`, `server/test_firmware_reconcile.py`, `test_ota_offer`, `test_ota_fleet_regression`, `test_update_policy_offer`, `test_measured_fields_freeze`): 727 passed; the HTTP files together 77 passed, none skipped.
- `./scripts/run-all-tests.sh`: 14659 passed, 4799 skipped, 168 failed, coverage 96.42 (floor 96 reached). The 168 failures are the known baseline (deploy shell tests, golden and screen-mask renders and a few companion/server ones on this host), identical in count to the base, none in `server/firmware`, `stub-server` or a file this plan touches.
- ruff (repository), mypy (85 files), strict-flag mypy of `offer_policy.py`, `scripts/check_function_size.py check --max 80`, `check_comment_history.py` and `check_spdx_headers.py`: clean.
- `git diff --quiet main -- stub-server/test_ota_offer.py stub-server/test_measured_fields_freeze.py stub-server/measured_fields_freeze.json server/test_firmware_reconcile.py` exits 0; golden hashes and the v1.2 per-type integrity tests untouched.
- Mutations, each applied by hand and reverted: `BREAKER_DISTINCT_FRAMES = 1` fails 9 tests (the single-frame test, the window test, the cross-batch and resume tests among them); a closed window end (`<=`) fails `test_the_window_is_half_open_from_the_promotion`.

## Deviations from Plan

**1. [Judgement] Per-frame attempts reach the injected seam through a per-frame document view, and `stub-server/byos_server.py` is not edited.**
- The device server injects `_schedule_rules` (calls `compute_offer` without a device id). Adding a device-id parameter to the seam would have forced an edit outside this plan's files. Instead `scheduled_rules` with a `device_id`, and `_scheduled_decision` for any rule set, evaluate on a document whose schedule `attempts` is the frame's own persisted count. The plan's `device_id=` key link is kept (`_a_frame_is_still_due` and `compute_offer`); the real-server scenario three proves the seam end to end.

**2. [Test rewrites, as the plan anticipated] Two tests in `server/firmware/test_firmware_registry.py` changed setup only, with a new helper `_prior_failures`.**
- `test_reconcile_third_failure_marks_failed_and_reports_the_outcome`: old setup `_schedule_doc(attempts=2)` (prior failures on the schedule counter); new setup also gives the frame's own row 2 attempts (`policy.devices[v][frame]`). Assertions unchanged.
- `test_reconcile_does_not_wait_for_a_frame_the_offer_rule_refuses`, second case: old setup `_schedule_doc(attempts=MAX_ATTEMPTS - 1)` with frame B failing once; new setup also gives frame B a row of `MAX_ATTEMPTS - 1` attempts. Assertions unchanged (schedule cleared, `failed` outcome present).
- No other existing test needed a change; `server/test_firmware_reconcile.py` passes unchanged.

**3. [Judgement] Release install history for the recommended path.** An `installed` result for a release of the document with no current schedule now also appends to the release's `installed_at` (once per frame), as the contract states; previously only the schedule path did. A stale-schedule install of a version that is not in the document still only refreshes `last_outcome`, as before.

**4. [Judgement] `last_outcome` when a batch both installs and exhausts.** When the schedule is cleared because a frame installed it, `last_outcome` stays `installed` (the `failed` outcome is still reported); previously the later event decided it. A schedule that is marked failed sets `last_outcome` to `failed` with `back_on` the exhausted frame's running version, as before.

## Notes for later plans

- An in-progress schedule written by the previous release carries its counter on the schedule, not on frame rows, so after the upgrade each frame gets up to 3 fresh attempts on it. The runbook in 73-12 must say to check for an active schedule before deploying.
- Device report keys (and so the ids in `policy.devices`, `last_result`, `breaker`) are the frames' MAC addresses, as in `installed_by` today; the state files are private and the log line carries only version and type. Pages must not echo them to other owners.
- The previous release, if rolled back to, reads only the schedule's informational counters, so several frames' failures can fail a schedule type-wide again (the old behaviour).
- `apply_reconcile` outcomes now include `("paused", version, "early_failures")`; the poll loop ignores outcomes, so nothing changes there; a notification plan can consume it.
- STATE.md, ROADMAP.md and REQUIREMENTS.md were not advanced (tracking is left to 73-13, as in the earlier plans of this phase).

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or file-access pattern. T-73-16 (the breaker needs two distinct device ids, one frame only exhausts its own attempts: `test_one_frames_repeated_failures_never_pause_the_release`, scenario one), T-73-17 (scenario two), T-73-18 (log line asserted exactly and free of any frame id or MAC pattern, in the pure and the HTTP test) and T-73-19 (only releases of the document and usable device ids are accounted; attempts capped at the loader's bound; round-trip tests) are covered.

## Self-Check: PASSED

`server/firmware/test_reconcile_policy.py`, `stub-server/test_update_policy_fleet.py` and this summary exist; commits 44bf1ee8, 3b920862, 0d22933f, 60f6ca41 and 9efeecaa are ancestors of HEAD.
