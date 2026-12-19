---
phase: 88
slug: frame-profile-and-mode
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-12-19
---

# Phase 88 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Derived from `88-RESEARCH.md` "Validation Architecture"; the planner fills the per-task map.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9 + pytest-xdist + pytest-cov + pytest-socket (loopback only) + pytest-playwright |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `python3 -m pytest -q server/test_frame_profile.py server/polling/test_fleet_cycle.py server/test_fleet_ops_prepare.py companion/test_console_profile.py companion/test_photo_frame_access.py companion/test_photo_frame_home.py` |
| **Full suite command** | `./scripts/run-all-tests.sh` + `ruff check .` + `mypy` + `python3 scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware` + `python3 scripts/check_comment_history.py check` |
| **Estimated runtime** | ~60 s quick, several minutes full |

---

## Sampling Rate

- **After every task commit:** quick run command plus the test file of the module under change
- **After every plan wave:** full suite (`SKYPANE_REQUIRE_BROWSER=1`)
- **Before `/gsd:verify-work`:** full suite must be green
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

See `88-RESEARCH.md` "Phase Requirements → Test Map" (PROF-01, PROF-02, PROF-04, SC4, D-05, D-09, gates). The planner maps each task to one of those rows.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 88-01-1 | 01 | 1 | PROF-01, PROF-04 | T-88-01, T-88-02 | missing/unknown row ⇒ plane; one audit row per change | unit | `python3 -m pytest -q server/test_frame_profile.py server/test_import_boundaries.py` | ✅ | ✅ green |
| 88-01-2 | 01 | 1 | PROF-02, PROF-04 | T-88-03, T-88-05 | display_mode read-only, kept out of redraw inputs | unit + regression | `python3 -m pytest -q server/test_device_config_display_mode.py server/test_redraw_policy.py server/test_golden_render.py` | ✅ | ✅ green |
| 88-01-3 | 01 | 1 | PROF-02, PROF-04 | T-88-04 | Device.frame_profile without MAC; photo_mode fail-safe | unit | `python3 -m pytest -q companion/test_device_scope_frame_profile.py` | ✅ | ✅ green |
| 88-02-1 | 02 | 2 | PROF-01 | T-88-07, T-88-08 | optional profile validated and stored in the commit transaction; Reset refuses one and keeps the stored one | unit | `python3 -m pytest -q server/test_fleet_ops_prepare.py server/test_prepare_contact.py server/test_fleet_claim_and_names.py server/test_frame_calibration.py` | ✅ | ✅ green |
| 88-02-2 | 02 | 2 | PROF-01 | T-88-08b | Activity names the profile, escaped | served HTML | `python3 -m pytest -q companion/test_audit_frame_profile.py companion/test_console_audit_page.py` | ✅ | ✅ green |
| 88-03-1 | 03 | 2 | PROF-01 | T-88-11..15, T-88-15b, T-88-17b | ADMIN_ONLY + CSRF route for live and pending frames; audited; settings kept; Photo refused while calibrating; route table + baseline (unauthenticated only) | integration + matrix | `python3 -m pytest -q companion/test_console_profile.py companion/test_access_matrix.py companion/test_route_table.py companion/test_render_baseline.py` | ✅ | ✅ green |
| 88-03-2 | 03 | 2 | PROF-01 | T-88-17 | calibration refused on photo frames | integration | `python3 -m pytest -q companion/test_console_calibration.py` | ✅ | ✅ green |
| 88-04-1 | 04 | 4 | PROF-01, PROF-04 | T-88-16 | escaped tiles and dialogs on live and pending pages; Plane shown for existing frames | served HTML | `python3 -m pytest -q companion/test_console_profile_page.py companion/test_render_baseline.py` | ✅ | ✅ green |
| 88-04-2 | 04 | 4 | PROF-01 | T-88-18 | stored tile stays checked while the dialog is open and after cancel; cancel posts nothing; no HTML sinks | browser | `SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/browser/test_browser_console_profile.py` | ✅ | ✅ green |
| 88-05-1 | 05 | 2 | PROF-02 | T-88-21, T-88-22 | no panel write, heartbeat kept | unit | `python3 -m pytest -q server/test_poll_cycle_photo_keep.py` | ✅ | ✅ green |
| 88-05-2 | 05 | 2 | PROF-02, PROF-04 | T-88-20 | photo frames held; plane kwargs unchanged; same image hash | unit + integration | `python3 -m pytest -q server/polling/ stub-server/test_byos_photo_frame.py` | ✅ | ✅ green |
| 88-06-1 | 06 | 2 | PROF-02 | T-88-24..27 | plane-only GET ⇒ 303 Home, POST refused; forged display_mode byte-identical | integration | `python3 -m pytest -q companion/test_photo_frame_access.py companion/test_access_matrix.py` | ✅ | ✅ green |
| 88-06-2 | 06 | 2 | PROF-02, PROF-04 | T-88-27 | nav Home only for Photo; others unchanged | served HTML + browser | `SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/test_photo_frame_nav.py companion/browser/test_browser_photo_frame_nav.py` | ✅ | ✅ green |
| 88-06-3 | 06 | 2 | PROF-02 | T-88-28 | wizard plane steps closed for Photo | integration | `python3 -m pytest -q companion/test_photo_frame_wizard.py` | ✅ | ✅ green |
| 88-07-1 | 07 | 3 | PROF-02, PROF-04 | T-88-29..31 | Home B2 inside section[aria-labelledby=home-flight], no hidden links; Plane/Both identical | served HTML | `python3 -m pytest -q companion/test_photo_frame_home.py companion/test_render_baseline.py` | ✅ | ✅ green |
| 88-07-2 | 07 | 3 | PROF-02 | — | contrast 4.5:1, orientation, no scroll; one 45 s refresh keeps the empty card | browser | `SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/browser/test_browser_photo_frame_home.py` | ✅ | ✅ green |
| 88-09-1 | 09 | 3 | PROF-01, PROF-04 | T-88-06, T-88-07, T-88-09 | missing/unknown profile ⇒ 400, nothing written; Reset unchanged; HTTP callers send a profile | integration + served HTML | `python3 -m pytest -q companion/test_prepare_routes.py companion/test_reset_routes.py companion/test_prepare_page.py companion/test_reset_page.py companion/test_console_prepare.py companion/test_prepare_calibration_routes.py companion/test_prepare_status.py companion/test_access_matrix.py` | ✅ | ✅ green |
| 88-09-2 | 09 | 3 | PROF-01 | T-88-10 | Continue gated; textContent only; every Prepare browser flow picks a profile | browser | `SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/browser/test_browser_frame_prep_profile.py companion/browser/test_browser_frame_prep_flow.py companion/browser/test_browser_frame_prep_page.py companion/browser/test_browser_frame_reset.py` | ✅ | ✅ green |
| 88-10-1 | 10 | 4 | PROF-01 | — | every non-Reset prepare_commit caller passes a profile | unit + integration | `python3 -m pytest -q server/test_fleet_ops_prepare.py server/test_prepare_contact.py server/test_fleet_claim_and_names.py companion/test_prepare_label.py companion/test_prepare_page.py companion/test_prepare_status.py companion/test_console_fleet_view.py companion/test_console_audit_page.py` | ✅ | ✅ green |
| 88-10-2 | 10 | 4 | PROF-01 | T-88-06b | prepare_commit refuses a preparation without a profile | unit + browser | `python3 -m pytest -q server/ && SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/browser/test_browser_console_pages.py companion/browser/test_browser_frame_prep_progress.py companion/browser/test_browser_frame_prep_label.py companion/browser/test_browser_frame_reset.py` | ✅ | ✅ green |
| 88-08-1 | 08 | 5 | PROF-01, PROF-04 | T-88-32 | read-only runbook query | docs | `grep -c frame_profile: ARCHITECTURE.md deploy/README.md` | n/a | ✅ green |
| 88-08-2 | 08 | 5 | PROF-01, PROF-02, PROF-04 | all | full gate | full suite + static | `SKYPANE_REQUIRE_BROWSER=1 ./scripts/run-all-tests.sh && ruff check . && python3 -m mypy && python3 scripts/check_function_size.py && python3 scripts/check_comment_history.py check` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Created inside the plan that first needs them (no separate Wave 0 plan; plan 01 Task 1 installs the tools):

