# Roadmap: SkyPane

## Milestones

- [x] **v1.0 — MVP** — shipped and archived on 2026-09-30 (see the root `.planning/milestones/`).
- [ ] **v1.1 — Battery and Companion!** — Phases 44–47, tracked in the root `.planning/ROADMAP.md`. Phase 47 (field validation of the live frame) is still open and is not touched by this roadmap.
- [ ] **v1.2 — Fleet platform** — Phases 48–59 (this workstream, `v1-2`). Turn the one-frame system into a small invite-only fleet: several users, several devices, several hardware types, any location in France.

## Overview

V1.2 adds a fleet database, per-hardware OTA and image formats, a per-device runtime with a shared ADS-B request budget, two detection modes, Auth0 sign-in with local roles, pairing and an admin console, profile-driven rendering, and a second hardware type. There is no new runtime dependency and no new daemon. Phases 48–57 are built and tested with simulated hardware types; only Phase 58 needs a purchase, and only after its driver spike.

Everything is expand-only and behaviour-preserving for the live frame: it keeps its MAC, secret, token and file paths, and keeps receiving its current raw image and wake interval.

## Phase 47 coordination (v1.1, open)

Phase 47 measures the live frame on the live VPS. This milestone must not modify, block, or disturb it.

- **May proceed now** (no production effect): all design, code, tests and CI work in Phases 48–56, and the Phase 58 shortlist and driver spike.
- **Must wait until Phase 47 closes (or the owner explicitly releases it):**
  - Any production deploy that touches the live frame's state, registry, poll loop, BYOS responses or companion: Phases 48, 49, 51, 52, 54, 55, 56 each ship to production only after this gate. The Phase 48 freeze-list test (DATA-05) is the guard that a deploy cannot change what Phase 47 measures.
  - The combined firmware OTA to the legacy frame (Phase 57, OTA-04). No firmware change reaches the live frame before this gate, nor before the `firmware/SIGNING.md` bench procedure has passed on a non-live unit (owner decision, 2026-10-31).
  - The legacy-frame battery numbers feeding the hardware profile (Phase 56, HWR-01) are final only after Phase 47.
- Every deploy before then, if the owner allows it, must run the previous release correctly on post-migration state (forward-only, expand-only).

## Phases

**Phase Numbering:**

- Integer phases are planned milestone work, continuing from v1.1 (Phase 47).
- Decimal phases are urgent insertions created only when needed.

