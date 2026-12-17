---
id: SEED-026
status: dormant
planted: 2026-12-17
planted_during: "v1.3, after Phase 86, owner request in the project thread"
trigger_when: "Next milestone after the 2026-12-25 delivery (v1.5 by default; the owner may move it); surface it at /gsd-new-milestone. Pairs with SEED-019 (battery curve) and SEED-006 (percentage constants)."
target_milestone: v1.5
scope: medium
---

# SEED-026: Handle USB-C charging and show the charge percentage on the panel

## Why This Matters

The frames run on battery and their owners recharge them with a USB-C cable.
Today nothing on the panel says that the frame is charging, how far along it
is, or when it is full: the owner has to open the companion, or guess. The
owner asked (2026-12-17) for the frame to handle cable charging, in
particular by showing a charge percentage on the screen.

The percentage itself is also wrong while charging: the server turns
`X-Battery-Mv` into a percentage through a discharge curve
(`server/device_policy.py`, `battery_percent()`), but on a charger the cell
voltage sits above its resting value (constant-current then
constant-voltage phase near 4.2 V), so the frame would read close to 100 %
long before it is full. A charging state needs its own reading.

## Scope

- Detect "on cable" and, if the hardware allows it, "charging" versus
  "charged". Open hardware question first: the XIAO ESP32-S3 Plus (EE02)
  and the EE04 board expose the charger's state only through an LED, as far
  as the repository records. Options to check on the bench: a VBUS sense
  (divider to an ADC/GPIO, if a free pin and the board allow it), the
  voltage trend across wakes (rising = charging), or the charger's status
  pin if one is reachable. `firmware/main/usb_hold.h` already tells a USB
  host from a charger, but not a charger from no cable.
- Report the state to the server with the wake (a new header next to
  `X-Battery-Mv`), store it with the battery history.
- Panel: while charging, show a charging state with a percentage (a band or
  a corner mark over the flight image, or a dedicated screen, following the
  approved frame-screens rules: French, Anton title, green field). Show
  "charged" once full, then return to normal. Mockups as images first.
- Charge percentage estimate: a charging curve (voltage plus time on
  charger), not the discharge curve; flag it as an estimate until measured.
- Wake cadence on cable: power is not scarce while plugged in, so the frame
  could wake more often (faster percentage updates and flight changes),
  then fall back to the battery cadence when unplugged.
- Companion: the same charging state and percentage on the frame's page.
- Battery-low and BATTERY EMPTY screens: clear as soon as the cable is in.

## Breadcrumbs

- `firmware/main/battery.h` (battery voltage read), `firmware/main/usb_hold.h`
  (USB host versus charger detection), `firmware/main/app_main.c` (sleep exit)
- `server/device_policy.py` (`battery_percent()`, low thresholds, discharge
  curve), `companion/battery.py` (companion percentage)
- `server/plane/render/giant/compose.py` (battery-low mark),
  `server/result_band.py` (bands over the flight image)
- `hardware/BATTERY-MODEL.md` (charge time about 2 h 50 min, charger current
  undocumented), `hardware/SECOND-HARDWARE-BATTERY.md` step 7 (charging
  behaviour not yet observed on the EE04)
- SEED-019 (battery discharge and curve validation), SEED-006 (recalibrate
  battery percentage constants), SEED-016 (user-selectable power saving)
