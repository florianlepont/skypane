---
phase: 74-frame-preparation-from-the-admin-console
plan: 17
subsystem: companion-console
tags: [reset-a-frame, owner-detach, typed-address-gate, leak-scanner, browser-tests]
requires: [74-05, 74-07, 74-08, 74-11, 74-12, 74-13]
provides:
  - GET /fleet/reset, POST /fleet/reset/check, POST /fleet/reset/commit (companion/console/reset.py), all admin-only, CSRF-protected, with their own refusal throttle
  - fleet_ops.prepare_commit(replace=True) now detaches a registered frame from its owner account (owner link removed, co-managers removed, token dead, a new pending frame with the same label id kept)
  - companion/pages/reset_page.py and the bilingual admin_reset strings; "Reset this frame..." link in the Prepare page's already-registered alert; "Reset a frame" link on the Fleet page
  - the reset intent of companion/static/frame-prep/app.js: the chip address must be typed back, the pre-fill from the Prepare alert travels in the URL fragment and is read once
  - a frame.reset audit entry that records the detachment (previous device id, previous owner user id, co-managers removed, new pending id) and no secret, hash, name or email
  - test-support/frame_prep_leak_scan.py reused for the reset flow (ALLOW_HASH_RESET)
affects: [74-14 to 74-16]
tech-stack:
  added: []
  patterns: [one shared prepare script driven by data-intent, reset pre-fill in the URL fragment cleared with history.replaceState, detach implemented as remove-device plus register-pending inside one transaction]
key-files:
  created:
    - companion/console/reset.py
    - companion/pages/reset_page.py
    - companion/i18n_fr/admin_reset.py
    - companion/test_reset_routes.py
    - companion/test_reset_page.py
    - companion/browser/test_browser_frame_reset.py
  modified:
    - server/fleet_ops.py
    - server/fleet_db.py
    - companion/console/prepare.py
    - companion/console/routes.py
    - companion/pages/prepare_page.py
    - companion/pages/fleet_page.py
    - companion/pages/fleet_frames_list.py
    - companion/pages/audit_page.py
    - companion/i18n_fr/admin_fleet.py
    - companion/i18n_fr/admin_prepare.py
    - companion/i18n_fr/admin_lifecycle.py
    - companion/static/frame-prep/app.js
    - companion/testdata/render_baseline.json
    - test-support/matrix_rows_pairing.py
    - test-support/frame_prep_leak_scan.py
    - companion/test_page_policy_headers.py
    - companion/test_console_prepare.py
    - companion/test_prepare_status.py
    - server/test_fleet_ops_prepare.py
    - server/test_prepare_contact.py
    - companion/browser/test_browser_frame_prep_flow.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
requirements: [TOOL-01, TOOL-02, TOOL-03, TOOL-08]
status: complete
commits: 5
plan_head_before: ceb3d2e282f8689d15540427730c2fbe38c22c1b
plan_head_after: 9a01e6acac557a8d17a553fe1ca7b1d75a384a61
actuals:
  tokens: 98900   # chars/4 over every added line of the four commits (tests, French strings, render baseline and skill notes included)
  tasks: 3
  commits: 5      # three feature commits, the skill note and the baseline/test fix; this SUMMARY is committed after them
---

# Phase 74 Plan 17: Reset a frame Summary

An administrator can reset a frame that was prepared (pending or registered): type its chip address back, write a new secret to the chip, and the old frame account is gone. A registered frame is detached from its owner's account, its token is dead, and it comes back as a new pending frame that keeps its label id. The live frame is refused in every case.

## Commits (branch phase-74-17-reset, not pushed)

