---
phase: 81-server-level-metrics-store
status: passed
verified: 2026-12-11
---

# Phase 81 verification

| Requirement | Evidence |
|-------------|----------|
| MET-01 | `server/metrics_store.py` and its write call in `server/poll_cycle.py`; `server/test_metrics_store.py` (additive writes, overlapping writers, every fault isolated). In production the store held rows after the first deploy. |
| MET-02 | `companion/test_system_server_store.py` (two frames, a frame that never checked in, an unreadable frame database, an unreadable store, an empty store, English and French); the owner confirmed the System view in production after both deploys. |
| MET-03 | `deploy/tests/test_backup.py` (snapshot and drift list), `ARCHITECTURE.md` and `deploy/README.md` name the store; the carry-over ran once in production (4 frames). |
| MET-04 | Render baseline and System tests carry the new wording in both languages. |

Checks run on every PR: ruff, mypy, function-size and comment-history guards, the 96% coverage floor. Known local-only failures (macOS reference renders, GNU tools, case-insensitive paths) are the same on `main`.

Production: last deploy `9100774` (2026-12-10); the owner confirmed the System view displays correctly.
