# Phase 85 audit: firmware code reading (area `firmware`)

Read-only audit of plan 85-03, 2026-12-17, `firmware/main/` on main at
`fae0386`. Code reading only, no bench session (D-08). Per D-08 every medium
or low row goes to v1.5 (`v1.5: D-08`); only a high or critical
non-security row would be fixed before the 25th. No high or critical row was
found.

## Modules read

"Full" means read line by line for memory safety, error paths, power,
secrets and logging. "Scan" means the module was read for its public
functions and grepped for unbounded copies (`strcpy`, `strcat`, `sprintf`,
`memcpy`), unchecked ESP-IDF calls, log lines with credentials, and
power-rail handling; these are small pure-logic or glue modules, most with a
host test.

| Module | Depth | Host test (`firmware/tests/`) |
|---|---|---|
| `api_base.c` | scan | `test_api_base.c` |
| `api_client.c` | full | none (ESP-IDF HTTP client) |
| `app_main.c` | full | none (entry point) |
| `backoff.c` | scan | `test_backoff.c` |
| `battery.c` | scan (enable pin off on every path) | none (ADC) |
| `battery_math.c` | scan | `test_battery_math.c` |
| `busy_wait_plan.c` | scan | `test_busy_wait_plan.c` |
| `creds.c` | scan | `test_creds.c` |
| `diag_format.c` | scan | `test_diag_format.c`, `server/test_diag_firmware_agreement.py` |
| `diag_ring.c` | scan | `test_diag_ring.c` |
| `diag_state.c` | scan | none (NVS and RTC glue) |
| `dns_reply.c` | full | `test_dns_reply.c` |
| `dns_server.c` | full (vendored task loop) | none (sockets) |
| `enrol_secret.c` | full | none (NVS partition glue); `check_secret_read_only.sh`, `check_claim_key.sh` |
| `epd13in3e.c` | full (power sequence and error paths) | none (SPI) |
| `epd7in3e.c` | scan | `test_epd7in3e.c` |
| `fault_inject.c` | full (compiles to nothing with `FAULT_INJECT_NONE`) | `check_production_config.sh` refuses any other choice |
| `fault_screen.c` | scan | `test_fault_screen.c` |
| `hold_screen.c` | scan | compiled by `server/test_setup_hint_mask.py`, `server/test_setup_screen_agreement.py` |
| `image_container.c` | full | `test_image_container.c` |
| `image_inflate.c` | full | `test_image_inflate.c` |
| `led.c` | scan | none (GPIO) |
| `lever_arm.c` | scan | `test_lever_arm.c` |
| `net_blob.c` | full | `test_net_blob.c` |
| `nvs_boot.c` | scan | `test_nvs_boot.c` |
| `nvs_util.c` | scan | none (NVS glue) |
| `ota.c` | full | none (ESP-IDF OTA); policy in `ota_policy.c` |
| `ota_policy.c` | scan | `test_ota_policy.c` |
| `panel.c` | full | none; plan in `panel_guard.c` |
| `panel_guard.c` | scan | `test_panel_guard.c` |
| `panel_wait.c` | scan | none (GPIO busy line) |
| `qrcodegen.c` | scan (vendored, `VENDOR.md` provenance) | via `test_setup_screen.c` |
| `reset_reason.c` | scan | `test_reset_reason.c` |
| `selftest.c` | scan | `check_selftest_key.sh`, `check_selftest_normal_wake.sh` |
| `selftest_format.c` | scan | `test_selftest_format.c` |
| `setup_flow.c` | scan | none (NVS glue over `setup_gate.c`) |
| `setup_gate.c` | scan | `test_setup_gate.c` |
| `setup_hint.c` | scan | `test_setup_hint.c` |
| `setup_key.c` | scan | none (GPIO) |
| `setup_masks.c` | scan (generated `*_mask*.h` headers sampled: generator banner present) | `server/test_setup_hint_mask.py` |
| `setup_portal.c` | full (every page value escaped, URL-encoded or fixed) | `test_setup_portal.c` |
| `setup_prefs.c` | scan | none (NVS glue) |
| `setup_screen.c` | scan | `test_setup_screen.c` |
| `setup_window.c` | scan | compiled by the server mask tests |
| `sleep_decision.c` | scan | `test_sleep_decision.c` |
| `state_machine.c` | full | none (orchestration) |
| `tls_session.c` | full | none (mbedTLS glue) |
| `updating_screen.c` | scan | `test_updating_screen.c` |
| `usb_hold.c` | scan | `test_usb_hold.c` |
| `validate.c` | full | `test_validate.c` |
| `wake_deadline.c` | scan | `test_wake_deadline.c` |
| `wake_guard.c` | full | none (timer and watchdog glue); deadline math in `wake_deadline.c` |
| `wake_record.c` | scan | none (RTC glue) |
| `wake_telemetry.c` | scan | `test_wake_telemetry.c` |
| `welcome.c` | scan | `check_welcome_order.sh` |
| `welcome_gate.c` | scan | `test_welcome_gate.c` |
| `welcome_screen.c` | scan | `test_welcome_screen.c` |
| `wifi.c` | scan (no credential in any log line) | none (driver glue) |
| `wifi_hint.c` | scan | `test_wifi_hint.c` |
| `wifi_overlay.c` | full | none (NVS glue); encoding in `net_blob.c` |
| `wifi_setup.c` | full | none (AP, DNS and HTTP server session) |
| `wizard_portal.c` | full (names escaped through `title_block` and `put_esc`) | `test_wizard_portal.c` |

