---
phase: 81-server-level-metrics-store
plan: 02
subsystem: poll-metrics
requires: []
provides:
  - one-time carry-over of each frame's older rows, a done marker per hashed frame id, stopping at the store's first write so nothing counts twice
  - `metrics.db` in the nightly WAL-safe backup, the restore steps, `ARCHITECTURE.md` and `deploy/README.md`
key-files:
  - server/metrics_backfill.py
  - deploy/backup/skypane_backup.py
  - ARCHITECTURE.md
  - deploy/README.md
---

# Plan 81-02 summary: the old data and the safety net

Delivered in #913 (merged, deployed).

Owner decision: back-fill rather than start from zero. On the first deploy 4 frames were carried over (851 request rows, 3320 identification rows, 2 directory rows, 83 unresolved prefixes).
