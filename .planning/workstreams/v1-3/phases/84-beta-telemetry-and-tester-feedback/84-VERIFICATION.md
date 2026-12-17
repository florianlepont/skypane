---
phase: 84-beta-telemetry-and-tester-feedback
verified: 2026-12-17T17:24:02Z
status: passed
score: 5/5 roadmap success criteria verified (as amended by 84-CONTEXT.md D-01/D-02/D-08/D-12/D-14); 8/8 plans' must-haves verified
overrides_applied: 0
---

# Phase 84: Beta Telemetry and Tester Feedback — Verification Report

**Phase goal:** once beta frames are in testers' homes, the owner reads in one place how each frame is doing and what each tester says, sent from the personal app in a few taps, in English and French, inside the privacy record.
**Amended by locked decisions (84-CONTEXT.md):** free text only, no rating, no photo (D-01, D-02); enriched Console Diagnostic section rather than a new Health view (D-08); "Retours / Feedback" Console sidebar entry (D-12); CSV export (D-14).
**Verified:** 2026-12-17, branch `claude/project-thread-tqtfz5` (origin/main + the 3 commits of plan 84-08)
**Mode:** initial (no previous VERIFICATION.md)

## Goal Achievement

### Roadmap success criteria (as amended)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Per-frame health over a chosen period (24 h / 7 d / since delivery) from stored telemetry, plus a fleet view ranked by what needs attention | ✓ VERIFIED | `companion/frame_health.py` (`PERIODS`, `period_bounds`, `summarize`, 503 lines) counts check-ins received vs expected slots, crashes, failed wakes, Wi-Fi failures, update results, redraws from `device_health` / `device_events` / `wake_epochs`; `companion/pages/diag_card.py` adds the period select and count rows, wired from `companion/console/fleet_view.py`; `companion/frame_attention.py` holds the D-11 thresholds as constants and feeds the "À surveiller / Needs attention" group in `companion/pages/fleet_frames_list.py` via `companion/console/pairing.py`. Battery stays on its own page (D-08). Update events are newly recorded: `stub-server/byos_server.py` → `history_diag.store_update_event`. |
| 2 | Every telemetry field is read somewhere useful, or its absence is a recorded choice | ✓ VERIFIED | `frame_health.FIELD_USE` maps every stored column to a view/export/snapshot use or a reason; `companion/test_frame_health_fields.py` fails on an unmapped column; `COMPLIANCE.md` §"Telemetry fields left out by choice" (line 734). |
| 3 | Tester sends feedback in a few taps (free text only, per D-01/D-02), EN+FR, frame state attached by the server; owner sees it in the Console as a list filterable per frame, marks it read or done | ✓ VERIFIED | Pill + one-field sheet + 7-day dismissible invitation: `companion/pages/home_feedback.py`, `companion/tester_feedback.py` (`INVITE_AFTER = 7 days`, owner/co-manager only, CSRF POSTs with access-matrix rows in `test-support/matrix_rows_feedback.py`); allow-listed snapshot `companion/feedback_snapshot.py` (`KEYS`: battery %, last check-in, release-parsed firmware, crashes/failed wakes 24 h, update_failed — no SSID/BSSID/IP/MAC/location); store `server/feedback.py` (1–1000 chars, 5/day rate limit). Console: `companion/console/retours.py` + `companion/pages/retours_page.py`, sidebar entry with unread count (`companion/console/routes.py` nav entry, `ui/nav.py`), Unread → Read on GET open → Done / Mark unread / Reopen, frame filter; admin-only routes (`test-support/matrix_rows_retours.py`). Per D-12 the list (filterable by frame) replaces a per-frame panel. French strings in `companion/i18n_fr/home_feedback.py`, `retours.py`. |
| 4 | Owner exports telemetry summary and feedback (CSV) from the Console, without SSH | ✓ VERIFIED | `companion/console/csv_export.py` + `companion/health_csv.py`: `skypane-health-YYYY-MM-DD.csv` (per frame per Paris day, from `frame_health.summarize`) and `/console/export/feedback.csv`; audit row written before the first byte, 503 when audit fails, formula-injection prefixing, query strings refused, admin-only (`test-support/matrix_rows_csv_export.py`). Route moved from the planned `/console/feedback/export.csv` to `/console/export/feedback.csv` to avoid a prefix-route clash (84-07 SUMMARY) — same intent. |
| 5 | Privacy: feedback and new views described on `/frame-data` and in `COMPLIANCE.md` (what, how long, who sees it), EN+FR; nothing new identifies a home | ✓ VERIFIED (legal reading open — owner item) | `companion/pages/frame_data_page.py` `FEEDBACK_ITEMS` group tied to `feedback_snapshot.KEYS` and `feedback.FEEDBACK_RETENTION_DAYS` (12 months), FR in `companion/i18n_fr/frame_data.py`; `COMPLIANCE.md` §"Tester feedback" (line 702), retention table rows (666–667), new Console views (685), checklist item for the owner's CNIL/GDPR reading recorded as **open** (line 837) and in the status table (865). Snapshot allow-list excludes network/location by construction. |

