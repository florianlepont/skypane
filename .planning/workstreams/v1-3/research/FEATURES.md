# Feature Research

**Domain:** Hand-over of a battery-powered e-ink smart frame to relatives: Wi-Fi onboarding, getting-started wizard, admin flashing tool, remote diagnostics, firmware update policy, fleet battery validation
**Milestone:** v1.3 "Ready to give" (subsequent milestone; existing features are not re-researched)
**Researched:** 2026-11-29
**Confidence:** MEDIUM overall (HIGH on ESP-IDF mechanics and the existing code seams; MEDIUM on consumer-product comparables, which come from vendor help pages and blogs; LOW on anything legal)

Fleet reality used throughout: the owner plus a few relatives, roughly 3 to 10 frames, two hardware types (EE02 13.3 inch, EE04 7.3 inch), all on one OVH VPS, invite-only Auth0 accounts, no mailer, no push. Almost every "at scale" pattern from consumer IoT is overkill here; the hard part is that each frame sits in a home the owner cannot visit.

## Comparables Surveyed

| Product / standard | What it does | Relevance | Confidence |
|---|---|---|---|
| TRMNL (e-ink, ESP32) | On first boot opens its own Wi-Fi "TRMNL"; phone joins it, opens a config page (http://4.3.2.1), picks a 2.4 GHz network, enters password. Re-entry by holding the back button 5 to 7 s (OG) or a touch menu (X). Help centre documents AP/client isolation, 5 GHz and captive-portal-network failures | Closest analogue to a no-screen, battery e-ink frame; the failure list is the support burden to expect | MEDIUM (vendor help pages) |
| HomePlate (open e-ink firmware) | Unconfigured boot creates AP "HomePlate-Setup", draws the AP name and a QR code on the e-ink, waits up to about 15 minutes, then sleeps | Same constraint set: e-ink instructions plus a bounded timeout | MEDIUM (project README) |
| Aura frames | Frame shows a 4-digit code at first setup; the phone app pairs over Bluetooth with that code and pushes Wi-Fi; "gift" flow where the giver configures Wi-Fi and photos first; on-screen system messages explain faults | Pairing-code-on-screen and gift pre-configuration are exactly the hand-over journey | MEDIUM |
| Skylight frame | Wi-Fi chosen on the frame itself; activation by app with a 6-digit code | Confirms code-based claiming; on-frame Wi-Fi UI is not available to SkyPane | MEDIUM |
| Espressif Unified Provisioning | Two transports. BLE: in-app discovery on Android and iOS, channel stays open for feedback, about 110 KB RAM while active. SoftAP: simple, but iOS users must leave the app and join the AP in Settings, and the single radio is unreliable while it also joins the home network. SoftAP can use a unique per-device passphrase as proof of possession | Decides BLE vs SoftAP | HIGH (official docs) |
| Improv Wi-Fi (serial and BLE) with ESP Web Tools | Open standard for sending Wi-Fi credentials over Web Serial or Web Bluetooth; browser-based flashing, Chrome and Edge only | Reference for a flashing-time Wi-Fi step and for a browser-based admin tool | MEDIUM |
| Sonos | Automatic updates on by default; can be switched off with a warning that features and security patches stop; updates run in windows and postpone while audio plays | Best consumer precedent for "automatic default, user can opt out, system postpones when in use" | MEDIUM |
| IETF RFC 9019, IoTSF, NTIA | IoT updates should work without user involvement; user notice and choice recommended where a UI exists; defer to a service window; rollback if confirmation never arrives; the user must not need a truck roll | Frames the update policy: automatic is the norm, choice is a courtesy, rollback is mandatory | MEDIUM |
| ESP-IDF app rollback | Image boots in pending-verify; the app must confirm validity or the bootloader reverts. Already enabled here (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`) | The device-side safety net the "all frames at once" rollout depends on | HIGH |
| ESP Insights / ESP-IDF core dump | Heap metrics (free, largest block, minimum ever, failed allocations), crash reports; a core dump holds memory contents, so it can contain secrets | Template for the diagnostic field list and the reason not to ship core dumps | HIGH on contents; no privacy or consent mechanism found for Insights |
| UK ICO / Nominet IoT guidance | IP address and device identifier are personal data; transparency must work without a screen (notice at setup, QR on the device); legitimate interest needs a justified balance | Frames the "what this frame reports" notice | LOW-MEDIUM (guidance, not a legal reading of this project) |

## Feature Landscape

### 1. Simplified Wi-Fi setup (SEED-013 item 6)

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Setup mode that opens a temporary access point and a captive page on the phone | Every comparable (TRMNL, HomePlate, most ESP32 products) works this way; a phone and a browser is all a relative has | HIGH | New firmware: AP + HTTP server + DNS catch-all + page with scanned-network list and password field. Today `CONFIG_BT_ENABLED=n` and `fp_wifi_connect` is station-only. SoftAP is recommended over BLE (below) |
| Automatic entry when unprovisioned (first boot) | Without it a freshly flashed frame has no way to learn a network | LOW | Today a missing config returns `FP_ERR_CONFIG` ("provisioning defect"); reuse that branch as the trigger |
| A second, deliberate entry path for an already-provisioned frame moved to a new home | The seed's core complaint: moving house or a router change currently needs a cable and a computer | MEDIUM | Two cheap triggers fit a button-less frame: N rapid resets or power-cycles counted in RTC/NVS, and a fallback after a long run of failed joins (see the duty-cycle note below). TRMNL and HomePlate rely on a hardware button; the XIAO boards expose Reset/Boot only if the enclosure leaves them reachable (ENCLOSURE access question) |
| Bounded setup window with timeout | Battery safety; HomePlate waits about 15 min then sleeps | LOW | A 10 to 15 minute window, then back to normal wake/backoff. Unmeasured current in AP mode: measure with the Phase 47.1 method before fixing numbers |
| On-panel instructions during setup, drawn by the firmware | The frame cannot reach the server, so the server cannot draw the screen (the "no connection" and "updating" screens are already firmware-drawn from compiled masks) | MEDIUM | A new compiled mask (join the frame's network, open the page) for each panel size, as the existing masks. A dynamic QR needs an on-device QR encoder (not verified as available in the ESP-IDF 5.3.1 toolchain); a static mask plus a per-device AP name and passphrase on the identity label (SEED-014) avoids it |
| Wi-Fi password stays between phone and frame, never sent to the server | Explicit owner constraint | LOW (by design) | Credentials are written to device storage only; the server never sees SSID or password. Telemetry must keep excluding them |
| Plain failure feedback on the phone page ("wrong password", "network not found", "5 GHz not supported") | TRMNL's most common support issues are exactly these (2.4 GHz only, AP isolation, captive-portal networks) | MEDIUM | The same single radio serves the AP and the join attempt (Espressif notes this is unreliable); join test must keep the AP up long enough to report the result |
| Survives a normal firmware update | Setup would be useless if an OTA wiped it | MEDIUM | Where runtime credentials live is a hard constraint: the partition table and bootloader are never OTA'd, the `secret` partition holds only the enrolment secret and is "never erased by the application", and `nvs` is 24 KB. Decide the storage (most likely `nvs`) first. `provision.sh --reset-device-state` erases `nvs`, which would erase runtime-set Wi-Fi |

Duty-cycle note (analysis, unmeasured): a 15 minute AP window at an assumed 100 to 200 mA is roughly 25 to 50 mAh. Repeating it every 6 h during a long outage would cost on the order of 100 to 200 mAh per day, which drains a 10000 mAh pack in about two to three months. So the failure-triggered path must be rare (for example one window after several days of failures, then a long pause), and the gesture path is the main one. Measure AP-mode current before fixing numbers.

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Per-device AP passphrase printed on the identity label | Proof of possession; avoids an open AP that exposes the home-Wi-Fi password to neighbours for the duration of setup (TRMNL's AP is open by default). Espressif recommends a unique per-device passphrase | MEDIUM | Needs the admin tool to generate and print it (SEED-014) and the firmware to derive or store it. Strongly recommended if setup is reachable for 10+ minutes |
| Remember more than one network | A frame that moves between two homes or has a phone-hotspot fallback; the seed lists it | MEDIUM | Small NVS list, try in order. The failure-backoff and telemetry (attempt count) assume one network today |
| Setup works while the owner is not present (relative follows a one-page leaflet or a link) | The whole point of hand-over | LOW | Mostly copy: a bilingual printable "if the frame loses Wi-Fi" card; links to the on-label pairing code |
| BLE provisioning through a phone web page (Web Bluetooth) | Smoother than joining an AP, no Settings detour on iOS | HIGH | Web Bluetooth is not available on iOS Safari. Costs about 110 KB RAM while active and a NimBLE stack that is deliberately disabled today. Do not do this in v1.3 |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Sending Wi-Fi credentials via the server or companion ("type it in the wizard") | Seems simpler in a wizard | Breaks the owner's constraint; the server would hold home Wi-Fi passwords | Phone-to-frame only |
| BLE provisioning in v1.3 | Best consumer UX in Espressif's own guidance | iOS web path missing; RAM and flash cost; needs native app or browser caveats; image budget is 90 percent of 0x250000 | SoftAP captive page; revisit with a native app |
| A permanently available setup AP | Always recoverable | A standing open AP is attack surface and battery drain | Triggered, time-boxed, passphrase-protected window |
| Entering setup mode after a short Wi-Fi outage | Quick recovery | A router reboot would open the AP and burn battery (duty-cycle note below) | Require many failures over days, or a deliberate gesture |
| An on-frame menu for Wi-Fi selection | What Skylight does | No inputs; contradicts "no on-device settings/menu UI" in PROJECT.md out-of-scope | Phone page only |

### 2. Getting-started wizard in the companion (SEED-013 item 4)

Scope note: in v1.3 photo mode and orientation do not exist, so the wizard covers pair, name, place or runway and the first-picture check; mode and orientation steps are a v1.4 extension and the wizard must be a list of steps that can grow.

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Guided sequence over the existing pages: pair by code, name the frame, location or runway (detection mode), confirm the first image | Aura, Skylight and TRMNL all end first-run with "your frame now shows X" | MEDIUM | Reuses `pair_frame_page.py`, `frame_name_page.py`, `place_page.py`, `detection_page.py`; the work is the shell (steps, state, routing in `companion/routes.py`), not new settings |
| Live "frame connected" detection | The user must know the code was accepted and the frame is alive | MEDIUM | Poll the existing health or pairing state (last-seen); no new device protocol |
| Resumable and skippable steps; works on a phone | Relatives will be interrupted; the companion is used from a phone | MEDIUM | Step state derived from the frame's actual state (paired? named? placed?), not a separate wizard table, so it can never disagree with the pages |
| English and French from the start | Companion is bilingual by project rule; recipients are French | LOW | All strings through `i18n.msg` |
| Clear error for a wrong, used or expired pairing code | Aura support threads show "where do I type the 4-digit code" is a top support item | LOW | Wording and field placement matter more than logic |
| Hand-over via the existing invitation (Auth0 account created by the admin, message to copy) | The recipient has no account; SEED-012 is delivered (Phase 68, plan 28) | LOW | The wizard's first screen is the recipient's first sign-in; verify the unverified-email message (Phase 61) leads into it |

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| "Prepare as a gift": the admin pre-pairs the frame, names it, sets the place and invites the recipient before shipping; the recipient only plugs in, sets Wi-Fi on the phone, and signs in | This is Aura's gift flow and the heart of "ready to give" | MEDIUM | Needs pending-device registration (exists: `register-pending`) plus assigning to a not-yet-existing account. Check what Phase 55 does when the frame is already claimed |
| A "what is my frame doing" checklist after setup (first image seen, first flight seen, battery shown) | Confidence that it works without the owner | LOW | Compose from existing state |
| A printable first-use card in both languages | Lowest-cost support tool for a few relatives | LOW | Part of the identity label deliverable |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Self-service sign-up or open pairing | "Anyone can set up" | Default-deny, invite-only access is a core security model | Admin invitation, then wizard |
| A product tour or mandatory multi-page tutorial | Standard SaaS onboarding | The audience is relatives opening a gift | Four short steps, skippable |
| Wizard that duplicates settings logic | Faster to build | Two sources of truth for place, name, mode | Wizard only links and sequences existing pages |
| Wi-Fi credential entry in the wizard | See above | Violates the constraint | Phone-to-frame page |

### 3. Admin setup and flashing tool (SEED-014, non-enclosure part)

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| One command (or one local screen) that chains build or pick firmware, flash, write the secret partition, register pending on the server | Today it is four manual steps across `build.sh`, `flash.sh`, `provision.sh`, `fleet_cli.py devices register-pending`; error-prone | MEDIUM | Orchestrate the existing scripts; do not rewrite them. Keep stdlib-only Python as elsewhere |
| Hardware-type choice (EE02 or EE04) and firmware version choice, with the matching `sdkconfig` and flash script | Two types already exist (`flash.sh`, `flash-second.sh`) | LOW | Per-type profile table, same source of truth as `server/hardware.py` where possible |
| Secret generated locally, never in clear text in the repository, shell history or logs | Existing property of `provision.sh`; must survive chaining | LOW | Pass by file descriptor or environment, not argv; the server stores only the SHA-256 |
| Keep the live-frame guard (port and MAC refusal, typed-MAC confirmation) | The live frame is a different board on the same cable; a wrong write locks it out | LOW | Move the logic into the tool, do not weaken it. Test the real argv, not stubs (PR #158 lesson) |
| First-contact check: wait for the frame to reach the server and show its pairing code | Proves the whole chain before the frame leaves the bench | MEDIUM | Poll the server for the pending device's first `/device/v1/setup`/display; time out with a diagnosis |
| Idempotent re-run for a re-provisioned frame | Every provision generates a new secret, so the stored hash must be replaced | MEDIUM | Existing `provision.sh` already prints that note; the tool should do the replace |
| Identity label export: device identifier, hardware type, pairing code or a way to read it, AP name and passphrase if setup mode is protected | Enclosure needs a place for a label (SEED-014); Aura-style code on the box | MEDIUM | A QR encoder is not in the stdlib-plus-Pillow stack; either print the human-readable code as text, or accept one small dependency. Confirm whether the pairing code is known before first contact or generated at first contact |

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Batch mode for several frames in a row | A small series for relatives | LOW | A loop around the single-frame flow with a "next board" prompt |
| Record battery pack identity at setup (pack model, rated capacity, install date) in `fleet.db` | Telemetry has no cell identity today; SEED-019 step 3 needs it to group discharge data | LOW | Free-form fields by device; also useful when the pack is swapped |
| Calibration at setup: show the ruler image, read the four visible-window edges, store the window with the frame | Owner idea of 2026-11-26; worked in Phase 69 | MEDIUM-HIGH | See anti-features: probably a per-hardware-type profile value, not a per-frame value, unless frame-to-frame variance is measured. A per-frame window means the server draws inside it, which touches the render path guarded by golden fixtures |
| Browser flashing (ESP Web Tools / Web Serial) | No Docker or toolchain on the machine; works for a non-technical helper | HIGH | Not needed for a single owner machine; adds a secret-handling web surface. Defer |
| Post-flash self-test (battery sense read, Wi-Fi join, one test redraw) | Catches a bad board before shipping | MEDIUM | Reuses first-contact; the redraw is 20 to 25 s |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| A customer-facing flashing tool | "Recipients could re-flash" | The first image is always cable-flashed and signed (`SIGNING.md`); later updates are OTA | Owner-only tool |
| A web UI for the tool on the production server | Convenience | Puts serial access and secret generation on an internet-reachable host | Local CLI on the owner machine |
| Writing the Wi-Fi password into a file for reuse across frames | Batch convenience | Persistent secret on disk | Environment variable or prompt per session, as today |
| Per-frame calibration entered by relatives | "Let them tune it" | Needs the ruler method and a visible window the recipient cannot judge | Admin-only at setup |

### 4. Remote diagnostic telemetry (SEED-017)

Baseline already reported per wake: battery mV, RSSI, firmware version, boot reason, last OTA result, wake stats (boot, Wi-Fi time, attempts; previous wake awake, request, download, draw, panel bus, TLS times, redraw flag, outcome token).

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Short crash record that survives restart: reset reason detail, program counter, task name, reset count, a few backtrace addresses; sent on the next wake | "Why did it stop?" is the owner's question; boot reason alone says only "panic" | MEDIUM | RTC or small NVS record. Do not send a core dump: it contains memory, which can hold Wi-Fi and enrolment secrets. Decoding addresses needs the matching ELF, so the firmware registry must keep the ELF (or symbol map) of every released image: a hidden dependency on the OTA registry (Phase 49) |
| Free heap and lowest-free-heap ever | A slow leak is invisible today; ESP Insights treats these as the standard metrics | LOW | Two integers per wake |
| Wi-Fi failure detail: reason code of the last failed join and channel | Router moved, wrong password and out-of-range look identical today | LOW | Reason code and channel are not location data |
| Ring of the last few failed wakes, reported after the next success | Today a frame that cannot reach the server records nothing until a later wake works | MEDIUM | Small fixed ring in RTC memory; bounded header |
| Panel fault codes (busy timeout, driver error) | The panel is the most failure-prone part | LOW | Counters and codes only |
| Bounded header size and a strict server contract, extended in lockstep | Existing server drops the whole wake-stats header on any rule violation; a CI test compares firmware and server limits | MEDIUM | Extend `wake_telemetry.h`, `server/wake_stats.py` and `test_wake_stats_firmware_agreement.py` together. The firmware change reaches existing frames only via OTA |
| Plain-language state for owners and co-managers; detail for the administrator | Seed: "probably only the plain-language state" for non-admins | MEDIUM | Translate codes into sentences such as "lost Wi-Fi 2 days ago, reason: wrong password" (Aura shows on-screen system messages in plain words) |
| A short "what this frame reports and who sees it" notice | Telemetry is collected from every frame at every poll with no notice in code or on any page; device identifiers and IP addresses are personal data, and guidance asks for notice during setup | LOW | One companion page plus a `COMPLIANCE.md` section; mention it in the wizard and on the label card. Not a legal opinion |
| Energy check of the added bytes and writes before shipping | Seed constraint | MEDIUM | Phase 47.1 method; a few extra header bytes are cheap, flash writes are what to measure |

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Rule-based "likely cause" line per frame in the admin health view | Turns numbers into an action: "Wi-Fi reason 15 repeated: wrong password after a router change" | MEDIUM | Pure server logic over stored rows; easy to test |
| Salted-hash or "AP changed" indicator instead of the BSSID | Distinguishes roaming from a moved router without exposing where the home is | MEDIUM | See anti-features: a raw BSSID is a geolocation key |
| "Not seen for N wakes" banner in the companion and a list in the admin console | Silent frames are the real failure mode | LOW | Fits existing health data; no push (push is out of scope) |
| On-request bounded log upload of the last wake | The seed's option 6 | HIGH | Needs a server-to-device request flag in the display response, a flash log ring (wear) and redaction. The failed-wake ring covers most cases; defer |
| Crash records decoded automatically server-side | Saves the owner a manual `addr2line` | MEDIUM | Depends on stored ELF per release |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Wi-Fi SSID, BSSID or location in telemetry | "Which network is it on?" | SSID and BSSID identify a home and BSSID is a standard Wi-Fi geolocation key (analysis; the seed's list item "access point identifier" should be narrowed to channel plus reason code). Violates the seed's own privacy constraint | Channel, reason code, RSSI, attempts |
| Full core dumps | Complete post-mortem | Contains memory; large; flash write wear | Compact crash record |
| Third-party telemetry SaaS (ESP Insights, Memfault) | Mature dashboards | Sends fleet identifiers to a third party; companion would need a processor agreement; adds a dependency for 5 frames | Existing `device_health` table and pages |
| Per-user telemetry opt-out toggle | Looks respectful | Service-operation minimum (battery, version, boot reason) is needed to run the frame; extras are counters only | Transparency notice instead of a switch; revisit if the fleet grows beyond relatives |
| Continuous or high-frequency sampling | Better charts | Battery and flash cost; table growth | One record per wake |

### 5. Firmware update policy (SEED-018)

Existing: manual per-frame release selection and scheduling on `update_page.py`; install at next wake, held back by quiet hours; device refuses below 3500 mV (`FP_OTA_MIN_BATTERY_MV`); rollback through pending-verify; `X-Ota-Result` reported; signed images; per-hardware-type registry (Phase 49). Owner decisions already fixed: automatic default, "ask me", administrator override for critical updates, all frames together.

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Per-frame update mode (automatic default, ask me), editable by the frame's owner | The owner's decision; Sonos precedent for automatic default with an off switch | MEDIUM | One column in the device config; the display response already carries the offer, so the server decides whether to include it |
| "Update available" card in ask-me mode with plain-language release notes in English and French | Without notes "ask me" is meaningless to a relative | MEDIUM | Registry needs per-release notes in both languages; the current page lists releases for the owner |
| Postpone, not refuse (recommended answer to open question 1) | A frame that never updates multiplies firmware versions to support and leaves security fixes unapplied. Sonos itself warns that opting out stops security patches | MEDIUM | "Remind me later" with a bounded deferral (suggested about 30 days) after which the frame behaves as automatic; an administrator override still applies. The numbers are a suggestion for the owner to confirm |
| Administrator override for critical releases, ignoring the frame's mode | Owner decision | LOW | A flag on the release row |
| Kill switch to withdraw an offer, per release and per hardware type | With no staged rollout this is the only brake on a bad release | LOW | A "paused" flag read when composing the offer; in-flight installs cannot be recalled, so it only stops new ones |
| Do not install on low battery; do not install on a release that fails its first check-in | Seed safety rules; device already enforces battery and pending-verify rollback | LOW (exists) | Confirm that the image is marked valid only after a successful server check-in, not merely after boot (read `ota_policy.c`); that detail decides whether a Wi-Fi-breaking release self-heals |
| Install result and "updated to X" or "failed, still on Y" visible on the frame's page | Seed rule; `X-Ota-Result` exists | LOW | Show to owner and, read-only, to co-managers; no e-mail (no mailer) |
| Respect quiet hours except for the administrator override | Seed rule; existing hold wording | LOW | Decide the override explicitly: a critical security fix may justify waking at the first allowed wake, not at the quiet window's start |

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Install only when the frame is showing a calm state (no active flight) | Avoids replacing a live flight with the "updating" screen and a slow redraw | MEDIUM | The server knows the frame's current state when composing the offer. Answers open question 2 without a night window, which would conflict with quiet hours that suspend wakes |
| Automatic pause when the first reports fail (circuit breaker) | A few frames, one shared release: the first two failures should stop the rest | MEDIUM | Counts `X-Ota-Result` failures per release; sets the same flag as the kill switch |
| Soak delay before automatic mode offers a new release (for example 24 hours after publishing), during which the owner installs on their own frame manually | Gets a canary without a formal test group | LOW | Conflicts with the owner's "no staged rollout, no test group" decision if read strictly; present as an option, not a default |
| Fleet view: version distribution, who is behind, who failed | Spotting a stuck frame before a security fix | LOW | Group `device_health.fw_version` by hardware type |
| Per-hardware-type release pairing (EE02 and EE04 release independently) | Already in the registry | LOW | Make sure the policy flags are per type |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Permanent opt-out ("never update") | Control; Sonos allows it | Fragments firmware versions across a fleet of homes the owner cannot visit; security fixes never land | Postpone with a ceiling |
| Staged rollout with test groups | Industry best practice | Owner decision against it; at 3 to 10 frames it adds machinery for little gain | Kill switch, circuit breaker, device-side rollback |
| Update notices by e-mail or push | "Tell them it happened" | App sends no mail; push is out of scope | Status on the frame page, in-companion banner |
| Night-window installs by waking the frame at night | Fewer visible redraws | Defeats quiet hours, costs battery | Calm-state install, or next allowed wake |
| Downgrades offered to users | Support convenience | Rollback exists for the administrator only today | Keep administrator-only |
| Forcing an update when battery is low | Urgency | Bricking and battery risk | Admin override still respects the battery floor |

### 6. Battery validation by fleet telemetry (SEED-019)

Honest scale note: autonomy target is about six months, so end-to-end discharge validation from delivered frames takes months. v1.3 can build the pipeline and the reference points; the top of the curve can be examined within weeks, the bottom only as packs run down.

#### Table Stakes

| Feature | Why Expected | Complexity | Notes |
|---|---|---|---|
| Retention policy for `device_health`: raw rows for N days, then daily downsample keeping min, median, max battery and wake count | The table has no pruning today; seed estimates about 20 MB per device per year at 12 wakes per hour | MEDIUM | At 3 to 10 frames the volume is small (at most about 1 GB per year); optimise for simple and correct, not for 1000 frames. Keep the columns the battery work needs |
| Defined history behaviour for retire, re-activate and `devices remove` | Re-activate wipes history and remove orphans the directory; both destroy or strand the data the method relies on | MEDIUM | Decide: export or archive before wipe; remove should delete personal-ish per-frame rows deliberately, with a confirmation, rather than orphan them |
| Fleet read-out: list of devices with hardware type, hardware-type filter, paged or streamed response beyond the 100,000-row cap, token scoped to the frames its holder may see | The export reads one device per call with one global token that reads every frame | MEDIUM | `companion/export_api.py`; scoped tokens matter more than paging at this size |
| Verify the attribution of Caddy-tailed rows (live frame) | Seed marks it UNVERIFIED: other frames' log lines might land in the live frame's database; the log also rolls at about 10 MiB and is lossy | MEDIUM | Resolve before any curve work, because contaminated rows invalidate the validation. Prefer writing the live frame through the same request-handler path as the others |
| Reference points per hardware type before refining any curve: a few multimeter or fuel-gauge readings and a recorded cell identity | Telemetry cannot tell whether the voltage reading is right; ADC offset differs per unit; one reference exists (4.12 V multimeter against 4098 mV on one EE04) | LOW (effort), MEDIUM (discipline) | Admin tool can record pack identity (see section 3); the multimeter step stays manual |
| Companion shows the percentage computed with the same profile as the frame | Seed scope | LOW-MEDIUM | Already partly there (`companion/battery.py`, `server/hardware.py`); add a test that both read the same per-type profile |
| Document what each frame reports and who reads it | Seed step 3 | LOW | Same page as the diagnostics notice |

#### Differentiators

| Feature | Value Proposition | Complexity | Notes |
|---|---|---|---|
| Discharge-curve view built from fleet data (voltage against time-since-full or wake count, per hardware type and pack) | Replaces bench runs with real use | MEDIUM | Needs consistent sampling conditions: record where in the wake the voltage is read (before radio, after settle); temperature is not reported |
| "Estimated days left" per frame | Useful to a relative and the owner | MEDIUM | Only after data exists; keep labelled provisional until validated |
| Low-battery outlier detection across the fleet | Spots a bad pack early | LOW | Compare each frame's drop rate with its hardware type's median |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---|---|---|---|
| Changing the displayed percentage curve in v1.3 | "Fix the curve now" | Seed: do not break golden hashes or the live frame's battery display until a corrected curve is agreed with the owner | Collect, propose, then change under owner sign-off |
| Machine-learned state of charge | Accuracy | Too little data, no ground truth | Voltage curve with reference points per type |
| Hardware fuel-gauge on existing frames | Accurate | Hardware change on delivered frames; budget | Consider only for a future board revision |
| Per-wake raw rows kept indefinitely | "More data" | Unbounded growth, privacy exposure | Downsample after the raw window |
| Presenting unmeasured numbers as validated (capacities, EE04 profile copied from EE02) | Complete-looking page | Misleads owners | Keep labelled provisional |

## Feature Dependencies

```
Update policy (server + companion; device already obeys offers)
    └──should-precede──> any new firmware release that must travel by policy

Firmware release bundle (one signed image per hardware type)
    ├── Diagnostic fields (header limits extended on both sides in lockstep)
    ├── Wi-Fi setup mode (SoftAP, new masks, runtime credential storage)
    └── (optional) per-device AP passphrase from the admin tool

Wi-Fi setup mode
    ├──requires──> decision on credential storage that survives OTA (nvs, not secret/partition table)
    ├──requires──> new firmware-drawn setup screen per panel size
    ├──requires──> energy measurement of AP mode (Phase 47.1 method) to fix window and duty cycle
    └──feeds────> wizard "set Wi-Fi" step and the identity label card

Admin setup tool
    ├──wraps──> build.sh, flash.sh / flash-second.sh, provision.sh, fleet_cli register-pending (existing)
    ├──produces──> identity label (device id, pairing code, optional AP passphrase)
    ├──records──> battery pack identity (feeds fleet battery validation)
    └──optional──> calibration window (touches render path; defer)

Getting-started wizard
    ├──requires──> pairing by code (Phase 55), companion pages (Phase 61), invitation (Phase 68 plan 28)
    └──requires (for the Wi-Fi step)──> Wi-Fi setup mode

Remote diagnostics
    ├──requires──> firmware release bundle (OTA reaches existing frames)
    ├──requires──> ELF per released image kept in the registry (crash decoding)
    └──requires──> "what this frame reports" notice (shared with battery validation step 3)

Battery validation
    ├──requires──> retention policy + lifecycle rules
    ├──requires──> fleet read-out with scoped tokens
    ├──requires──> verified row attribution (Caddy tailer question)
    └──requires──> reference points per hardware type before refining curves
```

### Dependency Notes

- **Update policy before the firmware bundle.** Seed 018 says the Wi-Fi setup and diagnostics are the first releases to travel this way; the policy, kill switch and result display therefore need to exist (server and companion only) before that release is published.
- **Wi-Fi setup is a firmware change.** It reaches existing frames only over the air, so a bug in it can strand a frame with no remote recovery if the new image breaks Wi-Fi. Pending-verify rollback only protects against failures before the image is confirmed; confirmation should wait for a successful server check-in.
- **Admin tool design changes once Wi-Fi setup exists.** With setup mode, a frame can ship unprovisioned for Wi-Fi and the tool no longer needs the recipient's SSID; keep the tool's optional "first network" for the owner's own bench and homes.
- **Identity label ties three features** (admin tool, Wi-Fi setup passphrase, wizard first-use card); design it once.
- **The enclosure of the 7.3 inch frame (Phase 69) is a parallel owner-driven track** and only supplies constraints: button reach (setup gesture), label area, antenna.
- **Photo mode (v1.4) extends the wizard**; keep the wizard step list data-driven so v1.4 adds steps without rewriting it.

## MVP Recommendation (v1.3)

Prioritize:

1. **Update policy** (automatic default, ask-me with postpone, admin override, kill switch, result display). Prerequisite for shipping anything else safely.
2. **Diagnostic fields** (crash record, heap, Wi-Fi reason and channel, failed-wake ring, panel codes) plus the transparency notice and plain-language health state.
3. **SoftAP Wi-Fi setup** with first-boot and gesture entry, timeout, a firmware-drawn instruction screen, runtime credentials stored so that OTA preserves them. Release it in the same signed firmware bundle as item 2.
4. **Admin setup tool** as a local CLI chaining the existing scripts, keeping the live-frame guard, first-contact check, identity label and battery-pack record.
5. **Getting-started wizard** over the existing pages, then the "prepare as a gift" pre-pairing path.
6. **Battery validation pipeline**: retention and lifecycle rules, fleet read-out with scoped tokens, attribution check, and reference points. Validation of the curve itself is an accruing outcome after v1.3, not a v1.3 gate.

Defer:

- **Calibration at setup as a per-frame value**: keep the fixed per-type visible-window profile (Phase 69); add a per-frame override only if measured frame-to-frame variance justifies it, because it touches the render path guarded by golden fixtures.
- **BLE provisioning, browser flashing, on-request log upload, multi-network storage** unless time remains (multi-network is the cheapest of these).
- **Soak delay before automatic offers**: raise with the owner; it may contradict "all frames together".

## Open Decisions for the Owner (surface at requirements)

1. Postpone ceiling in ask-me mode (suggested about 30 days) and whether it ends in automatic or in an administrator-forced update.
2. Whether a critical override may bypass quiet hours; recommendation: no, wait for the first allowed wake.
3. Whether to accept a short soak delay as compatible with "all frames at the same time".
4. Open or passphrase-protected setup AP; recommendation: passphrase from the label.
5. `devices remove`: delete or archive per-frame history; the data is battery and health rows, but the same "real deletion" principle as photos suggests delete after an optional export.
6. Whether the pairing code is known before first contact (label printing) or only after; check Phase 55 before designing the label.

## Sources

- Espressif, Unified Provisioning (BLE vs SoftAP trade-offs, per-device passphrase): https://docs.espressif.com/projects/esp-idf/en/v5.1/esp32/api-reference/provisioning/provisioning.html (HIGH)
- Espressif, ESP-IDF core dump guide (contents include memory when DRAM capture is enabled): https://docs.espressif.com/projects/esp-idf/en/latest/api-guides/core_dump.html (HIGH)
- Espressif, ESP Insights heap metrics and failed allocations: https://docs.espressif.com/projects/arduino-esp32/en/latest/api/insights.html (HIGH on metrics; no consent mechanism found)
- Espressif, rollback and anti-rollback (pending-verify flow): https://espressif.github.io/esp32-c3-book-en/chapter_11/11.2/11.2.2.html (MEDIUM; defaults differ between IDF versions, project already sets `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y`)
- TRMNL help centre, Wi-Fi troubleshooting and tricky networks: https://help.trmnl.com/en/articles/11663377-setting-up-trmnl-on-tricky-wi-fi-situations and https://help.trmnl.com/en/articles/10193157-device-wifi-troubleshooting (MEDIUM)
- HomePlate setup (AP, QR on e-ink, 15 minute wait): https://raw.githubusercontent.com/lanrat/homeplate/main/setup.md (MEDIUM)
- Aura Frames help centre (4-digit code, Bluetooth pairing, on-screen system messages): https://help.auraframes.com/hc/en-us/articles/24649928258583-On-Screen-System-Messages (MEDIUM)
- Skylight activation: https://skylight.zendesk.com/hc/en-us/articles/360023140491-How-do-I-activate-my-Frame (MEDIUM)
- ESPHome, Improv via Serial and BLE; Home Assistant on ESP Web Tools: https://esphome.io/components/improv_serial/ , https://esphome.io/components/improv_ble/ , https://home-assistant.io/blog/2021/06/16/power-up-your-esp-projects (MEDIUM)
- Sonos, update your speakers (automatic by default, opt-out, windows, postponement): https://support.sonos.com/en-us/article/update-your-sonos-speakers (MEDIUM)
- IETF RFC 9019, IoT firmware update architecture: https://datatracker.ietf.org/doc/html/rfc9019 ; IoTSF update guide: https://www.iotsecurityfoundation.org/wp-content/uploads/2020/08/IoTSF-Updates-QG_FINAL.pdf ; NTIA patching framework: https://www.ntia.doc.gov/files/ntia/publications/iot-patching-capabilities-sept12.pdf (MEDIUM)
- Pen Test Partners on OTA and user involvement: https://www.pentestpartners.com/security-blog/brick-or-bot-solving-ota-update-issues/ (LOW-MEDIUM, opinion)
- UK ICO consumer IoT guidance and Nominet privacy guidelines (identifiers as personal data, transparency without a screen): https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/online-tracking/guidance-for-consumer-internet-of-things-products-and-services/what-information-do-iot-products-use , https://www.nominet.uk/privacy/ (LOW-MEDIUM; not a legal reading)
- Project files read: `.planning/PROJECT.md`, `.planning/notes/milestone-plan-v1-3-v1-4.md`, SEED-013 (items 4 and 6), SEED-014, SEED-017, SEED-018, SEED-019; code seams checked: `firmware/partitions.csv`, `firmware/sdkconfig.defaults`, `firmware/provision.sh`, `firmware/main/ota_policy.h`, `firmware/main/state_machine.c`, `companion/pages/`, `stub-server/` (HIGH)

Analysis marked "recommendation", "suggested" or "analysis" above is this researcher's judgement, not a sourced fact. The AP-mode current draw, the on-device QR availability, and the setup-mode firmware size are unmeasured and must be checked in phase research.
