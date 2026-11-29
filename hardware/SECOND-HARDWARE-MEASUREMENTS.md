# Second hardware: measurement sheet

Unit: Seeed XIAO ePaper EE04 (XIAO ESP32-S3 Plus, 7.3 inch E Ink Spectra 6,
800x480), MAC 84:c7:bb:70:b2:7c (as recorded in
[SECOND-HARDWARE-VALIDATION.md](SECOND-HARDWARE-VALIDATION.md)).

Rules for this sheet:

- Nothing in the values table may be estimated, derived from a formula, or
  copied from the 13.3 inch board (EE02). Only a reading taken on this unit
  goes in.
- An empty row means the item stays **provisional**: the repository keeps the
  value it has today and says it is provisional.
- Every filled row needs the date, the unit MAC, the method actually used and
  the status `measured`. If you could not take the reading the way described,
  write the method you really used, or leave the row empty.
- Battery numbers (divider, discharge, battery life) are only final with a
  real cell connected; see
  [SECOND-HARDWARE-BATTERY.md](SECOND-HARDWARE-BATTERY.md). Without a
  measurement the battery profile stays provisional.

How the bench is set up (flash, provisioning, bench server) is in
[SECOND-HARDWARE-BENCH-RUNBOOK.md](SECOND-HARDWARE-BENCH-RUNBOOK.md).

Note on logs: the console is the chip's native USB Serial/JTAG, which
disappears while the unit deep-sleeps, and the 7.3 inch driver
(`firmware/main/epd7in3e.c`) prints no per-stage timing lines. Timing is
therefore best taken on the BUSY line (GPIO4) with a logic analyser or
oscilloscope, or with a stopwatch on the panel, or with a throwaway
instrumented build kept out of the repository. Say which one you used.

## Measurements and the repository value each one replaces

| # | Item | How to take it | Replaces |
|---|------|----------------|----------|
| 1 | Full refresh time (command that starts the refresh to BUSY back to idle) | Over at least five full refreshes, record min, median and max in seconds. Preferred: BUSY (GPIO4, idle high) on a logic analyser, measuring the low time after the refresh command. Fallback: stopwatch from the panel starting to flash to it going still. | Refresh spacing `FP_MIN_REFRESH_SPACING_S` (firmware default 60 s, not tuned for this panel) in `firmware/sdkconfig.second.defaults`; the Kconfig help text; the 190 s blit stage in `firmware/main/wake_deadline.h` |
| 2 | Busy wait after the init sequence (power-on) | Same five wakes. BUSY low time after the init table ends with power-on: min, median, max in seconds | `BUSY_TIMEOUT_MS` (60000) in `firmware/main/epd7in3e.c`, the blit stage in `wake_deadline.h`, `CONFIG_SKYPANE_WAKE_BUDGET_S` (700) |
| 3 | Busy wait after the refresh command | Same five wakes: min, median, max in seconds (this is item 1 seen from the driver) | Same as item 2 |
| 4 | Busy wait after the power-off command | Same five wakes: BUSY low time after power-off: min, median, max in seconds | Same as item 2 |
| 5 | Flash size | `esptool.py --port <port> flash_id` (also reports the chip and MAC to confirm the unit); record the "Detected flash size" line | The flash-size assumption of the second board's partition table and sdkconfig profile |
| 6 | Battery sense: GPIO and divider ratio | With a charged cell on the battery connector, read the cell voltage with a multimeter at the connector, then compare with `X-Battery-Mv` of the same wake on the bench server (runbook and battery method). Record both readings and the ratio. Floating readings with no battery do not count | `CONFIG_FP_PIN_BATTERY_ADC` (1) and the sense scaling, today copied from the EE02 |
| 7 | Battery ADC enable pin | Multimeter on the enable pin or the divider during a wake: record which GPIO goes active and its level while sampling | `CONFIG_FP_PIN_BATTERY_ADC_EN` (6), copied from the EE02 |
| 8 | User LED pin and polarity | Make the LED light with a known pin level (visual check, with the level seen in a log or on a meter); record the GPIO and whether low or high lights it | `CONFIG_FP_PIN_LED` (21) and `CONFIG_FP_LED_ACTIVE_LOW` (y), copied from the EE02 |
| 9 | KEY0, KEY1, KEY2 GPIOs | Press each key in turn while a log or a meter shows which GPIO changes and its idle and pressed level | `CONFIG_FP_PIN_KEY0` (5), `CONFIG_FP_PIN_KEY1` (3), `CONFIG_FP_PIN_KEY2` (2), copied from the EE02 |
| 10 | Battery discharge profile (optional) | Only from the battery work in [SECOND-HARDWARE-BATTERY.md](SECOND-HARDWARE-BATTERY.md) with a real cell: voltage against time | The battery profile in `server/hardware.py`, a provisional copy of the live frame's; it becomes final only with a source that says it was measured |

