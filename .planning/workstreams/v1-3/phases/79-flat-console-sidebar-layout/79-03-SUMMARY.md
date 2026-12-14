---
phase: 79-flat-console-sidebar-layout
plan: 03
subsystem: companion-ui
tags: [console, fleet, key-value-rows, back-link, pending-wizard, touch-targets, skill-docs]
requires: [79-01, 79-02]
provides:
  - flat 320px Fleet list column with 34px single-line frame rows and hairline groups
  - frame page groups as flat key-value rows (label column, value column, tiles as hairline rows with a 6px state dot)
  - 14px decorative row icons on Diagnostics and Access rows (existing sprite symbols only)
  - "Fleet" back link on frame screens from 960 to 1199px (the chip switch is hidden there)
  - four-step wizard progress on the pending frame screen (Prepare, Flash, Pair, Online; Pair current)
  - data-console-only markup helper (companion/ui/console_only.py) and a phone/tablet computed-style instrument that skips it
affects: [79-04, 79-05, 79-06, 79-07, 79-08]
tech-stack:
  added: []
  patterns:
    - "Console-only markup: data-console-only hidden, shown only under the Console scope from 960px, excluded from the phone instrument"
    - "Dense stacks keep a 44px hit area under a coarse pointer (isolated container, pointer-events none, controls auto, extension ::after at z-index -1)"
key-files:
  created:
    - companion/ui/console_only.py
    - companion/test_console_only.py
    - test-support/console_phone_snapshot.py
  modified:
    - companion/static/style-console.css
    - companion/console/fleet_view.py
    - companion/pages/fleet_frames_list.py
    - companion/pages/co_managers_card.py
    - companion/pages/diag_card.py
    - companion/i18n_fr/admin_fleet.py
    - companion/testdata/render_baseline.json
    - companion/browser/test_browser_console_fleet.py
    - companion/browser/test_browser_console_helpers.py
    - test-support/console_screenshots.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
decisions:
  - "D-27 to D-31 recorded as the first commit (owner decisions of 2026-12-08); D-25 final, D-26 shipped, OD-3/5/6/8/9/10/13/14 validated"
  - "Pending screen progress is presentational only: four steps, Pair is the current one (Step 3 of 4); Flash is a plain done step because no usable flash data exists on the frame row"
  - "The Add co-manager row's plus chip is hidden in the Console (the row text is the control)"
  - "New token --console-key-w (11rem, key column width) is declared in the first token block; the manifest picks it up in 79-06"
status: complete
completed: 2026-12-08
commits: 10
plan_head_before: 818553d931b6487f574201d988c0f2f266e3f0f5
plan_head_after: db50a1bed68df71a23f1ba062272ed59e47a08fa
actuals:
  tokens: 21400
  tasks: 3
  commits: 10
requirements: [CON-03, CON-04]
---

# Phase 79 Plan 03: Console Fleet list, back link, key-value rows, pending screen Summary

From 960px the admin Fleet is flat: a 320px list column with 34px single-line frame rows (state dot, name, caption, last seen), hairline group headings, and a frame page whose groups are plain key-value rows (a label column, a value column, 14px decorative icons, tiles drawn as hairline rows with a 6px state dot). Controls are drawn compact (28px) for every pointer and keep a 44px hit area under a coarse pointer. From 960 to 1199px the frame page has a "Fleet" back link in place of the chip switch. A pending frame shows a four-step progress (Prepare, Flash, Pair, Online). The personal space and every layout below 960px are unchanged.

`commits` is `git rev-list --count 818553d9..HEAD` taken on the branch tip after merging `origin/main` (10). Seven are this plan's own commits, one is the merge, two came in with the merge (`git rev-list --first-parent` gives 8).

## Owner decisions applied (2026-12-08)

First commit (docs only, `4e8e6d75`): D-27 to D-31 in `79-CONTEXT.md`; plans 79-03, 79-06 and 79-07 amended; new outline plan 79-08 ("Console design system reference", `.claude/skills/sketch-findings-skypane/references/console.md`); ROADMAP and REQUIREMENTS (CON-02, CON-04) amended. D-25 is final, D-26 shipped in 79-02, OD-3/5/6/8/9/10/13/14 are validated. OD-11 is revised: two separate Components pages, the new Console components page is admin-only with its own route, linked from the Fleet System view next to the existing Components link, not in the sidebar (79-06 carries it).

