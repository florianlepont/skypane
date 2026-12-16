# Phase 83: Faster Frame Check-Ins - Context

**Gathered:** 2026-12-15 (inventory), 2026-12-16 (decisions)
**Status:** decisions settled by the owner in the project thread on 2026-12-16 between 09:53 and 10:20 Paris (final table); replaces the first draft of this file

<domain>
## Phase Boundary

Make a frame react fast when someone is looking at it, and say plainly when
it is slow on purpose, without changing the everyday battery cost much. The
normal cadence stays 5 minutes. A visit to a frame's page or an action on it
arms a short "reactive" cadence; the getting-started wizard uses the same
numbers. The slow states (display off, quiet hours, battery low or empty)
get a short explanation in the personal app. One firmware change, the
failure-backoff cap, rides on the next firmware release, fw-v1.2.9.

A frame in deep sleep has its radio off: nothing in this phase can reach it
before its next wake, except a short press on a key (A, B or C).

Not in this phase: staying connected in Wi-Fi light sleep (SEED-025, v1.5),
waking during quiet hours, a shorter normal interval, battery measurements
(Phase 78, moved to v1.5).
</domain>

<decisions>
## Implementation Decisions (owner, 2026-12-16)

### Cadence table (final, posted 10:20 and confirmed)

| State | Today | After Phase 83 |
|-------|-------|----------------|
| Normal | 5 min | 5 min (D-03) |
| Reactive window | none | 15 s for 10 min (D-01, D-02) |
| Getting-started wizard | 15 s for 10 min | 15 s for 10 min, same rule as the reactive window (D-05) |
| Display off | 5 min | 15 min, reactive window still applies (D-06) |
| Quiet hours | sleep until the end | unchanged (D-07) |
| Battery low | 5 min | 5 min, reactive window off (D-08) |
| Battery empty | 1 h | 1 h (D-08) |
| Server unreachable (firmware backoff) | 5 min doubling to 6 h | capped at 1 h, fw-v1.2.9 (D-10) |
| After a firmware install, short key press | immediate | unchanged |
| Page auto-refresh | 45 s | 10 s while the reactive window is armed or open, else 45 s (D-04) |
| Late / missing alerts | 3 / 12 missed wakes | unchanged |

### Reactive window

- **D-01 Short cadence after a visit or an action.** Opening one of a
  frame's pages, or an action on that frame, by its owner, a co-manager or
  an administrator, makes the frame check in every 15 s for 10 minutes.
  (60 s, then 30 s, then 15 s at 10:16; 15 min, then 5 min, then 10 min at
  10:20.)
- **D-02 Armed, then started at the next check-in.** The visit or action
  only arms the window; its 10 minutes start at the frame's first check-in
  after it, because that check-in can come up to 5 minutes later (or 15 with
  the display off). Each new visit or action re-arms it, and a check-in
  while it is open restarts the 10 minutes only if a new visit or action
  happened since. An arming that no check-in picks up within 15 minutes is
  dropped. The window is only times on disk: nothing has to notice that the
  person left.
- **D-03 The normal interval stays 5 minutes.** 2 minutes refused (battery).
- **D-04 Pages refresh every 10 s while the window is armed or open**, then
  45 s again. An automatic page refresh never arms or extends the window,
  so a forgotten tab stops costing battery after 10 minutes.
- **Where it is armed** (list shown 16 Dec 09:55, accepted): personal app:
  the frame's Home, Display (look, colours, special looks, calendar), frame
  settings, Detection, Update; Console: the frame's page and its Versions
  page; actions: look, colours, colour rules, special looks, calendar, quiet
  hours, display on/off, LED, tracked runway, install or cancel an update,
  schedule a release for that frame, Change Wi-Fi, screen calibration, wake
  interval. Never: Flights, Airlines, account, language, theme, Console
  Users, System, Editor.

### Wizard

- **D-05 Same numbers and rule as the reactive window** (owner asked to
  align them, 10:16): 15 s for 10 minutes, restarted by each wizard step the
  person completes, so a long step such as a firmware update cannot outlast
  it. The wizard's existing starts (network join, claim) and stop (first
  picture, wizard finished) stay.

### Slow states and their explanations

- **D-06 Display off: 15 minutes**, and the reactive window still applies,
  so turning the display back on from its page takes about 15 s once the
  frame has checked in. Turning the display off shows a short info panel:
  the frame checks the server less often to save the battery, every
  15 minutes.
- **D-07 Quiet hours unchanged: the frame sleeps until the window ends**
  (an hourly wake was proposed at 10:16 and withdrawn at 10:19; to be
  revisited with SEED-025). Turning quiet hours on shows a short info panel:
  during quiet hours the frame does not check the server; to wake it, press a
  key on its back (A, B or C).
