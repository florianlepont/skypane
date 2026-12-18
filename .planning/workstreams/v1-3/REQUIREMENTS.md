# Requirements: SkyPane

**Defined:** 2026-11-29
**Milestone:** v1.3 Ready to give
**Core Value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.

Runs in a workstream (`v1-3`) beside v1.1 (Phase 47.1 open) and v1.2 (Phase 67.1 to come). Phase numbering continues from Phase 71. Research: `.planning/workstreams/v1-3/research/SUMMARY.md`. Owner decisions of 2026-11-29: automatic updates for every frame including the live one; pause + breaker + admin-promoted "recommended" pointer as the safety net; two firmware releases, observability first; frame preparation (flashing, provisioning, registration) is done from the admin console.

## v1.3 Requirements

### Update policy (SEED-018)

- [x] **UPD-01**: An owner can set a frame's update mode to automatic (the default, for every frame including the live one) or ask me.
- [x] **UPD-02**: In ask-me mode the owner sees an "update available" card on the frame's Frame settings page (`/devices/<id>/frame-settings`) and can install the release, or cancel an accepted update before the frame installs it; the release notes are shown in English behind a "What's new" disclosure, and the interface around them is in English and French. A critical update installs without approval at the next wake, outside quiet hours and with enough battery.
- [x] **UPD-03**: An administrator can pause a release per hardware type at any time, including after frames have acknowledged it; a paused release is no longer offered.
- [x] **UPD-04**: An administrator can mark a release critical; it overrides a frame's mode but never the low-battery rule or quiet hours.
- [x] **UPD-05**: A release pauses itself after too many early failures or rollbacks across frames, and one frame's failures no longer fail the whole hardware type.
- [x] **UPD-06**: An administrator sets a recommended release per hardware type, and automatic frames follow only that release.
- [x] **UPD-07**: The installed version and the result of the last installation are visible on the frame's page; a failed installation leaves the previous firmware in place and is shown to the owner.
- [x] **UPD-08**: With several frames of one hardware type, the first completed installation no longer cancels the offer for the others.

### Remote diagnostics (SEED-017)

- [x] **DIAG-01**: The server accepts a separate, bounded `X-Diag` header; an invalid header is dropped without affecting `X-Wake-Stats`.
- [x] **DIAG-02**: A frame reports its crash cause, free-heap high-water marks, Wi-Fi disconnect reason and channel, a ring of recent failed wakes, and panel fault codes — never an SSID, BSSID, password or location.
- [x] **DIAG-03**: An administrator sees a per-frame diagnostics card; owners and co-managers see a plain-language state.
- [x] **DIAG-04**: A page "what your frame reports and who sees it" (English and French) and a `COMPLIANCE.md` section exist before any frame leaves the owner's home.
- [x] **DIAG-05**: The energy cost of the new telemetry is measured before and after on the owner's frames and stays within an agreed bound.

### Wi-Fi setup without a cable (SEED-013 item 6)

- [x] **WIFI-01**: A frame with no usable network shows instructions, a QR code and a temporary passphrase on its panel and opens a temporary access point; the user enters the home network from a phone; the Wi-Fi password is never sent to the server.
- [x] **WIFI-02**: A new network replaces a working one only after one successful check-in; the last known-good network is kept.
- [x] **WIFI-03**: Entering setup mode is rate-limited (unprovisioned or Wi-Fi association failures only, with a total budget of windows), so a router outage cannot drain the battery.
- [x] **WIFI-04**: A moved frame can be put into setup mode deliberately; the gesture is chosen and bench-tested in the phase.
- [x] **WIFI-05**: The setup screen is replaced after use, on both panel sizes.
- [x] **WIFI-06**: Setup works from an iPhone and two Android phones, recorded as a test matrix.
- [x] **WIFI-07**: Existing frames keep working on their provisioned network, and the application never writes the `secret` partition.
- [x] **WIFI-08**: A "Change Wi-Fi" button, on the frame's settings page in the companion and on the frame's page in the admin console, asks the frame to open its setup mode at its next check-in; the network and password are still entered on the frame's own page, never on the site.

