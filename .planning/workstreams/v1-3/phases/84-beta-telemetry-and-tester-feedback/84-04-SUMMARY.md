---
phase: 84-beta-telemetry-and-tester-feedback
plan: 04
subsystem: console
tags: [diagnostics, console, period, counts, i18n, browser-tests]

requires: [84-02]
provides:
  - "diag_card: period_select_html, period_caption_html, counts_items_html, frame_parts, SECTION_ANCHOR, PERIOD_QUERY, CHECKINS_WARN_RATIO"
  - "fleet_view._diag_block: Diagnostic section with the period select on its heading line; frame_html(period=...) fed from page_html's query"
  - "CSS: #fleet-section-diagnostics grid heading line, quiet .diag-period select, .diag-period__caption, .diag-count--warn/--error/--none"
  - "test-support/ink_contrast.py: ink_contrast(locator) shared by browser tests"
affects: [84-06, 84-08]

tech-stack:
  added: []
  patterns:
    - "A control on a section heading line: h2 and form are siblings in a two-column grid, the form's box pulled back to the heading's line height so the line keeps its height under a touch pointer"
    - "Row status carried by a row-level modifier class that colours the row icon and the value"

key-files:
  created:
    - companion/test_diag_card_period.py
    - companion/browser/test_browser_console_diag_period.py
    - test-support/ink_contrast.py
  modified:
    - companion/pages/diag_card.py
    - companion/console/fleet_view.py
    - companion/i18n_fr/diag_admin.py
    - companion/static/style-console.css
    - companion/static/style-console-phone.css
    - companion/test_diag_card.py
    - companion/browser/test_browser_diag_card.py
    - companion/browser/test_browser_fleet_sections.py
    - companion/browser/test_browser_fleet_anchors.py
    - companion/browser/test_browser_console_fleet_view.py
    - companion/browser/test_browser_console_feedback2.py
    - companion/browser/test_browser_console_tokens.py
    - .claude/skills/sketch-findings-skypane/references/console.md

key-decisions:
  - "The section is left out only when the frame never checked in AND reports no diagnostics; a frame that checked in shows its counts (with Not reported) even without the diagnostics firmware"
  - "The no-script submit is a <noscript> Apply/Appliquer button (the Users role-select precedent), not a visually-hidden OK button"
  - "Updates show only the non-zero parts (2 succeeded, 1 failed, or both), None at zero; FR agrees in number (1 réussie / 2 réussies)"
  - "The select keeps 16px text under a touch pointer and below 960px (design-system zoom rule); 13px with a fine pointer"

requirements-completed: [TEL-01, TEL-02]

duration: 75min
completed: 2026-12-17
---

# Phase 84 Plan 04: Period counts in the Console Diagnostic section Summary

**A frame's Console Diagnostic section now opens with six counts over a period picked on its heading line (Last 24 hours, Last 7 days by default, Since delivery). The counts come from `frame_health.summarize`, and the existing last-report rows follow unchanged.**

## Performance

- **Duration:** ~75 min
- **Completed:** 2026-12-17
- **Tasks:** 2
- **Files:** 16

## Accomplishments
- The rows are Check-ins received ("412 of 480" / "412 sur 480", with "86%" / "86 %" and "outside quiet hours" when quiet hours were excluded), Crashes ("last: step wifi"), Failed wakes, Wi-Fi failures (top reason name), Updates ("2 succeeded · 1 failed", last failed version) and Redraws. Battery is not among them.
- Status colours: crashes and failed updates are red on the icon and the value. A non-zero failed-wake or Wi-Fi count, and check-ins under 80 %, are amber; the amber value text is mixed 55 % with the ink so it keeps 4.5:1. A value the frame never reported reads Not reported / Non communiqué in muted ink. Before the first check-in there is one No contact yet row. An unreadable history gets one neutral row.
- Since delivery shows a "Since 12 Dec" / "Depuis le 12 déc." caption, or "Since delivery · last 90 days" when retention caps the period.
- The period is a native select inside a GET form with action `/fleet#fleet-section-diagnostics` and a hidden `frame` field. It submits on change through the existing `data-autosubmit` handler in list-filter.js. `parse_period` allow-lists the value, so an unknown value falls back to 7 days and is never echoed.
- French thousands use a narrow no-break space (U+202F).

## Task Commits

1. **Task 1: period select and count rows** - `c2c7321` (feat)
2. **Task 2: browser proof of the period choice** - `bc64c41` (test)

## Deviations from Plan

1. **[Rule 1] Section visibility rule.** The old CSS hid the section whenever its one row was "Not reported". A frame with check-ins but no diagnostics now shows the section with its counts. Six existing browser and HTTP tests asserted the old layout and were updated: fleet sections, anchors, console fleet view, diag card row counts, the heading-gap probe (it now skips the heading-line control) and the tokens field check (it now excludes the quiet select, like the Users role select).
2. **No-script button.** The plan asked for a visually-hidden "OK" button. The console sweep requires every visible button to be control height, and the i18n test forbids a French string identical to its English one. It is a `<noscript>` "Apply" / "Appliquer" button instead, following the Users role-select pattern.
3. **Markup.** The h2 and the form are sibling children of the section, placed on one line by a CSS grid. Existing tests and helpers rely on `section > h2.section-label`.
4. **Touch text size.** The select is 16px under a coarse pointer and below 960px, following the design system's no-zoom rule. With a fine pointer it is 13px.
5. **Browser seed.** Periods never start before the first check-in. With only 2 days of check-ins, a crash 3 days ago would not count, so the test seeds 5 days of check-ins.
6. **Number helper.** `detection_page.format_count` uses U+00A0. The spec asks for a narrow no-break space, so a local helper uses U+202F.
7. **TDD order.** The implementation was written before `test_diag_card_period.py`, so no RED run was recorded.
8. **Shared test helper.** `test_suite_guards` rule G12 forbids importing from another test module. `_ink_contrast` moved to `test-support/ink_contrast.py`, and `test_browser_diag_card.py` now uses it too.
9. **Design-system doc.** `references/console.md` now describes the count rows and the period select, as the skill's keep-current rule requires.

## Verification

- `companion/test_diag_card_period.py` (19), `test_diag_card.py`, `test_console_fleet_view.py`, `test_diag_no_leak.py`, `test_i18n.py`, `test_suite_guards.py` and `test_console_reference.py` all pass.
- With `SKYPANE_REQUIRE_BROWSER=1`: `test_browser_console_diag_period.py` (8) passes, as do the neighbouring browser files: diag_card, fleet_sections, fleet_anchors, console_groups, console_fleet, console_fleet_view, console_feedback(2), console_sweep, console_tokens, console_phone, console, console_pages, fleet_page, page_opening and design_system_drift.
- `ruff check .`, `mypy` (104 files), `check_comment_history.py check` and `check_function_size.py --max 80` (none over) are all clean.
- The full companion suite was not run, as instructed.

## Self-Check: PASSED
