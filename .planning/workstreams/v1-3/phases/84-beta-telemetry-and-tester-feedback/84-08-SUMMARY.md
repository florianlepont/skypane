---
phase: 84-beta-telemetry-and-tester-feedback
plan: 08
subsystem: docs
tags: [privacy, compliance, frame-data, design-system, console, i18n]

requires:
  - phase: 84-01
    provides: "server/feedback.py FEEDBACK_RETENTION_DAYS, fleet.db schema 8 feedback tables, nightly prune"
  - phase: 84-02
    provides: "update_ok/update_failed device_events, frame_health.FIELD_USE"
  - phase: 84-05
    provides: "Home feedback routes and companion/feedback_snapshot.py KEYS"
  - phase: 84-06
    provides: "Console Retours list/detail, unread numeral"
  - phase: 84-07
    provides: "health and feedback CSV downloads, ⋮ export menus"
provides:
  - "/frame-data 'What is sent with your message' group (EN/FR), FEEDBACK_ITEMS tied to feedback_snapshot.KEYS, months from FEEDBACK_RETENTION_DAYS"
  - "/frame-data update result discloses its 90-day update_ok/update_failed events"
  - "COMPLIANCE.md: Tester feedback and 'Telemetry fields left out by choice' subsections, retention rows, Console views, open CNIL/GDPR checklist item"
  - "ARCHITECTURE.md: fleet.db schema 8 tables, update events, nightly feedback prune, feedback and CSV routes"
  - "Console components page: five new families (attention-row, diagnostic-counts, feedback-rows, feedback-entry, download-menu)"
  - "Skill references updated with an as-of line for 2026-12-17"
affects: [phase-84-verification, beta-handover]

tech-stack:
  added: []
  patterns:
    - "Disclosure items carry the code keys they cover; a test compares them with the code's key list"

key-files:
  created: []
  modified:
    - companion/pages/frame_data_page.py
    - companion/i18n_fr/frame_data.py
    - companion/test_frame_data_page.py
    - companion/browser/test_browser_frame_data_page.py
    - COMPLIANCE.md
    - ARCHITECTURE.md
    - companion/pages/components_console.py
    - companion/pages/retours_page.py
    - companion/i18n_fr/components.py
    - companion/test_console_reference.py
    - companion/browser/test_browser_console_catalogue.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/navigation.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md

key-decisions:
  - "The /frame-data paragraph says 'Only the people who run SkyPane can read them' / 'Seules les personnes qui gèrent SkyPane peuvent les lire' instead of the UI-SPEC's 'administrators': an existing test keeps the administrator concept off this plain-user page"
  - "Routes are not shown on the public /frame-data page; the snapshot keys are tied to its items by a test, and the routes are written in ARCHITECTURE.md, COMPLIANCE.md and the skill"
  - "Months shown = round(FEEDBACK_RETENTION_DAYS * 12 / 365) (365 -> 12)"
  - "The owner's CNIL/GDPR reading of telemetry and feedback stays an OPEN unchecked checklist item; the new COMPLIANCE.md parts are flagged as not yet read by the owner"

patterns-established:
  - "FeedbackItem(keys, label, icon): disclosure rows tied to feedback_snapshot.KEYS"

requirements-completed: [FBK-03, TEL-02]

duration: 70min
completed: 2026-12-17
---

# Phase 84 Plan 08: Feedback disclosure, privacy record and design system Summary

**`/frame-data` now tells testers what goes with a feedback message (snapshot items, what is never attached, 12 months, who reads it) in English and French. COMPLIANCE.md and ARCHITECTURE.md record the feedback store, update events, Console views and CSV downloads. The Console components page and the design-system skill cover the UI shipped by plans 01-07.**

