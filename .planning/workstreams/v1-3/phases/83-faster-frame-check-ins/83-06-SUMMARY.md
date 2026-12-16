---
phase: 83-faster-frame-check-ins
plan: 06
status: complete
requirements: [CHK-05]
completed: 2026-12-16
---

# 83-06 Summary: documentation, deploy and the EE04 live check

## What was done

- `ARCHITECTURE.md`: the sleep composition order (saved interval, calibration
  cap, display off 900 s, fast check-ins, battery empty, quiet hours), a
  "Fast check-ins" section (the wizard's and the reactive window, their
  files, who arms, what never arms, the 15-minute arming lifetime, the
  battery-low exception, `data-fast-until`), the cadence table with the
  battery cost, and a `fast_checkins.json` row in the persistent-state map.
- Deploys, both approved by the owner: main 6522837 (plans 01 and 05, server
  side) on 2026-12-16 12:32 Paris, then main ec414c5 (plans 02 to 04, run
  49790925156) at 13:03 Paris.
- EE04 (`d_3f63502b`) live check, read from `history.db` `device_health` and
  `fast_checkins.json` on the VPS:
  - the owner opened the frame's Home at 13:05:55 Paris: `armed_at`
    1797422755, no `from` yet; the frame kept its 5-minute rhythm until its
    next check-in (12:04:46 -> 12:09:47 UTC);
  - that check-in started the window (`from` 1797422987 = 12:09:47 UTC);
    the frame then checked in every 16 to 17 s (15 s sleep plus the wake),
    35 times, the last at 12:19:54 UTC, ten minutes after `from`;
  - no check-in followed until at least 12:24:33 UTC: back to 5 minutes.
  - A new arming was recorded at 12:23:44 UTC (a new visit), which the next
    check-in restarts, as specified.

## Deviations

None in this plan. The fw-v1.2.9 release (83-05 task 3) stays owner-gated.
