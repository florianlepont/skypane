---
phase: 84-beta-telemetry-and-tester-feedback
plan: 07
subsystem: companion
tags: [csv, export, audit, console, health, feedback, rssi]

requires: [84-02, 84-03, 84-06]
provides:
  - "companion/health_csv.py: HEADER, UNREPORTED_FIELDS, MAX_DAYS, list_frames, days_for, day_bounds, frame_rows, health_rows"
  - "companion/console/csv_export.py: HEALTH_CSV_ROUTE, FEEDBACK_CSV_ROUTE, ACTION_HEALTH_EXPORT, ACTION_FEEDBACK_EXPORT, FEEDBACK_HEADER, csv_text, render, feedback_row, recent_problems, ROUTES"
  - "GET /fleet/export/health.csv and GET /console/export/feedback.csv (admin-only, audited)"
  - "entity_list.row_menu_html: optional icon per item (4-tuple) and extra_class"
  - "Fleet list header and Feedback list header ⋮ menus (class export-menu)"
affects: [84-08]

tech-stack:
  added: []
  patterns:
    - "Download: refuse any query -> build body in memory -> audit row in a transaction -> headers with Content-Length -> body; 503 plain text on audit failure, HEAD never audits"
    - "Spreadsheet-safe cells: apostrophe before a text starting with = + - @ tab CR; numbers untouched"

key-files:
  created:
    - companion/health_csv.py
    - companion/console/csv_export.py
    - companion/test_health_csv.py
    - companion/test_console_csv_export.py
    - companion/browser/test_browser_console_csv_menus.py
    - test-support/matrix_rows_csv_export.py
  modified:
    - companion/console/routes.py
    - companion/console/retours.py
    - companion/pages/fleet_frames_list.py
    - companion/pages/retours_page.py
    - companion/pages/audit_page.py
    - companion/ui/entity_list.py
    - companion/i18n_fr/admin_fleet.py
    - companion/i18n_fr/admin_lifecycle.py
    - companion/i18n_fr/retours.py
    - companion/static/style-admin.css
    - companion/static/style-c-lists.css
    - companion/static/style-console.css
    - companion/test_access_matrix.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - pyproject.toml

key-decisions:
  - "The feedback download lives at /console/export/feedback.csv, not /console/feedback/export.csv: every path under /console/feedback/ is a message page and the route table refuses a path matched by two routes"
  - "The feedback CSV carries sender_first_name and sender_last_name before sender_email (orchestrator request), 13 columns"
  - "Health days are Paris days (Europe/Paris, not the request's display zone): the file covers the whole fleet and the CSV is built outside a page context"
  - "Frames in the health CSV: registered frames plus a re-activated pending frame whose history directory is still recorded; a pending frame never paired has no history and no row; retired frames are left out"
  - "Audit rows: target fleet, detail {scope, rows} only"

requirements-completed: [TEL-03, TEL-02]

duration: 75min
completed: 2026-12-17
---

# Phase 84 Plan 07: Console CSV downloads Summary

**Administrators download the health per frame per day and every kept tester message as CSV from two ⋮ menus in the Console, each download audited before its first byte, formula-safe and refused with any query string.**

## Accomplishments
- **Health rows** (`companion/health_csv.py`): one row per frame per Paris day, from the first check-in still on record, at most 90 days, oldest first. Every count comes from `frame_health.summarize` over that day's explicit `[start, end)` (today ends at now), so it matches the Diagnostic section. Battery min, max and drop (first minus last, floored at 0) are read from the raw check-ins through the frame's own discharge curve. `rssi_median` is the median of the day's non-NULL RSSI. A value not reported is an empty cell. The `unreported_fields` note (`boot_reason;diag_wifi_new;diag_wifi_refused;prev_seq;wake_seq`) is on every row. A daylight-saving day is one row (23 or 25 hours). A frame whose history cannot be read is skipped, and only its id is written to stderr.
- **Downloads** (`companion/console/csv_export.py`): both responses are `text/csv; charset=utf-8`, an attachment named `skypane-health-YYYY-MM-DD.csv` or `skypane-feedback-YYYY-MM-DD.csv`, sent with `Cache-Control: no-store`, the hardening headers and a Content-Length. They use CRLF line ends, no BOM and English column names. The feedback columns are `id, sent_at, frame_id, frame_name, sender_first_name, sender_last_name, sender_email, state, message, battery_percent, last_checkin_at, firmware_version, recent_problems`. The frame state is parsed with `retours_page.parse_state` (closed key list), and `recent_problems` reads `crashes=N;failed_wakes=M;update_failed=0|1`. Audit actions are `device.health_export` and `device.feedback_export`, in the frames category.
- **Menus**: the Fleet list header has a ⋮ "More actions" menu next to "Prepare a frame", and the Feedback list header has one in its page header. Each menu has one `icon-download` item: "Download health (CSV)" / "Télécharger la santé (CSV)" and "Download feedback (CSV)" / "Télécharger les retours (CSV)". The Activity page labels are "Health downloaded (CSV)" / "Santé téléchargée (CSV)" and "Feedback downloaded (CSV)" / "Retours téléchargés (CSV)".

