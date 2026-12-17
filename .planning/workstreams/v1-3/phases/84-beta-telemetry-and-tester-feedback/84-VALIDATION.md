---
phase: 84
slug: beta-telemetry-and-tester-feedback
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-12-17
---

# Phase 84 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 84-RESEARCH.md "Validation Architecture".

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9 + pytest-xdist + pytest-cov, pytest-socket (loopback only), pytest-playwright for `companion/browser/` |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `scripts/run-all-tests.sh -- <touched test files>` |
| **Full suite command** | `scripts/run-all-tests.sh` (coverage floor enforced) |
| **Estimated runtime** | ~30 s quick, several minutes full |

Gates on every wave: `ruff check .`, `mypy`, `python3 scripts/check_function_size.py`, `python3 scripts/check_comment_history.py check`.

---

## Sampling Rate

- **After every task commit:** quick run on the new test file and its neighbours
- **After every plan wave:** gates + `scripts/run-all-tests.sh -- companion server`
- **Before `/gsd:verify-work`:** full suite green, browser group included (`SKYPANE_REQUIRE_BROWSER=1`)
- **Max feedback latency:** 60 seconds for the quick run

---

## Per-Task Verification Map

Filled by the planner per task (`<automated>` in each PLAN.md). Requirement to test file map:

| Requirement | Behaviour | Test Type | Test file |
|-------------|-----------|-----------|-----------|
| TEL-01 | period counts (check-in slots, display-off, quiet hours, crashes, failed wakes, Wi-Fi, updates, redraws, not reported, since-delivery cap) | unit | `companion/test_frame_health.py` |
| TEL-01 | attention reasons, thresholds at each boundary, priority and "· +N" | unit | `companion/test_frame_attention.py` |
| TEL-01 | Fleet "À surveiller" group, reason line (own line on phone), not repeated, search, EN/FR | served HTML | `companion/test_console_fleet_attention.py` |
| TEL-01 | Diagnostic period select on the heading, `?period=` allow-list, coloured row icons | served HTML + browser | `companion/test_diag_card_period.py`, `companion/browser/test_browser_console_diag_period.py` |
| TEL-02 | every stored telemetry column has a recorded use | unit | `companion/test_frame_health_fields.py` |
| TEL-03 | health and feedback CSV: header, rows, formula neutralised, admin-only, audit before body | HTTP | `companion/test_console_csv_export.py` |
| FBK-01 | send: stored, snapshot allow-list, no SSID/IP/location, limits, co-manager allowed, stranger 404, CSRF, EN/FR | HTTP | `companion/test_feedback_send.py` |
| FBK-01 | Home pill "Avis", invitation (day 7, dismiss, priority, spacing), sheet with hero, thank-you once | browser 390 px + desktop, light/dark | `companion/browser/test_browser_feedback_home.py` |
| FBK-02 | Retours list (sender name as title, no preview), detail, states, unread count, filter, empty, escaping | HTTP + browser | `companion/test_console_retours.py`, `companion/browser/test_browser_console_retours.py` |
| FBK-02 | access matrix rows for every new route | matrix | `companion/test_access_matrix.py` + `test-support/matrix_rows_feedback.py` |
| FBK-03 | `/frame-data` new group EN/FR with retention; COMPLIANCE.md row | HTTP | `companion/test_frame_data_page.py` |
| D-15 | deletion with author, 12-month prune, dry run | unit | `server/test_feedback_store.py`, `server/test_account_deletion.py`, `server/test_history_maintenance.py` |
| Schema | fleet.db step 8 applies, idempotent, newer refused | unit | `server/test_fleet_schema8.py` |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `server/feedback.py` + `server/test_feedback_store.py`
- [ ] `companion/frame_health.py` + `companion/test_frame_health.py` + `test-support/health_seed.py`
- [ ] `companion/frame_attention.py` + tests
- [ ] CSV helper + audit-before-body fixtures
- [ ] `test-support/matrix_rows_feedback.py` registered in `test_access_matrix.py`
- [ ] `server/test_fleet_schema8.py`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Owner looks at the Home invitation, sheet and Retours on his iPhone after deploy | FBK-01, FBK-02 | taste and real-device rendering | open a frame's Home, send one message, read it in Console Retours |
| CNIL legal reading of telemetry and feedback | FBK-03 | owner's legal call | recorded as open item in COMPLIANCE.md |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
