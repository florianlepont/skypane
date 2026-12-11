# Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable) - Context

**Gathered:** 2026-12-11
**Status:** D-00, D-01 and D-02 settled by the owner; the rest from research and earlier owner decisions

<domain>
## Phase Boundary

The second v1.3 firmware release, carrying only Wi-Fi setup. A frame with no usable network draws instructions, a join QR code and a per-session passphrase on its panel, opens a temporary WPA2 access point and a captive page; from a phone the user enters the home network; the frame keeps that network only after one successful check-in, falls back to its last known-good network otherwise, never sends the password to the server, and never drains its battery in setup mode during a router outage. A moved frame re-enters setup mode with a long press on one of its keys. WIFI-01 to WIFI-07.

A frame prepared from the console (Phase 74, D-20) holds `enrol_secret` and `api_base` in its `secret` partition and no Wi-Fi keys. Today that stops at `step=config`; from this release it is the "needs setup" state.

Not in this phase: Bluetooth provisioning (BLE-01, v2), memory of several networks beyond the last known-good one (NET-01, v2), a permanently available setup access point, credentials typed into the companion or the server, an ESP-IDF bump (DHCP option 114 arrives in IDF 5.4; this release stays on 5.3.1), the getting-started wizard (Phase 77), any change to the `X-Diag` grammar or `X-Wake-Stats`.
</domain>

<decisions>
## Implementation Decisions

### Owner decisions

- **D-00 Technical approach (owner, 2026-12-11): a temporary access point and a web page.** The frame opens its own WPA2 network, the phone joins it by scanning the QR code on the panel, and a captive page served by the frame takes the home network. Chosen over Bluetooth with Espressif's app (an app to install, a larger image, BLE-01 is v2) and over USB from a computer's browser (needs a computer, not only a phone). Typing the network into the companion is excluded by WIFI-01 (the password would pass through the server).
- **D-01 Deliberate entry gesture (owner, 2026-12-11), WIFI-04: a long press on one key.** Holding one of the three user keys for about 5 s at any time puts the frame into setup mode, without a second hand on RESET. Both boards have the same three keys on GPIO5, GPIO3 and GPIO2, active low with the internal pull-up (`hardware/SECOND-HARDWARE-MEASUREMENTS.md` rows 9a to 9c), all RTC-capable on the ESP32-S3, so the key wakes the frame from deep sleep (EXT1). The firmware checks that the key is still held for the whole hold time before it opens setup mode, so a brush or a knock is ignored. Which key, the exact hold time and the sleep-current cost of the armed wake source are fixed on the bench (EE04) and recorded in `hardware/BRINGUP-LOG.md`; an armed EXT1 source must not raise the measured deep-sleep current beyond the noise of `hardware/SLEEP-CURRENT.md`. A key-triggered session is a user session: it does not count against the automatic budget of D-02.
- **D-02 Entry rule and automatic budget (owner, 2026-12-11, the careful option), WIFI-03.** Setup mode opens automatically only for a frame with no network at all (no overlay network and no `wifi_ssid` in `secret`) or after 3 consecutive wakes whose Wi-Fi association failed (never after a DNS, TLS, HTTP or server error, which reach the access point and say nothing about the network); one window lasts 10 min; at most one automatic window per 24 h and 3 automatic windows in total since the last successful check-in, after which only the gesture of D-01 opens it; between windows the frame keeps its normal failure backoff. The numbers are adjusted after the access-point current is measured on the bench (Phase 47.1 method).

### Earlier owner decisions that bind this phase

- Per-session setup passphrase shown on the panel (WIFI-01, roadmap "Settled by the requirements"); the label carries no secret (TOOL-05).
- Telemetry carries the Wi-Fi channel and reason code, never an SSID, BSSID or location (DIAG-02).
- A new network is committed only after one successful check-in (WIFI-02).
- Release order EE04 first, then the live frame, then promotion to recommended; the owner wants no waiting period between them (memory, 2026-12-08 and 2026-12-11; Phase 75 D-04).
- The owner deploys and publishes; Claude prepares the tag, the notes and the steps one at a time.

### From research (Claude, to be confirmed by the plans and the bench)

