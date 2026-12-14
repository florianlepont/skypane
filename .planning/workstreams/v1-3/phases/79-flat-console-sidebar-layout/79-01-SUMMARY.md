---
phase: 79-flat-console-sidebar-layout
plan: 01
subsystem: companion-ui
tags: [console, css-tokens, type-scale, touch-targets, contrast, skill-docs]
requires: []
provides:
  - dashboard-shell--console scope class on Console pages (server-chosen)
  - companion/static/style-console.css (tokens, type scale, compact controls, touch hit areas)
  - test-support/console_screenshots.py (screenshot instrument)
affects: [79-02, 79-03, 79-04, 79-05, 79-06, 79-07]
tech-stack:
  added: []
  patterns:
    - "Console tokens re-declared on one scope inside @media screen and (min-width: 960px)"
    - "Invisible 44px hit area under a coarse pointer (pseudo-element on buttons, transparent border on fields)"
key-files:
  created:
    - companion/static/style-console.css
    - companion/test_console_scope.py
    - companion/test_console_stylesheet.py
    - companion/browser/test_browser_console_tokens.py
    - test-support/console_screenshots.py
  modified:
    - companion/ui/shell.py
    - companion/static_files.py
    - companion/page_styles.py
    - companion/test_page_styles.py
    - companion/browser/test_browser_console_helpers.py
    - test-support/companion_app_server.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/tokens-and-theming.md
    - .claude/skills/sketch-findings-skypane/references/accessibility.md
decisions:
  - "Field edge colour --console-line-strong (#79818F light, #737B8E dark): 3:1 or better against page, sidebar and tint; owner sign-off required before merge"
  - "Touch: same compact visual for every pointer; only an invisible 44px hit area is added under (any-pointer: coarse) / (pointer: coarse)"
  - "Segmented-control choices are 22px inside a 28px track; their hit area uses overflow: clip with a clip margin"
status: complete
completed: 2026-12-06
commits: 7
plan_head_before: 62be0df509a0977757faf82113da077f476550bb
plan_head_after: dc7f371d437221d8cb5b3b6e13772cd9be2690a0
actuals:
  tokens: 150000
  tasks: 3
  commits: 7
requirements: [CON-01, CON-04]
---

# Phase 79 Plan 01: Console scope, tokens and type scale Summary

From 960px the administrator Console has its own scope class, stylesheet, colour and length tokens, a 18/13/12px type scale, flat surfaces (no shadow, no blur, radius at most 6px) and 28px controls for every pointer, with an invisible 44px hit area added under a coarse pointer; personal pages and every layout below 960px compute exactly what they computed before.

## What was built

- **Scope (server side).** `_shell_modifier(active, bare)` in `companion/ui/shell.py` puts `dashboard-shell--console` on the shell element of a Console page. A bare page wins; a plain user, a personal page and an error page never get it. `style-console.css` is registered last in `AREA_STYLE_NAMES` and linked by `page_styles.py` on the Console routes (unnamed routes link every area sheet, where the sheet is inert without the class).
- **Sheet.** Three custom-property-only theme blocks (Light default, Auto-dark through `prefers-color-scheme`, explicit Dark) and one 960px screen media block holding the type remap, radius, shadow, glass and border remaps, the flat page colour, the sub-heading voice, compact buttons, inputs, selects and dialog actions, the segmented-track choice height, and the touch and forced-colours partners.
- **Tests.** `test_console_scope.py` (37 tests: class chosen on the server), `test_console_stylesheet.py` (parsed served CSS: every selector scoped, every painting rule in a screen 960px+ query, no other sheet names the scope, contrast in three theme blocks), `test_browser_console_tokens.py` (28 computed-style tests: tokens, remaps, compact controls, flatness, touch hit areas, focus ring, forced colours, the phone comparison with and without the sheet), plus page-styles rows.
- **Skill.** `tokens-and-theming.md` has a "Console (from 960px)" section; `accessibility.md` has the touch rule and the contrast ratios; `SKILL.md` has the new "As of" line and Console clauses in the Type, Radii and Targets bullets.
- **Instrument.** `test-support/console_screenshots.py`: seeded, frozen-clock screenshots at 1280 light, 1280 dark and 960 light; refuses an output folder inside the repository (exit status 2).

## Spikes

- **Spike A (coarse pointer in a test).** Playwright `has_touch=True` makes both `(any-pointer: coarse)` and `(pointer: coarse)` match even at a desktop width, so no script emulation is needed. The helper `console_page(..., coarse=True)` asserts both queries match before yielding; a guard test checks the touch context matches both and the default context matches neither.
- **Spike B (scope probe).** Tokens declared on the scope are invisible to a probe appended to `<body>`; `resolve_in_scope` resolves a token inside the first element matching the scope, and a test proves it reads the scope and not the body.

## Field recipe (hit area on inputs and selects)

A field cannot draw a pseudo-element, so under a coarse pointer it is drawn 28px high inside a transparent 8px border above and below (`margin-block: -8px` keeps layout), `background-clip: padding-box`, the 1px edge and the focus ring redrawn as inset shadows on the padding box, with an elliptical radius so the padding box keeps 6px corners. Buttons use an `::after` (`::before` on the picture buttons, whose `::after` is the hover label). `assert_touch_target` measures the area and hit-tests its outer band and the inside of the drawn box. Under forced colours a field returns to a plain bordered 28px box (the 44px extension is dropped there).

## Existing tests re-pointed (Console pages at 960px and above only)

