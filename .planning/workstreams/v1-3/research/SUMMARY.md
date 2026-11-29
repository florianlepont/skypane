# Project Research Summary

**Project:** SkyPane
**Milestone:** v1.3 "Ready to give" (SEED-013 items 4 and 6, SEED-014, SEED-017, SEED-018, SEED-019)
**Domain:** Battery-powered ESP32-S3 e-ink fleet frame (ESP-IDF 5.3.1 firmware, OTA-only reach) with a stdlib-Python server and companion web app, handed over to relatives
**Researched:** 2026-11-29
**Confidence:** MEDIUM overall (firmware API facts HIGH; phone, power and fleet-volume figures LOW until bench or field measurement)

## Executive Summary

v1.3 turns a frame that only the owner can set up into one that relatives can receive. Five workstreams are involved: no-cable Wi-Fi setup, a getting-started wizard in the companion, an owner-side flashing and label tool, remote diagnostic telemetry, a fleet-aware firmware update policy, and battery-curve validation from fleet data. Research agrees on the shape of the solution: almost everything is server-side or stdlib Python, the firmware additions are small and vendored, and the hard part is that every firmware change reaches the frames only over the air, in homes the owner cannot visit.

The recommended approach rests on a set of fixed decisions. Wi-Fi setup uses a custom SoftAP with a per-session WPA2 passphrase shown on the e-ink panel, a wildcard DNS responder and a small `esp_http_server` portal, with credentials stored in an overlay in the default `nvs` partition (never in the `secret` partition). BLE and `wifi_provisioning` are rejected. Telemetry goes in a new `X-Diag` header, leaving `X-Wake-Stats` frozen, with RTC_NOINIT breadcrumbs instead of core dumps. The update policy needs a persistent per-type target, per-device attempts, a pause flag and a fleet circuit breaker, stored in `device_config.json` rather than a new `fleet.db` column. Battery work starts with retention and archive-before-wipe, and only then fleet read-out and reference points. The admin tool wraps the existing shell scripts and does not reimplement them. The only new vendored library is Project Nayuki `qrcodegen` (MIT), used in firmware and in the admin tool.

The main risks: the first automatic release is also the riskiest one, a bad release reaches every frame in one wake interval, setup mode can drain a battery during a router outage, and a Wi-Fi bug can strand a frame with no remote recovery. Mitigations: ship the update pipe and observability before the connectivity payload, keep setup windows strictly bounded, keep device-side battery and rollback safety authoritative, and test rare paths with host tests and fault injection. The live frame must not change behaviour on the day the policy ships: existing frames must be explicitly migrated, not defaulted.

## Key Findings

### Recommended Stack (STACK.md)

No new server or companion runtime dependencies. Stay on ESP-IDF v5.3.1 for this milestone (v5.3 reaches end of life around early 2027, derived from policy; an IDF bump is a separate later decision).

Core additions:
- `esp_http_server` (IDF built-in): captive-portal HTTP server on the SoftAP.
- `dns_server` (vendored from the IDF v5.3.1 captive-portal example, Unlicense OR CC0): wildcard DNS so phones detect the portal; use `DNS_SERVER_CONFIG_SINGLE("*", "WIFI_AP_DEF")`.
- `qrcodegen` 1.8.0 C and Python (MIT, Project Nayuki): setup-screen QR on the frame, label QR in the admin tool; cap QR version 4 to 6 on device.
- `esp_wifi` APSTA plus disconnect reason codes (`wifi_event_sta_disconnected_t.reason`).
- `RTC_NOINIT_ATTR` records, optionally with a linker `--wrap=esp_panic_handler` (private header, bench-only proof).
- Stdlib `sqlite3` (UPSERT rollups, `VACUUM INTO`), `hmac`/`hashlib`/`secrets`, `statistics`/`csv`. Pillow 13.0.0 (existing pin) for label and calibration ruler images.

Rejected: `wifi_provisioning`, BLE/NimBLE, `coredump` partition and ESP Insights (partition table is not OTA-able), managed components, any bootloader-affecting sdkconfig change, mDNS, SMTP or push, JS QR scanner or WebBluetooth in the companion.

Hard constraints: OTA slots 0x250000 each, CI fails above 90 percent; live image 1,380,352 bytes (fw-v1.2.1), about 0.8 MB headroom, v1.3 additions unmeasured. `X-Wake-Stats` has 19 bytes of headroom (173 of 192).

