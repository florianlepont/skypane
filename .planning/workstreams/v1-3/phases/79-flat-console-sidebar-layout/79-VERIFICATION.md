---
phase: 79-flat-console-sidebar-layout
status: human_needed
verified: 2026-12-14T16:00:00Z
score: 5/5 success criteria hold (shipped scale accepted by the owner on 2026-12-14)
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
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-12-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-CONSOLE-LINK-ORDER-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-CONSOLE-LINK-ORDER-SUMMARY.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-PAIR-PAGE-PLAN.md
  - .planning/workstreams/v1-3/phases/79-flat-console-sidebar-layout/79-13-PAIR-PAGE-SUMMARY.md
  - companion/pages/users_page.py
  - companion/static/style-console-lists.css
  - companion/static/style-console-phone.css
  - companion/static/style-console.css
  - companion/ui/nav.py
covered_digest: "v4:sha256:4141625d788ad00cf26dc76e6bfeac79d9a69852c956669b5648f5543957d923"
behavior_unverified: 0
re_verification:
  previous_status: human_needed
  previous_score: "5/5 criteria hold in behaviour; 3 carry stale ROADMAP numbers"
  gaps_closed: []
  gaps_remaining: []
  regressions: []
gaps: []
deferred:
  - truth: "The pending screen shows how far a frame's flashing has got"
    addressed_in: "Phase 74 (with or after)"
    evidence: "ROADMAP 'Deferred from Phase 79': flashing runs from the Prepare flow, no flash progress to read; Flash is a plain done step"
human_verification:
  - test: "Open the Console on a real touch laptop or iPad above 960px (light and dark, English and French); tap sidebar items, row actions, switches, steppers and fields"
    expected: "Every control takes a tap at a 44px hit area without the drawn compact look changing; focus ring visible with a keyboard; a field does not zoom the page on focus (16px text under a coarse pointer)"
    why_human: "Emulated coarse-pointer contexts pass in Chromium, but real Safari/iPad zoom-on-focus and hit-area feel cannot be asserted by a headless test. Skipped in UAT on 2026-12-14: no touch device at hand"
  - test: "In Safari on the owner's Mac, focus the invite-address field in the invite dialog (feedback round 2, point 13)"
    expected: "No saved addresses and no Hide My Email are offered. The UAT on 2026-12-14 found Safari offering both; #1042 renamed the field (name invitee, id invite-person) and kept autocomplete=off, inputmode=email, autocapitalize/autocorrect off and the password-manager ignore attributes"
    why_human: "Autofill suggestions are browser-specific; the fix is not yet confirmed in Safari"
---

# Phase 79: Flat Console (Sidebar Layout) Verification Report

**Phase Goal:** From 960px up, the administrator Console is flatter and denser (thin sidebar, smaller type scale, flat rows and key-value sections, compact controls) with the personal pages and the whole phone layout rendering exactly as before.
**Verified:** 2026-12-14T16:00:00Z
**Status:** human_needed
**Re-verification:** Yes. The first report (status human_needed) went stale: `phase.complete 79` refused because `style-console.css` and `style-console-phone.css` changed after it ran.

The Console behaviour is built, wired and guarded, and the owner has accepted the grown scale. Two device or browser checks remain, so a plain `passed` is not honest yet.

## What changed since the previous verification (e8969fdb0)

`git log` on the covered sources since `e8969fdb0` shows two commits touching the two stylesheets:

| Commit | `style-console.css` | `style-console-phone.css` | Other covered source |
|--------|--------------------|---------------------------|----------------------|
| `57f72d56a` #1042 Invite dialog | +33 lines: rules for `#dlg-invite-user` Administrator choice (18px box, role name in full ink, muted note line in `--console-caption-size`), all under `.dashboard-shell--console` | none | `companion/pages/users_page.py`: email field renamed `invitee` (id `invite-person`), note span added; `i18n_fr/admin_users.py` |
| `7008bd720` Phase 82 plan 07 | none | +19/-4: Console tab bar painted with `--console-page` and `--console-line`; Editor filter tabs `min-height` from `--console-control-h` to `--console-hit` (44px). Both are phone (below 960px) rules | tests and sweep support only |