## What was built

- **Markup.** `companion/ui/console_only.py` (new): `wrap_html`, `row_icon_html` (14px, `aria-hidden`), `back_link_html` (links to `/fleet`, label "Fleet"), `wizard_progress_html`. Elements carry `data-console-only hidden`; the Console sheet displays them from 960px only. `fleet_view.py` puts the back link first in `.fleet-split__main` on frame screens. `fleet_frames_list.py` adds the progress to the pending screen only. `co_managers_card.py` (person icon on owner and member rows) and `diag_card.py` (icons below) add row icons. French strings in `companion/i18n_fr/admin_fleet.py` ("Étape %d sur %d", Préparer, Flasher, Associer, En ligne).
- **Sheet (`style-console.css`, 981 lines).** Flat list column, 34px rows, hairline groups; flat `.group` and key-value rows scoped to `.fleet-frame` and `.fleet-other`; tiles as rows; compact 28px buttons, icon buttons, row actions; back link block (960 to 1199px); wizard progress; coarse-pointer block with stacks on the list head, list body, frame blocks and other-frame page.
- **Diagnostics icon mapping (existing sprite symbols only):** last report `icon-nav-history`, restart `icon-refresh`, memory `icon-server`, Wi-Fi `icon-radio`, failed wakes `icon-warning`, screen `icon-device`, diagnostics `icon-info`; owner and members `icon-person`; action rows carry no icon.
- **Back link position.** First child of `.fleet-split__main` on frame, pending and retired screens, before the chips; no positional CSS conflicts (the only positional selectors there are `.fleet-split__main > .fleet-head` and `.fleet-frame > :nth-child`, which lives inside `.fleet-frame`).
- **Tests first.** `test_console_only.py` (20 in-process tests, English and French), `test_browser_console_fleet.py` (list rows, selected row, 320px column, flatness, separators, icons, aria snapshots equal at 1280 and 390, state words and dot, pending wizard in en/fr light/dark at 1000 and 1280, retired screen, dirty bar, same drawing under touch, 44px target of every control in the stacks, back link).
- **Instrument.** `test-support/console_phone_snapshot.py` captures computed styles of the Fleet, frame (live, pending, retired), system view, users, audit and airline pages at 390 and 768px, light and dark, skipping `[data-console-only]` subtrees.
- **Skill.** `page-patterns.md` (Console from 960px: Fleet), `components.md` (key-value rows, tiles as rows, back link, wizard progress, console-only elements, stacks of controls), `SKILL.md` as-of line.

## Verification

- **Personal space, computed styles, 360 and 1280px, light and dark:** two runs each of origin/main and the branch, all four files byte-identical (`cmp` exit 0, including run against run), so no running-animation noise either time.
- **Phone and tablet instrument, 390 and 768px, 8 routes, light and dark:** origin/main vs branch `cmp` exit 0.
- **Render baseline:** 16 keys changed vs origin/main (the Fleet pages and the calendar-disconnect page, each x en/fr x light/dark); all reduce to the Console stylesheet version token (`style-console.css?v=`), zero content differences.
- **Pinned shell digest (`test_sign_in_surfaces.py`) and render baseline test:** green.
- **Non-browser (core) group:** 167 failed, 16366 passed on the branch versus 166 failed on origin/main; the one extra (`test_stylesheet_structure` duplicate selectors in one context) was a real defect in my sheet, fixed; after the fix the failure sets are identical. The 166 are environment failures on this machine (golden image renders, deploy scripts, mac pull, theme preview profile, pairing image hashes).
- **Browser group (full), final run:** 42 failed, 5339 passed. 24 are `test_browser_foundations.py::test_titles_are_on_the_type_scale_in_the_display_face` and 2 are `test_browser_ux_04.py` drop zone; both fail identically on origin/main. 12 more passed on rerun in isolation (flakes under load: motion_live, round11, splash_preload, style_leave, style_tab_previews x3, location_polish, leave_dialog calendar-connect). 3 were caused by this plan (contrast_edges, row_menu_reach x4) and are re-pointed (below); after re-pointing they pass.
- ruff, mypy, `check_function_size` (max 80), `check_comment_history`, `check_spdx_headers`: clean. No `D-`, `Phase NN`, `CON-0` or `T-79-` ids in added lines of `companion/` or `test-support/`. `.github/workflows` untouched. Phase 74 files (prepare*, flash, frame-prep statics, `fleet_page.py`, `companion/console/routes.py`) untouched. Only `style-console.css` changed among stylesheets (981 lines).
- Screenshots: `/private/tmp/claude-501/s/637573709265/scratchpad/screenshots-plan03/{before,after}` (fleet, frame, pending, retired at 1280 light, 1280 dark, 960 light, 960 dark; French pending in `after/fr`).

