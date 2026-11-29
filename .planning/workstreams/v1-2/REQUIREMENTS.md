# Requirements: SkyPane

**Defined:** 2026-10-28
**Milestone:** v1.2 Fleet platform
**Core Value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.

Runs in parallel with v1.1 Phase 47 (open, untouched). Phase numbering continues from 48.

## v1.2 Requirements

### Fleet Data Model

- [x] **DATA-01**: The owner can have users, devices, hardware types and locations recorded in one fleet database, with exactly one owner per device.
- [x] **DATA-02**: The current frame is migrated into the fleet database keeping its MAC, secret and token, so it keeps polling without a reflash or re-enrolment and its next poll returns the same image hash and wake interval.
- [x] **DATA-03**: Each user has a role, admin or user, stored in the local database and never derived from Auth0 alone.
- [x] **DATA-04**: The owner can define hardware types as profiles (resolution, palette, image format, battery profile, firmware target), including simulated types so phases 1–7 are testable without a purchase.
- [x] **DATA-05**: The fleet database is included in the backup with a tested restore, and a written freeze list of what Phase 47 measures (wake cadence, battery telemetry, poll state fields) is enforced by a test.

### Firmware and OTA

- [x] **OTA-01**: The owner can publish and schedule firmware releases per hardware type, and a frame is only ever offered a release of its own server-assigned type.
- [x] **OTA-02**: An uploaded binary whose app descriptor or chip target does not match the declared hardware type is rejected, and downgrades are refused by a monotonic build number.
- [ ] **OTA-03**: The owner can decide whether OTA images are signed, record the decision (including any one-time cable flash it needs) before the second hardware is provisioned, and the chosen integrity mechanism is verified on the device side.
- [x] **OTA-04**: All firmware changes needed on the current frame (image-header reader, any hardware header, recovery after repeated 401) ship in one release, only once Phase 47 allows it and the OTA signing bench procedure of `firmware/SIGNING.md` has passed on a non-live unit.

### Image Format

- [x] **IMG-01**: Images use a common versioned format whose header carries width, height and palette, specified with golden fixtures.
- [x] **IMG-02**: The server serves the new format only to frames that announce support; existing frames keep receiving their current raw image, byte for byte.
- [x] **IMG-03**: The firmware reader validates magic, version, length and panel dimensions before touching the display buffer, and still accepts the legacy format.

### Per-Device Runtime

- [x] **FLT-01**: Each device has its own config, image, poll state, history and health, and the BYOS server serves each frame its own image from its own directory.
- [x] **FLT-02**: The owner or a user can set a device's quiet hours and timezone without affecting others. (The manual poll trigger was removed in Phase 52; the poll process is the only budget consumer.)
- [x] **FLT-03**: Total ADS-B requests stay at or below 1 per second across all providers and processes, using a persisted global limiter, with devices sharing a zone served by one request.
- [x] **FLT-04**: A simulated 100-device fleet test proves the request budget with a fake clock, and a failure for one device or zone never blocks the others.

### Detection Modes

- [x] **DET-01**: A device can be set to an airport and runway chosen from a committed France catalogue built from OurAirports (rows without both thresholds dropped), with real runway designators.
- [x] **DET-02**: Recorded Orly traffic replayed through the new runway logic gives the same decisions as the current hand-tuned runway-3 geofence, and at least one parallel-runway airport is tested.
- [x] **DET-03**: A device can be set to show aircraft around a position within a bounded radius inside France, and coordinates sent to third parties are rounded.

### Accounts and Administration

