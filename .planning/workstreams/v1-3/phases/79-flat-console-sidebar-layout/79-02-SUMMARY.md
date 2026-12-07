---
phase: 79-flat-console-sidebar-layout
plan: 02
subsystem: companion-ui
tags: [console, sidebar, navigation, touch-targets, skill-docs]
requires: [79-01]
provides:
  - flat 176px Console sidebar (28px items, plain-tint current item, one hairline)
  - My frames link in the Console sidebar's bottom group (no Console space switch)
  - stack recipe for controls drawn closer than 44px (invisible hit areas that never steal a tap)
  - 16px field text under a coarse pointer
affects: [79-03, 79-04, 79-05, 79-06, 79-07]
tech-stack:
  added: []
  patterns:
    - "Stacked hit areas: extension ::after at z-index -1, isolated container, pointer-events none on wrappers, auto on controls"
key-files:
  created:
    - companion/test_console_sidebar_link.py
    - companion/browser/test_browser_console_sidebar.py
  modified:
    - companion/static/style-console.css
    - companion/ui/nav.py
    - companion/ui/shell.py
    - companion/i18n_fr/nav.py
    - companion/browser/test_browser_console_helpers.py
    - companion/test_console_stylesheet.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/navigation.md
    - .claude/skills/sketch-findings-skypane/references/accessibility.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/tokens-and-theming.md
    - .claude/skills/sketch-findings-skypane/references/i18n-bilingual.md
decisions:
  - "D-25: no space switch in the Console sidebar; a My frames link (Mes frames) sits at the bottom, directly above Account, always shown on a Console page"
  - "D-26: input and select text is 16px under a coarse pointer only; drawn height stays 28px"
  - "OD-3 (owner validated): --console-line-strong stays #79818F light / #737B8E dark"
  - "The link is marked sidebar-link--to-personal so the device-address crawl tests treat it like the old switch (a destination the server resolves)"
status: complete
completed: 2026-12-08
commits: 10
plan_head_before: 3eb45c19f3338d5b608088d93e05940c1c604f5c
plan_head_after: 902f1197c1189c6b085a54e195771e8847e89eba
actuals:
  tokens: 90000
  tasks: 3
  commits: 10
requirements: [CON-02, CON-04]
---

# Phase 79 Plan 02: Console sidebar Summary

From 960px every Console page has a flat 176px full-height sidebar on the sidebar colour with one hairline, 28px items at 13px, a plain tint (semi-bold, `aria-current`) for the current item, no space switch, a "My frames" link above Account and Sign out at the bottom, one "Primary navigation" landmark, an unsaved-changes bar and toasts that clear it, and under a touch pointer the same drawing with invisible 44px hit areas and 16px field text. The personal sidebar, the phone More sheet and every layout below 960px are unchanged.

