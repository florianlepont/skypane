---
phase: 79-flat-console-sidebar-layout
status: human_needed
verified: 2026-12-14
score: 5/5 success criteria hold in behaviour; 3 carry stale ROADMAP numbers (owner-driven, see Deviations)
covered_files:
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-01-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-01-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-02-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-02-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-03-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-03-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-04-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-04-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-05-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-05-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-06-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-06-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-07-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-07-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-08-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-08-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-12-FRAME-OPTIONS-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-CONSOLE-LINK-ORDER-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-PAIR-PAGE-PLAN.md
  - companion/static/style-console-lists.css
  - companion/static/style-console-phone.css
  - companion/static/style-console.css
  - companion/ui/nav.py
covered_digest: "v4:sha256:05c95571ed12efc29050b2400122a5bf8fd7625539b3a3bb8e91df8b63594031"
behavior_unverified: 0
gaps: []
deferred:
  - truth: "The pending screen shows how far a frame's flashing has got"
    addressed_in: "Phase 74 (with or after)"
    evidence: "ROADMAP 'Deferred from Phase 79': flashing runs from the Prepare flow, no flash progress to read; Flash is a plain done step"
human_verification:
  - test: "Open the Console on a real touch laptop or iPad above 960px (light and dark, English and French); tap sidebar items, row actions, switches, steppers and fields"
    expected: "Every control takes a tap at a 44px hit area without the drawn compact look changing; focus ring visible with a keyboard; a field does not zoom the page on focus (16px text under a coarse pointer)"
    why_human: "Emulated coarse-pointer contexts pass in Chromium, but real Safari/iPad zoom-on-focus and hit-area feel cannot be asserted by a headless test"
  - test: "In the owner's browser, focus the invite-address field (feedback round 2, point 13)"
    expected: "No address suggestions are offered (inputmode=email, autocapitalize/autocorrect off)"
    why_human: "79-10-FEEDBACK-2.md lists this as 'to confirm in the owner's browser'; autofill behaviour is browser-specific"
  - test: "Owner sign-off that the grown scale replaces the ROADMAP numbers (see Deviations), and that ROADMAP success criteria 1 to 3 may be reworded to the shipped values"
    expected: "Owner accepts title 19px, text 14px, caption 13px, controls 30px, sidebar 196px, items 34px, rows 36px, table rows 34px, Fleet list 360px"
    why_human: "Only the owner can accept a deviation from the roadmap contract; no override with an accepter is recorded in the phase directory"
---

# Phase 79: Flat Console (Sidebar Layout) Verification Report

**Phase Goal:** From 960px up, the administrator Console is flatter and denser (thin sidebar, smaller type scale, flat rows and key-value sections, compact controls) with the personal pages and the whole phone layout rendering exactly as before.
**Verified:** 2026-12-14
**Status:** human_needed
**Re-verification:** No. This replaces the hand-written quick note, which cited no evidence and claimed "passed".

The Console behaviour is built, wired and guarded. Two things stop a plain `passed`: the ROADMAP numbers no longer match the shipped values (owner-driven drift, never recorded as an accepted override), and a few checks need a real device or the owner.

## Evidence gathered in this run

Targeted tests run in the worktree at `4f2a206f5` (no full suite, as instructed):

| Files | Result |
|-------|--------|
| `test_console_stylesheet.py`, `test_console_reference.py`, `test_console_scope.py`, `test_console_sidebar_link.py`, `test_console_shell.py` | 131 passed |
| `test_structure_guards.py` | 3 passed |
| `browser/test_browser_console_sidebar.py` | 37 passed |
| `browser/test_browser_console_tokens`, `_tables`, `_fleet`, `_fleet_view`, `_shell` | 163 passed |
| `browser/test_browser_console_sweep`, `_catalogue`, `_phone`, `_groups`, `_feedback`, `_feedback2`, `_pages`, `_releases`, `_editor`, `_activity` | 426 passed |
| `browser/test_browser_design_system_drift`, `_console_helpers`, `_console_link`, `_console_no_frame_button` | 45 passed |

No `TBD`, `FIXME` or `XXX` marker in the Console sheets, `nav.py` or `companion/console/`.

## Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | One Console token set and type scale under one scope; no shadow or blur; personal pages and phone serve the same rules as before | VERIFIED in behaviour, numbers deviate | Scope `dashboard-shell--console`, tokens declared in `style-console.css`. `test_every_console_rule_is_scoped_and_desktop_only` and `test_no_other_sheet_names_the_console_scope` guard that no rule is unscoped and no other sheet names the scope. The sweep proves flat, unblurred and fitting at 960/1280. Radius is 6px. The size values differ from the ROADMAP text (Deviation A). The "same CSS as before" wording no longer holds literally at HEAD (Deviation B). |
| 2 | About-176px sidebar with 28px items, plain tint for current, no space switch, "My frames" above Account, Sign out at the bottom, one Primary navigation landmark, icon-only controls named | VERIFIED in behaviour, numbers deviate | `test_browser_console_sidebar.py` (37 pass) covers flat full-height column, item height, no Console switch, bottom order My frames, Account, Sign out, French fit, `test_exactly_one_primary_navigation_landmark_is_exposed` (EN and FR). The shipped sidebar is 196px with 34px items (Deviation A). No test sweeps "every icon-only control has a name" across all Console pages (see Warnings). |
| 3 | Frame page State, Settings and Access as hairline sections of rows; Fleet list 320px beside the pane from 1200px; Users, Editor, Activity as 32px-row tables with a plain header and no card | VERIFIED in behaviour, numbers deviate | `test_browser_console_fleet.py`, `_fleet_view.py`, `_tables.py`, `_groups.py`, `_editor.py`, `_activity.py` pass. Fleet list column is 360px and table rows 34px (Deviation A). Round 2 removed section hairlines in favour of 56px gaps and zebra tint, so "separated by hairlines" is now "separated by gaps and a heading rule" (Deviation A). |
| 4 | 44px hit area on touch and touch-capable laptops above 960px; contrast 4.5:1 light and dark; focus visible | VERIFIED (emulated) / human for real devices | `test_touch_draws_every_control_as_a_mouse_does_and_keeps_a_44px_hit_area`, `test_the_touch_context_matches_the_coarse_queries`, the sidebar touch and 16px-field tests pass. `test_the_console_text_colours_reach_4_5_to_1_on_every_console_surface` (light, auto-dark, dark) and the 3:1 control-edge test pass; the focus-ring test passes. Real-device confirmation is a human item. |
| 5 | Skill references and "as of" line, drift manifest and Components catalogue describe the new Console in the same PRs | VERIFIED | `references/console.md` (453 lines) exists and `test_console_reference.py` compares its token tables with the manifest's `console` section and checks the route `/components/console`. `design_system_tokens.json` carries 196px/30px/34px/36px/360px/19px and the drift test passes. `SKILL.md` "As of" is 2026-12-14 and names the latest polish PRs (#1033, #1034, #1036). The Console components page is `/components/console` (`companion/console/components.py`). |

**Score:** 5 of 5 criteria hold in behaviour; none is PRESENT_BEHAVIOR_UNVERIFIED. 3 of them (1, 2, 3) read differently from the ROADMAP text.

## Deviations the ROADMAP does not yet state

**A. Owner-driven scale growth (not an accepted override on file).** ROADMAP criteria 1 to 3 and CON-01 name 18/13/12px type, 28px controls, a 176px sidebar with 28px items, a 320px list and 32px rows. After owner reviews (`79-09-FEEDBACK-1.md` point 2, then `79-10-FEEDBACK-2.md`, then later polish) the shipped values are title 19px, text 14px, captions 13px, controls 30px, sidebar 196px, items 34px, rows 36px, table rows 34px, list 360px, section gap 56px and zebra rows with no per-row hairline. Against the literal ROADMAP wording these criteria FAIL; against the owner's instructions they are met. The code, the manifest and the skill agree with each other, and tests derive sizes from the manifest. `ROADMAP.md`, `REQUIREMENTS.md` (CON-01, CON-02, CON-03) and `79-CONTEXT.md` still state the old numbers. To accept formally, add to this file's frontmatter:

```yaml
overrides:
  - must_have: "Console scale: title 18px, body 13px, captions 12px, controls 28px, sidebar 176px with 28px items, 32px table rows, 320px Fleet list"
    reason: "Owner feedback rounds 1 and 2 (79-09, 79-10) grew the scale by about 1.06 and replaced per-row hairlines with gaps and zebra"
    accepted_by: "owner"
    accepted_at: "<ISO timestamp>"
```