No token value changed. `--console-sidebar-w: 196px`, `--console-control-h: 30px`, `--console-item-h: 34px`, `--console-row-h: 36px`, `--console-list-w: 360px`, `--console-title-size: 19px`, `--console-text-size: 14px`, `--console-caption-size: 13px`, `--console-hit: 44px`, `--console-radius: 6px` are read from `style-console.css` lines 27 to 41 in this run. `companion/ui/nav.py` and `style-console-lists.css` are unchanged since `e8969fdb0`. The new desktop rules are scoped and flat (no shadow, no blur, radius 5px on the box); `test_console_scope` passes.

## Evidence gathered in this run

Targeted run in the worktree (no full suite), `PYTHONPATH=.:test-support:companion`, `-n 8`:

| Files | Result |
|-------|--------|
| `test_console_stylesheet.py`, `test_console_reference.py`, `test_console_scope.py`, `browser/test_browser_console_tokens.py`, `browser/test_browser_console_sidebar.py`, `browser/test_browser_users_invitation.py` | 208 passed, 0 failed |

These include the scope guards, the manifest-versus-served-token equality in light and dark, the touch 44px hit-area and 4.5:1 contrast tests, the 37 sidebar tests and the invite dialog tests. The broader sweeps from the first report (about 770 tests across the Console browser files) were not re-run; only #1042 and one phone-only commit touched the covered sources since, and neither changes a desktop token.

No `TBD`, `FIXME` or `XXX` marker in the diff since `e8969fdb0` for the covered files.

## Observable Truths (ROADMAP success criteria)

The ROADMAP and REQUIREMENTS now state the shipped numbers (title 19px, body 14px, captions 13px, controls 30px, sidebar 196px, items 34px, rows 34px, list 360px), so the criteria are read literally in this run.

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | One Console token set and type scale under one scope (19/14/13px, controls 30px, radius at most 6px, no shadow or blur); personal pages and phone serve the same rules as before | VERIFIED (wording caveat B) | Tokens present with these values; scope, flat and unblurred tests pass (`test_console_scope`, tokens browser tests). The "same CSS rules as before" wording is guarded only by scope isolation (Deviation B). |
| 2 | About 196px sidebar with 34px items, plain tint for current, no space switch, My frames above Account, Sign out at the bottom, one Primary navigation landmark, icon-only controls named | VERIFIED | `--console-sidebar-w: 196px`, `--console-item-h: 34px`; 37 sidebar tests pass. No sweep proves every icon-only control on every Console page has a name (Warning 1). |
| 3 | Frame page State, Settings and Access as sections of rows with room and zebra; Fleet list 360px from 1200px; Users, Editor and Activity as 34px-row tables, plain header, no card | VERIFIED | `--console-list-w: 360px`, `--console-row-h: 36px`; tokens and manifest equality tests pass. The table row value is carried by the manifest and checked by the first report's table and fleet tests (not re-run). |
| 4 | 44px hit area on touch and touch-capable laptops above 960px; contrast 4.5:1 light and dark; focus visible | VERIFIED (emulated); real device is human item 1 | Touch-context, 44px and contrast tests pass in this run. Real iPad or touch laptop skipped in UAT. |
| 5 | Skill references, "as of" line, drift manifest and Components catalogue describe the new Console in the same PRs | VERIFIED | `test_console_reference.py` passes (manifest section and `/components/console` route); the tokens test compares served tokens with the manifest. |

**Score:** 5 of 5 truths verified; none is PRESENT_BEHAVIOR_UNVERIFIED.

## Resolved since the previous report

- **Owner sign-off on the grown scale: ACCEPTED on 2026-12-14** (UAT test 3, result pass). ROADMAP, REQUIREMENTS and CONTEXT carry the shipped numbers. The former Deviation A is closed and needs no override.
- Plans 79-12 and 79-13 now have summaries: `79-12-SUMMARY.md` (status partial), `79-13-CONSOLE-LINK-ORDER-SUMMARY.md` and `79-13-PAIR-PAGE-SUMMARY.md` (complete), all added to `covered_files`.

