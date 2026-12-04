---
phase: 74-frame-preparation-from-the-admin-console
plan: 11
subsystem: companion-console
tags: [prepare-page, three-steps, aria-current, noscript, device-address, pack-identity, permissions-policy, bilingual]
requires: [74-07, 74-10]
provides:
  - companion.pages.prepare_page (PrepareView, RecentRow, render, picker_html, noscript_html, address_error_html, interactive, mah_text)
  - companion.console.prepare.page_view and the page handler sending PREPARE_PAGE_POLICY
  - companion.page_policy.PREPARE_PAGE_POLICY (default Content-Security-Policy, Permissions-Policy geolocation=(), serial=(self))
  - the Prepare a frame entry link under the Fleet list title (administrators only)
  - SKYPANE_DEVICE_BASE_URL documented in deploy/skypane.env.example
affects: [companion/app.py (_console_page takes a policy), companion/static/frame-prep/app.js, the Reset a frame plan (reuses picker_html, noscript_html, address_error_html), 74-12 (script moves the steps and fills the regions), 74-15 (operator documentation)]
tech-stack:
  added: []
  patterns: [one function of the whole state per region, flow disabled by not loading the script when the device address is missing, data-prepare-step names with a separate aria-current marker]
key-files:
  created:
    - companion/test_prepare_page.py
    - companion/browser/test_browser_frame_prep_page.py
    - deploy/tests/test_env_example_device_base_url.py
  modified:
    - companion/pages/prepare_page.py
    - companion/console/prepare.py
    - companion/page_policy.py
    - companion/app.py
    - companion/pages/fleet_page.py
    - companion/pages/fleet_frames_list.py
    - companion/i18n_fr/admin_prepare.py
    - companion/i18n_fr/admin_fleet.py
    - companion/static/style-admin.css
    - companion/static/frame-prep/app.js
    - companion/test_console_prepare.py
    - companion/test_page_policy_headers.py
    - companion/browser/test_browser_frame_prep_tracer.py
    - companion/browser/test_browser_frame_prep_faults.py
    - companion/testdata/render_baseline.json
    - deploy/skypane.env.example
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
requirements: [TOOL-01, TOOL-04]
status: complete
commits: 1
plan_head_before: b8c551650338164a009d159caf6d704cd71afe34
plan_head_after: 6e4af0a79a8c987fef5d92781159d1e6dbe1d107
actuals:
  tokens: 15300   # chars/4 over the added lines of the realized diff, excluding the regenerated baseline
  tasks: 2
  commits: 1
---

# Phase 74 Plan 11: The three steps of the Prepare a frame page Summary

The Prepare a frame page is now the guided three-step page the owner validated: Step 1 hardware type and release, Step 2 plug in and choose the USB port, Step 3 check and prepare, with the step in progress carried by `aria-current="step"` and an accent bar, the device address coming only from `SKYPANE_DEVICE_BASE_URL` (never shown, never asked, an error that turns the flow off when it is missing or invalid), the battery pack recorded for each hardware type stated in the picker, an optional pack note, the regions the page script fills, a list of the latest 20 prepared frames with their label links, the administrator-only entry from the Fleet list, and a page-only response policy `geolocation=(), serial=(self)` with the Content-Security-Policy byte-identical to the default.

## Commits (branch phase-74-11-ui, not pushed)

| Tasks | Commit | What |
|-------|--------|------|
| 1 and 2 | 6e4af0a7 | page markup and handler, address-missing error, pack identity and note, regions, prepared list, styles, English and French, entry link, documented setting, policy pair, tests, skill |

Both tasks share one test file, one page handler and one render baseline, so they are one commit (as in 74-05 and 74-10).

## What was built

