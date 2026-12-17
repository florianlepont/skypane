# firmware — Vendor Provenance

## Upstream

- **Repository:** https://github.com/flightportrait/frame
- **Pinned commit:** `ce3335fc5e566bcc6ccd29966ec39bf5c5318f12`
  (2026-07-30T21:34:28Z)
- **Licence:** Apache-2.0. Required attribution, copied verbatim from the
  upstream `NOTICE` file:
  ```
  FlightPortrait firmware
  Copyright (c) 2026 YODE PTE LTD
  ```
  Full licence text: https://github.com/flightportrait/frame/blob/ce3335fc5e566bcc6ccd29966ec39bf5c5318f12/LICENSE

## Licensing of this directory

All of `firmware/` is distributed under the Apache License 2.0 — a verbatim
copy of the upstream licence text is in [`LICENSE`](./LICENSE), and the
upstream `NOTICE` is reproduced in [`NOTICE`](./NOTICE). This satisfies the
four redistribution conditions of Apache-2.0 §4:

1. **Licence copy** — `firmware/LICENSE`.
2. **Modified files carry prominent notices** — every file marked "no" in
   the table below starts with a header naming both copyright holders and
   pointing back to this file for the list of changes.
3. **Upstream notices retained** — every vendored file keeps its original
   `SPDX-FileCopyrightText: 2026 YODE PTE LTD` line; verbatim files are
   byte-identical to the pinned commit.
4. **NOTICE** — `firmware/NOTICE`.

Files original to SkyPane (see "Original To This Repository" below) carry
`SPDX-FileCopyrightText: 2026 Florian Lepont` only. They are licensed under
Apache-2.0 as well, so the whole directory has one licence. The repository's
root AGPL-3.0 licence does **not** apply to `firmware/`.

This is a pin to an exact commit, not a branch. Picking up upstream changes
later means re-pinning deliberately: update the hash above, diff every
vendored file in the table below against the new commit, re-apply any local
changes it still needs, and re-run the host tests
(`firmware/tests/run_host_tests.sh`) before trusting the result.

## Vendored Files

