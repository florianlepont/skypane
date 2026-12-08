---
phase: 71
plan: 10
status: complete
---

# 71-10 summary: production, owner-run

Deployed to production (the 2026-12-01 deploy carried phase 71; the 47.1 baseline
window ended on 2026-12-07). The owner ran every VPS step.

- Backup before the changes: `skypane-state-20261207T071936Z.tar.gz`.
- Cut-off: the planned `2026-11-29T12:08:00Z` was refused (four live rows of
  `d_3d94b8f5` on 2026-12-01 matched its own history). Recorded
  `2026-12-02T00:00:00Z` instead; no rows deleted. Details in
  `hardware/BATTERY-MODEL.md`.
- Dry run 2026-12-07: gate open, `done files=3 failed=0 skipped=0`.
- Timer: already enabled and running since 2026-12-04 or earlier (the plan
  assumed it was off); it skipped the live file until the cut-off was recorded.
- First run with the live file: 2026-12-08 04:03 UTC, `failed=0`, live file
  converted to incremental auto-vacuum, `left=7617`, nothing rolled up or deleted.

Open: why four live rows matched `d_3d94b8f5` on 2026-12-01 after the fix.
