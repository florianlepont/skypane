---
phase: 84-beta-telemetry-and-tester-feedback
plan: 06
subsystem: companion
tags: [feedback, console, retours, nav, unread-count, access-matrix, browser]

requires: [84-01, 84-05]
provides:
  - "GET /console/feedback (list, ?frame=, ?page=) and GET /console/feedback/<id> (marks Read on GET only)"
  - "POST /console/feedback/<id>/done | /unread | /reopen (CSRF, administrator-only)"
  - "companion/console/retours.py: unread_count(state_dir), build_list_view, handlers, ROUTES, FLASH_DONE"
  - "companion/pages/retours_page.py: ListView, DetailView, render_list, render_detail, parse_state, problems_text, sender_name"
  - "prefs.set_request_unread_feedback / current_unread_feedback; Console sidebar Feedback entry with its count; phone More row and Unread dot"
  - "test-support/console_sweep_support.seed_feedback(state_dir, seed) and the sweep routes 'feedback' and 'feedback_message'"
affects: [84-07, 84-08]

tech-stack:
  added: []
  patterns:
    - "Only Console pages read the unread count (in _console_page after the scoped page context, and in _page_shell_for for the two Console frame routes)"
    - "A GET form whose native select submits on change: select[data-pick-submit] in nav-dropdown.js, a <noscript> submit button otherwise"

key-files:
  created:
    - companion/console/retours.py
    - companion/pages/retours_page.py
    - companion/i18n_fr/retours.py
    - test-support/matrix_rows_retours.py
    - companion/test_console_retours.py
    - companion/browser/test_browser_console_retours.py
  modified:
    - companion/console/routes.py
    - companion/ui/nav.py
    - companion/prefs.py
    - companion/app.py
    - companion/page_styles.py
    - companion/static/style-console.css
    - companion/static/style-console-phone.css
    - companion/static/nav-dropdown.js
    - test-support/console_sweep_support.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - companion/test_access_matrix.py
    - companion/test_route_table.py
    - companion/test_i18n.py
    - companion/test_console_shell.py
    - companion/test_nav_personal_console.py
    - companion/test_nav_spaces.py
    - companion/test_update_page.py
    - companion/browser/test_browser_more_sheet.py
    - companion/browser/test_browser_nav_spaces.py
    - companion/browser/test_browser_update.py

key-decisions:
  - "Mark as unread redirects to the list, not to the message: the message's GET would mark it Read again at once"
  - "The message page passes FEEDBACK_ROUTE as its Console route (Feedback stays current, no slug fold needed) and renders its own h1 (sender name) with omit_title"
  - "The More sheet order is Account, Feedback, Activity, Release policy, then the space switch"
  - "The frame shown is the frame name stored with the message; 'Open the frame' and the Frame row's link appear only while the frame still exists"

requirements-completed: [FBK-02]

duration: 120min
completed: 2026-12-17
---

# Phase 84 Plan 06: Console Retours Summary

**Administrators read and sort tester feedback in the Console: a Feedback / Retours sidebar entry with the unread count, a list grouped by day (sender name, state, frame, time, never the text), a message page that marks it Read on open and shows the escaped text with the frame state when sent, and Done / Unread / Reopen actions.**

## Accomplishments
- **List** (`/console/feedback`): rows grouped under day headings, newest first. Line 1 is the sender's first and last name (the e-mail when the account has no name), semibold while Unread. Line 2 is the state dot and word (Unread uses the accent, Read the hollow dot, Done green), then the frame and the relative time. No message preview. 50 rows per page; a page past the end shows the last page. A frame filter appears when 2 or more frames have feedback: a chip menu from 960px, a native "Frame / All frames" row below it. A `?frame=` value that fails `DEVICE_ID_RE` is ignored. The page has an empty state, an empty-after-filter state with an "All frames" link, and a storage-failure line.
- **Message page** (`/console/feedback/<id>`, digits only): a GET marks it Read; a HEAD does not. The h1 is the sender's name, with a caption line under it: state · frame · date. The page has a Message section (escaped, pre-wrap zebra block) and a "Frame state when sent" section. That section parses a closed list of keys: Frame (links to `/fleet?frame=`), Sent by (name with the e-mail muted below), Battery, Last contact, Software version and Recent problems. A row whose value is unknown is hidden. Header actions: a "Mark as done" secondary button and a ⋮ "More actions" menu (Mark as unread, Reopen feedback, Open the frame), each item with an icon. From 1200px the list stays as a 360px column beside the message. Below 1200px the message page has a "Feedback" back link, which the phone's compact bar also uses.
- **Navigation**: the Feedback entry (`icon-message`) comes after Users. A plain numeral at its right edge (aria-hidden) plus visually-hidden ", N unread" / ", N non lus" give the count; nothing shows at zero. On a phone the bar keeps its five cells. The More sheet gains a Feedback row with the count before the chevron, and the More cell gets the accent Unread dot plus the hidden suffix.
- **Access**: every route is `ADMIN_ONLY`, and the POSTs use `csrf=True`. Five access-matrix rows plus route-table and render-baseline (unauthenticated) entries cover them.