| Task | Commit | What |
|------|--------|------|
| 1 | 121230ba | the three routes, the owner detach in `fleet_ops`, `remove_device(via="reset")`, the access-matrix rows, the audit reason label, ~105 route tests, the rewritten 74-05 server tests |
| 2 | 0a1c0479 | the Reset page, its strings (EN and FR), the Fleet entry, the page policy, 16 page tests, the regenerated render baseline |
| 3 | 162173ae | the reset intent in `app.js`, the "Reset this frame..." link, 31 browser tests, `ALLOW_HASH_RESET` in the leak scanner |
| docs | 90e85cb5 | "Reset a frame" in the design-system skill's page patterns, "as of" 2026-12-06 |
| fix | 9a01e6ac | the three reset routes in the render snapshot's anonymous-request samples (and its baseline), the audit reason-set test lists "reset" |

## Owner decision (overrides the plan text)

The plan said a Reset keeps the frame's owner, name and location. The owner decided otherwise: **a Reset also detaches the frame from its owner's account.** `devices.owner_user_id` is NOT NULL, so the detach is a single transaction that removes the device row (and its co-managers) with `fleet_db.remove_device(..., via="reset")` and registers a new pending row with the same label id and the new secret hash. Consequences:

- The owner link is gone (a test reads it back); the old token no longer authenticates; `reset_at` and `reset_by` are set as the plan required.
- The `frame.reset` audit entry (target: the old device) holds `detached: true`, `previous_device_id`, `previous_owner_user_id` (an integer already in the audit trail's vocabulary), `co_managers_removed` (a count) and `pending_id`, next to the usual `mac, hardware_type, release, mode, pack_mah`. It holds no email, name, hash or token (a canary test scans the audit rows).
- Removed co-managers are audited as removed with via "reset"; the Activity page shows "Frame reset" ("Cadre reinitialise" in French).
- The old `devices/<id>` directory is left in place; a later claim creates a new device with a free directory, so nothing of the previous owner is read by the next one.

## What was built

- **Routes** (`companion/console/reset.py`). `GET /fleet/reset` serves the page; `POST /fleet/reset/check` answers the verdict (refused unless a reset is allowed for the MAC and type); `POST /fleet/reset/commit` calls `prepare_commit(..., replace=True)`. Both POSTs have their own `RefusalThrottle`, return plain JSON with only the allow-listed fields, and never carry a note.
- **Page and script.** The Reset page reuses the Prepare page's script and ids (`data-intent="reset"`), so no CSS changed. A warning box (`pair-alert`), a read-only "expected address" row and a typed-address field that starts empty and stays disabled until a chip has been read. The Prepare button turns into a danger "Reset this frame" that stays disabled until the typed address equals the chip's (case, colons and hyphens ignored).
- **Pre-fill.** The "Reset this frame..." link in the Prepare alert (pending or registered frames of the page's chosen type; none for retired, live or a registered frame of another type) carries type, release and the expected address in the URL fragment. The page reads it once, accepts only known values and removes it with `history.replaceState`. A chip whose address differs from the pre-fill is refused before any request.
- **Order of writes.** The secret is generated in the browser, written to the chip and read back before the commit is sent; only the SHA-256 reaches the server. A failure leaves the record untouched and a retry uses a new secret.

## Tests added

- `companion/test_reset_routes.py` (~105): check and commit contracts, owner link gone, audit detail, live refusal in every spelling (device row, live-address file, pending plus live file), Prepare cannot reset, allow-lists, throttle, CSRF and access, a canary scan of every output.
- `companion/test_reset_page.py` (16), `server/test_fleet_ops_prepare.py` (rewritten for detach, co-manager removal, replay is a no-op).
- `companion/browser/test_browser_frame_reset.py` (31, Chromium, fake chip): the link in the Prepare alert (and its absence), the link from the Fleet page, ignored bad fragments, the typed-address gate (disabled control, field empty again for the next frame), the pre-fill mismatch, pending and registered resets (owner link gone, token None, co-managers gone, label kept, audit says detached, Activity lists "Frame reset"), every refusal (unknown, retired, live row, live-address file, pending plus live file, other hardware type, 503, 429), failure with record untouched then retry with a new secret (read-back, link drop; pending and registered), a 500 on commit, and `reset_no_secret_leak`: the full reset flow against a companion in its own process scanned on all 20 channels with `LeakScanner`, the hash allowed only in the reset commit body.

## Guards proven non-vacuous

Each change made once and reverted (file restored byte for byte, checked with `cmp`):

- **Typed gate removed** (`confirmed()` returns true once a chip is read): `test_typed_address_gate_the_control_stays_off_until_the_address_is_typed_back` and `..._the_typed_field_is_empty_again_for_the_next_frame` failed.
- **Live check removed from the commit path** (`_decide_mode` no longer raises `live_frame`): 9 tests failed, including `test_reset_refusals_the_live_frame_by_the_live_address_file_even_when_pending` and the `test_live_never[...]` set.
- **Commit sent before the write and read-back**: the four `test_reset_failure_leaves_record_untouched_and_a_retry_uses_a_new_secret[...]` cases failed (read-back and link-drop, pending and registered).

## Gate results (run in this checkout, macOS)

- `ruff check .`: all checks passed. `mypy`: no issues in 85 source files. `check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4636 functions, none over 80. `check_comment_history.py check` and `check_spdx_headers.py check`: exit 0. `scripts/ci_shards.py check`: ok (641 test files in 1 browser and 1 core shard).
- All frame-preparation browser files (`flow tracer batch states faults page no_secret flasher golden label`), `test_browser_frame_reset.py` and `test_frame_prep_leak_scan.py`: 279 passed (`-n 2`).
- `test_reset_routes`, `test_reset_page`, `test_prepare_routes`, `test_prepare_page`, `test_page_policy_headers`, `test_access_matrix`, `test_render_baseline`, `test_contrast_check`, `test_console_prepare`, `test_prepare_status`, `test_suite_guards`, `test_fleet_ops_prepare`, `test_prepare_contact`, `test_measured_fields_freeze`, `test_pairing_freeze`, `test_frame_prep_leak_scan`, `test_browser_design_system_drift`: 3495 passed.
- `git diff --quiet ceb3d2e2 -- stub-server firmware server/poll_cycle.py` exits 0 (see deviation 7 on the base).
- Wider sweeps, run once after the three commits (the full non-browser suite does not fit the 10 minute tool limit as one run):
  - `companion` without `browser/` (`-n 6`): 8948 passed, 10 failed. Three of the failures were mine and are fixed in 9a01e6ac (`test_route_table` for the three reset routes: the snapshot's `UNAUTH_REQUESTS` list had no entry for them, so the baseline had no key; `test_audit_co_manager_detail::test_every_whitelisted_reason_has_a_label`: the expected set now includes "reset"). `test_airline_sheet::test_rename_post_refuses_when_the_registry_is_full` passed on its own (order-dependent under `-n 6`). The remaining five (two in `test_app_server_fixture`, three in `test_theme_preview_profile`) fail on macOS independent of this plan (see below).
  - After the fix: `test_audit_co_manager_detail`, `test_airline_sheet`, `test_route_table`, `test_render_baseline`: 147 passed.
  - `server test-support scripts stub-server deploy hardware adsb-test` (`-n 6`): 6821 passed, 161 failed, 8 skipped. Without `deploy/`: 94 failed in `server/test_golden_giant_render.py` (84), `server/pairing/test_pairing_image.py`, `server/test_fault_screen_mask.py`, `server/test_golden_render.py` and `server/test_updating_screen_mask.py` (picture goldens and mask headers, which drift on macOS without libraqm) and the `deploy/tests` shell tests (`test_activate.py`, `test_mac_pull.py`). I created a detached worktree of the base commit `ceb3d2e2` and ran those files plus `test_theme_preview_profile.py` and `test_app_server_fixture.py` (`/proc` is Linux only) there: 163 failed, 74 passed, so these failures exist without this plan. The worktree was removed afterwards.

## Not run

- `./scripts/run-all-tests.sh` (the coverage floor, about an hour here), the firmware host tests and the other browser files (home, flights, place and so on); the new Python files are covered by their own tests and the edits to shared modules by the frame-preparation set above.
- Real hardware, a real Web Serial prompt, a real cable. No deploy, no push, no PR. Nothing under `firmware/`, `stub-server/` or `server/poll_cycle.py` touched.

## Flakiness observed

Under `-n 4` the frame-preparation browser files showed an intermittent stall already described in the 74-13 summary: the page's script had not set its state 60 seconds after `goto` (`it shows [None, '', '']`). It hit different tests on different runs (`test_hash_before_port_a_file_the_server_does_not_serve...`, `test_refusals_when_the_session_is_locked_out...`, `test_board_guard_a_flash_of_another_size...`, `test_refusals_by_the_server_are_plain_text_with_no_control[retired]`). I ran the same flasher and faults files three times with the committed `app.js` of the base commit: one run in three failed the same way, so it is not caused by this plan. With `-n 2` the complete set passed (279), and each failing test passed when run alone.

## Deviations from Plan

**1. [Owner decision] Reset detaches the frame from its owner.** See the section above; it replaces "keeps owner, name and location". The 74-05 server tests that asserted the old behaviour (`test_fleet_ops_prepare.py`, `test_prepare_contact.py`, `test_prepare_status.py`) were rewritten for it, not weakened: the old token is asserted dead and the new frame is asserted pending.

**2. [Rule 3 - blocking] `companion/console/prepare.py` edits (not in the plan's file list).** `serve(h, work, limiter=None)` so Reset has its own throttle, public aliases `HASH_RE` and `INVALID`, and `flow_view(...)` so the Reset page shares the Prepare view; the urls dict gained `resetUrl`.

**3. [Rule 3 - blocking] `prepare_page.py` helpers made public** (`script_config`, `SCRIPT_TEXTS`, `step_html`, `port_step_html`, `type_name_html`, `address_row_html`, `done_html`, `shell_html`, `field_html`, `noscript_html`) so the Reset page assembles the same markup. The Prepare markup itself is unchanged.

**4. [Rule 2 - audit] `fleet_db.remove_device(..., via="delete")`** gained the `via` parameter, and `audit_page.py` plus `i18n_fr/admin_lifecycle.py` got the "Frame reset" reason label, so the Activity page words a reset instead of showing a raw reason.

**5. `test-support/frame_prep_leak_scan.py`** gained `RESET_COMMIT_PATH` and `ALLOW_HASH_RESET` (the hash may appear in the reset commit body, the database and the log). `test_browser_frame_prep_flow.py`'s alert test was replaced by `test_already_registered_alert_offers_no_way_in_only_the_link_to_reset`: still no way to write or re-prepare from the alert, only the link, and only where a reset is allowed.

**6. [Rule 3 - blocking] `companion/testdata/render_baseline.json` regenerated** with `PYTHONPATH=.:server:test-support python test-support/companion_render_snapshot.py --write`: the Fleet page's new link (8 body strings) and, after adding `/fleet/reset`, `/fleet/reset/check` and `/fleet/reset/commit` to the snapshot's `UNAUTH_REQUESTS` samples (`test-support/companion_render_snapshot.py`, not in the plan's file list), their anonymous redirects. No stylesheet changed.

**7. The plan's freeze base `a369e082` is stale.** `main` moved, so the freeze check is run against the branch base `ceb3d2e2`, as 74-12 did.

**8. Old device directory left in place** on a registered reset (see the owner decision); the plan did not say what to do with it and removing a directory inside a transaction that can roll back would not be safe.

## Known Stubs

None.

## Threat Flags

None new beyond the plan's register: the secret is in no channel (full-flow scan), the live frame cannot be reset (three mutations above), a reset needs the typed address (gate mutation), and the audit entry holds no PII.

## Self-Check: PASSED

Files present (`companion/console/reset.py`, `companion/pages/reset_page.py`, `companion/i18n_fr/admin_reset.py`, `companion/test_reset_routes.py`, `companion/test_reset_page.py`, `companion/browser/test_browser_frame_reset.py`) and commits 121230ba, 0a1c0479, 162173ae, 90e85cb5 and 9a01e6ac are ancestors of HEAD.