- **D-08 Battery low and empty unchanged** (5 min without the reactive
  window, 1 h). Tapping the battery icon on the Home page opens a short
  info panel that explains the slower check-ins in those states.
- **D-09 Panels are mocked up first** (standing rule): images of the three
  panels, phone and desktop, light and dark, approved before code; French
  and English strings.

### Firmware

- **D-10 Failure backoff capped at 1 hour** (owner, 10:16): 5, 10, 20, 40,
  then 60 minutes. Ships in fw-v1.2.9, the next release, which already
  carries the Phase 77 frame pages (PR 1098) and is tried on the EE04 first.

### Discussion answers (owner, decision cards, 2026-12-16 11:05 Paris)

- **D-11 Who arms the window:** the owner, the co-managers and an
  administrator from the Console.
- **D-12 Display-off and quiet-hours panels show every time** the action is
  taken: a small sheet at the bottom with one "Compris" button.
- **D-13 The battery panel always opens** from the Home battery icon: level
  and estimated autonomy, plus the sentence on slower check-ins only when the
  battery is low or empty.
- **D-14 Nothing on screen says the reactive window is on.**
- **D-15 The panels show in the Console too** (owner picked "Appli et
  console" against the recommendation): turning a frame's display off or
  its quiet hours on from the Console shows the same panel.

### Rejected or deferred

- Staying connected in Wi-Fi light sleep: SEED-025, v1.5, measured first.
- Waking during quiet hours: withdrawn 10:19, revisit with SEED-025.
- A shorter normal interval (2 minutes): refused for the battery.
</decisions>

<inventory>
## Current delays (read on production and on main, 2026-12-15)

| Delay | Value | Where |
|-------|-------|-------|
| Frame wake interval | 300 s on both owner frames (EE04 `d_3f63502b`, wall EE02 `d_64edfdd2`); allowed 60..3600 s; fallback `SKYPANE_SLEEP_S=300` | `device_config.json` `wake_interval_s`, `server/device_policy.py`, `/opt/skypane/skypane.env` |
| sleep_s composition | base, then display off (flat 300 s), battery critical (3600 s), quiet hours (sleep until the window ends) | `stub-server/byos_sleep.py` |
| Quiet hours | EE04 23:00-07:00, wall frame 23:30-06:00; an administrator schedule ignores quiet hours but the frame is asleep, so it lands at the window's end | `server/firmware/offer_policy.py` |
| Failure backoff (firmware) | 5 min doubling to 6 h | `firmware/main/backoff.c` |
| Firmware offer | served at the next wake; after an install the frame restarts and checks in at once | `firmware/main/state_machine.c` |
| Early poll | short press on a key wakes the frame and polls | `firmware/main/app_main.c`, `setup_key.c` |
| Wizard fast check-ins (Phase 77, on main) | 15 s for at most 10 min from the network join or the claim; stops at the first picture | `server/wizard_fast.py` |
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

<battery>
## Cost of the decisions (about 0.488 mAh per wake, hardware/BATTERY-MODEL.md)

- Reactive or wizard window: 10 minutes at 15 s sleep plus about 14 s awake
  is about 20 wakes, about 10 mAh, about 0.3 % of a 3000 mAh pack.
- Display off at 15 minutes instead of 5: about a third of the wakes.
- Backoff cap at 1 hour: an offline frame wakes at most once an hour, about
  12 mAh a day at most while offline (each failed join can cost more than a
  normal wake).
</battery>

<canonical_refs>
## Canonical References

- `stub-server/byos_server.py` `_composed_sleep_s()`: the sleep composition order.
- `stub-server/byos_sleep.py`: display off, battery critical, quiet hours.
- `server/wizard_fast.py`, `server/wizard_state.py`: the wizard's fast window (Phase 77), the closest existing mechanism.
- `server/device_policy.py`: cadence constants.
- `server/wake.py`: next-wake estimate and late/missing judgement.
- `companion/routes.py`, `companion/console/routes.py`: route tables.
- `companion/static/freshness.js`: page auto-refresh.
- `firmware/main/backoff.c`: failure backoff.
- `hardware/BATTERY-MODEL.md`: wake energy.
</canonical_refs>

<open_for_research>
## Open for research and planning

- Reuse or generalise `server/wizard_fast.py` for the reactive window (one
  mechanism with two sources) rather than a second file and rule.
- Where the arming is stored (the frame's state directory; written by the
  companion, read by the device server; both run as `skypane`).
- How an automatic refresh is told apart from a real page load
  (`freshness.js` request marker).
- Which companion controls open the three info panels, and their pattern in
  the design system (`sketch-findings-skypane` skill).
- fw-v1.2.9 scope and timing with the Phase 77 thread (PR 1098).
</open_for_research>
