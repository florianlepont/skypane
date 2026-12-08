# Phase 75 research: firmware release 1 (frame observability)

Date: 2026-12-08. Read against `main` at `665e659`. Builds on the milestone
research (`../../research/STACK.md`, `ARCHITECTURE.md`, `PITFALLS.md`,
`SUMMARY.md` items 9, 10, 13, 14, 15, 16) and on what Phase 72 already ships.

## What already exists (no work needed, only reuse)

- **Server grammar, frozen by Phase 72.** `server/diag_report.py` defines
  `X-Diag`: `v`, then the keys of `FIELDS` in order (`cs` crash stage token,
  `rr` reset reason, `rc` reset count, `hi` internal heap minimum, `hp` PSRAM
  minimum, `wr` Wi-Fi reason, `ch` channel, `pb` panel busy count, `pd` panel
  driver fault), then `fw` (ring of at most 4 failed wakes, `step:backoff`).
  Cap `DIAG_MAX_BYTES = 256`, closed vocabularies `STAGE_TOKENS` and
  `STEP_TOKENS`. Phase 75 writes the firmware side of this contract; it does
  not change the grammar. **There is no program-counter key**: capturing a PC
  would need a grammar change on the server (new key, new deploy) as well as
  the private-header wrap. This weighs for the breadcrumb-only option.
- **Agreement test.** `server/test_diag_firmware_agreement.py` carries a
  reference C formatter and says "when the firmware has its own formatter
  file, that file is compiled instead". Phase 75 swaps the reference for
  `firmware/main/diag_format.c` (pure, host-compilable) and keeps the
  assertions.
- **Patterns to copy.** `wake_record.c` / `wake_telemetry.c`: an RTC record
  with magic and checksum, a pure formatter with clamps, `FP_WAKE_STATS_MAX_LEN`
  mirrored by the server. `reset_reason.c`: pure classifier of
  `esp_reset_reason_t`, compile-time asserted against IDF. `wifi_hint.c`:
  channel of the last good join already kept in RTC memory (channel only,
  never the BSSID in a header).
- **Fault injection.** `CONFIG_SKYPANE_FAULT_INJECT_{PANIC,TASK_WDT,INT_WDT,
  SLOW_WAKE,NVS}` in `firmware/main/Kconfig.projbuild` and `fault_inject.c`.
  **No brownout choice exists**, and a brownout cannot be faked in software
  (the reset reason comes from the hardware). Success criterion 1 needs a
  brownout on the bench: plan a bench power-supply sag (lab supply below the
  detector threshold, then back up) on the EE04 or a spare board, recorded in
  `hardware/BRINGUP-LOG.md`.
- **Header path.** `api_client.c` sets every device header in one place
  (`X-Wake-Stats` at line ~302, deleted again at ~86 on retry). `X-Diag` goes
  next to it, with the same delete-on-retry handling.

## Crash cause (open decision 1)

- `esp_reset_reason()` is reliable for panic (4), interrupt watchdog (5),
  task watchdog (6), brownout (9) on the ESP32-S3; IDF stores the hint itself.
- A stage breadcrumb (`STAGE_TOKENS`: `boot`, `wifi`, `http`, ..., `ota`) is a
  `RTC_NOINIT_ATTR` struct with magic and checksum, written at each stage entry
  and at the existing `fp_wake_checkpoint()` calls in `state_machine.c`. It
  costs a few RTC stores per wake, no flash write.
- **RTC_NOINIT survival.** Official docs (IDF 5.3.1 memory types) only promise
  survival across deep sleep. Forum reports and Espressif staff: it survives a
  software reset, a panic and watchdog resets (CPU/digital reset, RTC domain
  powered), and is garbage after power loss or a hardware reset. Brownout is
  not documented: treat the record as possibly invalid after a brownout, which
  the checksum handles (the frame then sends `rr=9` with `cs=none`). Verify all
  four cases on the bench. [M]