| Local path | Upstream path | Verbatim? | Local changes |
|---|---|---|---|
| `main/backoff.c` | `main/backoff.c` | yes | none |
| `main/backoff.h` | `main/backoff.h` | yes | none |
| `main/api_base.c` | `main/api_base.c` | yes | none |
| `main/api_base.h` | `main/api_base.h` | yes | none |
| `tests/test_backoff.c` | `tests/test_backoff.c` | yes | none |
| `tests/test_api_base.c` | `tests/test_api_base.c` | yes | none |
| `partitions.csv` | `partitions.csv` | no | Added one partition, `secret` (NVS type, offset `0x13000`, size `0x3000`), in the existing free gap between `nvs_keys` and `factory`. Every other partition is byte-identical to upstream. |
| `sdkconfig.defaults` | `sdkconfig.defaults` | no | `CONFIG_FP_API_BASE` (upstream's compiled-in production URL) is removed outright, not merely repointed — `firmware/tests/check_production_config.sh` fails the build if this or any other orphan `CONFIG_FP_*` symbol reappears in this file. The API base is resolved at runtime from the device's provisioned `secret` NVS partition instead (`main/api_client.c`, `main/enrol_secret.c`). Bluetooth disabled (no BLE provisioning is compiled in; `firmware/provision.sh` writes credentials into that same partition instead). Hardening added: task-watchdog panic on a stuck main task, the PSRAM self-test removed from every wake, DHCP rejoin tuning, a two-root ISRG-only mbedtls certificate bundle (replacing the full default trust store), and best-effort TLS session tickets. OTA is on: `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`, `CONFIG_SECURE_SIGNED_APPS_NO_SECURE_BOOT=y` and `CONFIG_SECURE_SIGNED_ON_UPDATE_NO_SECURE_BOOT=y` (RSA-3072, no eFuse burned) — see `firmware/SIGNING.md` for the exact resolved Kconfig chain, the key-generation/backup/rotation procedure and why this is a bootloader rebuild, not something OTA can enable on its own. Everything else (ESP32-S3 target, OPI PSRAM settings, the 12 KiB `app_main` stack, the panel pin map) is untouched from upstream. |
| `CMakeLists.txt` | `CMakeLists.txt` | no | `project(flightportrait)` renamed to `project(skypane)`. `PROJECT_VER` no longer hardcoded — `firmware/build.sh` resolves `git describe --tags --always --dirty` on the host and passes it in, so every image reports the exact commit it was built from. |
| `main/epd13in3e.c` | `main/epd13in3e.c` | no | `epd_init`'s GPIO/SPI setup no longer calls `ESP_ERROR_CHECK`; each failure now returns `ESP_FAIL` through the function's own `esp_err_t` path, freeing the SPI bus first if it was already initialised. `epd_sleep` tracks which setup steps actually completed so it can never touch an uninitialised handle. `busy_wait()`'s poll loop and `send_half()`'s periodic yield feed the task watchdog. `epd_blit()` now checks its busy-wait timeout and returns `ESP_FAIL` instead of silently ignoring it. The 800 µs per-row pacing is unchanged — see "Operational notes" below for why. Two `esp_timer_get_time()` reads around the two `send_half()` calls, one static and an accessor `epd_spi_ms()` report the SPI transfer time; nothing else changed, enforced by `tests/check_panel_diff.sh`, with one exception: `epd_probe()`, a comment, one define (`PROBE_TIMEOUT_MS`) and one function appended at the end of the file. It powers the panel on, waits on the busy line, powers it off and waits again, with no refresh and no pixel written, so the first-start self-test can show that the panel answered (`epd_init` never waits on the busy line). The normal wake never calls it; the guard pins the block against `tests/fixtures/epd13in3e_probe_block.txt` and fails if any other file under `main/` but the self-test glue mentions it. |
| `main/epd13in3e.h` | `main/epd13in3e.h` | no | Declares `epd_spi_ms()` and `epd_probe()` (the panel contact probe described in the row of `main/epd13in3e.c`); the guard allows exactly these two added lines. |
| `main/panel.c` | `main/panel.c` | no | The refresh-spacing wait now light-sleeps (radio and panel both already down at this point) instead of busy-waiting the full duration. One added line, `#include "panel_driver.h"`, which selects the 7.3" driver at compile time (see "Second hardware driver" below); with the default configuration it defines nothing and the file compiles as before. `tests/check_panel_diff.sh` allows exactly that one include. |
| `main/panel.h` | `main/panel.h` | yes | none |
| `main/panel_guard.c` | `main/panel_guard.c` | yes | none |
| `main/panel_guard.h` | `main/panel_guard.h` | no | Doc comment only: the refresh-spacing guard's rationale was corrected to match the verified GDEP133C02 datasheet finding (no documented refresh-rate or endurance limit; refresh at least every 24 h). No declaration changed. |
| `tests/test_panel_guard.c` | `tests/test_panel_guard.c` | yes | none |
| `sdkconfig.ee02.defaults` | `sdkconfig.ee02.defaults` | no | Appended two SkyPane blocks after the upstream content, which is otherwise untouched: battery-sense pins and the bring-up LED pins/polarity. |
| `main/Kconfig.projbuild` | `main/Kconfig.projbuild` | no | Top-level menu renamed from "FlightPortrait" to "SkyPane". The API base Kconfig option is removed entirely, not defaulted to a placeholder — see the `sdkconfig.defaults` row above; the base URL is now a provisioned, runtime value, so no Kconfig prompt for it exists to misconfigure. Trimmed to the options this project actually compiles against: the hardware revision choice, the full 8-pin panel-pins menu, and the panel-timing menu. Removed the BLE-provisioning timeout and factory-prep options, since neither has any code behind it. Retained the button-controls menu (pin values are measured hardware fact from a real EE02 key-sweep) with a comment explaining why it stays without a compiled consumer yet. Added five project-specific options: an HTTP-allowed dev-only switch, the whole-wake budget in seconds (raised from 300 to 360 to cover an OTA wake's extra stages, then to 460 so a failed update can also re-fetch and redraw the picture in the same wake, see `main/wake_deadline.h`), the oldest release tag this device accepts over OTA (`SKYPANE_OTA_FLOOR_VERSION`, must match the server's own registry floor), TLS session persistence, and a bench-only fault-injection choice. Added the `FP_PANEL` choice (default `FP_PANEL_13IN3E`, alternative `FP_PANEL_7IN3E`) and `FP_PANEL_BUFFER_BYTES` (default 960000) in the Panel menu; with the defaults the only change to a resolved sdkconfig is those new symbols. |
| `main/wifi.c` | `main/wifi.c` | no | Credential source changed from NVS written by a BLE provisioning flow this project doesn't compile to NVS written by `firmware/provision.sh` over USB instead (`fp_device_creds_load`, `main/enrol_secret.c`) — the compiled image carries no credential of its own. Dropped the BLE-provisioning-adoption branch and the NVS-backed fast-connect helper, since this project's trimmed `nvs_schema.h` no longer defines those keys. Kept: the join/retry logic, the SNTP time sync (a TLS prerequisite after any power loss — the device has no RTC battery), RSSI read, and radio-off-before-sleep. The optional static-IP fallback is now a runtime branch on the loaded credentials' `has_static` flag rather than a compile-time macro set. Counts association attempts (`fp_wifi_attempts()`); the retry behaviour is unchanged. X-Diag (`diag_state.c`): the reason code of the last disconnect before an IP was obtained and the joined access point's primary channel are kept in RTC memory and read through `fp_wifi_last_reason()` / `fp_wifi_channel()`; the access-point record is now read after every join (only the channel is kept, the record is wiped), the channel hint still acts only behind its switch. Several networks: `fp_wifi_connect()` now joins in the order of `creds.h` `fp_net_plan()` (a setup-page candidate alone on the wake that tests it, else the last known-good setup-page network, then the `secret` network with its static-IP set), sharing the same join budget; a candidate that does not associate is erased; a later try goes back to DHCP only if an earlier one applied the static set, so a frame with only its `secret` network joins exactly as before. Returns `FP_ERR_NEEDS_SETUP` when there is no network at all. The channel hint is used only when the first network tried is the one it was learned on. `fp_wifi_attempts()` counts the attempts over every network tried. `fp_wifi_scan_summary()` (new): one blocking scan with no network configured for the first-start self-test; it returns the number of access points and the strongest signal, never reads or copies a network name, zeroes the scan records and stops the radio with `fp_wifi_stop()` so a later connect on the same wake starts clean. |
| `main/wifi.h` | `main/wifi.h` | no | Trimmed to the four functions the above still implements: `fp_wifi_platform_init`, `fp_wifi_connect`, `fp_wifi_rssi`, `fp_wifi_stop`. Removed the credential-store/-load and factory-reset declarations, since nothing compiled here calls them. Declares `fp_wifi_attempts()`. Declares `fp_wifi_joined_candidate()`, `fp_wifi_assoc_failed()` and `fp_wifi_network_changed()`. Declares `fp_wifi_scan_summary()`. |
| `main/api_client.c` | `main/api_client.c` | no | Trimmed to the three endpoints this project uses. Removed: upstream's own OTA partition-writing loop, pairing registration and signature computation, and the versioned target-blob (BYOS override) resolution chain. Base-URL resolution now reads the device's provisioned `secret` NVS partition (`fp_api_base_load`, the API base alone, so a frame whose network was entered on the setup page needs no Wi-Fi keys there) instead of resolving an NVS target blob or a compiled-in macro. Kept, with local re-implementations since upstream's validators aren't vendored: display-response field validation, the streamed download with SHA-256 + exact-byte-count verification before any buffer is returned to the caller, and the setup call's token-shape check. All four telemetry headers are now sent unconditionally on every request, rather than upstream's conditional RSSI header; the battery header reports a real measured value. Every inline validation rule was replaced by calls to the pure `validate.c` functions, and every failure is classified into a Log Line Contract step token instead of a single generic error. One shared `esp_http_client` handle is reused for every request of a wake — setup, display and a same-origin download share one TCP+TLS connection — with header hygiene between requests, a retry-once-on-stale-connection rule, and the download bounded by the whole-wake budget. `tls_session.c` best-effort persists the TLS session across deep sleep. NVS access goes through `nvs_util.c` instead of hand-rolled sequences. A 401/403 on an authenticated call now erases the stored bearer token so the next wake re-enrols with no reflash. Re-added, on top of what upstream had: the display response's optional `"firmware"` object is parsed into `fp_display_t.fw` field-by-field (`validate.c`'s `fp_fw_version_valid`/`fp_fw_size_parse` plus the existing hash/URL validators, the URL accepts plain http only when the dev-only `CONFIG_SKYPANE_ALLOW_HTTP` override is on, so a LAN bench server can offer an OTA image; a production image, where that override is off, still forces https), permissively — a missing, null or malformed offer never rejects the poll, only logs which field failed. The optional `"wifi_setup"` boolean (the site's "Change Wi-Fi" request) is read the same permissive way into `fp_display_t.wifi_setup`. `X-Ota-Result` is sent whenever an OTA outcome is pending (`ota.c`'s `fp_ota_result_pending`) and cleared only once a display response actually parses at 200. Wake telemetry: one `X-Wake-Stats` header (counters and durations only, built by `wake_telemetry.c` from the current wake and the previous wake's RTC record) is set on the display request only and deleted by `clear_request_headers()` with the other per-request headers; the first TLS connect time is kept in an accessor that outlives `fp_api_release()`. No request, retry or TLS setting changed. Image container wiring: the download buffer is `FP_IMAGE_BUF_BYTES` (960256 bytes, the raw image plus 256 bytes of header room), a body is accepted only when `fp_body_len_plausible` says its length is the raw size or a container length, the SHA-256 runs over every received byte (header included), and `fp_api_download` reports the received length and whether the transfer completed. The display request, and only that request, carries `X-Img-Fmt: 1` while the sticky `imgfmt_bad` flag is clear and `X-Hw-Type` (the `SKYPANE_HW_TYPE` Kconfig string, sent only when `fp_hw_type_valid` accepts it); both names are deleted in `clear_request_headers()`. A 401/403 on an authenticated call still erases the token, but no longer produces a NO CONNECTION screen (see `fault_screen.c`). The display request also carries `X-Diag` (built by `diag_format.c` from `fp_diag_snapshot()`), deleted in `clear_request_headers()` with the others; `fp_diag_delivered()` runs next to `fp_ota_result_clear()`, only after a 200 with a valid body. The value sent is also logged on serial (`fp_diag: x-diag ...`, outside the Log Line Contract) for the bench capture. |
| `main/api_client.h` | `main/api_client.h` | no | Trimmed to match: upstream's OTA partition-writing and pairing-ack fields, structs and functions are all removed, since they exist only to serve machinery this project doesn't compile. Added `fp_api_has_token()`, `fp_api_release()`, and error sentinels for every Log Line Contract step token an authenticated call can fail on. Re-added `fp_fw_offer_t` and `fp_display_t.fw` — the offer shape `ota.c`/`state_machine.c` consume, not upstream's own OTA fields (this project's offer wire format and validation are its own, see `main/ota_policy.h`). Added `fp_api_set_wake_current()` and `fp_api_first_connect_ms()` for the wake telemetry header and timing record. `fp_api_download` gained `body_len_out` and `complete_out`; `FP_IMAGE_BUF_BYTES` sizes the download buffer. |
| `main/ota.c` | `main/ota.c` | no | Upstream's OTA glue was removed at this project's initial vendoring (it had no OTA path until this phase) and is re-derived here from the pinned commit's call-site ordering — apply before the hash-skip, confirm-before-deep-sleep on the same wake, never deferred — rewritten onto `esp_https_ota_begin/perform/finish` instead of upstream's own hand-rolled `esp_http_client_read` loop into `esp_ota_write`. Adds what upstream never had: the downloaded image's descriptor is checked against the offer and the compiled-in version floor before a byte is written, a read-back SHA-256 of the written OTA slot is compared against the offer's hash, and `esp_https_ota_finish()` is the single commit point where `esp_ota_end()` verifies the signature (`CONFIG_SECURE_SIGNED_ON_UPDATE_NO_SECURE_BOOT`) and switches the boot partition — every earlier check can only abort, never switch. Every actual OTA decision (start/refuse, image verdict, boot classification, the confirm rule, result tokens) is a call into `main/ota_policy.c`, never re-derived here. |
| `main/ota.h` | `main/ota.h` | no | Upstream's own removed header, re-derived to declare this project's glue contract: `fp_ota_apply`, `fp_ota_boot_check`, `fp_ota_trial_pending`, `fp_ota_confirm_if_pending`, `fp_ota_record_result`, `fp_ota_mark_try`, `fp_ota_result_pending`/`fp_ota_result_clear`, `fp_ota_running_version` — the contract `main/state_machine.c` and `main/app_main.c` call. |
| `main/nvs_schema.h` | `main/nvs_schema.h` | no | Trimmed from roughly thirty keys (BLE provisioning, pairing, OTA tracking, shipping mode, QR state) to twelve: the bearer token, the last blitted image hash, the failure counter and the boot counter on the default `nvs` partition, plus the per-device enrolment secret and the seven provisioned device-credential keys (Wi-Fi SSID/password, API base, optional static-IP set) on their own dedicated `secret` partition (read-only from the application's side, so neither a factory-reset nor an application bug can erase the one copy of a device's credentials). Re-added two keys on the default `nvs` partition for this project's own OTA tracking (`ota_try`: the version currently being attempted; `ota_result`: the outcome still waiting to be reported over `X-Ota-Result`) — not upstream's own removed OTA-tracking keys, a fresh pair sized to this project's `ota.c`/`ota_policy.c`. A thirteenth key, `imgfmt_bad` (`FP_NVS_IMGFMT_BAD`), on the default `nvs` partition: a sticky flag set when an announced container fails the length gate, the hash or the reader; while it is set the frame stops announcing the container and receives the raw image. Only an NVS erase or a later release clears it. Two keys for the first-start self-test: `selftest_done` (`FP_NVS_SELFTEST_DONE`, an unsigned 8-bit value in the default namespace, set once after a run) and `selftest_req` (`FP_NVS_SELFTEST_REQUEST`, the string "1" in the `secret` partition, written by the frame preparation page and only read by the application). Both names are written into prepared frames and read by released firmware, so they are fixed. |
| `main/state_machine.c` | `main/state_machine.c` | no | Trimmed to the walking-skeleton path only: connect Wi-Fi, ensure a bearer token exists, poll the display endpoint, hash-skip or download+verify+blit, persist the hash only after a successful blit. Removed the signed re-pair branch, the remote-reset branch, the button-wake/QR branches, and the whole provisioning/repair/factory-reset surface. Preserved the deferred-vs-failed distinction and the ordering rule that the image hash is written only after a successful blit. Added whole-wake budget checkpoints at each stage boundary, a table mapping every failure to its Log Line Contract token, per-stage wall-clock timing, and a bench-only fault-injection call site compiled to nothing in production. Re-added an OTA branch, between the LED preference and the hash-skip so an offer lands even on a wake where the picture is unchanged: `fp_ota_decide()` skips a same-version offer, continues normally past a battery or floor refusal (recording the outcome, not a failure), and on a start draws the on-device UPDATING screen before downloading — a real `esp_restart()` into the trial image on success. A failed attempt records its result token, clears the try marker and then falls through into the normal image path in the same wake (hash check, download, blit, or the deferred draw), so the UPDATING screen is replaced by the current picture with no failure backoff; step token `ota` is returned only when the radio cannot be brought back for that fetch. Not upstream's own OTA-evaluation branch — this project's offer gating, UPDATING screen and result reporting are its own. Passes the current wake's values to the API client before the display request and copies the SPI transfer time and first TLS connect time into the timing record after the draw; no control-flow change. Image container wiring: after the radio is off and before `fp_panel_draw`, the downloaded body goes through `imgc_parse` (legacy raw or container, CRC-32 checked) and the panel is drawn from the validated payload pointer. A parse failure frees the buffer, sets `imgfmt_bad`, reports step `verify`, leaves the stored hash untouched and keeps the last image on the glass; a complete body rejected by the length gate or the hash after the container was announced sets the same flag (`fp_imgfmt_latch_bad`), a network failure never does. An `fp_diag` line reports the format, the reader status and the CRC time. X-Diag: the stage breadcrumb (`fp_diag_stage_set`) is set before Wi-Fi, enrolment, the display request, an OTA attempt, the download, the body check and the draw, and a draw that fails for a reason other than the panel guard records its error code (`fp_diag_note_panel_fault`). Wi-Fi setup: `FP_ERR_NEEDS_SETUP` maps to the step token `setup` (no NO CONNECTION screen, not an `X-Diag` step); on a wake that joined a setup-page candidate, a 200 from the display request commits it as the known-good network and any failure of enrolment or of the display request erases it. The display response's `wifi_setup` request is kept for `app_main.c` (`fp_poll_wifi_setup_requested()`). |
| `main/state_machine.h` | `main/state_machine.h` | no | Trimmed to the one function this project's `app_main.c` calls, `fp_poll_once()`. Added a `fail_step_out` parameter so the caller can emit the Log Line Contract's failure line without re-deriving the step token, and a `timing_out` parameter carrying five per-stage millisecond fields for the diagnostic wake-timing line. `fp_poll_timing_t` gained `boot_ms`, `wifi_attempts`, `spi_ms`, `tls_ms` and `seq` for the previous-wake record and the telemetry header. |
| `main/app_main.c` | `main/app_main.c` | no | Replaces upstream's BLE-provisioning dispatch, shipping-mode state machine, button actions, signed re-pair and factory-reset branches with the real wake dispatcher: init NVS, classify the wake reason, call `fp_poll_once()`, then either reset the failure counter and sleep for the server-supplied interval or back off on failure — every branch ends in `esp_deep_sleep_start()`. Added: nine compile-time assertions tying the local reset-reason mirror to the real ESP-IDF enum; the whole-wake budget timer and task watchdog armed before anything that could hang; an abnormal reset routes straight to a failure sleep before the radio starts; the battery is read before Wi-Fi; a diagnostic wake-timing line and a reset-reason line outside the frozen five-line contract; and, on the 2nd+ consecutive failure of an allow-listed step, a firmware-local NO CONNECTION hold screen drawn with zero server round-trip. The `poll fail step=…` contract line itself is byte-for-byte unchanged. Re-added, in this project's own shape rather than upstream's: `fp_ota_boot_check()` classifies the previous OTA attempt as early as NVS is usable, before the reset-reason failure exit, so a crash-induced rollback is recorded even on a wake that never reaches `fp_poll_once()`; `fp_ota_confirm_if_pending()` is the last call before the healthy path's `enter_deep_sleep()` — the rollback-safety ordering this whole phase exists to get right (see "Operational notes" below). Writes the previous-wake record into RTC memory at the single deep-sleep exit (`wake_record.c`, no flash write) and sets the wake's boot counter in the timing record. X-Diag: `fp_diag_boot()` runs first, `fp_diag_note_boot()` records the reset reason (and on an abnormal reset the crash record and counter) in the boot NVS session, `fail_and_sleep()` appends the failed step to the NVS ring, and `enter_deep_sleep()` keeps the heap low-water marks. Wi-Fi setup: a key held 5 s (`setup_key.c`) opens a user session before the poll; a failed poll feeds the setup gate (`setup_flow.c`: no network, association failure or other) and may open an automatic session, which keeps that failure's backoff when nothing is saved; a 200 resets the gate and, when it carries the site's `wifi_setup` request, a user session follows the healthy wake. A session that staged a network sleeps 2 s so the next, normal wake tests it. `enter_deep_sleep()` also keeps the gate's state in RTC memory and arms the setup key. First-start self-test: one call, `fp_selftest_run_if_first_start(boot_count)`, between the battery read and the wake checkpoint; a normal wake pays one integer compare in it (`selftest.c`), and `tests/check_selftest_normal_wake.sh` fails if the call moves or is repeated. Stay awake on USB (`CONFIG_SKYPANE_USB_HOLD_AWAKE`, on by default): `enter_deep_sleep()`, after the radio and panel are down, waits awake with the LED lit while `usb_serial_jtag_is_connected()` sees a host, so the serial port stays up for flashing; it still ends in deep sleep, for what is left of the planned interval when the host goes or for 1 s when the interval has run out (`usb_hold.c`). A charger or power bank sends no start-of-frame packets, so a frame on battery or on a charger sleeps as before. |
| `main/Kconfig.projbuild` (hardware key) | `main/Kconfig.projbuild` | no | Added `SKYPANE_HW_TYPE`, the hardware key sent as `X-Hw-Type` on the display request, default `xiao-ee02-13in3-spectra6`. `firmware/tests/check_hw_type_key.sh` fails CI if the default drifts from the server's registry key in `server/hardware.py`. |
| `sdkconfig.ee02.defaults` (hardware key) | `sdkconfig.ee02.defaults` | no | Sets `CONFIG_SKYPANE_HW_TYPE="xiao-ee02-13in3-spectra6"` for the EE02 build. |
| `main/validate.c` / `main/validate.h` (image gates) | none (original, see below) | no | Four pure gates added: `fp_body_len_plausible` (raw size or container length within the 960256-byte buffer), `fp_hw_type_valid` (header grammar), `fp_imgfmt_announce` (announce only while the sticky flag is clear) and `fp_imgfmt_latch_bad` (latch only on a complete, rejected, announced body). |
| `main/fault_screen.c` / `main/fault_screen.h` (allow-list) | none (original, see below) | no | The NO CONNECTION allow-list no longer contains `auth` and `enrol`: a refused token or enrolment keeps the last image and backs off (300 s up to 3600 s over the failure sequence, reset by one success) instead of drawing the screen. |
| `main/image_container.c` (CRC) | none (original, see below) | no | `imgc_crc32` is table-driven (256-entry table built once) instead of bitwise, so checking a 960000-byte payload fits the wake budget; a host test compares it against the bitwise reference. |

