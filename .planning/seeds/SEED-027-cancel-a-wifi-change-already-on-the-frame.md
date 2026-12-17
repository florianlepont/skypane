---
id: SEED-027
status: dormant
planted: 2026-12-17
planted_during: "v1.3, owner request in the project thread"
trigger_when: "Next milestone after the 2026-12-25 delivery (v1.5 by default; the owner may move it); surface it at /gsd-new-milestone. Pairs with SEED-025 (Wi-Fi light sleep), which would let the frame hear a cancellation quickly."
target_milestone: v1.5
scope: medium
---

# SEED-027: Cancel a "Change Wi-Fi" request from the Console and the companion, also once the frame has it

## Why This Matters

The owner asked (2026-12-17) to be able to cancel a "Change Wi-Fi" request
in progress, from the admin Console and from the companion.

What exists today: a request that is still **pending** (written, not yet
taken by the frame) can already be cancelled, with the same POST
(`/wifi-change/cancel`) from Frame settings and from the Console row
(`companion/wifi_change.py`, `server/wifi_setup_request.py` `cancel()`).
Once the frame has **taken** it at a check-in (`STATE_SETUP`, the
"handed" file), there is no way back: the frame opens its setup access
point and setup screen for the whole setup window (600 s,
`SETUP_OPEN_S`), and the site only shows "waiting for the frame". A request
sent by mistake, or to the wrong frame, costs the household up to ten
minutes of a setup screen instead of flights, and a check-in cycle on
battery.

## Scope

- Decide what "cancel" means after the handover, with the owner, from
  these options (cheapest first):
  1. Site only: the Console and companion offer "Cancel" in the setup
     state, which clears the handed state and records the cancellation;
     the frame still closes its window on its own at the end of the 600 s
     and goes back to flights on its usual network. Honest wording: "The
     frame will return to flights by HH:MM".
  2. Frame listens: during the setup window the frame runs in AP+STA mode
     (`firmware/main/wifi_setup.c`); if it is still joined to its current
     network it could ask the server, at a short interval, whether the
     request was cancelled, then close the access point and redraw the
     flight. Firmware release, capability flag (like `wifi_setup`), energy
     cost to measure.
  3. On the frame's own page: a "Keep the current network" button on the
     setup portal (`firmware/main/setup_portal.c`) that ends the session at
     once. Useful in the home, independent of the site.
- Same control, same rules on both surfaces: device-scoped to the owner,
  co-managers and administrators; anti-forgery token; audited
  (`device.wifi_change_cancel`), a cancellation with nothing to cancel
  writes no row.
- The band the next picture carries (`server/wifi_setup_result.py`) must
  not report a refused network after a cancellation; consider a
  "cancelled" outcome.
- English and French strings (`companion/i18n_fr/`); mockups as images
  before any UI code, light and dark, phone and computer, Console row and
  Frame settings card.

## Breadcrumbs

- `companion/wifi_change.py` (request, cancel, ack routes; `_after_handover`)
- `companion/pages/wifi_change_card.py` (states, Console row, cancel button)
- `server/wifi_setup_request.py` (`request`, `cancel`, `take`, `handed_at`,
  `SETUP_OPEN_S`), `server/wifi_setup_result.py` (outcome band)
- `stub-server/byos_server.py` (handover in the display answer)
- `firmware/main/wifi_setup.c`, `firmware/main/setup_portal.c` (setup
  session, AP+STA, portal page)
- SEED-025 (Wi-Fi light sleep, always connected), SEED-004 (remote panel
  power toggle, another "frame obeys the site quickly" case)
