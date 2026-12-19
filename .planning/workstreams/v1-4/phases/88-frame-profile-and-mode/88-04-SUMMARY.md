---
phase: 88-frame-profile-and-mode
plan: 04
subsystem: companion-console
tags: [console, frame-page, profile, tiles, dialog, css, browser-tests, i18n]

requires:
  - phase: 88-01
    provides: frame_profile_text (row name, description, hint, names), server.frame_profile.PROFILES
  - phase: 88-03
    provides: POST /fleet/frames/<id>/profile, FleetRow.frame_profile
provides:
  - companion/pages/frame_profile_row.py — row_html(row, csrf), dialogs_html(row, csrf), radio_id, dialog_id, stored_profile
  - companion/console/fleet_view.settings_section_html(content) — a Settings section for a pending frame's page
  - companion/static/profile-choice.js (PROFILE_CHOICE_SCRIPT_ROUTE / PROFILE_CHOICE_SCRIPT_SRC), on every Fleet page but the System view
  - fleet_options.CANCEL (public alias of the shared Cancel message)
affects: [88-verify, 91]

key-files:
  created:
    - companion/pages/frame_profile_row.py
    - companion/i18n_fr/frame_profile_row.py
    - companion/static/profile-choice.js
    - companion/test_console_profile_page.py
    - companion/browser/test_browser_console_profile.py
  modified:
    - companion/console/fleet_view.py
    - companion/pages/fleet_frames_list.py
    - companion/pages/fleet_options.py
    - companion/static_files.py, companion/ui/base.py, companion/ui/shell.py, companion/layout.py
    - companion/static/style-console.css, companion/static/style-console-phone.css
    - companion/testdata/render_baseline.json
    - pyproject.toml (mypy list)
    - tests adjusted: companion/test_console_fleet_view.py, test_display_detection_card.py, test_page_scripts.py, test_companion_app_03.py, browser/test_browser_console_groups.py, test_browser_fleet_page.py, test_browser_fleet_wake_tile.py, test_browser_console_feedback2.py, test_browser_overhaul_sweep.py, test_browser_ux_04.py

key-decisions:
  - "The row reuses the settings-row markup (ul.fleet-tiles.fleet-tiles--rows > li > .fleet-tile.fleet-tile--wide.fleet-tile--profile with .fleet-tile__head, the 20px icon-eye and the console-tip bubble), so it gets the existing row metrics, the phone's name-over-description line and the desktop key column for free"
  - "Native radios, each laid invisibly over its whole tile (opacity 0, inset 0) instead of visually-hidden 1px inputs: the phone sweep's 44px hit-area rule checks every visible input; under a coarse pointer from 960px the radio reaches 7px past the 30px tile"
  - "Zebra: the Profile row is the section's first, untinted row; ID-scoped rules flip the parity of the settings form's rows and of the Change Wi-Fi row when the Profile list is present (works with the phone sheet's existing Wi-Fi parity rule)"
  - "Dialogs use the same shape as the Tools dialogs (secondary_dismiss, not destructive, the close cross), focus on Change profile by default (no field in the body), return focus to the stored radio"
  - "Title message uses two plain %s ('Change “%s” to %s?' / 'Passer « %s » en %s ?') since the order is the same in both languages"

requirements-completed: [PROF-01, PROF-04]

duration: ~2h
completed: 2026-12-19
---

# Phase 88 Plan 04: Profile tiles on the Console frame page Summary

**The approved tiles (UI-SPEC amendment A): Profile is the first Settings row of a live frame's page and the only row of a pending frame's new Settings section — Photo / Plane / Both tiles with a "premiers testeurs" hint, a confirmation per target that never moves the stored tile before "Change profile", and a no-script "Change" submit.**

## Accomplishments
- `frame_profile_row.row_html` / `dialogs_html` serve both pages (`d_` or `p_` id in the form action, ids and `data-frame`); retired pages and the Fleet list show nothing.
- Effects per (stored, target) exactly as the UI-SPEC table, EN + FR (no-break spaces in « » and before « ? »).
- `profile-choice.js` (no HTML sink, 0 `innerHTML`/`insertAdjacentHTML`/`document.write`): on a radio change to a non-stored value it re-checks the stored radio synchronously, then `SkyPaneModal.open(dialog, storedRadio)`.
- Styles with existing tokens only (`git diff companion/static/*.css | grep -c '^+\s*--'` → 0): idle `--seg-edge` / `--glass-solid` / `--radius-control`, checked `--seg-selected-bg/fg`, `--shadow-control`, `--weight-semibold`; desktop 400px group, 30px tiles (`--console-control-h`), icon beside label, hint 11px; phone full width under the name, 64px tiles, icon above label, hint 12px.
- Visually checked against the v2 mockups at 390 and 1440, Light and Dark, live and pending pages, and the 390 "to Photo" confirmation sheet.

