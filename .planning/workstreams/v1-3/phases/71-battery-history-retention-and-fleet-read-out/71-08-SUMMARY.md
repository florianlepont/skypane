---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 08
subsystem: companion
tags: [system-view, battery-history, download-links, i18n, design-system]
status: complete

requires:
  - phase: 71-05
    provides: history_export.list_export_frames, the admin-only /fleet/export/battery-history route, fleet_db.live_battery_clean_since
provides:
  - companion/pages/battery_history_card.py (read, tiles, topics)
  - System view "Battery history" tile and block
  - Download link under a frame's Battery card
affects: [71-09, 71-10]

plan_head_before: 96d61941695f5ee15767b075b910807a16e395be
plan_head_after: 942b747961b1647346b2d16904726027c8bbe165
actuals:
  tokens: 7900
  tasks: 2
  commits: 2

key-files:
  created:
    - companion/pages/battery_history_card.py
    - companion/test_battery_history_card.py
    - companion/test_browser_fleet_export.py
  modified:
    - companion/pages/health_page.py
    - companion/i18n_fr/health.py
    - companion/i18n_fr/admin_fleet.py
    - companion/console_fleet_view.py
    - companion/static/style-admin.css
    - companion/test_system_tiles.py
    - companion/test_browser_system_tiles.py
    - companion/test_console_fleet_view.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md

key-decisions:
  - "The tile and block sit after the route topics and before Off-box backup; the tile is neutral ('off') with the state word spelled out"
  - "Each Download link carries an aria-label naming what it downloads (it starts with the visible word), so a screen reader does not hear five identical 'Download' links"
  - "Hardware type links are offered only for keys present in hardware.REGISTRY, sorted by key; the whole-fleet link has no parameter"
  - "The Battery page link is gated by user_view.platform_visible() as defence in depth (a plain user is not served the Fleet console at all, 404)"

requirements-completed: [BAT-02]
---

# Phase 71 Plan 08: System "Battery history" block and Battery page download link

An administrator opening System sees every frame (including retired frames whose data is kept) with its hardware type and a Download link, plus one link per hardware type present and one for the whole fleet. A frame's Battery page has a link that downloads that frame's history.

## What was built

- **`companion/pages/battery_history_card.py`**: `read(root)` returns a `BatteryHistory(frames, clean_since)`, `hp._DB_UNAVAILABLE` on `sqlite3.Error`/`OSError`, or None with no root (an absent fleet.db gives no frames and no date). `tiles()` gives one `SystemTile("battery-history", "off", "icon-battery", ...)` with the headline "N frames" / "1 frame" and the muted line "Live frame clean from 2026-11-29 12:08 UTC" (to the minute) or "Live frame: no clean cut-off yet". `topics()` gives the block built with `sc._card`: one facts row per frame in id order (name or "Unnamed frame", mono id, hardware label, "Retired" when retired, Download link), then a second list with one row per hardware type and "Whole fleet". Every value goes through `escape_html`; hrefs are `BATTERY_HISTORY_EXPORT_ROUTE` plus `urlencode`.
- **`health_page._platform_parts`**: reads the card data once and adds its tiles after the route tiles and its topics after the route topics (the platform parts are empty for a plain user).
- **French**: 12 strings in `companion/i18n_fr/health.py`, 1 in `companion/i18n_fr/admin_fleet.py`.
- **`console_fleet_view.battery_html`**: a `fleet-system-footer` paragraph with a 44px `text-link` under the Battery card (also for a frame that never checked in), "Download the battery history" / "Télécharger l’historique de batterie".
- **`companion/static/style-admin.css`**: `.sys-card__facts .text-link` is 44px tall (the pattern of `.fleet-system-footer .text-link`); `.sys-card__facts dt` gets `min-width: 0; overflow-wrap: anywhere` so a long frame name wraps instead of scrolling the page sideways.
- **Design-system skill**: `references/page-patterns.md` (System tile order and the Battery history block; Battery page download link) and the "As of" line of `SKILL.md`.
- **Tests**: `companion/test_battery_history_card.py` (16 tests: tile position and state word, frame count and hardware labels, retired frame, frame/type/whole-fleet links, cut-off to the minute, none recorded, singular headline, French tile and block, escaped `<script>` name, no MAC/e-mail/secret in the block, plain user gets 404 and no link, unavailable tile and block, no root, the Battery page link in English and French, link for a frame that never checked in); `companion/test_browser_fleet_export.py` (10 browser tests).

## Verification

