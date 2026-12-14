---
phase: 79-flat-console-sidebar-layout
plan: 06
subsystem: companion-ui
tags: [console, components-page, wizard-sample, drift-manifest, sweep, touch-targets, skill-docs]
requires: [79-01, 79-02, 79-03, 79-04, 79-05]
provides:
  - administrator-only "Console components" page at /components/console, a Console page that shows every Console variant in the real Console look with an interactive four-state wizard
  - link to it from the System view next to the existing Components link (Console desktop only, not in the sidebar)
  - console section of the drift manifest with every --console-* token (Light and Dark) and its completeness, served-value and negative tests
  - closing sweep over every Console route built so far (flat, compact, French fit, touch)
affects: [79-07, 79-08]
tech-stack:
  added: []
  patterns:
    - "The Console components page has its own slug, folded into System in the navigation (the System entry is current, not Fleet) and listed among the Console slugs, so its shell carries the Console scope"
    - "The sample holder (.console-sample) spaces a sample and carries no scope; the key-value rules list it as one more scope next to the frame page"
    - "Console-only link: the second System footer link is console-only markup, so the phone page and its instrument are unchanged"
key-files:
  created:
    - companion/pages/components_console.py
    - companion/test_components_console_page.py
    - companion/browser/test_browser_console_catalogue.py
    - companion/browser/test_browser_console_sweep.py
    - test-support/console_manifest.py
  modified:
    - companion/console/components.py
    - companion/console/fleet_view.py
    - companion/i18n_fr/components.py
    - companion/static/style-console.css
    - companion/static/style-console-lists.css
    - companion/testdata/design_system_tokens.json
    - companion/testdata/render_baseline.json
    - companion/test_console_stylesheet.py
    - companion/browser/test_browser_console_tokens.py
    - companion/browser/test_browser_console_helpers.py
    - test-support/companion_render_snapshot.py
    - test-support/matrix_rows_lifecycle.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
    - .claude/skills/sketch-findings-skypane/references/tokens-and-theming.md
decisions:
  - "The page is registered as GET /components/console in companion/console/components.py and rendered with its own slug, which the navigation folds into System and the Console scope, so the shell carries dashboard-shell--console and the sidebar marks System current"
  - "The existing /components page and components_page.py are byte for byte unchanged"
  - "The manifest console section lists 5 colours per theme and 12 lengths; completeness is checked against every rule of the served Console sheets"
  - "An inset zero-blur spread (a segmented control's 1px outline, a hollow status dot's ring) counts as an edge, not a shadow, in the sweep"
status: complete
completed: 2026-12-08
commits: 6
plan_head_before: 9507bdce40f742f68ee4f5fe049ca9d73e522b3b
plan_head_after: 95e237975368832eac477c51101fc9ef5a03f69e
actuals:
  tokens: 19000
  tasks: 3
  commits: 6
requirements: [CON-01, CON-03, CON-04]
---

# Phase 79 Plan 06: Console components page, token manifest and drift sweep Summary

An administrator-only "Console components" page now shows every Console variant in the real Console look, with the full interactive four-state wizard; the drift manifest records every Console token with its Light and Dark value; a closing sweep proves every Console route built so far follows the flat contract and the touch rule. The existing /components page, the personal space and every layout below 960px are unchanged.

## What was built

