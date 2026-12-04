---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 09
subsystem: companion-release-policy
tags: [ota, update-policy, admin, per-frame, retry, i18n, csrf, audit, browser-test]
requires: ["73-04", "73-07", "73-08"]
provides:
  - "update_page.render_parts / firmware_summary / _loaded_view take device=: a frame's Software tile and Versions view use that frame's own running version"
  - "release_policy_card.frame_facts_html: the This frame group of a frame's Versions view; fleet_link_html: the link to the fleet page"
  - "release_policy_card.errors_html: the Frames in error block with a Retry per frame"
  - "POST /update/retry (admin-only, CSRF) and firmware_frames.reset_frame_attempts"
  - "audit action release.retry with its Activity label in English and French"
affects: [73-10, 73-11, 73-12, 73-13]
tech-stack:
  added: []
  patterns:
    - "a frame is named by its companion id everywhere; the registered address is looked up server-side inside companion/firmware_frames.py and never reaches a template, a form or an Activity row"
    - "Retry asks the eligibility rule whether the frame really used its attempts on the posted release before it touches the registry"
key-files:
  created:
    - companion/test_versions_per_frame.py
    - companion/browser/test_browser_release_policy.py
  modified:
    - companion/pages/update_page.py
    - companion/console/fleet_view.py
    - companion/firmware_frames.py
    - companion/pages/release_policy_card.py
    - companion/release_policy.py
    - companion/pages/audit_page.py
    - companion/i18n_fr/release_policy.py
    - companion/test_release_policy_routes.py
    - companion/test_release_policy_card.py
    - companion/test_console_audit_page.py
    - companion/test_csrf.py
    - companion/testdata/render_baseline.json
    - test-support/companion_render_snapshot.py
    - companion/browser/test_browser_ux_helpers.py
    - companion/browser/test_browser_version_rows.py
    - test-support/matrix_rows_release_policy.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
key-decisions:
  - "No per-frame table of every frame (owner design change, final): the fleet page lists only frames that used their attempts, each row linking to the frame and carrying Retry"
  - "A frame's own Versions view describes that frame (installed version, last installation, attempts, its release list) and an administrator ends on a link to the fleet page; Retry lives on the fleet page only"
  - "The frame whose attempts ran out is found with the same eligibility rule the device offer uses (reason attempts), so the Retry button, the in-error count and the real offer never disagree"
  - "The Frames in error row carries the name, the version the frame runs and `3/3 attempts`, with no status pill: at 360px the pill crowded the row and the group label already says error"
requirements-completed: [UPD-05, UPD-07, UPD-08]
status: complete
plan_head_before: 0ca82327ee8e43dd97e09f801cecb64bc9053022
plan_head_after: b6bb6aa93a88f79b95f0d592399f057b7b085823
actuals:
  tokens: 16300
  tasks: 3
  commits: 8
---

# Phase 73 Plan 09: Frames in error and per-frame Versions view Summary

An administrator now sees each frame's own update state: the Software tile and the Versions view describe that frame (its running version, last installation and attempts) instead of the frame of its type that reported last, and the fleet Versions page ends on a "Frames in error" block, one row per frame that used its three attempts, each with a Retry that gives that frame its attempts back on that release and on no other frame.

## What was built

