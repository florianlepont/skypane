---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 06
subsystem: companion
tags: [privacy, disclosure, compliance, frame-data, i18n, access-matrix, browser-tests]
requires:
  - phase: 72-01
    provides: DIAG_COLUMNS, DIAG_RETENTION_DAYS, history.db step 3
  - phase: 72-03
    provides: the 90-day diagnostics prune the page states
  - phase: 72-05
    provides: the plain-language note and the leakage test the new page must pass
  - phase: 72-08
    provides: the Caddy filter that removes the two telemetry headers from the device access log
provides:
  - companion/frame_data.py (route module, signed-in GET /frame-data)
  - companion/pages/frame_data_page.py (REPORTED_ITEMS table and the page markup)
  - companion/i18n_fr/frame_data.py and two French ids in companion/i18n_fr/account.py
  - an About row on Account linking to the page
  - test-support/matrix_rows_frame_data.py (access-matrix row), test-support/backup_constants.py
  - COMPLIANCE.md section "Frame telemetry and privacy" (a draft, not legal advice) plus status-table row
affects: [72-07, phase-74, phase-77]
status: complete
actuals:
  tokens: 18900    # chars/4 over the realized diff (75516 chars, git diff b498451d..9c4f3a4a, .planning excluded), the generated render baseline excluded
  tasks: 3
  commits: 4  # the plan's own work; the icon follow-up (03dcf46e) is one more commit
plan_head_before: b498451df9c9b05a237ff391c5a0d7e0b7f69a10
plan_head_after: 9c4f3a4a69a1a1c576eae66f77ba3b57589c4d4b
tech-stack:
  added: []
  patterns:
    - a static signed-in page built from grouped rows, its item table carrying the stored columns each item covers so a parity test fails on an undisclosed column
    - retention figures taken from the code constants and compared in tests; the backup count compared with the backup script's constant through a test-support loader
    - label short, purpose and retention in the row detail (a row label clips after two lines, the detail wraps)
key-files:
  created:
    - companion/frame_data.py
    - companion/pages/frame_data_page.py
    - companion/i18n_fr/frame_data.py
    - companion/test_frame_data_page.py
    - companion/browser/test_browser_frame_data_page.py
    - test-support/matrix_rows_frame_data.py
    - test-support/backup_constants.py
  modified:
    - companion/routes.py
    - companion/pages/account_page.py
    - companion/i18n_fr/account.py
    - companion/test_account_page.py
    - companion/test_access_matrix.py
    - companion/test_route_table.py
    - companion/test_sign_in_surfaces.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - COMPLIANCE.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
key-decisions:
  - "The page states retention per item from what the code really does, not 'like the battery level': signal strength, restart reason and wake number/outcome are deleted with the raw rows at 90 days (the hourly summary does not carry them); battery, software version and step timings survive in the hourly summary with no end date"
  - "The page is honest about copies: the nightly backups (14 on the server, a pulled copy on a private computer), history archives with no end date, the web server log (still holds the connecting address and the other headers, not the two health headers) and the device server's own log line per wake"
  - "Who sees it: the household sees the battery level and one short sentence; no administrator word in either language; the person who runs SkyPane sees everything"
requirements-completed: [DIAG-04]
---

# Phase 72 Plan 06: Frame data page and privacy draft Summary

A signed-in person (owner, co-manager, any invited user, with or without a frame) opens `/frame-data` in English or French from Account's About group and reads every item a frame reports, why, how long it is kept and who sees it, what is never sent, and which copies and logs also hold the values; `COMPLIANCE.md` carries the matching section, marked as a draft and not legal advice, with the reviewer's questions left open and a pre-departure checklist.

## What was built