## Values table

Filled by the owner. Leave a row empty if the item was not measured.

| Item | Value | Date | Unit MAC | Method | Status (measured or provisional) |
|------|-------|------|----------|--------|----------------------------------|
| 1 Refresh time (min / median / max) | 25 s / 27 s / 27 s (five refreshes: 25, 27, 27, 27, 27) | 2026-11-15 | 84:c7:bb:70:b2:7c | Stopwatch from the panel starting to flash to it going fully still, on the bench server with a changing image at every wake (firmware fw-v1.0.12-bench8, dev profile, solid-colour test images) | measured |
| 2 Busy wait after init (min / median / max) | 0.17 s / 0.17 s / 0.17 s | 2026-11-17 | 84:c7:bb:70:b2:7c | Throwaway instrumented build kept out of the repository (ESP-IDF v5.3.1, the production driver `firmware/main/epd7in3e.c` copied with one change: the BUSY wait logs its duration with `esp_timer`, polling every 1 ms after a 10 ms pause; the figure runs from the command to BUSY idle and includes that 10 ms pause). Bench program only: awake, USB-C only, no battery, no Wi-Fi; five cycles (init, draw plus refresh, power-off) with solid black, white, red, blue, green (n=5) | measured |
| 3 Busy wait after refresh (min / median / max) | 30.35 s / 30.36 s / 30.62 s | 2026-11-17 | 84:c7:bb:70:b2:7c | Same instrumented build and five cycles as item 2; BUSY wait after the refresh command | measured |
| 4 Busy wait after power-off (min / median / max) | 0.15 s / 0.15 s / 0.15 s | 2026-11-17 | 84:c7:bb:70:b2:7c | Same instrumented build and five cycles as item 2; BUSY wait after the power-off command | measured |
| 5 Flash size | 16 MB (quad, 3.3 V, manufacturer 0x85, device 0x2018); chip ESP32-S3 (QFN56) v0.2, 8 MB embedded PSRAM | 2026-11-15 | 84:c7:bb:70:b2:7c | `esptool --chip esp32s3 --port /dev/cu.usbmodem101 flash-id` (esptool v5.4.0), "Detected flash size" line | measured |
| 6 Battery sense GPIO and ratio | First reading, one level: multimeter 4.12 V (4120 mV) at the battery connector at 11:07 Europe/Paris; `X-Battery-Mv` 4098 mV on the wake after one RESET (10:07:40 UTC, 11:07:40 Paris); difference -22 mV (-0.5 %), ratio 0.995. Two more levels (about 3.9 V, about 3.7 V) not yet taken. GPIO and divider ratio not derived from one point | 2026-11-18 | 84:c7:bb:70:b2:7c (as reported by the owner) | LiPo, about 3000 mAh (owner's figure from memory, not a measurement), fully charged on USB, USB unplugged, left to rest 10 to 30 minutes, not swollen. Multimeter in DC volts at the battery connector with USB unplugged; then one press of RESET and the `X-Battery-Mv` of that wake read by the owner in the companion console for this frame (the minute of that wake was found afterwards in the frame's battery-history export, see the notes below: the two readings are within the same minute) | provisional, first reading, 1 of 3 levels |
| 7 Battery ADC enable pin | Not measured directly. Owner decision: kept as indirect evidence only (GPIO6 enable, GPIO1 sense, stable reading with a cell, see the 2026-11-21 notes) | 2026-11-21 | | Owner decision, not a measurement | owner decision (no `measured` status) |
| 8 LED pin and polarity | GPIO21, lit when the pin is LOW (active low) | 2026-11-17 | 84:c7:bb:70:b2:7c | Visual check on the unit with the pin level printed in the log (same throwaway bench build) | measured |
| 9a KEY0 GPIO | GPIO5 (right arrow key); idle high, pressed low | 2026-11-17 | 84:c7:bb:70:b2:7c | Pressed the three keys in turn, left to right, with the log showing each GPIO going 1 -> 0 then 0 -> 1 (internal pull-up, idle high). Silkscreen symbols read by the owner, left to right: circular arrow, left arrow, right arrow | measured |
| 9b KEY1 GPIO | GPIO3 (left arrow key); idle high, pressed low | 2026-11-17 | 84:c7:bb:70:b2:7c | Same key test as 9a | measured |
| 9c KEY2 GPIO | GPIO2 (circular arrow key); idle high, pressed low | 2026-11-17 | 84:c7:bb:70:b2:7c | Same key test as 9a | measured |
| 10 Battery discharge profile | | | | | |