These asserted the old Console look (44px controls, 16px page text, shadowed surfaces, 22px radius). Each now asserts the Console contract on a Console page at 960px and above and keeps the old assertion for personal pages and phones:

- `test_browser_overhaul_sweep.py` (box-height floor, token and heading probes, surfaces), `test_browser_airline_editor.py`, `test_browser_french_fit.py`.
- Hit-area floors: `test_browser_users_page.py`, `test_browser_users_invitation.py`, `test_browser_fleet_dialogs.py`, `test_browser_airline_table.py`, `test_browser_airline_suggest.py`, `test_browser_airline_missing.py`, `test_browser_airline_named_missing.py`, `test_browser_airline_add_illustration.py`, `test_browser_airline_icon_buttons.py`, `test_browser_airline_rename_manual.py`, `test_browser_airline_family_rows.py`, `test_browser_co_managers.py`, `test_browser_components_page.py`, `test_browser_frame_rename_dialog.py`, `test_browser_fleet_wake_tile.py` (a preset is a 22px choice in a 28px track), `test_browser_fleet_dirty_bar.py`, `test_browser_resolve_buttons.py`, `test_browser_release_policy.py`, `test_browser_delete_user_remove_frame.py`, `test_browser_save_bar.py` (bar shorter by exactly the button difference).
- Type: `test_browser_empty_state_scale.py` (reference text measured inside the scope; heading and body are both 13px), `test_browser_firmware_panel.py` (version 13px), `test_browser_console_groups.py` and `test_browser_airline_missing_label.py` (12px captions), `test_browser_page_title_phone.py` (18px title line).
- Surfaces and structure: `test_browser_surfaces.py` (glass token read inside the scope), `test_browser_table_card.py` (corner probe scaled to the radius), `test_browser_spacing_tokens.py` (10 sheets; the scope re-declaring radii is not a theme block), `test_browser_splash_preload.py` (the Release policy page counts as a Console page), `test_sign_in_surfaces.py` (the pinned shell digest; only the Update shell changed, by the class alone).
- The helpers for these (`on_console_desktop`, `tap_floor`, `assert_hit_target`) live in `test_browser_console_helpers.py`; `test_browser_ux_helpers.py` is untouched.

## Render baseline keys changed

All `/fleet*` keys, and `/settings/calendar/disconnect` (en and fr, light and dark). The plan expected fleet keys only. The calendar disconnect page also gained the (inert) Console `<link>` because it is an unnamed route that links every area sheet. This is the stylesheet link and its version token, nothing else.

## Deviations from Plan

**1. [Rule 1 - Bug] Select end padding.** The compact field rule overwrote a role chip's 30px end padding, so "Administrator" overlapped its chevron. Found in the screenshots; the field rule no longer sets inline padding (only a start compensation under touch).
**2. [Rule 1 - Bug] Release list rows.** At the 13px type a row with a chip had a taller head than one without, so versions and counts sat at different offsets. Fixed with `min-height: 22px` on `.update-item__head` in the Console sheet.
**3. [Rule 3 - Blocking] Centring rule.** The text-only `.btn` capital-centring padding hard-codes a 44px box; a Console `@supports` partner restores centring for 28px buttons.
**4. [Rule 3 - Blocking] Flaky parallel runs.** A loopback reset under `-n auto` sometimes left a stylesheet unreadable; the console test helper reloads until every sheet and script has arrived. Several unrelated browser tests flake the same way on the base commit (checked on a base worktree).
**5. Render baseline keys** include the calendar disconnect page (see above).
**6. Plan's the server virtualenv interpreter** replaced by a separate venv (`/tmp/p79venv`); the base-commit comparison used a scratch worktree.

## Known gaps

- Segmented-control hit area uses `overflow: clip` with a clip margin; neighbouring choices overlap by design.
- Under forced colours with a coarse pointer a field's extended target is dropped (a plain 28px bordered box).
- `.modal__close`, `.fleet-step`, `.switch`, `.fleet-icon-button` and the release list's text action button (`.update-item__action button`) keep their previous sizes (the plan scoped buttons to `.btn`, fields and dialog actions).
- `design_system_tokens.json` is untouched; the manifest is left for a later plan.
- iPad Safari may zoom on focusing a 13px field (accepted by the plan).

## Verification

- ruff, mypy (90 files), function size (4630 functions, none over 80), comment history, SPDX: all clean.
- Personal-page computed-style snapshot, base commit against this branch: `cmp` exit 0 (both 230,495,911 bytes).
- Phase 73/74 file list: the git diff of origin/main...HEAD (quiet) exit 0. `.github/workflows` untouched. Identifier check on added lines: 0 matches in code, CSS and skill.
- Full suite without coverage (`run-all-tests.sh`, interpreter in a separate venv): 205 failed, 20775 passed, 8 skipped. Every failure also fails on the base commit in this environment (192 known: server golden images, deploy scripts, app-server fixture, foundations titles, theme preview profile), except 13 that passed on rerun in isolation or are listed as flakes (place and flights pages, style tab previews), and one real miss, fixed afterwards (`test_browser_airline_suggest.py`, hit-area floor on a Console page at 1440px, now 13 of 13 passing).
- Not run: coverage floor (the instrumented suite took over an hour on this machine), the production deploy, anything in CI.

## Needs owner sign-off before merge

The stronger field edge `--console-line-strong` (screenshots: `fleet-*`, `users-*`, `frame-*` and the dialog capture in the screenshot folder).

## Self-Check: PASSED

Created files and commits verified present on `phase-79-01-console-tokens`.
