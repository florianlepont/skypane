---
phase: 83-faster-frame-check-ins
plan: 03
status: complete
requirements: [CHK-04]
completed: 2026-12-16
---

# 83-03 Summary: pages refresh every 10 s while the window is armed or open

## What was built

- `server/fast_checkins.fast_until()` (plan 01) gives the end of the fast
  page refresh: the open window's end, or the end of a waiting arming's
  15-minute lifetime.
- `companion/device_scope.current_fast_until()` and
  `companion/ui/time.refresh_marker_html()`: every page on the background
  refresh carries `data-fast-until` (epoch ms) on its refresh pill while its
  frame's window is armed or open.
- `companion/static/freshness.js`: the loop runs every 10 s until that time,
  then 30 s again; it re-reads the time from each fetched page and restarts
  its interval when the cadence changes; the retry ladder keeps its 30 s
  base; the desktop refresh counter fills over the current interval.
- `companion/testdata/render_baseline.json` regenerated (new
  `freshness.js` hash, the attribute on frozen-clock captures).

## Tests

- New `companion/test_fast_refresh.py`: an armed frame's page carries the
  attribute and an unarmed one does not; in Chromium with a fake clock the
  Display page (which arms) refreshes within 11 s and Flights (which does
  not) does not.

## Deviations

- The next-wake estimate (`server/wake.py`) is unchanged: the first
  check-in after a visit is the normal one, so the "saved, the frame
  updates at HH:MM" time stays right; inside the window the estimate stays
  pessimistic, which never raises a false "late". The Home "next picture"
  line follows the redraw period, not check-ins, so it is unaffected.
