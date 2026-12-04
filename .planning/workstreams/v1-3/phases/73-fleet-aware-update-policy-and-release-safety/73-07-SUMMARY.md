---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 07
subsystem: frame-update-view
tags: [ota, update-policy, view-model, per-frame, privacy]
requires: ["73-02", "73-05"]
provides:
  - "server/firmware/frame_update.py: OWNER_STATES, LastResult, FrameUpdateState, frame_update_state, FrameRow, frame_rows, document_type"
  - "server/firmware/offer.py: update_view(registry, report, now, device_id=None); release rows carry recommended, paused, critical; the view carries policy"
  - "companion/firmware_frames.py: frame_mac, frame_update_for, type_rows_for"
affects: [73-08, 73-09, 73-10, 73-11, 73-12]
tech-stack:
  added: []
  patterns:
    - "owner state derived from one offer_policy.eligibility call; the quiet-hours hold from offer_policy.decide_offer with a battery at the install level"
    - "the MAC is read inside one companion helper and used only to pick the frame's own report entry and rows"
key-files:
  created:
    - server/firmware/frame_update.py
    - server/firmware/test_frame_update.py
    - companion/firmware_frames.py
    - companion/test_firmware_frames.py
  modified:
    - server/firmware/offer.py
    - server/firmware/test_firmware_registry.py
key-decisions:
  - "No postponement: the owner superseded the postpone design. OWNER_STATES is none, available, pending, critical; FrameUpdateState and FrameRow have no postponed-until field; a test asserts there is no postponed state or field"
  - "The owner state comes from offer_policy.eligibility (offered -> pending or critical, ask_not_accepted -> available, anything else -> none); a table test compares it with decide_offer over pointers, running versions and settings"
  - "A due update is held (held = quiet_hours) when decide_offer, given a battery at the install level, would withhold it for quiet hours; a scheduled install is never held, as in the offer rule"
  - "critical is the pointer's flag on the target of a due update: an ask-me frame that has not accepted it reads critical, an automatic or accepting frame reads pending with critical true"
requirements-completed: [UPD-07, UPD-02, UPD-05]
duration: ~50min
completed: 2026-12-03
status: complete
plan_head_before: 31b3db25513877136ff6571a5bd136b8a1b58117
plan_head_after: b086ed9e
actuals:
  tokens: 15500
  tasks: 3
  commits: 6
---

# Phase 73 Plan 07: Per-frame update facts Summary

For any one frame the server can now say what it runs, when it last reported, how its last installation ended and which update state it is in, from that frame's own data and the same offer rules the device server applies; an administrator gets one row per frame of a type, and the companion maps a frame to its report key inside one helper so no MAC reaches a template.

## What was built