- [x] **AUTH-01**: A user can sign in with Auth0 (authorization code + PKCE, no new dependency), with state, nonce, iss, aud and exp checked, sign-up closed in the app, and the Auth0 `sub` linked once to an admin-created local user and matched on `sub` afterwards.
- [x] **AUTH-02**: The shared password keeps working temporarily as a named legacy-admin fallback behind a flag, with a throttle and a dated removal task; sessions no longer depend on the password.
- [ ] **AUTH-03**: Every route is default-deny with a minimum role, a user only sees and changes their own devices (404 for others), and a route × role × owner matrix test proves it.
- [x] **AUTH-04**: An admin can pair a new frame to a user with a short, single-use, expiring on-panel code, claimed atomically and audited.
- [x] **AUTH-05**: An admin can use a console to see the whole fleet (owner, hardware, last seen, battery, firmware), manage users, reassign or retire devices and manage releases, while ordinary users get a reduced view of their own frames with fewer options.
- [x] **AUTH-06**: Frames keep authenticating with MAC and secret, independently of Auth0, and Auth0 is replaced by a local fake server in tests.
- [x] **AUTH-08**: A frame keeps one primary owner and can have co-managers who change its settings like the owner but cannot retire, reassign or remove it. The owner and an admin can add or remove co-managers among already-invited users, and each change is audited.

### Per-Hardware Rendering and Credits

- [x] **HWR-01**: The renderer, battery thresholds and health views are driven by the device's hardware profile, with provenance recorded for each battery number and a golden-image baseline of the legacy render.
- [ ] **HWR-02**: A credits page, generated from one data file, cites adsb.fi (with link), adsb.lol, adsbdb and OurAirports, and the project has recorded contact with adsb.fi / adsb.lol about multi-zone use (owner decision 2026-10-31: the message is drafted and its sending is deferred until the fleet has more than 10 registered users).

### Second Hardware

- [x] **HW2-01**: The owner can choose a second hardware type from a documented shortlist after a time-boxed ESP-IDF panel-driver spike, within the hardware budget.
- [x] **HW2-02**: The chosen board is validated on an evaluation unit: cable flash, a real OTA, the OTA signing bench procedure of `firmware/SIGNING.md` (the device-side half of OTA-03), a native layout, a measured battery sample and a rebuilt battery model.

### Second Hardware in Production

- [x] **HW2-03**: The second board is built in production by CI and published by the release pipeline as a signed image with a per-type manifest, the production deploy imports it, and it is offered, installed and reported over the air on a second-type frame in production, with the result recorded in its own registry and the live frame's release path unchanged.
- [x] **HW2-04**: The second type is available in production through its own switch, lifted only on the owner's written confirmation, and every companion view that shows a picture or a battery number follows the frame's hardware profile. The owner can pair, administer and manage a second-type frame in the companion as they manage the live frame, validated on a real frame in production as an administrator and as an invited user.
- [x] **HW2-05**: The second panel's firmware assumptions (wake-stage budget, refresh spacing, battery sense and pins) are settled with measured values, and the documents describe both boards, with provisioning guarded against the live frame. (Reserve, 2026-11-29: closed by owner decision, partly measured: refresh time, busy waits after init and power-off, LED, keys and the full-wake timings were measured or observed; the battery sense has one multimeter level only, the ADC enable pin rests on indirect evidence, the battery levels near 3.9 V and 3.7 V, the discharge profile, the currents and `FP_MIN_REFRESH_SPACING_S` are not measured and are carried to SEED-019; see `64-VERIFICATION.md`.)

### Companion UX

- [x] **UX-01**: The owner can walk through the companion's main tasks as an administrator and as an invited user, on a phone and a desktop and in English and French; the observed friction is recorded and ranked, and navigation and page structure are reworked for the confirmed findings against an updated design contract.
- [x] **UX-02**: An administrator can read the fleet state, invite a user, pair a frame, retire, reassign or re-activate a frame, add a co-manager and read the audit log without help, and the reworked console flows are validated by the owner on the deployed companion.
- [x] **UX-03**: An invited user sees only what concerns their own frames, understands the state of each frame at a glance and can change its settings without meeting administrator concepts, validated by the owner on a phone.
- [x] **UX-04**: Sign-in and invitation read clearly: a user whose Auth0 email is not verified gets a message that says so, the first arrival of an invited user is guided, and sign-in errors say what to do next.

### Plane Screen Redesign

