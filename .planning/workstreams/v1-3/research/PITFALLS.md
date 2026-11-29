# Pitfalls Research

**Domain:** Adding "Ready to give" features (no-cable Wi-Fi setup, automatic OTA for all frames, remote diagnostic telemetry and its retention, admin flashing tool, fleet-telemetry battery-curve validation) to a live, battery-powered, deep-sleep ESP32-S3 e-ink fleet whose firmware can only be updated by signed OTA
**Researched:** 2026-11-29
**Confidence:** MEDIUM-HIGH. Every claim about this codebase was read in the code on this branch (file named in the text). Claims about ESP-IDF, phone and browser behaviour come from official docs or community reports and are tagged. Nothing here was measured on hardware.

**Ground rules this research took from the repository (they shape every pitfall below):**

- The live 13.3 inch frame (`ee02`) is in daily use. Its bootloader, partition table and `otadata` are never OTA'd (`firmware/partitions.csv`); only `ota_0`/`ota_1` (0x250000 bytes each) change. No new partition (core dump, log, extra NVS) can ever reach it. Today's image is 1,380,352 bytes (`fw-v1.2.1`), the CI size gate is 90 percent of the slot (about 2.18 MB), so about 0.8 MB of headroom exists for everything v1.3 adds.
- Every image a frame runs must be signed with the single RSA-3072 key that lives only on the owner's Mac (`firmware/SIGNING.md`). A bad release cannot be fixed faster than the owner can build, sign and publish a new one, and it can only be delivered to frames that can still reach the server.
- The rollback safety net is "trial image confirmed at the end of its first healthy wake" (`firmware/main/ota_policy.c`, `state_machine.c`). A healthy wake means: Wi-Fi up, server answered. It proves nothing about any code path that wake did not run.
- The owner decided on 2026-11-15 (SEED-018): automatic update is the default, all frames at the same time, no staged rollout, no test group. This file does not overrule that decision. It lists what the decision costs and the smallest additions that keep it honest.

---

## Critical Pitfalls

### Pitfall 1: "Automatic" is wired to "latest imported release", so a bad release reaches every frame in one wake interval

**What goes wrong:**
A release is published and imported, the policy says "automatic", and every frame installs it at its next wake. The release boots, associates with Wi-Fi, polls the server and is confirmed by the existing trial logic. It then misbehaves in a path the first wake never ran: a deep-sleep current regression (battery drains in weeks instead of months), a panel driver issue on one board, a crash only when the quiet-hours branch runs, a Wi-Fi setup-mode trigger that fires on a router reboot. Because the trial was already confirmed, the bootloader will not roll back, and the frame will not fetch a repair if the fault breaks its network path.

**Why it happens:**
The rollback design guards against "image does not boot or cannot poll". The all-at-once decision removes the human soak that today sits between "publish" and "Schedule the release in the companion Update page" (`firmware/SIGNING.md`, step 6). Wake intervals are minutes to hours, so by the time the first frame reports a problem on its next wake, most frames have already installed.

**How to avoid:**
1. Keep the all-at-once promise to users, but make "automatic" follow an admin-set `recommended` release pointer per hardware type, not "newest imported". Importing and signing a release changes nothing for users. The owner schedules it to the owner's own frames first (this is the existing manual flow, and the live frame plus the EE04 are two real units of two types), and promotes it to `recommended` after a soak the owner chooses (for example 48 hours and one battery-percent check). To a user this is still "all frames, no test group". It is one deliberate click, not a staged rollout.
2. Add a pause switch that withdraws offers without touching the schedule (see Pitfall 2, the existing cancel cannot do it).
3. Keep the trial-confirm rule, and add one cheap behavioural gate before promotion: compare `awake_ms` p50/p95 and battery slope from the owner's frames (already in `device_health` and `X-Wake-Stats`) before and after.
4. Never ship a release that changes sleep, Wi-Fi bring-up, the setup trigger and the telemetry format all at once (Pitfall 31).

**Warning signs:**
`fail-*` or `rollback` tokens on any frame; `awake_ms` or `wifi_ms` p95 up by more than a few percent after a release; battery slope steeper on the owner's frames; a frame that stops reporting after an install; a promotion done within the hour of publishing.

**Phase to address:**
Release-safety phase (server-side, no firmware change). It must exist before the first firmware release that uses the automatic path.

---

### Pitfall 2: The existing offer registry cannot express per-frame update modes, a pause, or a withdrawal

**What goes wrong:**
SEED-018 needs automatic, "ask me", and admin override per frame, plus "a pause switch that withdraws the offer". The registry (`server/firmware/registry.py`) has one `schedule` per hardware type for the whole fleet. Three consequences:
- `cancel_schedule()` refuses once `acknowledged()` is true, and `acknowledged()` is true as soon as any device of that schedule reported an "offered" or result event. The moment the first frame sees the offer, the owner can no longer withdraw it. That is exactly the moment a pause is needed.
- `schedule["attempts"]` is incremented by any frame's counted failure (`rollback` and every `fail-*`), and at `MAX_ATTEMPTS = 3` the whole type's schedule turns `failed`. One frame with weak Wi-Fi in a faraway home (three `fail-download` results) blocks the update for every healthy frame of that type: a poison pill. Conversely, per-frame "ask me" has nowhere to store "this frame accepted release X".
- A per-frame mode stored on the device but a schedule stored on the type means two state machines that must agree, with the companion, the device server and the poll-loop reconciler each holding a piece.

**Why it happens:**
The registry was built for "the owner schedules one release for a type". The policy is an extension of a different problem, and bolting a per-device mode onto `compute_offer()` looks like a small edit.

**How to avoid:**
- Add a registry-level `paused` flag consulted first in `compute_offer()` (a pure function, easy to unit test), independent of `schedule` and independent of `acknowledged()`.
- Move the attempt counter from per-type to per-(device, release), so one flaky frame stops being offered the release (it already stops after three tries in `compute_offer()` through its own events) without failing the schedule for everyone. Keep a separate fleet-level circuit breaker: if N distinct frames (not N events) report `rollback` or `fail-image`/`fail-hash`, set `paused`.
- Store the per-frame mode and "accepted release" in the existing per-device config (`server/device_config.py`) and compute `offer = recommended if mode == automatic or accepted == recommended or override`. Everything else stays as is.
- Write the offer table as a test: mode x paused x battery_low x quiet hours x override x acknowledged, asserting the outcome of each combination (`compute_offer()` already has no I/O, so this is cheap).

**Warning signs:**
A design that reuses `cancel_schedule()` for "pause"; a single `attempts` integer shown on the Update page next to per-frame modes; "ask me" implemented as a companion banner with no server-side state; a schedule that reads `failed` after one house with bad Wi-Fi.

**Phase to address:**
Release-safety phase (same as Pitfall 1). Model it before building the companion UI for update modes.

---

### Pitfall 3: Flipping the default to "automatic" for the frame that is already on the wall

**What goes wrong:**
SEED-018 makes automatic the default. If that is implemented as a default value read at poll time, the live frame (and the EE04) start self-updating the day the policy ships, without the owner opting in. That frame is the one that must not be disturbed. Two further effects: an offer is "not subject to quiet hours or display-off" today (`ARCHITECTURE.md`, `compute_offer()` docstring), so a self-start at 03:00 or at midday on the wall means the UPDATING screen, a 1.4 MB download, two panel redraws (about 20-25 s each) and a reboot, at a time chosen by chance.

**Why it happens:**
"Default" is a product decision for new frames, but the code reads one config value for all frames. The existing frames have no stored value, so they inherit the default.

**How to avoid:**
- Migration: every frame that exists when the policy ships is written "ask me" (or "manual", as today) explicitly. "Automatic" is the default only for frames created or paired after the policy. The owner switches the live frame to automatic deliberately.
- Decide SEED-018 open question 2 as: automatic installs inside a window (night, Europe/Paris) except for admin override and critical fixes; quiet hours are respected unless the admin marks the release critical. The device-side battery refusal stays.
- Add a regression test that loads a pre-policy device config (no mode key) and asserts the offer is unchanged from today.

**Warning signs:**
A `.get("update_mode", "automatic")` anywhere; the live frame's first `X-Ota-Result: trial` arriving without the owner scheduling anything; no migration entry in the phase plan.

**Phase to address:**
Release-safety phase.

---

### Pitfall 4: The first firmware to carry the new features is also the first to travel the automatic path, and a bug in it cannot be repaired

**What goes wrong:**
SEED-018 question 5 notes the Wi-Fi setup and the telemetry are "the first releases to travel this way". If the first automatic release is also the riskiest one (new Wi-Fi code that can open an access point, new crash handler, new NVS keys), a defect in it can leave the live frame unable to reach the server. The only recovery is a USB cable, a computer, the owner's Mac for signing, and a trip to the frame. For frames in other homes the recovery is a courier.