- `server/firmware/frame_update.py` (typed, pure). `frame_update_state(registry, device_report, device_id, settings, now)` builds `OfferInputs` from the frame's `OfferSettings` and calls `offer_policy.eligibility` once; the owner state, target, reason and attempts (`offer_policy._device_attempts`, persisted rows plus unreconciled events) follow from that decision. Last result is `policy.last_result[device_id]` when present, else the frame's newest `installed` or counted-failure result event (`rollback` for the rollback token, `failed` otherwise). A None device id or a frame missing from the report has no running version and nothing due. `frame_rows` lists the frames of the document's type in the report sorted by device id, each with its own mode, attempts and reason.
- `server/firmware/offer.py`: `update_view(..., device_id=None)` (None keeps the most recent frame of the type; a named frame uses its own report entry, an unknown frame or one of another type reads as unknown). Release rows gain `recommended`, `paused` (None or `{by, reason, frames, at}`) and `critical`; the view gains `policy = {recommended: None or {version, critical, set_at, summary}, paused: [rows sorted by version]}`. A document without a policy, or with a malformed one, gives an empty policy. The Update page renders nothing new, so `companion/testdata/update_page_one_type_golden.json` has no diff against `main`.
- `companion/firmware_frames.py`: `frame_mac` (read-only fleet connection, `fleet_db.get_device`, None on any error or for a frame without a row), `frame_update_for(ctx, device)` (owner facts as plain values, no id, MAC or token; summary in the request language, then English, then the release's first note) and `type_rows_for(ctx, hardware_type)` (one row per companion frame of the type keyed by companion id and name; a frame the report does not list yet gets a row with nothing running). The registry and report are read from `ctx.root_state_dir or ctx.state_dir`; a hardware type this host cannot use reads as nothing due.

## Tests

- `server/firmware/test_frame_update.py` (38): every behaviour of the plan table (pending, held, available, accepted, critical, paused, floor, on the pointer, 3 attempts, rollback keeping the previous build running, fallback to a `fail-hash` event, two frames never affecting each other, rows of the type only, None id), the scheduled source, and a table test against `decide_offer`.
- `server/firmware/test_firmware_registry.py` (+11, existing tests untouched): per-frame view, unaffected by the other frame's report, unknown and other-type frames, flags and policy summary, missing and malformed policy.
- `companion/test_firmware_frames.py` (26): two frames of one type seeded through `seed_two_device_fleet`, releases published and promoted through the registry, report written as JSON. MAC lookup, own facts, language fallbacks, leak tests (MAC pattern, both frames' MACs, tokens, the secret, the other frame's versions, no identifier keys), admin rows. A mutation that hands the helper another frame's key fails four tests.

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 (RED) | d4f09ce0 | test(73-07): per-frame update state and administrator rows |
| 1 (GREEN) | 466cd8af | feat(73-07): pure per-frame update state and administrator rows |
| 2 (RED) | 42902f87 | test(73-07): update view for one frame and policy flags on release rows |
| 2 (GREEN) | b7718e73 | feat(73-07): update view for one named frame with the policy flags |
| 3 (RED) | 1d87c355 | test(73-07): companion frame update facts and administrator rows without a MAC |
| 3 (GREEN) | b086ed9e | feat(73-07): companion frame update facts with the MAC kept inside one helper |

## Deviations from Plan

**1. [Owner decision] Postponement dropped.** The plan text carries a "postponed" owner state, `postponed_until` fields and a postponement test row (D-07). D-07 is superseded: there is no postponement anywhere (`update_settings` and `OfferInputs` have none). `OWNER_STATES` is `("none", "available", "pending", "critical")`, `FrameUpdateState` and `FrameRow` have no postponed fields, and the postponed and expired-postponement behaviours were not written, not stubbed. With automatic updates off the promoted release stays `available` until the owner accepts it.

**2. [Judgement] `frame_update.py` imports `server.hardware` (for `LEGACY_KEY`) as well as the three modules the plan names.** The document type and a report entry's type (legacy when unstamped) are needed to build `OfferInputs` and to filter rows; `hardware.py` is a typed leaf already in the mypy list.

**3. [Judgement] `offer_policy._device_attempts` is called across modules.** `offer_policy.py` is outside this plan's files, so a public alias was not added; reusing the private function avoids a second copy of the attempts rule. A later plan that may touch `offer_policy.py` can expose it under a public name.

**4. [Judgement] Shape details the plan left open.** `held` is also set for a critical update (critical offers are held by quiet hours); `target_version` and the summaries are empty when the state is none; the policy's `paused` rows are ordered ascending by parsed version; a frame of another type, or one missing from the report, reads as unknown in `update_view(device_id=)`.

## Verification

- `server/firmware`, `stub-server/test_ota_offer.py`, `stub-server/test_measured_fields_freeze.py`: 748 passed; `companion/test_firmware_frames.py`, `test_update_page.py`, `test_suite_guards.py` and `server/firmware/test_firmware_registry.py` pass.
- Strict-flag mypy of `server/firmware/frame_update.py`, repository mypy (85 files), ruff, `scripts/check_function_size.py check --max 80` (server and companion), `check_comment_history.py` and `check_spdx_headers.py`: clean.
- `git diff --quiet main -- companion/testdata/update_page_one_type_golden.json` exits 0; v1.2 tests, `test_measured_fields_freeze.py` and golden hashes untouched.

- `./scripts/run-all-tests.sh`: 14745 passed, 4799 skipped, 168 failed, coverage 96.43 (floor 96 reached). The 168 failures are the known baseline set (deploy shell tests, golden and screen-mask renders, pairing image, history maintenance, a few companion/server ones on this host), the same count as at base; none is in `server/firmware`, `stub-server`, `companion/test_firmware_frames.py` or `companion/test_update_page.py`.

## Notes for later plans

- `frame_update.py` is not yet in the `pyproject.toml` mypy `files` list (73-12 owns the list); it passes the strict flags when checked explicitly. `companion/firmware_frames.py` is untyped glue and is not listed either.
- The owner dict key `summary` is already in the request language; pages need no further lookup. Pages must render only these dicts, never a device report key.
- Device report keys are MACs: the admin rows and owner facts are keyed by the companion frame id, so a template can never echo a report key.

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or file-access pattern; the only new read is the frame's own `device_config.json` and the read-only fleet connection `device_scope` already opens. T-73-24 (no MAC in any returned dict, asserted on both functions), T-73-25 (two-frame tests at the pure, view and companion layers) and T-73-26 (the owner state is `eligibility`'s decision, compared with `decide_offer` over a table) are covered.

## Self-Check: PASSED

`frame_update.py`, `test_frame_update.py`, `firmware_frames.py`, `test_firmware_frames.py` and this summary exist; commits d4f09ce0, 466cd8af, 42902f87, b7718e73, 1d87c355 and b086ed9e are ancestors of HEAD.