### Expected Features (FEATURES.md)

Must have:
- Setup mode with temporary AP and captive page; automatic entry on first boot; a deliberate second entry path for a moved frame; bounded timeout; on-panel instructions drawn by firmware; Wi-Fi password never sent to the server; plain failure feedback.
- Wizard over existing pages (pair, name, location or runway, first-image check), derived from frame state, resumable, French and English.
- Admin tool chaining build, flash, provision, register-pending; live-frame guard; first-contact check; never reuses a secret.
- Crash record surviving restart; free and minimum heap; Wi-Fi reason and channel; failed-wake ring; panel fault codes; bounded header with strict server contract; plain-language state for non-admins; a "what this frame reports" notice; energy check.
- Per-frame update mode (automatic, ask me), "update available" card with release notes in both languages, postpone rather than refuse, admin override for critical releases, kill switch per release and type, no install on low battery, install result visible, quiet hours respected except for the admin override.
- Retention for `device_health`; defined lifecycle for re-activate and `devices remove`; fleet read-out with hardware-type filter and paging; verified row attribution; reference points per hardware type; companion percentage using the frame's profile.

Differentiators: per-device AP passphrase on the label; multi-network memory; "prepare as a gift" pre-pairing; rule-based "likely cause" line; "not seen for N wakes" banner; circuit breaker pausing a release after early failures; version distribution view; calm-state install; discharge-curve view and "estimated days left" only once data exists, labelled provisional.

Defer: BLE provisioning, browser flashing, on-request log upload, per-frame calibration override, soak delay before automatic offers, scoped export tokens, changing the displayed battery curve, machine-learned state of charge.

Anti-features: credentials typed into the companion or server; a permanently available setup AP; permanent opt-out of updates; staged rollout with test groups; update e-mail or push; night-window installs that wake the frame; SSID, BSSID or location in telemetry; full core dumps; third-party telemetry SaaS; a customer-facing flashing tool; a web UI for flashing on the VPS.

### Architecture Approach (ARCHITECTURE.md)

