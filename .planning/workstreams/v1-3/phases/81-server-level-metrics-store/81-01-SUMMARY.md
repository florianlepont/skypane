---
phase: 81-server-level-metrics-store
plan: 01
subsystem: poll-metrics
requires: []
provides:
  - `metrics.db` at the state root (SQLite, WAL, mode 0600, `user_version` 1): hourly counters of route-directory requests and identification outcomes, last request and answer per directory, the merged unresolved-prefix registry
  - one isolated write per frame cycle after the frame's own history write; a store fault is logged in one line and never fails a cycle
key-files:
  - server/metrics_store.py
  - server/poll_cycle.py
  - server/test_metrics_store.py
---

# Plan 81-01 summary: the store and its write path

Delivered in #909 (merged, deployed).

Additive upserts make overlapping cycles lose nothing; buckets older than 35 days are pruned at most once a day. `test-support/efficiency_probe.py` ignores the new connection so the one-connection poll guard still holds.