**B. "Personal pages and phone layout exactly as before" is no longer literally true at HEAD.** The shared `companion/static/style.css` changed after plan 79-01 through owner-approved follow-ups: #879/#881/#883 (Console link above Account in the personal nav, image-refresh stepper split, Frame section), #889, #911 (Identity section), #971, #956, #953 and #1034 (the phone More sheet no longer holds Theme and Language). Each PR carried a computed-style comparison against `origin/main`, but that proof is per PR, not a persistent test; the only standing guard is the scope-isolation test above. The owner approved these changes, so this is a documentation gap in the criterion, not a defect.

**C. The Console below 960px was changed by work on main although Phase 82 (CON-05) is still pending.** `style-console-phone.css` (614 lines), the plain-`screen` shared rules in `style-console.css` and the matching tests landed through #995, #1005, #1010, #1020, #1029 and later. `console.md` opens with "every layout below 960px [is] untouched" and then has a Phone section. ROADMAP Phase 79 says "Not in this phase: any change to the phone layout". The personal pages and the plain user's phone pages are unchanged by this; only administrator Console pages on a phone are. Phase 82 should record this as its start state, and the opening paragraph of `console.md` should be corrected.

## Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `companion/static/style-console.css` (1652 lines), `style-console-lists.css` (2355), `style-console-phone.css` (614) | VERIFIED | Substantive, served, registered; scope and media guards pass. Both desktop sheets exceed the 1500-line default but are listed in the structure guard's exception table, which passes. |
| `companion/ui/nav.py` Console sidebar and `i18n_fr` strings ("Mes cadres") | VERIFIED | Wired; sidebar tests pass in EN and FR. |
| `companion/console/components.py` `/components/console` | VERIFIED | Route registered; catalogue and reference tests pass. |
| `companion/testdata/design_system_tokens.json` `console` section | VERIFIED | Equal to the declared tokens in both directions (tests pass). |
| `.claude/skills/sketch-findings-skypane/references/console.md` | VERIFIED with a stale sentence | See Deviation C. |

## Requirements Coverage

| Requirement | Status | Evidence |
|-------------|--------|----------|
| CON-01 tokens, scale, scope | SATISFIED in behaviour (numbers per Deviation A) | stylesheet guards, tokens browser tests |
| CON-02 sidebar | SATISFIED (196px not 176px) | sidebar tests |
| CON-03 flat frame page, lists and tables, 320px column from 1200px | SATISFIED (360px, zebra and gaps in place of hairlines) | fleet, tables, groups tests |
| CON-04 44px touch, contrast, references, manifest, components page | SATISFIED (emulated); real-device check is human | touch, contrast, reference, drift tests |

No orphaned requirement: CON-05 is mapped to Phase 82 and is Pending.

## Must not break

| Item | Status |
|------|--------|
| Personal pages' served CSS | Scope isolation guarded by test. Shared sheet changed through owner-approved PRs (Deviation B). |
| Phone layout | Personal and plain-user phone unchanged by Console sheets. Administrator Console on a phone changed by Phase 82 work (Deviation C). |
| Design-system drift test | PASS (45 tests in the drift, helper and link files). |
| One Primary navigation landmark | PASS (EN and FR). |

## Warnings

1. No automated check that every icon-only control on every Console page has an accessible name. The sidebar link icon is asserted `aria-hidden` with a text name, and the row icons are asserted decorative, but nothing sweeps all Console routes for unnamed buttons or links. Criterion 2's "every icon-only control has a name" rests on review.
2. The previous hand-written 79-VERIFICATION.md cited no run. The "Checks run on every PR" line in it was not verified here (CI results were not inspected); only the targeted tests listed above were run locally.
3. Local-only: browser tests passed here on Chromium on macOS, so Safari and Firefox behaviour is untested in this run.

## Deferred

Flash progress on the pending screen waits for Phase 74 (documented in the ROADMAP; Flash is a plain done step). Not a gap.

## Gaps Summary

No code gap blocks the goal. The open items are the owner's acceptance of the grown scale (and a ROADMAP, REQUIREMENTS and CONTEXT reword to match), a correction of one stale sentence in `console.md`, and the device checks listed in `human_verification`.

---

_Verified: 2026-12-14_
_Verifier: Claude (gsd-verifier)_