### Getting-started wizard (SEED-013 item 4)

- [x] **WIZ-01**: A new owner follows resumable steps (email of the invited account, switch on, Wi-Fi, place, look, first image), derived from the frame's state.
- [x] **WIZ-02**: A prepared frame ships with a welcome QR code and no owner; the first invited person to sign in from it becomes the owner.
- [x] **WIZ-03**: The wizard is in English and French and follows the user's role.

### Frame preparation from the console (SEED-014)

- [x] **TOOL-01**: An administrator prepares a new frame from the admin console: picks the hardware type and a firmware release, and one guided flow flashes the frame over USB, provisions it and registers it.
- [x] **TOOL-02**: The enrolment secret is generated and written to the frame without ever being stored in clear on the server, in the repository or in logs; the server keeps only its hash.
- [x] **TOOL-03**: The flow refuses the live frame and a MAC that is already registered unless replacement is explicit, and is transactional: a failed flash leaves no half-registered device.
- [x] **TOOL-04**: The console shows whether the frame has reached the server for the first time.
- [x] **TOOL-05**: The console produces an identity label (stable id, hardware type, QR to the pairing page) that never carries a secret or a pairing code.
- [x] **TOOL-06**: An administrator can prepare several frames in a row, confirming each by its MAC address.
- [x] **TOOL-07**: The battery pack identity is recorded per frame during preparation.
- [x] **TOOL-08**: Tests exercise the real commands and the real browser-to-server contract, not stubs.
- [x] **TOOL-09**: While a frame is being prepared, the page shows one progress bar over the bytes written and the name of the stage in progress (connect, erase, write per region, verify, register, restart); a failure stops the bar and names the failing stage and region.
- [x] **TOOL-10**: After a frame is registered, a fourth step reads a self-test the freshly written frame prints over USB (Wi-Fi networks seen, battery voltage plausible, display answering), shows each result, blocks on a failed check until it is run again or confirmed, and says plainly when the release does not report a self-test.
  - *Amendment (owner, 2026-12-11): the display result is ok or failed on both boards; the 13.3-inch board behaves exactly like the 7.3-inch one, so no third display outcome exists (the third outcome added on 2026-12-10 is withdrawn). Amendment (owner, 2026-12-10): the battery word is "voltage plausible" unless the bench proves otherwise.*
- [x] **TOOL-11**: The self-test result is traced as one `frame.selftest` audit line per test (ok, failed or failed-and-confirmed per check) with no network name, count, signal, voltage, secret or pairing code, and the self-test never runs on a normal wake.
  - *Amendment (owner, 2026-12-11): the audit line carries ok, failed or failed-and-confirmed for all three checks, the display included; no third display word exists.* *Planned, for the owner's confirmation at plan 13 task 1: a run with no complete result writes no line.*

### Battery validation (SEED-019)

- [x] **BAT-01**: `device_health` has a retention policy (hourly roll-up kept, raw rows kept for a set window), history is archived before a frame is removed or re-activated, and the live frame's history is included.
- [x] **BAT-02**: An administrator can list frames with their hardware type and read battery history through a filtered, paged or streamed export beyond the 100,000-row cap.
- [x] **BAT-03**: The clean cut-off date of the live frame's battery history (before the PR #691 contamination fix) is recorded.
- [ ] **BAT-04**: Reference points (multimeter or fuel gauge) and cell identity are recorded per hardware type, with a per-unit correction applied server-side.
- [ ] **BAT-05**: The percentage in the companion matches the frame's profile for each type; no curve change without the owner's sign-off; unmeasured values stay marked provisional.
- [ ] **BAT-06**: The live frame's new pack is discharged fully by the owner and the result is analysed.

### Flat Console (owner request of 2026-12-06)