- **Task 1, ba35222d.** `companion/pages/frame_data_page.py`: `Item` NamedTuple and `REPORTED_ITEMS` (nine wake items, six health items; each names the stored `device_health` columns, event kinds and counters it covers), five groups (Sent at every wake, Health report, Never sent, Who can see it, Copies and logs) and a footer panel with the not-legal-advice sentence; retention figures built from `history_db.RAW_RETENTION_DAYS` and `history_diag.DIAG_RETENTION_DAYS`, the backup count from `BACKUP_COPIES_KEPT = 14`. `companion/frame_data.py`: the route module (`SIGNED_IN`, reads no state), registered in `companion/routes.py`. `companion/i18n_fr/frame_data.py`: the French text. `test-support/matrix_rows_frame_data.py` and the two row-module lists of `companion/test_access_matrix.py`. `companion/test_frame_data_page.py`: access (anonymous sent to sign-in, four roles get 200, POST refused like an unknown route), both languages (every group and item, no English in the French page, title and one `h1` agree), parity (every `DEVICE_HEALTH_COLUMNS` and `DIAG_COLUMNS` entry, both event kinds and the refused counter disclosed; no item declares a column that is not stored), figures (90, 90 and the backup constant, followed through a monkeypatch), never-sent names in both languages, no administrator word and no `diag_` for a plain user, no frame id, e-mail, token or hardware address in the page content for owner, co-manager and administrator, identical content for every role.
- **Task 2, 5e241af0.** An About row "What your frame reports" after Credits on Account (`href="/frame-data"` as a literal, French for both ids), `companion/test_account_page.py` updated (About links, both languages, the row opens a 200 page). `companion/browser/test_browser_frame_data_page.py` (16 tests): a plain signed-in user at 320, 390 and 1440 px, English and French, both explicit themes: five groups visible with the exact headings, one `h1`, no horizontal overflow, no row text outside the viewport and none clipped (a probe checked against an injected over-long label so it is not vacuous), a 44 px "Back to Account" link. Design record: a "What your frame reports" entry in `references/page-patterns.md`, the Account entry's About group, and the "As of" line of `SKILL.md`.
- **Task 3, 631728a9.** `COMPLIANCE.md`: section "Frame telemetry and privacy (what a frame reports, who sees it)" between Anthropic API and the status table, opening with a boxed notice (draft written by Claude, not legal advice, reviewed by the owner before the first frame leaves home, a hand-over gate), then what a frame sends (header table with storage, retention and who sees it, grounded in `server/wake_stats.py`, `server/diag_report.py`, `stub-server/byos_server.py`, `server/history_db.py`), what is never sent and why, identifiers present, retention table, who sees what, copies and logs, where it is hosted, ten reviewer questions written as questions, and a "Before the first frame leaves home" checklist. A status-table row and one intro sentence. Tests: heading present, "not legal advice", "draft" and the gate phrase, status-table row, `X-Diag`, `X-Wake-Stats` and `/frame-data` named, figures (90 days, 14, the 256-byte cap), at least eight questions and the checklist, no hardware or IP address and no host name in the section.
- **Follow-up, 9c4f3a4a.** `GET /frame-data` added to the unauthenticated sample list of `test-support/companion_render_snapshot.py`, the baseline regenerated (the diff is that one entry), and the route-table and Account sign-in-surface tests updated (see deviations).

## Follow-up: icons (owner feedback), 03dcf46e

The owner asked for a friendlier page. Decorative icons were added from the existing set only (`companion.ui.base.ICON_IDS`; no new art, no wording and no `COMPLIANCE.md` change).

