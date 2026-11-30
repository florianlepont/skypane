# Architecture Research: v1.3 "Ready to give" integration

**Domain:** battery e-ink fleet frame (ESP-IDF firmware, OTA-only reach) plus a stdlib-Python server and companion
**Researched:** 2026-11-29
**Scope:** integration of SEED-013 items 4 and 6, SEED-014, SEED-017, SEED-018 and SEED-019 into the system described in `ARCHITECTURE.md`. Nothing here re-researches the existing design.
**Confidence:** HIGH on where the code is and what it does today (read directly); MEDIUM on the recommended designs; LOW on the few items marked "verify on hardware".

## Executive findings (read this first)

1. **The OTA registry is not fleet-aware, and that is the largest hidden dependency of the milestone.** `server/firmware/registry.py` holds one `schedule` per hardware type. `reconcile()` clears that schedule on the first `installed` event from any frame of the type, and `schedule.attempts` is counted across all frames. `update_view()` shows `_most_recent_device_entry()` (its own comment says "single-frame UI"), and the Update page is `ADMIN_ONLY`. With two or more frames of one type, the first frame to install silently stops the offer for the others. SEED-018 ("automatic by default, all frames at once, per-frame mode, admin override, pause switch") therefore needs a **persistent per-type target plus per-device state**, not a patch to the one-shot schedule. It must exist before any frame is handed to someone else, and before the connectivity firmware ships.
2. **The Wi-Fi credential store cannot be the `secret` partition.** The application treats `secret` as read-only on purpose (`enrol_secret.c`, `nvs_schema.h`), because it also holds the only copy of the enrolment secret. Wi-Fi setup writes to a new additive overlay in the default `nvs` partition (namespace `skypane`) and keeps `secret` as the fallback. Absence of `wifi_ssid` in `secret` becomes a legitimate "needs setup" state, where today it is a `step=config` failure.
3. **There is no coredump partition and none can be added over OTA** (`firmware/partitions.csv`; OTA writes only `ota_0`/`ota_1`). SEED-017's "crash record" must be built from RTC_NOINIT breadcrumbs, reset reason and heap figures, not from a core dump.
4. **A pairing code cannot go on a label.** `_issue_pairing_code()` in `stub-server/byos_server.py` keeps the plaintext only in the panel pixels, stores a salted hash, and the code expires after 1800 s (`pairing/code.py`). The label carries a stable id (MAC-derived) and a QR to the Add-a-frame page, never the code.
5. **Two things in the seeds are stale.** (a) SEED-019's "Caddy tailer may ingest other frames' lines" no longer applies: commit 6d070272 moved `device_health` writes into the device server (`_record_device_health`), and `server/poll_cycle.py` and `server/history_db.py` no longer mention Caddy. (b) SEED-018 says the owner picks a release on the Update page; in code the Update routes are `ADMIN_ONLY` (`companion/routes.py`).
6. **Build order is dictated by OTA reach.** Server and companion changes deploy immediately; firmware changes cost a manual tag, unsigned CI artifact, local signing, deploy import, schedule cycle each. Do all server-side tolerance first, ship a small observability firmware release, soak it, then ship the connectivity release (the only release whose bug costs a cable visit in someone's home).

## System overview (what changes)

`[N]` new, `[M]` modified, unmarked unchanged.

```
OWNER MACHINE (macOS, USB, Docker, signing key)
  scripts/frame_prep.py [N] ──► firmware/build.sh, flash.sh / flash-second.sh [M: accept a release image],
        │                        provision.sh [M: --no-wifi, machine-readable summary]
        │ ssh                    scripts/frame_label.py [N] (label PNG/PDF)
        ▼
VPS ───────────────────────────────────────────────────────────────────────────────────
  stub-server/fleet_cli.py            register-pending (unchanged argv), pending-list (first-contact check)
  stub-server/byos_server.py [M]      display: + X-Diag parse, + per-device update offer policy,
        │                             + calibration hold; log: + store bounded device events
        ├─ server/diag_report.py [N]            strict X-Diag parser (leaf, stdlib)
        ├─ server/history_db.py [M]             + DIAG columns, + device_events, + device_health_hourly,
        │                                         + retention/rollup, + archive-before-wipe
        ├─ server/firmware/registry.py [M]      + persistent target, per-device attempts, pause/critical
        ├─ server/firmware/offer_policy.py [N]  pure: (target, device policy, device state) -> offer|None
        ├─ server/device_config.py [M]          + update_mode, + visible_window override, + calibration flag
        ├─ server/hardware.py [M]               + profile_for_device(profile, device_config)
        ├─ server/plane/render/hold_screens.py [M] + calibration ruler hold
        └─ companion/
             pages/update_policy_card.py [N]    owner/co-manager: mode, accept, state
             pages/update_page.py [M]           admin: fleet-aware (per-type target, pause, per-device table)
             pages/setup_wizard.py [N]          step registry (v1.4 adds steps)
             diag_view.py + fleet frame card [N/M] admin-only diagnostics
             export_api.py [M]                  devices listing, paging/streaming, hardware_type
             calibration_page.py [N]            four edge readings -> device_config
             health_signals.py [M]              plain-language state from diag (no raw values)
DEVICE (ESP32-S3)
  main/diag_state.c/.h [N]            RTC_NOINIT stage breadcrumb + crash record; NVS failure ring
  main/wake_telemetry.c [M] / diag_telemetry.c [N]  X-Diag formatter (own bound, own agreement test)
  main/api_client.c [M]               + X-Diag header; + /device/v1/log upload on fault (optional)
  main/creds.c, enrol_secret.c [M]    candidate list: overlay networks first, provisioned network last
  main/wifi_overlay.c [N]             NVS overlay read/write (never touches `secret`)
  main/wifi_setup.c [N]               SoftAP + captive DNS + HTTP portal + timeout
  main/setup_screen.c + mask [N]      on-device screen with join QR (like fault_screen.c)
  main/state_machine.c, app_main.c [M]  setup-mode entry, same-wake continuation into the poll
  main/wake_guard.c, wake_deadline.h [M] setup wake budget (see Pattern 4)
  main/nvs_schema.h [M]               new overlay keys, diag ring key
```

## Component responsibilities: new vs modified

| Component | New / Modified | Responsibility | Key integration constraint |
|---|---|---|---|
| `server/diag_report.py` | N | Strict parse of `X-Diag` into columns plus event tokens; drops the whole header on any violation, like `wake_stats.py` | Leaf, stdlib only, because byos imports it from the release root |
| `device_events` table, DIAG columns in `history.db` | N (additive) | Rare events (crash, failed-wake ring) as rows; per-wake scalars (min free heap) as nullable columns | History policy is `idempotent`/`keep`: `CREATE TABLE IF NOT EXISTS` and `add_column_if_missing`, **no `user_version` bump** |
| `device_health_hourly` + rollup/prune | N | Retention (SEED-019 step 1) | Runs beside `prune_poll_cycles` in `poll_cycle._write_trace`; backup already includes every `history.db` |
| `companion/export_api.py` | M | Devices listing, hardware type, paging, token policy | Currently one device per request, one global token, 100,000-row cap, whole body in memory (`_render_lines`) |
| `server/firmware/registry.py` | M | Persistent per-type `target`, `paused`, `critical`; per-device attempts and state | `registry.lock` plus `_device_report_lock` ordering in `_record_device_report_and_offer` must be kept |
| `server/firmware/offer_policy.py` | N (extract) | Pure offer decision incl. per-device mode | `compute_offer()` today has no policy input and deliberately no quiet-hours input |
| `device_config.json` keys | M | `update_mode`, `update_approved_version`, `visible_window`, `calibration_until` | Same fail-open reader pattern as `read_led_enabled()`; no `fleet.db` schema step |
| `scripts/frame_prep.py` | N | Orchestrate build/flash/provision/register/first-contact | Runs on the owner's machine only; wraps the existing shell scripts, does not reimplement them |
| `companion/pages/setup_wizard.py` | N | Step registry after pairing | Builds on `user_pairing.handle_post` which today redirects to `/devices/<id>/?flash=frame_paired` |
| `wifi_overlay.c`, `wifi_setup.c`, `setup_screen.c` | N | Wi-Fi setup | Radio and panel never up together (existing rule: Wi-Fi off before the blit) |
| `wifi.c`, `creds.c`, `enrol_secret.c`, `state_machine.c`, `app_main.c` | M | Candidate list, setup entry, same-wake continuation | Log Line Contract tokens frozen; new tokens must be listed in `firmware/VENDOR.md` (`check_log_contract.sh`) |
| `firmware/provision.sh` | M | `--no-wifi` (writes only enrolment secret and `api_base`); machine-readable summary | Today `--wifi-ssid` and `--api-base` are both REQUIRED, and `validate_ssid` runs unconditionally |

## Recommended structure (additions only)

```
server/
  diag_report.py                 # X-Diag parser (leaf)
  firmware/offer_policy.py       # pure offer decision
  firmware/capabilities.py       # fw_version -> feature flags (wifi_setup, diag_v1)
companion/
  diag_view.py                   # admin diagnostics view model
  calibration_page.py            # four readings -> device_config.visible_window
  pages/setup_wizard.py          # step registry
  pages/update_policy_card.py    # owner/co-manager card (keeps update_page.py under its size guard)
scripts/
  frame_prep.py                  # admin orchestrator (stdlib only, function-size gate applies)
  frame_label.py                 # label rendering
  vendor/qrcodegen.py            # single-file MIT QR encoder (same author as the C one below)
firmware/main/
  diag_state.c/.h, diag_telemetry.c/.h
  wifi_overlay.c/.h, wifi_setup.c/.h, setup_screen.c/.h, setup_screen_mask*.h
  third_party/qrcodegen.c/.h     # on-device QR for the join code (MIT; list in VENDOR.md/NOTICE)
firmware/tests/
  test_diag_telemetry.c, test_wifi_overlay.c   # run_host_tests.sh picks up test_<name>.c -> main/<name>.c
server/
  test_diag_firmware_agreement.py  # same pattern as test_wake_stats_firmware_agreement.py
```

Rationale: every new pure rule is host-testable C or stdlib Python, because both CI paths (`run_host_tests.sh`, pytest) are hardware-free, and the existing agreement-test pattern is the only thing that keeps firmware and server limits from drifting.

## Feature-by-feature integration

### 1. SEED-017 Remote diagnostic telemetry

**Transport: a new header `X-Diag`, not new keys in `X-Wake-Stats`.**
- `parse_wake_stats()` drops the *whole* header on any violation. Sharing it would let one bug in a new field erase the existing boot/Wi-Fi/draw timing columns. A second header isolates the blast radius.
- Both ends keep their own bound: `FP_WAKE_STATS_MAX_LEN` (192) equals `WAKE_STATS_MAX_BYTES` (192) today, with a worst case of 173 bytes. Give `X-Diag` its own constant pair and an agreement test that compiles the real firmware formatter with `cc`, like `server/test_wake_stats_firmware_agreement.py`.
- Ordering: the server must accept `X-Diag` (and tolerate its absence) **before** firmware sends it. Old firmware sends nothing; new firmware against an old server would just have the header ignored (byos reads only named headers), so the risk is low either way.

**Gap-by-gap mapping**

| Seed gap | Where it lives on the device | Where it lands on the server | Notes |
|---|---|---|---|
| 1 Crash cause | `RTC_NOINIT_ATTR` record: last stage id set at each `fp_wake_checkpoint()` and stage entry, reset reason, consecutive-reset count, magic + checksum (same pattern as `fp_wake_record_t`) | `device_events(kind='crash', code=stage, detail=reset reason)` | **Program counter is not recommended.** No coredump partition exists and partition tables are not OTA-able. A panic-hook PC capture in IDF 5.3.1 was not verified (LOW); the stage breadcrumb answers "where" at the granularity the log contract already uses. |
| 2 Memory | `esp_get_minimum_free_heap_size()` and PSRAM equivalent read at sleep entry; carried in the same RTC record as the wake record | DIAG columns on `device_health` | A leak shows as a falling minimum across wakes. |
| 3 Wi-Fi failure detail | Last disconnect reason code and channel from the existing `on_event` handler in `wifi.c` | DIAG columns | **BSSID conflicts with the seed's own privacy rule** (it can geolocate a home). Send channel and reason code only; if roaming detection is wanted, send 4 hex of a hash. |
| 4 Panel faults | Busy-timeout and driver error counters in `panel.c`/`epd*.c`, reset only on report | DIAG columns | Counters, not logs. |
| 5 Failed wakes before first request | Small ring (<= 4 entries of step token + backoff_n) in the default `nvs` partition | `device_events(kind='failed_wake')` on the next successful wake | **Piggyback the ring write on the NVS commit `fail_and_sleep()` already does** for `FP_NVS_BACKOFF_N`: no extra flash write, no extra wake time. |
| 6 Logs | Not recommended in v1.3. If wanted: last-wake log tail posted to `POST /device/v1/log` only after a fault | `/device/v1/log` (64 KB body cap) currently only `print()`s entries and the firmware never calls it | Needs a bounded store, per-device rate limit and a retention rule first; defer unless the first soak shows the counters are not enough. |

**Server storage and read-out**
- Scalars as nullable columns through the existing `_add_missing_*` mechanism; events as a table in `_create_initial_schema` (idempotent, race-tolerant, no version bump, exactly as `route_lookups` was added).
- Keep DIAG columns in their own tuple (`DIAG_COLUMNS`), **not** in `WAKE_COLUMNS`: that tuple is shared by `parse_wake_stats`, `_DEVICE_HEALTH_INSERT_SQL` and the battery-history export.
- Companion: admin-only diagnostics card on the fleet frame detail (raw counters and events). Owners and co-managers get only plain-language state through `health_signals.collect_anomalies`. No new raw value reaches a non-admin page.
- **Privacy disclosure belongs here, not at the end:** `COMPLIANCE.md` has no device-telemetry section (SEED-019 finding). Write it in the same phase that widens collection.

**Energy:** two headers and an RTC write are cheap relative to a TLS session, but the seed requires measuring with the Phase 47.1 method (`hardware/WAKE-ENERGY.md`). Treat that as an acceptance gate, not a nicety.

### 2. SEED-018 Update policy

**Why the existing registry cannot carry it** (all in `server/firmware/registry.py`):

| Today | Consequence at 2+ frames of a type |
|---|---|
| One `registry["schedule"]` per type; `reconcile()` sets it to `None` on the first `installed` event for the current schedule id | Remaining frames stop being offered the release |
| `schedule.attempts` is incremented by any frame's counted failure; `MAX_ATTEMPTS = 3` then `state = "failed"` | One flaky frame marks the release failed for everyone |
| `acknowledged()` looks at the newest event "across every device"; cancel refuses once any frame was offered | Admin cannot withdraw the offer for frames that have not started |
| `update_view()` uses `_most_recent_device_entry()` | Page shows one frame |
| `compute_offer()` has no per-device policy input | No "ask me" |

**Recommended model**
- Registry per type gains a **persistent `target`** (`version`, `sha256`, `published_at`, `critical`, `paused`). `schedule` stays as the one-shot "install this now" admin action for backward compatibility, implemented as "set target + critical".
- Offer decision is a **pure function** in `server/firmware/offer_policy.py`: inputs are the type's target, the device's own entry (`fw_version`, events, per-device attempts), the device policy (`update_mode`, `update_approved_version`), `battery_low_active`. It keeps `compute_offer()`'s existing refusals (battery low, floor, reported version below floor, already on target) and adds: `paused` withholds everything, `ask` requires `update_approved_version == target.version` unless `critical`.
- **Per-device attempts and state** derived from that device's own events (the device report already stores up to 50 per device), not from the registry. A device that failed three times stops being offered; the release is not marked failed globally.
- **Fleet circuit breaker (answers SEED-018 open question 4):** `reconcile()` (run by the poll loop via `apply_reconcile_all`) counts distinct frames that report `rollback` or `fail-*` for the current target and sets `paused` when the count crosses a threshold; the offer stops for frames that have not started. This is the only protection that scales with "all frames at the same time", because a trial rolling back is reported within one wake of the first install. A manual pause switch on the admin page does the same by hand.
- **Mode storage:** `update_mode` (`auto` default, `ask`) and `update_approved_version` in the frame's `device_config.json`, read by byos with the fail-open pattern of `read_led_enabled()`. **Do not add a `fleet.db` column**: a schema step 6 would repeat the schema-5 rollback hazard (previous release refuses the file; recovery is a restore).
- **Quiet hours:** unchanged in code. A frame in quiet hours simply wakes later because `quiet_hours_sleep_s()` extends `sleep_s`; the offer itself has no quiet-hours input and the admin override needs none. "Automatic inside a night window" (open question 2) would fight that: a frame with quiet hours on wakes only at the end of the window. Recommend "at the next wake" and recording the trade-off, rather than adding a window input.
- **Notices (open question 3):** the application sends no email (SEED-012 delivery note). Notices are in-app: a banner via the existing `companion/pages/home_notice.py` for the owner and co-managers ("update installed", "update failed, frame stays on X"), plus the admin per-device table. Cheap and consistent.
- **UI split:** the Releases page stays `ADMIN_ONLY` and becomes fleet-aware (per-type target, pause, critical, per-device table). The owner card lives in the frame's own page under `OWNER_DEVICE` access, in a new module so `update_page.py` (885 lines) stays under the companion size guard (`companion/test_structure_guards.py`).
- **Capability gating:** add `server/firmware/capabilities.py` mapping a reported `fw_version` to features (`diag_v1`, `wifi_setup`). The wizard and policy UI use it to hide steps a frame cannot perform yet. The version helpers (`parse_version`, `at_or_above_floor`) already exist.

### 3. SEED-013 item 6 Wi-Fi setup (firmware, OTA-only)

**Choice: SoftAP plus captive portal, not BLE.** A phone browser works on every phone with no app; BLE provisioning would need a native app on iOS, plus a BLE stack in flash and RAM next to Wi-Fi coexistence. Only `esp_http_server` and a small DNS responder are added to `REQUIRES` in `firmware/main/CMakeLists.txt`.

**Credential store**
- New overlay keys in the default `nvs` partition, namespace `skypane` (`nvs_schema.h`): up to three networks (ssid, pass, last-success). `wifi_overlay.c` is the only writer.
- `fp_device_creds_load()` becomes a **candidate list**: overlay networks (most recent first), then the provisioned `secret` network. A frame already working keeps working; a wiped default `nvs` (the `nvs_flash_erase` recovery in `app_main.c`, or `provision.sh --reset-device-state`) falls back to the provisioned network. The static-IP set stays bound to the provisioned network only.
- The `secret` partition stays write-never from the application. Corrupting its only copy of the enrolment secret would orphan a frame until a cable visit, and NVS in a 0x3000 partition has almost no spare pages.
- State distinction to add in `creds.c` (pure, host-testable): `wifi_ssid` **absent and no overlay** = `needs_setup` (enter setup mode); **present but invalid** = `FP_ERR_CONFIG` as today. This keeps the safety property in the current comment ("a missing key must not silently join an open network") because setup mode never joins anything on its own.
- Passwords never leave the phone-to-frame hop and are never logged or sent in a header (already the project rule; add a host test that the formatters cannot be handed one).

**Entry (no button on either board):**
1. Unprovisioned first boot (`needs_setup`): enter setup immediately. This is the "Ready to give" path: the admin tool provisions with `--no-wifi`, the recipient does Wi-Fi on a phone.
2. Repeated Wi-Fi failure: after `backoff_n` crosses a threshold *and* at most once per ~24 h, so a router outage does not turn into a battery-draining loop (setup mode is the most expensive thing the frame can do while awake). Thresholds are to be measured, not guessed.
3. Power-on boot with no successful join since boot (battery reconnect). Whether a Reset-button press is distinguishable from battery connect on these boards is **unverified**; do not make it load-bearing.

**Screen and QR:** a static mask for the words (generated like `gen_fault_screen.py`, with the same raqm drift caveat in `MEMORY`: regenerate in `python:3.14` plus `libraqm0`), plus a **runtime-drawn QR** carrying `WIFI:T:WPA;S:<ssid>;P:<per-session passphrase>;;`, because the passphrase is random per session. That needs an on-device QR encoder (small MIT `qrcodegen`) and a minimal digit font for the SSID text, which the fault screen does not need. SSID: `SkyPane-` plus 4 hex of the MAC. The SoftAP is WPA2 with the per-session passphrase, so the Wi-Fi password the user types crosses an encrypted link. The panel redraw takes ~31.5 s, so the screen is drawn once per setup episode, using a new image-hash sentinel of the `fault:no-connection` shape (never a `sha256:` value).

**Flow inside one wake:** after the user submits and the join succeeds, the frame **continues the same wake** into `setup`/`display`. For an unclaimed frame this blits the pairing screen (the frame polls every `PENDING_SLEEP_S` = 300 s otherwise, which would make the user wait up to 5 minutes for a code). The panel guard's 60 s minimum spacing already allows an in-wake wait.

**Hard constraints found in code**
- `wake_guard.c` carries three `_Static_assert`s tying `CONFIG_SKYPANE_WAKE_BUDGET_S` (default 460) to `FP_WAKE_WORST_CASE_S` and `FP_WAKE_OTA_WORST_CASE_S` in `wake_deadline.h`. A setup window of several minutes must be its own **wake class with its own budget and watchdog feeding**, not a lengthening of the normal budget. Skipping this makes `on_wake_deadline` kill setup mid-form.
- Log Line Contract: new `poll fail step=` tokens (for example a setup timeout) must be added to `firmware/VENDOR.md` or `firmware/tests/check_log_contract.sh` fails. The outcome token also travels in `X-Wake-Stats` `p_out` (grammar `[a-z0-9-]{1,16}`).
- Image budget: CI fails above 90 percent of the 0x250000 OTA slot (`firmware.yml`). Check the headroom on the current build before committing to the HTTP server plus QR plus DNS additions; the actual size was not measured in this research.
- **The `firmware/tests/prove_ee02_identity.sh` guard is for releases that must leave the live frame's image unchanged.** The v1.3 firmware intentionally changes the EE02 image, so that gate is not the right proof here. The proof to substitute: a bench check that a frame provisioned the old way still joins its provisioned network after the update.
- The OTA trial mechanism is a real safety net for the connectivity release: `fp_ota_confirm_if_pending()` runs only as the last step of the first *healthy* wake, so a build whose Wi-Fi never connects is rolled back by the bootloader on the next wake. It does not protect against a build that connects but misbehaves later.

### 4. SEED-014 Admin flashing tool, label, calibration

**Where it lives:** on the owner's machine, because it needs USB serial, Docker (for `build.sh` and the NVS generator) and the signing key. Not in the companion (a VPS has none of these). Put it at `scripts/frame_prep.py` (stdlib Python, under the existing ruff, mypy and function-size gates, tests beside it like `scripts/test_*.py`).

**Chain (wraps existing scripts, adds no new flashing logic):**
1. Choose hardware type (`SKYPANE_BOARD`: `ee02` or `second`) and release; refuse when the port or MAC matches `SKYPANE_LIVE_FRAME_PORT`/`SKYPANE_LIVE_FRAME_MAC` (reuse the guard in `provision.sh`/`flash-second.sh`, do not duplicate it).
2. Flash: `flash.sh` or `flash-second.sh`. **Open decision (research flag):** which bytes. `flash.sh` flashes the locally built `build-*/` set and refuses an image that does not verify against the committed public key; releases are built unsigned in CI and signed by the owner's `scripts/fw_publish_signed.py`. The tool must either flash a locally built and locally signed image, or combine a published signed app image with the bootloader and partition table from a local build. Pick one before planning; the first image on a board is always cable-flashed (`firmware/SIGNING.md`).
3. Provision: `provision.sh`, which already generates the enrolment secret locally and prints only its SHA-256. Add `--no-wifi` and a stable machine-readable summary line so the tool does not scrape prose; the secret is never printed (keep it that way and test it).
4. Register on the VPS: `fleet_cli.py devices register-pending --mac M --secret-sha256 H --hardware T` over ssh, as `provision.sh` prints today. **Test the real argv** by running the tool's constructed command through `fleet_cli.build_parser()`; deploy tests that stub CLIs have already let an argv bug reach production once (memory: stubbed CLI contracts).
5. First-contact check: poll `devices pending-list` over ssh for the new pending row's `last_seen_at`, `fw_version`, `battery_mv` (`touch_pending` writes them on every pending poll). The panel's pairing code is **not readable server-side** (hash only), so "shows its pairing code" is confirmed by the row appearing, not by reading the code.
6. Batch mode: loop steps 2-5 with a fresh confirmation (typed MAC) per frame; never reuse a secret.

**Label:** MAC-derived short id, hardware type, and a QR to the companion's Add-a-frame page (`/pair-frame`), **without the code**. The code is read from the panel at hand-over and renewed by the frame when it expires (the page already tells the user to press Reset). QR generation: vendor one MIT single-file encoder under `scripts/vendor/` rather than adding a dependency, because `server/requirements*.txt` are hash-locked and CI-checked.

**Calibration:**
- Data: `device_config.json` key `visible_window` `{x, y, width, height}`, validated like the other config keys, taking precedence over `HardwareProfile.visible_window`. Today the window is a frozen profile value (`server/hardware.py`, EE04 `VisibleWindow(x=48, y=30, width=702, height=448)`) consumed in `server/plane/render/layout.py`, `server/pairing/image.py` and `companion/theme_preview.py`.
- Seam: add `hardware.profile_for_device(profile, device_config)` returning `dataclasses.replace(profile, visible_window=...)` and call it where each path resolves its profile, instead of editing the three consumers. The pairing screen of an *unclaimed* frame has no `device_config` yet and keeps the type default, which is fine.
- Ruler image: a new hold screen in `server/plane/render/hold_screens.py` activated by a time-boxed `calibration_until` in `device_config.json`, highest priority in `poll_cycle.run_hold_cycle()`. It reaches the frame at its next wake, so the page must say so (the minimum wake interval is 60 s).
- Entry of the four readings: an admin-only page (`companion/calibration_page.py`) with two-language strings under `companion/i18n_fr/`; or a flag in `frame_prep.py`. Prefer the page, because the reading happens on the assembled frame, after pairing, where the frame exists in `fleet.db`.
- Design note for the roadmap: the window depends on the mat or enclosure, not on the individual frame. Per-frame storage is what the owner asked for; per-enclosure variants of the profile would also work and avoid a calibration step per frame. Flag as a decision, not a recommendation to change.

### 5. SEED-013 item 4 Getting-started wizard

- **Current state:** the Add-a-frame page is already a two-step page (name, then pairing code, `companion/pages/pair_frame_page.py`, `companion/user_pairing.py`). After a successful claim it redirects to `/devices/<id>/?flash=frame_paired`.
- **Shape:** a step registry (`companion/pages/setup_wizard.py`) entered from that redirect. Each step is an existing settings form (location or runway through `detection_page`/`place_page`, look through `settings/layout_picker.py`, wake interval), wrapped with progress and a Next link. Steps are **stateless**: "needs setup" is derived from `device_config.json` (no detection configured), so a half-finished wizard resumes by itself. No server-side wizard state, no new table.
- **v1.3 steps:** Wi-Fi guidance (what the frame screen shows, only for frames whose `fw_version` has `wifi_setup`), pair, name, location or runway, optional calibration (admin only), done. Mode, orientation and first-photos are v1.4 steps; the registry must accept them without a rewrite, nothing more.
- **Dependency:** the Wi-Fi step's content depends on the connectivity firmware existing; the rest can ship earlier. Build the wizard last so it composes the real journey.
- SEED-012 (admin invite creates the Auth0 account) is already delivered (`companion/auth0_management.py`); the wizard assumes a signed-in user.

### 6. SEED-019 Battery telemetry retention and read-out

**Retention (step 1)**
- Raw `device_health` rows for N days (to be set by the owner; 60 is a reasonable start), then roll up into `device_health_hourly` (`hour`, `n`, `mv_min`, `mv_avg`, `mv_max`, `rssi_avg`, `fw_version`, wake-timing averages). A separate table is cleaner than deleting down to sparse rows, because `device_health` has `UNIQUE(ts, battery_mv)` with `INSERT OR IGNORE`.
- Run it daily per frame, gated by a `meta` key, next to `prune_poll_cycles` in `server/poll_cycle.py` (`_write_trace`). WAL plus the 5000 ms busy timeout already cover the device server writing the same file.
- SQLite does not shrink on `DELETE`; steady state is bounded because freed pages are reused. Do not promise smaller backup files from pruning alone.
- **Lifecycle:** `reassign_frame` and re-activate wipe the frame's history; `devices remove` removes only the `fleet.db` row and leaves an orphaned directory the export then 404s on. Add an archive step (copy `history.db` to a new quarantine directory) before a wipe, and add that directory to the backup allow-list (`INCLUDE_DIRS`; unlisted entries are reported as drift by design).

**Read-out (step 2)**
- Add `GET /api/export/devices` (id, hardware type from `fleet.db`, state, last seen, `fw_version`) so a reader no longer needs ids from elsewhere.
- Streaming and paging: replace the `MAX_ROWS = 100000` hard failure (413) and whole-body `_render_lines` with a cursor (`since` plus last `ts`) and incremental writes. Keep the strict one-parameter validation style; extend `parse_since_and_device` rather than loosening it.
- Hardware type is joined from `fleet.db` at read time, not stored per row.
- **Token scope:** the single `SKYPANE_EXPORT_TOKEN` reads every frame. A scoped-token store would need a `fleet.db` step (rollback hazard) or a second env token. Recommend deferring scoped tokens until a second holder exists, and documenting that the token is full-fleet; owner decision.
- The Caddy-tailer attribution question in the seed is resolved by commit 6d070272; the stale wording still survives in a `history_db._stored_since` docstring ("battery-log tailer"), worth correcting in passing.

**Reference per hardware type (step 3)**
- Mostly measurement and documentation. Code touch points are data only: `BatteryProfile` and `BatteryProvenance` in `server/hardware.py`, per-type curves via `device_policy`, shared by the frame and `companion/battery.py`. **Do not change the legacy (live frame) curve** without the owner's agreement (seed "Must not break").
- A per-unit ADC offset (the one 4.12 V vs 4098 mV comparison) would be a new `device_config.json` field applied in the shared percentage path; optional, and only after the reference points exist.
- Refinement from fleet telemetry is an offline script over the export (`scripts/`), not production code.

## Data flow changes

**Telemetry in (per display request):** device sets `X-Rssi`, `X-Battery-Mv`, `X-Fw-Version`, `X-Boot-Reason`, `X-Ota-Result`, `X-Wake-Stats` (unchanged) plus `X-Diag` (new). `byos_server._handle_display` → `_record_device_health(ctx.state_dir, ...)` parses both headers independently and writes one `device_health` row (DIAG columns NULL when the header is absent or invalid) plus zero or more `device_events` rows, in the requesting frame's own `history.db`.

**Update offer (per display request):** today `_record_device_report_and_offer` → `_offer_for_type` → `compute_offer(registry, entry, battery_low_active, base_url)`. New: the same call site passes the device's policy read from `device_config.json` and the registry's target; the pure `offer_policy` decides; the `offered` event is still written inside `registry_lock` + `_device_report_lock` in the same order. `reconcile()` continues to run in the poll loop.

**Wi-Fi setup (device only):** phone ↔ frame SoftAP only. Nothing about the home network, SSID or password reaches the server. The first thing the server sees is the normal pending poll, which issues the pairing code.

**Hand-over (end to end):** `frame_prep.py` flash, provision `--no-wifi`, register-pending, first-contact check, label → recipient powers frame → setup screen QR → phone joins SoftAP, picks home Wi-Fi → same wake continues → pending poll → pairing code on panel → recipient enters it in the wizard → claim (`fleet_ops.claim_pairing_code`) → wizard steps.

**Retention:** device server writes raw rows → poll process rolls up and prunes daily → backup carries both tables.

## Patterns to follow

1. **Strict, bounded, whole-header-or-nothing parsing with a compiled agreement test.** Copy `wake_stats.py` plus `test_wake_stats_firmware_agreement.py` for `X-Diag`.
2. **Additive history schema.** New columns and tables go through `add_column_if_missing` and `CREATE TABLE IF NOT EXISTS`, idempotent and race-tolerant, no version bump. Reserve `fleet.db` steps for things that truly need them, because each one makes the previous release unable to open the file.
3. **Pure decision functions on both sides.** `fp_ota_decide` (C) and `compute_offer` (Python) are pure and unit-tested; keep `offer_policy.py` and the creds candidate list the same.
4. **A distinct wake class for long, user-driven states.** Do not stretch the normal budget; give setup mode its own deadline, watchdog feeding and a bounded exit that falls through to the normal backoff.
5. **Sentinel image hashes for on-device screens** (`FP_FAULT_SCREEN_HASH` style), written whatever the draw result, so the first healthy poll always redraws the real picture.
6. **Fail-open readers for device config in byos** (`read_led_enabled`), documented default per key.
7. **Wrap, do not reimplement, the shell tooling.** The live-frame guards and signature check in `flash.sh`/`provision.sh` are load-bearing.

## Anti-patterns to avoid

| Anti-pattern | Why bad | Instead |
|---|---|---|
| Writing Wi-Fi credentials into the `secret` partition | One corrupted write loses the only enrolment secret; breaks the "application never writes secret" invariant | Overlay in default `nvs`, `secret` as fallback |
| Adding a coredump partition for crash data | Partition table is USB-only; creates two classes of frame | RTC_NOINIT breadcrumb, reset reason, heap figures |
| Putting new telemetry keys into `X-Wake-Stats` | One violation drops existing timing columns | Separate `X-Diag` |
| Adding `update_mode` as a `fleet.db` column | Schema step makes previous release refuse the file | `device_config.json` |
| Printing a pairing code on the label | Code is hashed server-side and expires in 30 minutes | Stable id plus QR to `/pair-frame` |
| Extending `update_page.py` for the owner card | 885 lines, size guard in `companion/test_structure_guards.py` | New module |
| Reading raw BSSID/SSID into telemetry | Geolocates a home; the seed's own privacy rule forbids it | Channel and reason code only |
| One release that carries diagnostics and Wi-Fi setup | A connectivity bug hides the instrument that would diagnose it | Two releases, observability first |
| Setup mode that re-enters on every failed wake | Drains a battery during a router outage | Rate-limit per day; measure with the 47.1 method |

## Scalability considerations

| Concern | Now (2 frames) | ~100 frames | ~1000 frames |
|---|---|---|---|
| `device_health` growth | Unbounded, small | Seed estimate about 20 MB/frame/year at 12 wakes/hour (unverified) so ~2 GB/year | Retention and rollup mandatory; ~20-100 GB/year raw otherwise |
| Nightly backup | One tar.gz of everything | Grows with history, 14 copies kept | Rollup shrinks the steady state; revisit incremental |
| Device-server writes | One sqlite open per display request | Fine | Per-request open of a per-frame file is the first thing to measure |
| Offer decision | Reads `device_report.json` (single file, 50 events/device) | Fine | Whole-file rewrite under a lock on every poll becomes contended; out of v1.3 scope, note it |
| Export | One device per request, in memory | Needs listing and paging | Needs streaming and a scoped-token decision |

## Suggested build order (given OTA-only firmware reach)

Dependency logic: anything the server must tolerate ships first; each firmware release is a manual cycle (tag, CI artifact, local signing with `scripts/fw_publish_signed.py`, deploy import, schedule), so use exactly two; the connectivity release is the risky one and goes last among firmware.

| Order | Work | Why here | Deploys via |
|---|---|---|---|
| 1 | **Retention, lifecycle archive, read-out** (SEED-019 steps 1-2) | The table is already unbounded and two lifecycle actions destroy it; new diagnostics widen it | Normal deploy |
| 2 | **Diagnostics server half plus COMPLIANCE.md telemetry section** (SEED-017 server, companion admin card, disclosure) | Must exist before any firmware sends `X-Diag`; privacy disclosure belongs with the widening | Normal deploy |
| 3 | **Fleet-aware update policy** (SEED-018): persistent target, per-device attempts, pause and circuit breaker, owner card, admin table, notices, `capabilities.py` | Prerequisite for handing out a frame and for safely shipping the connectivity release (pause and rollback visibility) | Normal deploy |
| 4 | **Admin tool, label, calibration data model** (SEED-014), first without `--no-wifi` use | Independent of firmware features; calibration is server-only; can run in parallel with 1-3 | Owner machine plus normal deploy |
| 5 | **Firmware release 1: observability** (SEED-017 firmware half: `X-Diag`, RTC breadcrumb, heap, Wi-Fi reason, failure ring) | Smallest firmware change; it is the instrument for release 2. Soak on the owner's two frames and read the data | OTA, owner frames first |
| 6 | **Firmware release 2: Wi-Fi setup** (overlay store, SoftAP portal, setup screen and QR, `--no-wifi` provisioning, setup wake class) | Highest risk (touches connectivity), needs 3 (pause and rollback visibility) and 5 (diagnostics) | OTA after soak; hold the target unpublished until the two owner frames have run it for a set period (this respects the "no staged rollout" decision because no other frames exist yet) |
| 7 | **Wizard** (SEED-013 item 4) | Composes the real journey: needs the Wi-Fi step content from 6 | Normal deploy |
| 8 | **Battery reference per type** (SEED-019 step 3) | Measurement-driven, data only; benefits from fleet data from 5 onward | Docs plus profile data |

Parallelism: 1, 2 and 4 can proceed together (they touch different modules: `history_db.py`/`export_api.py`, `diag_report.py`/byos, `scripts/`). 3 touches `registry.py`, `byos_server.py` and `update_page.py`; keep it away from 2 in time because both edit `byos_server.py`'s display path.

**Gates every firmware release repeats:** `firmware/tests/run_host_tests.sh`, `check_log_contract.sh` (new step tokens in `VENDOR.md`), `check_production_config.sh`, the 90-percent OTA-slot size check, bench run on both boards, OTA to the live frame, then publish.

## Research flags for phases

| Phase | Flag | Reason |
|---|---|---|
| 3 Update policy | Needs deeper design | Registry redesign touching locks and the offer contract; the circuit-breaker threshold and the "ask me" refuse-or-postpone rule are owner decisions |
| 5 Observability firmware | Verify on hardware | Panic-hook PC capture in IDF 5.3.1 unverified; RTC_NOINIT survival across each reset class; measured energy cost of two headers |
| 6 Wi-Fi setup | Needs deeper research | SoftAP and captive-portal behaviour on current iOS and Android; on-device QR and digit font; Reset-button versus battery-connect distinguishability; thresholds for entry rate-limit; setup wake budget; app image size headroom |
| 4 Admin tool | Needs a decision | Which bytes are flashed (local build and sign versus published signed image plus local bootloader) |
| 1 Retention | Standard | Same mechanism as `poll_cycles` pruning |
| 7 Wizard | Standard | Existing forms and an existing pairing page |
| 8 Battery reference | Measurement | Not an architecture risk |

## Confidence assessment

| Area | Confidence | Notes |
|---|---|---|
| Existing code facts (registry, offer, headers, creds, partitions, pairing code) | HIGH | Read directly from `server/firmware/registry.py`, `stub-server/byos_server.py`, `firmware/main/*`, `partitions.csv` |
| Update-policy design | MEDIUM | Follows from the code; exact thresholds and refusal rules are open |
| Wi-Fi setup design | MEDIUM | SoftAP versus BLE reasoning is sound; phone and OS behaviour, image size and entry thresholds not tested |
| Diagnostics design | MEDIUM-HIGH | Header and storage pattern proven in-repo; PC capture LOW |
| Admin tool | MEDIUM | Existing scripts well understood; flashing-bytes decision open |
| Retention and read-out | HIGH on mechanism, LOW on volume | Growth figures come from the seed's estimate, not from a measurement |

## Sources

- `ARCHITECTURE.md`, `.planning/PROJECT.md`, `.planning/notes/milestone-plan-v1-3-v1-4.md`
- Seeds: `SEED-013`, `SEED-014`, `SEED-017`, `SEED-018`, `SEED-019` in `.planning/seeds/`
- Firmware: `firmware/main/{api_client,wake_telemetry,wake_record,enrol_secret,creds,state_machine,app_main,wifi,wake_guard,nvs_schema,ota,ota_policy}.c/.h`, `firmware/partitions.csv`, `firmware/provision.sh`, `flash.sh`, `flash-second.sh`, `build.sh`, `firmware/SIGNING.md`, `firmware/tests/prove_ee02_identity.sh`, `.github/workflows/firmware.yml`, `firmware-release.yml`
- Server: `server/wake_stats.py`, `server/history_db.py`, `server/firmware/registry.py`, `server/pairing/code.py`, `server/fleet_ops.py`, `server/hardware.py`, `server/poll_cycle.py`, `server/test_wake_stats_firmware_agreement.py`, `stub-server/byos_server.py`, `stub-server/fleet_cli.py`
- Companion: `companion/pages/update_page.py`, `companion/routes.py`, `companion/export_api.py`, `companion/user_pairing.py`, `companion/pages/pair_frame_page.py`, `companion/health_signals.py`, `deploy/backup/skypane_backup.py`
