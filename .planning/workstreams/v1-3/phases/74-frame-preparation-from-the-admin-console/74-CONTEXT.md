# Phase 74: Frame Preparation from the Admin Console - Context

**Gathered:** 2026-12-02
**Revised:** 2026-12-02 after the owner validated mockups (decisions D-20 to D-25 below override earlier text)
**Status:** Plans revised in place; plans 74-01 and 74-02 were already executed and are unaffected

<domain>
## Phase Boundary

An administrator turns a blank frame into a registered, labelled frame from the admin console in one guided three-step flow (type and release; plug in and choose the port; check and prepare): flash over USB, provision, register, show the first-contact state. A separate "Reset a frame" flow (factory reset of an already prepared frame) is part of the phase. TOOL-01 to TOOL-08.

Not in this phase: per-frame calibration (CAL-01), a customer flashing tool, the 13.3-inch enclosure (SEED-022), any firmware change (the live frame's image is untouched), any network setup at all (Phase 76 puts a frame on a network from a phone), the on-screen identity at reception (Phases 76 and 77).

**Precedence rule:** where `74-RESEARCH.md` or an older decision below contradicts D-20 to D-25 (a Wi-Fi field, a typed-back address for a new frame, the device address shown and confirmed on every run, replacement offered inside the preparation page), the newer decision wins. The research file is kept as it was written.
</domain>

<decisions>
## Implementation Decisions

### Flashing path
- **D-01:** Flash from the browser with Web Serial. Chromium-family desktop browsers only (Chrome, Edge, Brave, Arc, Opera); Safari and Firefox have no Web Serial and get a clear "use a Chromium browser" message. The owner has Chromium on the preparation machine. No local helper program in this phase. — **Reversibility:** costly — the flow, its tests and its docs are built around it.
- **D-02:** The flow needs JavaScript; the rest of the companion keeps working with scripts blocked. The flasher library is vendored and served by the companion itself (no CDN, no third-party request).
- **D-03:** The research must still prove D-01 is feasible and safe (Web Serial permission and chip detection, esptool-js write/verify, the CSP, the server's lack of USB, Docker and signing key). If it is not feasible, stop and ask the owner for the fallback that keeps the flow in the console.

### Bytes flashed
- **D-04:** Only published, signed releases: the bootloader, partition table, ota_data_initial and signed app image of a release already imported into the registry for that hardware type. The server serves them; the browser checks each SHA-256 before writing and reads back after. No local build, no signing key, no file upload of local images, no bench-image path in the console. — **Reversibility:** costly — the release import must keep the extra three files.

### Secret handling
- **D-05:** The enrolment secret is generated in the browser, built into the secret NVS partition image in the browser, written to the frame, and never leaves the browser. Only its SHA-256 goes to the server (register-pending). Nothing secret in logs, the repository, URLs or stored page state. A search of server logs, browser-to-server traffic and the repository after a preparation finds no secret.
- **D-06:** The registration is transactional: the server record is created only after a verified flash and provision (or created pending and removed on failure, as the research decides); a failed flash leaves no registered or half-registered device.

### Live-frame guards and replacement
- **D-07:** The live-frame guards of `firmware/provision.sh` and `firmware/flash-second.sh` move into the flow and are never weakened: refuse the live frame's MAC, refuse a MAC already registered unless the administrator explicitly chooses replacement, and make the administrator type back the MAC shown from the chip before anything is written. The refusal is enforced on the server too, not only in the page. — **Superseded in part by D-22 and D-23:** the typed-back MAC is no longer asked for a new frame (it is kept for Reset a frame), and replacement exists only in Reset a frame. The live-frame refusal and the already-registered refusal stay server-side and fail closed, and are never weakened.
- **D-08:** Several frames in a row: each confirmed by its MAC, nothing carried over from one frame to the next (fresh secret each time). — **Superseded in part by D-22 and D-24:** each frame's address is read from its own chip and shown, with one deliberate click per frame instead of a typed confirmation; a fresh secret each time and nothing carried over stay.

### Wi-Fi before Phase 76
- **D-09:** ~~By default no Wi-Fi is written... An optional Wi-Fi field in the page is kept in browser memory only...~~ **Superseded by D-20** (no network of any kind is typed, validated, remembered or written by this phase).
- **D-10:** No frame is given to anyone without Phase 76, so the first network of a delivered frame comes from the setup mode.

### Label
- **D-11:** The label is a simple printable page of the console: stable id, hardware type, QR to the pairing page, small-label print layout. No secret, no pairing code. No file download, no printer integration. The identity shown on the frame's own screen at reception belongs to Phases 76 and 77. — **Reversibility:** reversible. (Unchanged by the mockup review, D-25.)

### Battery pack identity
- **D-12:** Recorded automatically per frame from its hardware type (13.3-inch: 10,000 mAh pack; 7.3-inch: 3,000 mAh pack) with the preparation date. Nothing typed by hand by default; an optional note/lot field for a pack that differs from the standard one.

### First contact
- **D-13:** The console shows whether the frame has reached the server for the first time (waiting, seen, not yet), reading the existing first-seen state; the page updates by polling. — **Superseded in part by D-20:** a frame prepared by this phase cannot reach the server before Phase 76, so the panel reads "Not yet" with a hint that the owner sets the network from a phone; the status route and its reading stay (they are proven against the real device server), and the instruction to power the frame and press Reset is dropped.

### After the research (2026-12-02)
- **D-14:** Browser support is decided by feature detection of Web Serial, not a browser list (Firefox 151 desktop now ships it). The page says plainly when the API is missing.
- **D-15:** The stable id on the label is a random UUID generated at preparation, stored in the `meta` table of `fleet.db` next to the frame (no schema step, so the previous release still opens the file) and printed on the label. Promoting it to the primary key is a later schema step after the Phase 47.1 gate. — **Reversibility:** costly — it is printed on labels.
- **D-16:** Registration happens after the verified flash, not pending-then-rollback.
- **D-17:** Defaults chosen by Claude, owner may amend: erase the main `nvs` partition for a new or replaced frame; a browser-side check of the signing-key modulus before writing; a wrong-board guard (chip family and flash size must match the chosen type, plus the typed-back MAC); the device base URL comes from an explicit console setting, not `SKYPANE_PUBLIC_HOST`; a CI test that the second board's bootloader and partition table equal the live board's. — **Superseded in part by D-21 and D-22:** the wrong-board guard is chip family and flash size only (no typed-back MAC for a new frame), and the device base URL is neither shown nor confirmed per run. The other defaults stand.
- **D-18:** A frame prepared without Wi-Fi cannot reach the server before Phase 76 (it stops at `step=config`); ~~TOOL-04 is observable only on bench frames given Wi-Fi in the optional field~~. Accepted. — **Narrowed by D-20:** there is no bench network field, so first contact cannot be observed on hardware in this phase; TOOL-04 is proven by driving the real device server over a prepared frame in tests, and the hardware hand-over is proven in Phase 77.
- **D-19:** No deploy by this session; the owner decides when, and which PRs may precede the Phase 47.1 gate.

### After the mockup review (2026-12-02, owner validated)
- **D-20:** **No Wi-Fi step at all.** No network name, password, static-address or "remember the network" field exists; the flow writes, validates, remembers and sends nothing about a network. The secret NVS image holds exactly `enrol_secret` and `api_base`; the `wifi_ssid`, `wifi_pass` and static-IP keys are never written. The validators judged by `firmware/provision.sh --dry-run` shrink to the API base; the leak scanner keeps secret scanning only. A prepared frame reaches the server only after Phase 76 phone setup; D-10 and D-18 stay (first contact is shown as "Not yet" with a hint that the owner sets the network from a phone). Supersedes D-09.
- **D-21:** **Preparation is three steps:** (1) hardware type and release, (2) plug in and choose the USB port (the chip is read, the board guard runs, nothing is written), (3) check and prepare (the address read from the chip, the server's verdict, one button). The device address every frame will call comes from server configuration (`SKYPANE_DEVICE_BASE_URL`); it is not shown and not confirmed per run, and appears only as an error, with the flow disabled, when the configuration is missing or invalid.
- **D-22:** **A new frame is not retyped.** Its address is read from the chip and displayed, with one button "Prepare this frame". The live-frame refusal and the already-registered refusal stay server-side, are decided before any write and fail closed; the live-frame guards of `firmware/provision.sh` and `firmware/flash-second.sh` are never weakened. The absence of the typed-back address for a new frame is a stated, owner-accepted difference from the scripts and from the wording of TOOL-06.
- **D-23:** **"Reset a frame" is its own flow.** In Prepare a frame, an already registered (or pending) frame is only an alert: nothing is written, and the alert carries a link "Reset this frame…"; replace-on-prepare is removed. Reset a frame has its own entry in Fleet, its own routes and page; it reads the chip's address (the type, release and expected address are pre-filled from the link, never sent to the server) and REQUIRES typing the address back before any write; a warning says the frame gets a new secret and loses its settings, including its network, so its owner must set it up and pair it again. It reuses the flasher and the prepare operation with an explicit replace mode, writes a distinct audit action (`frame.reset`), refuses the live frame in every case, refuses a retired frame, and leaves no half-registered record on failure. — **Reversibility:** reversible.
- **D-24:** **Several frames in a row:** one at a time on one cable. After each frame the page returns to step 2 keeping only the hardware type and release; every frame gets a new secret and nothing else is carried over.
- **D-25:** **The label is unchanged:** 62 mm by 29 mm, the random UUID, the QR to the pairing page, no secret and no pairing code (D-11, D-15).

### Claude's Discretion
Page layout and step wording within the design system (`sketch-findings-skypane`), the NVS image builder's implementation, how the browser-to-server contract is shaped, the plan split into small PRs. Interpretations made while revising the plans, owner may amend: (a) the "pre-filled from the link" of D-23 is carried in the URL fragment (type, release and expected address), so none of it reaches the server, a log or a request, and the fragment is removed from the address bar after it is read; the typed confirmation field itself always starts empty; (b) a reset keeps the frame's existing label id and pack record (the printed label stays valid) and updates the release and the reset date; (c) a reset keeps the frame's account link, name and location and revokes the frame's token, so the frame must be set up again from a phone and re-enrols with its new secret.
</decisions>

<canonical_refs>
## Canonical References

- `.planning/workstreams/v1-3/ROADMAP.md` — Phase 74, Owner decisions, Phase 47.1 coordination
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — TOOL-01 to TOOL-08 (the text of TOOL-03 and TOOL-06 is met in the form validated on the mockups, see D-22 and D-23)
- `.planning/workstreams/v1-3/research/SUMMARY.md`, `FEATURES.md`, `ARCHITECTURE.md`, `PITFALLS.md` — milestone research (it deferred browser flashing; Phase 74 reopens it)
- `.planning/seeds/SEED-014-enclosure-for-the-back-of-the-frame.md` — admin tool part
- `firmware/provision.sh`, `firmware/flash.sh`, `firmware/flash-second.sh` — the guards and exact provisioning behaviour to reproduce
- `firmware/partitions.csv`, `firmware/main/enrol_secret.c`, `firmware/main/creds.c` — secret partition layout and credential rules
- `firmware/SIGNING.md` — published release contents and trust model
- `hardware/BRINGUP-LOG.md` — where the EE04 hardware session is recorded
- `ARCHITECTURE.md` — device server, registry, companion, pairing
- `.claude/skills/sketch-findings-skypane/` — companion design system
</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `stub-server/fleet_cli.py` (`devices register-pending`, `replace-secret`, `remove`) and `server/firmware/registry.py` / `server/firmware/cli.py` (published release import).
- Companion admin console, route table `companion/routes.py`, i18n in `companion/i18n_fr/`, pairing in `companion/console/pairing.py`.

### Established Patterns
- Behaviour-over-source tests; Playwright browser tests run in CI only; route x role x owner matrix; pairing code hashed server-side with an 1800 s lifetime.

### Integration Points
- A new admin-only companion page and routes writing `fleet.db` like the existing fleet operations; the registry must expose the four release files per type.
- Plan structure after the mockup review: 74-01 and 74-02 (done) lay the flasher and the frame-set storage; 74-03 is the tracer (one new frame on a fake chip); 74-04 to 74-16 complete it; 74-17 adds Reset a frame after the Prepare flow is complete (waves in the plan index of 74-01).
</code_context>

<specifics>
## Specific Ideas

- The owner asked whether Safari or Firefox could flash: no, Web Serial is Chromium-only.
- The owner asked whether the identity could show on the frame's screen at reception: yes, later (Phases 76 and 77); not in this phase.
- The owner validated mockups of the three-step Prepare flow and the separate Reset flow (2026-12-02); the seven validated decisions are D-20 to D-25 above.
</specifics>

<deferred>
## Deferred Ideas

- Local helper program for non-Chromium browsers.
- Label file export and direct label-printer support.
- On-screen identity at reception (Phases 76 and 77).

## Dropped by the owner (not deferred; must not reappear in plans)

- An optional network field, a "remember the network" browser memory and any network validator (D-20).
- Showing and confirming the device address on every run (D-21).
- A typed-back address for a new frame (D-22).
- Replacement offered inside the Prepare page (D-23).
</deferred>

---

*Phase: 74-Frame Preparation from the Admin Console*
*Context gathered: 2026-12-02, revised after the mockup review the same day*