- **Three steps** (`prepare_page.py`): an `ol.pair-steps` inside the existing `pair-card`. Each `li.prepare-step` has `data-prepare-step` (`type`, `port`, `check`), a numbered `h2` in both languages, and `data-reached`. The first step carries `aria-current="step"`; the others are `data-reached="false"` with a heading in secondary ink. The marker is a separate attribute from the mount's `data-step`, so the existing script is untouched by it; 74-12 moves it.
- **Picker as a function**: `picker_html(releases, labels, packs, disabled=False)` reads only its arguments (Reset a frame can reuse it). Each hardware type reads "name - 10,000 mAh battery pack" (EN) or "name - batterie de 10 000 mAh" (FR, narrow no-break space), with `data-name` and `data-pack-mah` on the option. The capacity comes from the type's `PackProfile` in `server/hardware.py`.
- **Step 3**: the type's name beside the controls, the read-only address `output` (never an input), the optional pack note (an `input` of 80 characters at most, empty, no autofill hints), the refusal alert region, the "this frame has no network yet" line and the Prepare this frame button.
- **Device address**: `console.prepare.page_view` reads `device_api_base()` per request. Unset or invalid (http, over 127 bytes, comma, leading quote, space, wrong scheme) shows the `pair-alert` error box with the setting name, disables the picker and both flashing controls and does not load the script (`interactive(view)` is false). A valid value appears nowhere in the page, config included. There is no field to type one and no confirmation.
- **Regions the script fills**: address row, refusal alert, status line, technical-details disclosure and a hidden done panel (recorded pack and note, label link, first-contact line reading "Not yet" with the owner-sets-the-network-from-a-phone hint). The script config gains `statusPrefix` and `labelPrefix`; a test pins both equal to the routes.
- **Prepared list**: at most 20 rows from `fleet_ops.recent_preparations` (type name, "Prepared"/"Reset" date in the display zone, label id in mono, label link with an accessible name). An empty-state sentence when there are none; the section is left out when `fleet.db` cannot be read, so the page never claims there are none. With no flashable release the page says so and still lists the frames.
- **Policy pair**: `PREPARE_PAGE_POLICY` in `page_policy.py`; `Handler._console_page` gained a `policy` argument (default unchanged) and the page handler passes the pair. The default pair, the map pair and `companion/test_place_page.py` are untouched.
- **Entry link**: "Prepare a frame" (`fleet_page.PREPARE_TITLE`, French "Préparer un cadre") under the Fleet list's title, rendered by `fleet_frames_list.list_panel_html`.
- **Setting**: `SKYPANE_DEVICE_BASE_URL` in `deploy/skypane.env.example`, commented out on purpose (see Decisions), with what it is, its limits, that it is not `SKYPANE_PUBLIC_HOST`, that a restart picks up an edit and that the page never shows it.
- **Script (small wiring, see Deviations)**: the note is sent with the commit when filled in (trimmed), and the type name beside step 3 follows the chosen type.
- **Skill**: `references/page-patterns.md` gains a "Prepare a frame" section; the "as of" line and the references table name it. No token changed.

## Tests added or changed