- **D-03 Credential store.** The `secret` partition stays read-only for the application. Phone-entered networks live in the default `nvs` partition, namespace `skypane` (never renamed), written only by a new `wifi_overlay.c`: one last known-good network and one candidate network (keys under 15 characters, listed in `nvs_schema.h` and the NVS golden check). Join order on a normal wake: candidate (only on the wake that tests it), last known-good, then the provisioned `secret` network. The static-IP set stays bound to the `secret` network only. A frame updated from fw-v1.2.3 has no overlay and keeps joining its `secret` network unchanged (WIFI-07).
- **D-04 Stage then commit.** The captive page stores the entered network as the candidate and closes setup mode. The frame then joins the candidate and makes one `/device/v1/display` check-in; only a 200 promotes it to last known-good. A failed association or a failed check-in drops the candidate and the frame falls back to its last known-good network (WIFI-02). Whether the page can test the network before closing (APSTA, result shown on the phone) is a research question; the fallback is the setup screen drawn again with a plain failure line on the next window.
- **D-05 Access point.** SSID `SkyPane-XXXX` (last four hex digits of the MAC, which is not secret and is already on the label's id); WPA2-PSK with a per-session passphrase of 8 characters from an alphabet without look-alike characters, generated with `esp_random()` while the radio is on, held in RAM for the session only, never written to flash or logged. Captive page at `http://192.168.4.1`, wildcard DNS (vendored `dns_server` from the IDF 5.3.1 captive-portal example), the probe paths of iOS, Android and Windows answered, any other path redirected to `/`. The page is bilingual (French and English), plain HTML with no external resource.
- **D-06 Password never reaches the server.** The frame sends the server nothing new: no SSID, no password, no candidate state beyond the existing `X-Diag` reason and channel. Proven by a captured-traffic test on the bench and a server-log grep test.
- **D-07 Setup screen.** Drawn by the firmware like the fault and UPDATING screens (`hold_screen.c`): fixed instruction text as a mask generated only in the CI container, plus runtime parts (join QR `WIFI:T:WPA;S:...;P:...;;`, the SSID, the passphrase in a digit-and-letter font, the printed address `http://192.168.4.1`). QR with Project Nayuki `qrcodegen` (MIT, vendored, listed in `firmware/VENDOR.md`), version capped at 4 to 6. Masks for 1200x1600 and 800x480. The panel is drawn before the radio starts; radio and panel are never powered together. After the first successful check-in a sentinel hash forces the normal image to replace the setup screen (WIFI-05).
- **D-08 Setup wake class.** Setup mode is a distinct wake with its own deadline (window length plus margin) and watchdog feeding, outside the 460 s normal wake budget, with static asserts in `wake_deadline.h`; it ends in the single deep-sleep exit. A window that closes with no entry falls through to the normal failure backoff.
- **D-09 Release content and timing.** The release carries Wi-Fi setup only, and keeps every Phase 47.2 setting exactly as it is on main when it is built. Both owner frames are inside the Phase 47.2 bundle measurement window on fw-v1.2.3 (at least four 24 h blocks from 11 Dec, capped at 14 days, "no other firmware release in flight" in 47.2-21). The owner has no spare board: the only bench unit is the EE04, which is also one of the two measured frames. So: code and host tests start now; the bench on the EE04 comes once its bundle window has closed (at least four 24 h blocks, so 15-16 Dec at the earliest), which the code of 76-01 to 76-05 takes about as long to write; the release reaches the EE04 and the live frame only after the bundle window has closed and its settle release (47.2-21), if one is needed, has shipped. The Phase 74.1 self-test release is a separate release, never bundled with this one.
- **D-10 Phone test matrix (WIFI-06).** One iPhone on a current iOS (iOS 26 reports a broken automatic captive pop-up with local portals, so the manual path matters) and two Android phones from different makers, one of them with Private DNS on "automatic", recorded in a matrix in the phase directory: join by QR, captive page opens by itself or not, page reached by the printed address, network saved, frame on the server.

- **D-11 "Change Wi-Fi" from the site (owner, 2026-12-11, WIFI-08).** A "Change Wi-Fi" button on the frame's settings page in the companion (for whoever manages the frame) and on the frame's page in the admin console. It only records a request; the next display response with a 200 carries `"wifi_setup": true` (sent only to a firmware with the `wifi_setup` capability) and the server then clears the request, one shot. The frame finishes that wake normally and then opens a user setup session (as the long key press does, outside the automatic budget). The pages show the request as pending, with the expected time of the next check-in, and let it be cancelled. The network and password are still typed only on the frame's own page (WIFI-01). It works only while the frame still reaches the server on its current network; after a box change the key or the automatic window remain the way. Audit-logged like other admin actions.

- **D-12 Validated mockups (owner, 2026-12-11).** Captive page in the companion's look (SkyPane logo, sky background, white grouped cards with dark icon chips, large page title, black full-width primary button, no emoji), one step per page: (1) "Wi-Fi du cadre", the networks in range as rows (name, signal strength in words, "ouvert" for an open network, chevron) plus "Autre réseau..."; (2) a page of its own titled with the chosen network, back link "Autres réseaux", one sentence that the password stays in the frame, the password field, a "Afficher le mot de passe" switch, "Enregistrer"; (3) "C'est enregistré" with two rows (image in about a minute, you can close the page; wrong password: the frame shows its setup screen again). On a computer the same content in a centred column of about 560 px, no sidebar or menu. Language from the phone's Accept-Language (French or English). Companion Frame settings: a "Wi-Fi" group right after "Cadre", one action row "Changer de Wi-Fi" with no explanation until it is clicked; once requested: "Changement demandé" with the expected time, an "En attente" pill and "Annuler la demande". Console frame page: first row of the "Cadre" section, "Changer de Wi-Fi" with a one-line detail and a button; once requested, who asked and when, with "Annuler la demande". No confirmation dialog on either (the request can be cancelled). Images: project files `phase-76/maquettes/` (v3 for the captive page, v2 for the companion row).

### Claude's Discretion

- File split (`wifi_overlay.c`, `wifi_setup.c`, `setup_screen.c`, pure host-tested parts in `creds.c` and a new `setup_gate.c` for the entry rule).
- QR version and error-correction level, the runtime font, the screen layout on each panel size, whether a second QR carries the page address.
- Which RTC and NVS fields hold the budget counters (counters that must survive a battery swap go to NVS; a 24 h clock needs the RTC time or the server's last `sleep_s`, research decides).
- Server side: `capabilities.py` entry `wifi_setup` for the new version, and the companion hint for a frame "Not yet" seen (Phase 74 D-20) pointing to phone setup.
</decisions>

<canonical_refs>
## Canonical References

- `76-RESEARCH.md` (this directory, to be written)
- `.planning/workstreams/v1-3/research/SUMMARY.md` (Phase 6 section, pitfalls 5, 7, 8, 9, 10, 11), `ARCHITECTURE.md` (Wi-Fi credential store, setup entry), `PITFALLS.md`
- `../74-frame-preparation-from-the-admin-console/74-CONTEXT.md` D-18, D-20 (frames prepared with no network)
- `../75-firmware-release-1-frame-observability/75-CONTEXT.md` (release path through the Phase 73 policy)
- `.planning/phases/47.2-redraw-wake-energy-reduction-and-replacement-pack-check/47.2-DECISIONS.md` items 2 and 6, `47.2-21-PLAN.md` (bundle window, settle release)
- `firmware/main/wifi.c`, `creds.c`, `enrol_secret.c`, `state_machine.c`, `app_main.c`, `nvs_schema.h`, `wake_guard.c`, `wake_deadline.h`, `hold_screen.c`, `updating_screen.c`, `fault_screen.c`, `firmware/partitions.csv`, `firmware/VENDOR.md`, `.github/workflows/firmware.yml` (90 percent OTA slot gate)
- `hardware/SECOND-HARDWARE-MEASUREMENTS.md` (keys), `hardware/WAKE-ENERGY.md` (measurement method), `hardware/SLEEP-CURRENT.md`
</canonical_refs>

<specifics>
## Specific Ideas

- Router outage drill on the bench: the bench access point switched off for several hours, the frame's wakes and windows counted against D-02.
- Wrong-password drill: a known-good network kept, a wrong password entered, the frame back on the known-good network at the next wake.
- Update drill: a frame on fw-v1.2.3 with a `secret` network updated over the air, still on its network with nothing done (WIFI-07); a host or CI check that no application code path opens the `secret` partition for writing.
</specifics>

<deferred>
## Deferred Ideas

- DHCP option 114 (RFC 8910 captive-portal URI) when the project moves to IDF 5.4 or later (`ESP_NETIF_CAPTIVEPORTAL_URI`).
- Several remembered networks (NET-01, v2), Bluetooth setup (BLE-01, v2).
</deferred>