## Notes on the 2026-11-17 readings

- Unit MAC: the instrumented build did not print the MAC. The owner reports
  that the only EE04 plugged in was the unit of the rows above, so the MAC is
  recorded as reported by the owner, not read from this run.
- Items 2 to 4 are bench readings (awake, USB-C only, no battery, no Wi-Fi,
  no image download). They measure the driver's BUSY waits, not a full wake.
- Item 3 (30.35 / 30.36 / 30.62 s) and item 1 (25 / 27 / 27 s, stopwatch,
  2026-11-15) are both kept. They are different measurements: BUSY covers the
  whole refresh command, including the panel's power ramp before the visible
  flashing, while the stopwatch covers only the visible part.
- The measured waits (0.17 s, 30.62 s at most, 0.15 s) are far below
  `BUSY_TIMEOUT_MS` (60000) and within the current 190 s blit stage and 700 s
  wake budget. Applying or tightening any of these values, or setting
  `FP_MIN_REFRESH_SPACING_S`, is a separate firmware decision (a new release)
  and is not done here. The 190 s and 700 s figures are still not measured as
  a full wake.
- Items 8 and 9 equal the repository values (`CONFIG_FP_PIN_LED=21`,
  `CONFIG_FP_LED_ACTIVE_LOW=y`, `CONFIG_FP_PIN_KEY0=5`, `CONFIG_FP_PIN_KEY1=3`,
  `CONFIG_FP_PIN_KEY2=2`): they are confirmed unchanged. A stray GPIO1 change
  during the key test was the floating battery sense pin with no cell and is
  not a key.
- Items 6, 7 and 10 are not measured and stay provisional.

## Notes on the 2026-11-18 reading (item 6, item 7)

- Item 6: the owner's first battery-sense reading (values table). The sense agrees
  with the multimeter within 0.5 % (-22 mV) at this one level, which is within the
  usual tolerance of a hand multimeter. One level is not a calibration: the method asks for three or more
  levels across the usable range, so two remain (about 3.9 V and about 3.7 V), to
  be taken as the cell drops. The row stays `provisional` until then. The cell
  capacity is the owner's figure from memory, not a measurement.
- Time of the wake after the RESET (read from the export, read-only, taken by the
  assistant on 2026-11-18): the export of the frame's own `device_health` history
  (`GET /api/export/battery-history?since=...&device=d_3d94b8f5`, unit of device
  id d_3d94b8f5) has the wake after the RESET as the row with `boot_reason`
  `power-on` at 2026-11-18T10:07:40+00:00 (11:07:40 Europe/Paris, UTC+1),
  `battery_mv` 4098. The multimeter reading was 4.12 V at 11:07 Paris, so the two
  readings are within the same minute. The difference stays -22 mV (-0.5 %),
  ratio 0.995. The neighbouring wakes (about every 31 s, `boot_reason` `rtc`) read
  4098 mV at 10:07:27 and 4098 mV at 10:08:11, then 4094 to 4098 mV for the
  following 20 minutes, so the reading is stable to about +/-2 mV.
- Inference, not a measurement: the reading steps from 4104-4110 mV to 4096 mV at
  10:05:52 UTC and stays there. This most likely matches the owner unplugging USB
  (the reading is a little higher with the board powered over USB).
- Item 7 (ADC enable pin, GPIO6) was NOT measured directly and its row stays empty.
  Indirect evidence only: with no cell the reading floated between 3630 and
  4180 mV and changed between wakes (see
  [SECOND-HARDWARE-BATTERY.md](SECOND-HARDWARE-BATTERY.md)); with the cell it is
  stable and within 0.5 % of the multimeter. This suggests the sense path works but
  does not show which GPIO enables it or its level during sampling.
- Item 10 (discharge profile) is still not measured.


## Notes on the 2026-11-21 readings (full wakes in production, item 7)

Full-wake timings of the EE04 in production, from the frame's read-only
battery-history export (`GET /api/export/battery-history?since=<UTC>&device=d_3d94b8f5`,
read by the assistant on 2026-11-21). Firmware fw-v1.2.1 on every row. The figures
are the previous-wake fields of each row. Window: 2026-11-18 09:00 UTC to
2026-11-21 07:20 UTC, 1752 wakes, of which 387 redrew the panel (`prev_redraw` = 1).
These are real full wakes (Wi-Fi, TLS, download, draw), not the bench program of
2026-11-17.

