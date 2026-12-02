---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 05
subsystem: companion
tags: [diagnostics, plain-language, home, i18n, leakage-test, browser-tests]
requires:
  - phase: 72-02
    provides: history_diag readers (latest_diag_row, recent_events), diag_codes classification helpers
  - phase: 72-04
    provides: test-support/diag_seed.py, the admin Diagnostics block as the last section of the Fleet frame page
provides:
  - companion/diag_plain.py (plain_state, PlainState, PLAIN_WINDOW_DAYS = 3)
  - companion/pages/home_diag_note.py (note_html)
  - companion/i18n_fr/diag_plain.py (eight French strings)
  - the note on a frame's Home, shown to owners, co-managers and an administrator's personal view
  - companion/test_diag_no_leak.py (leakage proof over every signed-in GET page and the Account page)
affects: [72-06, 72-07]
status: complete
actuals:
  tokens: 12782    # chars/4 over the realized diff (51128 chars, git diff 12075891..eef72501), the summary excluded
  tasks: 3
  commits: 3
plan_head_before: 120758915d0ae1c700fa36fe34652469fd0a608d
plan_head_after: eef72501cd166dcc9128f5d6f2359240025d3ee8
tech-stack:
  added: []
  patterns:
    - a pure classifier returns a key and two fixed messages, never a value from the data
    - one voice on Home: notification, then administrator attention row, then the diagnostic note
    - leakage test enumerates its pages from routes.ROUTES, so a page added later is covered
key-files:
  created:
    - companion/diag_plain.py
    - companion/pages/home_diag_note.py
    - companion/i18n_fr/diag_plain.py
    - companion/test_diag_plain.py
    - companion/test_home_diag_note.py
    - companion/test_diag_no_leak.py
    - companion/browser/test_browser_home_diag_note.py
  modified:
    - companion/pages/home_page.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
key-decisions:
  - "The note yields to the administrator attention row as well as to the amber or red notification (notice, then attention row, then note), not only to the notification: an administrator's existing warning is never hidden behind an informational sentence"
  - "The plan's freshness change was not needed: the Home freshness token already follows the newest device_health id, and a diagnostic report always arrives with a new row"
requirements-completed: [DIAG-03]
---

# Phase 72 Plan 05: Plain-language state on Home Summary

An owner or co-manager whose frame restarted unexpectedly, lost power, had trouble joining Wi-Fi or reported a screen fault in the last three days now sees one calm sentence and one tip on the frame's Home, in English or French, in a docked information toast; no code, figure, step name, time or administrator concept ever reaches them, and a test fetching every signed-in page proves it.

## What was built