- [x] **CON-01**: From 960px up, the Console has its own tokens and type scale (title 19px, body 14px, captions 13px, controls 30px, radius at most 6px, no shadow or blur), scoped so the personal pages and the phone layout serve the same CSS as before.
- [x] **CON-02**: The Console navigation is a 196px sidebar with 34px items, no space switch, a "My frames" link above Account and Sign out at the bottom, with one landmark named Primary navigation.
- [x] **CON-03**: The Fleet frame page and the Console lists and tables use flat rows and key-value sections (zebra rows and room between sections) instead of tiles and cards; the Fleet list keeps its 360px column from 1200px.
- [x] **CON-04**: Every Console control keeps a 44px hit area on touch and coarse-pointer devices, contrast stays at 4.5:1 in light and dark, and the skill references (including one dedicated Console reference), drift manifest and the Console components page match the new Console.
- [x] **CON-05**: Below 960px the administrator Console pages use the desktop Console's flat design system (one white page colour, flat rows with the zebra tint, text tabs, 6px controls, the desktop status and pill colours) with the current floating navigation pill and 44px hit areas kept, and the personal pages and the desktop Console render exactly as before.

### Per-frame screen calibration (owner request of 2026-12-10)

- [x] **CAL-01**: Each frame has its own visible window behind its mat: calibrated during preparation, adjustable from the Console, used by every screen; a frame without one keeps its hardware type's window.

### One kind of frame (owner decision of 2026-12-09)

- [x] **UNI-01**: The live frame's state moves from the state root into `devices/<id>/` through an explicit, idempotent, atomic, backed-up deploy step with a documented rollback, and the service stays consistent while code and data are on different versions.
- [x] **UNI-02**: Reassigning any frame keeps its settings, history and gallery and removes its co-managers; the Console Reassign dialog has a single variant.
- [x] **UNI-03**: The former live frame is polled, rendered, retired, removed and reassigned like every other frame, and no live-frame special case remains in code, strings, tests or documents.

### Server-level metrics (owner decision of 2026-12-10)

- [x] **MET-01**: The poll writes server-level counters (route-directory requests, identification outcomes, source comparison, unresolved prefixes) into one database at the state root, once per frame cycle, without losing updates between overlapping cycles; a fault of that store never fails a poll cycle; its size is bounded.
- [x] **MET-02**: The Console System view's server blocks (sources agreement, identification, route directories, unresolved prefixes) read only that store and show the same values for any selected frame, for a frame that never checked in and for a frame whose own database is unreadable.
- [x] **MET-03**: The store is part of the nightly backup, the restore steps and the architecture and deploy documents, and the existing frame data is handled by the owner's chosen rule (back-fill or start from zero).
- [x] **MET-04**: The Flight data "off" state tells the owner the poll has not run yet, in English and French.

### Faster frame check-ins (owner request of 2026-12-15)

- [x] **CHK-01**: A visit to a frame's page or an action on it arms a 15 s check-in cadence for 10 minutes, started at the frame's next check-in and re-armed by each new visit or action; quiet hours, battery critical and battery low win; automatic page refreshes never arm it.
- [x] **CHK-02**: The getting-started wizard's fast check-ins use the same 15 s for 10 minutes, restarted at each completed step.
- [x] **CHK-03**: A frame with its display off checks in every 15 minutes; the personal app explains display off, quiet hours (wake it with a key on its back) and battery low or empty in short info panels, in English and French.
- [x] **CHK-04**: Pages refresh every 10 s while a frame's reactive window is armed or open, then every 30 s (the interval PR 1103 set).
- [x] **CHK-05**: The firmware caps its failure backoff at 1 hour (fw-v1.2.9), and the cadence rules and their battery cost are documented.

### Beta telemetry and tester feedback (owner request of 2026-12-16)