**Why it happens:**
The milestone groups the hand-over journey features for coherence ("better released together"), and the new policy is exercised for the first time by the highest-risk payload.

**How to avoid:**
- Ship the pipe before the payload: the first release through the new policy is a boring one (version bump, or diagnostic-only telemetry fields that cannot affect connectivity). Run it through the full policy on the owner's frames and confirm the sequence offered, trial, installed, with a pause drill (pause, observe no new offers, unpause).
- Release the Wi-Fi setup alone as the next release, on the EE04 first (it is a different type, so it gets its own schedule and acts as a real canary for shared code such as `wifi.c`, `state_machine.c`), then the live frame.
- Treat "update from release N to N+1 over the air, then N+1 to N+2" as a required test on real hardware, not only "flash N+1 by cable". The OTA path through the old firmware is the only path the field has.

**Warning signs:**
A plan that lists "Wi-Fi setup, telemetry and update policy" as one firmware release; the first end-to-end test of the automatic path done with the final feature set; no written USB-recovery procedure for a frame in another home.

**Phase to address:**
Roadmap ordering (this milestone's phase list) and the firmware release phase. Bench validation: owner hardware session.

---

### Pitfall 5: The confirm-on-first-poll rule validates the common path and never the new rare path

**What goes wrong:**
New v1.3 firmware paths are rare by construction: setup mode (only after repeated Wi-Fi failures), the crash-record upload (only after a panic), the failed-wake ring (only after a failed wake), the "forget network" action. A trial image that never exercises them is confirmed as healthy, and the bug is discovered months later in someone's home when the router reboots.

**Why it happens:**
`fp_ota_confirm_if_pending()` is by design the last step of the first healthy wake. It was built for "does the image boot and poll", and it does that well.

**How to avoid:**
- Host-compile and unit-test the decision logic for each rare path, as the OTA policy already is (`firmware/tests/test_ota_policy.c`): who enters setup mode, with which counters, after which backoff. Keep the trigger a pure function.
- Use the existing `firmware/main/fault_inject.c` to drive the real firmware through "Wi-Fi fails N times", "server unreachable", "panic" on a bench frame, and record the result in `hardware/BRINGUP-LOG.md` like earlier phases.
- Make rare-path code unable to run when its precondition is false in the field: setup mode must be impossible while the stored network associates and the server answers (assert in code and in a test).
- For the trial wake only, a self-check that initialises and tears down the rare-path stack once (heap before and after, no radio mode change) is cheap insurance; decide in the Wi-Fi phase whether it is worth the code.

**Warning signs:**
Acceptance criteria that read "frame updates and polls after install" for a release whose point is a rare path; no fault-injection entries in the bring-up log for the new triggers.

**Phase to address:**
Wi-Fi setup phase and Telemetry (firmware) phase, each with a bench checklist.

---

### Pitfall 6: A mid-update brownout or a "low battery" threshold measured in resting millivolts

**What goes wrong:**
An OTA is the most expensive thing a frame does: the UPDATING screen redraw, a 1.4 MB TLS download, flash erase and write, a reboot, and a second redraw. The device refuses at or below 3500 mV (`FP_OTA_MIN_BATTERY_MV`), read before Wi-Fi. Resting voltage is not loaded voltage: with Wi-Fi transmitting and flash writing, a pack that reads 3500 mV at rest sags well below it. On a frame whose ADC reads about 100 mV low (SEED-019, unresolved) or whose curve is uncalibrated, "3500" may not mean what the code believes. A brownout in the middle of the write leaves `ota_N` half written (the bootloader keeps the old app, so the frame survives) but loses the redraw and the try marker, and `fail-interrupted` counts as a failure (Pitfall 2 turns that into a type-wide counter).

**Why it happens:**
The gate was set when updates were manual and owner-attended. With automatic updates in every home, the same threshold meets many more battery states, packs and ages, and SEED-018 says the threshold "to be set from the Phase 47.1 and Phase 56 battery figures", which are about the old pack.

**How to avoid:**
- Keep the gate conservative and make it a margin: refuse below a level that leaves the OTA energy budget plus the next several wakes (compute from `hardware/BATTERY-MODEL.md`, state the number's source in the plan), not "3500 because it is the low-battery alert".
- Count a battery refusal and an interrupted write as separate cause classes in telemetry so they are visible on the health page, and do not let `fail-interrupted` caused by power loss burn the per-release attempt budget silently.
- Never let a server `paused` or an attempt-limit state be the only protection against battery loss; keep the device-side refusal authoritative.
- Do not make auto-update wait for SEED-019: the curve validation is a months-long data effort. Use the conservative threshold now and tighten it later.

**Warning signs:**
`fail-interrupted` rising on frames whose battery is below 3.7 V; update tokens clustered after a cold night; the threshold justified only by "it is the existing low-battery number".

**Phase to address:**
Release-safety phase (threshold and counting), battery validation phase (tightening).

---

### Pitfall 7: Setup mode triggered by the wrong thing (router reboot, band change) and draining the battery or replacing the picture on the wall

**What goes wrong:**
With no buttons on either board (SEED-013 item 6), the only automatic entry into setup mode is repeated Wi-Fi failure or "unprovisioned". The frame already backs off 5 min, 10, 20 ... up to 6 h on any failure (`firmware/main/backoff.c`). A router outage, an ISP outage, a Wi-Fi password change by the host, or the frame moving to a room with weak signal makes the frame enter setup mode, draw a QR code over the picture on the wall (about 20-25 s of panel refresh, twice including the restore), and hold the radio as an access point (the Wi-Fi radio in AP mode draws far more than deep sleep). If the window repeats every backoff cycle, the battery drains for a problem that cured itself.

**Why it happens:**
"After several failed connections" is the obvious trigger, and a timeout is added "so setup mode cannot drain the battery", but the timeout bounds one window, not the number of windows.

**How to avoid:**
- Entry conditions must be strict and slow: unprovisioned (always), or Wi-Fi association failures only, never "server errors", across at least a day of wakes and at least K consecutive failed wakes (reuse `backoff_n` already stored in NVS). Do not enter from `step=http/status/json/auth`, which means Wi-Fi is fine.
- Bound the windows, not just each window: a window of about 10 minutes, then the normal backoff schedule applies to setup windows too (second window after hours, then daily, then stop after a total budget, with only a reboot or a new boot reason restarting the budget). Estimate the worst case in the plan: a 10-minute AP window at roughly 100 mA is about 17 mAh; one per 6 hours for months is a large share of a 10,000 mAh pack.
- Draw the setup screen once on entry and restore the picture once on exit, with sentinel hash handling exactly as the UPDATING screen does (otherwise hash-skip leaves the QR code on the wall forever, see Pitfall 11). Reuse the fault screen's "already shown" throttle (`maybe_draw_fault_screen`, `fp_fault_screen_should_draw`).
- On timeout, return to normal operation with the stored credentials untouched.

**Warning signs:**
A trigger written as "N failed polls"; no maximum number of setup windows; a setup screen that draws on every failed wake; a test that only covers "enters setup after 3 failures".

**Phase to address:**
Wi-Fi setup phase (firmware design, with a host-tested trigger function and a battery worst-case estimate).

---

### Pitfall 8: Overwriting the working network with a new one that was never proven

**What goes wrong:**
The user enters a new SSID or password with a typo, the frame writes it over the old one, fails to associate, and the frame is now unreachable at the old location too. Related: a runtime write to the `secret` partition breaks its documented invariant ("never erased by the application"), and `provision.sh --reset-device-state` or a factory path that erases `nvs` removes the user-entered network but leaves the cable-provisioned one, or the reverse, producing two sources of truth with unclear precedence.

**Why it happens:**
The simplest implementation is "save the credentials, reboot". The storage model today has exactly one network written by cable (`firmware/main/enrol_secret.c`, `creds.h`).

**How to avoid:**
- Stage then commit: write the new network to a candidate slot, associate with it and complete one successful server check-in (the same `/display` call), and only then promote it to primary. If it fails, keep the old network and report "new network failed" on the next successful wake. SEED-013 asks for "more than one network"; the same slot design provides that.
- Never delete the previous network on a new entry; keep last-known-good until a newer one is proven. A "forget networks" action exists, requires physical presence (setup mode shown on the panel) and is never triggered remotely (a server-triggered Wi-Fi wipe would turn a server bug into a fleet outage).
- Decide and test precedence between the cable-provisioned slot and the runtime slots; write the table in the plan. Keep the runtime slots in the main `nvs` or a defined namespace and document what `--reset-device-state` now does to them.
- Check whether `esp_wifi` is persisting its own copy of the config to flash (`wifi.c` does not set storage to RAM); two stores can disagree.

**Warning signs:**
`nvs_set_str(ssid)` followed immediately by `esp_restart()`; one network slot; no "network failed" result token; a plan that does not mention `--reset-device-state`.

**Phase to address:**
Wi-Fi setup phase.

---

### Pitfall 9: Choosing BLE provisioning when the companion is a web page, or a SoftAP that phones refuse to use

**What goes wrong:**
- BLE: Web Bluetooth does not exist in Safari on iOS (open WebKit request since 2017) and works in Chrome on Android; so a web companion cannot provision over BLE for an iPhone user without a native app or a third-party browser. Espressif's own provisioning apps are separate installs. The build also deliberately has `CONFIG_BT_ENABLED=n` (image size and RAM), and Wi-Fi plus BLE coexistence takes RAM from the TLS/download path.
- SoftAP: phones that join an access point with no internet either drop it ("connected without internet", Android connectivity check to `connectivitycheck.gstatic.com` expects HTTP 204) or switch to mobile data, so the setup page on 192.168.4.1 does not load; iOS expects the captive-portal probe at `captive.apple.com`; `.local` names do not work; some Android builds use private DNS and ignore the portal.

**Why it happens:**
The reference project uses BLE security-2 provisioning with a native app; the transport choice looks symmetrical until the client is a web page.

**How to avoid:**
- Recommendation: SoftAP only for v1.3 (BLE deferred). It works from the phone's camera and browser with no app. MEDIUM confidence; decide in the phase's own research with a test matrix of at least one iPhone and two Android versions (including a Pixel and a Samsung).
- Make the AP join and the page robust: DNS that answers every name, handlers for `/generate_204`, `/hotspot-detect.html`, `/connecttest.txt`, a fixed IP with DHCP, an IP-literal URL printed on the panel, a small static page with no external assets (no CDN, no fonts), and clear on-page text for "your phone may say there is no internet, stay connected".
- Show a Wi-Fi join QR (`WIFI:T:WPA;S:...;P:...;;`) on the e-ink panel so the user never types a password; the e-ink panel has no connectivity so it works offline.
- Test in both languages; the page is served by the frame, so the French and English strings live in firmware or a minimal embedded table and add to the image size.

**Warning signs:**
A plan that says "use ESP-IDF wifi_provisioning" without naming the client; a manual test on one phone; a setup page that loads assets from the internet; a "connected without internet" prompt not mentioned in the user help.

**Phase to address:**
Wi-Fi setup phase (research first, as the phase's first plan).

---

### Pitfall 10: The Wi-Fi password travels in the clear or to the server, and the access point has a guessable key

**What goes wrong:**
An open setup AP lets anyone nearby read the password a user enters over HTTP. A WPA2 AP with a shared or derived-from-MAC key is guessable. A "status" report that includes the SSID or a diagnostic dump that includes the stored network leaks the password to the server, which breaks the rule in SEED-013 ("the Wi-Fi password stays between the phone and the frame and is never sent to the server"). The ESP-IDF provisioning docs state protocomm security 0 has no encryption or authentication and is not for production; security 2 (SRP6a with AES-GCM) is the recommended scheme, and proof-of-possession belongs to security 1 only (Espressif docs). Security 2 needs a client that speaks SRP6a, which a plain web page does not.

**Why it happens:**
The easiest SoftAP page is plain HTTP on an open network, and the fix needs a key that the user can obtain without a label (existing frames have none).

**How to avoid:**
- A per-session random WPA2 passphrase, generated on entry to setup mode and shown only on the e-ink panel with the join QR. Physical sight of the panel is the proof of possession, it works for already-deployed frames (no label needed), and nothing derived from the MAC or serial is used. Window closes on success or timeout, and the key is not stored.
- Do not return the stored SSID or password in any HTTP response or log line; show "network saved" only. Keep passwords out of `ESP_LOGx` and out of the telemetry (Pitfall 15).
- Rate-limit attempts on the setup page and accept a single submission at a time.
- State plainly in the user help that the frame stores the password in clear in its own flash (NVS encryption is off: `firmware/SIGNING.md`), and plan a "forget networks" path for frames that are handed to someone else (Pitfall 21).

**Warning signs:**
`CONFIG_..._SECURITY_0`; an AP name that encodes the MAC with a fixed passphrase; any log or header that includes `ssid`; a QR printed on a sticker with a permanent key.

**Phase to address:**
Wi-Fi setup phase.

---

### Pitfall 11: The setup screen stays on the wall, or the plane screen comes back stale, because the image hash is not managed

**What goes wrong:**
The device skips the download when the server's `image_hash` equals the one stored in NVS. If setup mode draws a screen without writing a sentinel hash (as the UPDATING screen does) the next wake sees "unchanged" and leaves the setup QR on the glass. If the screen is drawn from compiled masks (as the no-connection and updating screens are), adding a new screen means a new mask header that must be regenerated in the same container as CI (`python:3.14` plus libraqm; macOS output drifts by 1 px) and checked per panel size (800x480 and 1200x1600), and any per-language text is baked in.

**Why it happens:**
The hash short-circuit is invisible until a new screen type appears. Mask regeneration is a known gotcha of this repository.

**How to avoid:**
Copy the UPDATING screen's sentinel approach exactly (`draw_updating_screen()` in `state_machine.c`), test "setup shown, setup left, next poll redraws the plane screen" on a host test and on glass, and generate masks only in CI's environment. Bound the number of panel redraws per setup session (entry, success or timeout exit) and count them in the plan's energy estimate.

**Warning signs:**
Setup screen visible after a successful setup; a new `*_mask.h` generated on a Mac; only one panel size tested.

**Phase to address:**
Wi-Fi setup phase.

---

### Pitfall 12: The setup flow assumes the frame is awake, the wizard waits for a frame that sleeps

**What goes wrong:**
The getting-started wizard asks the user to pair, choose a mode, set a location, and "check the frame is online". A frame polls every few minutes to hours (server-set `sleep_s`), so "waiting for first contact" can take as long as the wake interval; a user who moves the frame to a new network, enters it, and sees nothing for an hour concludes it failed. Backoff after a failed first attempt grows to hours. Also, the pairing code shown by an unclaimed frame has an expiry (Phase 55), and a wizard that holds the user for longer than the code lifetime sends them back to the start.

**Why it happens:**
Wizards are designed against an always-on device. This device is on a duty cycle that is part of its battery promise.

**How to avoid:**
- First-contact fast path: a frame in setup mode, or just provisioned, polls at a short fixed cadence for a bounded number of minutes (cap total energy), then returns to the server-set interval; the server tells it via `sleep_s`, so no firmware logic is needed beyond honouring a short value (the 60 s minimum interval exists). Verify what the unclaimed-frame cadence is today and write it down.
- Make wizard steps that depend on the frame explicit and resumable: "waiting for your frame (this can take up to X minutes)", with the exact power-cycle instruction, and let the user leave and return without losing state.
- Check code expiry against the realistic wizard time and refresh the code on the panel when it expires.

**Warning signs:**
A spinner with no estimate; wizard state kept in the browser only; the wizard's test run on the stub server with a 5-second wake.

**Phase to address:**
Wizard phase, after the Wi-Fi setup and flashing-tool phases.

---

### Pitfall 13: Telemetry fields shipped before the server can parse them silently kill all wake stats

**What goes wrong:**
`server/wake_stats.py` drops the whole `X-Wake-Stats` header on any violation: an unknown key, a value above its bound, a header over 192 bytes, or `v` other than 1. The header's worst case today is 173 bytes (`wake_telemetry.h`), so only 19 bytes of headroom exist. New firmware that adds a heap, channel or reason-code key before the server learns it removes all wake timing from the server (the telemetry the owner uses to measure energy) with no error anywhere, and with all frames updating at once it happens fleet-wide. A frame rolled back to old firmware sends fewer keys and must still be accepted.

**Why it happens:**
The strictness was a good security decision (bounded, validated, drop on doubt) and a CI test pins the two limits together (`server/test_wake_stats_firmware_agreement.py`), but the deploy order is not enforced, and new fields compete for 19 bytes.

**How to avoid:**
- Put the new diagnostics in a second header (for example `X-Diag`, its own `v`, own size cap, own drop-all semantics) so a violation there can never discard the energy telemetry. Keep `X-Wake-Stats` frozen.
- Deploy order rule: server accepts new keys first (deploy gate), then the firmware release is published and promoted. Make it a checklist item in the release procedure and, better, a test that the server's accepted-key set is a superset of what any imported release declares (the release manifest can carry a telemetry schema version).
- Server accepts both old and new shapes for as long as any frame can be running old firmware (every frame that is not updated, plus rollbacks).
- Count dropped headers on the server (a counter in `device_health` or the health page) so silent loss becomes visible.

**Warning signs:**
A firmware diff that raises `FP_WAKE_STATS_MAX_LEN`; wake columns going NULL on all frames after a release; no counter for rejected headers.

**Phase to address:**
Telemetry phase (design the second header and the deploy-order rule before writing firmware).

---

### Pitfall 14: Crash records placed in memory or flash that does not survive the crash

**What goes wrong:**
SEED-017 wants program counter, task and reset count after a crash. The wake record lives in `RTC_DATA_ATTR`, and the code states that a soft reset re-runs the C runtime init for `.rtc.data` (`state_machine.c`, comment before `esp_restart()`), so a panic-reset loses it. RTC memory is also cleared on power loss, which is the case that matters most for a brownout. A core dump partition cannot be added to frames in the field (partition table is frozen). Writing to NVS from inside a panic handler is unsafe.

**Why it happens:**
The existing record is a good pattern for wake timings, and the natural reuse is wrong for crashes.

**How to avoid:**
- Use `RTC_NOINIT_ATTR` with magic and checksum (survives software resets, including panic) for a small crash record, copied to the telemetry on the next wake; accept that a true power loss or brownout leaves no record, and use `esp_reset_reason()` (already reported as boot reason) for that case. Confirm on the ESP32-S3 with a fault-injection test that the record survives a panic, a task watchdog and an abort, and is absent after power cycle. MEDIUM confidence until bench-tested.
- Keep the record bounded (a few words), validated at read, and cleared after a successful report.
- If more than RTC memory is needed, write the ring into the existing `nvs` namespace, in the normal task, at the end of a failed wake (the failure exit already writes `FP_NVS_BACKOFF_N`), never in the panic path.
- Do not collect a stack dump or a log tail by default: stack contents can hold tokens or network names (Pitfall 15).

**Warning signs:**
A crash record in `RTC_DATA_ATTR`; a plan that mentions a core dump partition; a field that is always empty after the first real brownout.

**Phase to address:**
Telemetry (firmware) phase, with bench fault-injection evidence.

---

### Pitfall 15: Telemetry that quietly identifies a home

**What goes wrong:**
SEED-017 constrains telemetry to "counters, codes and durations ... no network name, no location", and then lists "the channel, the access point identifier" among the gaps. A BSSID identifies a specific router and can be located to a street through public Wi-Fi location databases; the channel and RSSI trace are weaker but add to a fingerprint. Combined with the server seeing each frame's public IP in access logs (Caddy keeps them, SEED-019), the frame's id, owner and a stable location proxy sit in one place. The "short bounded log of the last wake" option can embed an SSID, a URL, a token or an IP if it is a raw log tail. The fleet export token reads any frame (SEED-019), and co-managers and the admin console reach health pages. None of the frames' owners have been told what is reported (`COMPLIANCE.md` has no section on device telemetry).

**Why it happens:**
Diagnostics are written by engineers asking "what do I need to debug this", not "what could this identify".

**How to avoid:**
- Allow-list by construction: define each telemetry field in one table (name, type, range, purpose, who can see it), generate firmware formatter and server parser from it, and refuse any field not in the table. No free-text fields. The log option is a list of event codes, never formatted strings.
- Replace the BSSID with a keyed hash on the device (HMAC keyed by a device secret, truncated) that detects "the frame is on a different access point" without revealing which one; drop the channel unless a specific debugging need is named. Use the association's own result (reason code) rather than a Wi-Fi scan (a scan costs far more energy than a header).
- Scope reads: owners and co-managers see plain-language state, the admin sees technical detail, the export token (Pitfall 24) is scoped. Add a "what your frame reports" page in both languages and a `COMPLIANCE.md` section before the first frame leaves the owner's home. The owner is in France and sends data about other households, so ask the owner to take it to the right legal reading (CNIL/GDPR); this research does not give one.
- Define IP-address handling for access logs (rotation, retention), and decide whether per-device ids go in the access log at all.

**Warning signs:**
A field named `ssid`, `bssid`, `ap`, `ip`, `lat`, or any `char[]` that is not a fixed token; a log that is "the last N lines"; no retention statement for Caddy logs; a telemetry change reviewed only by the person who wrote it.

**Phase to address:**
Telemetry phase (field table and privacy page) before firmware work; wizard phase for the owner-facing wording.

---

### Pitfall 16: The "battery cost" of telemetry is estimated from the wrong thing

**What goes wrong:**
Two errors in opposite directions. Overestimate: worrying about 100 bytes of header, which is microjoules next to a 20-25 s panel refresh and a TLS handshake, and so cutting useful fields. Underestimate: shipping features whose real cost is elsewhere. The real costs are (1) any extra radio-on time (a Wi-Fi scan for channel or AP info, retries, an upload of logs, a second request), (2) flash writes at every wake (a ring written to NVS on each wake adds erase and program bursts and wear), (3) extra awake time for heap or crash bookkeeping, and (4) a larger bad-case wake when a failure ring is non-empty and gets sent.

**Why it happens:**
No before/after measurement, or a bench measurement that does not reflect a fleet of different homes.

**How to avoid:**
- Gate every telemetry change on measured `awake_ms` and `wifi_ms` (already reported, p50 and p95 per frame) on the owner's frames for at least 48 hours before and after, using the Phase 47.1 method for energy, with a stated limit chosen by the owner. The measurement uses existing data, so it is free.
- Write to flash only on events (a failed wake, a crash), never on a healthy wake; keep healthy-wake bookkeeping in RTC memory.
- Use values the radio stack already has after association (RSSI, reason code). No scan.
- Log-on-request needs a server-to-device flag in the display response; budget one extra small upload per request, rate-limited server-side, never automatic.

**Warning signs:**
A NVS write in the healthy path; a scan call in `wifi.c`; a change merged with no `awake_ms` comparison.

**Phase to address:**
Telemetry phase (acceptance criteria are the before/after numbers).

---

### Pitfall 17: Retention, vacuum and lifecycle actions destroy or bloat the data the battery work depends on

**What goes wrong:**
`device_health` has no retention (only `poll_cycles` and `route_lookups` are pruned at 14 days, `server/history_db.py`). A naive fix is `DELETE FROM device_health WHERE ts < ?`, which fails in four ways:
- SQLite does not shrink the file on delete; freed pages are reused but the file stays large and the daily backup (a full tar.gz of every `history.db`, newest 14 kept) stays large times 14. A `VACUUM` needs about twice the file size free and holds a lock that blocks the device server's `_record_device_health` writes (busy timeout 5 s), which silently drop rows.
- Deleting raw rows without first writing rollups loses information that cannot be rebuilt, and an hourly mean of `battery_mv` erases the sag that identifies per-wake energy (SEED-019's whole method) and the first/last readings of each wake.
- Pruning that runs inside the 30-second poll cycle can overrun its time budget on a large table and delay detection for every frame.
- The lifecycle actions interact with the data: re-activate wipes the frame's directory (history included), `devices remove` leaves an orphaned directory that is still archived (SEED-019), and the live frame's history sits at the state root while others sit under `devices/<id>/`, so a prune loop that iterates `devices/*` skips the live frame.

**Why it happens:**
The table is small today (about 20 MB per device per year at 12 wakes per hour; about 100 MB at 60 per hour; scale numbers are SEED-019's estimates, not measurements), so the missing retention never hurt. The problem arrives with lifecycle events and long-running battery studies, not with raw size.

**How to avoid:**
- Order of operations in one transaction per batch: aggregate into a `device_health_daily` table (min, max, mean, last, count of `battery_mv`; wakes; failures by boot reason; fw versions; mean wake interval; `awake_ms` p50/p95; counts of OTA tokens), then delete only rows covered by a rollup, in small batches (a few thousand rows) per cycle. Make the rollup idempotent (keyed by device and day) so a retry never double counts.
- Keep raw rows long enough for the battery method (decide per SEED-019: at least the length of a full-discharge run), roll up after that, keep daily rollups indefinitely (tiny).
- Reclaim space with `auto_vacuum=INCREMENTAL` set before the table grows (changing it later needs a `VACUUM`), then `PRAGMA incremental_vacuum(N)` in the nightly job, never a full `VACUUM` in the request path. Run a WAL checkpoint after a prune.
- Make the lifecycle actions archive-before-wipe: re-activate and remove first export the history (compressed file next to a deleted directory, or a rollup kept in `fleet.db`), recorded in the audit log. Include the live frame explicitly in the prune loop and in the tests.
- Scale tests: generate a 1-year, 60-wakes-per-hour table in a temp directory and assert prune time, file size after incremental vacuum, backup time and the poll-cycle budget.

**Warning signs:**
A prune that is only a `DELETE`; a rollup that has no per-wake battery columns; `database is locked` entries in the device server log; the backup archive growing steadily; a `devices/*` glob with no live-frame case.

**Phase to address:**
Retention and fleet read-out phase (server only, can ship before any firmware release; SEED-019's step 1).

---

### Pitfall 18: Historic data are contaminated, and a curve is then "validated" on them

**What goes wrong:**
Until PR #691 (commit `6d070272`, 2026-11-29), the live frame's `device_health` rows came from a Caddy access-log tailer that stored every display request whichever frame sent it, so a second frame's readings landed in the live history and both frames showed the same battery. The fix removed the tailer and added `server/repair_live_battery_history.py` (report, and with `--apply` remove). SEED-019 listed this as an open, unverified question; it was real. Anything computed from the live frame's history since the EE04 began polling (including the 2 865-row export of 2026-11-01 to 11-15, "packs not told apart") mixes sources. The old Caddy log rolls at about 10 MiB and was never archived, so lost rows cannot be recovered.

**Why it happens:**
Curve work starts from "we have data". The data's provenance was not part of the schema, and the live frame's storage differs from all others.

**How to avoid:**
- Before any analysis, run the repair report against production and decide with the owner which date range is clean; record that date as a hard lower bound in the analysis code and in `hardware/BATTERY-MODEL.md`. Do not apply the repair without a backup and the owner's approval.
- Add provenance columns going forward (cell/pack identity, hardware type, firmware version, curve version in use at the time) as part of the new rollup table, so every row says what it measured.
- Treat any statement derived from pre-fix rows as unverified, and mark it so in the doc.

**Warning signs:**
A plot with two interleaved voltage traces for the live frame; identical voltages on two frames at the same minute; analysis that starts from the export endpoint without a date filter.

**Phase to address:**
Battery validation phase (first plan) and the retention phase (provenance columns).

---

### Pitfall 19: A flashing and provisioning tool that handles the enrolment secret and Wi-Fi password carelessly

**What goes wrong:**
Today `provision.sh` takes the Wi-Fi password from an environment variable or a no-echo prompt and generates the enrolment secret per run. A tool that chains build, flash, provision and register in one command and "optionally prepares several frames in a row" multiplies the leak surfaces: the secret and password on a command line (`ps` and shell history), in a temp CSV for the NVS image (`nvs_partition_gen` input), in the tool's own logs and in a batch report, in the label file, in a crash traceback, in `.planning/` or `hardware/BRINGUP-LOG.md` by habit, or in a GitHub Actions log if the tool is ever run in CI. The server side stores only a hash, but the plaintext secret is on the frame and in whatever the tool wrote on the way. A re-run for an already-provisioned device silently replaces the secret and, if registration fails afterwards, leaves a frame that can no longer enrol (`provision.sh` already prints this warning).

**Why it happens:**
Automation tools aim at fewer prompts and more output; output is where secrets leak. Batches reuse one Wi-Fi password in memory for hours.

**How to avoid:**
- Secrets only in memory and a `0600` temp directory created per run and removed in a `finally` block (and `trap` in the shell wrapper); never as argv (no `--wifi-pass`), never echoed, never in a log or report; the batch report holds MAC, device id, pairing code, firmware version and result only, and a test greps the whole output for the password and the secret.
- Make registration and flash transactional: generate secret, register the hash as pending first, flash and provision, verify first contact, and only then mark ready; if any step fails, say so and give the exact undo (delete the pending row) instead of leaving half-state. Re-running for the same MAC must refuse unless `--replace` is given.
- Keep the existing live-frame guards (`SKYPANE_LIVE_FRAME_PORT`/`MAC`, typed MAC) and test them with the tool as it runs, not only with `provision.sh` (see Pitfall 20).
- Prefer Wi-Fi to be absent from the tool in the long run: with Wi-Fi setup working, the tool provisions the secret and API base only and the user enters the network (SEED-014 notes the tool may still write a first network). If it writes one, read it from the environment of that run only.
- Run the tool in an isolated working directory with a check that `git status` shows nothing new under the repository.

**Warning signs:**
`--wifi-pass` flag; `set -x` in the wrapper; a report file with a `secret` column; a test suite that stubs `esptool` and never inspects what was written to disk.

**Phase to address:**
Admin flashing-tool phase.

---

### Pitfall 20: The tool's tests stub the very CLIs whose arguments break in production

**What goes wrong:**
The project already lost a release to this (PR #158: deploy tests stubbed the CLIs `activate.sh` calls, so argv bugs reached prod). A flashing tool chains `esptool`, `espsecure`, the NVS generator, `fleet_cli.py devices register-pending` and docker for the pinned IDF image; each has version-sensitive argument forms. A stubbed test passes while the real command rejects the arguments, and, worse, a mistaken port or chip flashes the live frame.

**Why it happens:**
Hardware cannot run in CI, so every external call is mocked, and the mock accepts anything.

**How to avoid:**
- Test the real argv: stubs record argv and a second test validates each recorded argv against the real tool's parser (`esptool.py write_flash --help` in the pinned image, or the tool's argparse in-process), and `register-pending` is run for real against a temp state directory.
- One scripted hardware session on the EE04 (not the live frame) per tool version with the transcript in `hardware/BRINGUP-LOG.md`, as earlier phases do.
- Preserve and test the live-frame refusals (exit code 3) through the new entry point.

**Warning signs:**
A test double for `esptool` that returns 0 for any args; no hardware-session evidence for the tool phase; the tool's first real run is on a new frame for a user.

**Phase to address:**
Admin flashing-tool phase.

---

### Pitfall 21: A frame handed to another person keeps the previous home's secrets

**What goes wrong:**
"Ready to give" means frames change hands. A frame returned, resold, or re-paired still holds the old Wi-Fi password and the old enrolment secret in its flash (NVS encryption off), and the old server-side owner relationship may still exist. With runtime Wi-Fi entry (Pitfall 8) there are now more places for the old network to live.

**Why it happens:**
No hand-over or wipe story: the cable tool is for the owner's own preparation, and the frame has no buttons.

**How to avoid:**
- Define "reset frame" explicitly: server-side retire (exists), then a device-side "forget networks, keep enrolment" and a cable "wipe all and re-provision" in the flashing tool. Document in the wizard and the tool what each leaves behind.
- Do not claim secrecy the frame cannot provide (no flash encryption, by decision in `firmware/SIGNING.md`); say so in the user help.

**Warning signs:**
A hand-over procedure that is only "pair it again"; no step that erases the `secret` partition of a returned frame.

**Phase to address:**
Flashing-tool phase (wipe), Wi-Fi setup phase (forget networks), wizard phase (wording).

---

### Pitfall 22: Validating a battery curve with no reference, and calling consensus accuracy

**What goes wrong:**
Fleet telemetry reports millivolts as read by each unit's ADC, with a per-unit offset and divider tolerance (one multimeter comparison exists: 4.12 V against 4098 mV on one EE04 on 2026-11-18). Without a reference, any curve fitted to the fleet is a curve of the ADC readings, and it can be internally consistent and wrong. Population statistics hide a unit offset (every frame is off by about 100 mV and the knots move with it), and a median across frames of different cells gives a curve for no real cell. The telemetry also has no cell identity, capacity, age or temperature, and the top segment (4000-4112 mV) was never calibrated against a discharge. Vendor capacities are ratings, never measured.

**Why it happens:**
"We have thousands of rows" feels like evidence. Volume is not accuracy.

**How to avoid:**
- Follow SEED-019 step 3: a reference step per hardware type before refining any curve: a few multimeter or fuel-gauge points per type and a recorded cell identity. Store a per-unit ADC correction (offset and gain) with the device config and apply it server-side, never in firmware first, so it can be revised without a release.
- Use telemetry only for what it can show without a reference: monotonic discharge shape, time-to-cutoff from a known full state, sag under known load (the awake_ms and reboot events), relative drift between wakes. Label every other conclusion "provisional" with the gap listed (the seed's own rule).
- Fit per (hardware type, pack identity, firmware curve version), never pooled. Report uncertainty, not a single curve.
- Do not change `server/hardware.py` profiles or the live frame's displayed percentage until the owner agrees ("Must not break" in SEED-019: golden hashes, `stub-server/test_phase47_freeze.py`, the live frame's battery display).

**Warning signs:**
A fitted curve with no per-unit offset; a doc line "validated from fleet telemetry" with n frames and no reference points; a pooled fit across EE02 and EE04; a profile change in the same pull request as an analysis.

**Phase to address:**
Battery validation phase, after the fleet read-out and reference-step plans.

---

### Pitfall 23: Telemetry cannot see the data that matters for a curve (censoring, charging, sampling bias)

**What goes wrong:**
- Survivorship and censoring: a frame that dies mid-run stops reporting, so end-of-discharge behaviour is sparsely observed; a wake that fails loses its own battery reading (SEED-019).
- Charging: frames on a charger or with a pack being swapped produce rising segments that look like measurement noise.
- Load state: the battery reading is taken before Wi-Fi (good), but after a panel refresh the pack is recovering; readings differ by tens of millivolts with the preceding workload. Temperature is not measured.
- The sampling interval changes per frame and per mode (wake interval, quiet hours, power-saving), so unweighted statistics favour fast-waking frames.
- The BATTERY EMPTY park at 3300 mV means no frame goes below it unless the owner chooses, so the 0 percent knot is observed only on deliberately discharged units.

**Why it happens:**
The data were collected for health display, not for estimation.

**How to avoid:**
- Define the dataset per question (discharge-only segments, resting reads only, one pack identity) and write the filters in code with tests on synthetic series; keep the filters in the rollup design (Pitfall 17) so they survive retention.
- Weight by time, not by row; drop segments with a detected charge; record the reading context (outcome token of the previous wake, minutes since the last redraw) as columns.
- Keep a short, planned discharge run on a reference frame per type for the knots telemetry cannot reach (the seed says a multimeter comparison stays possible).

**Warning signs:**
Row-count weighted averages; no handling of charge events; a fit that includes post-redraw readings with no flag.

**Phase to address:**
Battery validation phase.

---

### Pitfall 24: The fleet read-out is one global token that reads every frame, and it cannot read a fleet

**What goes wrong:**
`GET /api/export/battery-history` takes one bearer token (`SKYPANE_EXPORT_TOKEN`) that reads any frame, answers one device per request, caps at 100,000 rows (about 70 days at 60 wakes per hour), loads the whole body in memory, and has no device listing or hardware-type column (SEED-019). Fixes made quickly tend to widen it: a "list all devices" route behind the same global token, or removing the cap, which exposes memory growth in the stdlib `ThreadingHTTPServer` companion.

**Why it happens:**
The endpoint was built for one analyst reading one frame.

**How to avoid:**
- Scope tokens to frames or to a role (admin-only for fleet reads; owner tokens for own frames), store only a hash, rotate, and audit reads. Stream paged responses (cursor on `(ts, id)`), cap rows per page, add a hardware-type column and a device listing for the admin scope only.
- Reuse the access-control model of `companion/access.py` and the route table in `companion/routes.py` (default-deny), with the access-matrix test updated for the new routes.
- Check the exported row against `ARCHITECTURE.md` persistent-state map so the new route never reads another frame's directory by path.

**Warning signs:**
A new route that takes `device=` and does not pass through the access matrix; `fetchall()` on a year of rows; a token compared with `==`.

**Phase to address:**
Retention and fleet read-out phase.

---

## Moderate Pitfalls

### Pitfall 25: Per-type releases and the shared signing key make "all frames" mean different things

**What goes wrong:**
There is one schedule per hardware type and a single signing key. A release for `ee02` and one for `second` are separate binaries from one tag; an image signed for one board passes the other board's signature check (the descriptor has no board field, `firmware/SIGNING.md`). If the policy offers a `recommended` version by name, a type mismatch in the promotion step offers the wrong binary to a type, and only the server's typing protects the frame.
**Prevention:** Promote per type, never by tag alone. Keep the existing import checks (manifest `hardware_type`, size, SHA-256) and add a test that `compute_offer()` for a type never returns an image whose manifest type differs. Make the Update page show type and version together.
**Phase to address:** Release-safety phase.

### Pitfall 26: The image outgrows the slot or the 90 percent gate

**What goes wrong:** SoftAP, an HTTP server, a captive DNS, embedded page strings (two languages), a second telemetry formatter and possibly BLE together can add several hundred KB. The live image is 1.38 MB of a 2.43 MB slot with a 90 percent gate (about 2.18 MB). The hard limit also protects OTA: an image above the slot cannot be installed over the air, and the partition table cannot change.
**Prevention:** Set a size budget per feature in the plan (for example Wi-Fi setup at most 250 KB), check `size` in CI per board, and keep the deliberate choice of SoftAP over BLE (Pitfall 9) in mind. Remove unused components in `sdkconfig` as part of the work.
**Phase to address:** Wi-Fi setup phase.

### Pitfall 27: The server rejects or rate-limits frames that now send more or poll faster

**What goes wrong:** A first-contact fast poll (Pitfall 12), a log upload, and a crash report add requests. The global request budget (at most 1 request per second to providers) concerns outbound provider calls, but the device server, Caddy, the companion's throttles and any per-IP limits can still reject bursts when many frames update or restart at the same time (an all-at-once release means every frame downloads 1.4 MB within one wake interval).
**Prevention:** Make the OTA download endpoint cacheable and static from Caddy (images are content-addressed); stagger by the frames' natural wake phases rather than by design; load-test the fleet-size case (tens of frames) against the VPS; set an upper bound on log uploads per frame per day.
**Phase to address:** Release-safety phase and telemetry phase.

### Pitfall 28: Schema changes to `device_health` break old frames or old data

**What goes wrong:** Columns are added lazily per `history.db` (`_WAKE_COLUMN_TYPES` and an `ALTER TABLE` helper). Each per-device database migrates on first use; a migration that fails on one frame's database is hidden behind "a write failure never breaks a poll", so telemetry for that frame silently stops.
**Prevention:** Run migrations eagerly in a nightly job with a report, count failed writes in a visible counter, and add a test that opens a database created by each previous release shape.
**Phase to address:** Telemetry phase.

### Pitfall 29: A server-driven "send logs" or "enter setup" flag becomes a remote control channel

**What goes wrong:** Any new field in the display response that makes the frame do something expensive (upload, scan, open an AP) is a way for a server bug, a compromised VPS or a replayed response to drain every battery at once.
**Prevention:** Device-side rate limits and caps that the server cannot override (at most one log upload per N hours, no setup entry from a server flag while Wi-Fi works), fields validated like the existing offer fields (`validate.c`), and a "never remotely erase" rule (Pitfall 8).
**Phase to address:** Telemetry phase and Wi-Fi setup phase.

### Pitfall 30: Wizard step state and roles diverge from the real flow

**What goes wrong:** The wizard strings together pairing (Phase 55), mode and orientation choices, location, and the first picture of photo mode (v1.4). Wizard-specific state in the browser or the session drifts from `fleet.db`; co-managers and admins (default-deny access) see different steps; an invitation (SEED-012) that creates the Auth0 account does not send email (the app does not itself send one), so step 0 of the journey is a message the admin copies by hand.
**Prevention:** Derive the wizard's position from server state (is the frame claimed, is a location set, has it polled), so it is resumable by reload and by another device; reuse existing companion routes and the access matrix; test each role. Keep French and English strings in `companion/i18n_fr/` and measure the wizard on a real phone (see the project's real-device UI verification note).
**Phase to address:** Wizard phase.

---

## Cross-cutting: the live frame and "firmware reaches frames only by OTA"

### Pitfall 31: Bundling changes that cannot be bisected, on frames that cannot be bisected on site

**What goes wrong:** One release containing the Wi-Fi setup, the diagnostics header, a new crash handler, new NVS keys and new screens: if any frame misbehaves, there is no way to tell which change did it, and the repair is another signed release that must itself reach the frame through the possibly-broken path.
**Prevention:** One risk class per release (Pitfall 4), a short written rollback plan per release (which published release to re-offer, to which type, how the pause switch is used), and keep the older release importable and below the floor rules (a voluntary downgrade above the floor is already allowed).
**Phase to address:** Roadmap ordering.

### Pitfall 32: Changing an invariant the live frame depends on

**What goes wrong:** Touching things the owner's frame relies on: the `secret` partition semantics, the NVS key names in `nvs_schema.h`, the image hash scheme, `X-Wake-Stats` v=1, the battery display and the plane-mode render. The seeds already say "Do not edit Phase 47, 47.1 or 58 files", golden hashes of the legacy render and `stub-server/test_phase47_freeze.py` must hold, and `fp_ota_decide()`'s trial rules exist because an earlier bug existed there.
**Prevention:** Add NVS keys, never rename or retype existing ones; keep a pre-change snapshot of a real frame's NVS contents (from the live frame's own telemetry or an EE04) and a test that the new firmware reads a state written by the old one (upgrade path) and that an old firmware can still be re-offered after a rollback (downgrade path); run the freeze tests in every phase's plan.
**Phase to address:** Every firmware phase (a standing acceptance criterion).

### Pitfall 33: The production deploy and the release path are manual, and the new features add more manual steps

**What goes wrong:** Releasing requires tagging, CI build, owner signing on the Mac, publishing, deploying the server (reviewer-gated), and scheduling. Adding promotion, pause and the deploy-order rule from Pitfall 13 as unwritten conventions means a skipped step is silent.
**Prevention:** Encode the order in the release script's printed checklist and in the server (a release cannot be promoted if the server version is older than the manifest's telemetry schema), keep the owner's gate on the production deploy, and write the pause and recovery drills into `deploy/README.md`. Do not ask an agent session to run `sudo systemctl` on the VPS (blocked by the permission classifier; hand the exact command to the owner).
**Phase to address:** Release-safety phase.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Reuse `cancel_schedule()` as the "pause" | No new state | Cannot withdraw after the first frame acknowledges; one flaky frame fails the type's schedule | Never |
| New diagnostic keys inside `X-Wake-Stats` | No new header | One unknown key drops all wake stats fleet-wide; 19 bytes of headroom | Never |
| `DELETE`-only retention | Ten lines | Lost per-wake battery history, file never shrinks, locks | Never |
| Pooled battery curve across types | A single table | Wrong for both; hides unit offsets | Never |
| Open or fixed-key setup AP | Simplest page | Password readable or AP guessable | Never in a frame that goes to other homes |
| One Wi-Fi slot overwritten in place | Less storage code | A typo bricks connectivity | Never |
| Default automatic for all existing frames | One default constant | The live frame self-updates unprompted | Never |
| Keep the setup page assets on a CDN | Nicer page | Page does not load without internet | Never |
| Single firmware release carrying every feature | One release process | Cannot bisect, no safe canary | Only if each feature already shipped alone behind a disabled flag |
| Plain HTTP stub tests of the flashing tool | Fast CI | argv bugs reach production | Only alongside a real-argv test |
| Leave the old raw rows forever "until we need space" | Nothing to build now | Backup size grows by 14x; lifecycle actions destroy it anyway | A few weeks, until the retention phase |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| ESP-IDF OTA rollback | Assuming "confirmed" means "all new features work" | Confirm is for the common path; test rare paths by fault injection and host tests |
| `esp_wifi` storage | Persisting two copies of credentials | Decide storage mode explicitly and document precedence with the secret partition |
| ESP-IDF `wifi_provisioning` | Security 0 (no encryption), or PoP with security 2 (it has none; salt and verifier instead) | Per-session random WPA2 key shown on the panel, or security 2 with a client that supports it |
| Android and iOS captive portal | Serving only `/` on 192.168.4.1 | Answer all DNS names, the 204 and Apple probe paths, and show a join QR |
| Caddy | Long-lived access logs carrying IP plus device id | Define rotation and retention; do not use the log as a data source (the tailer bug) |
| SQLite WAL | File copy or `VACUUM` on a live database | Backup API (already used) and `incremental_vacuum` |
| `esptool` and `espsecure` in the pinned container | Argument forms differ between versions | Run the tool against the pinned image and test real argv |
| Auth0 invitations | Expecting an email to be sent | The app creates the user and a ticket; the admin copies the message |
| GitHub Release assets | Publishing a release the server cannot parse | `scripts/fw_publish_signed.py --dry-run` imports into a scratch registry first (existing) |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Unbounded `device_health` | Large DBs, 14x archives, slow health page | Rollup plus batch prune plus incremental vacuum | Months, any frame; hundreds of MB per frame per year at 60 wakes per hour |
| Whole-body export in memory | Companion RSS spikes, timeouts | Paged streaming, cap per page | Past 100,000 rows or several concurrent exports |
| Prune inside the 30 s poll cycle | Detection delayed for every frame | Batch limit and time budget per cycle; nightly job for bulk | First prune of a large table |
| All frames download at once | VPS bandwidth and CPU spike, many first redraws at once | Static content-addressed image from Caddy, cache headers | Tens to hundreds of frames |
| Per-wake flash writes | Flash wear, extra energy per wake | Event-only writes; RTC memory for healthy wakes | Over months of 60 wakes per hour |
| First-contact fast poll never ends | Battery drain on unclaimed frames | Hard cap on number and duration | When a frame sits unclaimed in a drawer |
| Setup windows repeating | Battery drain in a home with a dead router | Windows follow backoff, with a total budget | One router outage of a week |
| Extra panel redraws (setup screen, restore) | 20-25 s radio-off, energy and e-ink wear | One draw on entry, one on exit | Repeated entries |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| One global export token reads all frames | Any leak exposes the fleet's telemetry (High) | Scoped, hashed, rotatable tokens; audit reads |
| BSSID, channel or IP in telemetry | Locates a home (High, privacy) | Keyed hash on device, allow-list table, no free text |
| Wi-Fi password in logs, headers, status or crash data | Credential leak to server or logs (High) | Never formatted into any string that leaves the device; test that greps outputs |
| Setup AP open, MAC-derived, or fixed key | Password capture, rogue provisioning (High) | Per-session random key shown on the panel |
| Server flag that triggers expensive device behaviour | Fleet-wide drain from a bug or compromise (Medium) | Device-side caps the server cannot raise |
| Remote credential erase | A server bug becomes a fleet outage (High) | Forget networks only with physical presence |
| Flashing-tool secrets in argv, temp files, reports | Secret exposure through `ps`, logs, repo (High) | In-memory, `0600` temp dir cleaned in `finally`, output grep test |
| Signing key near automation | Fleet-wide malicious update (Critical) | Keep the existing rule: the key only on the owner's Mac; the policy changes nothing about it |
| Re-registering a frame silently replaces its secret | Frame cannot enrol | Refuse unless `--replace`, transactional order |
| Telemetry visible to co-managers and users without scoping | Over-sharing with other households | Plain-language state for non-admins, technical detail admin only |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Setup screen replaces the picture at the first Wi-Fi hiccup | Owner sees a QR where the plane was and thinks the frame is broken | Strict triggers, one-time message, and a restore that is checked |
| "Ask me" with no refuse or postpone semantics | Frames that never update, several versions to support (SEED-018 Q1) | Decide: postpone for a bounded time, then it becomes automatic unless the admin marks it optional |
| "Update available" for a firmware the frame will refuse at low battery | A banner the user cannot act on | Show "waiting for the battery to recover" from the `deferred-battery` token |
| No explanation of the "no internet" prompt on phones | User disconnects and abandons setup | Printed instruction on the panel and the setup page |
| Wizard that hides the wait for the frame | User thinks it failed and power cycles repeatedly | Show the expected wait and a safe retry instruction |
| Telemetry the owner never agreed to | Trust damage with relatives and recipients | A plain "what your frame reports" page in both languages |
| Notifications of update failure to the wrong person | Co-managers surprised, owner unaware (SEED-018 Q3) | Define recipients: owner and admin, co-managers see state only |

## "Looks Done But Isn't" Checklist

- [ ] **Automatic update:** Often missing a pause that works after the first acknowledgement. Verify by pausing after a frame has reported "offered" and confirming the next poll returns no offer.
- [ ] **Per-frame update mode:** Often missing the migration for existing frames. Verify a frame with no stored mode gets today's behaviour, not the new default.
- [ ] **Poison-pill protection:** Often missing per-device attempt counting. Verify three `fail-download` results from one frame do not stop the offer to a second frame.
- [ ] **Rollback:** Often missing the rare-path test. Verify with `fault_inject` that setup entry, crash report and failed-wake ring run on a bench frame, and that the trial wake alone never enters them.
- [ ] **Wi-Fi setup:** Often missing the stage-then-commit. Verify a wrong password leaves the old network working and reports the failure next wake.
- [ ] **Setup exit:** Often missing the hash sentinel. Verify the plane screen returns after a successful setup and after a timeout, on both panel sizes.
- [ ] **Setup battery bound:** Often missing the total budget. Verify with a simulated week of dead Wi-Fi that the number of windows stops.
- [ ] **Phone matrix:** Often missing Android variants. Verify on an iPhone, a Pixel and a Samsung with the "no internet" prompt.
- [ ] **Telemetry deploy order:** Often missing the check that the server accepts new fields before the release is promoted. Verify against an old-server fixture.
- [ ] **Telemetry privacy:** Often missing a field table with a purpose for each field. Verify no field outside the table can be formatted by the firmware or accepted by the server.
- [ ] **Telemetry energy:** Often missing the before/after. Verify `awake_ms` and `wifi_ms` p50/p95 on the owner's frames, 48 hours each side.
- [ ] **Retention:** Often missing the lifecycle. Verify re-activate and remove export before wiping, and the live frame (state root) is included in prune and tests.
- [ ] **Space:** Often missing the vacuum. Verify the file size shrinks after prune on a one-year synthetic table, and the backup time stays within budget.
- [ ] **Flashing tool:** Often missing the real-argv test and the output grep for secrets. Verify both, and that the live frame is refused through the new entry point.
- [ ] **Label:** Often missing the check that the label encodes no secret that survives hand-over. Verify what the QR contains.
- [ ] **Battery validation:** Often missing the provenance cut-off. Verify the analysis starts after the date the tailer was removed or after the repair was applied.
- [ ] **Curve claims:** Often missing the reference. Verify each type has reference points, and each claim lists its gap.
- [ ] **Companion text:** Often missing French. Verify every new string exists in `companion/i18n_fr/`, and that the setup page strings (served by the frame) exist in both languages.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Bad release confirmed on frames | HIGH | Pause offers; publish and promote a fixed release (signed on the Mac); frames with working Wi-Fi take it at the next wake; frames that lost connectivity need USB |
| Frame has lost network after bad setup | MEDIUM | Setup window (next entry), or cable provisioning with `provision.sh` after a trip |
| Whole-type schedule `failed` by one flaky frame | LOW | Re-schedule; then fix the per-device counter (Pitfall 2) |
| Telemetry dropped fleet-wide by header mismatch | LOW | Deploy the server parser; no frame needs a change if the server accepts the new keys, otherwise ship a corrective release |
| History lost by re-activate or remove | HIGH (unrecoverable except from the 14 nightly archives) | Restore the frame's `history.db` from the newest archive that predates the action |
| Contaminated live history | MEDIUM | Run `repair_live_battery_history.py` report, back up, apply with the owner's approval, start analysis after the cut-off |
| Secret leaked by the tool | MEDIUM | Regenerate and re-provision the frame by cable, replace the hash in `fleet.db`, rotate the Wi-Fi password |
| Image over the slot | LOW before release, HIGH after | CI gate stops it; if it passed the gate and failed to install, the old image keeps running, publish a smaller one |
| Wrong battery curve published | MEDIUM | Server-side profile revert (no firmware change); the live frame's display depends on the profile only |

## Pitfall-to-Phase Mapping

Phase names below are proposals for the roadmapper, not decisions. They follow the dependency order that the pitfalls suggest: server-only safety work first, firmware features through a proven pipe second, human-facing flows last.

| Pitfall | Prevention Phase (proposed) | Verification |
|---------|-----------------------------|--------------|
| 1 Latest-release automatic | A. Update policy and release safety (server) | Promotion required; pause drill on the owner's frames |
| 2 Registry cannot express modes/pause | A | Offer-table test; pause after acknowledgement |
| 3 Default flips for live frame | A | Pre-policy config fixture gives unchanged offer |
| 4 First release carries all risk | Roadmap order; first firmware release | Boring release first, EE04 canary, OTA N to N+1 to N+2 on hardware |
| 5 Confirm validates only the common path | C (Wi-Fi setup), B (telemetry firmware) | Fault-injection log entries in `hardware/BRINGUP-LOG.md` |
| 6 Battery threshold and brownout | A, then G | Interrupted-update counting; conservative margin with sourced number |
| 7 Wrong setup trigger and drain | C | Host-tested trigger; simulated week of dead Wi-Fi |
| 8 Overwriting the working network | C | Wrong-password test keeps old network |
| 9 BLE vs SoftAP, phone quirks | C (first plan: research and phone matrix) | iPhone and two Android versions |
| 10 Password exposure and AP key | C | Output grep; per-session key on panel |
| 11 Hash sentinel and masks | C | Plane screen returns on both panel sizes; masks from CI environment |
| 12 Wizard waits for a sleeping frame | F (wizard) | Resumable wizard; cap on first-contact fast poll |
| 13 Header mismatch kills wake stats | B | Server-first deploy rule; old-server fixture; dropped-header counter |
| 14 Crash record lost | B | Fault injection: panic, watchdog, abort, power cycle |
| 15 Telemetry identifies a home | B (field table before code), F (wording) | Allow-list generated from one table; privacy page; `COMPLIANCE.md` section |
| 16 Battery cost estimated wrongly | B | `awake_ms` and `wifi_ms` before/after on owner frames |
| 17 Retention, vacuum, lifecycle | D. Retention and fleet read-out (server) | One-year synthetic table; archive-before-wipe |
| 18 Contaminated history | D, G | Cut-off date recorded; repair report reviewed |
| 19 Tool secrets | E. Admin flashing tool | Output grep test; transactional register |
| 20 Stubbed CLIs | E | Real argv test; hardware session on EE04 |
| 21 Hand-over leaves secrets | E, C, F | Wipe and forget-network procedures documented and tested |
| 22 No reference | G. Battery reference and curve validation | Reference points per type; per-unit correction stored server-side |
| 23 Censoring and sampling bias | G | Filters in code with synthetic-series tests |
| 24 Export token and cap | D | Access matrix updated; paged stream; scoped token |
| 25 Per-type promotion | A | Offer never serves a mismatched manifest type |
| 26 Image size | C (budget), every firmware phase | CI size per board against the 90 percent gate |
| 27 Fleet-wide load | A, B | Static content-addressed serving; fleet-size test |
| 28 Schema migration | B | Old-shape database fixtures; failed-write counter |
| 29 Server flags as remote control | B, C | Device-side caps test |
| 30 Wizard state and roles | F | Derived-from-server state; per-role tests |
| 31 Bundled release | Roadmap order | One risk class per release; written rollback plan |
| 32 Invariants of the live frame | Every firmware phase | Freeze tests, golden hashes, upgrade and downgrade fixtures |
| 33 Manual release steps | A | Printed checklist; server refuses unsafe promotion |

**Proposed order (for SUMMARY.md):** D and A (server only, no firmware, no risk to the live frame) first, in either order, since the retention work removes a standing hazard and the policy work is the safety net for everything after; then B (telemetry) as the boring first release through the new pipe; then C (Wi-Fi setup) on EE04 first; E (flashing tool) can run in parallel with B or C because it touches no firmware behaviour; F (wizard) after C and E; G (battery) uses D's read-out and B's data, and its reference step needs the owner's bench time, so start the reference points early even though the analysis comes last.

**Research flags (deeper phase research likely needed):**
- C: SoftAP versus BLE client strategy, per-session key flow, phone matrix, heap and image budget (MEDIUM confidence, needs hardware).
- B: crash record survival on ESP32-S3 (`RTC_NOINIT_ATTR` across panic, brownout) (MEDIUM, needs bench).
- G: the reference method and the fitting approach per pack (the owner's bench time).
- A and D: standard patterns, unlikely to need external research; the work is design inside the existing registry and SQLite code.

## Sources

Code and project documents read (HIGH confidence for "what the system does today"):
- `.planning/PROJECT.md`; `.planning/seeds/SEED-013`, `SEED-014`, `SEED-017`, `SEED-018`, `SEED-019`; `.planning/notes/milestone-plan-v1-3-v1-4.md`
- `firmware/SIGNING.md`, `firmware/partitions.csv`, `firmware/provision.sh`, `firmware/sdkconfig.defaults`, `firmware/main/ota_policy.h`, `firmware/main/state_machine.c`, `firmware/main/backoff.c`, `firmware/main/wake_telemetry.h`
- `server/firmware/registry.py` (`compute_offer`, `reconcile`, `cancel_schedule`, `acknowledged`, `MAX_ATTEMPTS`), `server/wake_stats.py`, `server/history_db.py`, `deploy/backup/skypane_backup.py`, `server/fleet_ops.py`
- `ARCHITECTURE.md` (OTA, pairing, wake interval sections); `hardware/SECOND-HARDWARE-SUPPORT.md` (size gate)
- Commit `6d070272` (PR #691): the Caddy-tailer contamination fix and `server/repair_live_battery_history.py`
- `gh release view fw-v1.2.1`: image sizes (live 1,380,352 bytes; EE04 1,118,208 bytes)

External (MEDIUM confidence, official documentation or community reports):
- [ESP-IDF Protocol Communication (protocomm): security 0, 1 and 2, proof of possession, salt and verifier](https://docs.espressif.com/projects/esp-idf/en/v5.4/esp32h2/api-reference/provisioning/protocomm.html)
- [Can I use: Web Bluetooth (no Safari on iOS; Chrome on Android)](https://caniuse.com/web-bluetooth)
- [WebKit Bugzilla 101034: Web Bluetooth request open since 2017](https://bugs.webkit.org/show_bug.cgi?id=101034)
- [Browser Support for Web Bluetooth (Bluefy workaround on iOS)](https://www.beaconzone.co.uk/blog/browser-support-for-web-bluetooth/)
- [ESP32 captive portal issues (probe hosts, Android and iOS behaviour)](https://www.espboards.dev/troubleshooting/issues/wifi/esp32-captive-portal-issues/)
- [ESP32 forum: captive portal not working](https://esp32.com/viewtopic.php?p=96456)
- [ESP32 AsyncWebServer connection issue from Android (Galaxy S21)](https://forum.arduino.cc/t/esp32-asyncwebserver-host-connection-issue-from-galaxy-s21/1405264)

Not verified here (LOW confidence, flagged in the text): behaviour of `RTC_NOINIT_ATTR` across a brownout on ESP32-S3; BSSID geolocation as a privacy risk (well established in general, not measured against this fleet); French and EU data-protection obligations for a hobby fleet in other households (needs the owner's own legal reading); energy figures for a setup-mode access point (estimate only, must be measured with the Phase 47.1 method).

---
*Pitfalls research for: v1.3 "Ready to give" additions to the SkyPane fleet*
*Researched: 2026-11-29*
