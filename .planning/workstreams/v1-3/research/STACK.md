# Technology Stack: v1.3 "Ready to give" (delta only)

**Project:** SkyPane
**Milestone:** v1.3 "Ready to give" (SEED-013 items 4 and 6, SEED-014, SEED-017, SEED-018, SEED-019)
**Researched:** 2026-11-29
**Mode:** Ecosystem (subsequent milestone; validated capabilities not re-researched)
**Overall confidence:** MEDIUM-HIGH. Firmware API facts are checked against the ESP-IDF v5.3.1 docs and source; sizes, current draws and phone captive-portal behaviour are estimates that need a bench run (marked LOW).

Confidence tags: **[H]** official doc or source checked and consistent with the repo; **[M]** one official source, or well-established behaviour not re-checked this session; **[L]** estimate or unverified, needs a bench check. The research seam's tier for WebFetch/WebSearch is LOW by default; a claim is marked [H] only after cross-checking against the repository code.

---

## 1. Verdict in five lines

1. **Server and companion: zero new runtime dependencies.** `stdlib + Pillow 13.0.0 + requests 2.34.2` still covers everything (SQLite rollups, scoped tokens, label rendering, wizard). `server/requirements.in` does not change.
2. **Firmware: no new managed component, no BLE, no `wifi_provisioning`.** Wi-Fi setup is a small custom SoftAP + captive portal built from `esp_http_server` (in ESP-IDF 5.3.1), a vendored copy of ESP-IDF's own CC0 `dns_server` example, and a vendored MIT QR encoder.
3. **No partition-table or bootloader change.** Existing frames can only be updated over the air, and OTA never rewrites the bootloader or the partition table (`firmware/partitions.csv` header says so). Everything below is designed to fit in the existing `ota_0`/`ota_1` slots (0x250000 each), the default `nvs` partition (24 KB) and RTC memory. This rules out a `coredump` partition.
4. **One new vendored library, used twice:** Project Nayuki `qrcodegen` 1.8.0 (MIT), the C version in firmware (setup screen QR) and the Python version in the admin tool (label QR), with a host test proving both produce the same modules.
5. **Stay on ESP-IDF v5.3.1 for this milestone.** An IDF bump is a separate decision (see "IDF lifecycle").

---

## 2. Recommended stack additions

### Firmware (ESP-IDF 5.3.1, C, container `espressif/idf:v5.3.1`)

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| `esp_http_server` | ESP-IDF 5.3.1 built-in component | Captive-portal HTTP server on the SoftAP (form, `/scan` JSON, 404 to 302) | Already shipped with IDF, no download, no managed component, ~4 KB task stack. Add `"esp_http_server"` to `REQUIRES` in `firmware/main/CMakeLists.txt`. [H] |
| `dns_server` (copied from `examples/protocols/http_server/captive_portal/components/dns_server`) | IDF v5.3.1 example, `Unlicense OR CC0-1.0` | Wildcard DNS that answers every A query with the AP address so phones detect the captive portal | ~285 lines, 4096-byte task stack, licence is compatible with the firmware's Apache-2.0. Vendor it into `firmware/main/` and record it in `firmware/VENDOR.md` like every other vendored file. The example has a possible bug in the non-interface branch (it reads `entry[0]` instead of `entry[i]`); use the interface-key rule `DNS_SERVER_CONFIG_SINGLE("*", "WIFI_AP_DEF")`, which does not hit it. [H] |
| `qrcodegen` C | 1.8.0 (MIT, Project Nayuki) | Draws the join-Wi-Fi QR on the setup screen | Two files (`qrcodegen.c/.h`), no heap, caller-supplied buffers. Cap the version (4 to 6) so stack stays at a few hundred bytes. Vendoring beats the `espressif/qrcode` managed component because the build container is hermetic (no component-manager download) and the repo already vendors with provenance notes. [M] |
| `esp_wifi` APSTA + `wifi_event_sta_disconnected_t.reason` | IDF 5.3.1 | Setup mode (AP) and disconnect-reason telemetry | Already linked. Reason codes 200 BEACON_TIMEOUT, 201 NO_AP_FOUND, 202 AUTH_FAIL, 203 ASSOC_FAIL, 204 HANDSHAKE_TIMEOUT, 205 CONNECTION_FAIL, 207 ROAMING, 210 to 212 NO_AP_FOUND_* are in the official table; all fit in a `uint8_t`. [H] |
| `heap_caps_get_minimum_free_size`, `heap_caps_get_largest_free_block`, `uxTaskGetStackHighWaterMark` | IDF 5.3.1 / FreeRTOS | Memory telemetry | `heap` is already in `REQUIRES`. No new component. [H] |
| `RTC_NOINIT_ATTR` records + linker `--wrap=esp_panic_handler` | IDF 5.3.1 | Crash record that survives the panic reset, no flash write | `esp_panic_handler(panic_info_t *)` is externally visible (not `static`), so `target_link_libraries(... "-Wl,--wrap=esp_panic_handler")` can run a few stores to RTC memory then call `__real_esp_panic_handler`. It relies on the private header `esp_private/panic_internal.h`, so it is tied to the pinned IDF; keep it behind one file and verify with the existing bench fault injection (`CONFIG_SKYPANE_FAULT_INJECT_PANIC`). [M]; the wrap is proven only on the bench |
| `esp_driver_tsens` (optional) | IDF 5.3.1 | Die temperature at wake start | Optional, see SEED-019. It is chip temperature, not ambient and not battery temperature (docs say so); error under 1 to 3 C by range. Skip unless the battery analysis asks for it. [H] |

