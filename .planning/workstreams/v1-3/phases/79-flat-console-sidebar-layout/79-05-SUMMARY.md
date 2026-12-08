---
phase: 79-flat-console-sidebar-layout
plan: 05
subsystem: companion-ui
tags: [console, system, battery, prepare, frame-label, flat, expandable-rows, touch-targets, skill-docs]
requires: [79-01, 79-02, 79-03, 79-04]
provides:
  - System page as a compact list of expandable rows (34px summary, 14px icon, state dot, chevron, open on warn and error) on the Console desktop, tiles kept on phones
  - Fleet back link on System from 960px (console-only markup)
  - flat Battery page (28px back link and switch track, flat card edges, chip radius)
  - flat Prepare a frame page (hairline steps, 11px uppercase step titles, 28px controls) and flat frame label page on screen (print unchanged)
  - helpers without_card_id and strip_card_ids so the list body carries the same cards without duplicate ids
affects: [79-06, 79-07, 79-08]
tech-stack:
  added: []
  patterns:
    - "Native details/summary list built server-side next to the topic groups; the Console sheet hides the tiles and groups, the personal and phone view hides the list"
    - "The list joins the page opening through the existing reveal class with --reveal-index 1 (the motion budget forbids new --motion-enter users)"
key-files:
  created:
    - companion/pages/system_list.py
    - companion/test_console_pages.py
    - companion/browser/test_browser_console_pages.py
  modified:
    - companion/pages/system_cards.py
    - companion/pages/health_page.py
    - companion/console/fleet_view.py
    - companion/static/style-console.css
    - companion/testdata/render_baseline.json
    - companion/browser/test_browser_console_helpers.py
    - test-support/console_phone_snapshot.py
    - test-support/console_screenshots.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
decisions:
  - "The branch starts from origin/main and the PR targets main, because #854 (plan 4) was already merged and the trees are identical"
  - "Rows carry data-topic and strip_card_ids exists, because the route-directories topic holds several cards under other keys than its own"
  - "The list wrapper uses the reveal class with --reveal-index 1 so the page-opening test and the motion budget both hold"
  - "The Reset a frame page shares the Prepare card, so it is flat on the Console too (visually checked, outside the named scope)"
  - "Printed frame label unchanged (OD-14); System rows keep the app's names (OD-8)"
status: complete
completed: 2026-12-08
commits: 5
plan_head_before: 665e65985bd7c818e2030978e908a09a17c9f83f
plan_head_after: a95a943021cb0207f992cd594834d8dba07221c7
actuals:
  tokens: 95000
  tasks: 3
  commits: 5
---

# Phase 79 Plan 05: Console System, Battery, Prepare and label flat Summary

System becomes a compact list of expandable rows on the Console desktop, with the Fleet back link, and Battery, Prepare a frame and the frame label page are flat, all from 960px; personal pages and every phone layout compute the same as before.

## What was built

- **System list** (`companion/pages/system_list.py`): one native `<details>` row per tile, 34px summary with a 14px icon, name, state word and value. Warn and error rows open on first view. A tile with no card becomes a bare row. The body holds the same card the tile group uses, with its id removed (`without_card_id`; `strip_card_ids` for topics that hold several cards), so the page has no duplicate ids in English or French.
- **System page**: the list is appended after the topic groups in `health_page.system_html`; `fleet_view.system_html` prepends the console-only back link. Below 960px the list is hidden and the tiles stay.
- **Console sheet** (`style-console.css`, now about 1330 lines, limit 1500): System block, Pages block (Battery, Prepare, label) and coarse-pointer additions (isolated stacks with a `::after` 44px extension at z-index -1 for each 28px control).
- **Instruments**: the phone/tablet snapshot gained "frame:live battery", "/fleet/prepare" and "label"; the screenshot tool gained `seed_label`, `battery` and `label` words.
- **Skill**: page-patterns, components and the "as of" line updated.

## Checks that matter

**Positional rules.** No `:last-child` rule targets `.system-topics`. The list sits after `.system-topics`. The `style.css` nth-child reveal rules target `.system-topics > .group-block` and are unaffected.

**/device.** An administrator GET of `/device` returns the same 404 as an unknown address, so there is no Console page at that address to restyle (pinned by a served-page test).

**Phase 74 hand-off.** None. No Phase 74 PR is open and the Phase 74 files are untouched against origin/main.