## Other Third-Party Files

Files from a project other than FlightPortrait, kept byte for byte and
under their own licence; the Apache-2.0 licence of this directory does not
replace theirs.

### `main/qrcodegen.c` / `main/qrcodegen.h`

- **Upstream:** QR Code generator library (C), version 1.8.0, Project
  Nayuki, https://github.com/nayuki/QR-Code-generator, tag `v1.8.0`, files
  `c/qrcodegen.c` and `c/qrcodegen.h`. The same version as the Python
  encoder in `server/vendor/qrcodegen.py`, so the setup screen's QR code
  can be compared module for module with the server's.
- **Licence:** MIT, Copyright (c) Project Nayuki. The permission notice is
  the header of each file; it is repeated in `NOTICE`.
- **Local modification:** none.
- **Use:** the setup screen's join QR code
  (`main/setup_screen.c`), versions 1 to 4 only.

| File | Bytes | SHA-256 |
|------|-------|---------|
| `main/qrcodegen.c` | 41771 | `300eff07ee25baaa7578f20284411638154716379437391e7e689c0e6ce81403` |
| `main/qrcodegen.h` | 17866 | `e82df4bff37d18b5863b9e7486fe6bda1b6cda8c3b9ecebfec473907265cb589` |

`server/test_setup_screen_agreement.py` checks both hashes.

### `main/dns_server.c` / `main/dns_server.h`

- **Upstream:** ESP-IDF v5.3.1,
  `examples/protocols/http_server/captive_portal/components/dns_server/`
  (`dns_server.c`, `include/dns_server.h`): the wildcard DNS of the
  captive-portal example, which answers every A query with the access
  point's address so a phone's connectivity check reaches the setup page.
- **Licence:** Unlicense OR CC0-1.0, Copyright Espressif Systems; no notice
  is required.
- **Upstream hashes:** `dns_server.c` `3518fb31750735e0b1e74fd423b96eeed53fa98c9757e38af43328445919a001`,
  `dns_server.h` `8d5ce968858b3331feec73fd088eebb9734c06f5013847886ba5c16e7301a9a3`
  (the header differs only by `dns_server_set_upstream`).
- **Local modifications:** the reply is built by
  `main/dns_reply.c` (original to this repository, host-tested by
  `tests/test_dns_reply.c`) instead of upstream's `parse_dns_request`.
  Upstream announced one answer per question but wrote one only for A
  questions, so an AAAA or HTTPS question (which iPhones send next to the
  A one) got a record of leftover bytes, and it copied the query's EDNS
  record in front of its answers; iOS read such replies as a broken
  network and never opened the setup page by itself. Now A questions get
  the access point's address, other types get no data and no error, the
  answers follow the questions directly, and the question name is parsed
  within the received request (a label past its end, a label over 63 bytes
  or a compression pointer is refused). At most four questions; receive
  buffer 300 bytes; TTL 60 s. The tag is `fp_dns`; each question is logged
  at info level (name and type only) during a setup window.
  `dns_server_set_upstream` (declared in the header) switches the server
  to a relay: each query goes to that server (the frame's home network's
  DNS) and the answer with the same id comes back unchanged, within
  1.5 s, up to 1500 bytes. A first setup turns it on once the frame has
  joined, so the phone reaches the Internet through the frame.
- **Use:** `main/wifi_setup.c`, during a setup window only.

## Original To This Repository

Files in `firmware/` that are not vendored from upstream at all:

- `build.sh` — containerised `espressif/idf:v5.3.1` build invocation.
  Resolves `git describe --tags --always --dirty` on the host (the
  container has no `.git` bind-mounted) and passes it in as
  `-DPROJECT_VER`; supports a dev build profile
  (`SKYPANE_PROFILE=dev`, layers `sdkconfig.dev.defaults`) and a
  bench-only fault-injection selector, refused outside the dev profile;
  every build wipes the local `sdkconfig` first so a stale file can
  never carry a dev/fault option into a production image. A release
  mode (`SKYPANE_RELEASE_TAG`) reports the tag itself, exact, as
  `PROJECT_VER` instead of `git describe`'s output — validated before
  Docker even starts (a clean, tagged `HEAD`) so a release image can
  never carry a `-dirty`/ahead-of-tag suffix; `SKYPANE_VERSION_LABEL`
  covers the separate bench-image case. `SKYPANE_BOARD=second` selects
  `sdkconfig.second.defaults` and the `build-second*` directories; the
  default (`ee02`) resolves to the same defaults and directories as before. See `firmware/SIGNING.md` for
  the signing step this feeds into (CI-only, never local).