## Accomplishments
- **/frame-data**: a sixth group, "What is sent with your message" / "Ce qui est envoyé avec votre message" (`icon-message`). It holds the UI-SPEC paragraph with the months taken from `FEEDBACK_RETENTION_DAYS`, one row each for battery level, last contact, software version and recent problems (`FEEDBACK_ITEMS`, which cover exactly `feedback_snapshot.KEYS`), a "Never attached" row (Wi-Fi name, network details, location) and a "Deleted with your account" row. The never-sent line now reads "Free text from the frame itself" / "Du texte libre venant du cadre lui-même". The update-result item declares the `update_ok`/`update_failed` events and their 90 days.
- **COMPLIANCE.md**: new "Tester feedback" subsection (what is typed, what the server attaches and never attaches, storage, administrators only, 365 days, deletion with the account, backups, the two audited CSV downloads with the sender's e-mail). New "Telemetry fields left out by choice" subsection, which a test compares with `FIELD_USE`. Retention rows for feedback and invitation dismissals, and the update events added to the Diagnostic row. The new Console views are listed in "Who sees what", and a reviewer question was added. An **unchecked** checklist item records that the owner's CNIL/GDPR reading is still open. The status-table action now names feedback too.
- **ARCHITECTURE.md**: fleet.db is at `user_version` 8 with `feedback` and `feedback_prompts`. history.db now stores `update_ok`/`update_failed` events, the nightly job prunes feedback, account deletion removes feedback, and a "Tester feedback and health views" paragraph lists the routes.
- **Console components**: five families, each built from the real helpers (`fleet_frames_list.attention_line`, `diag_card.counts_items_html`, `retours_page.row_html`, `entity_list.row_menu_html`), with strings in EN and FR.
- **Skill**: console.md (table rows and sections for the five components, plus the Diagnostic period, the Feedback message page and the list page), components.md (Tester feedback section: pill, invitation, sheet, thank-you, routes, snapshot keys, sprite icons), navigation.md (Feedback entry in the sidebar, More row and dot; sidebar order corrected to match the code), page-patterns.md (Home facts priority), and SKILL.md's as-of line.

## Task Commits
1. **Task 1: /frame-data feedback group and privacy record** - `0796316` (docs)
2. **Task 2: design-system skill and Console components samples** - `fb3cd38` (docs)

## Deviations from Plan

**1. [Rule 1 - Consistency] "administrators" wording on /frame-data**
- `test_a_plain_user_reads_who_sees_it_with_no_administrator_concept` forbids "administrator"/"administrateur" on the page. The last sentence of the paragraph therefore names "the people who run SkyPane" instead, matching the page's own "The person who runs SkyPane" row. The rest of the paragraph follows UI-SPEC word for word.

**2. [Rule 3 - Blocking] Tests that pin counts**
- The browser test for /frame-data (five groups, five heading icons) now expects six. `test_console_reference` expects 15 families instead of 10. The Console catalogue's no-shadow check now allows the hollow dot's inset ring, which is a stroke and not an elevation. `retours_page._row_html` became public `row_html` so the sample can use it.

**3. [Interpretation] Feedback routes on /frame-data**
- The orchestrator note asked for the routes and snapshot keys to be mentioned. The public page names the snapshot items in plain words, and a test ties them to `KEYS` and checks that no raw key or route shows. The routes themselves are in ARCHITECTURE.md, COMPLIANCE.md and components.md.

## Verification
- `companion/test_frame_data_page.py` (with the new COMPLIANCE.md tests), `test_compliance_credits.py`, `test_suite_guards.py`, `deploy/tests/test_docs.py`: 701 passed.
- Components, console-reference, i18n, render baseline, sign-in surfaces and structure guards: 387 passed.
- Whole non-browser suite `pytest -n auto companion server stub-server deploy --ignore=companion/browser`: 18336 passed, 20 skipped (root permission skips).
- Browser (SKYPANE_REQUIRE_BROWSER=1): frame-data page, frame prep label, console old look, console catalogue, design-system drift, console tokens: 93 passed.
- ruff, mypy, function-size gate (max 80) and comment-history guard are all clean.

## Open items
- The owner's CNIL/GDPR reading of telemetry and of feedback about other households is **open** (unchecked in COMPLIANCE.md "Before the first frame leaves home"). The owner has not yet read the new COMPLIANCE.md parts.

## Self-Check: PASSED
