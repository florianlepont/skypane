---
phase: 79-flat-console-sidebar-layout
plan: 04
subsystem: companion-ui
tags: [console, users, editor, activity, flat-tables, touch-targets, skill-docs]
requires: [79-01, 79-02, 79-03]
provides:
  - flat Users list and table (34px list rows, 32px table rows, plain header, 40x24 Active switch)
  - flat Editor table (32px rows as grid lines that keep the table tags and roles, 44x26 lead and type thumbnails, dashed add slots, dimmed inherited picture kept)
  - flat Activity list (34px hairline rows, 28px chips, search field and pager)
  - compact 28px row menus, icon buttons and filter bars in these three pages
  - a second Console stylesheet, style-console-lists.css, linked after style-console.css on Console pages
affects: [79-05, 79-06, 79-07, 79-08]
tech-stack:
  added: []
  patterns:
    - "Console-only decorative markup (data-console-only hidden) for the airline row's lead picture, with its own class so no display rule shows it on a phone"
    - "Dense stacks (tables, lists, filter bars, pagers) are isolated; controls take taps, everything else passes them through; each control's invisible 44px extension sits at z-index -1 under its neighbours"
key-files:
  created:
    - companion/static/style-console-lists.css
    - companion/test_airline_table_console.py
    - companion/browser/test_browser_console_tables.py
  modified:
    - companion/pages/airline_table.py
    - companion/static_files.py
    - companion/page_styles.py
    - test-support/companion_app_server.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
decisions:
  - "Explicit table roles were NOT needed: the Editor keeps its real table tags and the role tests (counts of row, rowheader, columnheader, cell and the aria snapshot, compared with the Console sheets disabled) pass with the grid rows"
  - "The Console rules live in a new sheet, style-console-lists.css, so style-console.css stays at 976 lines (below the 1500-line split threshold)"
  - "The airline row's lead picture is a hidden Console-only span with class airlines-lead and picture class airlines-lead__image, not the airlines-thumb classes: an author display rule beats the hidden attribute, and the row-picture contract of the personal editor stays one picture per airline and type"
  - "Thumbnails use object-fit: contain on the tint (OD-9 for the owner to judge against cover)"
status: complete
completed: 2026-12-08
commits: 11
plan_head_before: 8d90553fa76e063634b0232bd6165c8e9f55108d
plan_head_after: e25c7acae24fd79a5410fdc704d0adfd550bb558
actuals:
  tokens: 60000
  tasks: 3
  commits: 11
requirements: [CON-03, CON-04]
---

# Phase 79 Plan 04: Users, Editor and Activity flat tables Summary

From 960px the administrator's Users, Airline editor and Activity pages are flat: no cards, no corners, a hairline under every row, a plain header under the table forms, 34px list rows and 32px table rows, compact 28px chips, search fields and row menus, and, under a coarse pointer, the same drawing with only an invisible 44px hit area added through the stack recipe. Personal pages and every layout below 960px are unchanged (proof below).

`commits` is `git rev-list --count 8d90553f..HEAD` measured on the last code commit (11). Eight are this plan's own, one is the merge of the Fleet branch, and two came in with it (the main docs merge). The docs commit that records this summary follows it.

## What was built