## Task Commits
1. **Task 1: routes, list and detail** - `fb86e57` (feat)
2. **Task 2: sidebar entry, unread count, phone More row** - `9de7509` (feat)
3. **Task 3: browser test and phone sweep** - `fd13ed2` (test)

## Deviations from Plan

**1. [Rule 1 - Bug] Mark as unread goes back to the list**
- Redirecting to the message (as planned for every action) ran the message's GET, which marked it Read straight away. The browser journey found this. The action now redirects to `/console/feedback`, where the row shows Unread.

**2. [Rule 3 - Blocking] Inventories and nav lists updated**
- `test_route_table.py` gained 4 sample middles, and `companion_render_snapshot.py` 5 unauthenticated requests. The baseline was regenerated three times. With asset hashes normalised, the only differences are the new unauthenticated entries and the Console pages' More sheet Feedback row.
- Tests that list the Console sidebar or More sheet by hand now include Feedback: `test_console_shell.py`, `test_nav_personal_console.py`, `test_nav_spaces.py`, `test_update_page.py`, and the browser tests `test_browser_more_sheet.py`, `test_browser_nav_spaces.py` and `test_browser_update.py`.
- `test_i18n.py`: "Message" is a cognate (`retours.section_message`).

**3. Additions not named in the plan**
- `page_styles.py`: `/console/feedback` and its message pages link the admin + console sheets. `.dot--hollow` lives in `style-c-console.css`.
- `nav-dropdown.js`: `select[data-pick-submit]` submits its GET form on change.
- In `app._page_shell_for`, the two Console frame routes (device page, airline Editor) also set the count, so their sidebar shows it.
- `console_sweep_support.seed_feedback` is shared by the sweeps and the new browser test.
- Under a coarse pointer the filter chip and pager links get a 44px `::after`, and the header actions get `isolation: isolate`. The desktop touch sweep needs both.

**4. Not built (left for later)**
- The phone "Mark as done" chevron row at the end of the message page: the header button is used at every width.
- The list header's ⋮ menu: its only item is the CSV download, which plan 07 owns.

## TDD Gate Compliance
Tasks 1 and 2 were committed as one feat commit each with their tests, so there is no separate failing-test commit (RED gate). Every behaviour bullet is still covered by `companion/test_console_retours.py`.

## Verification
- `companion/test_console_retours.py`: 38 passed (EN/FR list, filter, empty states, pager clamp, read on GET not HEAD, escaping, hidden rows, no network/location row, done/unread/reopen with toast, CSRF, 404s, plain user 404 and anonymous sign-in, storage failure, sidebar count, More row and dot, personal pages never count).
- `test_access_matrix.py` (3185), `test_route_table.py`, `test_csrf.py`, `test_post_origin.py`, `test_device_routes.py`, `test_render_baseline.py`, `test_structure_guards.py`, `test_suite_guards.py`, `test_console_stylesheet.py`, `test_console_reference.py`, `test_page_styles.py`, `test_i18n.py`: pass. Companion non-browser `-k nav` (138) and `-k "console or sidebar or sheet or more or space or admin or fleet"` (2708): pass.
- Browser (`SKYPANE_REQUIRE_BROWSER=1`): `test_browser_console_retours.py` (6) and the Console sweep, phone sweep and old-look tests pass. The `-k "sweep or retours or suite_guards or console_link or console_compact or phone"` run (1838) passed after the `test_browser_update.py` More-sheet count fix. More sheet, nav spaces, console groups and console feedback2 also pass.
- ruff, mypy (105 files), function size (none over 80), comment history: clean. `companion/app.py` is 1267 lines.

## Notes for later plans
- Plan 07 can add its "Download feedback (CSV)" item as a ⋮ menu in the list header. `retours_page.render_list` has no header menu yet.
- Plan 08 owns the design-system skill: the Feedback entry and count, the More row and dot, the list rows, the message page and the 1200px split are not yet in `references/console.md`.

## Self-Check: PASSED