## Deviations from Plan

**1. [Rule 3 - Blocking] Existing tests re-pointed (none skipped or deleted).** Phone and personal-space assertions are untouched; each change applies only from 960px where the Console draws compact controls and keeps the 44px hit area for a coarse pointer (covered by `test_touch_keeps_a_44px_hit_area_on_every_control_of_the_fleet_stacks` and the same-drawing tests).
- `test_browser_overhaul_sweep.py` `_TARGETS`: skips controls inside `.fleet-list__body`, `.fleet-list__head`, `.fleet-frame .fleet-blocks`, `.fleet-head__buttons` on Console pages; centre sampling cannot reach 44px in dense flush stacks.
- `test_browser_console_fleet_view.py`: list rows are 34px (not 44), list column 320px (not 350), at 1199px the chips are hidden and the back link is shown.
- `test_browser_fleet_page.py`: row height floor 34, Prepare button and header icon buttons 28 from 960px (44 below); the text-inset check uses 0 instead of 16 from 960px because flat rows have no card edge to inset from.
- `test_browser_fleet_anchors.py`: from 960px the three State tiles are full-width rows in a column (below 960px the equal-tiles assertion is unchanged).
- `test_browser_fleet_dialogs.py`, `test_browser_admin_personal_scope.py`, `test_browser_row_menu_reach.py`: 28px compact action and icon buttons from 960px.
- `test_browser_contrast_edges.py`: the flat group has no fill, so the check reads the first filled ancestor.
- (`test_browser_fleet_other_action.py` needed no edit: I added the missing right margin to the other-frame action instead, so the existing right-margin equals left-margin rule holds.)

**2. [Rule 1 - Bug] Generic `.group` Console rules leaked to /update and other pages** (sweep failures such as a 129x35 hit area). Rescoped every row, button, tile and stack rule under `.fleet-frame`, `.fleet-other`, `.fleet-list` or `.fleet-split__main`.

**3. [Rule 1 - Bug] Selector declared twice in one at-rule context** (`test_no_selector_is_declared_in_two_rules_of_one_context`): merged three duplicate rules.

**4. [Rule 2] Other-frame action margin.** Console `.fleet-other .group > .row > .row__trailing` margin set to `--space-sm` so the action sits as far from the right edge as the text does from the left.

## Known deviations from the visual spec (for the owner)

- The Add co-manager row's plus chip is hidden in the Console (the whole row is the control); personal and phone keep it.
- The switch keeps its size; only its thumb shadow is removed (flat).
- Sparkline kept at 64x16.
- Flat rows can wrap, so a retired row can be taller than 34px.
- The list chevron is hidden from 1200px.
- `--console-key-w` is not in the token manifest yet (79-06).

## Owner questions

1. Pending wizard: I made Pair the current step ("Step 3 of 4"). The brief's example said "Step 2 of 4". Which step should a waiting frame show as current? One constant (`_PAIR_STEP`) changes it.
2. Flash step: no flash state exists on a frame row, so Flash renders as a plain done step with no progress. Should it show anything else?
3. Should the Add co-manager plus chip come back in the Console?

## Known Stubs

None.

## Threat Flags

None: no new endpoints, auth paths or storage; the back link and progress are static markup.

## Self-Check: PASSED

Created files exist (`companion/ui/console_only.py`, `companion/test_console_only.py`, `test-support/console_phone_snapshot.py`); commits `4e8e6d75`, `53c570cc`, `0dc75294`, `2540d758`, `e69aa736`, `a4350225`, `030088bc`, merge `db50a1be` are ancestors of HEAD.