- `--wrap=esp_panic_handler` (PC capture): private header
  `esp_private/panic_internal.h`, tied to IDF 5.3.1 which reaches end of life
  around early 2027; needs the `.elf` kept per release (CI does not keep it
  today) and a server grammar change. Not needed for "why did it crash" at the
  granularity the log contract already uses.
- Reset count `rc`: NVS counter incremented only on an abnormal boot (rare,
  negligible wear), reset on the next clean wake report acknowledged by the
  server, or kept monotonic; settle at planning.

## Failed-wake ring (open decision 2)

- Content per entry: step token from `step_for()` plus `backoff_n` (already in
  NVS as `FP_NVS_BACKOFF_N`). At most 8 kept, newest 4 sent.
- **NVS**: survives power loss and brownout; one write per *failed* wake only,
  from normal task context (never from the panic path). Wear is negligible on
  the failure path. New key in `nvs_schema.h`, golden updated in
  `firmware/tests/check_nvs_golden.sh`; existing key names unchanged.
- RTC: free to write, but lost exactly when the most interesting failures
  happen (battery pulled, brownout).
- Clearing: once a wake succeeds and the server accepted the header (HTTP 200
  on the display request), the ring is cleared, one write.

## Heap, Wi-Fi, panel

- Heap: `heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL)` and
  `(MALLOC_CAP_SPIRAM)`, read just before the request is built (that wake's
  low-water so far) and kept in RTC for the next wake, so the reported figure
  covers the download and the draw of the previous wake.
- Wi-Fi reason: the `reason` field of `WIFI_EVENT_STA_DISCONNECTED` in
  `wifi.c`, last one of the wake, kept in RTC and sent at the next successful
  check-in. Channel: `wifi_ap_record_t.primary` (already read for the hint).
  Never `ssid` or `bssid`: the formatter takes no string parameter other than
  checked tokens (asserted by the agreement test).
- Panel: busy-timeout count from `panel_wait.c` (`pb`) and the driver fault
  code (`pd`) from the EE02 and EE04 drivers.

## Energy (open decision 3, DIAG-05)

- The header is under 256 bytes on a request that already carries
  `X-Wake-Stats` (192) and several others: a few hundred bytes more inside an
  existing TLS record, no new round trip. Expected awake-time effect: a few ms,
  below the noise of a 1.4 s check wake. The NVS write happens only on failed
  wakes. The real risk is not the header but any accidental extra work (an
  `esp_wifi_sta_get_ap_info` call in the wrong place, a flash write per wake).
- Method: Phase 47.1 (`hardware/WAKE-ENERGY.md`, `adsb-test`/logtools export):
  `awake_ms` and `wifi_ms` from `X-Wake-Stats`, p50 and p95, at least 48 h
  before and 48 h after on each frame, same interval. Baseline from 47.1-09:
  check wake about 1.4 s, redraw wake 33.5 s and 37.7 s.

## Release path

- First release through the Phase 73 policy: EE04 first, then the live frame,
  promoted to recommended only after both. Pause drill once (pause, see no
  offer, unpause).
- OTA slot gate: 90 percent of 0x250000 (`firmware.yml`); the added code is
  small, check the margin on the current image at planning.
- Must stay green: `X-Wake-Stats` v=1, NVS key names, `secret` partition,
  golden hashes, `stub-server/test_measured_fields_freeze.py` (Phase 72 D-07:
  `X-Diag` is added to the freeze file in this phase).

## Sources

- ESP-IDF v5.3.1 memory types (ESP32-S3): https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-guides/memory-types.html
- RTC_NOINIT across reboots: https://esp32.com/viewtopic.php?p=71096
- Memory retained on reset: https://esp32.com/viewtopic.php?p=149680
- ESP-IDF v5.3.1 `panic.c`: https://raw.githubusercontent.com/espressif/esp-idf/v5.3.1/components/esp_system/panic.c
