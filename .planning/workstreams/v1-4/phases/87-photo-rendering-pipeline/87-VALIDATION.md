---
phase: 87
slug: photo-rendering-pipeline
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-12-19
---

# Phase 87 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.x + pytest-xdist + pytest-socket + pytest-cov |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `python3 -m pytest server/photo -q -x` |
| **Full suite command** | `./scripts/run-all-tests.sh` |
| **Estimated runtime** | ~10 seconds (quick), several minutes (full) |

---

## Sampling Rate

- **After every task commit:** Run `python3 -m pytest server/photo -q -x`
- **After every plan wave:** plane goldens (`server/test_golden_render.py`, `server/test_golden_giant_render.py`), `stub-server/test_measured_fields_freeze.py`, `server/test_import_boundaries.py`, guards (`check_comment_history`, `check_function_size`, `check_spdx_headers`, `check_image_files`), mypy
- **Before `/gsd:verify-work`:** Full suite must be green, plus the owner's on-glass approval
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

Filled by the planner per task; requirement-level map:

| Requirement | Behavior | Test Type | Automated Command | File Exists | Status |
|-------------|----------|-----------|-------------------|-------------|--------|
| PHOTO-03 | EXIF orientations 1-8 come out upright | unit | `pytest server/photo/test_ingest.py -x` | ❌ W0 | ⬜ pending |
| PHOTO-03 | Stored JPEG has no GPS/ICC/XMP/comment/MPF bytes, single frame, long side <= 1600 | unit | same | ❌ W0 | ⬜ pending |
| PHOTO-03 | Format allow-list, pixel cap before decode, refusal reason codes | unit | same | ❌ W0 | ⬜ pending |
| PHOTO-03 | Ingest writes no file anywhere | unit | same | ❌ W0 | ⬜ pending |
| FIT-01 | Every profile x orientation x aspect fills the window, exact byte size, marker in right corner | unit | `pytest server/photo/test_geometry.py server/photo/test_render.py -x` | ❌ W0 | ⬜ pending |
| FIT-03 | Golden hashes per profile x orientation with frozen parameters | golden | `pytest server/photo/test_render_golden.py -x` | ❌ (after owner approval) | ⬜ pending |
| FIT-04 | `server.photo` loads no `server.plane*` and vice versa | unit | `pytest server/photo/test_isolation.py -x` | ❌ W0 | ⬜ pending |
| FIT-04 | Plane goldens and freeze test unchanged | existing | `pytest server/test_golden_render.py server/test_golden_giant_render.py stub-server/test_measured_fields_freeze.py` | ✅ | ⬜ pending |
| FIT-04 | CI guard refuses new image files outside baseline | unit + CI | `pytest test-support/test_check_image_files.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `server/photo/__init__.py` and the test modules above
- [ ] Synthetic-image helper (test card, skin gradient, EXIF/ICC/XMP/comment builders)
- [ ] `pyproject.toml` mypy `files` += `server/photo/*.py`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Measured six-ink palette | FIT-03 | Needs a photo of the real glass | Frame shows six patches; owner photographs them in daylight; values extracted by the trial CLI |
| Natural look and skin tones approved on both frames | FIT-03 | Human judgement on real e-ink | Owner's own photos rendered as variant sheets, shown on the 13.3" wall frame and the 7.3" frame; owner picks; parameters then frozen |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
