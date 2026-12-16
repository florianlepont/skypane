---
phase: 83-faster-frame-check-ins
plan: 01
status: complete
requirements: [CHK-01, CHK-02, CHK-03]
completed: 2026-12-16
---

# 83-01 Summary: one fast window, display off at 15 minutes

## What was built

- `server/fast_checkins.py`: the reactive window over
  `devices/<id>/fast_checkins.json` `{"armed_at", "from"}`. `arm()` (written
  by the companion, plan 02), `window_sleep_s()` (device server: starts or
  restarts the window at a check-in when an arming waits, 15 s while open),
  `fast_until()` (for the page refresh, plan 03). An arming older than
  15 minutes at the first check-in is dropped. Atomic writes; a failed write
  costs only the fast check-ins. Added to the mypy file list.
- `server/device_policy.py`: `FAST_CHECKIN_SLEEP_S = 15`,
  `FAST_CHECKIN_WINDOW_S = 600`, `FAST_CHECKIN_ARM_TTL_S = 900`,
  `DISPLAY_OFF_SLEEP_S = 900`. `server/wizard_fast.py` reads the same numbers.
- `stub-server/byos_server.py`: `_fast_sleep_s()` (wizard window, then the
  reactive window unless the battery-low latch is set) now sits after
  `display_off_sleep_s()` and before `battery_critical_sleep_s()`; quiet
  hours stay last. The calibration cap now applies to the base only (it
  commutes with the 15 s minimum).
- `server/wizard_state.py`: `mark_chosen()` arms the reactive window, so each
  completed wizard step restarts the fast check-ins at the next check-in
  (D-05). Reaching the last page does not arm it, so the wizard's own stop at
  the first picture holds; a window armed by an earlier step runs out within
  10 minutes.

## Tests

- New `server/test_fast_checkins.py` (arming, start at check-in, no restart
  without a new arming, restart with one, TTL drop, unreadable file, write
  failure, `fast_until`).
- `stub-server/test_wizard_fast.py`: the wizard window now also applies with
  the display off; new composition test (reactive beats display off; battery
  low turns it off and leaves 900 s; battery critical and quiet hours win);
  a completed wizard step arms the window.
- Display-off pin tests in `stub-server/test_poll_cycle.py` moved to 900 s.
- `stub-server/measured_fields_freeze.json`: `DISPLAY_OFF_SLEEP_S` and the
  `display_off` scenario 300 -> 900, with the owner's decision of
  2026-12-16 recorded in its description.
- Runs: server + stub-server 6339 passed; companion 10757 passed (browser
  tests skipped locally, run in CI); ruff, mypy, function size, comment
  history clean.

## Deviations

- The wizard's own window (started at the claim) is kept as it was; the
  "restart at each step" comes from arming the shared reactive window, which
  is simpler than restarting `fast_from` and gives the same cadence.
