# Phase 74: Frame Preparation from the Admin Console - Context

**Gathered:** 2026-12-02
**Status:** Ready for research (feasibility of Web Serial flashing still to be proven by the research step)

<domain>
## Phase Boundary

An administrator turns a blank frame into a registered, labelled frame from the admin console in one guided flow: pick a hardware type and a published firmware release, flash over USB, provision, register, confirm first contact. TOOL-01 to TOOL-08.

Not in this phase: per-frame calibration (CAL-01), a customer flashing tool, the 13.3-inch enclosure (SEED-022), any firmware change (the live frame's image is untouched), Wi-Fi setup without a cable (Phase 76), the on-screen identity at reception (Phases 76 and 77).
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
- **D-07:** The live-frame guards of `firmware/provision.sh` and `firmware/flash-second.sh` move into the flow and are never weakened: refuse the live frame's MAC, refuse a MAC already registered unless the administrator explicitly chooses replacement, and make the administrator type back the MAC shown from the chip before anything is written. The refusal is enforced on the server too, not only in the page.
- **D-08:** Several frames in a row: each confirmed by its MAC, nothing carried over from one frame to the next (fresh secret each time).

### Wi-Fi before Phase 76
- **D-09:** By default no Wi-Fi is written (the frame is ready for Phase 76 setup). An optional Wi-Fi field in the page is kept in browser memory only, written to the frame, and never sent to the server, for the owner's own bench frames. Credential validation mirrors `provision.sh` and the firmware's creds rules.
- **D-10:** No frame is given to anyone without Phase 76, so the first network of a delivered frame comes from the setup mode.

### Label
- **D-11:** The label is a simple printable page of the console: stable id, hardware type, QR to the pairing page, small-label print layout. No secret, no pairing code. No file download, no printer integration. The identity shown on the frame's own screen at reception belongs to Phases 76 and 77. — **Reversibility:** reversible.

### Battery pack identity
- **D-12:** Recorded automatically per frame from its hardware type (13.3-inch: 10,000 mAh pack; 7.3-inch: 3,000 mAh pack) with the preparation date. Nothing typed by hand by default; an optional note/lot field for a pack that differs from the standard one.

### First contact
- **D-13:** The console shows whether the frame has reached the server for the first time (waiting, seen, not yet), reading the existing first-seen state; the page updates by polling.

### After the research (2026-12-02)
- **D-14:** Browser support is decided by feature detection of Web Serial, not a browser list (Firefox 151 desktop now ships it). The page says plainly when the API is missing.
- **D-15:** The stable id on the label is a random UUID generated at preparation, stored in the `meta` table of `fleet.db` next to the frame (no schema step, so the previous release still opens the file) and printed on the label. Promoting it to the primary key is a later schema step after the Phase 47.1 gate. — **Reversibility:** costly — it is printed on labels.
- **D-16:** Registration happens after the verified flash, not pending-then-rollback.
- **D-17:** Defaults chosen by Claude, owner may amend: erase the main `nvs` partition for a new or replaced frame; a browser-side check of the signing-key modulus before writing; a wrong-board guard (chip family and flash size must match the chosen type, plus the typed-back MAC); the device base URL comes from an explicit console setting, not `SKYPANE_PUBLIC_HOST`; a CI test that the second board's bootloader and partition table equal the live board's.
- **D-18:** A frame prepared without Wi-Fi cannot reach the server before Phase 76 (it stops at `step=config`); TOOL-04 is observable only on bench frames given Wi-Fi in the optional field. Accepted.
- **D-19:** No deploy by this session; the owner decides when, and which PRs may precede the Phase 47.1 gate.

### Claude's Discretion
Page layout and step wording within the design system (`sketch-findings-skypane`), the NVS image builder's implementation, how the browser-to-server contract is shaped, the plan split into small PRs.
</decisions>

<canonical_refs>
## Canonical References

- `.planning/workstreams/v1-3/ROADMAP.md` — Phase 74, Owner decisions, Phase 47.1 coordination
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — TOOL-01 to TOOL-08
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
</code_context>

<specifics>
## Specific Ideas

- The owner asked whether Safari or Firefox could flash: no, Web Serial is Chromium-only.
- The owner asked whether the identity could show on the frame's screen at reception: yes, later (Phases 76 and 77); not in this phase.
</specifics>

<deferred>
## Deferred Ideas

- Local helper program for non-Chromium browsers.
- Label file export and direct label-printer support.
- On-screen identity at reception (Phases 76 and 77).
</deferred>

---

*Phase: 74-Frame Preparation from the Admin Console*
*Context gathered: 2026-12-02*