- [x] **PSR-01**: The classic layout and every golden hash of `legacy_render_baseline.json` stay unchanged; the new layouts are reached only through an explicit layout id.
- [x] **PSR-02**: Anton is vendored under `server/assets/fonts/` with its OFL text and a `VENDOR.md` entry, and flight-screen lettering is stretched per line to the frame width.
- [x] **PSR-03**: The destination is split into 2-3 lines in portrait by a deterministic automatic rule (one line in landscape and for names of 3 letters or fewer), with no correction table; the airline name replaces an unknown destination.
- [x] **PSR-04**: Five field / lettering pairings replace the 18 themes for the new layouts; stored theme ids, per-airline rules, the arrival colour and calendar themes resolve to a pairing without rewriting stored values.
- [x] **PSR-05**: Four layouts (A, B, C, A with the diagonal band) render in portrait 1200x1600 and landscape 800x480, without the previous-flight card.
- [x] **PSR-06**: The layout is a per-frame setting stored in the device configuration and chosen in the companion's Personalisation tab (English and French), with a preview.
- [x] **PSR-07**: Seven status screens (watching, quiet hours, display off, battery empty, no connection, updating, retired) use the calm layout in portrait and landscape, and the firmware masks for no connection and updating are regenerated without a firmware code change or an OTA.
- [x] **PSR-08**: New golden fixtures for the new layouts live in a separate manifest, and every rendered output uses only the six legal palette indices.
- [ ] **PSR-09**: The owner checks the new screens on a real panel (non-live unit only) and the result is recorded.

### Test and CI Speed

- [x] **CIS-01**: The CI test checks finish in 10 minutes or less (median of five consecutive pull-request runs), down from about 27 minutes.
- [x] **CIS-02**: Independent test groups (static checks, non-browser tests, browser tests in shards) run as parallel jobs, and one aggregate job keeps the current required check name.
- [x] **CIS-03**: Coverage from all jobs is combined and the existing `fail_under` floor applies unchanged to the combined result.
- [x] **CIS-04**: No test is skipped, disabled, deselected or quarantined; the executed count stays at or above 12,821; a missing browser fails CI; the network guard and the behaviour-over-source suite guards stay in force.
- [x] **CIS-05**: Before and after timings are recorded, and the slowest tests are made cheaper without dropping cases.

### Detection Robustness (Runway 3 and Multi-Airport)

- [x] **TRK-01**: On Paris-Orly runway 3, the aircraft shown as departing or arriving match an independent source over a recorded period, and every mismatch is fixed or recorded with its cause, with the owner's agreement before any detection change.
- [x] **TRK-02**: On the other Paris-Orly runways (06/24 and 02/20) and on at least two other French airports (one with parallel runways, one with a single runway), tested on simulated fleet devices and not on the live frame, the aircraft shown as departing or arriving match an independent source during live sessions, and every mismatch is fixed or recorded with its cause, with the owner's agreement before any detection change.
- [ ] **BAT-01** (moved to SEED-019, milestone v1.3, on 2026-11-15; no longer in v1.2): The battery tests prove what they claim, and the voltage-to-percentage curve and low-battery threshold of each of the two batteries are checked against a measured discharge, or marked provisional with the gap listed.

### Console and Companion Visual Improvements

- [x] **CON-01**: The visual improvements the owner lists for the console and the companion are made within the design system, in English and French and at phone width, with mockups approved first and no behaviour change beyond the list.

### Design System Consistency

- [x] **DSY-01**: After Phase 68, the design system is checked against the deployed site (console and companion, English and French, phone and desktop, light and dark) and the result is written down.
- [x] **DSY-02**: Every deviation between the design system and the site is listed with a decision and settled: the site is fixed, or the design system is corrected, with no behaviour change and the render baseline regenerated with the repo's tool.
- [x] **DSY-03**: Improvements and animations of the design system are proposed to the owner with sketches, reasons, costs and accessibility and performance effects, and only the proposals the owner approves are built. Unapproved proposals (P01, P05, P13, P15) are carried as v1.3 / v1.4 candidates in ROADMAP.md (Phase 68.1); the owner refused P15 on 2026-11-25 after seeing the realistic mockup, so no proposal stays open.