## Plan 79-12 status (not a Phase 79 gate)

PR 1 (the Frame section in place of the Console Retire row, in #881) and the Label row (PR 2) are delivered. **PR 3, removal of the retired-frame concept (server, schema, strings, screen, migration), is deferred on purpose** and waits for two owner answers: Q1, what becomes of frames retired today; Q2, what an owner's Remove frame does once Retire is gone. The Retired group and Reactivate stay until then. This is separate work to plan when the owner answers; it is not a gap against the five success criteria.

## Remaining deviations

**B. "Personal pages and phone layout exactly as before" is not literally true at HEAD.** The shared `companion/static/style.css` changed after plan 79-01 through owner-approved follow-ups (#879, #881, #883, #889, #911, #971, #956, #953, #1034). Each PR carried its own computed-style comparison, but the only standing guard is the scope-isolation test. Documentation gap in the criterion, not a defect.

**C. The administrator Console below 960px was changed by work that landed on main before Phase 82 (CON-05) completes.** `style-console-phone.css` (now with the tab-bar paint and 44px Editor filter tabs from Phase 82 plan 07) and its tests changed the Console on a phone. Personal pages and plain-user phone pages are unaffected. `references/console.md` still opens by calling every layout below 960px untouched; that sentence should be corrected with Phase 82.

## Required Artifacts

| Artifact | Status | Details |
|----------|--------|---------|
| `companion/static/style-console.css`, `style-console-lists.css`, `style-console-phone.css` | VERIFIED | Substantive and served; scope and media guards pass after #1042 and Phase 82 plan 07. |
| `companion/ui/nav.py` Console sidebar | VERIFIED | Unchanged since the previous report; sidebar tests pass. |
| `companion/pages/users_page.py` invite dialog | VERIFIED | Field `invitee` / `invite-person`, autofill-off attributes present, Administrator note wired to the new CSS; invitation browser tests pass. |
| `companion/console/components.py` `/components/console` | VERIFIED | Route registered; reference tests pass. |
| `companion/testdata/design_system_tokens.json` `console` section | VERIFIED | Equal to the declared tokens in both directions (tokens tests pass). |

## Requirements Coverage

| Requirement | Status | Evidence |
|-------------|--------|----------|
| CON-01 tokens, scale, scope | SATISFIED | stylesheet, scope and tokens tests |
| CON-02 sidebar | SATISFIED | sidebar tests |
| CON-03 flat frame page, lists, tables, 360px column from 1200px | SATISFIED | token values and the earlier fleet, tables and groups tests |
| CON-04 44px touch, contrast, references, manifest, components page | SATISFIED (emulated); real device is human item 1 | touch, contrast, reference tests |

No orphaned requirement: CON-05 is mapped to Phase 82 and is Pending.

## Human Verification Required

1. **Real touch device above 960px.** Open the Console on a touch laptop or iPad (light and dark, English and French). Expected: 44px hit areas without the drawn look changing, visible focus ring, no zoom on field focus. Why human: emulation passes in Chromium, real Safari zoom and hit feel cannot be asserted headlessly. Skipped in UAT on 2026-12-14 (no device).
2. **Safari invite field after #1042.** Focus the invite address field. Expected: no saved addresses and no Hide My Email. Why human: the UAT found Safari offering both before the rename; the fix is not confirmed in Safari.

## Warnings

1. No automated check that every icon-only control on every Console page has an accessible name; criterion 2's wording rests on review.
2. Only the targeted tests above were run in this re-verification; CI results were not inspected, and Chromium on macOS is the only browser exercised.

## Deferred

Flash progress on the pending screen waits for Phase 74 (documented in the ROADMAP). Not a gap.

## Gaps Summary

No code gap blocks the goal and no regression was found. The phase stays `human_needed` only for the real touch device check and the Safari invite-field check. Plan 79-12 PR 3 is owner-gated follow-up work, not a Phase 79 gate.

---

_Verified: 2026-12-14T16:00:00Z_
_Verifier: Claude (gsd-verifier)_