- `tests/run_host_tests.sh` — discovers every `test_<name>.c` in
  `tests/` by naming convention (compiling it against the matching
  `main/<name>.c`) and runs it with the system `cc`; a suite whose
  `main/<name>.c` counterpart is missing fails loudly, and a test
  needing more than its one matching implementation file names the
  extras in a `HOST_TEST_DEPS:` comment.
- `main/image_container.[ch]` — pure-C reader for the image container the
  server sends (magic, version, panel dimensions, lengths, CRC-32), plus
  the legacy raw form. It is linked into the shipped binary and called by
  `main/state_machine.c` after the download and before the panel draw
  (`imgc_parse`); a failure sets the sticky `imgfmt_bad` flag and keeps the
  last image on the glass. The CRC-32 is table-driven.
- `tests/test_image_container.c` — host test running the reader over the
  shared fixtures, the CRC-32 check value, full-size panel sizes and
  hostile buffers; needs `FIXTURE_DIR`, which `run_host_tests.sh` exports.
- `tests/fixtures/image_container/` — golden container fixtures and
  manifest shared with the server's Python decoder tests.
- `.gitignore` — this repository's own ignore rules.
- `main/CMakeLists.txt` — this project's own component registration,
  using `SRC_DIRS "."` so every new `main/*.c` file compiles into the
  image automatically on a CMake reconfigure.
- `main/creds.h` / `main/creds.c` — pure (no ESP-IDF, no I/O,
  host-compilable) validators for the Wi-Fi SSID/password, a dotted-quad
  IPv4 address, and the all-or-nothing static-IP set, plus the order in
  which a wake tries its networks (`fp_net_plan`); `main/enrol_secret.c`
  calls these, it does not re-derive the rules itself.
- `main/battery_math.h` / `main/battery_math.c` — a pure, saturating
  divider-ratio conversion and sample-averaging helper (no I/O, no
  ESP-IDF headers, host-compilable with plain `cc`).
- `main/battery.h` / `main/battery.c` — the ESP-IDF `adc_oneshot`/
  `adc_cali` module that enables the EE02 driver board's factory
  battery-sense divider, takes several calibrated ADC1 samples per wake
  and averages them, and releases the ADC unit/calibration handle/
  enable line on every path. `fp_battery_sample_mv()` adds one uncached
  reading, with its own set-up and tear-down, for the first-start
  self-test's spread check; the cached per-wake value is unchanged.
- `main/led.h` / `main/led.c` — drives the EE02 board's built-in
  diagnostic LED, gated by the server's `led_enabled` flag; a bring-up
  and reflash aid, not a shipped indicator.
- `main/validate.h` / `main/validate.c` — pure (no ESP-IDF, no I/O,
  host-compilable) validators for every display-response field, the
  download size/SHA verdict, the SHA-256-to-hex render, and an
  HTTP-status classifier. Also validates the firmware offer's own
  version and size fields (`fp_fw_version_valid`, `fp_fw_size_parse`) —
  the sha256/URL fields reuse the existing hash/URL validators.
  `fp_wifi_setup_resolve` reads the optional `wifi_setup` field: only an
  explicit `true` counts.
- `main/ota_policy.h` / `main/ota_policy.c` — pure (no ESP-IDF, no I/O,
  host-compilable) decisions for every OTA choice the device makes:
  offered-version parsing and floor comparison, the start/skip/refuse
  decision (`fp_ota_decide`), the downloaded image's descriptor check
  against the offer and floor (`fp_ota_image_check`), post-restart
  boot-outcome classification (`fp_ota_boot_classify`), the confirm
  rule (`fp_ota_should_confirm`), what a failed attempt does to the rest
  of the wake (`fp_ota_after_failure`: carry on with the normal poll
  when the radio is up), and the result token/format the device
  reports. `main/ota.c` and `main/state_machine.c` call these,
  they do not re-derive any of the rules themselves.
- `main/reset_reason.h` / `main/reset_reason.c` — a pure mirror of
  `esp_reset_reason_t` (asserted equal to the real enum at compile
  time) with an abnormal/healthy split and the Log Line Contract's
  honest `wake reason=` token.
- `main/wake_deadline.h` / `main/wake_deadline.c` — pure deadline
  arithmetic (elapsed-vs-budget expiry, light-sleep slice sizing) plus
  two macros deriving the worst-case legitimate wake length — a normal
  wake and an OTA wake (the longest one being a failed update that then
  re-fetches and redraws the picture), alternatives to each other, never
  stacked in the same wake — from the timeouts already coded elsewhere, so the
  numbers cannot silently drift apart.
- `main/sleep_decision.h` / `main/sleep_decision.c` — the sleep-plan
  decision extracted from `app_main.c` into one pure, tested function
  (failure → backoff; success → server `sleep_s`; deferred → panel wait
  plus a small margin; a zero server `sleep_s` is always treated as a
  failure).
- `main/nvs_boot.h` / `main/nvs_boot.c` — the boot-time NVS decision
  extracted into pure, tested functions: erase and retry once only on
  the two partition-layout error codes, treat every other failure as
  unusable, and sleep a fixed interval with the radio off instead of
  aborting.
- `main/wake_guard.h` / `main/wake_guard.c` — the `esp_timer` +
  `esp_task_wdt` glue arming the whole-wake budget timer and the task
  watchdog together; the budget timer's own callback only sets a flag,
  and every side effect happens later, in the main task, at a
  checkpoint the caller has chosen because it is safe to sleep there.
  Two `_Static_assert`s fail the build if the configured wake budget
  ever shrinks below either worst case (normal wake or OTA wake).
  `fp_wake_guard_rearm()` restarts the budget for a setup session
  (`FP_WAKE_SETUP_BUDGET_S` in `main/wake_deadline.h`, tested by
  `tests/test_wake_deadline.c` on both panels).
- `main/wake_telemetry.h` / `main/wake_telemetry.c` — new files of this
  project, not derived from upstream: the pure formatter of the
  `X-Wake-Stats` header value (clamped to the server's bounds) and the
  checksummed previous-wake record, tested on the host
  (`tests/test_wake_telemetry.c`).
- `main/diag_format.h` / `main/diag_format.c` — new files of this
  project, not derived from upstream: the pure formatter of the `X-Diag`
  header value (counters and codes in the server's grammar, clamped to its
  bounds, tokens only from closed vocabularies), tested on the host
  (`tests/test_diag_format.c`) and against the server parser
  (`server/test_diag_firmware_agreement.py`).
- `main/diag_ring.h` / `main/diag_ring.c` — new files of this project:
  the pure storage formats behind `X-Diag`, the versioned, CRC-checked
  failed-wake ring blob kept in NVS and the checksummed stage breadcrumb
  kept in RTC memory, tested on the host (`tests/test_diag_ring.c`).
- `main/diag_state.h` / `main/diag_state.c` — new files of this project:
  the ESP-IDF glue for the above, the `RTC_NOINIT_ATTR` breadcrumb that
  outlives a panic or watchdog reset, the abnormal-reset counter
  (`diag_rst_n`), the last unreported crash (`diag_crash`) and the ring
  (`diag_ring`) in the default NVS namespace, and the snapshot each display
  request's `X-Diag` is built from; flash is written only after an abnormal
  reset, a failed wake, or once to clear what a delivered report carried.
- `main/setup_screen.h` / `main/setup_screen.c` — new files of this
  project: the Wi-Fi setup screen drawn on the device (the fixed text as an
  ink mask on the shared dithered field, or on a solid red field once a
  password was refused, then the join QR code
  and the run-time characters), tested on the host
  (`tests/test_setup_screen.c`) and against the server's renderer
  (`server/test_setup_screen_agreement.py`). It also makes the session's
  passphrase (`fp_setup_pass_make`, rejection sampling over the alphabet).
- `main/setup_*_mask.h`, `main/setup_*_mask_800x480.h` (the Wi-Fi mark and
  the giant title, then the fallback block, the sentence, the refused title,
  the retry sentence and the hint's sentence in French and English, and
  the hint's picture of the frame's back in three masks: white pixels,
  black pixels with the letters C B A, and the red ring), `main/setup_screen_layout.h`,
  `main/setup_screen_layout_800x480.h` — generated by
  `tools/gen_fault_screen.py --setup-all` from
  `server/plane/render/giant/setup_screen.py`.
- `main/setup_masks.h` / `main/setup_masks.c` — new files of this project:
  the setup screens' masks by part and language, and the stamp that draws
  one in White or in any panel colour (`fp_setup_mask_stamp_ink`).
- `main/setup_window.h` / `main/setup_window.c` — new files of this
  project: the frame's visible window (the type's default until the server
  sends the calibrated one) and the in-place nearest-pixel fit of a whole
  screen into it, the same formula as the server's `fit_window()`.
- `main/setup_prefs.h` / `main/setup_prefs.c` — new files of this project:
  the language, window and refused flag of the setup screens, kept in NVS
  from the display response's optional `panel` object, written only on a
  change.
- `main/setup_gate.h` / `main/setup_gate.c` — new files of this project:
  the pure rule for when the frame may open its Wi-Fi setup access point
  on its own (no network at all, or association failures in a row, within
  a spacing and a total budget reset by a check-in) and the versioned,
  CRC-checked blob (`setup_auto`) it is kept in, tested on the host
  (`tests/test_setup_gate.c`).
- `main/wifi_overlay.h` / `main/wifi_overlay.c` — new files of this
  project: the only writer of the networks entered on the setup page, in
  the default NVS partition (`wifi_try`, the candidate; `wifi_ok`, the last
  network a check-in proved): stage, commit after a 200, drop after a
  failure. The `secret` partition stays read-only
  (`tests/check_secret_read_only.sh`).
- `main/setup_portal.h` / `main/setup_portal.c` / `main/setup_page.h` — new
  files of this project: the setup page the frame serves on its own access
  point (routing, query and form decoding, the checks of what was typed,
  and the HTML of the three steps in French or English, in the companion's
  look with icon paths copied from `companion/ui/base.py`), pure and
  tested on the host (`tests/test_setup_portal.c`). Every network name is
  escaped; the password never appears in a page.