| Field (previous wake) | Rows | Min | Median | Max |
|-----------------------|------|-----|--------|-----|
| `prev_draw_ms` (panel init, data, refresh, power-off) | 387 redraws | 31.185 s | 31.195 s | 59.213 s |
| `prev_awake_ms` (whole wake with a redraw) | 387 redraws | 32.406 s | 33.436 s | 61.604 s |
| `prev_download_ms` | redraws | 0.624 s | 0.702 s | 1.528 s |
| `wifi_ms` | redraws | 0.161 s | 1.158 s | 1.341 s |
| `boot_ms` | redraws | | 35 ms | 95 ms |
| `prev_awake_ms`, wakes without a redraw | 1357 rows | | 1.406 s | 19.535 s (not analysed further) |

- 386 of the 387 draws are 31 s (rounded). One is 59.213 s: the row at
  2026-11-18T12:12:47+00:00 (13:12 Paris), `prev_awake_ms` 61.604 s, outcome ok,
  battery 4086 mV, boot reason `rtc`. The cause is not known and was not
  investigated (panel temperature, a panel retry or another cause are all
  possible; none is claimed).
- That draw is close to the BUSY timeout: the firmware gives up waiting for BUSY
  after `BUSY_TIMEOUT_MS` = 60000 ms (per wait) in `firmware/main/epd7in3e.c`. The
  draw figure also includes the init and power-off waits (about 0.17 s and 0.15 s),
  so the refresh wait itself was a little under 59.2 s: the margin to the 60 s
  timeout was about 1 s at best.
- The observed maximum whole wake of 61.6 s is far below the 190 s blit stage
  (`3 * 60 + 10` in `firmware/main/wake_deadline.h`) and the 700 s wake budget
  (`CONFIG_SKYPANE_WAKE_BUDGET_S`). This answers the earlier remark that these two
  limits were never measured as a full wake. The limits stay as they are and no
  firmware value is changed here; raising `BUSY_TIMEOUT_MS` or tightening a limit
  would be a separate firmware decision (new release) for the owner.
- `FP_MIN_REFRESH_SPACING_S` is still not set in `firmware/sdkconfig.second.defaults`.
- Item 7 (battery ADC enable pin, GPIO6, `CONFIG_FP_PIN_BATTERY_ADC_EN`): owner
  decision of 2026-11-21 to keep it as indirect evidence only, not measured
  directly. Basis: `firmware/main/battery.c` sets the enable pin high, waits
  `FP_BATTERY_SETTLE_MS`, reads the sense input (GPIO1) and sets the pin low; with
  a cell connected the reading is stable and within 0.5 % of a multimeter at
  4.12 V (first reading, 2026-11-18); with no cell it floated between 3630 and
  4180 mV; the measurement programme of 2026-11-17 did not touch GPIO6 or GPIO1.
  A direct measurement was offered and declined (it needs a probe on a tiny pin
  during a wake, or a new bench flash with the risk of overwriting the secret
  partition when the partition layout differs from production). This is an owner
  decision, not a measurement: row 7 has no `measured` status.
- Still not measured: battery sense levels 2 and 3 (item 6), the discharge profile
  (item 10) and currents.

## Closing note, 2026-11-29 (owner decision)

The owner closed the second-hardware validation's battery criterion by decision on 2026-11-29, not by completing the
measurements of this sheet. This note adds no number.

- Measured on the unit: full refresh, flash size, the BUSY waits after init and after
  power-off, the LED pin and the three key pins (notes of 2026-11-15 and 2026-11-17).
- Observed from production: full wakes (notes of 2026-11-21).
- Battery sense (item 6): one level only (2026-11-18, 4.12 V on the multimeter against
  4098 mV on the frame, -0.5 %). The levels near 3.9 V and 3.7 V were not taken; the
  status of the row stays provisional. The cell sits in the flat zone of the LiPo curve
  (about 3974 mV on 2026-11-29, falling 2 to 4 mV per day), so reaching those levels would
  take weeks.
- Item 7 (ADC enable pin): indirect evidence only, accepted by the owner on 2026-11-21.
- Not measured and not claimed: battery levels 2 and 3, the discharge profile, the sleep
  and refresh currents, and `FP_MIN_REFRESH_SPACING_S` (not set). They are carried to
  the battery follow-up and the energy-instrumentation model. The method for later is the telemetry that
  delivered frames send back (`battery_mv` at every wake, stored per device in
  `device_health`), plus one multimeter comparison on a reference frame; the pair
  4.12 V / 4098 mV is the recorded reference point.
- Open observation, not part of the closure: the 59.213 s draw of 2026-11-18 12:12 UTC,
  about 1 s short of the 60 s `BUSY_TIMEOUT_MS`, cause unknown. Raising the timeout would
  be a firmware decision for a new release and is not decided here.
