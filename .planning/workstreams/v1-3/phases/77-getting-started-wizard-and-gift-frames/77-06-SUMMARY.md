---
phase: 77-getting-started-wizard-and-gift-frames
plan: 06
tags: [device-server, cadence]
key-files:
  - server/wizard_fast.py
  - server/wizard_state.py
  - stub-server/byos_server.py
  - server/fleet_ops.py
status: complete
pull_request: 1096
commits: 67818f8
completed: 2026-12-16
---

# 77-06 Summary: fast check-ins during the wizard

Landed in PR #1096 (67818f8), 16 Dec 2026.

- `server/wizard_fast.py`: sleep 15 s for at most 10 minutes. A pending wizard frame starts the window when it checks in with X-Diag `wn=1` (new network joined; `fast_window.json` in its pairing directory, restarted at each join); the claim carries the start into `wizard.json` `fast_from`, otherwise the window starts at the first check-in after the claim.
- Stops at `first_image_at` or when the wizard is finished. Applied to the base interval before the calibration cap and the holds, so quiet hours and critical battery still win.
- No firmware change: sleep_s 15 pinned in `test_validate.c`.