- `pytest companion/test_battery_history_card.py companion/test_i18n.py companion/test_suite_guards.py companion/test_console_export.py companion/test_access_matrix.py companion/test_system_tiles.py`: 2509 passed.
- Browser group, run for real with Playwright and headless Chromium: `SKYPANE_REQUIRE_BROWSER=1 pytest companion/test_browser_fleet_export.py companion/test_browser_system_tiles.py companion/test_browser_fleet_detail_pages.py`: 74 passed; `companion/test_browser_design_system_drift.py`: 17 passed. The new tests cover 360x800 and 1280x900 in English and French: the tile jumps to its block, every link box is at least 44px tall, `scrollWidth <= clientWidth`, following each link (frames, type, whole fleet) answers 200 with `application/x-ndjson` and an `attachment; filename="battery-history-....ndjson"`, and the Battery page link works. Mutation check (reverted): removing the 44px rule fails the four System tests.
- `ruff check .`, `mypy` (58 files), `check_function_size.py check --max 80` (3519 functions, none over 80), `check_comment_history.py check`: clean.
- Full `companion` non-browser run (`-n 6`): 7529 passed, 7 failed. After fixing two failures caused by this plan (see deviations), the 5 left are macOS-only and unrelated: `test_app_server_fixture.py` (no `/proc`) and `test_theme_preview_profile.py` (raqm render hashes).
- `./scripts/run-all-tests.sh` (the plan's full-suite line) was not run as a whole; the companion suite above was run instead.

## Browser environment note

The venv's Playwright (1.65.2) wants `chromium_headless_shell-1255`, which is not installed here (1234 and 1248 are). Nothing was downloaded or installed: the browser tests were run with `PLAYWRIGHT_BROWSERS_PATH` pointed at a scratch directory holding symlinks from the missing revision names to the installed 1248 shell and ffmpeg. This is a real Chromium, but one revision older than Playwright expects; CI uses the matching revision. Without that variable the browser tests error on this machine.

## Human check (not done: needs a real device)

The plan's required real-device look has NOT been done and is left for the owner: on the owner's phone (Safari) and a desktop browser, signed in as administrator, open Fleet then System; the Battery history tile shows the frame count and jumps to its block; each frame shows its hardware type and a Download link that is easy to tap and saves a `.ndjson` file; open one frame's Battery page and use its download link; switch to French and check every new text fits without awkward wrapping; no horizontal scroll at phone width. Points worth a look: the frame rows (name, mono id, hardware label wrap in the left term, 44px Download at the right), the long French link names, and the muted cut-off line on the tile at 2 columns.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing tests and baseline expecting six tiles and no new topic**
- **Found during:** Task 2 verification (full companion run)
- **Issue:** `companion/test_console_fleet_view.py` (block list), `companion/test_browser_system_tiles.py` (tile, label and chip counts) and `companion/testdata/render_baseline.json` (System pages and the `style-admin.css` cache-busting hash) described the page without the new topic and the CSS change.
- **Fix:** updated the expected lists and counts; regenerated the baseline with `companion_render_snapshot.py --write` and checked that the only differences are the `style-admin.css` hash and the four System page bodies. None of these files is in the plan's `files_modified`; the changes are unavoidable consequences of the plan.
- **Commit:** 942b7479

**2. [Rule 1 - Bug] Circular import from a top-level import**
- **Found during:** Task 2 (`companion/app.py` exited at start in the design-system drift test)
- **Issue:** a top-level `from companion import console_export, user_view` in `console_fleet_view.py` closed an import cycle (`console_routes` to `ui_nav`) that the in-process tests did not hit.
- **Fix:** the two imports moved inside `_battery_download_html`, like the module's other lazy imports.
- **Commit:** 942b7479

**3. Plan interpretation: Battery page link only for administrators.** The plan asks for the link on every Battery page; a plain user is never served the Fleet console (404, tested), so the link is gated by `user_view.platform_visible()` as defence in depth. This gate is not reachable from a test through the app, so it is untested beyond the 404 assertion.

**4. Plan interpretation: tests for the second hardware type.** The tests register a `sim-ee02-clone` frame with `environ={SKYPANE_SIM_HARDWARE: "1"}` (simulated types are gated in `add_device`).

**5. Extra CSS.** `overflow-wrap: anywhere` on `.sys-card__facts dt` is beyond the plan's single 44px rule, added so a long frame name cannot make the page scroll sideways (it applies to every System card's terms, none of which is long today).

## Deferred Issues

- Real-device human check (above).
- The 5 macOS-only companion failures and the macOS-only failures recorded in 71-01 and 71-02.
- The Activity page labels for `device.history_export` were done in 71-07.

## Known Stubs

None.

## Threat Flags

None beyond the register: T-71-30 (every value through `escape_html`; test with a `<script>` frame name), T-71-31 (block only in `_platform_parts`; tests for plain-user 404 and no MAC, e-mail, token or secret hash in the block), T-71-32 (ids from `list_export_frames`, type keys filtered by `hardware.REGISTRY`, `urlencode`).

## Self-Check: PASSED

Files exist: companion/pages/battery_history_card.py, companion/test_battery_history_card.py, companion/test_browser_fleet_export.py. Commits present: 15a44e7e, 942b7479.