- **Task 1, a45a3ce5.** `companion/diag_plain.py`: `plain_state(state_dir, now_iso)` reads the newest report and the events of the last `PLAIN_WINDOW_DAYS` (3) through `history_db.open_db` and the `history_diag` readers (fail closed: `sqlite3.Error` and `OSError` give None) and applies the priority restarted, power, wifi, screen with the `server/diag_codes.py` helpers. A crash event or the newest report with an unexpected reset reason gives restarted; a power reset reason gives power; an association-failure Wi-Fi reason in the newest report or a `failed_wake` event at the `wifi` step gives wifi; a panel busy or driver counter above zero in the newest report gives screen. It returns a `PlainState` (key plus two `i18n.msg` messages); no value from the data flows into it. 56 tests (priority, window edge at exactly three days, evidence older than the window, healthy and missing reports, refused-only history, unreadable history, unreadable clock, fixed texts with no digit and none of admin, administrator, code, channel, heap, memory in either language). The French file `companion/i18n_fr/diag_plain.py` is in this commit (see deviations).
- **Task 2, 471c4cf4.** `companion/pages/home_diag_note.py`: `note_html(ctx)` is `layout.toast_html` with the information tone, `docked=True`, `role=""`, the tip in a `home-notice__tip` span, classes `home-notice home-diag`, glyph `icon-info`, all text through i18n and escaped. `companion/pages/home_page.py`: one import and one expression (diff: 4 added, 3 removed). 34 tests over real HTTP (owner and co-manager, English and French, every state, calm cases, one voice, tone, words, the administrator's personal view, the open page's conditional refresh). Design record: `SKILL.md` and `references/page-patterns.md`.
- **Task 3, eef72501.** `companion/test_diag_no_leak.py` (11 tests) seeds every frame with distinctive values through the real writer (lowest internal heap 41234, lowest PSRAM 7340031, panic, Wi-Fi reason 204, channel 11, restart count 37, ring entry `blit`) and fetches, with the owner's and the co-manager's session, in English and French, every non-anonymous GET route of `routes.ROUTES` (device-scoped ones under the frame's prefix: 18 pages including Home, Display and its sub-views, Flights, Airlines, Location (`/detection`), the Account page and `/pair-frame`). None of `41234`, `7340031`, `handshake`, `panic`, `(code `, `Not reported by this firmware`, its French, `diag_`, the Diagnostics block's class names or any hyphenated reset or Wi-Fi code name appears. An administrator's personal pages carry the note and no Diagnostics block, which exists only in the Fleet console (a plain user is answered 404 there). `companion/browser/test_browser_home_diag_note.py` (12 tests): at 320 and 390 px, English and French, both explicit themes, the note is visible, wraps (more than one line), nothing overflows or clips, title and tip keep 4.5:1, it sits between the title block and the flight card; a healthy frame shows nothing.

## Verification (real outputs)

- Plan verify set (`test_home_diag_note`, `test_diag_plain`, `test_home_notice`, `test_home_state_card`, `test_freshness_token`, `test_i18n`, `test_render_baseline`, `test_access_matrix`, `test_structure_guards`, `-n auto`): 2205 passed.
- `pytest companion test-support --ignore=companion/browser -n auto`: 8173 passed, 5 failed. The 5 are `companion/test_app_server_fixture.py` (2) and `companion/test_theme_preview_profile.py` (3), the same five plan 72-04 recorded as failing identically on an extracted base commit.
- `companion/browser/test_browser_home_diag_note.py`: 12 passed locally (Playwright Chromium headless shell).
- Full `companion/browser` directory (`-n auto`, 13 min): 4684 passed, 39 failed. 13 of the failures (a mix of Home state card, quiet-hours dialog, round 11, style tab, ux_02, ux_03, place search, personalisation and sweep cases) pass when re-run alone (13 passed); the other 26 are `test_browser_foundations.py::test_titles_are_on_the_type_scale_in_the_display_face` (24) and `test_browser_ux_04.py::test_the_artwork_drop_zone_is_operable_from_the_keyboard_alone` (2), and the same 26 ids fail on an extracted copy of the base commit `12075891` (`diff` of the id lists empty). `test_browser_design_system_drift.py` and the Fleet, page-opening and diagnostics-card files passed.
- `ruff check .`: All checks passed. `mypy` (project module list): Success, no issues in 74 source files. `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4124 functions scanned, none over 80. `scripts/check_comment_history.py check`: exit 0. `scripts/check_spdx_headers.py check`: exit 0. `git diff 12075891 -- stub-server`: empty. The render baseline did not change (no note means byte-identical markup) and was not regenerated.
- Mutations done by hand and reverted: removing the window start from both reader calls fails 4 window tests; putting the note ahead of the notification in `home_page.py` fails the 3 one-voice tests; adding a seeded value (`41234`) as a comment in the note's markup fails 6 of the 11 leakage tests (owner and co-manager, both languages, and the administrator's personal pages).
- Acceptance checks: `grep -c home_diag_note companion/pages/home_page.py` is 2 (plus the import line shape: 2 matching lines); `git diff --numstat` of `home_page.py` over the plan is `4 3`.

## Deviations from Plan

**1. [Rule 2 - one voice] The note also yields to the administrator attention row.** The plan reads the expression "notice, then the note, then the existing administrator-only action row", which would hide an administrator's attention row (pipeline or device warning) whenever a note exists. The plan's own truth says a frame that already shows an amber or red notification shows no second note, and the attention row is such a toast. The expression is `notice or attention row or note`; a test renders the three cases. The diff to `home_page.py` stays at 4 added lines.

**2. [Sequencing] The French strings are in the Task 1 commit.** The plan lists `companion/i18n_fr/diag_plain.py` under Task 2, but the Task 1 module declares the messages, and `test_i18n` would be red without the French at that commit and the French wording test would be vacuous. Moving the file one commit earlier keeps every commit green.

**3. [Plan item not needed] `companion/freshness.py` untouched.** The Home token already includes `MAX(device_health.id)`; a report always carries a new row, so an open page picks the note up. Two tests (token differs after a report; a conditional freshness request gets 200 with the note after a report and 304 before it) prove it.

**4. [Scope] Leakage enumeration is wider than the plan's list.** It covers every non-anonymous GET route (including `/pair-frame` and the image routes probed with a placeholder name, which answer 404) rather than a hand list; administrator-only routes are fetched only in the administrator test.

**5. [Process] Branch-namespace guard not applied.** The orchestrator dispatched this run onto the named branch `phase-72-05-plain-state`; the protected-branch and detached-HEAD checks held. `state.*`, `roadmap` and `requirements` commands were not run (the orchestrator owns shared workstream state); `requirements-completed: [DIAG-03]` is recorded above.

## Human-check items

- **Owner, real phone (plan Task 3 human check):** with `scripts/run-local-verify.sh`, open a frame's Home as an owner on a real phone, English then French. A frame without data shows no note and a Home unchanged; a seeded copy (see the browser test) shows one calm sentence and one tip under the title block without crowding the flight card. Not done here (no production snapshot, no real device).
- **Screenshots for the owner** (not committed, scratchpad): `home_note_problem_en_phone_light.png`, `home_note_problem_fr_phone_dark.png`, `home_note_healthy_en_phone_light.png`, `home_note_healthy_fr_phone_dark.png`. The info glyph is a quiet grey line icon in both themes.
- **French wording review:** "Votre cadre a redémarré de façon inattendue ces derniers jours.", "L’alimentation de votre cadre a faibli et il a redémarré ces derniers jours.", "Vérifiez que votre box est allumée et que le mot de passe du Wi-Fi n’a pas changé.", "L’écran de votre cadre a signalé un problème lors d’une actualisation."

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. T-72-21 (fixed messages, no value returned, leakage test), T-72-22 (three-day window, priority and thresholds tested, wording says "in the last few days"), T-72-23 (no administrator word in either language, the note has no link), T-72-24 (fail-closed read, unreadable file tested) are mitigated as listed. Note for the owner: the existing amber and red notifications (not this plan) still say "contact an administrator"; the plan's rule about no administrator concept applies to the new note only.

## Self-Check: PASSED

- FOUND: companion/diag_plain.py, companion/pages/home_diag_note.py, companion/i18n_fr/diag_plain.py, companion/test_diag_plain.py, companion/test_home_diag_note.py, companion/test_diag_no_leak.py, companion/browser/test_browser_home_diag_note.py
- FOUND commits: a45a3ce5, 471c4cf4, eef72501 (ancestors of HEAD)
