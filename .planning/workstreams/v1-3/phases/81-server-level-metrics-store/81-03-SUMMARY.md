---
phase: 81-server-level-metrics-store
plan: 03
subsystem: poll-metrics
requires: []
provides:
  - the System view's server blocks read `metrics.db` only: identical for any selected frame, a frame that never checked in, and a frame whose own database is unreadable; an unreadable store shows each block's unavailable state, an unwritten one the empty states
  - the single-frame System tests replaced by tests that seed the store (`test-support/metrics_seed.py`, `companion/test_system_server_store.py`)
key-files:
  - companion/health_signals.py
  - companion/health_sections.py
  - companion/pages/route_sources_card.py
  - companion/pages/health_page.py
  - server/metrics_store.py
---

# Plan 81-03 summary: the read switch

Delivered in #915 (merged, deployed).

Three frame-database readers with no caller left were removed from `server/history_db.py`; no Console markup, CSS or template changed.
