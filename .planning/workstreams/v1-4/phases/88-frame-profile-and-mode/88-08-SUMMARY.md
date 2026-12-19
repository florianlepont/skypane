---
phase: 88-frame-profile-and-mode
plan: 08
subsystem: docs, design-system, phase-gate
tags: [architecture, runbook, design-system-skill, validation, full-gate, page-opening]

requires: [88-02, 88-03, 88-04, 88-05, 88-06, 88-07, 88-09, 88-10]
provides:
  - ARCHITECTURE.md and deploy/README.md describe frame_profile:<mac> and device_config display_mode
  - the design-system skill describes the Prepare Profile select, the Profile tiles, a Photo frame's navigation and Home B2
  - 88-VALIDATION.md signed off (nyquist_compliant, wave_0_complete)
  - the frame page's entrance order restored (Profile dialogs moved after the sections)
affects: [89, 90, 91, 92, 93]

key-files:
  created: []
  modified:
    - companion/console/fleet_view.py
    - ARCHITECTURE.md
    - deploy/README.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
    - .claude/skills/sketch-findings-skypane/references/navigation.md
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .planning/workstreams/v1-4/phases/88-frame-profile-and-mode/88-VALIDATION.md

key-decisions:
  - "The live frame page's Profile dialogs close the list of sections (after Diagnostics), like a pending frame's dialogs already did, so no dialog sits between two sections"
  - "The runbook documents only a read-only count of frame_profile: rows; a profile is changed through the audited Console action"
  - "The rollback note says plainly that an older release draws every frame as Plane again"

requirements-completed: [PROF-01, PROF-02, PROF-04]

duration: ~2h30 (most of it the full gate)
completed: 2026-12-19
---

# Phase 88 Plan 08: Docs, design-system skill, validation sign-off and full gate Summary

**The state map, the runbook and the design-system skill now describe the frame profile as it ships. The full gate is green. One real regression was found and fixed: plan 04 had pushed the Tools section out of a frame page's opening animation.**

## Accomplishments
- `ARCHITECTURE.md`:
  - a paragraph on `frame_profile:<mac>` next to `frame_window:<mac>`: who writes it, the `frame.prepare` / `frame.profile` audit rows, Plane when absent or unknown, kept across claim, Reset and retirement, settings kept on a change;
  - the poll description: a photo-mode frame is held before any other check and its cycle writes no panel or gallery, only the battery latch and the heartbeat;
  - a new persistent-state table row;
  - `display_mode` in the `device_config.json` row (omitted at plane, carried forward, read-only, not a render input);
  - `frame_profile:` added to the migrations note's list of meta-only keys.
