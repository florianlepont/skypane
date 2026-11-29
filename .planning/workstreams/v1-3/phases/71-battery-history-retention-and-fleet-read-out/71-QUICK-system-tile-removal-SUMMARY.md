---
phase: 71-battery-history-retention-and-fleet-read-out
type: quick
subsystem: companion
tags: [system-view, battery-history, removal]
status: complete
supersedes: [71-08 System view tile and block]
---

# Phase 71 Quick: remove the System view Battery history tile Summary

Owner decision: battery-history exports belong on each frame, not in the System view. The System view
lost its "Battery history" tile and block. Each frame's Battery page keeps its "Download the battery
history" link, and the administrator route `/fleet/export/battery-history` (parameters `frame`, `type`,
`since`, `until`) is unchanged.

**Consequence:** a fleet-wide read and a per-hardware-type read are now made by writing the URL in the
browser (`/fleet/export/battery-history`, `?type=<hardware type key>`). Nothing links to them any more.
The deploy README's "Administrator read-out" paragraph and ARCHITECTURE.md say so.

## What changed

- Removed `companion/pages/battery_history_card.py`, its wiring in `health_page._platform_parts`, its
  `health.*battery_history*` strings in `companion/i18n_fr/health.py`, and `companion/test_battery_history_card.py`.
- The tests that counted seven tiles / eight cards on the System view now count six / seven
  (`test_system_tiles.py`, `test_console_fleet_view.py`, `test_browser_system_tiles.py`).
- `test_browser_fleet_export.py` keeps only the Battery page download check (44px, EN/FR, no sideways
  scroll, NDJSON attachment). The three Battery page link tests moved to the new
  `companion/test_battery_page_download.py`, plus a new check that the System view carries no
  battery-history link.
- Removed the two CSS rules added only for the System block (`.sys-card__facts .text-link`, the `dt` wrap).
  `.fleet-system-footer .text-link` (the Battery page link's 44px target) stays.
- `companion/testdata/render_baseline.json` regenerated with `--write`; verified that only the four
  System page bodies and the stylesheet cache hash changed.
- Design-system skill: System tile mention removed from `page-patterns.md`, "As of" line in `SKILL.md`.
- Dead helper data: `history_export.ExportFrame` fields `hardware_label`, `name`, `retired`, the
  `_label_for` helper and the `previous_name` column read were only used by the removed block (grep
  confirmed no other caller); removed with their assertions. `list_export_frames`, `select_frames` and
  `fleet_db.live_battery_clean_since` are still used by the route and stay.

## Older plan notes

71-05 and 71-08 describe the frame list "for the console list" and the System tile; they are left
as written. 71-08's System block is superseded by this task; its Battery page link stays.

## Verification

- Companion, `server/test_history_export.py`, history maintenance and deploy tests (`-n 4`, no browser): only
  the 57 macOS-only failures that also fail on the base commit (`deploy/tests/test_activate.py` etc.,
  `/proc`, raqm theme preview).
- Browser tests (`test_browser_fleet_export.py`, `test_browser_system_tiles.py`,
  `test_browser_design_system_drift.py`): 50 passed, using a real Chromium one revision older than
  Playwright expects (`PLAYWRIGHT_BROWSERS_PATH` in the session scratchpad, `SKYPANE_REQUIRE_BROWSER=1`).
- ruff, mypy (61 files), function size (none over 80), comment history, `ci_shards.py check`: clean.

## Deviations

- The owner's brief lists an `aria-label` on the per-frame link; the shipped link has none (its visible
  text is already the full name). Left as is.
- Removing the unused `ExportFrame` fields touched `server/history_export.py`, outside the companion,
  because the brief asked to delete helpers that become unused.