### Server, companion, tooling (Python 3.14, Ubuntu 26.04 distro python3)

| Library | Version | Purpose | When to use |
|---------|---------|---------|-------------|
| `sqlite3` (stdlib) | whatever the distro ships (>= 3.24 for UPSERT, >= 3.27 for `VACUUM INTO`; both are old) | `device_health` hourly rollup, retention, archive-before-wipe | SEED-019 step 1. Pattern: `INSERT ... SELECT ... GROUP BY substr(ts,1,13) ON CONFLICT(hour) DO UPDATE`, then `DELETE` raw rows older than the cutoff. [H] |
| `hmac`, `hashlib`, `secrets` (stdlib) | n/a | Scoped read-out tokens (store SHA-256 only, `hmac.compare_digest`), locally generated setup secrets | SEED-019 step 2 and SEED-014. Same pattern the repo already uses for the export token and pairing hashes. [H] |
| `statistics`, `csv`, `json` (stdlib) | n/a | Battery curve report (per-bin medians, quantiles), CSV for off-line plotting | SEED-019. Do not add numpy/pandas. [H] |
| Pillow | 13.0.0 (existing pin) | Identity label PNG/PDF, calibration ruler image, QR drawing | `Image.save("label.pdf")` writes a raster PDF, so no PDF library is needed. [M] |
| `qrcodegen.py` | 1.8.0 (MIT; PyPI release 2022-04-17, single file) | QR modules for the label | Vendored under the admin tool (not in `server/requirements.in`, not in the hash-locked lock). Keeps the C and Python encoders from the same upstream so a host test can compare them module by module. [H on version/licence] |
| `argparse`, `subprocess` (list argv, never `shell=True`), `getpass`, `urllib.request` (stdlib) | n/a | `scripts/frame_setup.py` orchestrating the existing scripts | SEED-014 admin tool. [H] |

### Host tools (owner's Mac, not shipped)

| Tool | Version | Notes |
|------|---------|-------|
| `esptool` | whatever `brew install esptool` gives; print it in the tool's preflight | `flash.sh` and `provision.sh` already call it natively (Docker Desktop USB passthrough on macOS is unreliable, per `flash.sh`). Do not add `pyserial` to anything; esptool brings its own. |
| Docker + `espressif/idf:v5.3.1` | pinned | `build.sh` and the NVS image generation in `provision.sh` already use it. Keep. |

---

## 3. Feature by feature

### 3.1 Wi-Fi setup without a USB cable (SEED-013 item 6)

**Choice: custom SoftAP + captive portal. Not `wifi_provisioning`, not BLE.**