- **Page** (`companion/pages/components_console.py`, route in `companion/console/components.py`): `/components/console`, admin only (a plain user and a signed-out visitor get the unknown-address answer, pinned by an in-process test and the access matrix). It is a Console page (own slug folded into System, so the shell carries `dashboard-shell--console` and System is the current entry), not in the sidebar. Samples: sidebar item (current and not), key-value rows with their 14px icon plus an action row without one, list rows, a 32px table, details rows (closed and open), the back link (made visible for the sample), Editor thumbnail, dashed empty frame, dimmed inherited picture and dashed add slot, a flat toast, and the wizard.
- **Wizard**: four `<section class="console-wizard" id="components-wizard-step-N">`, each with `console_only.wizard_progress_html` (the four step names reused from the pending screen, "Step N of 4" in words, `aria-current="step"`), one `.console-wizard__panel` and `.console-wizard__actions` (Back secondary, Continue or Finish primary, 28px). Every action is an in-page `#` link; no form, no query, nothing posted, no step logic.
- **Link**: the System view's footer gets a second link, wrapped as console-only markup so the phone page and the phone instrument do not change.
- **CSS** (`style-console.css`, 1405 lines, limit 1500): `.console-wizard__panel`, `.console-wizard__actions`, the spacing holders, the back link shown at every width when it has no `hidden` attribute, and `.console-sample` listed as one more scope of the key-value row rules. `style-console-lists.css` carries the three fixes below.
- **Manifest** (`design_system_tokens.json`, `console` section): `--console-page`, `-sidebar`, `-line`, `-tint`, `-line-strong` in Light and Dark; `--console-sidebar-w`, `-control-h`, `-item-h`, `-row-h`, `-table-row-h`, `-list-w`, `-key-w`, `-hit`, `-radius`, `-field-touch-size`, `-subheading-size`, `-subheading-tracking` as lengths. `--console-key-w` (11rem, added in the Fleet plan) is now in it. `test-support/console_manifest.py` loads it for both test files.
- **Tests**: `test_components_console_page.py` (14 in-process tests, English and French), `test_browser_console_catalogue.py` (18 browser tests: wizard in Light and Dark, interaction, 390px, French, every other sample), `test_browser_console_sweep.py` (12), completeness and manifest-colour tests in `test_console_stylesheet.py`, served-value (Light, Dark, Auto-dark, Console page and Console components page) and negative tests in `test_browser_console_tokens.py`.
- **Skill**: `tokens-and-theming.md` (manifest, key width), `components.md` (Wizard entry completed, Console components page), `page-patterns.md`, `SKILL.md` (as-of line and a Console clause on the Components bullet).

## Console rules the sweep caught and fixed

1. **Activity rows** (`.audit-event__row`, a 34px summary) had no 44px hit area under a coarse pointer; they now carry the same `::after` extension as the other stacked rows.
2. **Editor missing-pictures add button** (`.airlines-missing .btn.airlines-act--icon::before`): its extension was painted above the neighbouring row menu's drawn box; it now sits under it (`z-index: -1`).
3. **Editor expand control** (`.airlines-row .airlines-expand > summary`): the airlines sheet gave the summary `z-index: 0`, a stacking context that let the next row's extension cover the first row's drawn box; it is `auto` under the Console touch rule.

The sweep's own definitions (documented in the test): an inset zero-blur spread is an edge, not a shadow (segmented control outline, hollow dot ring); a segmented choice is measured by its 28px track; the Editor type row's add button is the documented 26px slot.

## Verification