- `companion/ui/groups.py`: `section_label(icon=)` and `group(label_icon=)` draw a 16px hidden glyph before a group label (`.section-label--icon` in `companion/static/style.css`); other callers are unchanged.
- One glyph per block: Sent at every wake `icon-upload`, Health report `icon-nav-health`, Never sent `icon-shield`, Who can see it `icon-eye`, Copies and logs `icon-server`.
- One standard 32px chip per row (`Item.icon`, and an icon in the never-sent, who-sees and copies rows): battery `icon-battery`, Wi-Fi signal and Wi-Fi reason `icon-radio`, software `icon-nav-update`, update result `icon-check`, start reason `icon-power`, step timings `icon-bolt`, wake result `icon-nav-history`, frame kind `icon-device`, time `icon-calendar`, restart `icon-refresh`, memory `icon-server`, failed wakes `icon-warning`, screen `icon-picture`, refused `icon-close`, and so on (listed in `references/page-patterns.md`). Where the set has no glyph (clock, memory, Wi-Fi) the closest existing one is reused.
- The chip takes about 40px of the row, and at 320 px in French the label "Vous et les personnes avec qui vous partagez le cadre" then clipped after two lines. The page's groups carry `frame-data-group` (`GROUP_CLASS`), which lets a row label wrap in full. No wording changed.
- Tests: every item and never-sent icon is in `ICON_IDS`; every row has a hidden chip and every group heading a hidden glyph, every SVG is `aria-hidden` with no name or role, and removing the icons leaves the visible text identical (both languages); a unit test for the group label icon; the browser test checks chip size, position, no overlap with the text, glyph inside the chip and heading glyph and no heading clip at 320, 390 and 1440 px, English and French, both themes (the clip probe self-test now injects a nowrap label because labels no longer clamp). Design record: `page-patterns.md` (icon list and the wrap rule), `components.md` (the group label), and the "As of" line.
- Render baseline regenerated the verified way (`PYTHONPATH=.:test-support companion_render_snapshot.py --write`): 76 entries differ and every difference is the one `style.css?v=` token (checked line by line); the new markup is not part of the baseline.
- Gates after the follow-up: ruff, mypy (74 files), function size (4141, none over 80), comment history, SPDX all clean; `pytest companion test-support --ignore=companion/browser`: 5 failed (the same five), 8240 passed; frame-data, design-system-drift, account, fleet, components, credits and diagnostics browser tests: 889 passed, 4 failed (`test_browser_foundations.py` `/account` title scale, a base failure). In one earlier run, six `test_browser_frame_rename_dialog.py` cases failed together with `test_browser_page_opening.py`; both files pass alone and the same pair flakes on a copy of the commit before this change (load flakes).
- Screenshots (not committed): `frame_data_icons_en_phone_light.png`, `frame_data_icons_fr_phone_dark.png`, `frame_data_icons_en_desktop_light.png` in the scratchpad.

## Facts checked against the code (and what they changed)

- Field list: the page covers `DEVICE_HEALTH_COLUMNS` (18) and `DIAG_COLUMNS` (9), the `crash` and `failed_wake` events and `diag_dropped`; the parity test proves it.
- Retention: `RAW_RETENTION_DAYS` 90, `DIAG_RETENTION_DAYS` 90, `DEFAULT_KEEP` 14. Reading `history_maintenance.py` and `history_db.HOURLY_WAKE_COLUMNS` showed the hourly summary keeps battery statistics, `fw_version` and the step-duration aggregates only; the plan's "kept like the battery level" would have been false for signal strength, restart reason, wake number and outcome, so the page says "then deleted" for those.
- Who sees what: the Update page is administrator-only and no household page shows signal strength or version; Home shows the battery percentage; the plain note is the one from 72-05.
- Access log: `deploy/Caddyfile` (from 72-08) filters `X-Diag` and `X-Wake-Stats` out of the device log; the other headers and the connecting address are still logged; Caddy redacts `Authorization`.
- Server's own log: `log_telemetry()` prints battery voltage, version, restart reason, signal strength and update result per wake and per log post; both health headers are proven absent by tests. A frame-kind mismatch writes the hardware identifier once. The page and the section say so.
- Archives: `history-archive/` copies have no end date (`ARCHITECTURE.md`, `server/history_archive.py`); disclosed as they are (D-06).
- Backups: 14 newest on the server; the Mac pull keeps the 30 newest plus one per month for twelve months (`deploy/backup/mac/skypane-backup-pull.sh`). The page says "a limited time" only (that shell constant is not machine-checked); `COMPLIANCE.md` states the figures with the script named.
- No SSID, BSSID, password, address on the home network, location or free text: closed grammars and bounds in `server/diag_report.py` and `server/wake_stats.py`, whole-header drop, 256-byte cap; the page and the section say so. No host name, hardware address or the owner's identity appears in any new text (a test checks the section).