- `main/wifi_setup.h` / `main/wifi_setup.c` — new files of this project:
  one setup session on the device. The screen is drawn with the radio off
  (passphrase from the hardware RNG with `bootloader_random_enable()`),
  then the panel is off while the WPA2 access point `SkyPane-XXXX` (the
  channel of the strongest network found by one scan, else 6, two
  stations at most), the wildcard DNS and the HTTP server run for the
  window. A saved network is staged through `wifi_overlay.c`, the done
  page gets 5 s to load, then everything stops and the passphrase is
  zeroed. No SSID or password is logged.
- `main/wizard_portal.h` / `main/wizard_portal.c` / `main/wizard_page.h` —
  new files of this project: the pages a frame prepared for the
  getting-started wizard serves on its access point before it has a
  network (Bienvenue, Votre Wi-Fi, Mot de passe, then the trial join's
  page: Connexion du cadre…, Le cadre est connecté with Continuer, or
  Mot de passe refusé with Réessayer), the `/status` answer and the
  Continuer link (companion origin + `/welcome?t=` + claim token), pure
  and tested on the host (`tests/test_wizard_portal.c`). The token is
  written into that one link only. `wifi_setup.c` runs the trial join
  with the access point kept up (`fp_wifi_trial_*` in `wifi.c`); once
  joined it shares the home network with the phone (lwIP NAPT and the DNS
  relay) so the online wizard opens in the same window, until the wizard
  sends the phone to `/fin`, 20 minutes pass, or the phone leaves.
- `main/portal_a320.webp` — the picture of the first page, embedded with
  `EMBED_FILES`: `server/assets/icons/illustrations/air-france.png`
  (provenance in that folder's `VENDOR.md`) scaled to 660 px wide, WebP
  quality 75.
- `main/welcome.h` / `main/welcome.c` / `main/welcome_gate.h` /
  `main/welcome_gate.c` / `main/welcome_screen.h` / `main/welcome_screen.c`
  and the `main/welcome_*_mask*.h` headers — new files of this project:
  the welcome screen a frame prepared for the wizard draws once, on its
  first power-on with no network (casing back, switch circled, one line,
  no QR code), then sleeps with no timer; the `welcome_shown` flag in the
  default NVS partition keeps it to once (`tests/test_welcome_gate.c`,
  `tests/test_welcome_screen.c`, `tests/check_welcome_order.sh`).
- `main/setup_hint.h` / `main/setup_hint.c` — new files of this project:
  the screen left after a setup window closed with nothing saved (the
  Wi-Fi mark, "hold A, B or C on the back for 3 seconds" in the frame's
  language, and the frame's back with its three keys ringed in red),
  the committed masks of `main/setup_masks.c` stamped on the shared
  dithered field and fitted into the visible window; tested on the host (`tests/test_setup_hint.c`) and
  against the server (`server/test_setup_hint_mask.py`). The NO
  CONNECTION screen leaves it in place.
- `main/setup_key.h` / `main/setup_key.c` — new files of this project: the
  setup keys (any of the three, A, B and C on the enclosure) as an EXT1
  active-low wake source with the RTC pull-ups held through sleep (left
  unarmed while one reads low), and the hold check at boot
  (`SKYPANE_SETUP_KEY_HOLD_MS`, 5 s from boot).
- `main/setup_flow.h` / `main/setup_flow.c` — new files of this project:
  the setup gate's state across wakes, in RTC memory between wakes and in
  NVS (`setup_auto`) only when a counter or the last window changes.
- `main/net_blob.h` / `main/net_blob.c` — new files of this project: the
  stored form of one such network, SSID and password in a single blob so a
  power cut can never pair a new SSID with an old password, tested on the
  host (`tests/test_net_blob.c`).
- `main/wake_record.h` / `main/wake_record.c` — new files of this
  project: the RTC-memory holder of the previous-wake record (survives
  deep sleep, never touches flash).
- `main/usb_hold.h` / `main/usb_hold.c` — new files of this project: the
  pure stay-awake-on-USB decision (keep waiting while a USB host is
  attached and the planned sleep has not run out, else sleep what is left,
  never less than 1 s), tested on the host (`tests/test_usb_hold.c`).
- `tests/check_panel_diff.sh` — fails the host test run if the panel
  driver and `panel.c` differ from the pre-instrumentation commit by
  anything but timer reads, the SPI time variable and its accessor, and the
  one allowed addition, the `epd_probe` block (pinned against
  `tests/fixtures/epd13in3e_probe_block.txt`, with its header declaration and
  a rule on which files may mention it).
- `main/selftest_format.h` / `main/selftest_format.c` — new files of this
  project, not derived from upstream: the pure decisions of the first-start
  self-test (the gate on the boot counter, the verdicts of the Wi-Fi,
  battery and display checks, the per-board constants and the exact lines
  printed on the USB console, built from integers and a closed vocabulary),
  tested on the host for both board profiles
  (`tests/test_selftest_format.c`) against a golden fixture shared with the
  page parser (`tests/fixtures/selftest_lines.txt`). The EE02 numbers are
  unmeasured defaults.
- `main/selftest.h` / `main/selftest.c` — new files of this project, not
  derived from upstream: the glue of the first-start self-test. The first
  statement of its one exported function returns unless the boot counter is
  1, so a normal wake pays one integer compare and does no flash read, ADC
  read, radio use or panel call for it; on boot 1, with the request key
  present and no done record, it takes the board's constants from
  `selftest_format.c`, reads a series of battery samples before the radio
  starts, scans for networks without reading a name, makes one panel
  contact, records the run and prints the block. The display check is the
  same on both boards and has two outcomes, ok or failed: on the 7.3-inch
  board the driver's init sends its init table, ends with power-on and waits
  on the busy line; on the 13.3-inch board the init writes its register
  sequence over a write-only bus and never waits on the busy line, so the
  probe added to that driver (power-on wait, power-off wait) is what makes
  the panel answer on that line. This file is the only caller of
  `epd_probe`. The printed lines are plain `printf` output outside the log
  contract (see "Diagnostic lines (outside the contract)"). The 13.3-inch
  probe and every constant of that board are unmeasured defaults, covered by
  host tests only. `tests/check_selftest_normal_wake.sh` keeps all of this
  structural.
- `main/nvs_util.h` / `main/nvs_util.c` — the one
  open→operate→commit(writes only)→close NVS helper set the whole
  project shares; none of its functions call `ESP_ERROR_CHECK` — an NVS
  failure degrades to an `esp_err_t` return, never a crash.
- `main/enrol_secret.h` / `main/enrol_secret.c` — read-only access to
  the per-device enrolment secret and every provisioned device
  credential (`fp_device_creds_load`: Wi-Fi SSID/password, API base,
  optional static-IP set) on the dedicated `secret` NVS partition —
  never writes or erases it, since that would destroy the one copy of
  the device's credentials. `fp_selftest_request_load()` reads the
  self-test request key from the same partition, read-only, and reads a
  missing key (a frame prepared before the self-test existed) as not
  requested.
- `main/fault_inject.h` / `main/fault_inject.c` — bench-only fault
  triggers (panic, task-watchdog hang, interrupt-watchdog spin, a
  past-budget slow wake, a failed NVS init, and a brownout simulation: a
  software restart whose next boot reads as `ESP_RST_BROWNOUT` once,
  since a real brownout cannot be caused from software) selected by a
  Kconfig choice; the whole
  translation unit, including its log marker string, compiles to
  nothing when the production-only `NONE` choice is selected — a
  finished-binary check greps for the marker and fails if found.
- `main/tls_session.h` / `main/tls_session.c` — best-effort TLS session
  persistence across deep sleep: serializes `esp_tls`'s session ticket
  into RTC memory via the public mbedtls save/load functions, reaching
  a private `tcp_transport` field through a struct mirror pinned to
  exactly ESP-IDF v5.3.1's layout — every public function is a no-op
  outside that exact pinned version, so a device on that path just pays
  a full handshake every wake.
- `tests/check_hw_type_key.sh` — fails when the `SKYPANE_HW_TYPE` default
  in `main/Kconfig.projbuild` differs from the hardware key in
  `server/hardware.py`; run in `.github/workflows/firmware.yml`.
- `tests/test_battery_math.c`, `tests/test_reset_reason.c`,
  `tests/test_wake_deadline.c`, `tests/test_sleep_decision.c`,
  `tests/test_nvs_boot.c`, `tests/test_validate.c`, `tests/test_creds.c`,
  `tests/test_ota_policy.c`
  — host tests for the modules above, discovered automatically by
  `run_host_tests.sh`'s naming convention.
- `provision.sh` — host script (Python `secrets` for random generation)
  that writes a per-device enrolment secret, the Wi-Fi SSID/password,
  the API base and the optional static-IP set into the device's
  dedicated `secret` NVS partition over USB — parsing the partition's
  offset/size from `partitions.csv` at runtime, building the NVS image
  inside the pinned container, writing only that partition's byte range
  with host `esptool`, verifying by read-back `cmp` — then prints the
  MAC and a hash of the secret, never the secret or the Wi-Fi password.
  `--dry-run <mac>` previews the same output with no hardware access.
- `sdkconfig.dev.defaults` — a dev-only sdkconfig overlay layered onto
  `sdkconfig.defaults` only under the dev build profile — currently one
  line, `CONFIG_SKYPANE_ALLOW_HTTP=y` — never referenced by the
  production build invocation.
- `main/certs/isrg-root-x1.pem` / `main/certs/isrg-root-x2.pem` — ISRG
  Root X1 and ISRG Root X2, the two roots the VPS's Let's Encrypt chain
  actually uses, downloaded from letsencrypt.org and
  fingerprint-verified against an independent second source — the sole
  contents of the custom mbedtls certificate bundle, replacing the full
  default trust store.
- `tests/check_production_config.sh` — two-mode checker: `static` (no
  Docker — checks the committed `sdkconfig.defaults`, `partitions.csv`
  and `main/certs/` before a build even runs) and `built <dir>` (checks
  a finished `idf.py build`'s generated sdkconfig and image — https
  only, no fault-injection marker in the binary, a real firmware
  version). Run in `.github/workflows/firmware.yml` before and after
  the build.
- `tests/check_log_contract.sh` — proves the five Log Line Contract
  format strings are still byte-identical in the C sources that emit
  them, and that every `poll fail step=` token the code can actually
  produce is documented in this file's Log Line Contract table below.
  Run in `.github/workflows/firmware.yml` before the build.
- `main/hold_screen.c` / `main/hold_screen.h` — pure C11, no ESP-IDF
  dependency: the one on-device integer Floyd-Steinberg dither-and-mask-
  stamp renderer shared by every hold screen drawn entirely in firmware
  (NO CONNECTION, UPDATING) — one field the server-rendered fallback
  screens use, stamped with each screen's own committed ink mask.
- `main/fault_screen.c` / `main/fault_screen.h` — the NO CONNECTION hold
  screen: a thin call into `hold_screen.c` with the committed
  `fault_screen_mask.h` mask, plus the allow-listed
  step/counter/already-shown gate deciding whether to draw at all.
  Wired into `main/app_main.c`'s failure path. The `auth` and `enrol`
  steps are deliberately not on the allow-list.
- `main/fault_screen_mask.h` — generated (never hand-edited — a server
  test proves it matches its generator byte-for-byte) 1-bpp ink mask of
  the server's own NO CONNECTION composition, produced by
  `tools/gen_fault_screen.py`.
- `main/updating_screen.c` / `main/updating_screen.h` — the UPDATING
  hold screen shown for the duration of every OTA attempt: a thin call
  into `hold_screen.c` with the committed `updating_screen_mask.h` mask.
- `main/updating_screen_mask.h` — generated (never hand-edited — a
  server test proves it matches its generator byte-for-byte) 1-bpp ink
  mask of the server's own UPDATING composition, produced by
  `tools/gen_fault_screen.py --screen updating`.
- `tools/gen_fault_screen.py` — renders the server's NO CONNECTION
  (default) or UPDATING (`--screen updating`) composition flat, extracts
  and packs the ink mask into `main/fault_screen_mask.h` /
  `main/updating_screen_mask.h`, and implements a Python port of
  `hold_screen.c`'s exact integer Floyd-Steinberg dither spec (one
  spec, two implementations) to produce a firmware-equivalent
  side-by-side preview PNG per screen.

- `main/panel_driver.h` — compile-time panel driver selection included by
  `main/panel.c`: with `CONFIG_FP_PANEL_13IN3E` (the default) it defines
  nothing; with `CONFIG_FP_PANEL_7IN3E` it maps the three driver calls
  `panel.c` makes onto `main/epd7in3e.c` and checks the configured frame
  size at compile time.
- `main/epd7in3e.h` / `main/epd7in3e.c` — single-controller 800x480
  Spectra 6 driver (see "Second hardware driver" below for provenance).
  The init command table, the pin validator and the 4-bit pixel packer
  are pure and host-tested; the SPI/GPIO layer is compiled only when
  `CONFIG_FP_PANEL_7IN3E` is set, so the default image carries none of it.
- `tests/test_epd7in3e.c` — host test of the pure parts above: packed
  size and nibble order, init table order and lengths, the resolution
  bytes, rejection of a wrong length, a short output buffer, null
  pointers and invalid colour codes (nothing written on rejection), and
  the pin validator.
- `main/panel_geometry.h` — pure-C width, height and packed byte count of
  the selected panel (1200x1600 by default, 800x480 under
  `CONFIG_FP_PANEL_7IN3E`), with compile-time checks against
  `CONFIG_FP_PANEL_BUFFER_BYTES`; the single source of the download size
  and the fault-screen canvas.
- `main/fault_screen_mask_800x480.h` / `main/updating_screen_mask_800x480.h`
  — generated (never hand-edited — a server test proves each matches its
  generator byte-for-byte) 1-bpp ink masks of the NO CONNECTION and
  UPDATING compositions at 800x480, produced by
  `tools/gen_fault_screen.py --panel 800x480` (add `--screen updating`
  for the second). Selected by `fault_screen.c` / `updating_screen.c`
  under `CONFIG_FP_PANEL_7IN3E`; the portrait masks are not linked then.
- `tools/gen_fault_screen.py --panel` — `1200x1600` (default, output
  unchanged) or `800x480`.
- `tests/test_panel_geometry.c` — host test of `panel_geometry.h` for both
  panel profiles (run through `HOST_TEST_PROFILES` in `run_host_tests.sh`).
- Changed shared files (compile-time selection only, identical object code
  for the default profile): `main/api_client.h`, `main/state_machine.c`,
  `main/app_main.c`, `main/fault_screen.[ch]`, `main/updating_screen.c`,
  `main/hold_screen.h`.
- `sdkconfig.second.defaults` — board profile of the second hardware type
  (Seeed XIAO ePaper EE04), layered on `sdkconfig.defaults` only; a
  source comment per pin; the signed-app lines are inherited, not copied.
- `flash-second.sh` — cable flash for the second hardware type: reads and
  prints the chip MAC before anything is written, refuses a port or MAC
  declared as the live frame's (`SKYPANE_LIVE_FRAME_PORT`,
  `SKYPANE_LIVE_FRAME_MAC`), needs the MAC typed back at a prompt, then
  verifies the image signature, writes and reads the app region back.