- `companion/test_prepare_page.py` (44): steps present in order with the first active and one `aria-current`; each step's own controls; French headings; the no-network line; noscript explanation with the steps and disabled controls (EN and FR); address state for eight unset or invalid values (error, setting named, every control and both selects disabled, script not loaded, only the note field, bad value not echoed), French error, a valid value never rendered or in the script config, `SKYPANE_PUBLIC_HOST` not accepted, setting re-read per request; pack identity for both types (second type with the gate on), French capacity format, note optional/80/empty, nothing typed by default; prepared list (empty state, label link, id, type, date, newest first, no MAC or hash, capped at 20, French, left out on an unreadable database, still shown with no release, every value escaped); regions present, hidden, no address/network/confirmation input, no inline script, no secret; picker reuse; label and status prefixes match the routes; every `admin_prepare.*` string has a French value that differs from the English; no-store; entry link (administrator, French, owner and user get none, anonymous goes to sign-in); policy pair (exact string, default CSP, sent when the flow cannot run, label/fleet/manifest keep the default).
- `companion/browser/test_browser_frame_prep_page.py` (7): scripts blocked at 360 px in both languages (no sideways scroll, headings visible, controls disabled); the step marker differs visibly and by attribute; address error disables the flow in the browser and the script never enables a control; type name follows the chosen type; note sent trimmed and stored; empty note sends nothing.
- `deploy/tests/test_env_example_device_base_url.py` (3): documented once and only commented out; the example value is accepted by `device_api_base`; the comment says what it is not and when it is read.
- Changed: `test_console_prepare.py` (the page's pair, the one typed field, the two new config keys), `test_page_policy_headers.py` (the prepare page is the one added exception: its pair, nothing else has `serial`, the default for people who cannot open it), the tracer and faults browser tests (see Deviations), `testdata/render_baseline.json` (stylesheet hashes and the new Fleet link only).

## Guards proven non-vacuous (mutate, watch fail, restore)

Note not sent (killed), type name not updated (killed), accent bar and upcoming-heading colour removed (killed), script loaded with the address missing (killed, 11 tests), page sent with the default policy (killed, 4 tests). The wording and structure tests were run against the final markup; a first run of the prepared-list test failed after I changed the id's markup and was fixed before the commit.

## Gate results (run in this checkout, macOS)

- Plan verify and acceptance commands: `companion/test_prepare_page.py`, `test_page_policy_headers.py`, `test_place_page.py`, `test_console_fleet_page.py`, `test_access_matrix.py`, `test_console_wording_sweep.py`, `test_contrast_check.py`, `browser/test_browser_design_system_drift.py`, the five `browser/test_browser_frame_prep_*.py` files, `deploy/tests/test_env_example_device_base_url.py`, `stub-server/test_measured_fields_freeze.py`, `stub-server/test_pairing_freeze.py`: 2499 passed. `git diff --quiet b8c55165 -- companion/test_place_page.py stub-server firmware` exits 0.
- `ruff check .`, `mypy` (85 files), `check_function_size.py check --max 80 ...` (4379 functions, none over 80), `check_comment_history.py check`, `check_spdx_headers.py check`: clean. The exposure scan still reports 37 findings besides non-noreply emails (the baseline).
- Everything except the browser tests (`companion deploy test-support stub-server server -m "not browser"`): 14,311 passed, 167 failed, 8 skipped. The failures are `server/` golden and mask renders, `deploy/tests/test_activate.py`/`test_mac_pull.py`/`test_install_backup_key.py`/`test_backup.py` and `companion/test_theme_preview_profile.py`. I ran the same files on an extract of the base commit: 70 of 168 deploy and theme-preview tests fail there too, and 7 of 23 golden/mask tests, with the same counts as on this branch. They are macOS and environment failures that this plan does not touch. One failure in the first full run was mine (a stale markup assertion in `test_prepare_page.py`); fixed before the commit and re-run.
- Coverage of the touched modules by their tests: `prepare_page.py` 99 percent (the one uncovered line was then covered), `console/prepare.py` 98 percent.

## Not run

- `./scripts/run-all-tests.sh` (the coverage floor): the whole suite including the browser shards takes about an hour here and its macOS-only failures make a local floor meaningless; the CI run is the check.
- The browser tests of the rest of `companion/browser/` (only the frame-preparation ones and the design-system drift test were run).
- Real hardware, a real Web Serial permission prompt and the owner's browser: the policy pair is pinned by header tests, not by Chrome's behaviour.
- The mockup artifact (https://claude.ai/artifact/GwrUzWM4YgVyb932hFAAJK) could not be opened from here, so wording follows the plan, the decisions and the existing script texts rather than a side-by-side check. The owner should compare the headings and the no-network line to the mockup.
- No deploy, no change on the VPS, no firmware, `stub-server/` or Phase 71/72 file touched.

## Decisions made (owner may amend)

- **The setting is commented out in the template.** A valid example left active would be copied to a new host and silently become "the address every frame calls" (T-74-43). The test pins this.
- **A missing address does not load the script.** This is what keeps every flashing control off in the browser without a second code path; the server still answers `api_base: null` at check time for the case where the setting changes after the page loaded.
- **The page and its list show no MAC address** (the list shows the label id, type and date only).

## Deviations from Plan

**1. [Rule 3 - blocking] Styles live in `style-admin.css`, not `style-c-console.css`.** The page's existing styles (`pair-card`, `prepare-address`, `prepare-log`) and the Fleet list styles are in `style-admin.css`, which `/fleet/prepare` and `/fleet` already link; putting the new rules beside them keeps one place. The skill names it.

**2. [Rule 3 - blocking] The entry link markup is in `fleet_frames_list.py`.** The Fleet page's header buttons are rendered there (`list_panel_html`), not in `fleet_page.py`; `fleet_page.py` carries only the message (`PREPARE_TITLE`). The link sits under the list's title as a quiet 44 px link, not a second button, because the list column is narrow.

**3. [Rule 2 - missing functionality] A small edit to `frame-prep/app.js`.** Without it the page would show a note field whose value is dropped and a type name that goes stale when the type changes (a wrong-hardware guard that lies). The script now sends the trimmed note with the commit and sets the type name from the chosen option; the note is disabled while busy. 74-12 still owns the step movement, the done panel and clearing the note between frames (D-24): the note currently stays in the field after a frame is done.

**4. [Rule 3 - blocking] `Handler._console_page` takes a `policy` argument** (default unchanged) so the page handler can name its pair, the way `_render_tab` already does for the location page.

**5. [Rule 1 - own change] Two existing browser tests adapted.** `test_browser_frame_prep_tracer.py` and `..._faults.py` set the device address to unset before the page loaded and then clicked the port button; with the flow now off in that state, the setting is removed after the page loaded instead (the server-side refusal, chip reset and no write are still asserted). The tracer test for "nothing is typed" now expects exactly the note field, and its header assertion expects the new pair. `test_console_prepare.py` changed in the same way for the pair, the one typed field and the config keys.

**6. [Rule 3 - blocking] Files outside the plan's list.** `companion/app.py`, `companion/i18n_fr/admin_fleet.py`, `companion/pages/fleet_frames_list.py`, `companion/testdata/render_baseline.json` (stylesheet hashes plus the new Fleet link, in both languages; verified by normalising the `?v=` hashes), `companion/test_console_prepare.py`, the two browser test files above, the new browser and deploy test files, and the skill files (project rule).

## Known Stubs

None. The done panel, the label link and the first-contact line are hidden containers by design: they are filled by the script in 74-12, which is stated in its plan; they carry real default text ("Not yet" and its hint), not placeholders.

## Threat Flags

None new. T-74-43 (the one explicit setting, https only, an error when unset, never displayed), T-74-44 (`no-store` asserted; the only field is the pack note), T-74-45 (every dynamic value escaped, no inline script, the Content-Security-Policy equal to the default) and T-74-46 (only a new pair, used by one handler; the default and map pairs and their tests untouched) are covered by the tests above.

## Self-Check: PASSED

Files present (`companion/test_prepare_page.py`, `companion/browser/test_browser_frame_prep_page.py`, `deploy/tests/test_env_example_device_base_url.py`) and the commit 6e4af0a7 is an ancestor of HEAD.