### Rear Enclosure

- [x] **ENC-01**: The second-hardware frame has a printed rear enclosure (tray, lid with wall hooks, loose stand plate, centring shim) that fits an IKEA RÖDALM 13 x 18 cm frame, hangs on a wall and stands on furniture, keeps USB-C, switch and buttons reachable, does not degrade the Wi-Fi signal, and is documented and validated by the owner.

### Private Repository and CI

- [ ] **PRV-01** (moved to milestone v1.4, SEED-023, on 2026-11-27; no longer in v1.2): The repository is private (owner's decision of 2026-11-24) and the production deploy and the firmware signing stay under the owner's explicit control on the owner's GitHub plan, proven before the visibility changes.
- [x] **PRV-02**: The CI fits the private-repository limits, with measured minutes before and after, no test skipped to save minutes, and the browser tests still run on every code change.
- [ ] **PRV-03** (moved to milestone v1.4, SEED-023, on 2026-11-27; no longer in v1.2): What was public is inventoried and anything sensitive is rotated, removed or recorded with the owner's decision, and everything the owner and the sessions rely on keeps working after the switch.

### Security and Quality

- [x] **SEC-AUD-01**: The whole platform is audited for security (sign-in, roles, device protocol, firmware update, companion inputs, server and deploy, dependencies, secrets, backups, logs); every finding is fixed and tested, or accepted by the owner in writing.
- [x] **QUAL-01**: The repository, code, tests and documents are cleaned and made consistent, with a measured before and after record, an architecture document, no behaviour change, and no weakened CI gate.

### Debt

- [x] **DEBT-01**: The comment-history guard debt is cleared (or its baseline only shrinks), and no v1.2 phase adds violations.

## Future Requirements

- **FLT-05**: Presence-adaptive poll cadence and per-user device caps.
- **AUTH-07**: "View as user" read-only mode for the admin.
- **PAIR-01**: QR code on the pairing screen (needs a QR encoder, i.e. a new dependency).
- **PWR-01**: Solar or wall power after field evidence.
- **MSG-01**: The companion sends a short message to the frame.

## Out of Scope

| Feature | Reason |
|---|---|
| RER view and physical button views | Dropped from the project on 2026-10-28 |
| Open sign-up, device sharing, fine-grained RBAC, billing | Small invited fleet only |
| Local JWT signature verification | OIDC Core allows skipping it for a direct token-endpoint response; avoids a crypto dependency |
| Remote command channel, websockets | Frames sleep and never accept connections; changes apply at next wake |
| Per-user firmware or artwork upload | Security and scope |
| Overseas territories | France mainland only unless the owner extends it |

## Traceability

Coverage: 47/47 v1.2 requirements mapped, each to exactly one phase.

| Requirement | Phase | Status |
|---|---|---|
| DATA-01 | Phase 48 | Complete |
| DATA-02 | Phase 48 | Complete |
| DATA-03 | Phase 48 | Complete |
| DATA-04 | Phase 48 | Complete |
| DATA-05 | Phase 48 | Complete |
| OTA-01 | Phase 49 | Complete |
| OTA-02 | Phase 49 | Complete |
| OTA-03 | Phase 49 (decision), Phase 58 (device-side check) | Pending (decision recorded 2026-10-29; device-side bench check carried to Phase 58 by the owner, 2026-10-31) |
| IMG-01 | Phase 50 | Complete |
| IMG-02 | Phase 50 | Complete |
| IMG-03 | Phase 50 | Complete |
| FLT-01 | Phase 51 | Complete |
| FLT-02 | Phase 51 | Complete |
| FLT-03 | Phase 52 | Complete |
| FLT-04 | Phase 52 | Complete |
| DET-01 | Phase 53 | Complete (deployed 2026-10-31) |
| DET-02 | Phase 53 | Complete (deployed 2026-10-31) |
| DET-03 | Phase 53 | Complete (deployed 2026-10-31) |
| AUTH-01 | Phase 54 | Complete |
| AUTH-02 | Phase 54 | Complete |
| AUTH-03 | Phase 54 (gate and matrix), Phase 55 (real per-device rows) | Pending (gate and matrix delivered and verified in production; the real per-device route rows are carried to Phase 55 by the owner, 2026-10-31) |
| AUTH-06 | Phase 54 | Complete |
| AUTH-08 | Phase 60 | Complete (merged and deployed 2026-11-02, #276, #277, #279 and #282; production checks reported done by the owner, 2026-11-02) |
| AUTH-04 | Phase 55 | Complete (verified in code and in production by the owner, 2026-11-01; the real-panel pairing test waits for the second hardware, Phase 58) |
| AUTH-05 | Phase 55 | Complete (verified in code and in production by the owner, 2026-11-01; the real-panel pairing test waits for the second hardware, Phase 58) |
| HWR-01 | Phase 56 | Complete |
| HWR-02 | Phase 56 | Complete (contact deferred by the owner until more than 10 users) |
| OTA-04 | Phase 57 | Complete |
| HW2-01 | Phase 58 | Complete |
| HW2-02 | Phase 58 | Complete, with one exception accepted by the owner on 2026-11-15: the battery sample and rebuilt model were not obtained, the model stays provisional (see 58-04-SUMMARY.md) |
| HW2-03 | Phase 64 | Complete |
| HW2-04 | Phase 64 | Complete |
| HW2-05 | Phase 64 | Complete (closed by owner decision, partly measured; see the reserve above) |
| TRK-01 | Phase 65 | Complete |
| TRK-02 | Phase 65 | Complete (Orly 06/24 not in use, left untested by the owner's decision of 2026-11-18) |
| BAT-01 | SEED-019 (v1.3) | Moved out of Phase 65 on 2026-11-15 |
| CON-01 | Phase 68 | Complete (validated by the owner on the deployed companion, English and French, on 2026-11-24) |
| DSY-01 | Phase 68.1 | Complete (owner validated 2026-11-26) |
| DSY-02 | Phase 68.1 | Complete (owner validated 2026-11-26) |
| DSY-03 | Phase 68.1 | Complete (owner validated 2026-11-26) |
| PRV-01 | SEED-023 (v1.4) | Moved out of v1.2 on 2026-11-27 |
| PRV-02 | Phase 70 | Complete |
| PRV-03 | SEED-023 (v1.4) | Moved out of v1.2 on 2026-11-27 |
| SEC-AUD-01 | Phase 66 | Complete |
| QUAL-01 | Phase 67 | Complete (2026-11-29) |
| ENC-01 | Phase 69 | Complete |
| UX-01 | Phase 61 | Complete |
| UX-02 | Phase 61 | Complete |
| UX-03 | Phase 61 | Complete |
| UX-04 | Phase 61 | Complete |
| DEBT-01 | Phase 59 | Complete |
| PSR-01 | Phase 62 | Complete |
| PSR-02 | Phase 62 | Complete |
| PSR-03 | Phase 62 | Complete |
| PSR-04 | Phase 62 | Complete |
| PSR-05 | Phase 62 | Complete |
| PSR-06 | Phase 62 | Complete |
| PSR-07 | Phase 62 | Complete |
| PSR-08 | Phase 62 | Complete |
| PSR-09 | Phase 62 | Pending |
| CIS-01 | Phase 63 | Complete (merged #320, #322) |
| CIS-02 | Phase 63 | Complete (merged #320, #322) |
| CIS-03 | Phase 63 | Complete (merged #320, #322) |
| CIS-04 | Phase 63 | Complete (merged #320, #322) |
| CIS-05 | Phase 63 | Complete (merged #320, #322; the large browser files left unchanged by the owner's decision) |