What holds, checked by reading: every response from the server is parsed
with bounded buffers (`RESP_MAX`, `strlcpy` after length validation in
`validate.c`); the image body is length-gated, hashed and checked against
the hash before the container parser and the inflate run, both of which
bound every length; the OTA image's project, version and the compiled-in
floor are checked before any byte is written, its SHA-256 is read back
from the inactive slot, and only `esp_https_ota_finish` (signature check)
switches the boot partition; rollback is enabled and the new image is
confirmed only after a successful poll; TLS uses the custom root bundle in
`main/certs` with no insecure fallback, and plain `http://` exists only in
the dev profile, refused by `check_production_config.sh`; the enrolment
secret, the bearer token, the claim token and the typed Wi-Fi password are
zeroed after use and never logged (the setup page logs the path without its
query); the radio is stopped before every panel draw and the panel rail is
cut after every draw, success or failure; every exit goes through
`enter_deep_sleep`, which stops Wi-Fi and arms the timer.

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| FW-01 | firmware | medium | Credentials at rest without flash or NVS encryption: the Wi-Fi network typed on the setup page (`firmware/main/wifi_overlay.c:54-73`, main NVS namespace) and the provisioned secret partition (`firmware/main/enrol_secret.c`); `firmware/sdkconfig.defaults:30-41` keeps flash encryption and NVS encryption off by decision (`firmware/SIGNING.md:8-42`). Needs physical access to a frame. Recommendation: plan flash and NVS encryption for a later hardware batch, and wipe the network and secret when a frame is reset or comes back. | v1.5: D-08 | - |
| FW-02 | firmware | medium | Downgrade within the signed range: the OTA path accepts any correctly signed image at or above `CONFIG_SKYPANE_OTA_FLOOR_VERSION` (`firmware/main/ota.c:79-89`, `firmware/main/Kconfig.projbuild:54`, default `fw-v1.0.0`), and the eFuse anti-rollback is off (`firmware/sdkconfig.defaults:30-31`). Needs control of the offers. Recommendation: raise the floor with each release that fixes a security issue, or adopt the secure-version counter. | v1.5: D-08 | - |
| FW-03 | firmware | low | `firmware/main/wifi_setup.c:84-103,535,706` shares the trial network and the `trial_pending` / `join` flags between the HTTP server task and the main task through `volatile` fields only, with no ordering guarantee between the two cores. Recommendation: hand the trial over through a FreeRTOS queue or task notification. | v1.5: D-08 | - |
| FW-04 | firmware | low | `firmware/main/dns_server.c:101-104` logs a failed `bind` and carries on; a failing `recvfrom` then closes and recreates the socket in a loop with no delay (`:110-117`). Recommendation: stop the task, or back off, on a bind or receive failure. | v1.5: D-08 | - |
| FW-05 | firmware | low | `firmware/main/epd13in3e.c:302-315` returns on a PON, DRF or POF busy timeout without the power-off command; `epd_sleep` (`:321-332`) then sends deep sleep and cuts the rail (the panel ends unpowered, but outside the datasheet's power-off order). Recommendation: send POF and wait before deep sleep on the error path. | v1.5: D-08 | - |
| FW-06 | firmware | low | `firmware/main/tls_session.c:12-45` mirrors a private ESP-IDF transport structure and is active only on exactly IDF 5.3.1; an IDF upgrade silently turns session reuse off. Recommendation: fail the build when the option is on and the version guard is not met. | v1.5: D-08 | - |
| FW-07 | firmware | low | `firmware/main/ota.c:286-289` refers to "this file's header comment", which `ota.c` does not have (`ota.h` carries it). Recommendation: point to `ota.h` only. | v1.5: D-08 | - |
| FW-08 | firmware | low | Host-test gaps in logic that runs at every wake: the Wi-Fi candidate life cycle (`firmware/main/wifi_overlay.c` stage, commit, drop, with `settle_candidate` in `state_machine.c`) and the setup session timing (`firmware/main/wifi_setup.c` `serve_window`, `serve_wizard`, `wizard_over`) have no host test; their pure parts (`net_blob.c`, `setup_gate.c`, `setup_portal.c`, `wizard_portal.c`) do. Recommendation: move the timing and candidate decisions into pure functions with host tests. | v1.5: D-08 | - |
| FW-09 | firmware | medium | Field data seen in the Console on 18 Dec (wall frame, fw-v1.2.10, last 24 h): 1 crash at the download step, 3 failed wakes, 20 Wi-Fi failures reported as "auth-expired" while the frame stays online (1,410 of 1,469 check-ins). Not found by code reading; needs a look at the crash and Wi-Fi reason before the frames ship. | v1.5: D-08 | - |

Firmware fixes: none needed (no high or critical row)
