# Phase 83: Faster Frame Check-Ins - Context

**Gathered:** 2026-12-15
**Status:** inventory done and proposal shown to the owner on 2026-12-15; the owner's choice of option is open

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

A 15-minute window at 60 s instead of 300 s adds about 12 wakes, about
6 mAh, about 0.2 % of the EE04's pack.
</inventory>

<decisions>
## Proposal (shown to the owner 2026-12-15, choice open)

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
