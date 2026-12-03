---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 02
subsystem: device-config
tags: [ota, update-policy, device-config, per-frame-settings]
requires: ["73-01"]
provides:
  - "server/update_settings.py: UPDATE_MODE_AUTO/ASK, UPDATE_MODES, normalise_update_mode, normalise_accepted_version, OfferSettings, offer_settings"
  - "device_config.json keys update_mode (only as ask) and update_accepted_version (only when set)"
  - "save_device_config(update_mode=, update_accepted_version=) and CLEAR_UPDATE_ACCEPTED"
affects: [73-06, 73-07, 73-10, 73-11]
tech-stack:
  added: []
  patterns:
    - "keys omitted from the file while at their defaults, so an untouched frame keeps its bytes"
    - "typed leaf imported by the config module, never the reverse"
key-files:
  created:
    - server/update_settings.py
    - server/test_update_settings.py
  modified:
    - server/device_config.py
    - server/test_retired_notifications.py
    - server/test_config_history.py
    - companion/test_config_page_02.py
key-decisions:
  - "No postponement: the owner superseded the postpone design. There is no postponed-until key, no postpone presets and no 30-day ceiling; only the update mode and the accepted version are stored"
  - "OfferSettings carries mode, accepted_version and in_quiet_hours (no postponed field)"
  - "A stored update_mode of auto, an absent key and an unreadable file all read as automatic; any other stored value reads as ask me"
requirements-completed: [UPD-01, UPD-02]
duration: ~45min
completed: 2026-12-03
status: complete
plan_head_before: ed81ebe541aa1acbdedccaaf818b7768e9d464ad
plan_head_after: fd9c90f16fe6e3bc0baa0b299fab78631db37e44
actuals:
  tokens: 12000
  tasks: 2
  commits: 2
---

# Phase 73 Plan 02: Per-frame update settings Summary

Each frame now has its own update mode (automatic by default, the live frame included; ask me when the owner chose it or when the stored value is unrecognised) and the version its owner accepted, both in the frame's `device_config.json`, read fail-open, written under the existing config lock, and absent from the file until an owner acts.

## Scope change recorded

The plan text specified a bounded postponement (`update_postponed`, `normalise_postponed`, `postponed_until`, the 1/7/30 day presets and the 30-day ceiling). The owner superseded that design: there is no postpone and no postponed-until key. With automatic updates off, the promoted release stays offered until the owner installs it or switches automatic updates on. Every postponement requirement, interface and test of the plan was dropped, not stubbed. Consequences against the plan text: two new keys instead of three, a loader returning fifteen keys instead of sixteen, `OfferSettings` without a `postponed` field, and a test that `save_device_config` has no postponement keyword and that a stray stored `update_postponed` never reaches a caller.

## What was built

- `server/update_settings.py` (typed leaf, standard library plus `server.device_policy` and `server.firmware.versions`): the mode vocabulary, the two normalisers (total, never raise) and `offer_settings(cfg, now_epoch)`, whose `in_quiet_hours` reads the frame's own window and zone through `quiet_hours_status`; a hostile clock reads as not in quiet hours.
- `server/device_config.py`: the loader returns `update_mode` and `update_accepted_version` through the normalisers; `_validate_update_settings` rejects an invalid mode or version before anything is written; `_merged_update_keys` writes `update_mode` only as `ask` and the version only when set (None carries forward, `update_mode="auto"` removes the key, `CLEAR_UPDATE_ACCEPTED` removes the version). `_merged_config` and `save_device_config` stay under the 80-line gate.
- `server/test_update_settings.py` (67 behaviour tests): normaliser tables, quiet-hours view (including a non-Paris zone), fail-open reads, round trips, invalid values leaving the bytes unchanged, byte identity of an untouched legacy file, no update key after saves of other fields, a previous-release loader copy reading a file that holds the new keys with every old key intact, a save by those old rules dropping the keys (frame reads automatic again), and concurrent saves of different fields keeping all of them.

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 | 164e1eb8 | feat(73-02): typed per-frame update settings leaf |
| 2 | fd9c90f1 | feat(73-02): store the update mode and accepted version in device_config.json |

## Verification

- Targeted: `test_update_settings.py`, `test_retired_notifications.py`, `test_device_config_layout.py`, `test_config_history.py`, `test_config_page_02.py`, `companion/test_export_battery_device.py`: all pass.
- `./scripts/run-all-tests.sh`: 14448 passed, 4799 skipped, 168 failed, coverage 96.40 (floor 96, reached). The 168 failures are the same set as at base (deploy shell tests, golden renders, screen masks, pairing image, history maintenance, a few companion/server ones on this host); none is in a file this plan touches.
- ruff, `mypy` (85 files, module list unchanged), strict-flag mypy of `server/update_settings.py`, the 80-line function gate (1391 functions), comment-history and SPDX checks: clean.
- `stub-server/test_measured_fields_freeze.py`, the golden hashes and the v1.2 tests: untouched and green.

## Deviations from Plan

**1. [Owner decision] Postponement dropped** (see Scope change above).

**2. [Rule 1 - Test shape] Loader key-count literals in existing tests**
- Three existing tests compare the full `load_device_config` dict or its key count with a literal, so adding keys to the loader broke them. Only the expected values were extended by `"update_mode": "auto", "update_accepted_version": None` (and 13 became 15 with its message): `server/test_retired_notifications.py` (the plan's declared edit, 15 rather than 16), `server/test_config_history.py` (nine literals) and `companion/test_config_page_02.py` (one literal; not listed in the plan). No assertion was weakened, skipped or deleted.
- **Commit:** fd9c90f1.

**3. [Judgement] Plan-head ledger**
- The per-plan commit ledger file was not created before the first commit; `commits: 2` was measured with `git rev-list --count ed81ebe5..HEAD` after the second commit and matches `plan_head_before`/`plan_head_after` above.

## Notes for later plans

- 73-06 reads `offer_settings(load_device_config(state_dir), now)`; an unreadable file reads as automatic, which still offers nothing until an administrator promotes a release.
- `server/update_settings.py` is not yet in the `pyproject.toml` mypy `files` list (the plan assigns the list to 73-12); it passes the strict flags when checked explicitly.
- `ARCHITECTURE.md` and the 73-VALIDATION postponement rows (if any) need to drop postponement when 73-10, 73-11 and 73-12 run.
- The STATE.md and ROADMAP.md progress updates were not made here (the caller owns tracking for this stacked branch).

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or file-access pattern. T-73-06 (unknown mode reads as ask me), T-73-07 (invalid values raise before writing, malformed stored values read as absent) and T-73-08 (writes stay under the existing save lock and file lock) are covered by the tests above.

## Self-Check: PASSED

`server/update_settings.py`, `server/test_update_settings.py` exist; commits 164e1eb8 and fd9c90f1 are ancestors of HEAD.
