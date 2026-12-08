---
phase: 79-flat-console-sidebar-layout
plan: 07
subsystem: companion-ui
tags: [console, release-surfaces, versions, release-policy, rollout-bar, touch-targets, skill-docs]
requires: [79-01, 79-02, 79-03, 79-04, 79-05, 79-06]
provides:
  - a frame's Versions page, the fleet release policy page with its rollout bar (and its promote form) and the Releases page are flat from 960px, with markup, text and actions unchanged
  - the three release routes (and the promote form) in the closing sweep
  - shared Console probes (shadows, radii, control heights, hit areas) in the Console helpers, a release seed shared by tests and the screenshot tool
  - skill references and as-of line for the finished flat Console
affects: [79-08]
tech-stack:
  added: []
  patterns:
    - "Cards of the release pages are sections between two hairlines (border-width 1px 0, no fill, radius 0); the rollout card keeps its state colour on those hairlines"
    - "The release stacks join the existing isolated-stack lists of the Console touch block instead of adding rules"
    - "Phase 73 rules that its own tests pin (the 28px mono promote version, the 44px segments of the policy type strip) are left as drawn"
key-files:
  created:
    - companion/browser/test_browser_console_releases.py
    - test-support/console_release_support.py
  modified:
    - companion/static/style-console.css
    - companion/browser/test_browser_console_helpers.py
    - companion/browser/test_browser_console_sweep.py
    - companion/browser/test_browser_update.py
    - companion/browser/test_browser_version_rows.py
    - companion/browser/test_browser_firmware_panel.py
    - companion/browser/test_browser_fleet_sections.py
    - companion/testdata/render_baseline.json
    - test-support/console_screenshots.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
decisions:
  - "Phase 73 precondition met: 73-12 SUMMARY is on origin/main (the Phase 73 work merged on 2026-12-06 and its close-out is #796) and no open pull request touches the release files (the only open pull request, #861, is a deploy-side change)"
  - "The release policy type strip stays 44px and the promote version stays 28px mono: companion/browser/test_browser_release_policy_selector.py and test_browser_release_policy_promote.py pin both at 1280px, and the plan forbids editing a Phase 73 test"
  - "The rollout card is 1px hairlines in its state colour instead of a 2px box (flat; the title, icon, counts and bar still carry the state)"
  - "The CSS fits the 1500-line cap of the Console sheet (1482 lines) by extending the existing group, stack and touch selector lists rather than adding rules"
metrics:
  duration: one session
  completed: 2026-12-08
status: complete
commits: 6
plan_head_before: af8b7fe74cd678dcaccd8d088b004de9344c2205
plan_head_after: ed5a0f5b4e409823fa589d995a6567bbc86f46a9
actuals:
  tokens: 21000
  tasks: 2
  commits: 6
requirements: [CON-01, CON-03, CON-04]
---

# Phase 79 Plan 07: Console release surfaces flat Summary

A frame's Versions page, the fleet release policy page (rollout bar and promote form included) and the Releases page are flat from 960px with their markup, text, actions and warning colours unchanged; the closing sweep covers them and the skill describes the finished Console. Personal pages and every layout below 960px are unchanged.

## Precondition (Phase 73 has landed)