- `deploy/README.md`: a new "Per-frame profile" section after the calibration one, covering:
  - what the profile does and where it lives;
  - a read-only `sqlite3` count of `frame_profile:%` rows on the VPS;
  - reloading Prepare across a deploy (the old page's commit is refused with nothing written, and can be retried);
  - rolling back (an older release draws every frame as Plane; deleting the row returns a frame to Plane in any release).
- Skill:
  - `page-patterns.md`:
    - Prepare step 1's Profile select: Choose…, no default, Both with the early-testers wording, Continue gated, collapsed line, next frame back to step 1, the refusal text, none on Factory reset;
    - the Profile row: tiles, native radios over the tiles, tokens, per-target confirmation, noscript Change, also on a pending frame's own Settings section;
    - Home of a Photo frame (B2, `.photo-empty*`).
  - `navigation.md`: a Photo frame lists Home alone, and its plane pages answer 303 to Home through `photo_gate`. This closes the "Planned" line.
  - `console.md`: Profile tiles from 960px (400px group, 30px tiles, 16px icons, 11px hint, 7px coarse-pointer reach) and on a phone (full width, 64px, icon above label, no shown-value select).
  - `SKILL.md`: a new "As of: 2026-12-19" clause, and the old "Planned change" gap reworded.
  - No token was added (the manifest is unchanged).
- `88-VALIDATION.md`: every row ✅ green, Wave 0 and sign-off ticked, `nyquist_compliant: true`, `wave_0_complete: true`. The function-size command was corrected to the form that runs (`check --max 80 <dirs>`; the bare `check_function_size.py` exits with a usage error).

## Task Commits
0. **Rule 1 fix: Profile dialogs out of the entrance order** — `fdcc58c`
1. **Task 1: State map and deploy notes** — `f8c4941`
2. **Task 2a: Design-system skill** — `2dd3fe6`
3. **Task 2b: Validation sign-off after the full gate** — `5bf76b1`

## The two known failures

**1. `test_browser_page_opening.py::test_the_sections_of_a_frame_enter_in_order_on_a_phone`: caused by phase 88 (plan 04), now fixed.**

The 88-04 SUMMARY recorded this as pre-existing, but that was wrong:

- It passes on `origin/main` (8863ec6) and on the branch's merge base (46f6b9b), both run in temporary worktrees.
- It failed on this branch's HEAD before the fix.
- Cause: `_settings_block` appended the two Profile confirmation dialogs straight after the Settings section. The `.fleet-blocks` children became `state, settings, dialog, dialog, access, …`, so the Tools section (`.fleet-block--options`) moved from child 6 to child 8. The shared opening rule `.dashboard-main[data-page-open] .group-block:…:nth-child(-n + 6)` then stopped animating it:
  - on a phone only 4 blocks entered (`[0, 120, 180, 240]`, Tools missing);
  - from 960px Access (now child 5) took the `n + 4` step instead of its own `nth-child(3)` step.
- Fix: a new `_profile_dialogs()` puts the dialogs at the end of the section list, after Diagnostics, as the pending page already did. The test now passes and nothing was loosened. The frame-page browser and served-HTML tests pass (`test_browser_page_opening.py`, `test_browser_console_profile.py`, `test_console_profile_page.py`, `test_console_fleet_view.py`, `test_render_baseline.py`, `test_display_detection_card.py`: 247 passed).

**2. `test_browser_overhaul_sweep.py::test_the_page_does_not_shift_while_it_settles[chromium-user-home]` (CI run 50491351774 on 0c33b4a): not caused by this phase; it is load-dependent timing.**

- What timed out was the test's setup: `wait_for_function(FINITE_ANIMATIONS_DONE, timeout=10000)` in `_open`, not the shift assertion.
- The diff 24f124d → 0c33b4a (CI green → CI red) touches only Prepare/Reset files, their tests and the plan docs. Nothing touches the owner's Home, its CSS or its scripts. Plan 07 had already made Home byte-identical for a Plane frame apart from the `style-home.css?v=` token.
- Locally the test passed 6 out of 6 runs on HEAD and 6 out of 6 on the merge base.
- The time to settle on `user-home` is the same on both: about 1.0–1.1 s (3 measurements each), far below the 10 s limit.
- It also passed inside its full browser shard in this gate.
- It has not failed in any other recent failed CI run checked (8 runs).
- Left unchanged. If it recurs on CI, the right fix is the CI shard's load or that test's settle budget, which belongs outside this phase.

## Full gate (at 2dd3fe6)
Run as `scripts/run-all-tests.sh` partial runs (`SKYPANE_TEST_GROUP` / `SKYPANE_TEST_SHARD`, `SKYPANE_REQUIRE_BROWSER=1`, junit + coverage data kept per shard, then combined), because the whole suite in one command takes longer than the 10-minute foreground limit:

| Group | Shards | Tests | Failures | Skipped |
|-------|--------|-------|----------|---------|
| core | 3 | 20,258 (8,661 / 6,395 / 5,202) | 0 | 7 |
| browser | 12 | 6,994 (773 / 818 / 570 / 572 / 667 / 701 / 482 / 552 / 483 / 391 / 466 / 519) | 0 | 1 |
| **total** | 15 | **27,252** | **0** | 8 |

- The 8 skips are all environment skips. Seven need a non-root euid ("root ignores permission bits"), and `test_expired_leaf_fails` needs an openssl that can backdate a certificate. `ci_gates.py totals` flags them only because this sandbox runs as root; CI runs them.
- Combined coverage: **96%** (TOTAL 43,948 statements, 1,587 missed), at the `fail_under = 96` floor, and `coverage report` exits 0.
- `ruff check .`: clean.
- `python3 -m mypy`: no issues in 354 files.
- `check_function_size.py check --max 80 …`: 6,141 functions, none over 80.
- `check_comment_history.py check`: clean.

## Deviations from Plan
- **[Rule 1 - Bug] Frame page entrance:** fixed in `companion/console/fleet_view.py` (not in the plan's files), as described above. The 88-04 SUMMARY's "pre-existing" note is superseded by this one.
- **Desktop tile height in the skill:** the plan said 32px tiles. What ships is 30px (`--console-control-h`, as the 88-04 SUMMARY says), and the skill records 30px.
- **Gate command:** the plan's one-line verify (`run-all-tests.sh && … && check_function_size.py && …`) was run as sharded partial runs with the coverage combined by hand, plus the function-size gate in its `check --max 80 <dirs>` form. Same coverage of tests and the same floor.

## Issues Encountered
None left failing.

## Next Phase Readiness
Phases 89–93 can read where the profile lives (state map and runbook) and how its UI looks (the skill). The skill's Known gaps still names the Photos pages, which are not built yet.