- **Personal space, computed styles, 360 and 1280px, light and dark** (against origin/main `9507bdce`, final code `95e23797`): origin/main runs 1 and 2 are identical (`cmp` exit 0); branch run 1 equals origin/main run 1 (exit 0). Branch run 2 differed from origin/main in one place only: `/display` at 360 light, where four elements of the page-opening reveal were captured while their animation was still running (`animation-name: skypane-reveal`) in one run and finished in the other; it is the capture timing of a personal page this plan does not touch. A third run of each side is identical again (before1 vs after3 exit 0, before1 vs before3 exit 0, before3 vs after3 exit 0). The first full set of runs, taken on the code before the last sample-label edit, was identical in all four files.
- **Phone and tablet Console instrument (`test-support/console_phone_snapshot.py`, 390 and 768px):** origin/main and branch `cmp` exit 0, on the final code and on the earlier run.
- **Render baseline**: regenerated; changed keys are `/fleet`, `/fleet?flash=saved` and `/settings/calendar/disconnect` (only the Console sheet version token), `/fleet?view=system` (the version token and the new console-only link), and one new unauthenticated entry, `GET /components/console`.
- **Pinned shell digest** (`test_sign_in_surfaces.py`): 25 passed.
- **Non-browser (core) group:** 167 failed, 16440 passed on the branch versus 167 failed, 16408 passed on origin/main in the same environment. The two failure sets differ by one unrelated stub-server test each way (`test_wake_stats_header`, `test_ota_offer`); both pass alone on the branch.
- **Browser group (full):** 35 failed, 5463 passed. 26 fail identically on origin/main (24 `test_browser_foundations` title scale, 2 `test_browser_ux_04` drop zone). The other 9 (contrast_edges, flights_search_more, navigation_assist, place_search x2, quiet_hours_modal, small_fit_fixes, style_tab_previews, tab_pill_transition) passed when their files were rerun alone (162 passed): load flakes.
- ruff, mypy (92 files), function size (4973 functions, none over 80), `check_comment_history`, `check_spdx_headers`: clean. Added lines of `companion/` and `test-support/` hold no decision, requirement, threat or phase identifier. `.github/workflows`, the Phase 73 and 74 files, `components_page.py` and every stylesheet other than the Console sheets are untouched.
- Screenshots (outside the repo): `/private/tmp/claude-501/s/637573709265/scratchpad/screenshots-plan06/after` (Console components page, the page at the wizard's step 2 and the System view, at 1280 light, 1280 dark, 960 light, 960 dark) and `after-fr` (French).

## Existing tests edited

No existing assertion was changed, skipped or deleted. Additive edits only:
- `companion/browser/test_browser_console_helpers.py`: `SWEPT_CONSOLE_ROUTES` gains the new route; `console_mismatches` helper.
- `companion/browser/test_browser_console_tokens.py`, `companion/test_console_stylesheet.py`: new tests appended.
- `test-support/matrix_rows_lifecycle.py`: one access row (`GET /components/console`, admin-only) that the access-matrix completeness test requires for every route.
- `test-support/companion_render_snapshot.py`: one entry in `UNAUTH_REQUESTS` for the same reason (`test_route_table`).
- `companion/testdata/render_baseline.json`: regenerated.

## Deviations from Plan

**1. [Rule 3 - Blocking] Access matrix, unauthenticated baseline and French catalogue.** A new route needs a row in the access matrix and an unauthenticated entry in the render snapshot's request list; a sample label identical in French ("Wi-Fi") fails the French catalogue test, so the sample row reads "Wi-Fi signal" / "Signal Wi-Fi".

**2. [Rule 1 - Bug] Three Console rules fixed** (see above), found by the sweep.

**3. Slug.** The page first used the Fleet slug, as Prepare does. On the owner's answer it now has its own slug (`components/console`), listed among the Console slugs and folded into System in `companion/ui/nav.py` (`_SYSTEM_FOLDED_SLUGS`); the sidebar and the tab bar mark System, not Fleet, current. Fleet, the System view and Prepare keep their behaviour (pinned by a test).

**4. Back link rule.** The base back-link rule only showed the link between 960 and 1199px; its shape now applies from 960px and the sample (which has no `hidden` attribute) is shown at every width. Real back links keep `hidden` and the 960 to 1199px display rule.

**5. Interpreter.** The server virtualenv interpreter does not exist here; `/tmp/p79venv/bin/python` was used.

**6. Order.** The in-process page tests were written and seen failing first; the browser samples were drafted alongside the CSS and the browser tests written right after (their first run was green), so their value was checked by the sweep and by the failures the sweep produced, not by an initial red run.

**7. Users-table sample at 960px.** The 32px table form applies from 79.5rem (1272px); at 960px the sample shows the list form (name column only), which is how the Users page itself behaves there.

## Not run

- The full `./scripts/run-all-tests.sh` with coverage (the 96% floor); the groups were run without coverage and CI measures it.
- The deploy workflow; nothing is merged.

## Known Stubs

None. The wizard sample's content lines are fixed sample sentences by design; the sample has no step logic.

## Threat Flags

None. The new route is admin-only through `route_types.ADMIN_ONLY` (pinned by the access matrix and an in-process test); the page renders fixed strings, reads no query and posts nothing (every wizard action is an in-page `#` link, asserted in-process).

## Owner questions

1. Answered by the owner: the sidebar marks System current on this page (applied, see deviation 3).
2. Answered by the owner: keep the short wizard panel sentences (no change).

## Self-Check: PASSED