## Task Commits
1. **Task 1: health rows per frame per day** - `b908cac` (feat)
2. **Task 2: CSV routes, audit, menus** - `db49dd6` (feat)

## Deviations from Plan

**1. [Rule 3 - Blocking] Feedback route path**
- The planned `/console/feedback/export.csv` is also matched by the message-page route `PrefixSuffix("/console/feedback/", "")`. `test_route_table.py::test_every_baseline_route_is_in_the_table` requires exactly one match per path, so the download moved to `/console/export/feedback.csv`. Like the health download, it sits under an `export/` segment.

**2. [Orchestrator request] Sender name columns**
- The feedback CSV adds `sender_first_name` and `sender_last_name` before `sender_email`. The UI-SPEC list has 11 columns; this one has 13.

**3. [Rule 2] Touch hit area of the Feedback header menu**
- The desktop touch sweep (`test_browser_console_sweep.py`) found that the ⋮ toggle's 44px band was under the page. Under a coarse pointer, a page header holding an `export-menu` is raised (`position: relative; z-index: 1`), and only its controls take a tap. The Fleet list head was already an isolated stack.

**4. Additions not named in the plan**
- `entity_list.row_menu_html` takes an optional icon per item (4-tuple) and an `extra_class`. Existing 3-tuple callers are unchanged.
- `.fleet-list__actions` (style-admin.css) holds Prepare and the ⋮ menu. `.export-menu` items get an icon gap (style-c-lists.css).
- `companion/health_csv.py` added to the mypy module list.
- `companion/browser/test_browser_console_csv_menus.py` checks both menus at 390 and 1280px. The item is on top when opened, and clicking it downloads a file with the right name.
- Render baseline: the snapshot gains the two unauthenticated GETs. With asset hashes normalised, the only page changes are the eight `/fleet` variants (the new menu markup).

## Known pre-existing failure
- `companion/test_status_pages_03.py::test_dashboard_grid_stretches_same_row_tiles` also fails on the commit before this plan's CSS changes (two `align-items: start` declarations in the served stylesheet). It is not caused by this plan and was left as is.

## TDD Gate Compliance
Each task was committed as one feat commit with its tests, so there is no separate failing-test commit.

## Verification
- `companion/test_health_csv.py` (13) and `companion/test_console_csv_export.py` (28): pass.
- `test_access_matrix.py`, `test_console_retours.py`, `test_console_fleet_attention.py`, `test_render_baseline.py`, `test_structure_guards.py`, `test_sign_in_surfaces.py`, `test_route_table.py`, `test_i18n.py`, `test_console_audit_page.py`, `test_suite_guards.py`, `test_page_styles.py`, `test_console_stylesheet.py`, `test_console_reference.py`, `test_page_policy_headers.py`, `test_csrf.py`, `test_post_origin.py`, `test_console_export.py`: pass (4293 together on the final run).
- Whole non-browser companion suite (before the route rename and CSS fix): 11328 passed. The two failures were the route overlap (fixed) and the pre-existing failure above.
- Browser (`SKYPANE_REQUIRE_BROWSER=1`), targeted: the Console sweep, phone sweep, console phone, console, console fleet, fleet view, fleet page, frame menu, retours, feedback2, page opening, overhaul sweep, fleet dialogs, page-title phone, product names and the new csv menus test all pass.
- ruff, mypy (106 files), function size (none over 80) and comment history: clean.

## Notes for later plans
- Plan 08 (design-system skill, docs) should record the header ⋮ download menu (`export-menu`, `.fleet-list__actions`, the raised page header under a coarse pointer) and the two CSV contracts. It should also note in COMPLIANCE/ARCHITECTURE that the feedback CSV carries sender names and e-mail.

## Self-Check: PASSED
