---
id: SEED-025
status: dormant
planted: 2026-12-16
planted_during: "v1.3, Phase 83 discussion (faster frame check-ins)"
trigger_when: "Milestone v1.5, set by the owner on 2026-12-16; surface it at /gsd-new-milestone. Not before the 2026-12-25 delivery."
target_milestone: v1.5
scope: large
---

# SEED-025: Stay connected in Wi-Fi light sleep for instant reactivity

## Why This Matters

The owner's main UX tension: a frame must not need charging often, yet it
must react fast enough that people never think it is broken. Today the frame
deep-sleeps between wakes (5 minutes; 30 s in Phase 83's reactive window) and
pays a full boot and Wi-Fi join each time: about 14 s awake at about 125 mA,
about 0.49 mAh per wake (`hardware/BATTERY-MODEL.md`), about 6 mA on average
at one wake every 5 minutes.

An ESP32-S3 that stays associated in automatic light sleep (DTIM wakes) is
reported at about 2.5 mA (Espressif figure quoted on esp32.com) to about 5 mA
(a user's PPK2 measurement on a bare S3 board). If the EE02/EE04 boards land
near those figures, staying connected would cost the same as or less than
today's cadence, while the server could push a change in seconds.

## Scope

- Measure first: a test firmware that stays connected in auto light sleep on
  the EE04, 24-48 h, battery trend from the existing logs, compared with the
  measured 5-minute cadence. Decide from the numbers.
- If it wins: firmware state machine for a connected mode (reconnect, router
  quirks, watchdog, memory over days), a server push channel (long-poll or
  similar with a keep-alive), quiet hours keep full deep sleep at night.
- Phase 83's reactive window would then be superseded.

## Sources

- https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/low-power-mode/low-power-mode-soc.html
- https://esp32.com/viewtopic.php?p=149809
