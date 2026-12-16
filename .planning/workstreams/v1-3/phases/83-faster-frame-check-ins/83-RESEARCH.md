# Phase 83: Faster Frame Check-Ins - Research

**Researched:** 2026-12-16, on main bb502c8d
**Domain:** device server sleep composition, companion dispatch, page refresh, firmware backoff
**Confidence:** high (all from the code; no external dependency)

## Summary

Every lever of this phase already has one home in the code. The device
server composes each answer's `sleep_s` in one function; the companion
authorises every request in one dispatcher; the page refresh is one script
that already marks its requests; the firmware backoff is one function. The
wizard's fast window (Phase 77) is a working precedent for "shorter sleep for
a bounded window, started at a check-in", and the reactive window should
extend it rather than add a second rule.

## Findings

### 1. Sleep composition (device server)

`stub-server/byos_server.py` `_composed_sleep_s()` applies, in order:
`base_sleep_s()` (saved `wake_interval_s`, check-interval experiment), then
`wizard_fast.claimed_sleep_s()`, then the calibration cap
(`byos_calibration.capped_sleep_s`, 60 s), then `display_off_sleep_s()`
(flat `DISPLAY_OFF_SLEEP_S`), then `battery_critical_sleep_s()`, then
`quiet_hours_sleep_s()` (max with the time to the window's end).
The order is load-bearing and documented in each docstring.

- D-06 (reactive window beats display off) means the reactive step goes
  after `display_off_sleep_s()` and before `battery_critical_sleep_s()`.
  The wizard's step today sits before display off, so a wizard frame with its
  display off gets 300 s (900 s after this phase); the wizard turns the display
  on, so this does not matter in practice, but one shared step after display
  off keeps one rule.
- `read_battery_low_active()` (poll_state.json latch) is already read in the
  display handler for the firmware offer; D-08 uses the same latch.
- Pending frames (not yet claimed) get `wizard_fast.pending_sleep_s()` in
  `_pending_panel()`; unchanged except the numbers.

### 2. The wizard's fast window (`server/wizard_fast.py`)

`FAST_SLEEP_S = 15`, `FAST_WINDOW_S = 600`. Start: network join (pending
frame, `fast_window.json` in the pairing directory) or the first check-in
after the claim (`wizard.json`, `server/wizard_state.py`). Stop: first
picture served or wizard finished (`wizard_state.wants_fast`). The window
runs from its start; it is not restarted by later steps.

- D-01/D-05 numbers equal the wizard's (15 s, 10 minutes): one constant pair
  in `server/device_policy.py`, read by both.
- D-05 "restarted at each completed step": the wizard's step saves already go
  through companion POST routes; arming the shared window from them restarts it.
- Recommended shape: a `server/fast_checkins.py` (or a widened
  `wizard_fast.py`) with one per-frame file `devices/<id>/fast_checkins.json`
  `{"armed_at": t, "from": t}`: a visit or action writes `armed_at`; the
  device server, at a check-in, starts or restarts `from` when `armed_at` is
  newer than `from` and not older than 15 minutes (D-02), and answers 15 s
  while `now - from < 600`. The wizard keeps its own start/stop sources and
  calls the same window.

### 3. Arming from the companion

`companion/app.py` `_dispatch()` is the only gate: route match, access
decision (`access.decide`), CSRF for POST, then `_dispatch_for_device()`.
Routes are `Route(method, matcher, handler, access, device_scoped, csrf)`
namedtuples (`companion/route_types.py`). A sixth field (`arms=True`) on the
listed routes, read in `_dispatch_for_device()` after a successful access
decision, arms the window of the resolved frame. Console frame pages are in
`companion/console/routes.py` and go through the same dispatcher.

- An automatic refresh sends `X-Requested-With: freshness`
  (`companion/static/freshness.js` line 533): the dispatcher skips arming for
  it (D-04).
- A POST that fails validation still reaches the handler; arming after the
  handler's success (a 303 to the page) or arming on the page load that
  follows is simpler: the redirect target is a listed GET page, so a
  successful action re-arms through that GET. A failed POST re-renders
  without redirect and does not arm. To confirm per action in planning.

### 4. Page refresh

PR 1103 (16 Dec) set `AUTO_REFRESH_INTERVAL_MS = 30000` (not 45 s as in the
15 Dec inventory). D-04 asks 10 s while the window is armed or open: the
server can put the window's end on the page (`data-fast-until`), and
`freshness.js` uses 10 s until then. The retry back-off reuses the interval
(`RETRY_BASE_MS`), so it must keep its own base.

### 5. Next-wake estimate

`server/wake.py` `next_wake_status()` feeds the "saved, the frame updates at
HH:MM" toast, the frame strip and the late/missing state. A check-in inside
the window was answered with 15 s; without the window the estimate stays
pessimistic (never a false "late"). Pass the window to it where the caller
has the state directory (`health_signals`, `flash`).

### 6. Info panels

- Home battery pill: `companion/pages/home_battery_row.py`, "a plain element
  today so it can become a control later without moving": made a button that
  opens the battery panel.
- Display toggle and quiet hours toggle: `/quick/display` and
  `/quick/quiet-hours` POST routes (`companion/pages/config_page.py`); the
  panel shows after the redirect (flash key) or as a confirm before submit.
- Existing dialog patterns: `confirm-submit.js` (native `<dialog>`), the
  setting bubbles of 15 Dec. The design system skill
  (`sketch-findings-skypane`) is the reference for the mockups.

### 7. Firmware backoff

`firmware/main/backoff.c`: `BACKOFF_BASE_S = 300`, `BACKOFF_MAX_S = 6 h`,
`base << n`. D-10: `BACKOFF_MAX_S = 3600`. Host tests in
`firmware/tests/`. Ships in fw-v1.2.9 with the Phase 77 frame pages
(PR 1098): coordinate with that thread so one build carries both.

## Risks

- Two writers of the window file (companion, device server): write with
  `atomic_io.atomic_write`; both run as `skypane` with UMask 0027.
- Sleep composition order regressions: cover every precedence pair in tests
  (window x display off, battery low, battery critical, quiet hours,
  calibration cap, wizard).
- Panel guard: the firmware keeps 60 s between two refreshes
  (`CONFIG_FP_MIN_REFRESH_SPACING_S`); 15 s check-ins only redraw when the
  image hash changes, so this is not a new constraint.