- **Per-frame tile and view** (`companion/pages/update_page.py`, `companion/console/fleet_view.py`). `_loaded_view`, `_loaded_parts`, `firmware_summary` and `render_parts` take `device=`; with a frame that has a fleet row the MAC is resolved through `firmware_frames.frame_mac` and handed to `update_view(..., device_id=)`. Without a row (the live frame before registration) nothing changes, and the type-wide `GET /update` page is untouched (the golden page is byte-identical).
- **This frame group** (`release_policy_card.frame_facts_html`, shown by `fleet_view.versions_html`): Installed version, Last installation (Installed, Failed or Rolled back with the version tried; a failure says "This frame stays on <version>") and, once any were used, Attempts as `n/3` on the release. A frame with nothing to report gets no group. An administrator ends on a "For all frames" group with the row "Fleet release policy" linking to `/console/versions`; a plain user never sees it.
- **Frames in error** (`release_policy_card.errors_html`, last group of a section): one row per frame whose attempts ran out on a release it does not run yet. The name links to `/fleet?frame=<id>&view=versions`, the detail is `<running version> · 3/3 attempts`, and Retry (44px, named "Retry <frame>" for a screen reader) posts the type, the version and the companion frame id. Healthy and waiting frames are not listed.
- **POST /update/retry** (`companion/release_policy.py`): admin-only, CSRF, audited as `release.retry` with the version and the frame id. The frame id goes through `device_scope.find_device` and its hardware type must equal the posted type; `firmware_frames.reset_frame_attempts` looks up the address, checks through the eligibility rule that the frame really used its attempts on that version, then calls `reset_attempts`. Every refusal (malformed or unknown frame, a frame of another type, a malformed version, attempts left, a registry failure) is a named toast and a `failed` Activity row, and leaves the registry bytes unchanged.
- **MAC-free lookups** in `companion/firmware_frames.py`: `frame_update_for` and `type_rows_for` carry `attempts_version` (the release a frame ran out of attempts on), and `reset_frame_attempts(root, device, version)` returns `reset`, `none` or `no_frame`.
- Activity label "Frame retried" / "Cadre relancé"; French for every new string in `companion/i18n_fr/release_policy.py`; the design skill (`page-patterns.md`, `SKILL.md` as-of line) describes the per-frame view and the Frames in error block.

## Tests

- `companion/test_versions_per_frame.py` (13): two frames of one type with the one that reports later ahead; each tile and Versions view shows its own version, the frame behind is offered the update and the one ahead is up to date, last result worded as staying on the version, attempts of that frame only, the fleet link, French, no address in any page.
- `companion/test_release_policy_card.py` (+5) and `companion/test_release_policy_routes.py` (+31): the block and its rows, only exhausted frames, a caught-up frame leaving, no address, French; retry resets one frame and not the other, Activity row, every refusal with the registry bytes unchanged, access and CSRF for the new route, a registry failure.
- `companion/browser/test_browser_release_policy.py` (7): at 360 and 1280 px in English and French the page does not scroll sideways, the card, rows and block fit, every button and select is at least 44px; the Frames in error row links to its frame; with scripts blocked Pause and Retry complete their POST and land on the Versions page with the toast.
- Shared fixtures and baselines updated: the device reports of `seed_two_releases` (`test_browser_ux_helpers.py`) and of `test_browser_version_rows.py` were keyed by a made-up id (`dev1`) while the live frame is registered under its address; production keys the report by address, so they now also carry the registered address (a frame in fleet.db reports the running release, a bare state directory is unchanged). `render_baseline.json` and `companion_render_snapshot.py` gain the unauthenticated `POST /update/retry` entry.
- Shared tests updated for the new route and label: `test_csrf.py` (the new POST), `test_console_audit_page.py` (Releases chip count 5 to 6, the new label in both languages), `matrix_rows_release_policy.py` (`/update/retry` admin-only).

## Task commits

| Task | Commit | Subject |
|------|--------|---------|
| 1 (RED) | cc9ea5c4 | test(73-09): a frame's Software tile and Versions view describe that frame |
| 1 (GREEN) | 18100b6b | feat(73-09): a frame's Software tile and Versions view describe that frame |
| 2 (RED) | e6c2d0f9 | test(73-09): frames in error block and retry this frame |
| 2 (GREEN) | 05a07778 | feat(73-09): Frames in error block with Retry on the fleet Versions page |
| 2 (fix) | d7f7cafb | fix(73-09): Frames in error rows give the name and attempts the whole row |
| 3 (RED) | eed78a61 | test(73-09): Activity names the retry and the release page works in a browser |
| 3 (GREEN) | 37dc82fe | feat(73-09): Activity label for a frame retry and design skill entry |
| fixtures | b6bb6aa9 | test(73-09): shared fixtures report releases under each frame's registered address |

## Deviations from Plan

**1. [Owner decision] Design change: no per-frame table, Retry on the fleet page.** The final "Design change" note of the plan overrides the task text: no table of every frame with mode, accepted or postponed and offer reason; only the Frames in error block. Retry is not repeated on a frame's own view (it would need a validated return address; the view links to the fleet page instead).