- [x] dev requirements installed and Playwright Chromium reachable (plan 01 Task 1)
- [x] `server/test_frame_profile.py`, `server/test_device_config_display_mode.py` (01)
- [x] `companion/test_device_scope_frame_profile.py`, `test-support/frame_profile_support.py` (01)
- [x] `companion/test_audit_frame_profile.py` (02)
- [x] `companion/browser/test_browser_frame_prep_profile.py`, profile step in `test-support/frame_prep_browser_support.press_continue` (09)
- [x] `companion/test_console_profile.py`, access-matrix row in `test-support/matrix_rows_lifecycle.py`, `_SAMPLE_MIDDLE` entry in `companion/test_route_table.py`, `_UNAUTH_POST_REQUESTS` entry in `test-support/companion_render_snapshot.py` (03)
- [x] `companion/test_console_profile_page.py`, `companion/browser/test_browser_console_profile.py` (04)
- [x] `server/test_poll_cycle_photo_keep.py`, `stub-server/test_byos_photo_frame.py` (05)
- [x] `companion/test_photo_frame_access.py`, `companion/test_photo_frame_nav.py`, `companion/browser/test_browser_photo_frame_nav.py`, `companion/test_photo_frame_wizard.py` (06)
- [x] `companion/test_photo_frame_home.py`, `companion/browser/test_browser_photo_frame_home.py` (07)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Existing frames on the wall do not redraw after deploy | PROF-04 | needs the real fleet | After deploy, check the Console: no frame's image hash changes on its next wake |
| Owner reviews the shipped Console tiles and Home B2 | PROF-01, PROF-02 | visual approval | Screenshots of the real pages (phone + desktop, light + dark) |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 120s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-19 — full gate green after plan 08: core 20,258 and browser 6,994 tests (27,252 in all, 0 failures; 8 skips, all root-euid or local-openssl environment skips), combined coverage 96% (floor 96), ruff, mypy (354 files), function-size (6,141 functions, none over 80), comment-history guard.