- `spike-7in3/` — the paper-spike trial of the same driver and its build
  scripts, kept as the evidence behind `hardware/SECOND-HARDWARE-SPIKE.md`;
  not part of any shipped image.
- `main/lever_arm.c` / `lever_arm.h` — the one day switch shared by the
  energy levers (Kconfig choice `SKYPANE_LEVER_ARM`, default "on every
  wake"). In the interleaved member the levers act only on odd UTC days
  and only when the clock is on or after 2026-01-01T00:00:00Z; an unset
  clock leaves them off. The pure decision is host-tested against
  `tests/fixtures/lever_arm/arm-cases.txt`, the same cases the analysis
  tool uses, which derives the arm from the server timestamp (no new
  header field or stats key). The device accessor reads the clock once per
  wake so every lever of that wake sees the same arm. No board defaults
  file sets the choice, and it has no effect while no lever switch is on.
- `main/wifi_hint.c` / `wifi_hint.h` — the channel-only Wi-Fi hint behind
  the Kconfig switch `SKYPANE_WIFI_CHANNEL_HINT` (default off; no board
  defaults file sets it). With it on, `main/wifi.c` records the channel of
  every good join in one RTC-memory record (a validity word and the channel
  byte, size asserted at compile time; no flash write, lost on power-on) and
  starts the next scan on that channel only on wakes the shared day switch
  allows (see `main/lever_arm.c`). A wrong channel costs only the driver's
  normal scan; a disconnect before the IP is obtained, or a failed join,
  forgets the channel. Nothing that identifies the network or its access
  point is stored, logged or sent, and no stats key is added. The static-IP
  code in `wifi.c` is untouched. The record rules are host-tested in
  `tests/test_wifi_hint.c`; the wiring is compiled in every build, with the
  switch constant making it a no-op while off, and the CI firmware build is
  its proof.
- `main/image_inflate.c` / `image_inflate.h` — the compressed image
  container reader behind the Kconfig switch `SKYPANE_IMAGE_V2` (default
  off; no board defaults file sets it). With it on, the frame announces
  container version 2 only on wakes the shared day switch allows (see
  `main/lever_arm.c`), accepts a body within the compressed length window,
  inflates it once the radio is off and checks the exact length and the
  CRC-32 before anything is drawn. The inflate is the ESP32-S3 ROM
  `tinfl_decompress` (declared in the IDF `miniz.h`), so no decompressor
  source is vendored; its state is allocated on the heap and the output goes
  to a second PSRAM buffer of exactly the panel size. The fail-closed
  sequence (allocate, inflate, length, CRC, free) is a pure function over
  injected operations, host-tested with failing allocators in
  `tests/test_image_inflate.c`; only the thin PSRAM and ROM operations are
  device-only, and the CI firmware build is their proof. A fully received
  version 2 body that fails any check sets the NVS flag `imgfmt2_bad` and the
  frame announces version 1 from the next wake on (one step down); the
  version 1 flag `imgfmt_bad` and the raw fallback are unchanged. The
  announce, the length window and the latch decisions are pure functions in
  `main/validate.c`.
- `main/busy_wait_plan.c` / `busy_wait_plan.h` and `main/panel_wait.c` /
  `panel_wait.h` — how the processor waits while the panel draws, behind the
  Kconfig choice `SKYPANE_PANEL_WAIT` with three members: poll (the default,
  today's behaviour), light sleep woken by the panel's BUSY line
  (`SKYPANE_PANEL_WAIT_LIGHT_SLEEP`) and a reduced CPU clock
  (`SKYPANE_PANEL_WAIT_REDUCED_CLOCK`). No board defaults file sets the
  choice. Both mechanisms are compiled into every build and the choice only
  selects which one runs. A mechanism acts only on wakes the shared day
  switch allows (see `main/lever_arm.c`), in slices of at most 20 seconds
  (the light-sleep slice of `main/wake_guard.h`, below the task watchdog)
  and never more than the time left before the driver's own busy timeout; the
  driver's own delay and timeout stay in force, the waited time is counted
  from what the slice reports, and the watchdog is fed around every slice
  (every tick for the reduced clock). The light-sleep slice wakes on the BUSY
  line at high level or on a timer cap and disables both wake sources again.
  The reduced-clock member is the only one that enables power management
  (it `select`s `PM_ENABLE`), because the clock can only be changed through
  it: each slice configures a maximum of the default CPU frequency and a
  minimum of 80 MHz, which keeps the APB clock at 80 MHz so timers, UART and
  SPI clocks do not change, with light sleep off, and configures the default
  frequency back before the driver continues. A build that selects it
  without power management, with `PM_DFS_INIT_AUTO` (scaling at boot) or with
  `FREERTOS_USE_TICKLESS_IDLE` fails with a compile error in `panel_wait.c`.
  If the clock change is refused the slice runs at full clock and the failure
  is logged once under the `fp_diag` tag. The decisions and the slice loop
  are pure and host-tested in `tests/test_busy_wait_plan.c` on both board
  profiles; the device operations are proven by the CI firmware build and,
  on the glass, by the bench check before any release. The 7.3" driver's
  wait loop spins in a ROM delay, so the idle task never runs during its
  refresh: following the owner's answer, the helper yields one tick there on
  the wakes the day switch allows, only together with a sleeping mechanism, so
  the default build waits exactly as before.
  It also counts busy waits that reached their driver's timeout (RTC
  memory, `fp_panel_wait_timeouts()`), sent as X-Diag `pb` and cleared once
  a report is delivered; the drivers themselves are unchanged.

## Deliberately Not Vendored

Upstream `main/` sources this project does not carry, and why:

- **BLE Security-2 provisioning** — this project talks only to a local
  server it controls; `firmware/provision.sh` writes credentials
  directly into the device's own `secret` NVS partition over USB
  instead, so the compiled image carries none of its own.
- **Runtime identity and pairing** — exists to support re-pairing a
  device against a changing cloud identity, which this project's fixed
  server target does not need.
- **QR display** — pulls in a component-registry dependency for a
  provisioning flow this project does not implement.
- **Button handler and view switching** — not yet wired up. The
  upstream `Kconfig.projbuild` controls block is nonetheless retained,
  so the hardware-verified EE02 key-to-GPIO mapping is not lost before
  it is needed.
- **Error-log ring** — persistent error-log draining to a `/log`
  endpoint is not one of this project's success criteria; the Log Line
  Contract covers its observability needs via the serial console
  instead.

## Panel drivers and the panel-diff gate

The tree carries two panel drivers behind one entry point, `fp_panel_draw`
in `main/panel.c`:

- `main/epd13in3e.c`: the 13.3" driver of the live board (Seeed XIAO ePaper
  EE02), derived from the FlightPortrait upstream. It is the default for
  every configuration.
