# Phase 83: Faster Frame Check-Ins - Context

**Gathered:** 2026-12-15
**Status:** settled by the owner on 2026-12-16 (reactive mode with page visits, no shorter global interval, no backoff change)

<domain>
## Phase Boundary

Shorten the wait between an action on a frame and its effect: a firmware
update, a Wi-Fi change, a setting change. Server and companion only; no
firmware release. A frame in deep sleep has its radio off and cannot be
reached, so the first wait after an action stays up to one wake interval
(or a short press on a key, which already triggers an early poll).
</domain>

<inventory>
## Current delays (read on production and on main, 2026-12-15)

| Delay | Value | Where |
|-------|-------|-------|
| Frame wake interval | 300 s on both owner frames (EE04 `d_3f63502b`, wall EE02 `d_64edfdd2`); allowed 60..3600 s; fallback `SKYPANE_SLEEP_S=300` | `device_config.json` `wake_interval_s`, `server/device_policy.py`, `/opt/skypane/skypane.env` |
| sleep_s composition | base, then display off (flat 300 s), battery critical (3600 s), quiet hours (sleep until the window ends) | `stub-server/byos_sleep.py` |
| Quiet hours | EE04 23:00-07:00, wall frame 23:30-06:00; an administrator schedule ignores quiet hours but the frame is asleep, so it lands at the window's end | `server/firmware/offer_policy.py` |
| Firmware offer | served at the next wake; after an install the frame restarts and checks in at once | `firmware/main/state_machine.c` |
| Early poll | short press on a key wakes the frame and polls | `firmware/main/app_main.c`, `setup_key.c` |
| Check-interval experiment | opt-in 60 s cadence for up to 72 h, redraw kept at the saved period; off at or below 3700 mV; expired on the EE04 | `server/check_interval.py` |
| Redraw period | default 15 min; hash-skip leaves the panel alone between | `server/redraw_policy.py` |
| Poll cycle | every 30 s (systemd timer) | `deploy/skypane-poll.timer` |
| Page auto-refresh | 45 s | `companion/static/freshness.js` |
| Staleness alerts | warn after 3 missed wakes (floor 5 min), error after 12 (floor 20 min) | `server/wake.py` |

## Battery cost (about 0.488 mAh per wake, `hardware/BATTERY-MODEL.md`)

| Interval | EE04, 3000 mAh, 16 h awake per day | Wall EE02, 10000 mAh, 17.5 h |
|----------|-----------|-----------|
| 5 min (today) | about 32 days | about 100 days |
| 2 min | about 13 days | about 40 days |
| 1 min | about 6 days | about 20 days |

A 15-minute window at 30 s (cycle about 44 s with about 14 s awake) is
about 20 wakes instead of 3, about 10 mAh, about 0.3 % of the EE04's pack.
</inventory>

<decisions>
## Owner decisions (2026-12-16)

- **D-01 Reactive mode: yes.** A frame that its owner or an administrator
  has just looked at or acted on checks in every 30 s (owner, 2026-12-16
  09:59, changed from 60 s) for 15 minutes; each new visit or action
  restarts the 15 minutes. The window is an end time only: once it passes
  the frame returns to 5 minutes by itself, whether or not the owner left.
- **D-02 Page visits count.** Opening a page of that frame starts the window,
  so a style change made right after applies at the next minute.
- **D-03 No shorter global interval.** 2 minutes refused (battery); the normal
  interval stays 5 minutes.
- **D-04 Failure backoff unchanged.** The firmware's 5 min doubling to 6 h is
  left as it is; no firmware release in this phase.
- **D-05 Pages refresh every 10 s while the window is open** (option 0 of the
  card, "Mode reactif + pages").
- **D-06 Automatic page refreshes never open or extend the window.** Only a
  real page load (navigation) or an action does, so a tab left open stops
  the short cadence after 15 minutes.
- **D-08 Display off: 15 minutes.** A frame whose display is off checks in
  every 15 minutes instead of 5 (owner, 2026-12-16 10:03). Turning the
  display back on therefore waits up to 15 minutes for the next wake, unless
  the reactive window is open or a key is pressed.
- **D-09 The reactive window applies while the display is off** (Claude's
  reading, shown to the owner): visiting an off frame's page brings it to
  30 s after its next wake, so turning it on from that page takes about 30 s.
  Quiet hours, battery critical and battery low still win.
- **D-07 Staying connected is not in this phase.** Awake draw is about
  125 mA (15 minutes about 31 mAh, against about 10 mAh for 30 s wakes); a
  light-sleep Wi-Fi with server push would need a firmware release and is
  left for later.

## Where the window starts (list shown to the owner 2026-12-16)

- Visits, personal app: the frame's Home, Display (look, colours, special
  looks, calendar), frame settings, Detection, Update.
- Visits, Console: the frame's page (state and settings) and its Versions page.
- Actions: look, colours, colour rules, special looks, calendar; quiet hours,
  display on/off, LED, tracked runway; install or cancel an update, schedule a
  release from the Console; Change Wi-Fi, screen calibration, wake interval.
- Never: Flights, Airlines, account, language, theme, Console Users, System,
  Editor (not about one frame).
- Precedence kept: quiet hours and battery critical win; the window does
  nothing while the battery-low latch is set; it does apply while the
  display is off (D-09).

## Proposal as shown (2026-12-15)

- **P-01 Reactive mode (recommended).** After an action on a frame
  (update scheduled or accepted, Wi-Fi change, setting saved) or a visit to
  its page by its owner or an administrator, the device server answers with
  `sleep_s` 60 for 15 minutes. Quiet hours, display off and battery critical
  keep precedence; off below the battery-low level. The existing check-interval
  experiment is the closest building block.
- **P-02 Faster pages while pending.** Pages refresh every 10 s instead of
  45 s while a result is pending for the frame.
- **Alternatives offered:** a 2-minute interval for every frame (about 32 to
  13 days on the EE04), both, or no change.
- Quiet hours are unchanged unless the owner asks.
</decisions>

<deferred>
## Deferred

- Capping the firmware failure backoff (5 min doubling to 6 h): raised by
  Claude on 2026-12-15, the owner kept it as it is (D-04).
</deferred>