`commits` counts the first-parent line from `plan_head_before` (this plan's seven commits, two merge commits of `origin/main`, and this summary); `git rev-list --count` without `--first-parent` would also count the 41 commits that came in with the merge.

## Owner decisions applied (2026-12-07)

- **D-25 (replaces the two-segment switch, and OD-2):** no space switch in the Console sidebar. A link row "My frames" (French "Mes frames", `nav.back_to_my_frames`) is in the bottom group directly above Account (order: My frames, Account, Sign out). It is an ordinary 28px `.sidebar-link` to `/`, never current, always rendered on a Console page (no condition on the administrator having frames). The arrow is the existing decorative left chevron icon (`aria-hidden`); the text is the accessible name. The personal sidebar and the More sheet keep their switch.
- **D-26:** under a coarse pointer, Console `input` and `select` text is 16px (`--console-field-touch-size`) so iPad Safari does not zoom on focus; the drawn height stays 28px with 79-01's 44px hit-area recipe. Fine pointers keep 13px.
- **OD-3:** `--console-line-strong` unchanged.
- D-25, D-26 and OD-3 are recorded in `79-CONTEXT.md`; `79-02-PLAN.md` is amended (first commit, then once more for "always shown").

## What was built

- **Markup (Console pages only).** `companion/ui/nav.py`: the Console sidebar's bottom group is the My frames link then Account. `companion/ui/shell.py`: no sidebar space switch when the page's space is the Console. Strings in `companion/i18n_fr/nav.py`. Personal pages render byte-identically (the render baseline changes for 7 page keys x 4 only: the fleet pages, the calendar-disconnect page, the not-found page and two `/display/*` pages, all of which render the Console chrome for an administrator with no frame).
- **Sheet (`style-console.css`, 469 lines).** Shell grid column from `--console-sidebar-w`; flat sidebar (no margin, radius, shadow, blur); 28px items, 16px icon, tint for the current item; sub-heading voice for the group label; the bottom group at the foot; Sign out as a 28px item; the docked bar and the toast regions read `--console-sidebar-w`; flat toasts (`--console-radius`, no shadow); coarse block with the stack recipe and 16px fields; from 1200px the Fleet list stays attached to the sidebar and the Fleet unsaved-changes bar starts after the list.
- **Tests first.** `test_console_sidebar_link.py` (19 server tests), `test_browser_console_sidebar.py` (36 browser tests: sidebar box, items, personal control, no switch, bottom order and fit, landmark, group label, focus ring, bar and toast offsets with a mutation check, same drawing under touch, 16px fields), `drawn_rects` / `assert_same_drawing` and `assert_touch_target(stacked=True)` in the Console helpers.
- **Skill.** `navigation.md` (Console sidebar section, no-switch rule, new name row), `accessibility.md` (Console space switch note, Stacked controls, 16px touch fields), `tokens-and-theming.md` (new tokens, offsets), `components.md` (Console variants: toasts), `i18n-bilingual.md` (Mes frames), `SKILL.md` (as-of line 2026-12-08, Navigation and Targets clauses).

## Measured

- My frames link fits at 960 and 1280px in English and French (every `.sidebar-link` has `scrollWidth <= clientWidth`, asserted). All sidebar items 28px (+-1), Sign out 28px, bottom of Sign out within 16px of the viewport bottom at 1280x900.
- Under a coarse pointer the drawn rectangles of every sidebar control equal the fine ones within 0.5px (same tops, heights, padding), and a point 2px inside every drawn item reaches that item.

## Deviations from Plan

**1. [Rule 3 - Blocking] Existing tests re-pointed (listed below).** Needed because D-25 removes the Console switch and D-02 makes Console rows 28px; nothing was skipped or deleted.
**2. [Rule 3 - Blocking] A flush stack cannot have a free side.** 28px items touch, so the outer band of a 44px extension lies inside a neighbour's drawn box on both sides. `assert_touch_target` got `stacked=True`: the band must belong to the control or a neighbouring control, never anything else, and the drawn box must be the control's. Guarantee unchanged: a tap inside a drawn item reaches that item.
**3. [Rule 3 - Blocking] The Fleet list and bar at 1200px and up.** The Fleet unsaved-changes bar and the list panel encoded the 240px floating sidebar, which broke existing Fleet tests. Two small Console rules restate them from `--console-sidebar-w` and attach the list (same top and height, no margin or radius). The 320px list width and the flat list look stay with the Fleet plan.
**4. [Rule 3 - Blocking] `test_console_stylesheet.py`** accepts selectors that start with `html:has(<scope>)` followed by a descendant (the toast regions live outside the shell).
**5. [Process] PR #801 was merged during this plan.** The branch was stacked on `phase-79-01-console-tokens`; the squash commit has the identical tree, so it was merged with `-s ours` (no history rewrite) and then `origin/main` was merged. One conflict (the SKILL.md as-of line) was resolved by keeping main's line and prepending this plan's sentence.
**6. Group label text.** The plan and screenshots refer to "Administration"; the real label is "Admin" (drawn uppercase). Tests use "Admin".

## Existing tests edited (Console pages from 960px only; personal assertions unchanged)

- Server: `test_nav_spaces.py`, `test_console_shell.py`, `test_nav_personal_console.py`, `test_update_page.py` (the sidebar now lists "/" before "/account"), `test_space_switch.py` (the switch is asserted on personal pages through the function; Console pages assert no switch), `test_admin_personal_scope.py`, `test_airline_editor.py` (no switch, link present), `test_device_routes.py`, `test_device_links.py` (the crawl skips `sidebar-link--to-personal` like the switch), `test_sign_in_surfaces.py` (pinned shell digest, only the `update` shell changed, by the link).
- Browser: `test_browser_overhaul_sweep.py` (Console sidebar rows are 28px; 44px reach check stays for personal), `test_browser_nav_spaces.py`, `test_browser_space_switch.py`, `test_browser_nav_alignment.py` (logo size and brand row height equal in both views; no switch in the Console), `test_browser_console.py`, `test_browser_page_opening.py`, `test_browser_airline_editor.py`, `test_browser_product_names.py` (the label is drawn uppercase), `test_browser_route_walkthrough.py` (the System view marks System current; the old switch segment used to satisfy the Fleet check), `test_browser_update.py` (eight links), `test_browser_users_rows.py` (a longer test address so it still overflows beside the narrower sidebar), `test_browser_console_tokens.py` (79-01's own touch test: 16px field text, same corner and height, an auto-sized select may grow wider), `test_browser_release_policy.py` (one line, Phase 73 owned: the nav entry's height floor uses `tap_floor`, like the same file's other check from 79-01; flag for the owner).
- Not edited: `test_browser_design_system_drift.py`, `test_browser_ux_helpers.py`, `computed_style_snapshot.py`, any Phase 74 file.

## Verification

- ruff, mypy (92 files), function size (4926 functions, none over 80), comment history, SPDX: clean. `.github/workflows` untouched; Phase 73/74 file list untouched except the one-line release-policy test above; identifier check on added lines (`D-`, `Phase NN`, `CON-0`, `T-79-`): 0; `style-console.css` 469 lines.
- Personal pages unchanged: computed-style snapshot, base `94663d30` (current `origin/main`) against this branch, 360 and 1280px, both themes: two runs of each differ only in running-animation values (`/` at 360, `/flights` at 1280), and the unchanged base differs from itself in the same places; 18 of 20 page keys are byte-identical in every run, and for both noisy keys at least one run of this branch equals a run of the base. A plain `cmp` of one pair therefore exits 1 on timing noise. The phone A/B of 79-01 (`test_browser_console_tokens.py`, 390px, sheets on and off) passes.
- Full suite without coverage (`run-all-tests.sh`, `/tmp/p79venv`, `SKYPANE_COVERAGE=off`): 239 failed, 21558 passed, 8 skipped. Of the 239: 166 are environment failures that also fail on `origin/main` (server golden images, deploy scripts, app-server fixture, theme preview profile; all 166 re-run on a base worktree: 166 failed); 15 passed on rerun (flakes); 26 fail identically on `origin/main` (foundations titles, place maps, others); 32 were real regressions of the old Console shape, all fixed in this plan and re-run green (32 passed). Not re-run after the fixes: the whole suite (only the affected files, the guards and the new tests: 670 passed).
- Not run: coverage floor (instrumented suite), the production deploy, anything in CI, a real iPad (the 16px zoom behaviour is not browser-testable here), screenshots at 960 dark.

## Screenshots

`/private/tmp/claude-501/s/637573709265/scratchpad/screenshots-plan02/` (`before/` is `phase-79-01-console-tokens`, `after/` is this branch; 1280 light, 1280 dark, 960 light for Fleet, a frame, Users, Activity, System and Home as the control; `after/fr/` French Fleet and frame). Outside the repository.

## Known Stubs

None.

## Threat Flags

None. The My frames link is a fixed GET link to `/` on Console pages only.

## Open questions for the owner

1. The arrow of "← My frames" is the existing left chevron, not a new arrow glyph: a new icon would change the shared icon sprite and so every page's HTML. OK, or accept that change?
2. French is "Mes frames" in the Console sidebar only; the switch and the phone More row still say "Mes cadres". Align them?
3. Fleet list at 1200px and up: attached flush to the sidebar for now (350px wide, own hairline); its flat look and 320px width come with the Fleet plan. Confirm.
4. The Phase 73 release-policy browser test was edited by one line (height floor). Confirm that is acceptable or hand it to the Phase 73 owner.
5. The PR is opened against `main`, not `phase-79-01-console-tokens`, because #801 is already merged.

## Self-Check: PASSED

Created files and commits verified present on `phase-79-02-console-sidebar`.