Server and companion changes deploy immediately; firmware is a manual cycle (tag, unsigned CI artifact, local RSA-3072 signing on the owner's Mac, deploy import, schedule). The OTA registry is the largest hidden dependency: `server/firmware/registry.py` holds one schedule per hardware type, `reconcile()` clears it on the first installed event, attempts are counted across all frames, and `update_view()` shows one frame. With two or more frames of one type, the first install silently stops the offer for the rest. SEED-018 needs a persistent per-type target plus per-device state, as a pure `server/firmware/offer_policy.py` next to `compute_offer()`.

Components:
1. `server/diag_report.py` (new): strict `X-Diag` parser, drops the header on violation, agreement test with the firmware formatter.
2. `device_events` table and DIAG columns in `history.db` (additive, no version bump); `device_health_hourly` plus rollup and prune.
3. `registry.py` plus `offer_policy.py`: persistent `target`, `paused`, `critical`; per-device attempts; circuit breaker in `reconcile()`.
4. `device_config.json` keys: `update_mode`, `update_approved_version`, `visible_window`, `calibration_until`, read fail-open.
5. Companion: owner card in a new module (`update_page.py` is 885 lines under a size guard); admin fleet-aware Releases page; `pages/setup_wizard.py` step registry; admin diagnostics card; `export_api.py` with device listing, paging and `hardware_type`; `calibration_page.py`.
6. `scripts/frame_prep.py` (owner machine): orchestrates `build.sh`, `flash.sh`/`flash-second.sh`, `provision.sh --no-wifi`, `fleet_cli.py register-pending`, first-contact polling, label rendering.
7. Device: `diag_state.c/.h`, `diag_telemetry.c`, `wifi_overlay.c` (sole writer of overlay keys), `wifi_setup.c`, `setup_screen.c` plus mask, `creds.c` candidate list.

Rules: Wi-Fi credentials in `nvs` namespace `skypane` (never renamed), up to three slots; `secret` stays read-only from the app. Setup mode is a distinct wake class with its own budget (`wake_guard.c` static asserts). New log tokens go in `firmware/VENDOR.md`. The pairing code cannot go on the label (hashed server-side, 1800 s lifetime); the label carries a stable id and a QR to `/pair-frame`. Radio and panel are never up together.

Build order: (1) retention, lifecycle archive, read-out; (2) diagnostics server half plus privacy disclosure; (3) fleet-aware update policy; (4) admin tool, label, calibration data model (parallel with 1 to 3); (5) firmware release 1, observability; (6) firmware release 2, Wi-Fi setup, held unpublished until the owner's two frames have run it; (7) wizard; (8) battery reference per type.

### Critical Pitfalls (PITFALLS.md, 33 listed there)

1. Automatic equals newest imported release: no soak; faults in unexercised paths are confirmed by the trial rule. Prevent with an admin `recommended` pointer, a working pause switch, a behavioural gate.
2. Registry cannot express modes, pause or withdrawal; `attempts` at 3 fails the whole type. Prevent with `paused` first in the pure offer function, per (device, release) attempts, a fleet breaker, an offer-table test.
3. Default flip for the live frame: migrate every existing frame explicitly; pre-policy config fixture test.
4. First feature firmware is also the first automatic release: ship a boring pipe release first; Wi-Fi setup alone, EE04 first; test OTA N to N+1 to N+2.
5. Confirm-on-first-poll validates only the common path: host-test pure trigger functions, fault injection on a bench frame.
6. Battery gate measured in resting millivolts: conservative sourced margin; count battery refusals and interrupted writes separately.
7. Setup mode triggered wrongly and repeating (about 17 mAh per 10-minute window, estimate): association failures or unprovisioned only, never server or TLS errors; bounded total budget.
8. Overwriting the working network with an unproven one: stage, prove with one check-in, then commit; keep last-known-good.
9. Phones refuse a SoftAP without internet: answer all DNS, handle probe paths (`/generate_204`, `/hotspot-detect.html`, `/connecttest.txt`), print the IP literal, test iPhone and two Android devices.
10. Password exposure or guessable AP key: per-session random WPA2 key shown only on the panel; rate-limit the portal.
11. Setup screen stays on the wall: sentinel-hash approach like the UPDATING screen; masks generated only in the CI container.
12. Wizard waits for a sleeping frame: bounded fast first-contact cadence, resumable steps.
13. New keys in `X-Wake-Stats` drop all wake stats fleet-wide: separate `X-Diag`; server accepts first.
14. Crash record in `RTC_DATA_ATTR` or a core dump partition: use `RTC_NOINIT_ATTR` with magic and checksum; NVS ring from normal task context.
15. Telemetry identifies a home: allow-list field table generates parser and formatter; no BSSID or SSID; `COMPLIANCE.md` section before the first frame leaves home.
16. Battery cost misestimated: before/after `awake_ms` and `wifi_ms` p50/p95 for 48 h each side.
17. Retention as bare DELETE: rollup before delete, small batches, `auto_vacuum=INCREMENTAL`, archive-before-wipe, include the live frame (state root).
18. Historic live-frame data contaminated before PR #691 (commit 6d070272): run `server/repair_live_battery_history.py` report, record an owner-approved cut-off date.
19. Tool leaks secrets: no `--wifi-pass` argv, `0600` temp dir cleaned in `finally`, output grep test, transactional register, refuse re-register without `--replace`.
20. Stubbed CLIs hide argv bugs (PR #158): real-argv tests.
21. Hand-over leaves secrets behind (NVS not encrypted): documented forget-networks and cable wipe paths.
22. Curve validated with no reference: reference points and cell identity first; owner sign-off for any profile change.
23. Censoring and sampling bias in discharge analysis.
24. Export is one global token reading every frame.
25 to 33 (moderate): per-type promotion must never serve a mismatched manifest; image size budget per feature; fleet-wide download bursts; hidden schema-migration failures; server flags as remote control; wizard state derived from server state; one risk class per release; freeze tests on live-frame invariants; printed release checklist.

## Implications for Roadmap

### Phase 1: Battery telemetry retention and fleet read-out (SEED-019 steps 1 and 2)
Server-only. Hourly rollup plus raw retention; archive-before-wipe (`VACUUM INTO`) on re-activate and remove; `GET /api/export/devices`; cursor streaming replacing the 100,000-row cap; live frame included in prune. Avoids pitfalls 17, 18, 24, 28.

### Phase 2: Diagnostics server half and privacy disclosure (SEED-017, server side)
`server/diag_report.py` with agreement test; DIAG columns and `device_events`; `X-Diag` handling; dropped-header counter; admin diagnostics card; plain-language state; `COMPLIANCE.md` telemetry section and a "what your frame reports" page (EN/FR). Avoids 13, 15, 28.

### Phase 3: Fleet-aware update policy and release safety (SEED-018, server side)
Persistent per-type `target`, `paused`, `critical`; per-device attempts; pure `offer_policy.py`; `capabilities.py` mapping `fw_version` to `diag_v1` and `wifi_setup`; circuit breaker; owner card; admin fleet page; per-type promotion check; explicit migration of existing frames; offer-table test; printed release checklist. Avoids 1, 2, 3, 25, 33.

### Phase 4: Admin flashing tool, identity label and calibration data (SEED-014)
`scripts/frame_prep.py`; `provision.sh --no-wifi` and `--json`; transactional register; first-contact check; batch mode; label (stable id, hardware type, QR to `/pair-frame`); pack identity per frame; `visible_window` override with a `profile_for_device` seam; admin-only calibration page. Avoids 19, 20, 21. Can run in parallel with 1 to 3.

### Phase 5: Firmware release 1, observability (SEED-017 firmware half)
`X-Diag` formatter; RTC_NOINIT breadcrumb and crash record; heap, Wi-Fi reason and channel; failed-wake ring; panel fault codes; energy measurement. First release through the new policy. Avoids 4, 5, 13, 14, 16, 31.

### Phase 6: Firmware release 2, Wi-Fi setup (SEED-013 item 6)
`wifi_overlay.c`, `creds.c` candidates and `needs_setup`; `wifi_setup.c` (SoftAP, DNS, portal, timeout); `setup_screen.c` with runtime QR and masks for both panels; separate setup wake class; RTC-rate-limited entry; forget-networks with physical presence. Held unpublished until soaked on owner frames; EE04 first. Avoids 5, 7, 8, 9, 10, 11, 21, 26, 29, 32.

### Phase 7: Getting-started wizard (SEED-013 item 4)
Stateless step registry derived from `device_config.json` and `fleet.db`; steps: Wi-Fi guidance (only with `wifi_setup` capability), pair, name, location or runway, optional calibration (admin), done; "prepare as a gift" path. Avoids 12, 30.

### Phase 8: Battery reference per hardware type (SEED-019 step 3)
Reference points per type, cell identity, per-unit correction server-side, discharge-segment filters; no change to the live frame's displayed curve without owner sign-off. Avoids 6, 18, 22, 23.

Parallelism: 1, 2 and 4 can proceed together; 2 and 3 both edit the display path in `byos_server.py` and should not overlap.

### Research flags
Deeper research needed: Phase 3 (registry redesign, owner decisions), Phase 5 (PC capture, RTC_NOINIT survival, header energy), Phase 6 (captive portal on phones, QR and font, entry thresholds, wake budget, image headroom), Phase 4 (which bytes are flashed), Phase 8 (measurement plan). Standard patterns: Phases 1, 2, 7.

## Disagreements and Open Decisions

1. **Release bundling and ordering.** FEATURES: Wi-Fi setup and diagnostics in one bundle. ARCHITECTURE and PITFALLS: two releases, observability first, setup on EE04 first. Carried here: two or more releases.
2. **Default update mode for existing frames.** STACK/FEATURES assume automatic; PITFALLS requires explicit migration of every existing frame to ask-me or manual; ARCHITECTURE defaults to `auto`. The PITFALLS position is safer for the live frame.
3. **Quiet hours and automatic installs.** ARCHITECTURE: at the next wake; PITFALLS: night window unless critical; FEATURES: calm-state install (no active flight).
4. **Soak delay before automatic path.** PITFALLS: admin `recommended` pointer after soak; FEATURES: 24 h soak may conflict with "all frames together"; ARCHITECTURE: circuit breaker only.
5. **Where per-frame update settings live.** ARCHITECTURE and PITFALLS: `device_config.json`; STACK: nullable columns in `fleet.db` with a migration (a schema step makes the previous release unable to open the file).
6. **Calibration storage and granularity.** Per frame, per enclosure, or per type.
7. **Setup AP passphrase source.** Per-session random on the panel (STACK, ARCHITECTURE, PITFALLS) vs printed on label (FEATURES). Recommendation: per-session.
8. **Label content.** Stable id, type and QR to `/pair-frame` only; no pairing code, no secret.
9. **Crash program counter.** `--wrap=esp_panic_handler` (STACK) vs stage breadcrumb only (ARCHITECTURE, PITFALLS). Default here: breadcrumb.
10. **Failed-wake ring storage.** RTC_NOINIT (STACK) vs `nvs` (ARCHITECTURE, PITFALLS). Recommendation: `nvs`.
11. **Telemetry: channel and AP identity.** Channel and reason code only; BSSID hash or keyed HMAC is not agreed.
12. **Scoped export tokens.** ARCHITECTURE defers them; STACK, FEATURES, PITFALLS want them now.
13. **Retention granularity and where pruning runs.** Hourly rollup, raw window chosen by the owner (at least one full discharge), batched nightly job, `auto_vacuum=INCREMENTAL`.
14. **Setup-mode entry thresholds.** To be measured.
15. **Stage-then-commit for new Wi-Fi.** Adopt PITFALLS rule 8 in phase 6.
16. **Legal reading.** Telemetry about other households raises GDPR questions; no legal reading given; owner to seek CNIL or equivalent guidance before the first frame leaves home.

Owner decisions also still open: the "ask me" postpone ceiling (about 30 days suggested), whether a critical override may bypass quiet hours (recommendation: no), and which bytes the admin tool flashes (local build and sign vs published signed app image plus local bootloader).

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | MEDIUM-HIGH | ESP-IDF APIs checked against v5.3.1 docs and repo; AP current, image size and RTC survival are estimates (LOW). |
| Features | MEDIUM | Consumer comparables are vendor help pages; legal points LOW. |
| Architecture | MEDIUM-HIGH | Existing code facts read directly; thresholds open. |
| Pitfalls | MEDIUM-HIGH | Codebase claims read in code; phone behaviour from community reports. |

Overall: MEDIUM. Server-side work (phases 1, 2, 3, 7) rests on verified code; firmware work (phases 5, 6) rests on bench evidence that does not yet exist.

### Gaps to address
- Phone captive-portal behaviour (iOS, Pixel, Samsung, Private DNS): test matrix in phase 6; keep the printed `http://192.168.4.1` fallback.
- AP and setup-mode current draw: measure with the Phase 47.1 method before fixing budgets.
- Flash and RAM headroom for SoftAP, HTTP, DNS, QR: `idf.py size-components` on a branch; CI gate 90 percent of 0x250000.
- RTC_NOINIT survival across panic, watchdog, abort, brownout on ESP32-S3: fault injection on the bench.
- Reset-button versus battery-connect distinguishability: do not make setup entry depend on it.
- Pre-PR #691 battery history cut-off: run the repair report and record the owner-approved lower bound.
- OTA battery threshold with a conservative margin sourced from `hardware/BATTERY-MODEL.md`.
- Pairing-code timing for label and wizard (confirm in Phase 55 code).
- Volume figures (about 20 MB per frame per year at 12 wakes per hour) are SEED-019 estimates.

## Sources

Primary: ESP-IDF v5.3.1 docs and source (provisioning, Wi-Fi guide, fatal errors, captive-portal example); repository files read on this branch (partitions, sdkconfig, provision.sh, flash.sh, wifi.c, wake_record.c, nvs_schema.h, battery.c, ota_policy.c, state_machine.c, registry.py, history_db.py, wake_stats.py, pairing/code.py, byos_server.py, routes.py, export_api.py, update_page.py, commit 6d070272); Project Nayuki QR Code generator and PyPI `qrcodegen` 1.8.0; seeds 013, 014, 017, 018, 019 and `.planning/notes/milestone-plan-v1-3-v1-4.md`.

Secondary: TRMNL, HomePlate, Aura and Skylight help pages; Sonos update support article; RFC 9019; IoTSF update guide; NTIA patching framework; captive-portal community reports; Espressif support policy.

Tertiary (needs validation): AP-mode and setup-mode energy and flash/RAM estimates; Pen Test Partners opinion; UK ICO and Nominet IoT guidance (not a legal reading of this project); `segno` 1.6.6 (considered, not chosen).

---
*Research completed: 2026-11-29*
*Ready for roadmap: yes, with the 16 open decisions above surfaced to the owner at requirements.*