## Task Commits
1. **Task 1: Tiles row and confirmation dialogs (server-rendered)** — `7571930`
2. **Task 2: Script, Console styles, browser checks** — `b7cfe20`

## Verification run
- `companion/test_console_profile_page.py`: 12 passed (live order before the wake interval, 3 radios with plane checked by default, photo after set, CSRF + noscript, per-target dialogs and effects from plane/photo/both, French texts, escaped name, pending Settings section + no-script POST changes the pending profile, retired and Fleet list show nothing).
- `companion/browser/test_browser_console_profile.py` (SKYPANE_REQUIRE_BROWSER=1): 15 passed — cancel / Escape / cross each with the stored tile checked while open and after, 0 POSTs; change posts once and reloads with Photo + toast; ArrowRight opens the Both dialog with Plane still checked and focus returns to Plane; pending frame alike; 390 layout (one line of three equal 64px tiles under the name, no horizontal scroll); 1440 layout (one line, 400px, 28–34px tiles); 44px targets under touch at both widths; 4.5:1 for name, tile labels and hint in Light/Dark at both widths; focus ring on the focused tile.
- Plan verify set: `test_console_profile_page.py test_console_profile.py test_render_baseline.py test_suite_guards.py test_i18n.py` passed; `test_static*.py` + `browser/test_browser_design_system_drift.py` passed.
- Whole non-browser companion suite + test-support: 12788 passed, 3 skipped (root-euid skips).
- Browser files touching the frame page (run per file group, ~3,900 tests): all pass except one pre-existing failure (below).
- `ruff check .`, `python3 -m mypy` (354 files), function-size gate (none over 80), `check_comment_history.py check`: clean.

## Render baseline
Regenerated with `test-support/companion_render_snapshot.py --write`. Changed entries:
- `/settings/calendar/disconnect` × 4 (en/fr × light/dark): only the `?v=` token of `style-console.css` / `style-console-phone.css`; no markup change on any personal page.
- `/fleet`, `/fleet?flash=saved`, `/fleet?view=system` × 4 each: the splash preload list gains `/static/profile-choice.js`; `/fleet` and `/fleet?flash=saved` also gain its `<script>` tag (the System view does not load it).

## Deviations from Plan
- **[Rule 3 - Blocking] Radio drawing:** `visually-hidden` radios failed the phone sweep's 44px hit-area rule (1×1 visible inputs); the radios are now transparent overlays of their tiles (`.profile-choice__input`), with a 7px vertical reach under a coarse pointer from 960px.
- **[Rule 3 - Blocking] Existing tests that counted or enumerated settings rows / scripts:** `test_console_fleet_view` (a pending page now has a Settings section, without the settings form), `test_display_detection_card` (strips the profile dialogs before asserting no "Location"), `test_page_scripts` (hook `form.profile-choice-form` → `profile-choice.js`; Fleet page ceiling 15+4 → 15+5), `test_companion_app_03` (33 → 34 deferred scripts), browser `console_groups` (7 → 8 tiles), `fleet_page` (5 → 6 tiles), `fleet_wake_tile` and `console_feedback2` (scope to the settings form's list), `overhaul_sweep` ("Photo" is the same word in French), `ux_04` (Profile first in the Device tiles).
- **Markup:** the row is the settings-row tile markup (20px `icon-eye` in `.fleet-tile__icon`, drawn 14px by the Console rows) rather than `console_only.row_icon_html`; same look as the neighbouring settings rows.
- **Dialog focus:** no `focus_id` (the helper needs a body control); with no field in the body the submit takes `autofocus`, which is the required behaviour. Dialog is the Tools-dialog shape (no `variant`), matching the approved confirmation mockup (title + cross, stacked buttons on a phone).
- **Wi-Fi row zebra:** with the Profile row first, Change Wi-Fi (row 5 on a live frame) is now untinted; it used to be always tinted on desktop.

## Issues Encountered
- `companion/browser/test_browser_page_opening.py::test_the_sections_of_a_frame_enter_in_order_on_a_phone` fails (only 4 animated blocks, needs ≥5) — **pre-existing**: it fails identically with this plan's changes stashed. Not touched.

## Next Phase Readiness
The Console can change any live or pending frame's profile from its page; plan 10 (prepare_commit requires a profile) is independent of this UI.
