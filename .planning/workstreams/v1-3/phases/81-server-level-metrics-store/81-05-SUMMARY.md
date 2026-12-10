---
phase: 81-server-level-metrics-store
plan: 05
subsystem: poll-metrics
requires: [81-01, 81-02, 81-03]
provides:
  - the poll heartbeat (newest cycle, newest detection, source fault) read from `metrics.db`, one row per hashed frame, a source fault counting only while its frame ran within 10 minutes of the newest cycle
  - `history.db` schema step 4 drops the per-frame `route_lookups` table; the poll no longer writes it
key-files:
  - server/metrics_store.py
  - server/history_db.py
  - server/polling/cycle_history.py
  - companion/health_signals.py
---

# Plan 81-05 summary: heartbeat and `route_lookups` (owner follow-up)

Not one of the four planned PRs: on 2026-12-11 the owner decided the two options the phase had left open. Delivered in #918 (merged, deployed as `9100774`). `metrics.db` is at `user_version` 2 (adds `heartbeat`), `history.db` at 4. The drop of `route_lookups` is not reversible; the nightly backup of the night before the deploy still holds the older databases.