**Personal space and phone unchanged (proof).**
- Personal computed-style comparison against origin/main at 360 and 1280, light and dark: `before1 == before2`, `before1 == after1`, `before1 == after2` (all `cmp` exit 0), and again `before1 == final-after1` and `final-after2` after the last code change.
- Phone/tablet Console instrument (390 and 768, 44 route keys including System, Battery, Prepare and label): before and after files `cmp` equal, again after the final code (`console-final.json`).
- Render baseline: see below.

**Render baseline.** Changed keys: `/fleet`, `/fleet?flash=saved` and `/settings/calendar/disconnect` (all only the `style-console.css?v=` token), and `/fleet?view=system` (real content change plus the token).

**Gates on the final code.** ruff, mypy (92 files), function size (4949 functions, none over 80), comment-history guard, SPDX headers, sign-in surfaces and render baseline (27 passed). Zero phase or plan ids in added lines of companion and test-support.

**Screenshots** (outside the repo): `/private/tmp/claude-501/s/637573709265/scratchpad/screenshots-plan05/{before,after}` (19 and 23 files; 1280 light/dark and 960, System, an opened row, System with warnings, Battery, Prepare, label). The before set has no opened-row shot because that selector does not exist on main.

## Existing tests edited

Only assertions at 960px or wider changed; none skipped or deleted.
- `companion/test_system_route_sources.py`: ids list scoped to `.system-topics .sys-card`.
- `companion/browser/test_browser_system_tiles.py`: 1440 branches read the list rows, tiles hidden; glyph chip count scoped to `.system-topics`.
- `companion/browser/test_browser_system_route_sources.py`: `_route_cards` opens the list rows from 960px.
- `companion/browser/test_browser_battery_card.py`, `test_browser_ux_health_drawings.py`: switch choice floor 24px on the Console desktop (44 elsewhere).
- `companion/browser/test_browser_fleet_detail_pages.py`: back link floor via `tap_floor(page)`.
- `companion/browser/test_browser_small_fit_fixes.py`: `.system-list` and `.system-list__row` edges.
- `companion/browser/test_browser_fleet_page.py`: System text inset reads `.system-list__row`, inset 0 from 960px.
- `companion/browser/test_browser_audit4_fixes.py`: row lefts use `.system-list__row`.
- `companion/test_status_pages_04.py`, `companion/test_system_tiles.py`: count within the topic groups only.
- `companion/testdata/render_baseline.json`: regenerated.

## Deviations from Plan

**1. [Rule 3 - Blocking] Branch base.** #854 was already merged, so the branch starts from origin/main and the PR targets main.

**2. [Rule 1 - Bug] `strip_card_ids` and `data-topic`.** The route-directories topic holds several cards under other keys, so `without_card_id` alone would leave duplicate ids.

**3. [Rule 1 - Bug] Reveal class on the list.** `--motion-enter` may not be used by new selectors (`test_companion_app_04`), and the page-opening test needs the list to take part, so the wrapper uses `reveal` with `--reveal-index: 1`.

**4. Render-baseline verify assertion.** The plan asserts only `/fleet*` keys change; `/settings/calendar/disconnect` also changes by the stylesheet version token only (same as plan 3). Not relied on.

**5. Interpreter.** `server/.venv/bin/python3` does not exist here; `/tmp/p79venv/bin/python` was used.

**6. Test rig.** The module-scoped subprocess server takes `env_overrides`, so the rig builds its own `ConsoleRig`.

**7. Scope.** The Reset a frame page shares the Prepare card and is flat on the Console too.

**8. [Rule 1 - Bug] Core-group regressions fixed.** Two core tests failed because the card markup now appears twice (list and groups); they count within the topic groups now.

## Not run

- The full `./scripts/run-all-tests.sh` with coverage (96% floor); CI measures it.
- 24 `test_browser_foundations` title-scale tests and 2 `ux_04` drop-zone tests fail identically on main (known).
- The deploy workflow; nothing is merged.

## Known Stubs

None.

## Threat Flags

None. No new endpoint, auth path or file access; the list reuses the existing cards and escapes all text.

## Owner questions

- OD-8: System rows keep the app's names (Server, Data sources, Identification, Route directories, Answered by, Off-box backup). Confirm.
- OD-14: the printed label is unchanged. Confirm.
- Rows with no extra detail show a bare row; should the card head be repeated in the body instead?
- The warnings banner on System stays a bordered 6px-radius notice box. Acceptable, or flatter?

## Self-Check: PASSED