- [x] **Phase 48: Fleet Data Model, Roles and Live-Frame Migration** - One fleet database with users, roles, devices and hardware profiles; the live frame migrated without any visible change. (completed 2026-10-29)
- [x] **Phase 49: Per-Hardware OTA Registry** - Firmware releases are published, scheduled and offered per hardware type, with integrity checks. (closed 2026-10-31 by the owner; criteria 1, 2, 4 verified 2026-10-30; the device-side half of criterion 3 is carried to Phase 58, which has the bench unit)
- [x] **Phase 50: Common Image Format** - A versioned image container served only to frames that announce support, with a legacy-safe firmware reader specified. (completed 2026-10-30)
- [x] **Phase 51: Per-Device Config, Image and State** - Every device has its own config, image, history and health, and the BYOS serves each frame its own image.
- [x] **Phase 52: Fleet Poll Cycle, Zones and Request Budget** - One upstream ADS-B request per zone under a persisted global 1 req/s budget.
- [x] **Phase 53: Detection Modes (Airport/Runway and Position/Radius)** - Devices can follow any French runway or any position within a bounded radius. (criteria 1-3 verified in code 2026-10-31; deployed by CI on merge to main 2026-10-31 20:20 UTC; live Orly frame checked by the owner and unchanged; policy numbers validated 2026-11-01; real-panel render of runway mode seen and position mode tested by the owner 2026-11-01; closed 2026-11-01)
- [x] **Phase 54: Auth0 Sign-In, Local Roles and Default-Deny Access** - Invite-only sign-in with local roles and a proven route and ownership matrix. (closed 2026-10-31 by the owner after production tests; the real per-device rows of the matrix, AUTH-03, are carried to Phase 55)
- [x] **Phase 55: Frame Pairing, Admin Console and Reduced User View** - Admins pair frames to users and manage the fleet; users see only their own frames with fewer options.
- [x] **Phase 56: Per-Hardware Rendering, Battery Profiles, Health and Credits** - Rendering and health follow the hardware profile; credits page published. (closed 2026-10-31; 11/11 plans, criteria 1-3 verified, merged in #257. Owner follow-ups, not gaps: send the adsb.fi / adsb.lol contact draft once the fleet exceeds 10 users, non-blocking landscape preview follow-up)
- [x] **Phase 57: Combined Legacy-Frame Firmware Release** - One OTA release gives the live frame the new image reader and 401 recovery. Gated on Phase 47 and on the OTA signing bench check passing on a non-live unit. (code merged in #391, CI green; EE04 bench B1-B9 done 2026-11-14/15 with limits; release `fw-v1.1.0` published and installed on the live frame 2026-11-15, owner reports everything ok; see 57-VERIFICATION.md)
- [x] **Phase 58: Second Hardware (Shortlist, Spike, Purchase, Validate)** - A second hardware type chosen after a driver spike and validated on a real unit. (closed 2026-11-15 by the owner with the battery model left provisional: no valid discharge sample; carried to Phase 64 and SEED-019, v1.3)
- [x] **Phase 59: Comment-History Debt** - The comment-history guard debt is cleared or only shrinks. (completed 2026-11-29: 643 history IDs the guard could not see were reworded in #682 to #689, then the guard was tightened for code and Markdown in #690; see 59-VERIFICATION.md)
- [x] **Phase 60: Device Co-Management** - A frame keeps one primary owner and gains co-managers whom the owner or an admin can add. (9 plans, merged (#276, #277, #279, #282) and deployed by CI 2026-11-02; production checks reported done by the owner, see 60-HANDOFF.md)
- [x] **Phase 61: Companion UX and UI Overhaul (Admin and Users)** - Navigation, page structure, the admin console, the user view and the sign-in and invitation flows are reworked from observed friction and validated by the owner on a phone and a desktop, in English and French. (added 2026-11-02 at the owner's request; Phase 59 stays last)
- [x] **Phase 62: Plane Screen Redesign (giant-lettering design)** - The flight screens and the generic status screens use the giant-lettering design in portrait and landscape, from the validated design brief. (added 2026-11-08 at the owner's request; Phase 59 stays last; 13 of 13 plans done; the owner confirmed the real-panel check and kept layout B as the default, 2026-11-10)
- [x] **Phase 63: Fast CI** - The CI test job drops from about 27 minutes to 10 minutes or less by running independent test groups in parallel jobs and trimming the slowest tests, with no test skipped, disabled or weakened.
- [x] **Phase 64: Second Hardware in Production** - The second hardware type is built, released, deployed, updated over the air and managed in production the way the first type is, so a second kind of frame is a supported product and not only a bench unit. (complete 2026-11-29: criterion 7 closed by owner decision; battery refinement from fleet telemetry carried to SEED-019 (v1.3); added 2026-11-14 at the owner's request, after the Phase 58 bench showed that nothing builds, publishes or deploys a release for it; Phase 59 stays last)
- [x] **Phase 65: Detection Robustness (Runway 3 and Multi-Airport Validation)** - The detection tracks the right aircraft on Paris-Orly runway 3, on the other Orly runways and on other French airports: what a device shows matches an independent source. (added 2026-11-15 at the owner's request; battery work moved out to SEED-019 for v1.3 on 2026-11-15; scope widened to several runways and airports on 2026-11-15; completed 2026-11-18, Orly 06/24 left untested by the owner's decision; Phase 59 stays last)
- [x] **Phase 68: Console and Companion Visual Improvements** - The visual improvements the owner lists for the console and the companion are made, within the design system, before the security audit and the code cleanup so that those two work on the final code. (added 2026-11-16 at the owner's request, moved up from v1.4 SEED-020; runs before Phase 66; completed 2026-11-24, validated by the owner on the deployed site)
- [x] **Phase 68.1: Design System Consistency, Deviations and Improvements (INSERTED)** - After Phase 68, the design system is checked against the real site, every deviation is listed and fixed, and improvements and animations of the design system are proposed to the owner. (added 2026-11-21 at the owner's request; depends on Phase 68; runs before Phases 66, 67 and 59)
- [x] **Phase 70: Private Repository and CI (Free Plan, Self-Hosted or Reduced CI)** - The whole repository becomes private without losing the owner-controlled production deploy and firmware signing, and the CI fits the private-repository limits. (added 2026-11-24 at the owner's decision: everything private; runs before Phase 66) Completed 2026-11-27 for criteria 1 to 4: the pipeline is ready and measured; criteria 5 and 6 (the switch itself and the checks after it) are carried by Phase 70.1.
- [x] **Phase 70.1: Private Repository Switch and Post-Switch Verification** - Moved to milestone v1.4 on 2026-11-27 at the owner's request (SEED-023): it is no longer part of v1.2 and does not block the close of v1.2. The repository stays public, with CI on hosted runners, until the close of v1.4.
- [x] **Phase 66: Security Audit** - The whole platform (server, companion, device protocol, firmware update path, deploy and secrets) is audited, and every finding is fixed or recorded with the owner's decision. (added 2026-11-15 at the owner's request; completed 2026-11-27, audit approved by the owner; no high or critical finding, three medium findings fixed and in use)
- [x] **Phase 67: Project and Code Optimisation for a Clean, Industrial Result** - The repository, the code, the tests and the documents are cleaned and made consistent so the project can be maintained and handed over like an industrial product. (added 2026-11-15 at the owner's request; Phase 59 stays last)
- [x] **Phase 67.1: Second audit: project tree, code, architecture, bugs** - Closed 2026-12-01: the 95 register rows are merged or checked, deployed to production; after record in 67.1-AFTER.md
- [x] **Phase 69: Rear Enclosure for the 7.3 Inch Frame (Design, Print, Fit)** - The four printed parts (tray, lid with wall hooks, loose stand plate, centring shim) are designed, printed, fitted into an IKEA RÖDALM 13 x 18 cm frame with the second-hardware frame, and validated on the wall and on furniture. (added 2026-11-18 at the owner's request as an owner-driven parallel track, physical part of SEED-014; the administrator flashing tool stays in v1.3)

## Phase Details

### Phase 48: Fleet Data Model, Roles and Live-Frame Migration

**Goal**: The owner can record users, devices, hardware types and locations in one fleet database, and the live frame is migrated into it with no observable change.
**Depends on**: Nothing in v1.2 (v1.1 Phase 47 must stay unaffected; production deploy waits for it)
**Requirements**: DATA-01, DATA-02, DATA-03, DATA-04, DATA-05
**Success Criteria** (what must be TRUE):

  1. After migration, the live frame's next poll returns the same image hash and wake interval as before, with no reflash and no re-enrolment (MAC, secret, token and file paths kept).
  2. The previous release still runs correctly on the migrated state, and re-running the migration changes nothing.
  3. The owner can create users with role admin or user, devices with exactly one owner each, and hardware types (including simulated ones) as profiles; the role is stored locally and never read from Auth0 alone.
  4. The fleet database is part of the backup and a restore from that backup is tested; a test fails if wake cadence, battery telemetry or poll state fields that Phase 47 measures change.

**Plans**: 7 plans
Plans:
**Wave 1**

- [x] 48-01-PLAN.md — Hardware profile registry with env-gated simulated types (DATA-04)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 48-02-PLAN.md — fleet.db schema, user_version migrations, users/roles/locations/devices with one owner (DATA-01, DATA-03)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 48-03-PLAN.md — fleet_migrate (idempotent, dry-run), fleet_cli, live-shaped fixture (DATA-01..03)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 48-04-PLAN.md — byos auth from fleet.db with legacy fallback, dual-write, drop "default" bucket (DATA-02)
- [x] 48-05-PLAN.md — fleet.db in backup with tested restore; activate.sh backup, dry-run, migrate before swap (DATA-05, DATA-02)

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 48-07-PLAN.md — Health-page signal for the fleet.db fallback (owner-confirmable) (DATA-02)

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 48-06-PLAN.md — Freeze list and before/after migration replay tests (DATA-02, DATA-05)

### Phase 49: Per-Hardware OTA Registry

**Goal**: The owner can publish and schedule firmware per hardware type, and no frame can ever be offered a binary built for another type or an older build.
**Depends on**: Phase 48
**Requirements**: OTA-01, OTA-02, OTA-03
**Success Criteria** (what must be TRUE):

  1. The owner can publish and schedule a release for a chosen hardware type, and a simulated frame of each type is offered only a release of its own server-assigned type.
  2. Uploading a binary whose app descriptor or chip target does not match the declared type is rejected, and a lower build number than the current one is refused.
  3. The owner's decision on OTA signing (and any one-time cable flash it needs) is recorded before any second hardware is provisioned, and the chosen integrity check is verified on the device-side code path. (Decision recorded 2026-10-29, option S, in `firmware/SIGNING.md`. The device-side verification is carried to Phase 58 by the owner's decision of 2026-10-31.)
  4. The live frame's existing registry entries keep working unchanged (registry rewrite keeps a `*.pre-fleet` copy).

**Plans**: 11 plans
Plans:
**Wave 1**

- [x] 49-01-PLAN.md — Stdlib ESP image parser, synthetic image builder, separate firmware size bound (OTA-02)
- [x] 49-02-PLAN.md — OTA signing decision checkpoint (S/P/M/N) recorded in firmware/SIGNING.md, non-autonomous (OTA-03)
- [x] 49-03-PLAN.md — Per-type registry documents, pre-fleet copy, type-filtered reconcile/view (OTA-01)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 49-04-PLAN.md — Migrate publishing test fixtures to valid synthetic images (OTA-02)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 49-05-PLAN.md — publish_release image validation, grandfather rule, per-type build gate (OTA-01, OTA-02)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 49-06-PLAN.md — firmware_cli per-type, build-ordered import, check-image, docs (OTA-01, OTA-02)
- [x] 49-07-PLAN.md — byos type resolution, per-type offers, report stamp, reconcile-all (OTA-01)
- [x] 49-08-PLAN.md — Update page type chooser, EN/FR (OTA-01)
- [x] 49-09-PLAN.md — Release manifest hardware_type/build and CI descriptor check (OTA-01, OTA-02)

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 49-10-PLAN.md — Hardware-free verification of the chosen signing option and bench checkpoint, non-autonomous (OTA-03)
- [x] 49-11-PLAN.md — End-to-end and live-frame regression, phase gates (OTA-01, OTA-02)

**UI hint**: yes

### Phase 50: Common Image Format

**Goal**: Images use one versioned container that any hardware type can carry, introduced without changing what existing frames receive.
**Depends on**: Phase 48
**Requirements**: IMG-01, IMG-02, IMG-03
**Success Criteria** (what must be TRUE):

  1. A written spec and golden fixtures define the container (width, height, palette, length, checksum), and encoder and decoder agree on them.
  2. A frame that does not announce support receives its current raw image byte for byte; a frame that announces support receives the new container.
  3. The reference reader rejects bad magic, version, length or panel dimensions before touching a display buffer, and still accepts the legacy raw format (host-tested firmware reader).

**Plans**: 5 plans

Plans:
- [x] 50-01-PLAN.md — Capture legacy reference constants from unmodified BYOS; legacy regression and junk-header tests
- [x] 50-02-PLAN.md — Canonical server/image_container.py, golden fixtures, manifest, generator, Python tests
- [x] 50-03-PLAN.md — Pure-C reference reader, host test over shared fixtures, runner fixture dir
- [x] 50-04-PLAN.md — BYOS X-Img-Fmt negotiation (import of canonical encoder), announce and no-state-effect tests
- [x] 50-05-PLAN.md — docs/IMAGE-FORMAT.md, README pointer, phase gates, Phase 50 close-out via GSD tooling

### Phase 51: Per-Device Config, Image and State

**Goal**: Each device has its own config, image, poll state, history and health, so that one frame's settings and failures never affect another.
**Depends on**: Phase 48, Phase 50
**Requirements**: FLT-01, FLT-02
**Success Criteria** (what must be TRUE):

  1. Two simulated devices each receive their own image from their own directory, and the live frame's files and responses are unchanged.
  2. The owner can trigger a poll for one device and set its quiet hours and timezone, and no other device's state changes.
  3. Each device shows its own history and health, and there is no fallback to a shared "default" device.

**Plans**: 13 plans in 8 waves

Plans:
- [x] 51-01-PLAN.md — device_dirs path chokepoint, add_device validation, CLI --state-path auto, two-device test fixture
- [x] 51-02-PLAN.md — per-device IANA timezone in device_config and tz-aware quiet-hours arithmetic
- [x] 51-03-PLAN.md — backup walks devices/<id>/ with WAL-safe history snapshots; layout and rollback notes
- [x] 51-04-PLAN.md — BYOS token to device resolution, per-device image/health/sleep, /img/<id>/<sha>.bin
- [x] 51-05-PLAN.md — route table device_scoped flag, /devices/<id> prefix matching, device_scope module
- [x] 51-06-PLAN.md — device-aware dispatch, page context, GET handlers, per-device poll-now, settings and quick switches
- [x] 51-07-PLAN.md — explicit-device airline, illustration, rule and calendar action handlers
- [x] 51-08-PLAN.md — prefix-aware nav, quick switches, flash actions, airlines, calendar sheet, previews, freshness
- [x] 51-09-PLAN.md — device selector (markup, no-JS switch, CSS, change handler, browser tests)
- [x] 51-10-PLAN.md — timezone field in the quiet-hours card, device-aware Poll section and rule forms
- [x] 51-11-PLAN.md — per-device Home, Health and History pages with empty and unreachable states
- [x] 51-12-PLAN.md — prefix crawl, end-to-end isolation tests, device-scoped route inventory for the auth phase
- [x] 51-13-PLAN.md — merge main, full suite and gates, verification items and owner checks
**UI hint**: yes

### Phase 52: Fleet Poll Cycle, Zones and Request Budget

**Goal**: The poll loop serves the whole fleet while total ADS-B requests stay within 1 per second.
**Depends on**: Phase 51
**Requirements**: FLT-03, FLT-04
**Success Criteria** (what must be TRUE):

  1. Devices sharing a zone are served by one upstream request set, and the budget holds across all providers and across overlapping poll processes (persisted, file-locked).
  2. A simulated 100-device fleet test with a fake clock shows at most 1 request per second.
  3. A provider failure or timeout for one device or zone leaves the other devices' images updated on time.

**Plans**: 7 plans (01–07)

### Phase 53: Detection Modes (Airport/Runway and Position/Radius)

**Goal**: A device can follow traffic on any French runway, or any aircraft around a chosen position, in addition to the Orly runway 3 behaviour.
**Depends on**: Phase 52
**Requirements**: DET-01, DET-02, DET-03
**Success Criteria** (what must be TRUE):

  1. The owner can pick an airport and runway from the committed France catalogue (real designators, rows without both thresholds absent) and the device follows it.
  2. Recorded Orly traffic replayed through the new runway logic gives the same decisions as the existing runway-3 geofence, and at least one parallel-runway airport is tested.
  3. A device set to a position and radius inside France shows aircraft around it; radius and country bounds are enforced, and coordinates sent to third parties are rounded.

**Plans**: 12 plans
Plans:
**Wave 1**

- [x] 53-01-PLAN.md — OurAirports France catalogue: committed raw subset, offline build script, parallel half-width rule, typed loader and search (DET-01, DET-02)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 53-02-PLAN.md — Runway detection spec with frozen Orly override, replay proof (fixtures plus deterministic sweep) and kill switch (DET-01, DET-02)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 53-03-PLAN.md — Position mode: airborne gate, radius_km bounds, France box, single rounding choke point (DET-03)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 53-04-PLAN.md — Expand-only storage of the detection setting and validated selection helpers (DET-01, DET-03)

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 53-05-PLAN.md — Per-device fleet resolver, spec-driven selection and frame tag text (DET-01, DET-02, DET-03)

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 53-06-PLAN.md — /detection route, access matrix and the runway half of the page (DET-01)
- [x] 53-07-PLAN.md — OurAirports COMPLIANCE section, corrected credits text and drift test (DET-01, DET-03)

**Wave 7** *(blocked on Wave 6 completion)*

- [x] 53-08-PLAN.md — Position panel, minimal location form and leave-guard handling (DET-03)
- [x] 53-09-PLAN.md — Display Runway card removed; read-only Detection cards on Display and Device (DET-01)

**Wave 8** *(blocked on Wave 7 completion)*

- [x] 53-10-PLAN.md — Browser tests: no-JS flow, hidden-panel submit, 360 px measurements, dirty bar; legacy browser tests updated (DET-01, DET-03)
- [x] 53-12-PLAN.md — Remaining non-browser tests and test-support helpers updated for the removed Display Runway card (DET-01)

**Wave 9** *(blocked on Wave 8 completion)*

- [x] 53-11-PLAN.md — Kill-switch integration test and phase-level gates (DET-01, DET-02, DET-03)

**UI hint**: yes

### Phase 54: Auth0 Sign-In, Local Roles and Default-Deny Access

**Goal**: Invited users can sign in with Auth0, and every route enforces a minimum role and device ownership.
**Depends on**: Phase 48 (and Phase 51 for device-scoped routes)
**Requirements**: AUTH-01, AUTH-02, AUTH-03, AUTH-06
**Success Criteria** (what must be TRUE):

  1. An admin-created user can sign in with Auth0 (state, nonce, issuer, audience and expiry checked), the Auth0 subject is linked once and matched on subject afterwards, and an uninvited person cannot create an account.
  2. The shared password still works as a flagged, throttled legacy-admin fallback with a dated removal task, and sessions no longer depend on that password.
  3. A route by role by owner matrix test proves every route is default-deny, and a user gets a 404 for another user's device.
  4. Frames still authenticate with MAC and secret independently of Auth0, and the whole auth flow is tested against a local fake Auth0 including failure modes.

**Plans**: 9 plans
Plans:
**Wave 1**

- [x] 54-01-PLAN.md — fleet.db schema v2 sessions, race-free upgrade, fleet_migrate pending schema, invite-only identity resolution, CLI unlink-identity (AUTH-01, AUTH-02, AUTH-06)
- [x] 54-02-PLAN.md — loopback fake Auth0 with failure knobs and the pure OIDC client module (AUTH-01, AUTH-06)
- [x] 54-03-PLAN.md — login, refusal, error, interstitial and Account markup, user shell and legacy pill hook, FR strings (AUTH-01, AUTH-02, AUTH-03)

**Wave 2**

- [x] 54-04-PLAN.md — Access annotation, decide() and ownership gate, server-side session principal, session-backed shared-password login, baseline regeneration (AUTH-02, AUTH-03)

**Wave 3**

- [x] 54-05-PLAN.md — Auth0 start, callback, invite-only sign-in and sign-out handlers with the full failure-mode suite (AUTH-01)

**Wave 4**

- [x] 54-06-PLAN.md — Account route, user shell and 404 pages, real-browser sign-in/sign-out proof (AUTH-01, AUTH-03)

**Wave 5**

- [x] 54-07-PLAN.md — legacy-admin flag, audit, fail-closed startup, removal of the stateless token API (AUTH-02, AUTH-06)
- [x] 54-08-PLAN.md — route x role x owner matrix with probe family, frame-auth independence tests (AUTH-03, AUTH-06)

**Wave 6**

- [x] 54-09-PLAN.md — Caddy query redaction, env and README owner steps, handoff record for the work after the device-scoped routes (AUTH-01, AUTH-02, AUTH-03, AUTH-06)

Real `/d/<id>/...` routes and their matrix rows are completed after Phase 51; see 54-HANDOFF.md.
**UI hint**: yes

### Phase 55: Frame Pairing, Admin Console and Reduced User View

**Goal**: Admins can add frames to users and manage the whole fleet; ordinary users manage only their own frames with a simpler view.
**Depends on**: Phase 54
**Requirements**: AUTH-04, AUTH-05
**Success Criteria** (what must be TRUE):

  1. An admin can pair a new frame to a user with a short on-panel code that is single-use, expires, is claimed atomically, and is recorded in an audit log.
  2. The admin console shows every device with owner, hardware, last seen, battery and firmware, and lets the admin manage users, reassign or retire devices and manage releases.
  3. An ordinary user sees only their own frames with fewer options and no fleet or release controls.

**Plans**: 14 plans
Plans:
**Wave 1**

- [x] 55-01-PLAN.md — Role-conditional reductions of Display, Home, Health and navigation, settings form policy (AUTH-05)
- [x] 55-02-PLAN.md — fleet.db schema 3 (pending_devices, audit_log, locations.owner_user_id), typed API, directory wipe (AUTH-04, AUTH-05)
- [x] 55-03-PLAN.md — Pairing code module and deterministic pairing and retired screens (AUTH-04)

**Wave 2**

- [x] 55-04-PLAN.md — Ownership gate flip, owner-aware device scope, Account frames list, matrix update (AUTH-05)
- [x] 55-05-PLAN.md — fleet_ops: register, atomic claim, retire, re-activate, reassign (AUTH-04, AUTH-05)

**Wave 3**

- [x] 55-06-PLAN.md — Real-handler HTTP layer of the access matrix (AUTH-05)
- [x] 55-07-PLAN.md — BYOS pending and retired path, CLI verbs, backup and freeze coverage (AUTH-04)
- [x] 55-08-PLAN.md — Per-session CSRF mechanism and retrofit of release and destructive POSTs (AUTH-05)

**Wave 4**

- [x] 55-09-PLAN.md — Console shell: throttle, audit helper, flash, navigation, route seams (AUTH-04, AUTH-05)

**Wave 5**

- [x] 55-10-PLAN.md — Fleet page, register and pair handlers with throttling (AUTH-04, AUTH-05)
- [x] 55-11-PLAN.md — Retire, re-activate, reassign, Audit log page, release audit events (AUTH-04, AUTH-05)
- [x] 55-12-PLAN.md — Users page and actions with last-admin guards (AUTH-05)
- [x] 55-13-PLAN.md — Locations for both roles and Display location picker (AUTH-05)

**Wave 6**

- [x] 55-14-PLAN.md — Browser tests, full verification, deploy docs and phase hand-off (AUTH-04, AUTH-05)

**UI hint**: yes

### Phase 56: Per-Hardware Rendering, Battery Profiles, Health and Credits

**Goal**: What a frame displays and how its health is judged follow its hardware profile, and data sources are credited.
**Depends on**: Phase 48, Phase 50, Phase 51 (final legacy battery numbers need Phase 47)
**Requirements**: HWR-01, HWR-02
**Success Criteria** (what must be TRUE):

  1. A simulated second-geometry frame is rendered natively from its profile, and a golden-image baseline shows the legacy render is unchanged.
  2. Battery thresholds and health views come from the device's profile, with the provenance of each battery number recorded.
  3. A credits page generated from one data file cites adsb.fi (with link), adsb.lol, adsbdb and OurAirports, and contact with adsb.fi / adsb.lol about multi-zone use is recorded (drafted; sending deferred by the owner until the fleet exceeds 10 users).

**Plans**: 11 plans
Plans:
**Wave 1**

- [x] 56-01-PLAN.md — Golden SHA-256 baseline of the legacy render (HWR-01)
- [x] 56-02-PLAN.md — Battery provenance, inks, layout family, theme ink accessors (HWR-01)
- [x] 56-03-PLAN.md — Public bilingual credits page from one data file (HWR-02)
- [x] 56-04-PLAN.md — Policy functions take profile thresholds and curve (HWR-01)

**Wave 2**

- [x] 56-05-PLAN.md — Provider contact draft (to send) and COMPLIANCE credits (HWR-02)
- [x] 56-06-PLAN.md — Size-aware canvas primitives and landscape hold screens (HWR-01)
- [x] 56-07-PLAN.md — Companion battery and health follow the device profile (HWR-01)

**Wave 3**

- [x] 56-08-PLAN.md — Landscape card composition and entry point (HWR-01)
- [x] 56-11-PLAN.md — Theme picker filtered by profile inks (HWR-01)

**Wave 4**

- [x] 56-09-PLAN.md — Profile dispatch in build_canvas, --hardware preview (owner preview approved)

**Wave 5**

- [x] 56-10-PLAN.md — Poll-cycle profile seam and BYOS serving of 800x480 (HWR-01)
**UI hint**: yes

### Phase 57: Combined Legacy-Frame Firmware Release

**Goal**: The live frame receives, in one OTA, every firmware change the fleet needs.
**Depends on**: Phase 47 (v1.1, must be closed), Phase 49, Phase 50, Phase 54, and the OTA-03 device-side signing check (see the precondition below)
**Requirements**: OTA-04
**Precondition (owner decision, 2026-10-31)**: no signed OTA reaches the live frame until the bench procedure of `firmware/SIGNING.md` has passed on a non-live unit: a correctly signed image is accepted, a wrongly signed image is refused with the unit keeping its firmware and the next poll reporting `fail-image`. The unit is either the Phase 58 evaluation unit or an earlier spare ESP32-S3 board. This check was carried out of Phase 49 and is otherwise run in Phase 58; Phase 57 does not start its release until it has passed, because a wrong signing configuration could leave the only live frame unreachable by OTA and recoverable only by cable.
**Success Criteria** (what must be TRUE):

  1. One release bundles the image-header reader, any hardware header and recovery after repeated 401, and it is published only after Phase 47 allows it and the signing bench check has passed on a non-live unit.
  2. After the OTA, the live frame still wakes on its cadence and displays a correct image, and it is served the new container only after announcing support.
  3. A frame that fails the update stays on the previous working firmware.

**Plans**: 6 plans (57-01 to 57-06), all complete; see `phases/57-combined-legacy-frame-firmware-release/57-VERIFICATION.md`

### Phase 58: Second Hardware (Shortlist, Spike, Purchase, Validate)

**Goal**: A second hardware type is chosen on evidence and proven on a real unit.
**Depends on**: Phase 49, Phase 50, Phase 56
**Requirements**: HW2-01, HW2-02
**Success Criteria** (what must be TRUE):

  1. The owner can choose from a documented shortlist after a time-boxed ESP-IDF panel-driver spike, with the choice within the hardware budget; no purchase happens before the spike.
  2. The evaluation unit is cable-flashed, receives a real OTA, and shows a native layout. Before it takes any role in the fleet, the `firmware/SIGNING.md` bench procedure is run on it (carried from Phase 49): a correctly signed image is accepted, a wrongly signed image is refused with the unit keeping its firmware and the next poll reporting `fail-image`, and the `fail-image` / `fail-floor` tokens and a wrong-hardware rollback are seen to round-trip into the right type's registry.
  3. A measured battery sample is recorded and the battery model for the new type is rebuilt from it.

**Plans**: 5 plans (58-01, 58-02 and 58-05 done, 58-05 code only on 2026-11-14: gated 800x480 profile, image size from the panel Kconfig value, 800x480 screens, ee02 section-level identical; the evaluation unit was ordered on 2026-11-07; 58-03 and 58-04 wait for the unit on the bench, 58-03 Task 1 is code only and done 2026-11-14: driver promoted behind a Kconfig choice, second board profile, flash-second.sh, ee02 image proven unchanged)
Plans:
**Wave 1**

- [x] 58-01-PLAN.md — Costed shortlist from opened product pages, cost-first, landed cost vs 100 EUR TTC (HW2-01)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 58-02-PLAN.md — 1-day driver spike, trial driver in the IDF container, owner purchase decision checkpoint (HW2-01)

**Wave 3** *(BLOCKED: owner purchase agreement)*

- [x] 58-03-PLAN.md — Cable flash of the evaluation unit, real OTA, full SIGNING.md bench before any fleet role (HW2-02)
- [x] 58-05-PLAN.md — 800x480 data path (code only, no hardware): the unit's gated hardware profile, device image size from the panel Kconfig value, 800x480 fault and updating screens, EE02 unchanged proof; run BEFORE 58-03 Task 2/3 and 58-04 (HW2-02)

**Wave 4** *(BLOCKED)*

- [x] 58-04-PLAN.md — Native landscape layout, Phase 55 real-panel pairing test, battery sample and rebuilt model (HW2-02)

### Phase 59: Comment-History Debt

**Goal**: The comment-history guard passes without a growing baseline, and no v1.2 phase has added violations.
**Depends on**: Phase 48 (guard checked before it starts; runs last)
**Requirements**: DEBT-01
**Success Criteria** (what must be TRUE):

  1. `scripts/check_comment_history.py check` passes in CI, or its baseline is strictly smaller than before v1.2.
  2. The check output measured before Phase 48 is recorded, and no v1.2 phase raised it.

**Plans**: 9 plans
Plans:
- [x] 59-01-PLAN.md — Companion app tests, JS and CSS (#682)
- [x] 59-02-PLAN.md — Companion status, view and update tests (#684)
- [x] 59-03-PLAN.md — Server tests (#683)
- [x] 59-04-PLAN.md — Server sources, scripts and config (#685)
- [x] 59-05-PLAN.md — Top-level and component docs (#686)
- [x] 59-06-PLAN.md — Hardware docs (#687, #688)
- [x] 59-07-PLAN.md — Asset, vendor and fixture docs (#689)
- [x] 59-08-PLAN.md — Guard tightening, code and Markdown (#690)
- [x] 59-09-PLAN.md — Verification and bookkeeping

### Phase 60: Device Co-Management

**Goal**: A frame keeps exactly one primary owner and can also be managed by co-managers, added by the owner or by an admin.
**Depends on**: Phase 51, Phase 54, Phase 55
**Requirements**: AUTH-08
**Success Criteria** (what must be TRUE):

  1. A co-manager can view and change a shared frame's settings like its owner, but cannot retire it, reassign it or remove the owner.
  2. The owner of a frame and an admin can add or remove a co-manager among users already invited to the platform; a co-manager cannot add others.
  3. A user who is neither owner nor co-manager still gets a 404 for the frame, and the route x role x owner matrix covers the co-manager rows.
  4. The one-primary-owner rule from the fleet data model still holds, and adding or removing a co-manager is recorded in the audit log.

**Plans**: 9 plans
Plans:
- [x] 60-01-PLAN.md — Migration v4 (expand-only device_co_managers table) and the fleet_db co-manager API, schema-3 test fix, rollback README paragraph
- [x] 60-02-PLAN.md — Reassign, retire, hard-delete cascades with per-user audit; location rule against the device owner
- [x] 60-03-PLAN.md — Ownership gate accepts co-managers; owner-or-admin access kind; dispatcher wiring
- [x] 60-04-PLAN.md — Device list, Detection location scope (D-04) and HTTP proof a co-manager acts like the owner
- [x] 60-05-PLAN.md — Add, remove, leave routes with CSRF, single refusal, audit, flash, labels and French
- [x] 60-06-PLAN.md — Co-managers card on Home, Account Shared mark and leave toast, CSS and i18n
- [x] 60-07-PLAN.md — Access matrix co-manager rows and live-frame immutability test
- [x] 60-08-PLAN.md — Browser tests at 360 px (layout, tap targets, leave flow, freshness)
- [x] 60-09-PLAN.md — Full gate run, constraint diff guard and owner handoff
**UI hint**: yes

### Phase 61: Companion UX and UI Overhaul (Admin and Users)

**Goal**: The companion is clear and pleasant to use for an administrator and for an invited user: navigation, page structure, the admin console, the user view and the sign-in and invitation flows are reworked from observed friction and validated by the owner on a real phone and a desktop, in English and French.
**Depends on**: Phase 54, Phase 55, Phase 60 (all closed). Runs before Phase 59, which stays last.
**Requirements**: UX-01, UX-02, UX-03, UX-04
**Success Criteria** (what must be TRUE):

  1. The owner's task-based walkthrough of the companion, as an administrator and as an invited user, on a phone and a desktop and in both languages, is recorded with each friction point ranked, and the changes made are traced to those findings.
  2. Navigation and page structure are reworked against an updated design contract (the companion's design system), and the number of steps for each core task is recorded before and after.
  3. An administrator completes the core console tasks without help: read the fleet state, invite a user, pair a frame, retire, reassign or re-activate a frame, add a co-manager and read the audit log. An invited user sees only their own frames, understands each frame's state at a glance and meets no administrator concept.
  4. A user whose Auth0 email is not verified gets a message that says so instead of the "not invited" page, the first arrival of an invited user is guided, and sign-in errors say what to do next.
  5. Both languages, the 360 px width and the 44 px tap targets hold, the existing browser tests stay green with new ones for the changed flows, and the owner validates on the deployed companion.

**Plans**: 34 plans (15 built and merged, 61-13 the owner checkpoint kept open and last, and 18 added by the owner validation on 2026-11-03)
Plans:
**Wave 1**

- [x] 61-01-PLAN.md — Owner-validation ledger, status-dot resolver, sprite glyphs and hollow dot (UX-01, UX-02, UX-03)
- [x] 61-05-PLAN.md — Role landing, user 303 from un-prefixed pages, signed-in /login redirect, matrix rows (UX-01, UX-03, UX-04)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 61-02-PLAN.md — Shared modal component (dialog helpers, modal.js, CSS) (UX-02)
- [x] 61-14-PLAN.md — Remove the Console section chip rows (UX-01, UX-02)

**Wave 3**

- [x] 61-03-PLAN.md — Shared entity list and row menu (UX-02, UX-03)

**Wave 4**

- [x] 61-04-PLAN.md — Console and My views spaces, tab bars, sidebars, space switch, Locations 360px fix (UX-01, UX-02, UX-03)

**Wave 5**

- [x] 61-06-PLAN.md — Fleet list with add, retire, reassign and re-activate dialogs (UX-02)
- [x] 61-08-PLAN.md — Users list with invite and manage-user dialogs (UX-02)
- [x] 61-09-PLAN.md — Frame switcher and user Home (UX-03)

**Wave 6**

- [x] 61-07-PLAN.md — Manage access dialog, co-managers leave Home (UX-02, UX-03)
- [x] 61-11-PLAN.md — Sign-in messages, unverified email, first-arrival guidance (UX-04)

**Wave 7**

- [x] 61-10-PLAN.md — Account My frames, leave dialog, merged Location and detection card (UX-03)
- [x] 61-15-PLAN.md — Audit items in scope: Device LED switch box, Health check-in wording, compact empty states (UX-01, UX-02, UX-03)

**Wave 8**

- [x] 61-12-PLAN.md — Step-count record, friction traceability, cross-page sweep (UX-01..UX-04)

**Wave 9**

- [x] 61-16-PLAN.md — Owner follow-ups: time zone in the Location and detection card, 44 px desktop targets, compact History and table empty states (UX-02, UX-03)

**Revision 2 (owner validation of the deployed companion: V0-V10, D16-D22; UI-SPEC revision 2). Each plan commits green states; the stylesheet and render baseline are shared, so most waves hold one plan.**

**Revision 2, wave 1**

- [x] 61-17-PLAN.md — Admin-only device-scoped access kind: Health, airline editing, /airlines/manage, /locations redirect, ledger R2-1..R2-18 (UX-01, UX-03)
- [x] 61-18-PLAN.md — A frame's own position (private location row, copy-on-write) and poll-position parity tests, expand-only (UX-03)

**Revision 2, wave 2**

- [x] 61-19-PLAN.md — Administrator personal space follows the user's frame rule, Fleet entry points, foreign-frame notice (UX-01, UX-03)

**Revision 2, wave 3**

- [x] 61-20-PLAN.md — save_place on POST /detection: validated write of the frame's place and detection choice (UX-03)

**Revision 2, wave 4**

- [x] 61-21-PLAN.md — Navigation model: one personal nav for everyone, Console with Health, Device and Airline editor, new labels and glyphs (UX-01, UX-02, UX-03)

**Revision 2, wave 5**

- [x] 61-22-PLAN.md — Two-segment Console / My frame switch, personal-space parity and content scrub (UX-01, UX-02, UX-03)

**Revision 2, wave 6**

- [x] 61-23-PLAN.md — Frame chip and card sheet replacing the frame drop-down; Console all-frames chip (UX-01, UX-03)

**Revision 2, wave 7**

- [x] 61-24-PLAN.md — Vendored Leaflet 1.9.4, per-route CSP and Permissions-Policy, credits and COMPLIANCE.md (UX-03)

**Revision 2, wave 8**

- [x] 61-25-PLAN.md — Location and detection page, no-script complete (UX-03)

**Revision 2, wave 9**

- [x] 61-26-PLAN.md — Map interaction: pin, airports, search, use my position, failure modes (UX-03)

**Revision 2, wave 10**

- [x] 61-27-PLAN.md — Quiet hours dialog on Home and POST /quick/quiet-hours/window (UX-03)

**Revision 2, wave 11**

- [x] 61-33-PLAN.md — Display loses the location card, the location picker and the time zone (UX-03)

**Revision 2, wave 12**

- [x] 61-34-PLAN.md — Display loses quiet hours; amber-dot notification on Home with a mailto contact to an administrator (UX-01, UX-03)

**Revision 2, wave 13**

- [x] 61-28-PLAN.md — Personalisation page: five cards, Look radio cards, Refresh and Screen, wake-interval access decision point (UX-02, UX-03)

**Revision 2, wave 14**

- [x] 61-29-PLAN.md — Special looks and Calendar cards, Remove confirm dialog (UX-02, UX-03)

**Revision 2, wave 15**

- [x] 61-30-PLAN.md — Airline collection read model and page (read-only, everyone) (UX-03)

**Revision 2, wave 16**

- [x] 61-31-PLAN.md — Airline editor in the Console (administrator only), delete-resolution dialog (UX-01, UX-03)

**Revision 2, wave 17**

- [x] 61-32-PLAN.md — Revision 2 step counts, cross-page sweep, traceability and the full run (UX-01..UX-04)

**Revision 2, wave 18**

- [x] 61-13-PLAN.md — Owner validation on the deployed companion, both rounds (checkpoint, no deploy step) (UX-01..UX-04)

**Notes**: The extent of the structural change (how far navigation and pages may move, and whether the existing companion architecture stays as is) is settled in discuss-phase; no new runtime dependency is assumed. SEED-011 (distinct message for an unverified email) is absorbed by UX-04. SEED-012 (the admin invite creating the Auth0 account) stays an owner decision and is not part of this phase unless the owner brings it in. Phase 44 of v1.1 is the model for the walkthrough method.
**UI hint**: yes

### Phase 62: Plane Screen Redesign (giant-lettering design)

**Goal**: The e-ink plane screens read from 2-3 m: the destination is set in giant lettering behind the aircraft, a diagonal band and a per-state colour carry the mode, and the generic status screens share one calm layout, in portrait (1200x1600) and landscape (800x480), without changing a pixel of the current layout until the owner chooses.
**Depends on**: Phase 56 (per-hardware rendering, closed). Runs before Phase 59, which stays last. Touches no file of Phase 47, 47.1 or `hardware/`.
**Requirements**: PSR-01, PSR-02, PSR-03, PSR-04, PSR-05, PSR-06, PSR-07, PSR-08, PSR-09
**Source**: `.planning/notes/plane-screen-design-brief.md` (mock-ups in `.planning/notes/plane-screen-design-brief/`, scripts in `design-exploration/plane-screen/`).
**Open decisions** (settled in discuss-phase): the three aircraft layouts (A nose and tail, B whole aircraft, C band) and the default; the arrival colour; the status screens in landscape; the real-panel contrast; vendoring the Anton font.

Plans: 13 plans in 7 waves
- [x] 62-01-PLAN.md - Anton vendoring, pairing registry, giant package skeleton (wave 1)
- [x] 62-02-PLAN.md - layout ids and the per-frame layout device-config key (wave 1)
- [x] 62-03-PLAN.md - automatic destination splitter (wave 2)
- [x] 62-04-PLAN.md - aircraft crop points and placement (wave 2)
- [x] 62-05-PLAN.md - stretched binary lettering, pairing fields, giant palette check (wave 3)
- [x] 62-06-PLAN.md - portrait layouts B, A, A+diagonal, dispatch, poll-cycle threading (wave 4)
- [x] 62-07-PLAN.md - layout C and the landscape family (wave 5)
- [x] 62-08-PLAN.md - seven calm status screens, portrait and landscape (wave 5)
- [x] 62-10-PLAN.md - layout-aware previews and render CLI option (wave 5)
- [x] 62-09-PLAN.md - regenerated firmware masks, host tests (wave 6)
- [x] 62-11-PLAN.md - companion Layout view, pairing picker, EN/FR (wave 6)
- [x] 62-12-PLAN.md - giant golden manifest and docs (wave 6)
- [x] 62-13-PLAN.md - owner real-panel check and handoff (wave 7, checkpoint)

### Phase 63: Fast CI

**Goal**: The `Lint, test, coverage, attribution` check finishes in 10 minutes or less (it takes about 27 minutes today) with every test still running and every existing guard still enforced.
**Depends on**: Nothing. Runs alongside Phase 61 and Phase 62, and never modifies a Phase 61 test file without the owner's agreement. Touches no file of Phase 47 or `hardware/`, and leaves the production deploy job and its approval step as they are.
**Requirements**: CIS-01, CIS-02, CIS-03, CIS-04, CIS-05
**Baseline** (measured 2026-11-10, run 42770577886 and a local 4-core run; the runner has 4 xdist workers):
- Job 27.5 min, of which the pytest step is 26.5 min and everything else (setup, Playwright, ruff, mypy, guards) about 1 min. 12,821 tests.
- Browser tests: about 2,800 tests, 17 min 47 s alone on 4 cores (70 min of summed test time). One file, `companion/test_browser_overhaul_sweep.py`, is 739 tests and 11 min summed; `test_browser_components_page.py` is 59 tests and 7.8 min summed.
- Everything else: about 10,900 tests in 9 min 40 s on 4 cores.
- Three firmware size-bound tests take about 51 s each; `server/test_golden_giant_render.py` has one test of 22 s.
- xdist scales almost linearly (3,757-test subset: 478 s with 1 worker, 244 s with 2, 134 s with 4, 120 s with 8). Coverage costs about 1% on server tests and about 12% on browser tests.
**Success criteria** (what must be TRUE):
1. The median wall time of the CI test checks over five consecutive pull-request runs is 10 minutes or less.
2. The number of executed tests is at least 12,821 and no test is skipped, deselected, quarantined or marked slow-optional to get there.
3. Coverage from every job is combined and the existing `fail_under` floor is applied unchanged to the combined result.
4. A missing browser still fails CI, the non-loopback network guard stays on in every job, and `companion/test_suite_guards.py` is unchanged and green.
5. The `deploy` job, its `production` environment approval and its dependency on the test result are unchanged.
**Plan outline** (detailed plans are made in plan-phase):
- Split the job into parallel jobs: static checks, non-browser tests, and browser tests in shards; a final aggregate job that keeps the current required check name, combines coverage and applies the floor.
- Make the slowest non-browser tests cheaper without dropping cases.
- Reduce the cost of the large browser sweep and components-page files by agreement with the owner and with Phase 61.
- Record before and after timings in the documentation.
**Must not break**: every item in success criteria 2-5, plus local `./scripts/run-all-tests.sh` as the single entry point that matches CI.

Plans: 6 plans in 5 waves
- [x] 63-01-PLAN.md - timing script, baseline record, group and shard tooling, partial-run knobs (wave 1)
- [x] 63-02-PLAN.md - split ci.yml into parallel jobs with an aggregate check, combined coverage floor, totals gate (wave 2)
- [x] 63-03-PLAN.md - matrix shards, 5 browser and 2 non-browser, balanced from measured file times (wave 3)
- [x] 63-04-PLAN.md - cheaper slow firmware and golden-render tests, nothing dropped (wave 3)
- [x] 63-05-PLAN.md - owner decision on the two large browser files Phase 61 also touches: left unchanged (wave 4, checkpoint)
- [x] 63-06-PLAN.md - five green runs, before and after record, documentation (wave 5)

### Phase 64: Second Hardware in Production

**Goal**: The second hardware type (the Seeed EE04 with the 7.3 inch panel) is built, released, deployed, updated over the air and managed in production the way the live frame's type is, so the owner can run both kinds of frame side by side.
**Depends on**: Phase 58 (the unit validated and the mounting decided), Phase 62 (landscape status screens). It extends the release channel that Phase 57 uses for the live frame and both change `.github/workflows/firmware-release.yml`, so they are sequenced, not run at once. Runs before Phase 59, which stays last.
**Requirements**: HW2-03, HW2-04, HW2-05
**Why this phase exists**: Phase 58 proves the board on a bench with throwaway-key images. The audit of 2026-11-14 (`64-AUDIT.md`, claims re-checked against `main`) found that the live frame has a CI build, a signed release, a deploy import, a production gate and an update page, and that for the second type the release workflow, the deploy download and the CI build are written for the live frame only, and the type is invisible in production behind the simulation switch.
**Success Criteria** (what must be TRUE):

  1. CI builds the second board in the production profile and runs the production-configuration check in built mode and a size gate on that image, so a break in its defaults, its driver or its hardware key fails CI.
  2. One release tag builds, signs, verifies and publishes an image and a manifest for each board, with the typed asset names the server already reads; the live frame's assets and release path stay unchanged, and a release that carries only the live frame's assets still imports.
  3. The production deploy fetches and imports the typed assets of a release, and an unknown or not-yet-available type no longer fails the whole activation.
  4. The second type is available in production through a switch of its own that does not expose the simulated types, lifted only on the owner's written confirmation; the tests that pin the gate off are changed on purpose and say why.
  5. A second-type frame enrolled in production receives a real signed update over https from the production channel and reports it; its result is recorded in its own type's registry by the production poll, not only by the live frame's cycle; a frame that fails the update stays on its previous firmware.
  6. The companion follows the frame's hardware profile wherever it shows a picture or a battery number: theme and frame previews have the frame's shape and crop, the landscape hold screens of the classic layout carry the battery-low and source-fault marks, and battery percentages use the frame's own curve.
  7. The 7.3 inch panel's firmware assumptions are settled with measured values where a measurement exists: the full refresh time (measured on the unit, #420), the driver's busy waits, and the LED and button pins (measured on the unit on 2026-11-17: the repository values are confirmed), with the wake-stage blit budget, the minimum refresh spacing and its explanation, and the battery sense and ADC enable still to settle. The battery profile stays provisional: Phase 58 closed without a valid discharge sample, so no battery value was measured. Battery values come from the frame's use in production (the wake history in `device_health`); this phase records them when they exist (capture method in `hardware/SECOND-HARDWARE-BATTERY.md`) and they are carried to SEED-019 (v1.3). Nothing is estimated or copied from the live frame in the meantime. **Status, 2026-11-29: closed by owner decision (partly measured); see `64-VERIFICATION.md`.**
  8. The documents describe both boards: the release and signing process per type, the deploy README, the vendoring notes and provisioning, with `firmware/provision.sh` refusing the live frame as `flash-second.sh` does. No file of Phase 47 or 47.1 is touched.
  9. The owner can pair, administer and manage a second-type frame in the companion as they manage the live frame: on a real second-type frame in production, as an administrator and as an invited user, they pair it, assign it, change its layout, display on or off, quiet hours and detection, read its health and battery, schedule an update, retire it and re-activate it, and each of these works. The owner validates this walk-through on the deployed companion, in English and French, as Phase 61 was validated. This is where the pages the audit did not walk through are checked.
**Not in this phase**: a 180 degree or 90 degree turn of the frame and the photo mode (seed for v1.4), and battery numbers: they stay provisional until measured from production use and are carried to SEED-019 (v1.3).
**Open decisions** (for discuss-phase): how the gate is lifted (a dedicated switch, or flipping the profile's `gated` flag), whether the first signed image of the second type is published before or after the Phase 57 release, and whether the live-frame guard of `provision.sh` is typed or by port.
**Must not break**: the live frame's release path and its signed image, every golden hash of the legacy render, `stub-server/test_phase47_freeze.py`, and the legacy production image, which must stay identical at section level (the identity proof used in Phase 58).

**Plans:** 15 plans in 6 waves

Plans:
- [x] 64-01-PLAN.md - dedicated production switch (closed by default) and its pin tests
- [x] 64-02-PLAN.md - CI build of the second board, board-aware built check, size gate
- [x] 64-03-PLAN.md - typed live-frame guard in provision.sh
- [x] 64-04-PLAN.md - profile-aware theme and frame previews
- [x] 64-05-PLAN.md - battery curve per frame at three companion call sites
- [x] 64-06-PLAN.md - warning marks on landscape hold screens
- [x] 64-07-PLAN.md - second-profile wake budget, texts and host tests
- [x] 64-08-PLAN.md - import-dir skip semantics, switch-independent manifest tool
- [x] 64-09-PLAN.md - typed asset download in ci.yml, switch forwarding in activate.sh
- [x] 64-10-PLAN.md - type-level reconcile in the fleet run
- [x] 64-11-PLAN.md - documents for both boards
- [ ] 64-12-PLAN.md - owner-measured firmware values (checkpoint)
- [x] 64-13-PLAN.md - firmware-release.yml typed second board (blocked on the live-frame release)
- [ ] 64-14-PLAN.md - owner lift, first typed release, real OTA (checkpoints)
- [ ] 64-15-PLAN.md - owner EN/FR walk-through (checkpoints)

### Phase 65: Detection Robustness (Runway 3 and Multi-Airport Validation)

**Goal**: The owner can trust that the detection algorithm follows the right aircraft, on Paris-Orly runway 3 first and then on the other Orly runways and on other French airports.
**Depends on**: Phase 53 (detection modes). Runs before Phase 59, which stays last.
**Requirements**: TRK-01, TRK-02
**Why this phase exists**: the owner's request of 2026-11-15. Two wrong displays seen on 2026-11-11 (a held arrival or departure state carried from one aircraft to the next, and a stale route) show that the runway logic needs a check against real traffic, not only against the unit tests. A live session on 2026-11-15 (arrivals on runway 3, compared with Flightradar24) found further issues (`65-TRACKING-FINDINGS.md`). The owner then widened the goal: the algorithm must work on several airports, not only on runway 3.
**Success Criteria** (what must be TRUE):

  1. Runway 3 (TRK-01): over the recorded period (2026-11-01 to 2026-11-15) and live sessions compared with an independent source, every mismatch is explained, fixed or written down with its cause. The comparison covers the runway box, the vertical-rate hold state, arrival versus departure direction, the display queue (aircraft detected but not drawn), and callsign and route enrichment (stale and rotating callsigns).
  2. Other runways and airports (TRK-02): the other Orly runways (06/24 and 02/20) and at least two other French airports (one with parallel runways, one with a single runway, chosen by the owner) are observed live on simulated fleet devices, with departures and arrivals, and compared with an independent source; every mismatch is explained, fixed or written down with its cause.
  3. Any fix to the detection is made only with the owner's agreement, keeps the existing golden hashes and the freeze test, and comes with a test built from the recorded case that failed.
  4. The live frame's configuration is not changed during any session.

**Not in this phase**: everything about the battery (moved on 2026-11-15 to SEED-019, v1.3, requirement BAT-01), changing the wake interval (Phase 47.2 and the v1.4 power-saving mode), a new detection mode, and any enclosure or hardware change.
**Must not break**: every golden hash of the legacy render and `stub-server/test_phase47_freeze.py`.
**Decisions from discuss-phase (2026-11-15)**: Orly's three runways plus two other airports; simulated fleet devices, not the live frame or the second frame; findings F-01 to F-06 kept, with TRK-02 added.

**Plans:** 14 plans in 8 waves (65-01 to 65-06 for TRK-01; 65-07 to 65-14 for TRK-02); all done 2026-11-18, verified with open points in `65-VERIFICATION.md`

Plans:
- [x] 65-01 to 65-03: snapshot, internal comparison, external comparison tool (TRK-01)
- [x] 65-04-PLAN.md - TRK-01 finding register and owner decisions
- [x] 65-05-PLAN.md - TRK-01 agreed fixes, test-first
- [x] 65-07-PLAN.md - TRK-02 read-only feasibility of simulated devices, owner decision on where they run
- [x] 65-08-PLAN.md - scratch fleet setup, recording runner and per-device export (scripts only)
- [x] 65-09-PLAN.md - owner picks the two airports, scratch fleet created
- [x] 65-10-PLAN.md - live sessions on Orly 06/24 and 02/20 against Flightradar24 (checkpoint)
- [x] 65-11-PLAN.md - live sessions on the parallel-runway and single-runway airports (checkpoint)
- [x] 65-12-PLAN.md - inventory of recorded traffic and offline replay of every mismatch
- [x] 65-13-PLAN.md - TRK-02 finding register and owner decisions
- [x] 65-14-PLAN.md - TRK-02 agreed fixes, test-first, Orly runway 3 pinned
- [x] 65-06-PLAN.md - evidence table for the four success criteria, gates, draft pull request

### Phase 68: Console and Companion Visual Improvements

**Goal**: The visual improvements the owner has identified for the administrator console and the companion are made, in the existing design system, so that the security audit (Phase 66) and the code cleanup (Phase 67) work on the code as it will stay.
**Depends on**: Phase 61 (the companion overhaul and its validation ledger), Phase 62, Phase 64 (its walk-through record holds the display remarks already collected). Runs after Phase 65, before Phase 66, Phase 67 and Phase 59.
**Requirements**: CON-01
**Why this phase exists**: the owner's request of 2026-11-16. Visual work touches many companion files; cleaning or auditing them first would be wasted. This takes the visual part of SEED-020 out of v1.4.
**Source of the list** (to be confirmed at discuss-phase): the owner's walk-through of the deployed console, with screenshots; the display remarks and gaps recorded in `64-WALKTHROUGH.md` that are not yet fixed; the follow-up plans of Phase 61 not done (validation ledger, plans 61-100 to 61-129).
**Success Criteria** (what must be TRUE):

  1. The owner's list of visual changes is written down with screenshots and sorted by value, and the phase takes the items the owner selects; nothing outside the list is added.
  2. Mockups are approved by the owner before the code, as for the active-mode card.
  3. Every change follows the design system (tokens, contrast, spacing, density), and any new pattern is added to it (`sketch-findings-skypane`).
  4. English and French both work, and so does phone width; browser tests cover what changes visually, in line with the behaviour-over-source rule, and the accessibility checks still pass.
  5. No behaviour change beyond what the list asks: the full test suite and the golden hashes pass, and the route x role x owner matrix is unchanged except the owner-requested removal of the Locations routes and the three administrator-only airline routes the owner asked for (rename of a hand-named airline and the two name-suggestion routes), each with the same access as its neighbours; the retired Health, Device, History, Preview, Display Screen and Display Layout addresses, the Fleet `view=health` query and the frame-prefixed Update address are removed and answer the ordinary not-found page; only `/update` (live fallback for a firmware type with no frame), `/settings` and the Rename address (twins of POST routes, kept for the CSRF reopen link) still answer a 303 (the list includes behaviour items the owner chose on 2026-11-18).
  6. The owner validates the result on the deployed companion, in English and French.

**Not in this phase**: the screens of photo mode, the getting-started wizard and the Wi-Fi setup (they are built later, in v1.4 and v1.3, to the same design system); new features; the security audit and the code cleanup, which follow.
**Open decisions** (for discuss-phase): how large the list is allowed to grow before v1.2 closes, and whether the administrator console and the companion pages for users are both in scope.
**Must not break**: every golden hash of the legacy render, `stub-server/test_phase47_freeze.py`, the access rules of Phases 54, 55 and 60.

Plans: TBD

### Phase 68.1: Design System Consistency, Deviations and Improvements (INSERTED)

**Goal**: The design system and the site say the same thing again after the visual work of Phase 68: the system describes what the site really does, every difference between the two is listed and settled, and the owner has concrete, reviewed proposals for improving the design system and its animations.
**Depends on**: Phase 68 (the visual changes must be merged and deployed first). Runs before Phase 66 (security audit), Phase 67 (code cleanup) and Phase 59, so that those work on the final pages.
**Requirements**: DSY-01, DSY-02, DSY-03
**Why this phase exists**: the owner's request of 2026-11-21. Phase 68 changes many pages in many small steps; the design system (`sketch-findings-skypane` skill, its tokens, colour and contrast, typography, spacing, cards, control density, navigation and page patterns) is kept up to date by hand and can drift from the site.
**Success Criteria** (what must be TRUE):

  1. A written consistency check compares the design system with the deployed site, page by page and component by component (administrator console and user companion, English and French, phone and desktop width, light and dark theme), and records what matches and what does not.
  2. Every deviation is listed with where it is, what the design system says, what the site does, and a decision: fix the site, or correct the design system when the site is right. Nothing is left unlisted.
  3. The deviations decided as "fix the site" are fixed with behaviour-preserving changes, covered by the existing browser and render checks (render baseline regenerated with the repo's tool, never by hand); the ones decided as "correct the design system" are written into the skill and its documents.
  4. The design system's tokens and patterns that the site bypasses (hard-coded values, one-off styles) are found and either moved onto tokens or recorded with a reason.
  5. A short proposal document lists improvements of the design system and animation ideas, each with a small mockup or sketch, the reason, the cost and the effect on battery-free use (the companion only), accessibility (reduced motion respected, contrast kept) and performance; the owner chooses which to keep.
  6. Only the proposals the owner approves are built, each as its own small change, in English and French and at phone width, with browser tests; the others are recorded as candidates for v1.4 or v1.3.
  7. The owner validates the result on the deployed companion.

**Method** (owner's instruction of 2026-11-21): use the `frontend-design:frontend-design` skill for the proposal step (success criteria 5 and 6): aesthetic direction, typography, motion and animation ideas, so the proposals are intentional rather than templated. The skill serves the existing design system, it does not replace it: the consistency check and the deviation fixes (criteria 1 to 4) are measured against the design system in force, and a proposal that breaks a rule of the system (contrast, density, touch targets, reduced motion, English and French parity) says so openly and waits for the owner's decision. Record in the proposal document which ideas came from the skill.
**Not in this phase**: new pages and features (the photo mode screens, the wizard and the Wi-Fi setup come later, to the same design system), the security audit and the code cleanup, and any change to the e-ink frame screens (the plane screen design is covered by Phase 62).
**Open decisions** (for discuss-phase): where the design system is the source of truth (the skill, a document, or the site's own stylesheet and a components page), how animations are judged (motion budget, reduced motion, performance on a phone), and whether the proposal step is a separate checkpoint with the owner before any build.
**Must not break**: the access rules of Phases 54, 55 and 60, every golden hash of the legacy render, `stub-server/test_phase47_freeze.py`, and the English and French parity of the companion.

Plans: 22 plans (01 to 10 the check, fixes, proposals and owner validation; 11 to 22 one build plan per owner-approved proposal, strictly sequential in waves 8 to 19 because each regenerates the render baseline)
Build plans (owner choice of 2026-11-25): 68.1-11 P16 tokenise spacing and radii (options A and B, not C), 68.1-12 P12 Components page fit and catalogue, 68.1-13 P03 table inside its rounded card, 68.1-14 P07 simpler product names and the Fleet h1, 68.1-15 P08 Account version line, 68.1-16 P04 lighter console dialogs (flows, default focus and destructive labels kept), 68.1-17 P02 one filter style, 68.1-18 P14 copy confirmation check, 68.1-19 P06 Add a frame in two steps, 68.1-20 P09 editor rows said once, 68.1-21 P10 Dark hover wash (re-measured on the real surface), 68.1-22 P11 Copied label contrast (option A).

**Design-system proposals not built (Phase 68.1)** (carried as candidates, DSY-03 criterion 6):

- P01 Home battery tile: v1.3 candidate (Home page work, refused by the owner on 2026-11-25).
- P05 Editor lookup dialog height (DEV-38): v1.3 candidate (Editor page work, refused 2026-11-25).
- P13 Flight arrives, line draws and plane flies in: v1.4 candidate (animation, refused 2026-11-25).
- P15 Home hero, the callsign is the memorable thing: v1.3 / v1.4 candidate (Home page work, refused by the owner on 2026-11-25 after seeing the realistic mockup `68.1-PROPOSAL-P15-REALISTIC.html`; it would carry a second uppercase/tracking exception that needs an explicit owner answer, and the registration plate needs a new stored registration field).

### Phase 69: Rear Enclosure for the 7.3 Inch Frame (Design, Print, Fit)

**Goal**: The second-hardware frame (Seeed EE04 with the 7.3 inch Spectra 6 screen) has a working printed rear enclosure that fits an IKEA RÖDALM 13 x 18 cm black frame: it can hang on a wall, stand on a piece of furniture, and be opened for the battery, the USB-C port and the buttons.
**Depends on**: Phase 58 (second hardware validated); Phase 64 for the measured EE04 pins, buttons and LED. It touches no code and no file of any other running phase, so it runs in parallel with Phases 68, 66, 67 and 59.
**Requirements**: ENC-01
**Why this phase exists**: the owner's request of 2026-11-18 to treat the hardware as a priority and run it as a real GSD phase. It takes the physical half of SEED-014; the owner has already started the 3D design (`hardware/ENCLOSURE-3D-DESIGN.md`, files in `hardware/cad/`). The administrator tool for initial setup and flashing stays in SEED-014 for v1.3.
**Success Criteria** (what must be TRUE):

  1. Measurements on the real parts are recorded and the design is updated from them: the screen (the centring shim depends on it), the frame rebate and the free depth, the battery cable length, the real ribbon length, and the masses of the board and the frame.
  2. The open choices are decided and written down by the owner: printer (purchase or other means), material, filament, nozzle, build plate, and screws or heat-set inserts for the lid.
  3. The four parts are exported (STL or 3MF), sliced and checked: no support needed, no wall or slot under the printer's limit, print settings recorded.
  4. A first test print is made and the clearances (stop walls and stand plate, magnets, screws, rebate, battery, ribbon slot) are adjusted from what is measured on the print, with the adjustments listed.
  5. The assembled frame is validated by the owner: the screen sits centred behind the mat, the board, battery and antenna fit and the battery is not pinched, USB-C, switch and buttons are reachable, it hangs level on the wall hooks, the stand holds it on furniture, and the Wi-Fi signal measured by the frame is not worse than without the enclosure (same place, same access point).
  6. The design files (source and printable) and a short assembly note are stored under `hardware/`, the bill of materials (`hardware/BOM.md`) lists the added parts and their cost, and SEED-014 is updated to show what this phase settled.

**Not in this phase**: the administrator tool for initial setup and flashing (SEED-014, v1.3), an enclosure for the 13.3 inch frame (SEED-022, owner decision of 2026-11-24), a series production method and costs (SEED-015), battery discharge measurements (SEED-019), and any firmware change.
**Decisions** (discuss-phase, 2026-11-18): milestone v1.2 MAY CLOSE before this phase is finished; an unfinished phase carries into the next milestone (owner decision). First print on the owner's workplace Bambu printers (owner update 2026-11-18, replaces the print service), no printer purchase for now. Measurements by the owner, screen first, then frame, then ribbon, cable and masses. PETG any colour (owner update 2026-11-18), 0.4 mm nozzle, M2 self-tapping screws. Wi-Fi compared by the frame's reported RSSI, same place and access point (see `69-CONTEXT.md`).
**Scope addition** (owner, 2026-11-24): this phase also reframes the displayed image to the visible window of the mat (the mat covers the edges of the screen's active area), see D-14 in `69-CONTEXT.md`. It is server-side rendering for the EE04 image, not firmware, and it was delivered by plan 69-08 (merged and deployed on 2026-11-26).
**Must not break**: the live frame and its configuration; nothing in this phase changes firmware or the deployed system. The enclosure work changes no code; the image reframing (plan 69-08) changed rendering code and had to leave unchanged the live 13.3 inch frame's images or the files of other running phases.

**Plans**: 8 plans
Plans:
**Wave 1**

- [x] 69-01-PLAN.md — Measurement sheet, owner measures the real parts, owner confirms the Blender file (ENC-01)

**Wave 2** *(blocked on Wave 1 completion; 69-05 has no dependency on any print and runs in parallel with the print plans)*

- [x] 69-02-PLAN.md — Closeout: reconcile stale design records, record decisions, owner answers the open questions (ENC-01)
- [x] 69-05-PLAN.md — Wi-Fi protocol (interleaved blocks, bootstrap bound) and the bare-frame baseline taken now (ENC-01)

**Wave 3** *(blocked on Wave 2 plan 69-02)*

- [x] 69-03-PLAN.md — Test-print log, calliper survey of five frames, print round A (shim and coupon plate) (done on the design and recorded in the test log, no summary) (ENC-01)

**Wave 4** *(blocked on Wave 3)*

- [x] 69-04-PLAN.md — Print rounds B (tray) and C (lid and stand), screw reuse test, battery gate (done on the design and recorded in the test log, no summary) (ENC-01)

**Wave 5** *(blocked on Waves 2 and 4)*

- [x] 69-06-PLAN.md — Mechanical and safety validation (wall hooks, stand, USB-C, switch, RESET, buttons) and the Wi-Fi blocks with the enclosure and verdict (done on the owner's reports, recorded in the test log and `hardware/ENCLOSURE-WIFI-TEST.md`, no summary) (ENC-01)

**Wave 6** *(blocked on Wave 5)*

- [x] 69-07-PLAN.md — Final files stored, assembly note, BOM update, SEED-014 update (done 2026-11-26, no summary: `hardware/ENCLOSURE-ASSEMBLY.md`, `hardware/BOM.md`, SEED-014) (ENC-01)

**Wave 5b** *(added 2026-11-26, done the same day; independent of the other plans)*

- [x] 69-08-PLAN.md — Reframe the EE04 image to the visible window of the mat (D-14): owner reads the window on the assembled frame, per-hardware window in the renderer, tests, owner check (ENC-01); window read from the owner's photo on 2026-11-26, PR 614 merged and deployed on 2026-11-26, owner tested the assembled frame and reported everything good

### Phase 70: Private Repository and CI (Free Plan, Self-Hosted or Reduced CI)

**Goal**: The whole repository is private, as the owner decided on 2026-11-24, and the project still builds, tests, deploys to production and signs firmware with the owner in control of every release, within the limits of the owner's GitHub plan.
**Depends on**: none for the code; it edits `.github/workflows/` (`ci.yml`, `firmware-release.yml`, `firmware.yml`, `firmware-chain-check.yml`), so it is sequenced after Phase 64 and not run at the same time as another phase that edits those files. Runs before Phase 66 (security audit), so that the audit sees the final deploy and secrets setup.
**Requirements**: PRV-01, PRV-02, PRV-03
**Why this phase exists**: the owner's decision of 2026-11-24 to make everything private, to stop others from reusing the work professionally. Nothing in the licences forces any part to stay public (the owner holds the rights to the AGPL code; the firmware is Apache-2.0, which does not require publishing changes), but on the free GitHub plan a private repository changes three things the pipeline relies on: environment approvals (required reviewers) are not available, the hosted CI is limited to 2,000 minutes a month against roughly 50 to 60 minutes per full run, and some protection features differ. Flipping the visibility first would let the production deploy run on every merge to `main` without approval.
**Success Criteria** (what must be TRUE):

  1. Before the visibility changes, the production deploy needs an explicit act of the owner that does not depend on environment reviewers (for example a workflow started by hand with `workflow_dispatch` by the owner alone, with the merge to `main` no longer deploying by itself), proven on a test run.
  2. The firmware signing key never sits in a repository secret that a workflow can read freely: signing is done on the owner's computer, or behind a control that works on the plan in use. The release path of the live frame and its signed image stay unchanged, and a signed test release is imported by the server.
  3. The CI fits the plan: the choice is made and recorded between a self-hosted runner (where it runs, how it is secured, whether GitHub charges for it), a reduced CI (docs-only changes skip the heavy jobs, jobs split by changed paths), a paid plan or a mix, with the measured minutes per run and the monthly total before and after. No test is skipped to save minutes, and the browser tests still run on every change to code.
  4. A written inventory of what has been public so far is kept: secrets and personal data to rotate or remove, the planning notes with commercial content, and the fact that copies already taken stay public. Anything sensitive found is handled (rotated or recorded with the owner's decision).
  5. (Moved to Phase 70.1, 2026-11-27.) After the switch, everything the owner and the sessions use still works.
  6. (Moved to Phase 70.1, 2026-11-27.) The repository is private, and the documents describe the new setup; the documents were merged while the repository is still public.

**Not in this phase**: moving to another git platform, splitting the repository, and any legal review of the licences (SEED-015).
**Open decisions** (for discuss-phase): where a self-hosted runner would run (the owner's Mac, a second small server, not the production server) or whether a paid plan or an organisation is preferred, how the manual deploy and local signing are operated day to day, and when exactly to flip the visibility (after criteria 1 to 3 pass).
**Must not break**: the live frame, production, the signed firmware release path, and the golden hashes and freeze test.

**Outcome (2026-11-27):** criteria 1 to 4 are met: manual deploy proven, firmware signed on the owner's Mac, the CI measured and the choice recorded (hosted runners while the repository is public, the owner's Mac after the switch), the inventory handled. Requirement PRV-02 is complete. Criteria 5 and 6 depend on the switch, which the owner makes at the close of v1.4, so they moved to Phase 70.1. Evidence: `70-EVIDENCE.md`, `70-MEASUREMENTS.md`, `70-INVENTORY.md`, `70-POSTFLIP.md` (pre-flip gate), `70-TEST-AUDIT.md`.

Plans: 70-01 to 70-09 and 70-06b complete; 70-10 (gate, switch, post-switch checks) is carried by SEED-023 in milestone v1.4

### Phase 70.1: Private Repository Switch and Post-Switch Verification (MOVED TO v1.4)

**Moved on 2026-11-27 at the owner's request: this phase is part of milestone v1.4, not of v1.2, and it does not block the close of v1.2.** Its content, success criteria and the gate to pass before the owner makes the repository private himself are kept in `.planning/seeds/SEED-023-private-repository-switch.md` (target milestone v1.4, last step of that milestone). Requirements PRV-01 and PRV-03 move with it. Phase 70 stays complete for criteria 1 to 4 (`70-VERIFICATION.md`); the plan `70-10-PLAN.md` and the gate `70-POSTFLIP.md` stay where they are and are carried by the seed.

### Phase 66: Security Audit

**Goal**: Before v1.2 closes, the whole platform has had one structured security audit, and every finding is either fixed or accepted by the owner in writing.
**Depends on**: Phases 54, 55, 60 (access and roles), 57 and 64 (firmware update and release path), Phase 70 (the private repository, deploy and secrets setup), Phase 68 (the visual changes of the companion, so the audit sees the final pages). Runs after the feature phases, before Phase 67 and Phase 59.
**Requirements**: SEC-AUD-01
**Why this phase exists**: the owner's request of 2026-11-15. The platform now holds accounts (Auth0 sign-in), several roles, enrolment secrets, signed firmware updates, a public VPS and, later, customers' photos. Earlier phases carried their own threat checks; none looked at the whole.
**Scope to cover** (starting list, to be confirmed at discuss-phase): sign-in and session handling; roles and default-deny access (route x role x owner matrix); the device protocol and enrolment secrets; firmware signing, update and rollback; the companion's input handling (uploads, forms, headers, cross-site and injection risks); the server and the deploy pipeline (systemd units, Caddy, secrets, CI permissions, the approval step); dependencies and their pinned hashes; backups and what they contain; logs and what they leak; the privacy rule that the administrator never sees users' photos (prepared for v1.4); data-source terms that touch security.
**Success Criteria** (what must be TRUE):

  1. A written audit records what was checked, how, and the result, for each area of the scope.
  2. Each finding has a severity, and every high one is fixed and covered by a test, or accepted by the owner in writing with its reason.
  3. Fixes keep the golden hashes, the freeze test and the live frame's release path intact, and are deployed through the normal gated pipeline.
  4. Secrets are checked: none in the repository or its history, the rotation steps are written down, and the scope of each token is the smallest that works.
  5. The remaining risks and the follow-ups for the next two milestones (photo privacy, Wi-Fi setup, update policy) are listed in the audit.

**Not in this phase**: legal and regulatory review (SEED-015), a third-party penetration test (listed as an option to decide), and new features.
**Open decisions** (for discuss-phase): audit by Claude only or with an outside reviewer, how far a test against the live production host may go, and which findings may wait for the next milestone.

**Plans**: 8 plans
Plans:
**Wave 1**

- [x] 66-01-PLAN.md — Audit protocol, severity scale, two-layer rule, pre-flight (SEC-AUD-01)

**Wave 2** *(blocked on Wave 1 completion)*

- [ ] 66-02-PLAN.md — Sign-in, sessions, roles, default-deny matrix
- [ ] 66-03-PLAN.md — Device protocol, enrolment, firmware signing, update, rollback
- [ ] 66-04-PLAN.md — Companion input handling and admin-never-sees-photos rule
- [ ] 66-05-PLAN.md — Server, deploy pipeline, CI, dependencies
- [ ] 66-06-PLAN.md — Secrets, rotation, backups, logs, databases, data-source terms

**Wave 3** *(blocked on Wave 2 completion)*

- [ ] 66-07-PLAN.md — Per-finding fixes with tests, owner deploy checkpoint

**Wave 4** *(blocked on Wave 3 completion)*

- [ ] 66-08-PLAN.md — Audit document, remaining risks, post-deploy write-up of high findings

### Phase 67: Project and Code Optimisation for a Clean, Industrial Result

**Goal**: The repository reads, builds, tests and ships like an industrial product: consistent, documented, free of dead code and drift, so a new maintainer can work on it and the owner can show it to others.
**Depends on**: Phase 66 (so cleanups do not reopen audited code), Phase 65. Runs before Phase 59, which stays last.
**Requirements**: QUAL-01
**Why this phase exists**: the owner's request of 2026-11-15. The project grew over several milestones and many parallel phases; the planning documents, the code and the tests carry leftovers of that history.
**Scope to cover** (starting list, to be confirmed at discuss-phase): dead code and unused modules; duplicated helpers; the largest files and functions (the function-size gate already caps functions at 80 lines); naming and structure of `server/`, `stub-server/` and `companion/`; type coverage (the mypy module list); the test suite (flaky, slow or redundant tests, without dropping a case); build, deploy and CI scripts; dependency review; the README, deploy guide and architecture notes (CLAUDE.md says the architecture is not yet mapped); the repository tree (stale branches, stray files, planning notes); lint, format and licence headers.
**Success Criteria** (what must be TRUE):

  1. A before and after record shows the measured change (lines, modules, largest functions, type coverage, test time) so the benefit is visible, not asserted.
  2. No behaviour change: the golden hashes, the freeze test and the full test suite pass unchanged, and nothing is deleted from a test only to make it pass.
  3. An architecture document describes the real modules, the data flow from the ADS-B sources to the frame, and the deploy path.
  4. Every cleanup is a small, reviewable change with its own check; no change mixes a cleanup with a feature.
  5. The CI gates (lint, types, function size, comment history, coverage floor) are not weakened; where a floor can be raised safely, it is.

**Known items to include** (recorded when found):
- Flaky browser test, seen once on 2026-11-17 on PR #454 (docs and CAD files only, so unrelated to its diff): `companion/test_browser_ux_03.py::test_a_refresh_keeps_every_picture_action_working[chromium]` failed with "expected a swapped-in picture link to open the lightbox" in browser shard 4, and passed on one re-run of the failed jobs. `main` was green on its recent runs. Find the race (probably the test clicking before the swapped-in link is bound) and fix the test or the code; do not skip or quarantine it.
- Databases and persistent state, flagged by the owner on 2026-11-21 as probably the messiest part ("le gros bordel"). Starting inventory from a first look, to be checked in depth: two SQLite databases (`server/history_db.py`: `history.db` with `device_health`, `runway_events`, `poll_cycles`, `wake_epochs`, `meta` and others; `server/fleet_db.py`: the fleet database with users, devices, hardware profiles, co-managers, audit log) plus per-device JSON state files (`device_config.json`, `poll_state.json`, the check-interval experiment file and others) and the nightly backup of `/opt/skypane/state`. Questions for the audit: which store owns which data and is that written down; schema versions and migrations (one mechanism or several); duplicated or contradictory data between the two databases and the JSON files; what is covered by the backup and what is not; connection handling and locking between the poll loop, the companion and the device server; and any leftover tables or columns. The result goes into the architecture document of this phase, and security aspects (access to the files, backup contents) are shared with Phase 66.
**Not in this phase**: new features, the comment-history debt (Phase 59, which follows), and anything that changes the firmware image of the live frame.
**Open decisions** (for discuss-phase): which areas to clean first by value, how much structural change is acceptable before the next milestone, and whether to raise the coverage floor.

**Plans:** 25/25 plans executed
Plans:
- [x] 67-01-PLAN.md - Baseline record and executed-test floor ratchet
- [x] 67-02-PLAN.md - Persistent state map in ARCHITECTURE.md
- [x] 67-03-PLAN.md - Backup drift-guard test and unreferenced leftover constants
- [x] 67-04-PLAN.md - Flaky picture-lightbox browser test fix (CI repetition checkpoint)
- [x] 67-05-PLAN.md - ARCHITECTURE.md claim-by-claim rewrite and CLAUDE.md pointer
- [x] 67-06-PLAN.md - Delete nine zero-reference functions
- [x] 67-07-PLAN.md - Server-side duplicated helpers
- [x] 67-08-PLAN.md - Companion-side duplicated helpers
- [x] 67-09-PLAN.md - Type coverage (mypy list, two annotated modules)
- [x] 67-10-PLAN.md - Function-size gate widened (companion, deploy, scripts)
- [x] 67-11-PLAN.md - README drift fixes and owner decision list
- [x] 67-12-PLAN.md - Owner checkpoint: branches, planning notes, overrides
- [x] 67-24-PLAN.md - Delete functions only tests call, with their tests, after owner review (D-14)
- [x] 67-13-PLAN.md - Module move 1: firmware group with shims
- [x] 67-14-PLAN.md - Module move 2: polling-support group with shims
- [x] 67-15-PLAN.md - Module move 3: pairing group with shims
- [x] 67-17-PLAN.md - Unify the SQLite migration mechanism of fleet.db and history.db (D-12)
- [x] 67-18-PLAN.md - Owner gate: rollback period over, retirement items, read-only checks (D-12)
- [x] 67-19-PLAN.md - Retire the identity mirror (devices.json, byos_state.json) with an owner-run quarantine command
- [x] 67-20-PLAN.md - Retire per-device registry and artwork copies and their merge code
- [x] 67-21-PLAN.md - Retire the legacy-admin session principal (fleet.db schema 5)
- [x] 67-22-PLAN.md - Remove leftovers: META_LAST_POLL_TRIGGER, location helpers, wake_epochs (history schema 2)
- [x] 67-23-PLAN.md - Documentation and owner runbook for the retirement deploy
- [x] 67-25-PLAN.md - SPDX AGPL-3.0-only headers on all Python files plus a CI rule (D-14)
- [x] 67-16-PLAN.md - After record and coverage-floor ratchet (runs last)


## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 48. Fleet Data Model, Roles and Live-Frame Migration | v1.2 | 8/8 | Complete   | 2026-10-29 |
| 49. Per-Hardware OTA Registry | v1.2 | 11/11 | Complete, closed by the owner; OTA-03 device-side bench check carried to Phase 58 | 2026-10-31 |
| 50. Common Image Format | v1.2 | 5/5 | Complete    | 2026-10-30 |
| 51. Per-Device Config, Image and State | v1.2 | 13/13 | Complete    | 2026-10-30 |
| 52. Fleet Poll Cycle, Zones and Request Budget | v1.2 | 7/7 | Complete, merged (#253) and deployed: carried by the Phase 56 deploy of 2026-10-31 (its commit contains #253) and by the later Phase 53 deploys | 2026-10-31 |
| 53. Detection Modes | v1.2 | 12/12 | Complete, closed 2026-11-01; deployed by CI on merge 2026-10-31 20:20 UTC (see 53-VERIFICATION.md) | 2026-11-01 |
| 54. Auth0 Sign-In, Local Roles and Default-Deny Access | v1.2 | 9/9 | Complete, closed by the owner after production tests (2026-10-30 and 2026-10-31); AUTH-03 per-device matrix rows carried to Phase 55 (see 54-HANDOFF.md) | 2026-10-31 |
| 55. Frame Pairing, Admin Console and Reduced User View | v1.2 | 14/14 | Complete: merged and deployed 2026-10-31, verified in code and by the owner in production; real-panel pairing test waits for the second hardware (see 55-HANDOFF.md) | 2026-11-01 |
| 56. Per-Hardware Rendering, Battery Profiles, Health and Credits | v1.2 | 11/11 | Complete, merged (#257) and deployed 2026-10-31; verification passed, two owner follow-ups open (see 56-VERIFICATION.md) | 2026-10-31 |
| 57. Combined Legacy-Frame Firmware Release | v1.2 | 6/6 | Complete: code merged (#391); EE04 bench B1-B9 done with stated limits; `fw-v1.1.0` released and installed on the live frame by the owner; verification passed | 2026-11-15 |
| 58. Second Hardware | v1.2 | 5/5 | Complete, closed by the owner with the battery model provisional (no valid discharge sample; real battery data carried to Phase 64 and SEED-019, v1.3) | 2026-11-15 |
| 59. Comment-History Debt | v1.2 | 9/9 | Complete: 643 hidden history IDs reworded (#682 to #689) and the guard tightened for code and Markdown (#690); see 59-VERIFICATION.md | 2026-11-29 |
| 60. Device Co-Management | v1.2 | 9/9 | Complete: merged (#276, #277, #279, #282) and deployed 2026-11-02; production checks reported done by the owner (see 60-HANDOFF.md) | 2026-11-02 |
| 61. Companion UX and UI Overhaul (Admin and Users) | v1.2 | Complete | Complete (owner validated on the deployed companion, 2026-11-13; follow-up plans 61-100 to 61-129 recorded in the validation ledger) | 2026-11-13 |
| 62. Plane Screen Redesign (giant-lettering design) | v1.2 | 13/13 | Complete | 2026-11-10 |
| 63. Fast CI | v1.2 | 6/6 | Complete: merged (#319, #320, #322); test check median 9.0 min against 27.4 over five green runs, nothing skipped; the large browser files were left unchanged by the owner's decision (63-05) | 2026-11-10 |
| 64. Second Hardware in Production | v1.2 | 15/15 | Complete, closed 2026-11-29 (64-VERIFICATION.md): 9 of 9 criteria closed; criteria 1-6, 8 and 9 validated by observation or owner reports (6 and 9 on 2026-11-16: hold marks on rendered images only; 9 partly by owner decision for rows 2, 9, 10, 11; 5 with the failing update on Phase 58 bench evidence); criterion 7 closed by owner decision, partly measured (busy waits, LED and buttons measured 2026-11-17, repository LED and key values confirmed; full wakes observed from production; battery sense one level only, 2026-11-18, within 0.5 % of a multimeter; ADC enable pin indirect evidence accepted by the owner; battery levels 2 and 3, discharge profile, currents and FP_MIN_REFRESH_SPACING_S not measured); criterion 7 closed by owner decision; battery refinement from fleet telemetry carried to SEED-019 (v1.3); one 59.2 s draw near the 60 s BUSY timeout stays an open observation; 15 summary files on disk; the summaries of plans 64-12, 64-14 and 64-15 are partial (64-12: Task 3 never run; 64-14: failing update not provoked in production; 64-15: some cells open and hold marks not seen on a real frame), so those three plan checkboxes stay unticked | 2026-11-29 |
| 65. Detection Robustness (Runway 3 and Multi-Airport Validation) | v1.2 | 14/14 | Complete, closed 2026-11-18 (PR #470, deployed); verified with open points in `65-VERIFICATION.md`; Orly 06/24 left untested by the owner's decision; battery work moved to SEED-019 (v1.3) | 2026-11-18 |
| 68. Console and Companion Visual Improvements | v1.2 | 36/36 | Complete, closed 2026-11-24: all plans built and deployed (last: #547, #555, #557, #558); CON-01 validated by the owner on the deployed site in English and French; the owner's editor remarks of 2026-11-24 were delivered and deployed on 2026-11-25 (#562 to #566, #568, #569, #574, #575 and the real generic silhouettes); Phase 68.1 follows | 2026-11-24 |
| 68.1. Design System Consistency, Deviations and Improvements (INSERTED) | v1.2 | 22/22 | Complete, closed 2026-11-26: deviations settled, 12 owner-approved proposals built and deployed (PRs #583, #587, #590, #596), owner validated the deployed companion in English and French, Light and Dark, phone and desktop; P01, P05, P13 and P15 refused and carried as v1.3 / v1.4 candidates | 2026-11-26 |
| 70. Private Repository and CI (Free Plan, Self-Hosted or Reduced CI) | v1.2 | 10/11 | Complete for criteria 1 to 4, closed 2026-11-27 (`70-VERIFICATION.md`): manual deploy, signing on the Mac, CI measured and decided (hosted runners while public, the Mac after the switch), inventory handled; criteria 5 and 6 moved to Phase 70.1 | 2026-11-27 |
| 70.1. Private Repository Switch and Post-Switch Verification | v1.4 | - | Moved to milestone v1.4 on 2026-11-27 (SEED-023); not part of v1.2, does not block its close | - |
| 66. Security Audit | v1.2 | 8/8 | Complete | 2026-11-27 |
| 67. Project and Code Optimisation for a Clean, Industrial Result | v1.2 | 25/25 | Complete, closed 2026-11-29 (`67-VERIFICATION.md`): 5 of 5 criteria met; code and CI on `main`; deployed to production on 2026-11-29 with the legacy files quarantined (schema 5); Phase 67.1 (second audit) follows | 2026-11-29 |
| 67.1. Second audit: project tree, code, architecture, bugs | v1.2 | 60/60 | Complete, closed 2026-12-01 (`67.1-VERIFICATION.md`): 4 of 4 criteria met; 95 register rows merged or checked; deployed to production on 2026-12-01 | 2026-12-01 |
| 69. Rear Enclosure for the 7.3 Inch Frame (Design, Print, Fit) | v1.2 | 8/8 | Complete, closed 2026-11-26: parts printed and assembled by the owner and checked (`69-VERIFICATION.md`); Wi-Fi decided from the bare and assembled histories; image reframed to the mat window (PR 614, deployed, owner tested the assembled frame); assembly note and BOM written; hardware improvements go to SEED-022 | 2026-11-26 |

### Phase 67.1: Second audit: project tree, code, architecture, bugs (INSERTED)

**Goal:** A second audit of the project tree, the code, the architecture and the bugs; every accepted finding is fixed in a small reviewable draft pull request, with a measured before and after.
**Requirements**: none (urgent insertion)
**Depends on:** Phase 67
**Plans:** 60 plans

Plans:
- [x] 67.1-01 to 67.1-07 - Baseline, four audits, owner triage
- [x] 67.1-09 to 67.1-59 - One fix pull request per group of register rows (95 rows, all fixed or checked)
- [x] 67.1-60 - Rename and move pull request (#744)
- [x] 67.1-08 - After record, executed-test floor (#745)