- `main/epd7in3e.c`: the 7.3" driver of the second board, original to this
  repository (see "Second hardware driver" below). Selected only by
  `CONFIG_FP_PANEL_7IN3E`.

`firmware/tests/check_panel_diff.sh` pins all three files against a base
commit and checks both drivers:

- `main/epd13in3e.c` and `main/panel.c` against the last commit before the
  wake instrumentation. Their diff may add only timer reads, the
  `panel_driver.h` include that selects the driver, and, in `epd13in3e.c`
  only, the `panel_wait.h` include and one call of `fp_panel_wait_step` in
  `busy_wait`'s loop (matched as a whole line and required exactly once).
  Any removed line or other added line fails. The one other allowed addition
  is the panel contact probe: in `epd13in3e.c` the rule is applied with the
  probe block removed, and the block (a blank line, a comment starting
  `Panel contact probe`, the `PROBE_TIMEOUT_MS` define and `epd_probe`) must
  be found exactly once and equal `tests/fixtures/epd13in3e_probe_block.txt`
  line for line; `epd13in3e.h` may gain exactly the `epd_spi_ms` and
  `epd_probe` declaration lines; and no file under `main/` except
  `epd13in3e.c`, `epd13in3e.h` and the self-test glue (`selftest.c`) may
  mention `epd_probe`, so `panel.c`, `panel_driver.h` and the normal wake
  never call it. The probe's addition leaves `epd7in3e.c`, `panel.c` and
  `panel_driver.h` as they were.
- `main/epd7in3e.c` against the commit of the last published firmware
  release when the wait helper was added (the second base, overridable with
  `PANEL_DIFF_BASE_7IN3E` like `PANEL_DIFF_BASE`), with comments removed
  from both sides. Its code may differ only by the `panel_wait.h` include and
  one call of `fp_panel_wait_step` in `wait_ready`'s loop (matched as a whole
  line, exactly once); no code line may be removed or changed. Comments may
  change freely because they are not compared.

The register sequences, delays, SPI writes, sleep logic and power rails of
both drivers therefore stay exactly as they were. `sh check_panel_diff.sh
selftest` proves the check still bites: in a scratch worktree of `HEAD` that
is always removed, it checks that the untouched tree passes, then that a
changed register write and a removed code line each make the check fail in
each driver, and so do a changed probe block, a duplicated one, a call of the
probe inside `epd_blit`, a second declaration in the header and a mention of
the probe in `app_main.c` (nine mutations in all). `run_host_tests.sh` runs both the check and the selftest.

## Second hardware driver

`main/epd7in3e.c` drives the single-controller 7.3" E Ink Spectra 6 panel
(800x480, controller ED2208 according to Seeed) of the Seeed XIAO ePaper EE04.
It is **not** derived from the FlightPortrait upstream above.

