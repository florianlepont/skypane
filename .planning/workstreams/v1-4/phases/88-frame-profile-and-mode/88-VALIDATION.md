---
phase: 88
slug: frame-profile-and-mode
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| **Quick run command** | `python3 -m pytest -q server/test_frame_profile.py server/polling/test_fleet_cycle.py server/test_fleet_ops_prepare.py companion/test_console_profile.py companion/test_photo_frame_companion.py` |
| **Full suite command** | `./scripts/run-all-tests.sh` + `ruff check .` + `mypy` + `python3 scripts/check_function_size.py` + `python3 scripts/check_comment_history.py check` |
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
| (filled by planner) | | | | | | | | | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `server/test_frame_profile.py` — module contract (PROF-01)
- [ ] `server/test_poll_cycle_photo_keep.py` — D-05 keep cycle
- [ ] `stub-server/test_byos_photo_frame.py` — same image hash served
- [ ] `companion/test_console_profile.py` (+ `_browser.py`) — frame page tiles, route, audit, dialog
- [ ] `companion/test_photo_frame_companion.py` — nav, gate, Home B2, forged mode, plane-unchanged snapshots
- [ ] test-support helper that sets `frame_profile:<mac>` for a seeded frame
- [ ] access-matrix row in `test-support/matrix_rows_lifecycle.py`
- [ ] dev requirements installed (`pip install -r server/requirements-dev.txt`, Playwright browser)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Existing frames on the wall do not redraw after deploy | PROF-04 | needs the real fleet | After deploy, check the Console: no frame's image hash changes on its next wake |
| Owner reviews the shipped Console tiles and Home B2 | PROF-01, PROF-02 | visual approval | Screenshots of the real pages (phone + desktop, light + dark) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