| Option | Verdict | Why |
|--------|---------|-----|
| **Custom SoftAP + wildcard DNS + HTTP form (chosen)** | Use | Any phone, no app, iOS and Android both pop the sign-in sheet from a DNS hijack plus a 302; the Wi-Fi password goes phone to frame only (matches the seed's rule that it never reaches the server). |
| `wifi_provisioning` SoftAP scheme | Reject | Needs a client that speaks protocomm (protobuf + X25519/AES-CTR or SRP6a/AES-GCM). The official clients are Android/iOS store apps and the `esp_prov` Python CLI; **the docs list no web client**. A relative with a gifted frame must install an app first, and Security 0 (plain text) is the only scheme a hand-written web page could speak cheaply. Also pulls in `protocomm`, `protobuf-c`, `mbedtls` paths and an extra NVS layout of its own. [H] |
| `wifi_provisioning` BLE scheme / own NimBLE service | Reject | The firmware builds with `CONFIG_BT_ENABLED=n` (documented in `sdkconfig.defaults`); NimBLE adds flash and a lot of RAM ("Bluetooth requires a substantial amount of memory", ESP-IDF docs); and the browser route (Web Bluetooth) does not exist on iOS Safari, so it again needs a native app. [H on IDF text, M on Web Bluetooth] |
| DHCP option 114 only (RFC 8910 captive-portal URI) | Do not rely on it | `ESP_NETIF_CAPTIVEPORTAL_URI` support exists, but the IDF v5.3.1 example does **not** use it (it relies on wildcard DNS plus a 302), and a 2024 forum report says option 114 alone did not trigger the sheet on Android/iOS while DNS redirect did. Could be added later as a belt-and-braces extra. [M] |

**How it fits the existing firmware (integration points):**

- **Where credentials live.** Today the SSID/password are read from the `secret` partition (`fp_device_creds_load`, `enrol_secret.c`), and the application never writes that partition (a documented invariant). Keep that invariant. Store user-entered networks in the **default `nvs` partition**, namespace `skypane` (never rename it, per `nvs_schema.h`), as up to 3 slots `wifi_n0_ssid/pass` to `wifi_n2_ssid/pass` plus `wifi_last` (index of the last network that worked). Join order: last-good, then the other stored slots, then the factory credentials from `secret` as the final fallback. A factory reset of the default partition then returns the frame to exactly what `provision.sh` wrote. [M, design]
- **Multi-network.** ESP-IDF 5.3 `esp_wifi_set_config` holds one station configuration (the provisioning docs describe a single `set_config` / `apply_config`); there is no stored-list API to lean on. Roll the 3-slot list in `wifi.c`. Do **not** scan on every wake to pick the strongest known network: a scan costs radio time on a battery device. The fast path (last-good, no scan) stays identical to today; retries walk the list. [M]
- **Entering setup mode without a button.** Two triggers only: (a) first boot with no usable credentials (`fp_device_creds_load` returns `FP_ERR_CONFIG` today), (b) N consecutive wakes failing at the `wifi` step with a reason in {201 NO_AP_FOUND, 202 AUTH_FAIL, 204 HANDSHAKE_TIMEOUT} (the disconnect reasons from section 3.2 make this decision data-driven). Not for server or TLS failures, not for BEACON_TIMEOUT alone. A counter in RTC rate-limits it (for example at most one setup window per several hours) so a router outage cannot drain the pack. The XIAO board buttons are not usable inside an enclosure; do not design around them.
- **AP security.** `WIFI_AUTH_WPA2_PSK`, a fresh 8-character passphrase from the pairing alphabet (`23456789ABCDEFGHJKMNPQRSTVWXYZ`) generated with `esp_fill_random` at each entry, SSID `SkyPane-XXXX` (last 2 MAC bytes), fixed channel 1/6/11, `max_connection = 2`, hard timeout (about 10 minutes). The passphrase is shown on the panel as text and inside the QR `WIFI:T:WPA;S:SkyPane-XXXX;P:<pass>;;` (the alphabet needs no escaping). A WPA2 link means the home Wi-Fi password is not sniffable in the open, which is why a plain open AP is not acceptable. [M, design]
- **Sequence matters for the panel.** The existing code draws with the radio down. Generate the passphrase, draw the setup screen (20 to 25 s, QR from `qrcodegen`), **then** bring the AP and portal up. Bringing the AP up during a refresh is unmeasured; do not assume the pack tolerates both peaks. [L]
- **Channel-switch gotcha (documented).** In APSTA mode the AP follows the station's channel ("the station's home channel has higher priority"), and the IDF unified-provisioning docs warn that SoftAP transport "is not reliable" while the station connection to the external AP is being attempted. So: scan once **before** starting the AP and cache the SSID list for a dropdown; on submit, answer the HTTP request first ("saved, the frame is trying to join, watch the frame"), then stop the AP and try the station join. Result is shown on the e-ink panel, not on the phone page (the phone drops off the AP anyway). On failure, return to setup mode (bounded retries). [H on the docs, M on the sequence]
- **Footprint.** Estimated +60 to 120 KB flash (HTTP server, DNS task, setup screen, QR, embedded HTML under 4 KB) and one internal-RAM spike of the HTTP/DNS task stacks while in setup mode only. The CI size gate fails above 90% of the 0x250000 slot (`server/test_firmware_partition_bound.py`, `firmware.yml`); measure with `idf.py size-components` before committing to the design. [L]
- **Static text on the panel.** Existing screens use compiled masks from `firmware/tools/gen_fault_screen.py` (regenerate in python:3.14 + libraqm0 as CI does, per the project memory). The setup screen needs fixed words, a 16-glyph set for the dynamic SSID suffix and passphrase characters (alphabet above), and the QR. Everything else stays in masks. Both panel sizes (1200x1600 and 800x480) need their own mask file, as `fault_screen_mask_800x480.h` already shows.
- **Tests.** Pure parts (slot store, join order, setup-trigger counter, WIFI string builder, SSID/pass validators reuse `creds.c`) go in host-compilable C under `firmware/tests/` with no ESP-IDF include, as `test_creds.c` does. The new setup logs must stay outside the frozen five-line log contract (`check_log_contract.sh`).

**Companion side (wizard, SEED-013 item 4): no new libraries.** Derive the current step from `fleet.db` state (paired, mode and orientation chosen, location or runway set), not from client-side state, so the wizard resumes after a reload and works without JavaScript. Reuse the existing pairing page and cookie, flash toasts and `i18n.msg` (English and French). "Wait for the frame to appear" uses a plain `<meta refresh>` or the existing `freshness.js` tick. **Do not** add a JS QR scanner (the camera app joins Wi-Fi from the panel QR natively; the pairing code is typed, as today).

### 3.2 Remote diagnostic telemetry (SEED-017)

**Hard constraints that shape the design**

- No partition-table change, so **no core dump to flash** and nothing from `espressif/esp_diagnostics` / ESP Insights (it needs a coredump partition and a cloud). Core dump to UART is useless remotely. [H]
- Each wake is a **fresh boot out of deep sleep**: RAM is re-initialised every time. A "slow heap leak" cannot show as growth across wakes. What is observable and useful is the **per-wake high-water mark** (minimum free heap, minimum free internal heap, main-task stack high-water mark) and how it moves **between firmware versions**. Report those, not a running trend. [H, logic]
- RTC memory survives deep sleep and a panic reset when declared `RTC_NOINIT_ATTR`; it is **not** reliable across brownout or power loss (the repo's own comments already say so for `backoff_n`). So `RTC_NOINIT` for detail, plus a tiny NVS counter for what must survive a brownout. [M]

| Gap in SEED-017 | Mechanism | Where it is stored | Notes |
|-----------------|-----------|--------------------|-------|
| 1 Crash cause | `--wrap=esp_panic_handler` stores `pc`, `exccause`, current task name (8 chars), reset count into an `RTC_NOINIT_ATTR` struct with magic + checksum (same validity pattern as `fp_wake_record_t`). Fallback that needs no private header: a **stage breadcrumb** (`wifi`, `tls`, `download`, `draw`, `ota`...) written to RTC at each stage boundary the state machine already checkpoints for the wake budget. | RTC_NOINIT; plus NVS counters per abnormal reset reason (`panic`, `int_wdt`, `task_wdt`, `brownout`), incremented **only on an abnormal boot** (rare, negligible wear) | `pc` is only useful if the ELF of that exact release is kept. **CI does not keep it today** (no `.elf` in `firmware-release.yml` or `scripts/fw_release_assets.py`; grep only, UNVERIFIED beyond that). Add the `.elf` as a release asset, or `pc` is a number nobody can read. Resolve with `xtensa-esp32s3-elf-addr2line` in the build container, offline, never on the VPS. |
| 2 Memory | `esp_get_minimum_free_heap_size()`, `heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL)`, `heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL)`, PSRAM minimum, main-task stack high-water | Captured at sleep entry into the previous-wake RTC record, sent next wake (the existing `p_*` pattern) | Internal heap matters more than PSRAM (the 960 KB framebuffer is in PSRAM). |
| 3 Wi-Fi failure detail | In `wifi.c`'s `on_event`: keep `reason` (and `rssi` if the struct carries it; check the header in 5.3.1) of the last `STA_DISCONNECTED`; read `wifi_ap_record_t.primary` (channel) in the call that already reads RSSI. | RTC (previous-wake record) | **Do not send the BSSID**: it geolocates a home through public databases and violates SEED-017's "no location" rule. If "same AP or a different one" matters, send a 16-bit hash of it. Do not send the SSID. |
| 4 Panel faults | Distinct return codes for busy timeout vs SPI/GPIO init failure (`epd_blit` already returns `ESP_FAIL` on a busy timeout) mapped to outcome tokens | Existing `prev_outcome` token (16 characters) | Tokens, not text. |
| 5 Failures before the first request | Ring of the last 4 failed wakes: `{seq, step token index, wifi reason, attempts, rssi, awake_s}` about 10 bytes each, in RTC_NOINIT | RTC; reported on the next wake that reaches the server | Lost on power loss, which is acceptable. The existing single RTC slot is overwritten every wake, so two failures in a row lose the first. |
| 6 Logs | **Defer.** | n/a | The server's `/device/v1/log` handler only prints to stdout (no firmware caller exists, no storage). Building a bounded log upload means a new server table plus a `esp_log_set_vprintf` buffer, for a diagnosis the counters, reasons and ring already cover. |

**Wire format.** Add a second header **`X-Diag`** next to `X-Wake-Stats`, built the same way: `v=1;k=v;...`, counters and codes only, a hard byte cap equal in firmware and server, and a server parser that drops the whole header on any violation (`server/diag_stats.py` mirroring `server/wake_stats.py`, plus an agreement test like `server/test_wake_stats_firmware_agreement.py`). Normal wakes send only the few scalar keys (about 60 bytes); the crash record and ring are sent **only when present**, then cleared after a 200 (the `X-Ota-Result` rule). Extending `X-Wake-Stats` instead would mean re-raising its 192-byte cap and re-proving its freeze tests; a separate header leaves them untouched.

**Storage.** Scalar per-wake values (min heap, largest block, stack high-water, last wifi reason, channel) as additive nullable columns on `device_health` through the existing guarded-ALTER step in `server/history_db.py` (idempotent policy). Crash records and ring entries go in a **new event table** (`device_events`: `ts`, `kind`, `code`, `detail`, `fw_version`), one row per event, pruned at about 180 days. Do not widen `device_health` for events.

**Battery cost.** The extra header bytes ride inside an already-open TLS connection and are small next to a handshake or a 20 s panel refresh; the RTC stores cost nothing; the NVS counters are written only after an abnormal reset. Still, the seed requires measuring with the Phase 47.1 method before shipping; treat "negligible" as [L] until then.

**Privacy.** Counters, codes, durations, channel, no SSID, no BSSID, no password, no IP, no location. Say so in `COMPLIANCE.md` and on a companion page (SEED-019 step 3 needs the same text).

### 3.3 Admin tool, identity label, calibration at setup (SEED-014)

**Orchestrator: one stdlib Python CLI, `scripts/frame_setup.py`, that calls the existing shell scripts. It does not re-implement them.**

- Chain: `firmware/build.sh` (Docker) → `firmware/flash.sh <port>` → `firmware/provision.sh <port> ...` → register on the server (`fleet_cli.py devices register-pending --mac M --secret-sha256 H [--hardware T]`, today run over SSH, the command `provision.sh` already prints) → wait for first contact.
- **Add a machine-readable output to `provision.sh`** (for example `--json` printing MAC and secret hash only) instead of scraping its human text. The secret itself is generated by `provision.sh` and must never reach the tool's logs; the SHA-256 is not secret.
- Keep all the existing guards: serial port is never guessed, the live-frame guard (`SKYPANE_LIVE_FRAME_PORT/MAC`, exit 3) is passed through, never bypassed.
- **First-contact check** is server-side: poll `devices pending-list` for the MAC and, once seen, read the pairing code state from the server. No serial-port reading, no `pyserial`. The pairing code itself stays on the panel (it is a secret).
- **Batch mode**: a loop over boards with the same arguments, one confirmation per board (typed MAC, as today).
- **Test lesson from this project (`feedback_stubbed_cli_contracts`)**: deploy tests that stub the CLIs let argv bugs reach production (PR #158). Add a contract test that runs the real `provision.sh --dry-run <mac>` and the real `fleet_cli.py ... register-pending` against a temp state dir, not a stub.

**Identity label (device identifier + QR).**

- Content: short device id, hardware type, and a QR of the companion's pairing page URL. **Do not print the pairing code and never the enrolment secret**: the code is a secret with a 1800 s lifetime (`CODE_TTL_S`), it is shown on the panel, and a label that carries it would be stale in half an hour.
- Render with Pillow at 300 dpi (PNG, or `save(..., "PDF")`); QR from the vendored `qrcodegen.py` (error correction M, 4-module quiet zone, integer scale so modules are crisp). Candidates rejected: `segno` 1.6.6 (BSD, zero dependencies, fine, but a second encoder that cannot be cross-checked against the firmware's C encoder), `qrcode` (drags Pillow-version coupling), `reportlab` (not needed).
- Vendoring: put `qrcodegen.py` and `qrcodegen.c/.h` under their own directories with the MIT notice and an entry in `firmware/VENDOR.md` (firmware) and a short provenance file for the tool. `scripts/check_spdx_headers.py` and `scripts/check-attribution.sh` will need an explicit allowance for vendored files. The comment-history guard must not be tripped by upstream comments (check before vendoring).

**Calibration at setup (owner idea 2026-11-26).** No new library: the ruler image is a Pillow drawing; the visible window already exists as `server/visible_window.py` and `VisibleWindow(x, y, width, height)` in `server/hardware.py` (EE04 profile value `48, 30, 702, 448`). A per-frame value needs only: four nullable integer columns (or one validated JSON text) on the device row in `fleet.db`, added with a one-time `Step` in the `immediate`-locking migration policy of `server/sqlite_migrations.py`; bounds-checked against the hardware profile's panel size; the per-frame value overriding the profile value in the render path; and an entry point (admin companion page with four number fields, or a tool prompt). The content hash changes with the window, so the frame redraws once. Do not allow user (non-admin) entry. [M, design]

### 3.4 Firmware update policy (SEED-018)

**No new technology. This is a server and database change.**

- Per-frame `update_mode` (`automatic` default, `ask`) and a global admin `pause` flag per hardware type: columns/rows in `fleet.db` through one migration `Step`; the offer is already produced in the display response (the `firmware` object the device parses, `server/firmware_registry.py`), so "automatic" means the server includes the offer without waiting for the owner's click, and "ask" means it waits for the existing Install action on `companion/pages/update_page.py`.
- Administrator override: a per-release `critical` flag the offer logic honours regardless of mode; quiet hours stay respected by default (the seed leaves the override exception undecided; decide in requirements).
- **All frames together means the safety net is the circuit breaker, not the rollout.** Frames pick up the offer at their own next wake, so the first few to wake already act as a natural canary. Add a server-side rule: if the first M `X-Ota-Result` reports for a release are failures or rollbacks (or a frame fails its first check-in after install), automatically set the pause flag and show it on the admin console. Stdlib only; the data is in `device_health`/`device_events`.
- Device side already has the battery gate (`ota_policy.c`), the version floor, signed verification and ESP-IDF app rollback (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`). An image that breaks Wi-Fi cannot confirm itself and is rolled back, which is the main protection for the first releases that carry setup mode and diagnostics.
- Time window for "automatic" (night only): reuse the existing quiet-hours arithmetic (`zoneinfo`, DST-safe window code in `server/device_config.py`).
- Notices: companion banners and the health page only. The app sends no e-mail (SEED-012 note) and this milestone should not add SMTP or push.

### 3.5 Battery discharge and curve validation via fleet telemetry (SEED-019)

**All stdlib/SQLite. Three steps from the seed, with the concrete mechanisms:**

1. **Retention (do first).**
   - `device_health_hourly` in each `devices/<id>/history.db` (one DB per device, so no device column): `hour TEXT PRIMARY KEY` (`YYYY-MM-DDTHH`, UTC, `substr(ts,1,13)`), `n`, `mv_min`, `mv_avg`, `mv_max`, `mv_first`, `mv_last`, `rssi_avg`, `fw_version`.
   - Raw rows kept 90 days, hourly rows kept indefinitely (about 8.8k rows a year per frame, under 2 MB). At the seed's worst case of 60 wakes an hour, raw 90 days is about 130k rows (about 25 MB at 190 B/row); at the realistic 12 wakes an hour it is about 26k rows (about 5 MB). For a fleet of the owner's relatives this is trivial; do not engineer for 1000 frames yet.
   - Run the rollup + delete once a day from the poll cycle beside the existing `prune_poll_cycles`/`prune_route_lookups`, guarded by a fixed-size `meta` key, in one transaction (roll up first, delete only rows whose hour is already rolled up). No `VACUUM`/`auto_vacuum` needed: with a fixed retention the file reaches steady state and freed pages are reused.
   - **Lifecycle:** before `devices remove` or re-activate wipes history, write a snapshot with `VACUUM INTO 'archive/<id>-<date>.db'` (consistent under WAL, compact, stdlib). `devices remove` should also remove or archive the orphan `devices/<id>/` directory. Raw battery history and the 14-day nightly tarball already exist; do not add incremental backup.
2. **Fleet read-out.** In `companion/export_api.py`: list devices with hardware type, a `hardware` filter and a `resolution=raw|hourly` parameter, keyset pagination on `ts` (`since` + `cursor`) or a close-delimited NDJSON stream instead of building the whole body in memory, and tokens scoped to a set of devices or hardware types. Store token **hashes** with their scope in `fleet.db` (stdlib `secrets`, `hashlib`, `hmac.compare_digest`). Verify the Caddy-tailer attribution question (the live frame's history may ingest other frames' lines) before any curve is trusted: it can poison the live frame's data.
3. **Reference per hardware type before touching a curve.** Add a small `battery_references` record per frame (`ts`, `meter_mv`, `reported_mv`, `who`, `note`) and optional pack identity fields (model, vendor capacity). Store **raw `battery_mv` unchanged** and apply a per-unit offset only at read time; never rewrite history. The ADC path already uses the eFuse-backed `adc_cali_create_scheme_curve_fitting` at 12 dB (`firmware/main/battery.c`), so the open "about 100 mV low" question is the divider/unit offset or the charger, which only a meter reading settles; software cannot infer it. Analysis (per-voltage-bin medians, discharge segmentation, quantiles) is a pure-Python script on `statistics`; plotting for the owner can use any local tool but must stay out of `requirements.in`.
   - Optional: die temperature at wake start (see table above) to explain cold-weather voltage dips; defer unless the data shows it matters.

Findings from the seed worth carrying into requirements: `device_health` has `UNIQUE(ts, battery_mv)` with `INSERT OR IGNORE`, so a re-tailed log range cannot double count, but the Caddy log rolls at about 10 MiB, which is lossy at fleet request rates.

---

## 4. What NOT to add

| Do not add | Why |
|------------|-----|
| `wifi_provisioning` / `protocomm` / `network_provisioning` | Needs a store app or a hand-written protobuf + crypto client; the docs list no web client. |
| BLE / NimBLE (`CONFIG_BT_ENABLED`) | RAM and flash cost, no browser route on iOS, and re-enabling it changes bootloader-visible config. |
| mDNS (`frame.local`) | The captive portal needs wildcard DNS, not a name; it only adds code. |
| A `coredump` partition, `esp_diagnostics`, ESP Insights, Sentry | Partition table cannot be updated over the air; the cloud services need accounts and send data off-VPS. |
| Managed components / `idf_component.yml` | The firmware build is hermetic today (no component manager). Vendor with provenance instead. |
| Any change to bootloader-affecting sdkconfig (secure boot, rollback, flash encryption, `CONFIG_NVS_ENCRYPTION`) | Would need a USB re-flash of every deployed frame. Plain NVS storage of user Wi-Fi networks matches the current `secret` partition (also plain). |
| `segno`, `qrcode`, `reportlab`, `numpy`, `pandas`, `matplotlib`, `pyserial` in `server/requirements.in` or the hash-locked lock | Not needed at runtime. |
| Flask/FastAPI/htmx, SSE/WebSocket, APScheduler, Celery, Prometheus, InfluxDB, TimescaleDB | The wizard is server-rendered pages; rollups run once a day in the poll cycle; SQLite is enough for this fleet size. |
| A JS QR scanner or WebBluetooth in the companion | Camera app and typed pairing code already cover both. |
| SMTP / push notifications | The app sends no e-mail; notices stay in the companion. |
| New hardware-type work or IDF upgrade | Out of scope for this milestone. |

---

## 5. Integration points (files)

| Area | Files |
|------|-------|
| Wi-Fi setup | `firmware/main/wifi.c`/`wifi.h` (slot list, join order, disconnect reason), `enrol_secret.c` (read-only `secret` fallback unchanged), `nvs_schema.h` (new keys in `skypane`), `state_machine.c` (setup-mode trigger), `app_main.c`, new `setup_portal.c`, `dns_server.c`, `qrcodegen.c`, `fault_screen`-style masks via `firmware/tools/gen_fault_screen.py`, `firmware/main/CMakeLists.txt` (`esp_http_server`), `firmware/VENDOR.md`, `firmware/tests/` |
| Telemetry | `wake_record.c`/`wake_telemetry.c` (new record or second record), `api_client.c` (`X-Diag`), new `server/diag_stats.py`, `stub-server/byos_server.py` (`_record_device_health`), `server/history_db.py` (columns + `device_events`), `companion/health_*.py` |
| Admin tool | new `scripts/frame_setup.py`, `firmware/provision.sh` (`--json`), `stub-server/fleet_cli.py`, `scripts/` label module, `server/visible_window.py`, `server/hardware.py`, `server/fleet_db.py` (migration `Step`) |
| Update policy | `server/firmware_registry.py`, `companion/pages/update_page.py`, `server/fleet_db.py`, admin console |
| Battery | `server/history_db.py`, `companion/export_api.py`, `companion/battery.py`, `server/hardware.py`, `deploy/backup/skypane_backup.py` (archive dir must be included) |

Repo rules that apply to every new file: function size at most 80 lines, English identifiers and comments, no plan or phase IDs in comments (`scripts/check_comment_history.py`), bilingual companion strings in `companion/i18n_fr/`, tests assert behaviour not source text, mypy module list in `pyproject.toml`.

---

## 6. IDF lifecycle note

Espressif's policy is 30 months of support from a release's stable date (12 months service, 18 months maintenance); v5.1 reached end of life in December 2025 and v5.5 is supported until January 2028. v5.3 therefore reaches end of life around early 2027 (derived from the policy, not read from a table: [L]). It does not block v1.3: the work here uses stable public APIs plus one private-header wrap. Plan a separate IDF bump (to v5.5.x) after v1.3 with `firmware/tests/prove_ee02_identity.sh`, the golden renders and a bench pass, and keep the `--wrap=esp_panic_handler` code isolated in one file so the bump has one obvious thing to re-check.

---

## 7. Installation (vendoring, no package installs)

```bash
# Firmware: copy from the pinned IDF tag in the build container, then note it in firmware/VENDOR.md
#   $IDF_PATH/examples/protocols/http_server/captive_portal/components/dns_server/{dns_server.c,include/dns_server.h}
#   qrcodegen C 1.8.0: https://github.com/nayuki/QR-Code-generator/tree/master/c  (qrcodegen.c, qrcodegen.h)
# Admin tool: qrcodegen Python 1.8.0 (single file qrcodegen.py, MIT) from the same repository, /python
# No change to server/requirements.in, server/requirements.txt or the dev locks.
```

---

## 8. Open items for the bench or for requirements (do not assume)

- Peak current of AP + HTTP + DNS, and whether to keep the AP up during a panel refresh. [L]
- Flash size added by the portal, measured against the 90% CI gate. [L]
- Whether `wifi_event_sta_disconnected_t` in 5.3.1 carries `rssi` (check `esp_wifi_types_generic.h`). [M]
- Real iOS and Android behaviour of the captive-portal sheet on the owner's phones (including Android Private DNS and the HTTPS probe limitation: the IDF example "will not redirect HTTPS requests"). Keep the plain URL `http://192.168.4.1` printed as static text on the panel as a fallback. [M]
- Whether `--wrap=esp_panic_handler` captures `pc` reliably for task watchdog and interrupt watchdog resets on ESP32-S3 (test with each `FAULT_INJECT` choice). [M]
- Retention of the firmware `.elf` per release for symbolisation. [L]
- Owner decisions listed in the seeds: can a user refuse an update, update time window, who is told of a failed update, whether the admin override ignores quiet hours.

---

## Sources

- ESP-IDF v5.3.1 Unified Provisioning (wifi_provisioning): https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-reference/provisioning/wifi_provisioning.html (schemes, client apps, no web client, single credential set) [H]
- ESP-IDF v5.3.1 Fatal errors: https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-guides/fatal-errors.html (panic options; no user hook documented) [H]
- ESP-IDF v5.3.1 `components/esp_system/panic.c`: https://raw.githubusercontent.com/espressif/esp-idf/v5.3.1/components/esp_system/panic.c (`esp_panic_handler` externally visible, `esp_reset_reason_set_hint` weak, shutdown handlers not run on the panic path) [H]
- ESP-IDF v5.3.1 System API: https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-reference/system/misc_system_api.html (shutdown handlers tied to `esp_restart`) [H]
- ESP-IDF v5.3.1 Wi-Fi guide (reason codes, APSTA channel priority): https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-guides/wifi.html [H]
- ESP-IDF v5.3.1 captive portal example: https://github.com/espressif/esp-idf/tree/v5.3.1/examples/protocols/http_server/captive_portal and its `main.c` and `dns_server.c` (public domain / CC0, 404 to 302 redirect, no option 114, `Unlicense OR CC0-1.0`) [H]
- Captive portal option 114 report: https://esp32.com/viewtopic.php?p=138172 and RFC 8910 https://www.rfc-editor.org/rfc/rfc8910 [M]
- ESP-IDF v5.3.1 temperature sensor driver: https://docs.espressif.com/projects/esp-idf/en/v5.3.1/esp32s3/api-reference/peripherals/temp_sensor.html [H]
- ESP-IDF support policy: https://github.com/espressif/esp-idf/blob/master/SUPPORT_POLICY.md ; v5.1 EOL advisory and v5.5 support to January 2028 via https://documentation.espressif.com/AR2025-007_End-of-Life_Advisory_for_ESP-IDF_v5.1_Release_Branch_EN.html and https://esp32.com/viewtopic.php?p=155421 [M]
- Project Nayuki QR Code generator (MIT; C and Python): https://github.com/nayuki/QR-Code-generator ; PyPI `qrcodegen` 1.8.0, 2022-04-17: https://pypi.org/pypi/qrcodegen/json [H]
- `segno` 1.6.6 (BSD, no dependencies), considered and not chosen: https://pypi.org/pypi/segno/json [H]
- Repository evidence read this session: `firmware/partitions.csv`, `sdkconfig.defaults`, `main/wifi.c`, `main/wake_record.c`, `main/wake_telemetry.h`, `main/nvs_schema.h`, `main/battery.c`, `provision.sh`, `flash.sh`, `server/history_db.py`, `server/wake_stats.py`, `server/pairing/code.py`, `server/sqlite_migrations.py`, `server/requirements.in`, `stub-server/byos_server.py`, `hardware/ENCLOSURE-VISIBLE-WINDOW.md`, seeds 013/014/017/018/019.