## Verification (real outputs)

- Plan verify sets: `pytest companion/test_frame_data_page.py companion/test_access_matrix.py companion/test_i18n.py companion/test_suite_guards.py companion/test_structure_guards.py`: passed; `pytest companion/test_account_page.py companion/test_frame_data_page.py companion/test_render_baseline.py companion/test_i18n.py companion/test_access_matrix.py`: passed; `pytest companion/test_frame_data_page.py companion/test_compliance_credits.py`: passed; `pytest companion/browser/test_browser_frame_data_page.py companion/browser/test_browser_design_system_drift.py`: 31 passed locally (Playwright Chromium headless shell; later 16 with the probe test).
- `pytest companion test-support --ignore=companion/browser -n auto`: first run 9 failed, 8230 passed. Four were caused by this plan and fixed in 9c4f3a4a (`test_route_table.py` three cases, `test_sign_in_surfaces.py` one); the other five are the same five earlier plans recorded as failing identically on the base commit (`companion/test_app_server_fixture.py` 2, `companion/test_theme_preview_profile.py` 3). Re-run after the fix: 5 failed (exactly those five), 8234 passed.
- `ruff check .`: All checks passed. `mypy` (project module list): Success, no issues in 74 source files. `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware`: 4141 functions scanned, none over 80. `scripts/check_comment_history.py check`: exit 0. `scripts/check_spdx_headers.py check`: exit 0.
- `git diff b498451d..HEAD -- stub-server deploy .github`: empty (the device server, the deploy scripts and the workflows are untouched).
- Mutations done by hand and reverted: adding a tenth field to `FIELDS` in `server/diag_report.py` fails `test_every_stored_column_is_disclosed`; changing the page's raw retention to 91 fails the figures test and the constants test; a clipped label injected in the browser makes the probe report it.
- Render baseline: regenerated with `companion_render_snapshot.py --write`; the diff is one entry (`GET /frame-data`, 303 to `/login?next=%2Fframe-data`). The Account page markup is not part of the baseline.
- Full `companion/browser` directory (`-n auto`, 13 min): 4700 passed, 38 failed. 26 are `test_browser_foundations.py::test_titles_are_on_the_type_scale_in_the_display_face` (24) and `test_browser_ux_04.py::test_the_artwork_drop_zone_is_operable_from_the_keyboard_alone` (2); the same 26 fail on an extracted copy of the base commit `b498451d` (run: 26 failed). The other 12 (Home state card, leave dialog, navigation assist, page opening, place boot/compact sheet/map/search, sheet keyboard, style tab previews x2, ux_03) pass when re-run alone (12 passed): load flakes, the same family 72-05 recorded. `test_browser_design_system_drift.py` and the new file passed.
- Not run here: `server`, `stub-server`, `deploy`, `hardware` and `scripts` suites (no file of them is touched by this plan), and `./scripts/run-all-tests.sh` with its coverage gate (macOS has about 166 known identical failures; run it on CI or a Linux image).

## Deviations from Plan

**1. [Rule 1 - plan wording would have been false] Retention per item.** The plan's "kept like the battery level" for signal strength, restart reason and wake counters contradicts the code (they are not in the hourly summary). Each item carries its own sentence; the wake counters and the outcome became their own item ("Wake number and result"), the software version and the update result became two items (the update result has no column and lives in the update record), and the item table has an extra `counters` field for the refused-reports count. Commit ba35222d.