- [x] **TEL-01**: The administrator reads each frame's health over a chosen period (check-ins expected and received, battery level and daily drop, crashes, failed wakes, Wi-Fi failures, update results, redraws) and a fleet view ranked by what needs attention.
- [x] **TEL-02**: Every telemetry field the frames send is read in a view or export, or left out by a recorded choice.
- [x] **TEL-03**: The owner exports the telemetry summary and the feedback (CSV or JSON) from the Console, without SSH.
- [x] **FBK-01**: A tester sends feedback from the personal app in a few taps (free text only: no rating and no photo, owner decision of 2026-12-17), in English and French, with the frame's state attached automatically.
- [x] **FBK-02**: The administrator sees feedback per frame and as a list in the Console and marks it read or done.
- [x] **FBK-03**: Feedback and the new views are described on `/frame-data` and in `COMPLIANCE.md` (what, how long, who sees it), and the owner's legal reading of telemetry and feedback about other households is recorded before the first beta frame leaves home.

### Global audit before delivery (owner request of 2026-12-16)

- [x] **AUD-01**: One audit register covers UX, UI, security, code quality and tidiness, architecture and docs, and firmware; each finding is fixed or kept with the owner's decision, and no critical or high finding stays open.
- [x] **AUD-02**: UX and UI are audited on the deployed site along the tester's real journey, phone and desktop, English and French, light and dark.
- [x] **AUD-03**: Security re-checks the Phase 66 areas against everything added since (Wi-Fi setup, wizard, frame preparation, calibration, reactive cadence, feedback, exports).
- [x] **AUD-04**: The code part ends with the CI gates green and tightened where possible, dead code removed, and a closing note on what goes to v1.4 or v1.5.

### Account and data deletion (owner request of 2026-12-16)

- [x] **DEL-01**: A signed-in person deletes their own account from the Account page in one confirmation, is signed out and sees a done page; the last active administrator cannot.
- [x] **DEL-02**: The administrator deletes any other account from the Console, owners of frames included, with a confirmation listing what is erased.
- [x] **DEL-03**: A deletion erases the user row, names, sessions, memberships, places and the Auth0 identity, retires each owned frame with its directory and history archives wiped, and redacts the address in the audit log while keeping one deletion row.
- [x] **DEL-04**: `/frame-data` and `COMPLIANCE.md` explain how to delete, what is erased and the 14-day backup delay, in English and French.
- [x] **ACC-01**: A signed-in person changes their password from the Account page after confirming the current one at Auth0, and lands back on Account with a confirmation.
- [x] **ACC-02**: A signed-in person changes their e-mail address from the Account page after confirming their password at Auth0; the new address is their sign-in and their SkyPane address at once, and Auth0 sends a confirmation link to it.
- [x] **DEL-05**: A deletion is all or nothing: an interruption at any step leaves the database and the files unchanged.

## v2 Requirements

Deferred; tracked but not in the current roadmap.