### Plan must-haves (84-01 … 84-08)

| Plan | Key truths | Status |
|------|-----------|--------|
| 84-01 | fleet.db schema 8 (`_migrate_v8`, `feedback`, `feedback_prompts`), idempotent, schema 9 refused; 1–1000 char + 6th-in-24h refusal in the write txn; account deletion removes feedback/prompts (`fleet_db.delete_user_guarded` lines 641–642); nightly prune 365 d with `feedback pruned=N` and `--dry-run` (`server/history_maintenance.py` `_prune_feedback`); deploy/README rollback note | ✓ |
| 84-02 | X-Ota-Result → one update event per version per day; markup-free `summarize`; None = not reported; since-delivery capped at 90 d with flag; FIELD_USE test | ✓ |
| 84-03 | Attention group on top, one reason line + `· +N`, fixed thresholds, pending/retired/unreadable never flagged | ✓ |
| 84-04 | Period select (default 7 d), six count rows, colour on non-zero, Not reported / No contact yet, since-delivery caption | ✓ |
| 84-05 | Pill (Avis), sheet, invitation day 7, admin non-member gets 404, server snapshot, errors keep typed text, CSRF + matrix rows | ✓ |
| 84-06 | Sidebar entry + unread count (More sheet on phone), list grouped by day, 50/page, frame filter, Read on GET, Done/Unread/Reopen POSTs, escaped message, admin-only | ✓ |
| 84-07 | Two CSV downloads, audit-before-body, 503 on audit failure, HEAD not audited, apostrophe prefixing, admin-only | ✓ |
| 84-08 | /frame-data group, COMPLIANCE.md, ARCHITECTURE.md state map, design-system skill and components page | ✓ |

### Key links

| From | To | Status |
|------|----|--------|
| `byos_server._record_device_health` | `history_diag.store_update_event` | ✓ WIRED (byos_server.py:528) |
| `fleet_view.frame_html` | `frame_health.summarize` / `parse_period` | ✓ WIRED |
| `pairing._device_rows` | `frame_attention.reasons_for` | ✓ WIRED |
| `tester_feedback` send | `server/feedback.add` (one transaction, RateLimited → 429) | ✓ WIRED |
| `home_page.render` | `home_feedback` pill/invitation/dialog (via `routes.py` `home_feedback_state`) | ✓ WIRED |
| `app._console_page` | nav unread count via `retours.unread_count` | ✓ WIRED |
| `csv_export` | `fleet_db.audit_append` before headers | ✓ WIRED |
| `health_csv` | `frame_health.summarize` | ✓ WIRED |
| `history_maintenance.run` | `feedback` prune | ✓ WIRED |
| `frame_data_page` | `feedback.FEEDBACK_RETENTION_DAYS` | ✓ WIRED |

### Data flow (Level 4)

Diagnostic counts, attention reasons, Retours list/detail and the CSVs all read real SQLite queries (history.db `device_health`, `device_events`, `wake_epochs`; fleet.db `feedback`). No static/empty fallbacks feed rendered output; "Not reported" is an explicit None path, not a stub.

## Requirements Coverage

All six IDs appear in PLAN frontmatter and in REQUIREMENTS.md (mapped to Phase 84). No orphans.

| ID | Plans | Status | Note |
|----|-------|--------|------|
| TEL-01 | 02, 03, 04 | ✓ SATISFIED | |
| TEL-02 | 02, 04, 07, 08 | ✓ SATISFIED | |
| TEL-03 | 07 | ✓ SATISFIED | CSV (JSON not needed: "CSV or JSON") |
| FBK-01 | 01, 05 | ✓ SATISFIED (as amended) | Requirement text still says "rating, … optional photo"; D-01/D-02 removed both. REQUIREMENTS.md wording not yet amended — bookkeeping only. |
| FBK-02 | 01, 06 | ✓ SATISFIED | Per-frame view is the frame filter on the list (D-12) |
| FBK-03 | 01, 08 | ✓ SATISFIED for code/docs; ? owner item | The legal reading is recorded as an open checklist item, as the roadmap's "records the outcome" requires; closing it is the owner's. |