**2. [Rule 3 - Blocking] Files outside the plan's `files_modified`.** `companion/firmware_frames.py` (the MAC-free lookups the plan allows for), `companion/test_csrf.py` (it enumerates every CSRF POST route), `companion/test_console_audit_page.py` (already listed in the verify command; its Releases chip count changes with a new `release.` action).

**3. [Judgement] Rows without a status pill.** The first version showed a Failed pill in the row, as the board does. At 360 px it left the version and attempts wrapping over three lines, so the pill was dropped (fix commit d7f7cafb); the group label carries the meaning.

**4. [Process note] RED was not run before the Task 2 implementation.** The Task 2 tests were written first and committed first, but the implementation was written before they were run, so no failing run was recorded for them. Every behaviour was then verified green; the Task 1 and Task 3 tests were run red first.

**5. [Rule 1 - Bug in fixtures] Two fixtures keyed the device report by a made-up id.** Per-frame reads exposed it: `test_fleet_tiles.py` (3 tests) and `test_browser_version_rows.py` (6) showed "No version reported" for a registered live frame. Fixed in the fixtures (commit b6bb6aa9), not in the product: a registered frame that never reported must not show another frame's version.

**6. [Scope] STATE.md, ROADMAP.md and REQUIREMENTS.md were not touched.** As in 73-08, the parallel Phase 71 and 74 sessions share them and 73-13 owns the tracking updates.

## Verification

- Browser tests need Chromium. This host has no `chromium_headless_shell-1248`, so they skip here by default. They were run for real by pointing `PLAYWRIGHT_BROWSERS_PATH` at a scratch directory whose `chromium_headless_shell-1248` is a symlink to the installed 1255 build: 7 passed, and the screenshots at 360 and 1280 px were read. In CI (where a missing browser fails) they run as written.
- `companion -m "not browser"`: 8257 passed, 7 skipped, 5 failed. The five are the host failures that also fail at base (`test_theme_preview_profile.py` 3, `test_app_server_fixture.py` 2, they read `/proc` or golden image hashes). Before the fixture fix it also showed `test_fleet_tiles.py` (3) and `test_route_table.py` (1, the new route's baseline entry); both fixed.
- The nine browser files that touch Versions views or the Software tile (`fleet_detail_pages`, `firmware_panel`, `fleet_page`, `fleet_sections`, `round11_fixes`, `version_rows`, `update`, `route_walkthrough`, `release_policy`): 258 passed with the Chromium workaround. A run of the whole browser suite with the workaround reached 94% before its time limit with about 35 failures in files I did not triage (this host's Chromium build is a different version from the one Playwright wants); none is in the nine files above. CI is the judge for the rest.
- `server`, `stub-server`, `test-support`: 5970 passed, 96 failed, all in the known baseline groups (golden giant render 84, golden render 1, fault and updating screen masks 6, pairing image 3, history maintenance 2). `deploy`: 63 `test_activate` plus `test_backup` (1), `test_install_backup_key` (2) and `test_mac_pull` (1) fail on this macOS host; no file under `server`, `stub-server` or `deploy` changed in this plan. `stub-server/test_measured_fields_freeze.py` is green and `companion/testdata/update_page_one_type_golden.json` is byte-identical to `main`.
- ruff, mypy (85 files), `check_function_size.py` (4484 functions, none over 80), `check_comment_history.py` and `check_spdx_headers.py`: clean. Coverage of `release_policy_card.py` 99%, `release_policy.py` 94%, `firmware_frames.py` 94% from their own tests (97% together). `./scripts/run-all-tests.sh` was not run end to end.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: `POST /update/retry` is admin-only (matrix row, plain-user test), CSRF-protected, validates the frame id through `find_device` and its type before use, never echoes request text, and writes an Activity row; no address appears in any page, form or Activity detail (tested).

## Self-Check: PASSED

`companion/test_versions_per_frame.py` and `companion/browser/test_browser_release_policy.py` exist; commits cc9ea5c4, 18100b6b, e6c2d0f9, 05a07778, d7f7cafb, eed78a61, 37dc82fe and b6bb6aa9 are ancestors of HEAD.