- **BLE-01**: Bluetooth Wi-Fi provisioning.
- **LOG-01**: On-request upload of a bounded frame log.
- **TOK-01**: Export tokens scoped to frames or hardware types.
- **SOAK-01**: A delay before automatic offers beyond the recommended-pointer step.
- **NET-01**: Memory of several Wi-Fi networks beyond last-known-good.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Credentials typed into the companion or the server | The Wi-Fi password stays between phone and frame |
| A permanently available setup access point | Security and battery |
| Permanent refusal of updates | Fragments the fleet's firmware versions |
| Staged rollout with test groups | Owner decision: all frames together; the safety net is pause, breaker and the recommended pointer |
| Update e-mail or push notifications | In-app notices only |
| SSID, BSSID or location in telemetry | Privacy; a BSSID geolocates a home |
| Full core dumps | They can hold secrets; the partition table cannot change over the air |
| Third-party telemetry services | Owner keeps the data on his own VPS |
| Changing the displayed battery curve without sign-off | Owner decision |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| UPD-01 | Phase 73 | Complete |
| UPD-02 | Phase 73 | Complete |
| UPD-03 | Phase 73 | Complete |
| UPD-04 | Phase 73 | Complete |
| UPD-05 | Phase 73 | Complete |
| UPD-06 | Phase 73 | Complete |
| UPD-07 | Phase 73 | Complete |
| UPD-08 | Phase 73 | Complete |
| DIAG-01 | Phase 72 | Complete |
| DIAG-02 | Phase 75 | Complete |
| DIAG-03 | Phase 72 | Complete |
| DIAG-04 | Phase 72 | Complete |
| DIAG-05 | Phase 75 | Closed by owner decision (not measured) |
| WIFI-01 | Phase 76 | Complete |
| WIFI-02 | Phase 76 | Complete |
| WIFI-03 | Phase 76 | Complete |
| WIFI-04 | Phase 76 | Complete |
| WIFI-05 | Phase 76 | Complete |
| WIFI-06 | Phase 76 | Complete |
| WIFI-07 | Phase 76 | Complete |
| WIFI-08 | Phase 76 | Complete |
| WIZ-01 | Phase 77 | Complete |
| WIZ-02 | Phase 77 | Complete |
| WIZ-03 | Phase 77 | Complete |
| TOOL-01 | Phase 74 | Complete |
| TOOL-02 | Phase 74 | Complete |
| TOOL-03 | Phase 74 | Complete |
| TOOL-04 | Phase 74 | Complete |
| TOOL-05 | Phase 74 | Complete |
| TOOL-06 | Phase 74 | Complete |
| TOOL-07 | Phase 74 | Complete |
| TOOL-08 | Phase 74 | Complete |
| TOOL-09 | Phase 74.1 | Complete |
| TOOL-10 | Phase 74.1 | Complete |
| TOOL-11 | Phase 74.1 | Complete |
| BAT-01 | Phase 71 | Complete |
| BAT-02 | Phase 71 | Complete |
| BAT-03 | Phase 71 | Complete |
| BAT-04 | Phase 78 (moved to v1.5) | Deferred |
| BAT-05 | Phase 78 (moved to v1.5) | Deferred |
| BAT-06 | Phase 78 (moved to v1.5) | Deferred |
| CON-01 | Phase 79 | Complete |
| CON-02 | Phase 79 | Complete |
| CON-03 | Phase 79 | Complete |
| CON-04 | Phase 79 | Complete |
| CON-05 | Phase 82 | Complete |
| CAL-01 | Phase 74.2 | Complete |
| UNI-01 | Phase 80 | Complete |
| UNI-02 | Phase 80 | Complete |
| UNI-03 | Phase 80 | Complete |
| MET-01 | Phase 81 | Complete |
| MET-02 | Phase 81 | Complete |
| MET-03 | Phase 81 | Complete |
| MET-04 | Phase 81 | Complete |
| CHK-01 | Phase 83 | Complete |
| CHK-02 | Phase 83 | Complete |
| CHK-03 | Phase 83 | Complete |
| CHK-04 | Phase 83 | Complete |
| CHK-05 | Phase 83 | Complete (reaches frames with fw-v1.2.9) |
| TEL-01 | Phase 84 | Complete |
| TEL-02 | Phase 84 | Complete |
| TEL-03 | Phase 84 | Complete |
| FBK-01 | Phase 84 | Complete |
| FBK-02 | Phase 84 | Complete |
| FBK-03 | Phase 84 | Complete |
| AUD-01 | Phase 85 | Complete |
| AUD-02 | Phase 85 | Complete |
| AUD-03 | Phase 85 | Complete |
| AUD-04 | Phase 85 | Complete |
| DEL-01 | Phase 86 | Complete |
| DEL-02 | Phase 86 | Complete |
| DEL-03 | Phase 86 | Complete |
| DEL-04 | Phase 86 | Complete |
| DEL-05 | Phase 86 | Complete |
| ACC-01 | Phase 86 | Complete |
| ACC-02 | Phase 86 | Complete |

**Coverage:**
- v1.3 requirements: 74 total (BAT-04 to BAT-06 moved to v1.5 on 2026-12-16; TEL, FBK and AUD added the same day)
- Mapped to phases: 72
- Unmapped: 0

---
*Requirements defined: 2026-11-29*
*Last updated: 2026-12-18 after closing Phase 85*