REQUIREMENTS.md still shows these six as `[ ]` / Pending — to be ticked by the phase-completion step.

## Behavioural Spot-Checks (run by the verifier)

| Check | Result |
|-------|--------|
| `pytest -n auto` on 19 phase/guard files (schema 8, feedback store, account deletion, maintenance, diag counts, update events, frame health + fields, attention, fleet attention, diag period, feedback send + snapshot, Retours, CSV export, health CSV, /frame-data, access matrix, suite guards) | 4197 passed |
| Browser: `test_browser_feedback_home.py`, `test_browser_console_retours.py`, `test_browser_console_diag_period.py` (Playwright) | 29 passed |
| `scripts/check_function_size.py check --max 80` over all CI roots | none over 80 |
| `scripts/check_comment_history.py check` | rc 0 |
| `ruff check .` / `mypy` | clean / no issues in 106 files |
| TBD/FIXME/XXX markers in the phase's new modules | none |

Probes: none declared (Step 7c not applicable).

## Anti-Patterns

None blocking. Deviations recorded in SUMMARYs (feedback CSV path, Mark-unread redirect, `<noscript>` Apply button, "people who run SkyPane" wording on /frame-data) each keep the decision's intent and are covered by tests.

## Human Verification Required

### 1. Owner's look on the iPhone after deploy
**Test:** After deploy, on the owner's iPhone (light and dark), open a frame's Home: Avis pill, sheet, thank-you, and (on a frame ≥ 7 days old) the invitation; in the Console: Fleet "À surveiller" group, Diagnostic period select and counts, Retours list/detail, sidebar/More unread count, ⋮ download items.
**Expected:** Matches the approved 84-UI-SPEC mockups.
**Why human:** Visual fidelity to approved mockups on a real device.

### 2. Production deploy and schema 8 migration
**Test:** Run the reviewer-gated deploy; confirm fleet.db migrates to schema 8, the pre-migration backup exists, and the nightly maintenance prints `feedback pruned=0`.
**Expected:** Probe passes, no rollback.
**Why human:** Outward-facing, owner-gated action.

### 3. CNIL/GDPR legal reading (owner item, open — not a code gap)
**Test:** Owner reads (ideally with a lawyer) the telemetry views and tester feedback about other households, then ticks the `COMPLIANCE.md` "Before the first frame leaves home" item (line 837).
**Expected:** Outcome recorded before the first beta frame leaves home (~2026-12-25).
**Why human:** Legal judgement belongs to the owner.

## Gaps Summary

No code gaps. All five amended success criteria and all eight plans' must-haves are verified in the codebase and by tests run here. Status is `human_needed` for the three items above. Bookkeeping: REQUIREMENTS.md FBK-01 wording (rating, photo) and the six Pending boxes should be updated when the phase is closed.

---
_Verified: 2026-12-17T17:24:02Z_
_Verifier: Claude (gsd-verifier)_

## Owner verification (2026-12-17, closure)

- Review follow-ups (84-REVIEW WR-01, WR-02) fixed in PR 1153: a frame silent for over a day reads "No contact for N days" / "Aucun contact depuis N jours", and an offline frame keeps a red attention dot.
- The Feedback (Retours) Console pages were reworked after the owner's first look into the Fleet two-column layout (quick task 261217-pg1, PR 1159, mockups approved).
- Deployed to production: main ef62e1e (deploy run 50154052322, success). On the VPS, fleet.db reports schema 8 and holds the owner's test message.
- The owner checked the live product (Home pill and sheet, Fleet "Needs attention", Diagnostic period, Feedback list and detail, CSV downloads, /frame-data) and wrote "tout est validé".
- The owner recorded his CNIL/GDPR reading in COMPLIANCE.md on 2026-12-17: testers give written agreement before hand-over; no lawyer; journald retention and the Auth0 region left as they are. The day-7 invitation could not be exercised live (it appears 7 days after a frame's first check-in) and stays covered by its tests.
- The first nightly prune with the feedback table runs at 04:04 UTC on 2026-12-18.

