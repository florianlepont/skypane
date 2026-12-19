# Roadmap: SkyPane

## Milestones

- [x] **v1.0 — MVP** — shipped and archived on 2026-09-30 (see the root `.planning/milestones/`).
- [ ] **v1.1 — Battery and Companion!** — Phases 44–47.2, tracked in the root `.planning/ROADMAP.md`. Phase 47.1 is open and is not touched by this roadmap.
- [ ] **v1.2 — Fleet platform** — Phases 48–70, workstream `v1-2`. Phase 70.1 (the private repository switch) moved to this milestone and is carried by Phase 94.
- [ ] **v1.3 — Ready to give** — Phases 71–86, workstream `v1-3`. Phase 85 (global audit) is still open there.
- [ ] **v1.4 — Photo** — Phases 87–94 (this workstream, `v1-4`). A frame can show still pictures instead of planes: the owner's own photos or an artist's collection, rotating at a chosen pace, fitted to the frame's visible window and orientation, without the administrator ever seeing a user's photo. The repository switches to private as the last step.

## Overview

V1.4 adds a second thing a frame can show: still pictures. The quality risk (faces and gradients in six colours) and the safety risk (frames already on testers' walls must not change) come first, so the render pipeline and the frame profile are built side by side before anything else: the render is pinned by tests and reviewed on real glass, and every existing frame becomes a Plane frame with byte-identical output. Storage and privacy follow, because the upload page, the photo cycle and the `/frame-data` text all depend on where photos live and when they are purged. Then the photo cycle on the server (rotation, sleep to the next rotation, the invitation screen), then the companion Photos pages and, in parallel, the artist collection. The getting-started wizard composes every earlier step and comes after them. The repository switches to private last, once no photo artefact can reach it.

The plane path is not touched: photo rendering is a separate path, and the plane golden fixtures stay byte-identical in every phase. No firmware release is expected: orientation, rotation and sleep are all decided by the server within the firmware's existing 24 h sleep limit.

There is no new server or companion runtime dependency (Pillow only; HEIC is converted on the phone or refused). The artist's images are never committed to the repository.

Research: `.planning/workstreams/v1-4/research/SUMMARY.md` (with `STACK.md`, `FEATURES.md`, `ARCHITECTURE.md`, `PITFALLS.md`).

## Owner decisions (2026-12-18)

These are fixed for the milestone; they are not reopened at discuss-phase.

- **Sources**: own photos and one artist collection (Atelier Jacqueline Suzanne) only; one source per frame, never mixed. No public-domain sets, no short messages, no power-saving mode in this milestone.
- **Profile**: Photo, Plane or Both, set by an administrator at preparation; only Both frames switch mode, and Both is reserved for early testers. Existing frames become Plane frames.
- **Photos**: 50 per frame, reduced and recompressed, the original never kept. Photos are never in the nightly backup (PRIV-04); a lost server means users upload again.
- **HEIC**: converted to JPEG on the phone, or refused with a clear message in English and French; no server-side HEIC codec (HEIC-01 is a future requirement).
- **Orientation**: photo mode only; the plane screen and the firmware's own screens keep their native orientation.
- **Order**: the repository switch to private (SEED-023, Phase 70.1 moved from v1.2) is the last step.

The other open decisions listed in the research summary (sleep precedence, daily boundary hour and per-frame offset, invitation-screen cadence, result band on rotated frames, credit on the glass, stored master size, dithering palette) are settled at the discuss step of the phase they belong to; each phase below names its own.

## Mockups before code

Every phase marked **UI hint: yes** (companion pages, Console, on-panel screens) follows the owner's rule: mockups are shown as images and approved before code, through `/gsd-ui-phase`, and use the companion design system (`Skill("sketch-findings-skypane")`).

## Phases

**Phase Numbering:**

- Integer phases are planned milestone work, continuing from v1.3 (last Phase 86).
- Decimal phases are urgent insertions created only when needed.

- [x] **Phase 87: Photo Rendering Pipeline** - A photo becomes a clean, panel-sized, metadata-free image that fills the frame's visible window in six colours on both panel sizes, through a path separate from the plane render.
- [ ] **Phase 88: Frame Profile and Mode** - An administrator gives each frame a profile (Photo, Plane or Both) in the Console, and every existing frame stays a Plane frame with nothing changed on the wall.
- [ ] **Phase 89: Photo Storage, Upload Endpoint and Privacy** - Photos are stored per frame within a hardened 50-photo quota, seen only by the frame's owner and co-managers, truly removed on every deletion path, kept out of backups, and described in `/frame-data` and `COMPLIANCE.md`.
- [ ] **Phase 90: Photo Cycle, Rotation and Sleep** - A photo frame shows its next photo at each rotation, sleeps until then, shows an invitation screen when it has no photo, and is never reported missing while it sleeps.
- [ ] **Phase 91: Companion Photos Pages** - The owner or a co-manager uploads, lists, deletes and crops photos from a phone or a computer with a true 6-colour preview, and sets mode, rotation, order and orientation in the frame's settings.
- [ ] **Phase 92: Artist Collection** - A frame can show the Atelier Jacqueline Suzanne collection instead of its own photos, credited in the companion, stored only on the server and withdrawable by an administrator.
- [ ] **Phase 93: Getting-Started Wizard Photo Path** - A person who receives a Photo or Both frame goes from the box to the first photo, choosing planes or photos when the frame allows both.
- [ ] **Phase 94: Private Repository Switch** - The repository becomes private, with the production deploy and the firmware signing still under the owner's control and everything the owner and the sessions rely on still working.

## Phase Details

### Phase 87: Photo Rendering Pipeline

**Goal**: Any accepted photo is turned into a clean, panel-sized image with no metadata, then into a six-colour panel image that fills the frame's calibrated visible window on both panel sizes, through a render path that shares nothing that could change the plane screen.
**Depends on**: Nothing in v1.4 (server only). Runs alongside Phase 88.
**Requirements**: PHOTO-03, FIT-01, FIT-03, FIT-04
**Success Criteria** (what must be TRUE):

  1. A JPEG, PNG or WebP with any EXIF orientation comes out upright, reduced to the stored size and recompressed, and the stored copy carries no EXIF, GPS, ICC comment or other metadata field; the original bytes are never written to disk.
  2. A photo rendered for a 13.3" (1200×1600) and a 7.3" (800×480) frame fills that frame's calibrated visible window with no band of white inside the mat, for portrait and landscape photos, and in each of the four orientations the render supports.
  3. The owner reviews a fixed test set that includes skin tones on a real panel and approves the pre-processing (contrast and saturation) and dithering choice before the render parameters are frozen; the chosen parameters are pinned by golden tests.
  4. The plane golden fixtures and `stub-server/test_measured_fields_freeze.py` are byte-identical before and after the phase, the photo modules import nothing from the plane renderer, and a CI guard refuses photo or artist image files committed outside the synthetic test fixtures.

**Open decisions** (settled at discuss-phase): the stored master size (1600 px or about 2000 px long side); the dithering palette (the existing on-glass-adjusted palette or a measured one) and kernel, after the skin-tone trial; whether a render on VPS-1 is fast enough for the fleet deadline or needs pre-rendering.
**Must not break**: plane golden fixtures, `stub-server/test_measured_fields_freeze.py`, the illustration upload path.
**Research**: on-glass skin-tone trial needed.
**Plans**: 10 plans (7 waves)
- [x] 87-01-PLAN.md — Ingest: allow-list, pixel cap, upright, sRGB, 1600 px JPEG with no metadata
- [x] 87-02-PLAN.md — Geometry, photo-only palette and kernels, natural tone pre-processing
- [x] 87-03-PLAN.md — CI guard refusing image files outside a reviewed baseline
- [x] 87-04-PLAN.md — Photo render filling the visible window; import isolation tests
- [x] 87-05-PLAN.md — Trial tool part 1: six-ink chart and palette extraction
- [x] 87-06-PLAN.md — Trial tool part 2: contact sheets and bench
- [x] 87-07-PLAN.md — On glass 1: inks shown on both frames, measured palette (owner)
- [x] 87-08-PLAN.md — On glass 2: palette approval, owner photos, round 1 palette x kernel (owner)
- [x] 87-09-PLAN.md — On glass 3: round 2 tone/saturation, full review, written approval (owner)
- [x] 87-10-PLAN.md — Restore frames, clean trial traces, freeze parameters, golden hashes

### Phase 88: Frame Profile and Mode

**Goal**: Each frame has a profile chosen by an administrator, Photo, Plane or Both, that decides which modes it can show; existing frames become Plane frames and nothing changes on their walls.
**Depends on**: Nothing in v1.4 (it uses the v1.3 Console preparation flow and frame page). Runs alongside Phase 87.
**Requirements**: PROF-01, PROF-02, PROF-04
**Success Criteria** (what must be TRUE):

  1. An administrator chooses a frame's profile when preparing it in the Console and changes it later from the frame's Console page; each change appears in the audit log.
  2. Every frame that existed before the deploy is a Plane frame, its panel image is byte-identical to before, and its owner sees no new control; the Both profile is labelled in the Console as reserved for early testers.
  3. The owner and co-managers of a Photo or a Plane frame see no mode switch anywhere, and the server refuses a mode change for those frames even when the request is forged.
  4. Plane-only settings (place, style, colours) are hidden for a Photo frame, and a Photo frame is not polled for ADS-B traffic.

**Open decisions** (settled at discuss-phase): where the profile is stored (`fleet.db` meta key, per the research) and where the mode is stored (`device_config.json`); what a Plane frame's owner sees if the profile is changed to Photo before any photo exists.
**Must not break**: the Console Prepare flow, the route x role x owner matrix, byte-identical plane renders for existing config fixtures.
**Research**: standard patterns (existing `meta` keys and the `device_config` normaliser).
**Plans**: 10 plans (5 waves)

- [x] 88-01-PLAN.md — wave 1: Build the frame profile foundation every other plan of this phase reads: the stdlib-only server module
- [x] 88-02-PLAN.md — wave 2: The server half of choosing a profile at preparation (D-01, D-03) and its Activity wording: `prepare_commit` learns an
- [x] 88-03-PLAN.md — wave 2: The server side of changing a profile later from the Console (D-01, D-09): an admin-only, CSRF, audited POST route,
- [x] 88-04-PLAN.md — wave 4: Draw the profile on the Console frame page as the owner approved it (D-10, UI-SPEC "Owner review amendments" A, which
- [x] 88-05-PLAN.md — wave 2: Stop polling ADS-B for frames that show photos and keep their last panel image (D-05): the fleet loop holds photo
- [x] 88-06-PLAN.md — wave 2: Hide and close the plane-only parts of the companion for a frame that shows photos (D-06, D-08): one server-side gate
- [x] 88-07-PLAN.md — wave 3: Give the owner of a Photo frame a Home that looks like their usual Home with the flight card shown empty (D-07 as
- [x] 88-08-PLAN.md — wave 5: Record the new state and the new UI patterns where the project keeps them, and run the phase gate: the persistent-state
- [x] 88-09-PLAN.md — wave 3: Let an administrator choose the frame's profile when preparing it (D-01, D-02, D-03): a required native select in
- [x] 88-10-PLAN.md — wave 4: Close the last gap of D-02 at the server boundary: after plan 09 the Prepare route always sends a profile, so
**UI hint**: yes

### Phase 89: Photo Storage, Upload Endpoint and Privacy

**Goal**: Photos live in each frame's own storage within a hardened 50-photo quota, only the frame's owner and co-managers can reach them, every deletion path really removes them, they never enter a backup, and the privacy record says so in English and French.
**Depends on**: Phase 87 (ingest), Phase 88 (profile).
**Requirements**: PHOTO-02, PHOTO-05, PRIV-01, PRIV-02, PRIV-03, PRIV-04, PRIV-05
**Success Criteria** (what must be TRUE):

  1. The upload endpoint accepts a photo from the frame's owner or a co-manager, refuses the 51st photo with a clear message in English and French, and refuses oversized files, decompression bombs, polyglots and files that are not the image they claim to be; the client's file name is never used, and repeated uploads are rate-limited.
  2. An administrator, signed in, gets no photo, no thumbnail, no Console page, no gallery copy and no log line showing a photo for any frame; the access-matrix tests prove each photo route answers only to members of that frame.
  3. Deleting a photo removes its stored copy and every render made from it; deleting an account, reassigning, retiring or resetting a frame removes all its photos (a walk of the state root after each path finds nothing left).
  4. The nightly backup contains no photo and no photo render, and its size is unchanged after the release.
  5. `/frame-data` and `COMPLIANCE.md` state, in English and French, where photos are stored, who sees them, how they are deleted and that they are not backed up.

**Open decisions** (settled at discuss-phase): the server-wide free-disk ceiling; the upload rate limit; the Caddy `/img/` log filter.
**Must not break**: the backup's existing scope and 14-day ageing, the account deletion of Phase 86, the route x role x owner matrix.
**Research**: standard patterns (`move_aside` / `discard_aside`, access-matrix tests).
**Plans**: TBD

### Phase 90: Photo Cycle, Rotation and Sleep

**Goal**: A frame in photo mode shows its next photo at each rotation, sleeps until the next one within the firmware's 24 h limit while every existing sleep rule still applies, shows an invitation screen when it has no photo, and never looks missing to the administrator while it sleeps.
**Depends on**: Phase 87 (render), Phase 88 (profile), Phase 89 (storage). Its production deploy follows the close of v1.3's battery work on the shared sleep policy.
**Requirements**: ROT-02, ROT-03, ROT-04, EMPTY-01, ORI-02
**Success Criteria** (what must be TRUE):

  1. A photo frame changes photo at the rotation boundary (daily by default), in random order without repeats until every photo was shown, or in upload order, and a photo added or deleted mid-cycle is handled without a repeat or a gap.
  2. A photo frame sleeps until its next rotation (never beyond 24 h), while quiet hours, display off, low battery and the fast check-in window after a visit or an action still take precedence; a server test covers each combination and the 24 h bound.
  3. A frame set to "my photos" with no photo shows the "Ajoutez vos photos" invitation screen with a QR code to the upload page, in the frame-screens style, on both panel sizes.
  4. Admin health views (Fleet, Diagnostics, beta telemetry) show a photo frame that sleeps until its next rotation as on schedule, not missing.
  5. The plane screen and the screens the firmware draws keep their native orientation whatever a frame's photo orientation is, and no firmware change is needed.

**Open decisions** (settled at discuss-phase): where the rotation sleep sits in the sleep precedence (research recommends compose, then clamp last); the daily boundary hour and per-frame offset; the invitation-screen cadence; whether the result band is made orientation-aware.
**Must not break**: the plane poll cycle and its timing, `stub-server/test_measured_fields_freeze.py`, the Phase 83 fast check-in window, the firmware's `FP_SLEEP_S_MAX`.
**Research**: deeper research needed (RTC drift over 24 h deep sleep, sleep-policy composition).
**Plans**: TBD
**UI hint**: yes

### Phase 91: Companion Photos Pages

**Goal**: The owner or a co-manager manages a frame's photos from a phone or a computer, adjusts each photo's crop against a true preview of what the frame will show, and sets mode, rotation, order and orientation in the frame's settings.
**Depends on**: Phase 89 (upload endpoint, storage), Phase 90 (cycle and schedule).
**Requirements**: PHOTO-01, PHOTO-04, FIT-02, ORI-01, ROT-01, PROF-03
**Success Criteria** (what must be TRUE):

  1. From an iPhone, an Android phone and a computer, the owner or a co-manager uploads JPEG, PNG and WebP photos; an iPhone photo arrives as JPEG or is refused with a clear message in English and French.
  2. The owner or a co-manager sees the frame's photos as a list and deletes any of them; the deleted photo no longer appears and never comes back on the frame.
  3. For each photo the owner or a co-manager moves and adjusts the crop and sees a 6-colour preview produced by the same render the frame receives, before saving.
  4. In the frame's settings the owner or a co-manager sets the rotation (every hour, 6 h, 12 h or daily), the order and the orientation (portrait, landscape, upside down); photos and the crop follow the new orientation on the frame without a firmware change.
  5. The owner or a co-manager of a Both frame switches it between planes and photos in its settings, and the frame shows the new mode at its next check-in; every new string exists in English and French.

**Open decisions** (settled at discuss-phase): client-side downscaling before upload; reordering in upload order; where the photo entry sits in the navigation and on Home.
**Must not break**: the plane settings pages, Phase 77's wizard, the personal pages' phone layout, the no-script behaviour of pages that do not need scripts.
**Research**: real-device check (iOS Safari HEIC-to-JPEG with `accept`).
**Plans**: TBD
**UI hint**: yes

### Phase 92: Artist Collection

**Goal**: A frame can show the Atelier Jacqueline Suzanne collection instead of its own photos, with the artist credited in the companion, the images kept only on the server with their agreement on record, and an administrator able to withdraw any image or the whole collection.
**Depends on**: Phase 90 (cycle). Can run alongside Phase 91. Entry gate: the written agreement with the artist is on file before the collection is served in production.
**Requirements**: ART-01, ART-02, ART-03, ART-04
**Success Criteria** (what must be TRUE):

  1. Per frame, the owner or a co-manager chooses the photo source, "my photos" or the artist collection; the frame shows only that source, never both.
  2. The collection's images exist only under the server's state root, each recorded with its credit and the reference of the written agreement; the repository, CI artifacts and `.planning/` contain none of them.
  3. The artist is credited, in English and French, where the collection is chosen in the companion.
  4. An administrator withdraws one image or the whole collection; its files and renders are removed and each frame that showed it moves to the next image or to the invitation screen at its next check-in.

**Open decisions** (settled at discuss-phase): whether the credit is also drawn on the glass; the import and withdrawal command line; the artist's on-glass approval as exit criterion.
**Must not break**: the "my photos" source and its privacy rules, the image-file CI guard.
**Research**: the agreement's legal scope (cropping, resizing, dithering, territory, duration, credit, withdrawal) is an owner and counsel matter, not engineering research.
**Plans**: TBD
**UI hint**: yes

### Phase 93: Getting-Started Wizard Photo Path

**Goal**: A person who receives a Photo or Both frame goes from the box to the first photo with a phone only, and a Plane frame's wizard is unchanged.
**Depends on**: Phase 88 (profile), Phase 91 (upload and settings), Phase 92 (collection choice); v1.3 Phase 77 (wizard).
**Requirements**: WIZ-01, WIZ-02
**Success Criteria** (what must be TRUE):

  1. For a Both frame the wizard asks "Planes or photos?"; choosing photos skips the place step and leads to uploading photos or choosing the artist collection, then to the first photo on the frame.
  2. For a Photo frame the wizard goes straight to the photo path, with no place, style or colour step.
  3. For a Plane frame the wizard is the Phase 77 wizard step for step, and a wizard already finished on any frame is never re-opened.

**Open decisions** (settled at discuss-phase): the step bar labels for each path; where the photo path ends when the person has no photo yet.
**Must not break**: Phase 77's first-claim rule and the plane wizard.
**Research**: standard patterns (existing wizard step registry).
**Plans**: TBD
**UI hint**: yes

### Phase 94: Private Repository Switch

**Goal**: The repository becomes private as the last step of v1.4, with the production deploy and the firmware signing still under the owner's explicit control, nothing sensitive left from its public period, and everything the owner and the sessions rely on still working.
**Depends on**: Phases 87–93 (no photo work left to land in public); v1.2 Phase 70 (private-repository pipeline, ready and measured).
**Requirements**: PRV-01, PRV-03
**Success Criteria** (what must be TRUE):

  1. Before the visibility changes, the owner sees proof on the owner's GitHub plan that the reviewer-gated production deploy and the firmware signing keep working on a private repository.
  2. What was public since Phase 70 is inventoried again (secrets scan, image inventory including photo and artist files, CI artifacts, history), and each sensitive item is rotated, removed or recorded with the owner's decision.
  3. The repository is private, and after the switch a production deploy, a firmware build and signing, CI, and the sessions' access to the repository all work.

**Open decisions** (settled at discuss-phase): the date of the switch; the CI plan on the owner's GitHub plan (hosted, self-hosted or reduced), re-checked against Phase 70's measurements.
**Must not break**: the reviewer-gated production deploy, firmware signing, `firmware.yml` host tests.
**Research**: the pre-flip gate of SEED-023, re-run at that date.
**Plans**: TBD

## Progress

**Execution Order:**
Phases 87 and 88 may start together. Phase 89 follows 87 and 88. Phase 90 follows 89, with its production deploy after v1.3's battery work on the shared sleep policy. Phases 91 and 92 follow 90 and may run together (92's production serving waits for the signed artist agreement). Phase 93 follows 91 and 92. Phase 94 comes last.

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 87. Photo Rendering Pipeline | v1.4 | 10/10 | Complete | 2026-12-19 |
| 88. Frame Profile and Mode | v1.4 | 10/10 | Executed, verifying | - |
| 89. Photo Storage, Upload Endpoint and Privacy | v1.4 | 0/TBD | Not started | - |
| 90. Photo Cycle, Rotation and Sleep | v1.4 | 0/TBD | Not started | - |
| 91. Companion Photos Pages | v1.4 | 0/TBD | Not started | - |
| 92. Artist Collection | v1.4 | 0/TBD | Not started | - |
| 93. Getting-Started Wizard Photo Path | v1.4 | 0/TBD | Not started | - |
| 94. Private Repository Switch | v1.4 | 0/TBD | Not started | - |