- `git cat-file -e origin/main:.planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-12-SUMMARY.md` succeeds. The Phase 73 close-out commit on origin/main is `cb17b9cf` (2026-12-06, #796); the release card commits (`1bc6e578` fleet entry, `b4e737e0` type selector, `448ecd44`, `12f2e3ee`, `68a23efe`) are all on main.
- `gh pr list --state open` shows one pull request, #861 (an owner command endpoint under `deploy/` and `scripts/`); it changes none of `release_policy_card.py`, `update_page.py`, `update_settings_page.py` or `release_policy.py`.
- origin/main was `af8b7fe7` when the branch was rebased.

## What was built

- **Rules** (`style-console.css`, 1482 lines, cap 1500): the release cards (`.update-cta`, the version list and its empty state, the rollback notice, the confirmation card, the promote panel) are sections between two hairlines with no fill, shadow or corner, the rollout card keeping its state colour on those hairlines; the policy and frame groups join the existing key-value row rules (34px rows, one gap between sections, 11px bold uppercase headings); a version is one 34px row (dot, version, chips, date, notes toggle, quiet action at the right); Install, Revert, Pause, Cancel promotion, Resume, Retry and the confirmation buttons are 28px; the Releases type chooser is a 28px track; the switch thumb has no shadow. The three release stacks are added to the existing isolated-stack lists of the touch block, so every control gets its invisible 44px hit area under a coarse pointer and the drawing is the same.
- **Tests**: `test_browser_console_releases.py` (70 tests): flat (no blur, no shadow, no radius above 6px, no thick edge, cards are hairline sections) on the policy page, its promote form, a frame's Versions page and Releases at 1280 and 1000px in Light and Dark; 28px buttons and fields; the text of `main` equals its text with the Console sheets disabled; segment, chip, dot, switch and button colours (read as painted pixels) equal their colours with the Console sheets disabled; the rollout bar shows every segment with a fill and the counts in words ("0 up to date", "1 waiting", "1 in error"); Pause, Cancel promotion and the Critical, Promoted, Running and Paused chips keep their words; the server's install confirmation page is flat with 28px buttons; the Releases type chooser is 28px and the policy type strip is unchanged (44px); under a coarse pointer every button, link-button, summary and type link is drawn as with a mouse and keeps a 44px hit area that never covers a neighbour.
- **Sweep**: `/console/versions`, `/update?type=<a type no frame has>` and the frame's Versions page join the closing sweep (flat, 28px, French fit, touch).
- **Seed** (`test-support/console_release_support.py`): a promoted critical release, a paused release, an older release the frames run and a frame that used its three attempts, on the type the seeded frames have; a second type (second-hardware flag) with two releases and no frame, which `/update` serves without a redirect and whose policy section shows the promote form. The screenshot tool takes `--releases` and a `versions` word.
- **Skill**: `page-patterns.md` ("Console from 960px" paragraph for Versions and release policy, eight now), `components.md` ("Release surfaces" entry), `SKILL.md` (as-of line: the flat Console is complete).

## Verification

- **Personal space, computed styles, 360 and 1280px, light and dark** (`computed_style_snapshot.py`, origin/main `af8b7fe7` against final code `ed5a0f5b`, each run alone on an idle machine): origin/main runs 1 and 2 are identical (`cmp` 0); branch run 1 equals origin/main run 1 and run 2 (exit 0, 0); branch run 2 differed from both in one place only: `/display` at 360 light, four elements of the page-opening reveal captured while the animation was still running (`animation-name: skypane-reveal` and `skypane-reveal-fade` against `none`). The same difference shows between two origin/main runs (a third origin/main run differs from the first at the same byte), so it is capture timing of a page this plan does not touch. A third branch run equals origin/main run 1 (exit 0).
- **Phone and tablet Console instrument** (`console_phone_snapshot.py`, 390 and 768px): origin/main and branch `cmp` exit 0, on the first and on the final code.
- **Render baseline**: regenerated; the only changed keys are `/fleet`, `/fleet?flash=saved`, `/fleet?view=system` and `/settings/calendar/disconnect`, each in four variants (English and French, light and dark), and only the Console sheet version token differs. No key added or removed.
- **Pinned shell digest** (`test_sign_in_surfaces.py`): 25 passed; `test_render_baseline.py` passes with the baseline.
- **Non-browser (core) group**: 169 failed, 16484 passed on the branch against 169 failed, 16483 passed on origin/main (same machine): the two failure sets are identical.
- **Browser group (full), first run before the late edits**: 59 failed, 5509 passed. 26 are the known failures (24 `test_browser_foundations` title scale, 2 `test_browser_ux_04` drop zone). 17 were real and are fixed (see "Late fixes"); the other 16 passed when their files were rerun alone (load flakes). After the last edit the 2040 tests of every browser file that touches these pages, the Console token, catalogue and sweep tests and the stylesheet guards were run again: 2 failed, the known `test_browser_ux_04` drop zone, which also fails on origin/main.
- ruff, mypy (92 files), function size (4989 functions, none over 80), `check_comment_history`, `check_spdx_headers`: clean. Added lines of `companion/` and `test-support/` hold no decision, requirement, threat or phase identifier. `.github/workflows`, every Phase 73 and 74 file and test, the shared files and every stylesheet other than `style-console.css` are untouched (`git diff --quiet origin/main...HEAD` on each, exit 0).
- Screenshots (outside the repo): `/private/tmp/claude-501/s/637573709265/scratchpad/screenshots-plan07/before` and `.../after`, each with the release policy page with a rollout, its promote form (`console-versions-type-seeed-ee04-7in3-spectra6`), a frame's Versions page (`versions`) and Releases (`update-type-seeed-ee04-7in3-spectra6`) at 1280 light, 1280 dark, 960 light and 960 dark (32 files). The sets of plans 79-01 to 79-06 are in the sibling folders `screenshots` (plan 01) and `screenshots-plan02` to `screenshots-plan06`.

## Existing tests edited

No assertion was skipped or deleted. Every edit is at 960px or more on a Console page and re-points a 44px floor to the Console contract (28px drawn, 44px hit area only under a coarse pointer) with the existing `tap_floor` / `assert_hit_target` helpers:
- `companion/browser/test_browser_update.py`: the Install button's hit-target check (`.update-cta form button[type=submit]`, three places), the notes summary height, the row button height (twelve releases).
- `companion/browser/test_browser_firmware_panel.py`: the Install button height, the Revert button height, the notes summary height; the Versions heading is compared by its text content (the Console draws it uppercase, `inner_text()` returns the drawn capitals).
- `companion/browser/test_browser_fleet_sections.py`: the update card button height.
- `companion/browser/test_browser_version_rows.py`: the left edge of the notes toggle is shared across rows only below 960px (from 960px a version is one line and the toggle follows its date); the shared height above the version is still asserted at every width.
- `companion/browser/test_browser_console_sweep.py` and `test_browser_console_helpers.py`: the shadow, radius and control probes and the hit-area helper moved to the helpers (public names) so the release test reuses them; `same_drawing_label` now also cuts each label to its first 12 characters after blanking digits, because a relative time that changes its digit count ("9s" to "10s") shifted where the 24-character label ended and made the touch sweep flaky.
- `companion/testdata/render_baseline.json`: regenerated.

## Deviations from Plan

**1. [Rule 3 - Blocking] A second firmware type for the Releases page.** `/update` serves Releases only for a type no frame has; the only such type usable in tests is the gated second hardware, so the seed publishes it under the second-hardware flag, which the servers of the new test and the sweep also receive (`SECOND_HARDWARE_ENV`).

**2. Policy type strip and promote version kept as Phase 73 draws them.** The first version of the CSS made the policy page's type strip a 28px track and the promote version 18px. `test_browser_release_policy_selector.py` (segments are 44px targets at 1280px) and `test_browser_release_policy_promote.py` (version at least 24px) pin both and may not be edited, so the two rules were removed. Consequence: on the policy page the type strip is 44px while the Releases chooser and every button are 28px. See the owner question below.

**3. [Rule 1 - Bug] Flaky label in the existing touch sweep.** See `same_drawing_label` above.

**4. Promote form added to the covered pages.** It has no rollout, so it needs a type with releases and no promotion; the seed's second type gives that. Its option rows (a whole-row radio label) and the critical-release row keep their existing heights: the row is the control.

**5. Interpreter.** `server/.venv/bin/python3` does not exist here; `/tmp/p79venv/bin/python` was used.

**6. Tests first.** The release tests were written and seen failing against the unchanged sheet (32 of 62 failed: 28px, flat shadow, touch and track tests; the pages' radii and cards were already flat from the token remap) before the rules were written.

## Late fixes

The full browser run found, after the rules were in, seventeen failures: four test files that assert 44px floors, uppercase-free heading text or a left-aligned notes column on these pages (13 tests, re-pointed, listed above) and two Phase 73 test files that pin the type strip and the promote version (the rules were removed, deviation 2).

## Not run

- The full `./scripts/run-all-tests.sh` with coverage (the 96% floor): the groups were run without coverage. This plan changes one stylesheet and tests, so covered Python is untouched.
- A second full browser group after the last edit; the affected files were rerun instead (2040 tests, see Verification).
- The deploy workflow; nothing is merged.

## Known Stubs

None.

## Threat Flags

None. No route, form field, check or string changed; Pause, Cancel promotion, Resume, Retry, the critical switch, Promote and Install keep their forms, words and colours (asserted in Light and Dark), and the Phase 73 tests run unedited.

## Owner questions

1. The release policy page's hardware type strip (the tabs under the Fleet link) is still 44px tall while every other control on the page is 28px, because a Phase 73 test pins 44px for it. Where to look: the "after" screenshot `console-versions-1280-light.png` (the strip above the rollout card), and `companion/browser/test_browser_release_policy_selector.py` line 61. If you want it 28px like the Releases chooser, that test's 44px floor has to be re-pointed to the Console floor (one line); say so and it is a small follow-up.
2. The rollout card used a 2px box in its state colour; it is now two 1px lines in that colour, so it reads as a flat section. Say if you want the heavier outline back.

## Self-Check: PASSED