- **Markup (one change).** `companion/pages/airline_table.py`: each airline row gets a decorative lead picture after the expand control (the default type's picture, or the dashed empty frame), built with `console_only.wrap_html`. Type rows get none.
- **Sheet.** `companion/static/style-console-lists.css` (new, scoped to `.dashboard-shell--console`, every painting rule from 960px), registered after `console` in `AREA_STYLE_NAMES`, `_EXACT` and `_AREA_STYLE_ROUTES` (and the test server's copy). Every Console page now links both sheets.
  - Users: list form below 79.5rem (34px hairline rows, 22px avatar, 4px-radius pills, 40x24 switch, 28px menu trigger), table form from 79.5rem (32px rows, plain header, no card).
  - Editor: card form below 70rem (flat rows, hairline between them), table form from 70rem: rows are CSS grids (`display: grid` on `tr`, block table, thead and tbody) over the tracks `28px 44px minmax(0,1fr) 7rem 6.5rem 5.5rem 12.5rem 28px`; header plain; a type row keeps its own 44x26 picture or the dimmed inherited one; a type that can take a picture shows a dashed 44x26 add slot with the picture button in it; the open group's rows are tinted.
  - Activity: flat 34px hairline rows, 28px header labels, pager, chips and search with the strong edge.
  - Row menu: 28px trigger, flat panel, 28px items, danger kept. Missing-illustrations list and head flat (34px).
  - Touch block: isolated stacks (`.users-table, .airlines-table, .airlines-missing, .audit-cards, .audit-pager, .filter-bar, .filter-bar__chips`), `pointer-events` none on non-controls and auto on controls, 44px extensions at z-index -1 on menu toggles, switch, role save, own-picture thumbnail, pager, chips and clear/picture buttons; fields keep the transparent-border recipe with 16px text.
- **Tests first.** `test_airline_table_console.py` (6 in-process tests on the lead markup) and `test_browser_console_tables.py` (37 browser tests: flatness, plain headers, row heights, thumbnails and slots, inherited picture kept, table roles with the Console sheets disabled, closed groups staying closed, same drawing under fine and coarse pointers, every control's touch target).
- **Skill.** `page-patterns.md` (Users, Editor and Audit "Console from 960px" paragraphs), `components.md` (lists and tables with `--console-row-h` and `--console-table-row-h`, filter bar and chips, row menu, Editor thumbnail and dashed slot, touch rule for rows), `SKILL.md` as-of line.

## Table roles

Explicit `role` attributes were not needed. The Editor is still a real `<table>` with `thead`, `tbody.airline-group`, `tr`, `th` and `td`, and the Console only changes `display`. The browser tests compare the counts of `row`, `rowheader`, `columnheader` and `cell` and the aria snapshot with the Console sheets on and off, and they are equal.

## Existing tests edited (assertions at 960px or more only, except where noted)

Every edit follows the Console contract (28px controls in every context, 34px list rows, 32px table rows, flat tables, 11px bold sub-heading voice); personal and phone assertions are untouched. No test was skipped or deleted.

- `companion/test_console_stylesheet.py`, `companion/test_page_styles.py`: a Console route now links both Console sheets, the last two sheets are `console`, `console-lists` (also on the prepare page and the `/components` fallback).
- `companion/browser/test_browser_overhaul_sweep.py` `_TARGETS`: the Users, Editor and Activity stacks are measured by the stacked touch check in `test_browser_console_tables.py`, as the Fleet stacks already were.
- `test_browser_audit_page.py`: row summary floor 34 on Console desktop; chip label and pager link floor 28.
- `test_browser_airline_editor.py`, `test_browser_ux_04.py` (chevron and sub-row picture): `assert_hit_target` from the Console helpers (28 from 960px, 44 elsewhere).
- `test_browser_airline_table.py`: menu item floors through `tap_floor`; the airline row's own-picture count is taken in `.airlines-cell--art`.
- `test_browser_airline_missing_label.py`, `test_browser_airline_missing.py`, `test_browser_airline_named_missing.py`: the label is 11px bold and set in capitals, so text is compared case-insensitively.
- `test_browser_table_card.py`: a Console branch (square corners, plain header, one hairline under the last row, rows of 32px or more, overflow visible, panel floor 28, focus ring not clipped); the personal and phone branches are unchanged.
- `test_browser_airline_add_illustration.py`, `test_browser_airline_icon_buttons.py`: the add slot is 44x26 and the change control 28px under the Console.
- `test_browser_airline_family_rows.py`: type name label at least 18px high under the Console.
- `test_browser_airline_rename_manual.py`, `test_browser_delete_user_remove_frame.py`, `test_browser_resolve_buttons.py`: menu items and dialog buttons use `tap_floor`.
- `test_browser_airline_type_rows.py`: the airline row carries no picture of its own, not counting the Console's decorative lead picture (also at 360, where it is hidden).
- `test_browser_round11_fixes.py`: Active switch 40x24 with a 16px knob under the Console; the type rows line up with the airline row on the columns that carry the same data (the airline name spans the expand control and the lead picture).
- `test_browser_surfaces.py`: a flat Console `.users-table` has no glass fill.
- `test_browser_spacing_tokens.py`: eleven distinct sheets across the pinned routes instead of ten.
- `test_browser_console_groups.py`: Console table rows at least 32px (was the tall 56px).
- `test_browser_console_tokens.py` (sheet toggle at phone width, count of linked Console sheets instead of exactly one; the field check uses the last row's select), `test_browser_console_sidebar.py` (same select).
- `companion/testdata/render_baseline.json`: regenerated; the only change against the Fleet branch is the new `style-console-lists.css` link and its preload entry on the 16 Console pages; no other stylesheet version token moved, including the `style-console.css` token.

## Deviations from Plan

**1. [Rule 1 - Bug] Lead picture class.** The plan's lead picture first used an `airlines-thumb` class, whose `display` rule beat the hidden attribute and showed it on phones. It now carries `airlines-lead` with an `airlines-lead__image` picture, which also keeps the static contract tests of the personal editor (one picture per airline and type) green. Commits `c7cbc5a1`, `2f23d687`.

**2. [Rule 3 - Blocking] Python.** The plan names `server/.venv/bin/python3`; there is none in this environment, so `/tmp/p79venv/bin/python` with `PYTHONPATH=.` was used.

**3. [Rule 1 - Bug] A role select in a 32px row.** Under a coarse pointer a select's 44px field extension (transparent 8px border) cannot sit under the next row's select (no pseudo-element on a select), so the last row's select is the one the two Console field tests touch-check. This is an inherent limit of a dense table; see the owner questions in the PR.

**4. [Rule 2] Tooltip gap.** The designators tooltip sits `--space-md` from its label in the Console rows so it clears the name above.

## Verification

- Unchanged personal and phone pages: `test-support/computed_style_snapshot.py` on `origin/main` and on this branch, two runs each (360 and 1280 px, light and dark, `cmp`), and `test-support/console_phone_snapshot.py` (390 and 768 px, Console routes) on both; results in the PR description.
- Render baseline: only the new link and preload entry (above).
- `companion/test_sign_in_surfaces.py`: 25 passed.
- ruff, mypy, the function-size gate (max 80), `check_comment_history`, `check_spdx_headers`: clean. Added lines carry no decision, plan or phase identifiers. `style-console.css` is 976 lines.
- Non-browser group: the same 166 machine-specific failures as `origin/main`, plus the render baseline test, which failed until the baseline was regenerated after the last stylesheet edit and passes now.
- Browser: the full `companion/browser` run on this branch, then the failing files rerun on this branch and on the Fleet branch; remaining failures are the same machine-specific ones that fail on the Fleet branch (the keyboard drop-zone test of `test_browser_ux_04.py`, `test_browser_display_looks.py` at 360 and 390, and the list known from `origin/main`).

## Not run

Requirements CON-03 and CON-04 stay pending in REQUIREMENTS.md: they also cover the later plans of the phase (the dedicated Console reference is plan 79-08).


Coverage floor (96%) was not measured locally. The deploy workflow was not triggered; nothing was merged or deployed.

## Known Stubs

None.

## Threat Flags

None: CSS and decorative markup only, no new endpoint, input or trust boundary.

## Open owner questions

- OD-9: thumbnails use `object-fit: contain` on the tint; `cover` would fill the frame but crop wide pictures.
- OD-3: the Active switch is 40x24 (was 52x32), per the 28px control scale; confirm.

## Self-Check: PASSED