- **Source of the init table:** Seeed_GFX2,
  `src/driver/epaper/Driver_ED2208.cpp`, `Driver_ED2208::init()`
  (https://github.com/Seeed-Studio/Seeed_GFX2), raw file read on branch
  `main` on 2026-11-01, sha256 `7350cf3dc95d7116...` (first 16 hex digits;
  re-read and matched on the day the driver was promoted). No commit SHA was
  readable (the GitHub API was denied), so the pin is branch name, date and
  hash of the file as fetched.
- **What was taken:** the command order, the data bytes of the 20 table
  entries and the register numbers of power-on, power-off, deep sleep, data
  start and refresh, re-typed by hand. No code was copied; the SPI/GPIO layer
  is written for ESP-IDF 5.3.1.
- **Licence of that source:** MIT, "Copyright (c) 2026 Seeed Studio" (file
  `LICENSE` of Seeed_GFX2, which begins "This library is original work by
  Seeed Studio."). The full notice is reproduced in the header of
  `main/epd7in3e.c`, as the licence requires for copied material, even though
  only constants were taken. MIT is compatible with the Apache-2.0 licence of
  this directory.
- **Cross-reference, not copied:** the Waveshare `EPD_7in3e.c`
  (https://github.com/waveshareteam/e-Paper, MIT-style permission notice in
  the file header) uses a shorter init for the same panel with some different
  values; both are listed in `hardware/SECOND-HARDWARE-SPIKE.md`. The
  Waveshare ESP32-S3-PhotoPainter repository has no licence file and nothing
  was taken from it.
- **Pins:** Seeed_GFX2 `src/board/configs/XIAO_ePaper_Board_Configs.h`
  (sha256 `6e28ce93004d8f24...`), as cited in the comments of
  `sdkconfig.second.defaults`. Facts about a board, not code.
- **Status:** compiled in the pinned container, never run against a panel.
  Selected only by `CONFIG_FP_PANEL_7IN3E` (set in
  `sdkconfig.second.defaults`); the default configuration and the EE02
  profile keep the 13.3" driver.

## Log Line Contract

Five fixed line shapes, emitted with the ESP log tag `skypane` from
`main/app_main.c` and `main/state_machine.c`. Their token spelling is a
**contract, not a style choice** — captured serial logs are read against
these exact shapes, and `firmware/tests/check_log_contract.sh` greps for
them on every push.

| When | Line shape |
|---|---|
| Every wake | `wake reason=<rtc\|power-on\|button\|other> boot_count=<n>` |
| Successful poll (refreshed, unchanged, or a deferred draw — deferred is never a failure) | `poll ok sleep_s=<n> hash_skip=<0\|1>` |
| Failed poll | `poll fail step=<wifi\|http\|status\|json\|download\|verify\|blit\|auth\|enrol\|secret\|config\|setup\|reset\|deadline\|nvs\|ota> backoff_n=<n> sleep_s=<n>` |
| Successful blit | `blit ok bytes=960000 sha256_ok=1` |
| Immediately before sleeping | `sleep enter sleep_s=<n>` |

The contract deliberately contains **no credential values** — not the
bearer token, not the Wi-Fi password, not the per-device enrolment
secret. A credential appearing in a captured log is a firmware logging
defect to fix, not merely something to redact before committing.

The full set of `poll fail step=` values a device can emit today, in the
exact spelling the code uses, is
`wifi|http|status|json|download|verify|blit|auth|enrol|secret|config|setup|reset|deadline|nvs|ota`
(16 values; `firmware/tests/check_log_contract.sh` proves every one the
code can actually produce is listed here). What each of the nine values
beyond the original `wifi`/`http`/`status` set means:

- **`auth`** — the server answered 401/403 on an authenticated call; the
  device erased its stored bearer token before sleeping and re-enrols on
  the next wake.
- **`enrol`** — the setup call was refused (401/403): the presented
  per-device secret was wrong, or this MAC is not registered on the
  server. The device's existing token, if any, is left untouched.
- **`secret`** — no valid enrolment secret was found in this device's
  dedicated `secret` NVS partition. This is a provisioning defect, not a
  transient failure: run `firmware/provision.sh` against the device.
- **`config`** — the compiled or dev-override API base URL was rejected
  by this build's scheme policy — most commonly, an `http://` base
  compiled into a production image, which requires `https://`.
- **`setup`** — the frame has no network to join: none was provisioned in
  its `secret` partition and none was entered on the setup page yet. No
  radio activity. Not an `X-Diag` step: it is never recorded in the
  failed-wake ring, since a frame in this state cannot report anyway.
- **`reset`** — the previous wake ended in a panic, a watchdog reset, a
  brownout, a power glitch or a CPU lockup instead of reaching deep sleep
  on its own; this wake backs off without the radio ever starting.
- **`deadline`** — the whole-wake budget expired before the poll
  finished — a hang the task watchdog either didn't catch or isn't the
  right mechanism for.
- **`nvs`** — NVS could not be brought up at boot. The failure counter
  lives in NVS, so this line always reads `backoff_n=0` and the device
  sleeps a fixed interval without the radio starting and without the NO
  CONNECTION screen. It is logged before the `wake reason=` line, which
  needs NVS for `boot_count`.
- **`ota`** — the second Wi-Fi join an update needs could not connect,
  and neither could the one retry that follows it. A failed update
  attempt on its own (download, size, hash, image/signature or version-
  floor check) no longer ends the wake: the result token is recorded and
  the try marker cleared, then the same wake carries on with its normal
  poll. The UPDATING screen has already written a sentinel image hash,
  so the hash check never skips and the current picture is fetched and
  redrawn (or deferred behind the panel guard's refresh spacing, as on
  any healthy wake). Consequences: the wake counts as healthy, so there
  is no failure backoff and the next attempt arrives at the normal wake
  cadence (the old 300/600/1200 s spacing between attempts is gone by
  design); the failure is still reported on the next poll and still
  counts toward the server's attempt limit; and `ota` now appears only
  when the picture itself could not be fetched because the radio never
  came back, where it counts toward the normal backoff like any other
  failure. Rejected alternatives: drawing the NO CONNECTION screen after
  a failed update (it tells the viewer the frame is offline, which is not
  what happened); a dedicated "update failed" screen (a new ~32 KB mask
  generated in the raqm container plus a new sentinel, for a state the
  next successful poll ends anyway). The companion Update page carries
  the specific outcome.

## Diagnostic lines (outside the contract)

None of the lines below are part of the frozen five-line contract above —
changing their shape does not break a hardware verification. They are
documented here so a captured serial log can still be read without
re-deriving what each tag means.

| Tag | Line shape | Meaning |
|---|---|---|
| `fp_boot` | `nvs unusable err=<name>` | NVS could not be brought up at boot; `<name>` is `esp_err_to_name()` of the failing call. Logged immediately before the `poll fail step=nvs` contract line. |
| `fp_boot` | `usb host attached, staying awake for up to <n> s` | A computer is attached over USB at the sleep exit: the frame waits awake with its LED lit instead of deep-sleeping, at most the planned sleep `<n>`. |
| `fp_boot` | `usb hold end waited_s=<n>` | The wait above ended (host gone, or the planned sleep ran out); the `sleep enter` line follows with what is left of the interval, at least 1 s. |
| `fp_boot` | `reset reason=<label>` | The classified reset reason, logged once per boot immediately after the `wake reason=` contract line and before the abnormal-reset backoff check runs. |
| `fp_diag` | `wake timing total_ms=<n> wifi_ms=<n> setup_ms=<n> display_ms=<n> download_ms=<n> draw_ms=<n>` | Per-stage wall-clock breakdown of the whole wake, logged immediately before every `sleep enter` line. A stage this wake never reached reads 0. |
| `fp_diag` | `image format=<container\|legacy> status=<n> crc_ms=<n> version=<0\|1\|2> inflate_ms=<n> psram_max_free=<bytes>` | The image body check, logged once per downloaded picture before the draw. `status` is the `imgc_status_t` of the parse (14 for a framed version 2 body), `crc_ms` the version 1 parse time, `version` the container version that was drawn (0 for the raw image), `inflate_ms` the whole version 2 decode (allocations, inflate, length, CRC; 0 otherwise) and `psram_max_free` the largest free PSRAM block while the download and decoded buffers are both held. |
| `fp_diag` | `v2 decode failed status=<n>` | A framed version 2 body failed its decode (`fp_v2_status_t`: 1 argument, 2 output allocation, 3 state allocation, 4 inflate or length, 5 CRC); the frame keeps the last image and announces version 1 from the next wake. |
| `fp_api` | `http connects=<n> first_connect_ms=<n> tls_offered=<0\|1> tls_saved_len=<n>` | Logged once per wake: how many real TCP+TLS connects this wake made (`1` means the keep-alive connection held for the whole wake), how long the first one took, and the saved-TLS-session offer/save state. |
| `fp_tls` | `offering a saved TLS session (<n> bytes)` | A session saved by a previous wake was handed to the transport before this wake's first connect (best effort — the server may still decline the resumption). |
| `fp_tls` | `TLS session saved (<n> bytes)` | This wake's TLS session was persisted to RTC memory for the next wake to offer. |
| `fp_batt` | `battery mv=<pack> pin_mv=<pin>` | The battery reading, taken before Wi-Fi starts: `pack` is the divider-converted pack voltage sent as `X-Battery-Mv`; `pin_mv` is the mean of several calibrated ADC samples. Distinct from `hardware/logtools.py`'s server-log `check-battery` token, so a device-console capture can never be confused for a server-log capture. |
| none (plain `printf`) | `SKYPANE-SELFTEST v1 <start\|wifi\|battery\|display\|end> ...` | The first-start self-test block (`main/selftest.c`, lines built by `main/selftest_format.c`): a start line, one line each for Wi-Fi (networks seen and strongest signal), battery (mean in millivolts) and display (ok, or fail with why=init, timeout or busy), and an end line, repeated every 2 s for about 12 s on the first start of a prepared frame only. Written without a log macro or tag so a log level cannot change it; it carries only integers and fixed words, never a network name, an address or a secret. Read by the frame preparation page, never answered: the frame prints and does not listen. |
| `fp_fault` | `SKYPANE-FAULT-INJECT <name>` | Bench-only: logged once when a fault-injection choice is selected. Compiled to nothing at all in a production build, the only build where the `NONE` choice is legal; a finished-binary check greps for this exact string and fails if present. |
| `fp_diag` | `fault screen drawn step=<step> backoff_n=<n>` | The NO CONNECTION hold screen was successfully blitted and the sentinel hash was written. |
| `fp_diag` | `fault screen deferred err=<name>` | The panel guard deferred the draw (not a failure) — the sentinel is deliberately NOT written, so the next failing wake retries. |
| `fp_diag` | `fault screen failed err=<name>` | The blit failed for any other reason — no sentinel written, no extra backoff change. |
| `fp_diag` | `fault screen skipped: no PSRAM` | The fault-screen framebuffer allocation failed — the fault screen is skipped for this wake and sleep proceeds normally. |
| `fp_ota` | `ota step=<begin\|desc\|download\|size\|hash\|finish> result=<ok\|fail> [err=<name>]` | One line per stage of `fp_ota_apply()`'s download-verify-switch sequence, in order — the finest-grained view of where an `ota`-step failure actually happened. |
| `fp_ota` | `ota boot outcome=<none\|trial\|rollback\|interrupted>` | `fp_ota_boot_check()`'s classification of the previous wake's OTA attempt, logged once per boot right after `fp_ota_boot_check()` runs. |
| `fp_ota` | `ota confirmed version=<v>` | `fp_ota_confirm_if_pending()` marked the running trial image valid, cancelling the bootloader's rollback, immediately before this same wake's deep sleep. |
| `skypane` | `ota refused reason=<battery\|floor>` | The device declined to start an offered update this wake (battery at or below the low-battery level, or the offered version is below the compiled-in floor) — not a failure, the normal poll continues. |
| `skypane` | `ota failed result=<token> continuing poll` | An update attempt failed (or its Wi-Fi join did) and the radio is up again: the result is recorded for the next poll and the wake carries on into the normal image path, replacing the UPDATING screen. No failure backoff. `<token>` is the reported result, e.g. `fail-hash`. |
| `skypane` | `ota switched version=<v> restarting` | `fp_ota_apply()` returned `ESP_OK`: the boot partition has switched to the offered image and the device is about to call `esp_restart()` into it — a real reboot, never a deep sleep. |
| `fp_api` | `ota offer ignored field=<name>` | The display response's `"firmware"` object was present but a field in it failed validation (`<name>` is the first field that failed) — the offer is treated as absent, never a rejected poll. |

The contract's own no-credential rule holds for every line above too: none
of them may ever carry a bearer token, a Wi-Fi password, or an enrolment
secret.

## Operational notes

- **The TLS trust store is ISRG-only, not the default mbedtls bundle.**
  `main/certs/isrg-root-x1.pem` and `isrg-root-x2.pem` are the only two
  roots compiled into the custom certificate bundle. This is deliberate
  (fewer roots, smaller image, no ambiguity about which CA a device
  trusts) but it is also a real operational risk: if Let's Encrypt ever
  moves the VPS's issuing chain to a root outside this pair, every
  already-flashed frame fails every TLS handshake from that point on.
  OTA is now the delivery channel for an updated CA bundle — the bundle
  is compiled into the app image, so a normal signed release carries a
  new `main/certs/` the same way it carries any other code change —
  but the device must still be reachable to install it: update
  `main/certs/` (re-verify the new root's fingerprint against two
  independent sources) and publish a release *before* rotating the
  VPS's issuing chain, never after, since a device already past the
  cutover cannot reach the VPS to fetch the fix. There is no separate
  CA-only update channel.
- **The 800 µs per-row busy-wait in `epd13in3e.c` is kept, not
  shortened.** The GDEP133C02 panel datasheet documents no per-row
  timing at all, so this project has no authoritative faster number to
  replace the vendor reference driver's value with; shortening it
  without a datasheet basis risks a corrupted or ghosted refresh that
  would only surface on real hardware, never in CI or a host test.
- **App rollback is on**
  (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`, `sdkconfig.defaults`,
  a bootloader rebuild flashed over USB once alongside the first
  signed image — see `firmware/SIGNING.md`). A downloaded image boots
  on trial (`ESP_OTA_IMG_PENDING_VERIFY`) and is confirmed valid only
  after its first successful poll, immediately before that same wake's
  deep sleep (`main/app_main.c`'s `fp_ota_confirm_if_pending()`); a
  crash, a watchdog reset, a brownout or a failed poll on the trial
  image instead leaves it unconfirmed, so the bootloader rolls back to
  the previous OTA slot on the very next boot. `factory` is never
  OTA-written and is the last-resort recovery image if both OTA slots
  are ever bad. Every release image is signed
  (`CONFIG_SECURE_SIGNED_ON_UPDATE_NO_SECURE_BOOT`, no eFuse burned);
  the device refuses an unsigned or wrongly-signed image before the
  boot partition is ever switched.

## Re-verification

Commands a future reader runs to confirm the vendored files still match the
pinned commit, and that the firmware still builds and its host tests still
pass:

```sh
# Confirm a vendored file is still byte-identical to the pinned commit
# (repeat per file in the "Verbatim? = yes" rows above):
curl -fsSL \
  https://raw.githubusercontent.com/flightportrait/frame/ce3335fc5e566bcc6ccd29966ec39bf5c5318f12/main/backoff.c \
  | diff - firmware/main/backoff.c

# Host-side tests (no ESP-IDF, no Docker, no hardware):
bash firmware/tests/run_host_tests.sh

# Containerised ESP-IDF build (no host toolchain install):
bash firmware/build.sh
```

The containerised build above also runs automatically in CI
(`.github/workflows/firmware.yml`), path-restricted to `firmware/**` so a
change confined to this directory triggers it without waiting on the
unrelated server/documentation pipeline (`.github/workflows/ci.yml`).