**2. [Rule 3 - blocking] Baseline and three test modules outside the plan list.** The baseline's "unauthenticated" map comes from a hand list in `test-support/companion_render_snapshot.py`, and `test_route_table.py` requires an entry for every gated route; the plan's "regenerate the baseline" therefore changed nothing until `/frame-data` was added to that list. `test_route_table.py` and `test_sign_in_surfaces.py` enumerate the signed-in routes and the Account links, so they list the new ones. The plan expected the baseline diff to hold the Account row as well; the Account page is not captured, so the diff is the route only. Commit 9c4f3a4a.

**3. [Rule 3 - blocking] `test-support/backup_constants.py`.** The behaviour-over-source guard (G3) refuses a companion test that builds a path to a `.py` file, so the loader of the backup script's `DEFAULT_KEEP` lives in test-support (not scanned by that guard) and the page test imports it. Commit ba35222d.

**4. [Scope, additions the disclosure needed to stay true]** An extra row in "Never sent" ("Anything else is refused": numbers and short fixed words only), a "Back to Account" chevron link above the title (the Credits pattern), the household's battery level in "Who can see it", and the server's own log and the web server log as separate rows in "Copies and logs".

**5. [Process] Branch-namespace guard not applied.** The orchestrator dispatched this run onto the named branch `phase-72-06-frame-data-page`; the protected-branch and detached-HEAD checks held. No `state.*`, `roadmap` or `requirements` command was run (the orchestrator owns shared workstream state); `requirements-completed: [DIAG-04]` is recorded above.

## Auth gates

None.

## Human-check items

- **Owner, real phone (Task 2 human check):** with `scripts/run-local-verify.sh`, sign in as any user, open Account, tap "What your frame reports", read the page in English then in French. Each item should show its purpose and its retention, nothing cut off, the footer sentence present, and the wording should be what the owner is willing to publish.
- **Owner, the legal reading (Task 3 human check, D-04):** read the new COMPLIANCE.md section and the page in both languages, answer or delegate the ten reviewer questions, decide the access-log and archive points. Only then does the first frame leave home. This is the hand-over gate.
- **French wording review.** Page title "Ce que transmet votre cadre"; the person who runs the service is "la personne qui gère SkyPane"; the retention lines begin "Conservation : ..." (a neutral opening that avoids gender agreement); footer "Cette page décrit ce que fait SkyPane. Ce n’est pas un avis juridique. Des questions ? Demandez à la personne qui gère SkyPane."
- **Screenshots for the owner** (not committed, scratchpad): see the report.

## Open points for the owner (from the plan, none blocks this plan)

1. Access log: the device log filter exists in `deploy/Caddyfile` but takes effect only with the post-gate deploy; until then the host's log still holds the two health headers (said in COMPLIANCE.md and in its checklist). The connecting address and the other headers remain logged.
2. History archives are disclosed as they are (no end date, D-06); the checklist asks the owner to confirm.
3. The hourly battery summary has no end date; the reviewer questions ask whether it needs one.
4. New, found while checking: the device server's own log (journald) has no retention set by this project, and the section lists it as a reviewer question; the hosting datacenter in `deploy/README.md` is "Gravelines or Strasbourg" and is to be confirmed against the account.

## Known Stubs

None. The page is static by design: it reads no state, and its figures come from code constants.

## Threat Flags

None beyond the plan's threat model. T-72-25 (signed-in access in the one route table plus the matrix row and an anonymous-redirect test), T-72-26 (parity and figures tests), T-72-27 (no frame, person or token in the content for any role), T-72-28 (boxed draft notice, "not legal advice" on the page and in the section, hand-over checklist), T-72-29 (fixed messages, three integers formatted with `%d` and escaped) are mitigated as listed; T-72-30 is accepted and stated on the page and in the section.

## Self-Check: PASSED

- FOUND: companion/frame_data.py, companion/pages/frame_data_page.py, companion/i18n_fr/frame_data.py, companion/test_frame_data_page.py, companion/browser/test_browser_frame_data_page.py, test-support/matrix_rows_frame_data.py, test-support/backup_constants.py, COMPLIANCE.md section
- FOUND commits: ba35222d, 5e241af0, 631728a9, 9c4f3a4a (ancestors of HEAD)
