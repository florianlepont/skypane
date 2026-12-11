# Phase 75 bench checklist (plan 75-05)

Status: run on 2026-12-11 with the owner at the bench; all seven checks passed (details in `hardware/BRINGUP-LOG.md`).

No box in this file may be ticked by an automated agent. Only the owner ticks a box after observing the result on the bench unit, or asks the assistant to tick it from the evidence he pasted, and the Result and Date fields say which.

## Setup

- Bench unit: the EE04 (`seeed-ee04-7in3-spectra6`). Never the live frame.
- Bench server and keys: as in `hardware/SECOND-HARDWARE-BENCH-RUNBOOK.md` (bench server on port 8642, `--state-dir ~/skypane-bench/server-state`, throwaway bench key, `SKYPANE_SIM_HARDWARE=1`).
- Fault builds are dev-profile only and go to the bench unit only, by cable (`firmware/flash-second.sh`) or through a bench OTA schedule:

      SKYPANE_PROFILE=dev SKYPANE_BOARD=second SKYPANE_FAULT=<fault> ./firmware/build.sh

  with `<fault>` one of `panic`, `task_wdt`, `int_wdt`, `brownout_sim`, and `none` for the healthy build.
- Serial: `firmware/monitor.sh`. Every display request now logs `fp_diag: x-diag <value>`, the exact header value sent.
- Reading what the server stored (bench state directory, the unit's own `devices/<id>/` directory):

      sqlite3 ~/skypane-bench/server-state/devices/<id>/history.db \
        "SELECT ts, diag_crash_stage, diag_reset_reason, diag_reset_count, diag_heap_min, diag_psram_min, diag_wifi_reason, diag_wifi_channel, diag_panel_busy, diag_panel_driver FROM device_health ORDER BY ts DESC LIMIT 5;" \
        "SELECT ts, kind, code, value, extra FROM device_events ORDER BY ts DESC LIMIT 10;"

  The admin diagnostics card shows the same data if the companion runs against this state directory.

How a crash shows up: a fault build crashes on every wake right after Wi-Fi connects, before it checks in, so it can never report its own crash. The crash is stored in NVS on the boot after it (that boot logs `poll fail step=reset` and sleeps), and cable flashing does not touch the NVS partition (`flasher_args.json` writes the bootloader, the partition table, `ota_data` and the app only). So for C1 to C4: flash the fault build, wait for one crash and the `poll fail step=reset` line on serial, then flash the healthy build (`none`) by cable. Its first check-in carries `cs=<stage>;rr=<reason>` and the ring once; the next one carries `cs=none`.

## Checkpoints

### C1. Panic

- [x] Flash `panic`, wait for one crash and `poll fail step=reset`, then flash `none`.
  - Expected: an `x-diag` line with `cs=wifi;rr=4` and `rc` one higher than before; a `crash` row in `device_events` with code `wifi`, value 4; the ring (`fw=`) holds `reset:<n>`.
  - Result: Pass. `cs=wifi;rr=4;rc=2;...;fw=reset:1,reset:2` (two crashes, one after a RESET); `crash / wifi / 4` stored. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C2. Task watchdog

- [x] Same with `task_wdt` (the crash comes about 60 s after Wi-Fi connects).
  - Expected: `cs=wifi;rr=6`, a `crash` row with value 6.
  - Result: Pass. `cs=wifi;rr=6;rc=3`; `crash / wifi / 6` stored. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C3. Interrupt watchdog

- [x] Same with `int_wdt`.
  - Expected: `cs=wifi;rr=5`, a `crash` row with value 5.
  - Result: Pass. `cs=wifi;rr=5;rc=4`; `crash / wifi / 5` stored. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C4. Brownout (simulated)

- [x] Same with `brownout_sim`. It restarts after Wi-Fi connects and the next boot reads its reset reason as brownout (`SKYPANE-FAULT-INJECT brownout_sim reset reason 3 read as brownout` on serial).
  - Expected: `poll fail step=reset` on that boot; after flashing `none`, `cs=wifi;rr=9` on the first check-in and a `crash` row with value 9.
  - Not proven by this check (owner's choice of 2026-12-09, no lab supply): whether the RTC breadcrumb survives a real supply sag. If it does not, a real brownout reports `cs=none;rr=9`, which still names the cause.
  - Result: Pass. Serial showed the brownout_sim line and `poll fail step=reset`; `cs=wifi;rr=9;rc=5`; `crash / wifi / 9` stored. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C5. Report cleared after delivery

- [x] Keep the healthy build running after C4.
  - Expected: after the check-in that carried the crash and the ring, the next one carries `cs=none;rr=8` (or the boot's own reason) and no `fw=`; `diag_heap_min` and `diag_psram_min` appear from the second wake on.
  - Result: Pass. RESET wake `cs=none;rr=1`, no `fw=`; next deep-sleep wake `rr=8;hi=154771;hp=8385616`. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C6. Wi-Fi failure

- [x] With the healthy build, switch the access point off for two or three wakes, then back on.
  - Expected: those wakes log `poll fail step=wifi`; the first check-in after carries a `wr=` reason (for example 201 no-ap-found or 200 beacon-timeout), `ch=` the channel, and `fw=wifi:1,wifi:2...`; the next check-in carries `wr=0` and no `fw=`.
  - Result: Pass with one failed wake (back-off 300 s, access point back before the next wake). `wr=201;ch=11;fw=wifi:1`, then `wr=0` and no `fw=`. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

### C7. Header capture, both hardware types

- [x] Copy five `x-diag` lines from the EE04 serial log, from C1 to C6, into `hardware/logs/phase75-xdiag-ee04.txt`. If the owner wants the EE02 type covered on the bench too, capture the same from an EE02-profile build on a spare board. Otherwise the live frame's first check-ins after the release (plan 75-06) are its capture.
  - Expected: every line holds only `v cs rr rc hi hp wr ch pb pd fw` keys with numbers or step tokens; no network name, no access-point address, no password, no IP, no location. The server parser drops any header that breaks this grammar, and `diag_dropped` stays 0.
  - Result: Pass for the EE04: eight values in `hardware/logs/xdiag-bench-ee04-2026-12-11.txt`, all parse, keys and values as expected, no `diag_dropped`. EE02 left to the live frame's first check-ins after the release. Ticked by the assistant at the owner's request (2026-12-11), from the session evidence.
  - Date: 2026-12-11

## After the session

Record the results in `hardware/BRINGUP-LOG.md` (session "Phase 75 bench") and write `75-05-SUMMARY.md`. A failed checkpoint goes back to the firmware before plan 75-06.
