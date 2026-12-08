---
phase: 75-firmware-release-1-frame-observability
plan: 04
status: complete
requirements: [DIAG-05]
---

# 75-04 Summary: energy bound check

- `hardware/wakeclaim.py bound EXPORT --pre --post --metric {p_aw,p_aw_check,wifi_ms}`: median and 95th percentile (nearest rank) per window, their rise, verdict `within` (median at most +5 percent and p95 at most +10 percent, constants `BOUND_MEDIAN` and `BOUND_P95`), `exceeded`, or `rejected` on a guard-rail breach. Same refusals as `duration` (48 h windows, minimum wakes, regime). Same exclusions after a firmware change. Same exit codes and deterministic `--out` JSON.
- New metric `p_aw_check`: awake time of no-change wakes, the most sensitive to a longer request. `duration` keeps its two metrics.
- Shared window loading and command plumbing were factored out (`_windows`, `_short_windows`, `_run`, `_add_window_args`). The `duration` output and JSON are unchanged, and its 98 existing tests pass.
- `hardware/test_wakeclaim_bound.py`: 11 tests (within, +3 percent within, median exceeded, tail-only p95 exceeded, no-change metric, Wi-Fi exceeded, short window refused, regime refused, new failure rejected, JSON bounds, percentile).
- `hardware/WAKE-ENERGY.md`: new section "Telemetry cost check (DIAG-05)" with the bound, the command and the timing relative to promotion.
