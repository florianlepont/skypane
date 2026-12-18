# Roadmap: SkyPane

## Milestones

- [x] **v1.0 — MVP** — shipped and archived on 2026-09-30 (see the root `.planning/milestones/`).
- [ ] **v1.1 — Battery and Companion!** — Phases 44–47.2, tracked in the root `.planning/ROADMAP.md`. Phase 47.1 (wake-energy instrumentation and the baseline of the live frame) is open and is not touched by this roadmap.
- [ ] **v1.2 — Fleet platform** — Phases 48–70, workstream `v1-2`. Phase 67.1 (second audit) is still to come there; Phase 70.1 belongs to v1.4.
- [ ] **v1.3 — Ready to give** — Phases 71–85 (this workstream, `v1-3`; Phase 78 moved to v1.5). A frame can be prepared, handed to a relative and run in another home: update policy, remote diagnostics, Wi-Fi setup without a cable, a getting-started wizard, frame preparation from the admin console, beta-tester telemetry and feedback, and a closing audit before the frames leave.
- [ ] **v1.4 — Photo** — opened 2026-12-18, Phases 87–94, workstream `v1-4` (SEED-013 items 1, 2, 3 and 5, SEED-023; SEED-016 moved out).

## Overview

V1.3 turns frames that only the owner can set up into frames that relatives can receive. Server and companion changes deploy at once; firmware reaches the frames only over the air, in homes the owner cannot visit. So the order is: the server halves first (battery history retention, diagnostics reception and the privacy disclosure), then the fleet-aware update policy as the safety net, then two firmware releases with one risk class each (observability first, Wi-Fi setup second), then the wizard that composes the real hand-over journey, and battery validation last because it needs fleet data and the owner's bench time. Frame preparation from the admin console is an independent track that runs alongside the server phases.

There is no new server or companion runtime dependency. The only new vendored library is Project Nayuki `qrcodegen` (MIT), for the on-panel setup QR and the identity label. ESP-IDF stays on 5.3.1 for this milestone.

Research: `.planning/workstreams/v1-3/research/SUMMARY.md` (with `STACK.md`, `FEATURES.md`, `ARCHITECTURE.md`, `PITFALLS.md`).

## Owner decisions (2026-11-29)

These are fixed for the milestone; they are not reopened at discuss-phase.

- **Updates are automatic for every frame, the live one included** (UPD-01). The safety net is an administrator-promoted "recommended" release per hardware type (automatic frames follow only that release), a pause switch per release and type, and a breaker that pauses a release on its own after early failures. No staged rollout, no test groups, no soak delay before automatic offers (SOAK-01 is v2).
- **Two firmware releases, observability first.** Phase 75 carries only observability; Phase 76 carries only Wi-Fi setup. Each release runs on the owner's EE04 first, then on the live frame, and is promoted to recommended only after that.
- **Frame preparation (flashing, provisioning, registration) is done from the admin console** (TOOL-01 to TOOL-08). The earlier research had deferred browser flashing and proposed a script on the owner's machine; whether flashing over USB from the browser is feasible is the first research question of Phase 74.
- Settled by the requirements: a per-session setup passphrase shown on the panel (WIFI-01); a label with no secret and no pairing code (TOOL-05); telemetry carries the Wi-Fi channel and reason code, never an SSID, BSSID or location (DIAG-02); a critical release never overrides the low-battery rule or quiet hours (UPD-04); a new network is committed only after one successful check-in (WIFI-02); the battery profile stays per hardware type (per-frame screen calibration CAL-01 is Phase 74.2); export tokens scoped to frames or types are v2 (TOK-01).

The other open decisions listed in the research summary are settled at the discuss step of the phase they belong to; each phase below names its own.

## Phase 47.1 coordination (v1.1, open)

Phase 47.1 measures the live frame's wake energy on the live VPS: an owner-gated instrumentation release, then a baseline window of at least 14 days at one interval (plans 47.1-08 and 47.1-09). This milestone must not modify, block or disturb it. The rules are those of the v1.2 roadmap's Phase 47 coordination, adapted:

- **May proceed now** (no production effect): all design, code, tests and CI work in Phases 71–78, bench work on the EE04 or a spare board, and the owner's reference measurements on non-live units.
- **Must wait until the Phase 47.1 baseline window is recorded (47.1-09), or until the owner explicitly releases it:**
  - Any production deploy that changes the live frame's poll responses, offers, wake cadence, stored telemetry or battery history: Phases 71 (the prune and roll-up of the live frame's history), 72 (`X-Diag` handling on the display path) and 73 (the update policy) ship to production only after this gate. Companion-only deploys of other phases may go earlier if the owner allows it. `stub-server/test_measured_fields_freeze.py` is the guard that a deploy cannot change what Phase 47.1 measures; it is amended only with the owner's agreement, as 47.1-03 did.
  - Any v1.3 firmware on the live frame (Phases 75 and 76). No firmware change reaches the live frame before this gate, and never before the same release has run on the owner's EE04.
  - The full discharge of the live frame's new pack (BAT-06, Phase 78), which must not overlap the baseline window. Phase 47.2's WAKE-04 waits for the same pack's discharge data, so it is one physical run, recorded once and referenced by both.
- Every deploy before then, if the owner allows it, must run the previous release correctly on post-migration state (forward-only, expand-only).
- Every phase keeps `stub-server/test_measured_fields_freeze.py` and every golden hash of the legacy render green.

**v1.2 Phase 67.1 (second audit)** is still to come in its own workstream. A v1.3 phase that edits files a 67.1 fix touches is sequenced after that fix, not run at the same time.

## Phases

**Phase Numbering:**

- Integer phases are planned milestone work, continuing from v1.2 (Phase 70). Phase 70.1 belongs to v1.4 and is not used here.
- Decimal phases are urgent insertions created only when needed.

- [x] **Phase 71: Battery History Retention and Fleet Read-Out** - Every frame's battery history, the live one included, is bounded, archived before a wipe and readable for the whole fleet from a recorded clean date. (completed 2026-12-08)
- [x] **Phase 72: Diagnostics Server and Privacy Disclosure** - The server accepts and shows a frame's health report, and owners can read what a frame reports and who sees it, before any frame sends it.
- [x] **Phase 73: Fleet-Aware Update Policy and Release Safety** - Frames update automatically, while an administrator keeps a recommended pointer, a pause, a critical override and a breaker, with several frames of one type handled correctly. (completed 2026-12-06)
- [x] **Phase 74: Frame Preparation from the Admin Console** - An administrator flashes, provisions, registers and labels a new frame from the console in one guided flow, with no secret leaked and the live frame refused. (completed 2026-12-11)
- [x] **Phase 74.1: Frame Preparation Self-Test and Live Flashing Detail** (INSERTED) - After a frame is written, the page shows a live progress bar with the name of each stage, then a fourth step reads a self-test the frame reports over USB. (completed 2026-12-14, verified 2026-12-16; the EE02 self-test is host-tested only)
- [x] **Phase 74.2: Per-Frame Screen Calibration** (INSERTED) - Each frame keeps its own visible window behind its mat, set from a calibration screen during preparation and adjustable from the console, so text is never cut by the mat. (completed 2026-12-14)
- [x] **Phase 75: Firmware Release 1 (Frame Observability)** - Each frame reports crash cause, memory, Wi-Fi failures, failed wakes and panel faults, at a measured energy cost, in the first release through the new policy.
- [x] **Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable)** - Someone with only a phone puts a frame on their network, and a frame that loses its network neither drains its battery nor forgets the network that worked. (completed 2026-12-16; the HORS LIGNE screen fix ships in fw-v1.2.9)
- [x] **Phase 77: Getting-Started Wizard and Gift Frames** - A person who receives a frame goes from the box to the first plane with a phone only: a welcome QR code on the frame, email of the account the administrator invited, switch on, Wi-Fi, place, look, first image; the first invited person to sign in from that code owns the frame. (completed 2026-12-18)
- [ ] **Phase 78: Battery Reference and Validation per Hardware Type** (MOVED to v1.5 by the owner on 2026-12-16, with field battery data from the frames' telemetry; see SEED-019) - The percentage each owner sees rests on measured references per type and on a full discharge of the live frame's new pack, with no curve change without the owner's sign-off.
- [x] **Phase 79: Flat Console (Sidebar Layout)** - The administrator Console is flatter and denser on desktop (sidebar, rows and key-value sections instead of tiles, 14px text), while the personal pages and the phone layout stay exactly as they are.
- [x] **Phase 80: One Kind of Frame (Live Frame Unification)** - The historical live frame becomes a normal frame (state in `devices/<id>/`, retirable, removable, polled and rendered like every other), and reassigning any frame keeps its data; every special case that becomes dead is deleted.
- [x] **Phase 81: Server-Level Metrics Store (System View Describes the Server)** - The poll writes server-level counters (route-directory requests, identification outcomes, source comparison, unresolved prefixes) into one database at the state root, and the Console System view reads only that, so it no longer depends on one frame's database.
- [x] **Phase 82: Flat Console on Phone** - Below 960px the administrator Console takes the flat look of the desktop Console (white page, flat rows, text tabs, 6px controls) while keeping the current floating navigation pill; the personal pages and the desktop Console stay unchanged. (completed 2026-12-15)
- [x] **Phase 83: Faster Frame Check-Ins** - A frame reacts within seconds while someone is looking at it (15 s for 10 minutes after a visit or an action), says plainly when it is slow on purpose (display off, quiet hours, battery), and stops waiting hours after a network failure (backoff capped at 1 hour). (completed 2026-12-16; the backoff cap reaches frames with fw-v1.2.9)
- [x] **Phase 84: Beta Telemetry and Tester Feedback** - Once the beta frames are in their homes, the owner reads in one place how each frame is doing (check-ins, battery, crashes, Wi-Fi, updates, display) and what each tester says, sent from the personal app in a few taps, in English and French, inside the privacy record. (added 2026-12-16 at the owner's request; completed 2026-12-17)
- [x] **Phase 86: Account and Data** - A person changes their password and e-mail address and deletes their account and personal data from the personal app in two taps, and the administrator does the same from the Console even when the person owns a frame: the frames go to Retired emptied, places and the sign-in identity are erased, and the audit log keeps the trace without the address. (added 2026-12-16 at the owner's request, before the beta; password and address change added the same evening; completed 2026-12-17)
- [x] **Phase 85: Global Audit Before Delivery** - The whole product is audited one last time (UX, UI, security, code quality and tidiness, docs and tests) before or just after the frames are delivered, and every finding is fixed or recorded with the owner's decision. (added 2026-12-16 at the owner's request; the last phase of v1.3; completed 2026-12-18)

## Phase Details

### Phase 71: Battery History Retention and Fleet Read-Out

**Goal**: The battery history of every frame, the live one included, stays within a set size, survives a frame being removed or re-activated, and can be read out by an administrator for the whole fleet from a recorded clean starting date.
**Depends on**: Nothing in v1.3 (server only). Can run alongside Phases 72 and 74; Phases 71 and 72 both add `history.db` schema steps, so their migrations are ordered one after the other. Its production deploy waits for the Phase 47.1 gate, because it prunes and rolls up the live frame's history.
**Requirements**: BAT-01, BAT-02, BAT-03
**Success Criteria** (what must be TRUE):

  1. Each frame's `device_health` keeps raw rows for the window the owner chose (at least one full discharge and the whole Phase 47.1 baseline window) and an hourly roll-up beyond it; the live frame's history at the state root is rolled up and pruned like every `devices/<id>/` frame, and no hour of readings disappears in the prune.
  2. Re-activating or removing a frame first archives its history (the archive exists, is covered by the nightly backup and the action is in the audit log) and only then wipes it; this holds for the live frame's layout and for a `devices/<id>/` frame.
  3. An administrator can list the frames with their hardware type and export the battery history of one frame, one hardware type or a date range, paged or streamed, and gets every row exactly once beyond the old 100,000-row cap.
  4. The clean cut-off date of the live frame's battery history (rows before the PR #691 fix mixed two frames) is recorded with the owner's approval from the `server/repair_live_battery_history.py` report, and the read-out can start from that date.

**Open decisions** (settled at discuss-phase): the raw-retention window; when and where pruning runs (batched nightly job, incremental vacuum); archive format, location and backup coverage; the cut-off date itself (owner, from the repair report).
**Not in this phase**: export tokens scoped to frames or hardware types (TOK-01, v2); any change to a displayed battery curve.
**Must not break**: `stub-server/test_measured_fields_freeze.py`, the live frame's battery display, and the rows the Phase 47.1 baseline reads.
**Research**: standard patterns (stdlib `sqlite3` roll-ups, `VACUUM INTO`, the existing `poll_cycles` pruning).
**Plans:** 11/10 plans complete (4 waves)

Plans:
- [x] 71-01-PLAN.md — Tracer: history.db step 2 (`device_health_hourly`), roll-up core, one-frame admin read-out route; roll-up correctness; schema contract (wave 1)
- [x] 71-02-PLAN.md — Clean cut-off date: repair report dates, `--record-clean-since` with audit, `fleet.db` meta reader, runbook (wave 1)
- [x] 71-03-PLAN.md — Nightly job complete: live gate on the cut-off, every frame file, horizon cases, CLI and dry run, conversion, reclaim, concurrency and scale (wave 2)
- [x] 71-04-PLAN.md — Archive before wipe: `history_archive`, reactivate/reassign/remove through `fleet_ops` and `fleet_cli`, backup `history-archive/` (wave 2)
- [x] 71-05-PLAN.md — Read-out complete: frame list, frame/type/date filters, exactly once beyond 100,000 rows, live clean start, audit of reads (wave 2)
- [x] 71-06-PLAN.md — Readers unchanged after a prune: daily averages merge, retention guard, docs (wave 2)
- [x] 71-07-PLAN.md — Console: archive refusal message and Activity labels, EN/FR (wave 3)
- [x] 71-08-PLAN.md — Console: System "Battery history" tile and block, Battery page link, browser and real-device check (wave 3)
- [x] 71-09-PLAN.md — systemd unit and timer (not auto-enabled), `activate.sh`, README, ARCHITECTURE, mypy list (wave 3)
- [x] 71-10-PLAN.md — Production after the Phase 47.1 gate: owner records the cut-off, dry run on the VPS, owner enables the timer, BATTERY-MODEL record (wave 4, checkpoints)

### Phase 72: Diagnostics Server and Privacy Disclosure

**Goal**: The server is ready to receive and show what a frame reports about its own health, and every owner can read in plain words what a frame reports and who sees it, before any frame sends it and before any frame leaves the owner's home.
**Depends on**: Nothing in v1.3 (server and companion only). Can run alongside Phases 71 and 74. It comes before Phase 73 and does not overlap it in time, because both edit the display path of `stub-server/byos_server.py`. Its production deploy waits for the Phase 47.1 gate.
**Requirements**: DIAG-01, DIAG-03, DIAG-04
**Success Criteria** (what must be TRUE):

  1. A display request carrying a valid `X-Diag` header has its fields stored for that frame; a header that is too long, malformed or carries a field outside the allow-list (an SSID, for example) is dropped and counted, and that wake's `X-Wake-Stats` is still stored exactly as before.
  2. An administrator sees a diagnostics card for each frame: crash cause, free-heap high-water marks, Wi-Fi disconnect reason and channel, recent failed wakes and panel fault codes, or "not reported by this firmware" for a frame that does not send the header yet.
  3. Owners and co-managers see a plain-language state of their frame, in English and French, with no raw codes and no administrator concept.
  4. A page "what your frame reports and who sees it" in English and French and a `COMPLIANCE.md` section list every reported field, how long it is kept and who sees it, state that no SSID, BSSID, password or location is ever sent, and are published before any frame leaves the owner's home.

**Open decisions** (settled at discuss-phase): the field allow-list and byte bound of `X-Diag`; how long diagnostics are kept; whether the disclosure page is public or behind sign-in; the owner's legal reading (CNIL or equivalent guidance on telemetry about other households) before the first frame leaves home (research summary, open decision 16).
**Must not break**: `X-Wake-Stats` v=1 parsing, `stub-server/test_measured_fields_freeze.py`, golden hashes, the route x role x owner matrix.
**Research**: standard patterns.
**Plans:** 8/8 plans complete (6 waves)

Plans:
- [x] 72-01-PLAN.md — Tracer: strict `X-Diag` parser and field table, history.db step 3, `record_device_health(diag_header=)`, one-argument byos change, compiled C formatter agreement test, dropped-header counter (wave 1)
- [x] 72-02-PLAN.md — Crash and failed-wake events, readers, reset-reason and Wi-Fi-reason code tables, previous-release compatibility proofs, device-server freeze proofs (wave 2)
- [x] 72-03-PLAN.md — 90-day prune of diagnostic columns and events inside the nightly maintenance job, after the Phase 71 roll-up (wave 2)
- [x] 72-04-PLAN.md — Admin Diagnostics block on the Fleet frame page, EN/FR, "Not reported by this firmware" (wave 3)
- [x] 72-05-PLAN.md — Plain-language state on Home for owners and co-managers, leakage test over every non-admin page (wave 4)
- [x] 72-06-PLAN.md — `/frame-data` disclosure page behind sign-in (EN/FR), Account link, `COMPLIANCE.md` section drafted for the owner's review (wave 5)
- [x] 72-07-PLAN.md — ARCHITECTURE.md, deploy runbook, mypy list, rollout and no-deploy note (wave 6)
- [x] 72-08-PLAN.md — Caddy device access log filter: `X-Diag` and `X-Wake-Stats` removed from the logged headers (wave 2)

**UI hint**: yes

### Phase 73: Fleet-Aware Update Policy and Release Safety

**Goal**: Every frame updates itself automatically, as the owner decided, and an administrator keeps the brakes: a recommended release per hardware type, a pause switch, a critical override and a breaker that stops a bad release on its own, with several frames of one type handled correctly.
**Depends on**: Phase 72 (shared display path in `stub-server/byos_server.py`). It is the safety net for Phases 75 and 76, which are the first releases to travel through it. Its production deploy waits for the Phase 47.1 gate.
**Requirements**: UPD-01, UPD-02, UPD-03, UPD-04, UPD-05, UPD-06, UPD-07, UPD-08
**Success Criteria** (what must be TRUE):

  1. An owner sets a frame's update mode to automatic (the default, the live frame included) or ask me with a switch on the frame's own Frame settings page (`/devices/<id>/frame-settings`, reached from the gear on the frame's row in Account > My frames); in ask-me mode an "update available" card lets the owner install the release, and cancel an accepted update before the frame installs it, with the release notes shown in English behind a "What's new" disclosure (the interface around them is in English and French); a critical update installs without approval at the next wake, outside quiet hours and with enough battery; the page shows the installed version and the result of the last installation, and a failed installation is shown to the owner while the frame keeps its previous firmware.
  2. Automatic frames are offered only the release an administrator set as recommended for their hardware type; on the day the policy ships no frame, the live one included, starts an installation the owner did not choose, because no type's recommended release is newer than what its frames run until an administrator promotes one.
  3. An administrator can pause a release for one hardware type at any time, even after frames have acknowledged it, and it is no longer offered; a release marked critical is offered to ask-me frames too, but never to a frame on low battery or inside its quiet hours.
  4. With two or more frames of one type, the first completed installation no longer cancels the offer for the others, one frame's repeated failures no longer fail the whole type, and a release with too many early failures or rollbacks across frames pauses itself and the administrator sees why.

**Open decisions** (settled at discuss-phase): where the per-frame update settings live (`device_config.json` or `fleet.db`, research summary 5); the owner's update controls on the frame's page (settled: an automatic/ask switch, Install, and cancel of an accepted update); when an automatic install runs inside the allowed hours (next wake or a calm state, research summary 3); the low-battery margin for installs (sourced from `hardware/BATTERY-MODEL.md`); the breaker thresholds; the initial recommended release of each type.
**Not in this phase**: staged rollout or test groups, a soak delay before automatic offers (SOAK-01, v2), update e-mail or push notifications, permanent refusal of updates.
**Must not break**: the v1.2 per-type integrity checks (no mismatched manifest served, no older build offered), the `fp_ota_decide()` trial rules, `stub-server/test_measured_fields_freeze.py`, the live frame's release path.
**Research**: deeper research needed (registry redesign: persistent per-type target, per-device attempts, a pure offer function and its offer-table test).
**Plans:** 13/13 plans complete (10 waves)

Plans:
- [x] 73-01-PLAN.md — Tracer: `versions.py` and the typed `offer_policy.py`, the recommended pointer in the type document, the display path through `decide_offer` with several frames of one type; day-one inertness; `73-VALIDATION.md` (wave 1)
- [x] 73-02-PLAN.md — Per-frame update settings in `device_config.json` (`update_settings.py`: mode and accepted version), expand-only (wave 2)
- [x] 73-03-PLAN.md — Complete offer decision: pause, per-(frame, release) attempts, trial pending, ask me, critical; named offer table and invariant sweep (wave 2)
- [x] 73-04-PLAN.md — Bounded policy object and the brake setters (clear, pause, resume, critical, attempt reset); previous-release compatibility (wave 2)
- [x] 73-05-PLAN.md — Per-frame reconcile and the two-frame breaker; one frame's failures no longer fail the type (wave 3)
- [x] 73-06-PLAN.md — Device server reads each frame's update settings; HTTP proof of ask me, accept, critical, pause and the live frame (wave 3)
- [x] 73-07-PLAN.md — Per-frame facts: `frame_update.py`, `update_view(device_id=)`, companion glue that keeps the MAC server-side (wave 4)
- [x] 73-08-PLAN.md — Admin Release policy card: promote with the release's first note as a read-only owner note, clear, pause, resume, critical, breaker reason; audited (wave 5)
- [x] 73-09-PLAN.md — Admin per-frame table, per-frame Versions view and Software tile, Retry this frame; browser test (wave 6)
- [x] 73-10-PLAN.md — Owner update settings on the per-frame Frame settings page: installed version, last result, automatic/ask switch; leakage test (wave 7)
- [x] 73-11-PLAN.md — Owner ask-me card on the Frame settings page: Install, cancel an accepted update, critical wording; browser test (wave 8)
- [x] 73-12-PLAN.md — Strict mypy entries, ARCHITECTURE.md, deploy runbook with docs test, `73-ROLLOUT.md` (wave 9)
- [x] 73-13-PLAN.md — Closing: `73-VERIFICATION.md`, validation contract, tracking updates through the GSD tools (wave 10)
**UI hint**: yes

### Phase 74: Frame Preparation from the Admin Console

**Goal**: An administrator turns a blank frame into a registered, labelled frame from the admin console in one guided flow, without a secret ever leaking and without any risk to the live frame.
**Depends on**: Nothing in v1.3 for its code (it uses the v1.2 release registry, pairing and fleet operations); can run alongside Phases 71 to 73. Bench sessions on the EE04 or a spare board only. The full hand-over of a frame prepared with no network is proven in Phase 77, once Phase 76 has shipped Wi-Fi setup.
**Requirements**: TOOL-01, TOOL-02, TOOL-03, TOOL-04, TOOL-05, TOOL-06, TOOL-07, TOOL-08
**Success Criteria** (what must be TRUE):

  1. From the admin console, an administrator picks a hardware type and a firmware release, and one guided flow flashes a frame connected over USB, provisions it and registers it; the console then shows whether the frame has reached the server for the first time.
  2. The enrolment secret is generated and written to the frame without ever being stored in clear on the server, in the repository or in logs; the server holds only its hash, and a search of the server logs, the browser-to-server traffic and the repository after a preparation finds no secret.
  3. The flow refuses the live frame, and refuses a MAC address that is already registered unless the administrator explicitly chooses replacement; a flash that fails at any step leaves no registered or half-registered device.
  4. The console produces an identity label (stable id, hardware type, QR code to the pairing page) that carries no secret and no pairing code; an administrator can prepare several frames in a row, confirming each by its MAC address, and each frame's battery pack identity is recorded.
  5. Tests run the real flashing and provisioning commands with their real arguments and the real browser-to-server contract, not stubs, and one recorded hardware session on the EE04 (never the live frame) is kept in `hardware/BRINGUP-LOG.md`.

**Open decisions** (settled at discuss-phase, after the phase research): whether flashing over USB from the browser is feasible and safe. The server has no USB port, no Docker and no signing key, so the research must show how the console flow reaches the USB port (Web Serial works only in desktop Chrome and Edge and needs JavaScript, where every companion page otherwise works with scripts blocked), gets the signed image, and builds the provisioning data with the secret on the administrator's machine; if it is not feasible, the owner chooses the fallback that keeps the flow in the console. Also: which bytes are flashed (a published signed app image plus bootloader and partition table, or a local build and signature); how a frame prepared before Phase 76 ships gets its first network without the Wi-Fi password being typed into the console or reaching the server; how the label is printed.
**Not in this phase**: per-frame visible-window calibration (CAL-01, Phase 74.2); a flashing tool for customers; the enclosure of the 13.3-inch frame (SEED-022).
**Must not break**: the live-frame guards of `firmware/provision.sh` and `firmware/flash-second.sh` (moved into the flow, never weakened), the pairing-code rules (hashed server-side, 1800 s lifetime), the route x role x owner matrix.
**Research**: deeper research needed (browser flashing feasibility, which bytes are flashed, secret handling in the browser).
**Plans:** 17/17 plans complete (9 waves)

Plans:
- [x] 74-01-PLAN.md — Real flasher library and a simulated chip: vendored esptool-js with its credit, the fake ESP32-S3 and the seam test (wave 1)
- [x] 74-02-PLAN.md — Frame-set core: storage, manifest, file lookup and the releases-with-frame-set listing, with the real partition table as fixture (wave 1)
- [x] 74-03-PLAN.md — Tracer: one new frame flashed on the fake chip and registered after the verified write, plus the three failure paths (wave 2)
- [x] 74-04-PLAN.md — Frame-set import complete: deploy download list, validation, import-dir hook, shared-boot-files CI check (wave 2)
- [x] 74-05-PLAN.md — Prepare operation complete: pack identity per type, verdict table, replace modes, live refusal, label identity, audit, idempotency (wave 3)
- [x] 74-06-PLAN.md — NVS golden vectors and credential validators judged by the real generator and the real provision.sh, CI drift jobs (wave 3)
- [x] 74-07-PLAN.md — Routes complete and first contact: status route, route contract pins, throttles, field allow-lists, Activity label, access-matrix rows (wave 4)
- [x] 74-08-PLAN.md — Flasher complete: download hashes, signing-key modulus, board guard, retries, fault injection (wave 4)
- [x] 74-09-PLAN.md — Vendored qrcodegen and the QR renderer: legitimacy checkpoint, byte pin, coverage and lint exclusions, credit (wave 2, checkpoint)
- [x] 74-10-PLAN.md — Identity label: public origin, label page and route, print layout (wave 4)
- [x] 74-11-PLAN.md — Guided page, server-rendered: states, address confirmation, pack identity, Fleet entry, prepare-page policy pair, English and French (wave 5)
- [x] 74-12-PLAN.md — Guided page, browser flow: verdicts, replacement, refusals, first-contact panel (wave 6)
- [x] 74-13-PLAN.md — Several frames in a row, optional Wi-Fi in page memory, leak scanner with negative controls (wave 7)
- [x] 74-14-PLAN.md — Bench launcher and the owner's hardware session on the EE04 or a spare board, recorded in the hardware log (wave 8, checkpoint)
- [x] 74-15-PLAN.md — Architecture and operator documentation (wave 8)
- [x] 74-16-PLAN.md — Verification record with guard parity, stale test name corrected, tracking updates through the GSD tools (wave 9)

**UI hint**: yes

### Phase 74.1: Frame Preparation Self-Test and Live Flashing Detail (INSERTED)

**Goal**: An administrator watches a frame being prepared stage by stage, with a progress bar and the name of the stage in progress (connect, write each region, verify, register), and a fourth step then shows what the frame itself reports over USB: the Wi-Fi networks its antenna sees, whether the battery voltage looks plausible, and whether the display answers.

**Why**: Requested by the owner at the first hardware session of Phase 74. Step 3 shows one line of text during a write that takes tens of seconds, and a frame that is flashed but has a bad antenna, no battery or a dead panel looks the same as a good one until it is on a wall.

**Scope notes** (to settle in discussion, not decided here):
- The checks must come from the firmware: a short self-test that prints a few result lines on the USB console after the reset, read by the page on the port it already holds. A Wi-Fi scan needs no network name or password, so it works on a frame that has none.
- This changes the firmware image, so it needs a new release, a measured energy cost on a normal wake (it must run only after a flash, never on a normal wake) and the live-frame rules of the firmware phases; it must not change the live frame's behaviour.
- The progress bar and stage names need no firmware change and can ship first.
- A frame prepared without a self-test (an older release) must say so plainly, not report a pass.

**Requirements**: TOOL-09, TOOL-10, TOOL-11
**Depends on:** Phase 74 (the flow), Phase 75 (a release carrying changes to the boot path)
**Plans:** 15 plans (15 waves)

Two deliveries. Delivery 1 (plans 01 to 03) is companion only and can ship alone: the mockup sign-off, then the progress bar and stage line, then the failure and retry display. Delivery 2 (plans 04 to 15) starts after Phase 75 is released and promoted, because it edits the boot path that Phase 75 also edits (the probe in plan 05 touches no file Phase 75's remaining plans touch; the order keeps Phase 75's energy measurement clean). The waves are serial on purpose: executors share one working tree.

Plans:
- [x] 74.1-01-PLAN.md — Mockup of the progress bar, the stage line and step 4 in every state, shown to the owner before any page code (wave 0, checkpoint)
- [x] 74.1-02-PLAN.md — Tracer: the bar rises for one write end to end; stage events, pause hook, stage line in English and French (wave 1)
- [x] 74.1-03-PLAN.md — A failed write names its region and stops the bar; retry keeps it; error colour, contrast and 320 px (wave 2)
- [x] 74.1-04-PLAN.md — Bench spike on both boards, the owner's EE04 and his spare EE02: console read on the same port, battery, the display contact (the 7.3-inch init, and the 13.3-inch probe tried in a scratch copy of its driver) with and without the panel flex, Wi-Fi scan and print timing, with constants per board; a display that cannot be told present from absent is a blocking finding for the owner; the owner confirms the battery wording (voltage plausible unless the bench proves otherwise) (wave 3, checkpoint)
- [x] 74.1-05-PLAN.md — Firmware pure logic: first-start gate, fixed lines, verdicts and the golden fixture, host-tested with each board's constants; the one additive probe in the 13.3-inch driver, with the panel guard extended to pin it (wave 4)
- [x] 74.1-06-PLAN.md — Firmware glue for both boards: request key read, scan summary, the gated call with per-board constants, the structural proof that a normal wake pays one compare, both builds checked; merges after Phase 75 (wave 5)
- [x] 74.1-07-PLAN.md — The page writes the request key into the secret image; golden vectors against the real generator; page and firmware key parity (wave 6)
- [x] 74.1-08-PLAN.md — Console reader: reopen the port after the restart, forward text, survive loss and flood (wave 7)
- [x] 74.1-09-PLAN.md — Allow-list parser and self-test state model on the shared golden fixture (wave 8)
- [x] 74.1-10-PLAN.md — Step 4 markup, words in both languages and look on the Prepare and Reset pages (wave 9)
- [x] 74.1-11-PLAN.md — Step 4 controller: Run again, Continue anyway with a confirmation per failed check, Skip (wave 10)
- [x] 74.1-12-PLAN.md — Wire step 4 after registration on both pages; failure paths never listen; no console text leaks (wave 11)
- [x] 74.1-13-PLAN.md — One audit line per self-test through a new admin-only route, written when the administrator leaves step 4 (the owner confirms) (wave 12, checkpoint)
- [x] 74.1-14-PLAN.md — Release and the hardware session on the owner's EE04 and on his spare EE02, never the live frame; the owner confirms the energy proof (wave 13, checkpoint)
- [x] 74.1-15-PLAN.md — The live frame (an EE02) over the air only, never on a cable, with its wake statistics before and after (wave 14, checkpoint)

### Phase 74.2: Per-Frame Screen Calibration (INSERTED)

**Goal**: A frame's screens are drawn inside the part of the panel that its own mat leaves visible. The administrator calibrates each frame once, during preparation, by reading four margins from a calibration screen, and can correct them later from the Console. A frame with no calibration keeps the visible window of its hardware type.

**Why**: Reported by the owner on 2026-12-10. The visible window of the EE04 (x 48, y 30, 702 x 448) is one field of the hardware profile, read once from a photo of the first assembled frame. The mat is fitted by hand, so a second frame shows text cut by the mat. The window has to belong to the frame, not to the type.

**Scope notes** (to settle in discussion, not decided here):
- Per-frame storage of the four margins, with the profile window as the default; the poll, the device server and the pairing image read the frame's window, the type's window when it has none.
- A calibration screen (rulers every 5 pixels, a number every 25 on the four edges) the server can show on a chosen frame, and a way to enter the four hidden-pixel counts (typed, or read from a photo). The first reading was made by hand from a photo; its method is in `hardware/ENCLOSURE-VISIBLE-WINDOW.md`.
- A Console control on the frame page to read and change the margins, with a preview of the window; every refusal and range check explained.
- A calibration step in the guided preparation page of Phase 74, once Phase 74 is closed; a frame prepared without it keeps the type's window and says so.
- The window values stay free of any secret, and changing them never touches the frame's firmware.
- Every screen, status screens included, goes through the same window.

**Requirements**: CAL-01
**Depends on:** Phase 74 (the guided preparation page), Phase 80 (every frame is served the same way, the first frame included, so a frame's window is read from its own row; the hardware types stay what they are: the 13.3 inch frame and the 7.3 inch frame)
**Plans:** 15/15 plans complete (15 waves)

Plans:
- [x] 74.2-01-PLAN.md — Tracer: a frame's own window stored by MAC in fleet.db meta, resolved and validated (range, half panel, inside panel, landscape only), with the calibration-screen record and its time limits (wave 1)
- [x] 74.2-02-PLAN.md — The poll draws each frame in its own window in every state, holds included; a read failure drops no frame; the former live frame untouched (wave 2)
- [x] 74.2-03-PLAN.md — Companion previews and their cache follow the frame's window; uncalibrated names unchanged; no MAC leaves the server (wave 3)
- [x] 74.2-04-PLAN.md — The calibration screen (rulers on four edges, four checker marks) drawn by the server and shown by the poll to a registered frame; holds win; one repaint at the end (wave 4)
- [x] 74.2-05-PLAN.md — Device server: the calibration screen for a frame being prepared, the 60 s sleep cap, the 30 minutes from the first fetch, pairing and retired screens in the frame's window with a new pairing code when the window changes (wave 5)
- [x] 74.2-06-PLAN.md — Console Screen window row: typed margins with every refusal explained in English and French, back to the type's window, the audit line and its label on the audit page (wave 6)
- [x] 74.2-07-PLAN.md — The Screen window row and dialog proven in a real browser at desktop width, in French and under touch; stylesheet only if needed; snapshot, baseline and architecture note (wave 7)
- [x] 74.2-08-PLAN.md — Console Calibration screen Show and Finish with hold refusals and the two-refresh cost stated, a preview of the window, a read-only status for co-managers (wave 8)
- [x] 74.2-09-PLAN.md — Photo reader in the browser, exact on synthetic photos of the real screen, refusing above 100 px top or bottom; real-photo acceptance protocol written (wave 9)
- [x] 74.2-10-PLAN.md — Photo input in the Screen window dialog; the photo never leaves the browser; HEIC message; nothing changes without scripts (wave 10)
- [x] 74.2-11-PLAN.md — Preparation routes by label id to read, start, finish and save a frame's calibration; admin only, CSRF, throttle, no MAC (wave 11)
- [x] 74.2-12-PLAN.md — The calibration step's markup, controller and words in English and French, proven in a browser against the real routes, not yet on any page (wave 12)
- [x] 74.2-13-PLAN.md — The step wired into the Prepare page after the self-test: Save, Skip, the whole-screen type, teardown when the page is left, existing flows kept green (wave 13)
- [x] 74.2-14-PLAN.md — The step on the Factory reset page, the photo reader inside the step, leak scan, phone and desktop layout (wave 14)
- [x] 74.2-15-PLAN.md — Deploy guide with checks, order and rollback; the owner deploys and calibrates the second 7.3-inch frame, measures the photo reader on 10+ real photos, results recorded (wave 15, checkpoint)

### Phase 75: Firmware Release 1 (Frame Observability)

**Goal**: Each frame tells the administrator why it crashed, ran short of memory, lost Wi-Fi or failed a wake, at a measured and accepted energy cost, in a release that changes nothing else and is the first to travel through the new update policy.
**Depends on**: Phase 72 (the server accepts `X-Diag` before any frame sends it), Phase 73 (the release goes through the recommended pointer, the pause and the breaker). On the live frame: the Phase 47.1 gate.
**Requirements**: DIAG-02, DIAG-05
**Success Criteria** (what must be TRUE):

  1. After the release, the diagnostics card of each of the owner's frames shows its crash cause, free-heap high-water marks, Wi-Fi disconnect reason and channel, the ring of recent failed wakes and panel fault codes; a panic, a watchdog reset and a brownout provoked on a bench frame each appear with the right cause after the restart.
  2. No header sent by a frame of either hardware type carries an SSID, a BSSID, a password or a location, checked on captured headers.
  3. The energy cost of the new telemetry is measured before and after on the owner's frames (awake and Wi-Fi time, median and 95th percentile, at least 48 hours on each side, Phase 47.1 method) and stays within the bound the owner agreed before the release.
  4. The release carries only observability: it runs first on the owner's EE04, then on the live frame, and is promoted to recommended only after both; a frame updated to it still wakes on its cadence, joins its network and displays a correct image, its `X-Wake-Stats` is unchanged, and a frame whose update fails keeps its previous firmware.

**Open decisions** (settled at discuss-phase): crash program-counter capture (`--wrap=esp_panic_handler`, bench-only proof) or a stage breadcrumb only (research summary 9); the failed-wake ring in `nvs` or in RTC memory (research summary 10); the energy bound (DIAG-05); how long the owner lets it run on his two frames before promoting it.
**Not in this phase**: Wi-Fi setup (Phase 76), on-request log upload (LOG-01, v2), full core dumps, any partition-table change.
**Must not break**: NVS key names, the `secret` partition, `X-Wake-Stats` v=1, golden hashes and `stub-server/test_measured_fields_freeze.py`, the OTA slot size gate (90 percent of 0x250000).
**Research**: deeper research needed (crash-cause capture in IDF 5.3.1, RTC_NOINIT survival across panic, watchdog and brownout on the ESP32-S3, header energy).
**Plans:** 6/6 plans complete (4 waves)

Plans:
- [x] 75-01-PLAN.md — firmware X-Diag formatter, compiled by the server agreement test
- [x] 75-02-PLAN.md — RTC stage breadcrumb, NVS failed-wake ring and reset counter
- [x] 75-03-PLAN.md — wire X-Diag into the wake (heap, Wi-Fi, panel, ring) and add it to the freeze file
- [x] 75-04-PLAN.md — `wakeclaim.py bound`: the DIAG-05 energy check
- [x] 75-05-PLAN.md — owner bench session: panic, watchdogs, brownout, header capture
- [x] 75-06-PLAN.md — release through the policy (EE04, live frame, promotion) and energy verdict

### Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable)

**Goal**: Someone with only a phone can put a frame on their home network, and a frame that loses its network neither drains its battery nor forgets the network that worked, in a release that carries only this change.
**Depends on**: Phase 75 (observability is in the field first, so a Wi-Fi fault in this release is visible, and the update path N to N+1 to N+2 is tested), Phase 73. On the live frame: the Phase 47.1 gate.
**Requirements**: WIFI-01, WIFI-02, WIFI-03, WIFI-04, WIFI-05, WIFI-06, WIFI-07, WIFI-08
**Success Criteria** (what must be TRUE):

  1. A frame with no usable network shows instructions, a QR code and a temporary passphrase on its panel and opens a temporary access point; from a phone the user joins it, enters the home network, and the frame then reaches the server; the Wi-Fi password never reaches the server (checked on captured traffic and server logs). This works from an iPhone and two Android phones, recorded as a test matrix.
  2. A new network replaces the working one only after one successful check-in; a wrong password or an unreachable network leaves the frame on its last known-good network.
  3. Setup mode opens only for an unprovisioned frame or after Wi-Fi association failures (never after server or TLS errors), within a bounded total budget of windows, so a router outage simulated on the bench does not drain the battery; a moved frame can be put into setup mode deliberately with the gesture chosen and bench-tested in the phase.
  4. After setup, the setup screen is replaced by the normal image, on both the 13.3-inch and the 7.3-inch panel.
  5. A "Change Wi-Fi" button on the frame's settings page (companion) and on its console page (admin) makes the frame open its setup mode at its next check-in, with no network or password typed on the site.
  6. Frames updated to this release keep working on their provisioned network with no action from anyone, and the application never writes the `secret` partition; the release runs first on the EE04, then on the live frame, and is promoted to recommended only after both owner frames have run it.

**Open decisions** (settled at discuss-phase, some from bench measurement): the entry thresholds and the total budget of setup windows (research summary 14); the window length; the deliberate entry gesture (WIFI-04); the access-point current, measured with the Phase 47.1 method; QR version and digit font; image-size headroom.
**Not in this phase**: Bluetooth provisioning (BLE-01, v2), memory of several networks beyond the last known-good one (NET-01, v2), a permanently available setup access point, credentials typed into the companion or the server.
**Must not break**: the NVS key names and the `skypane` namespace, the `secret` partition (read-only for the application), radio and panel never powered together, golden hashes and `stub-server/test_measured_fields_freeze.py`, the OTA slot size gate.
**Research**: deeper research needed (captive-portal behaviour on current iOS and Android and with Private DNS, on-device QR and font, entry thresholds, setup wake budget, image size headroom).
**Plans:** 9/9 plans complete

Plans:
- [x] 76-01-PLAN.md — Pure decisions of the Wi-Fi setup release
- [x] 76-02-PLAN.md — The setup screen and its QR code
- [x] 76-03-PLAN.md — Networks entered from a phone, kept only after they worked
- [x] 76-04-PLAN.md — The setup session on the frame
- [x] 76-05-PLAN.md — The server side, Change Wi-Fi, no secret on the server
- [x] 76-06-PLAN.md — Bench on the EE04 and phone matrix (Android phones, router off and currents deferred by the owner)
- [x] 76-07-PLAN.md — Releases (fw-v1.2.6 to fw-v1.2.8) and closure
- [x] 76-08-PLAN.md — Firmware fixes from the bench
- [x] 76-09-PLAN.md — Refusal and success feedback on the server, app and Console
**UI hint**: yes

### Phase 77: Getting-Started Wizard and Gift Frames

**Goal**: A relative who receives a frame gets from the box to the first plane on the wall without the owner's help, and the owner can prepare a frame as a gift before shipping it.
**Depends on**: Phase 74 (frame preparation and label), Phase 76 (Wi-Fi setup; the Wi-Fi step shows only for frames whose firmware has it).
**Requirements**: WIZ-01, WIZ-02, WIZ-03
**Success Criteria** (what must be TRUE):

  1. A new owner follows resumable steps (email of the invited account, switch the frame on, Wi-Fi, place, look, first image); each step's state comes from the frame's real state, so leaving and coming back resumes at the right step. There is no pairing-code step.
  2. A prepared frame has no owner and ships switched off showing a welcome screen with a QR code; the first invited person who signs in from that code becomes its owner, the code then no longer gives ownership, and without such a code the sign-in stays invitation-only (owner decision 2026-12-15, replaces the pre-shipping gift pairing).
  3. The wizard works in English and French and at phone width, and follows the user's role: an ordinary owner or co-manager meets no administrator concept.
  4. In an owner-run rehearsal, a frame prepared from the console with no network is handed to a test recipient who, with a phone and the wizard only, puts it on their network and sees its first image.
  5. Before the first image, the wizard points the recipient to the signed-in `/frame-data` page (what the frame reports, who sees it, how long it is kept), as decided in Phase 72; the frame's label (Phase 74) points to the same page. The page's own text is not changed here.

**Decisions**: settled at discuss-phase on 2026-12-15, see `77-CONTEXT.md`.
**Not in this phase**: the photo-mode steps (mode, orientation, first photos), which belong to v1.4; the step registry only has to accept them later without a rewrite.
**Must not break**: the pairing page and its rules, the access matrix, the design system (`sketch-findings-skypane`).
**Research**: standard patterns (existing settings forms and the existing two-step pairing page).
**Plans:** 8/8 plans complete (6 waves)

Plans:
- [x] 77-01-PLAN.md — Claim token written at preparation (hash on the server), first and last names on accounts (wave 1)
- [x] 77-02-PLAN.md — Welcome entry: landing page, token cookie, short code, throttle (wave 2)
- [x] 77-03-PLAN.md — Email check against invited accounts, sign-in, claim at first sign-in (wave 3)
- [x] 77-04-PLAN.md — Wizard shell, step registry, switch-on and Wi-Fi steps (wave 4)
- [x] 77-05-PLAN.md — Place, look and first image steps (wave 5)
- [x] 77-06-PLAN.md — Fast first contact, server only (wave 4)
- [x] 77-07-PLAN.md — Firmware: welcome screen and power-on into setup, release after fw-v1.2.7 (wave 5, checkpoint)
- [x] 77-08-PLAN.md — Owner rehearsal and verification (wave 6, checkpoint)
**Plans**: TBD
**UI hint**: yes

### Phase 78: Battery Reference and Validation per Hardware Type

**Moved to v1.5** (owner, 2026-12-16): the frames are delivered on 2026-12-25; the measurements wait for field battery data from the delivered frames' telemetry. Kept below as the starting point; carried by SEED-019.

**Goal**: The battery percentage each owner sees rests on measured references for their frame's type and on a full discharge of the live frame's new pack, and nothing about the displayed curve changes without the owner's sign-off.
**Depends on**: Phase 71 (fleet read-out and the clean cut-off date), Phase 74 (pack identity per frame). The reference measurements on the owner's bench can start earlier. The live frame's full discharge waits for the end of the Phase 47.1 baseline window.
**Requirements**: BAT-04, BAT-05, BAT-06
**Success Criteria** (what must be TRUE):

  1. For each hardware type, reference points (multimeter or fuel gauge) and the cell identity are recorded, and the server applies a per-unit correction to the readings of frames of that type.
  2. The percentage shown in the companion for each frame follows its type's profile, values not yet measured stay marked provisional, and no curve change is made without the owner's written sign-off (the golden hashes and the live frame's battery display stay unchanged otherwise).
  3. The owner has fully discharged the live frame's new pack, and the analysis, read from the clean cut-off date, filtered to that frame and stating its censoring and uncertainty, is recorded; it is the same run that Phase 47.2's WAKE-04 waits for.

**Open decisions** (settled at discuss-phase): the measurement plan (instrument, points and cells per type); censoring and sampling rules for the discharge analysis; when the discharge runs; whether a curve change is proposed to the owner.
**Not in this phase**: per-frame calibration (CAL-01, Phase 74.2), a machine-learned state of charge.
**Must not break**: the golden hashes, `stub-server/test_measured_fields_freeze.py`, the live frame's displayed percentage until the owner signs off.
**Research**: deeper research needed (measurement plan).
**Plans**: TBD
**UI hint**: yes

### Phase 79: Flat Console (Sidebar Layout)

**Goal**: From 960px up, the administrator Console (Fleet, Users, Editor, Activity, System and the Fleet frame pages) is flatter and denser: a thin sidebar, a smaller type scale, flat rows and key-value sections in place of tiles and cards, and compact controls, with the personal pages and the whole phone layout rendering exactly as before.
**Depends on**: Nothing for its design. It touches Console files, so it keeps clear of Phase 74 (`companion/console/prepare*.py`, `flash.py` and the frame-preparation static files) and of Phase 73's update-policy UI, and rebases onto their merged work often.
**Requirements**: CON-01, CON-02, CON-03, CON-04
**Success Criteria** (what must be TRUE):

  1. A Console-only token set and type scale apply under one Console scope: page title 19px, section headings and list group labels bold uppercase, body 14px, captions 13px, controls 30px high, radius at most 6px, no shadow and no blur; the personal pages and the phone layout serve the same CSS rules as before.
  2. The Console sidebar is about 196px wide with 34px items, a plain tint for the current item, no space switch, a "My frames" link above Account and Sign out at the bottom; there is still one landmark named Primary navigation and every icon-only control has a name.
  3. The Fleet frame page shows State, Settings and Access as sections of rows (label, value, optional link) told apart by the room between sections and zebra rows, the Fleet list keeps its 360px list beside the pane from 1200px, and Users, Editor and Activity tables use 34px rows with a plain header and no card.
  4. On touch devices, and on any touch-capable laptop or tablet above 960px, every control keeps a 44px hit area; contrast stays at 4.5:1 in light and dark, and focus stays visible.
  5. The skill references and their "as of" lines, the design-system drift manifest and the Components catalogue page describe the new Console in the same pull requests that change the CSS.

**Open decisions** (settled at discuss-phase): the name of the Console scope (body class or shell element), the token names mapped onto existing tokens, and how the Components catalogue shows the Console variants.
**Not in this phase**: any change to the personal space or the phone layout (bottom tab bar, More sheet, phone page layouts), the top-bar variant, new Console features, and any production deploy (the owner deploys manually).
**Must not break**: the personal pages' served CSS, the phone layout, the design-system drift test, the one Primary navigation landmark.
**Research**: standard patterns, one pass over the shared CSS to find what the Console and the personal pages share.
**Plans:** 11/11 plans complete (8 waves)

Plans:
- [x] 79-01-PLAN.md — Console scope, sheet, tokens and type scale, compact controls for every pointer with invisible 44px touch hit areas, scope and contrast guards, owner screenshot instrument; the stronger field edge needs owner sign-off before merge (wave 1)
- [x] 79-02-PLAN.md — Flat 176px sidebar with 28px items, My frames link (no space switch), Account and Sign out at the bottom, bar and toast offsets, stack recipe for touch hit areas (wave 2)
- [x] 79-03-PLAN.md — Fleet list and 320px column, "Fleet" back link below 1200px, frame page key-value rows with 14px icons (none on action rows), pending screen in the wizard layout (Prepare, Flash, Pair, Online), phone instrument (wave 3)
- [x] 79-04-PLAN.md — Users, Editor and Activity as flat lists and 32px tables, Editor thumbnails and dashed add slots with the inherited picture kept (wave 4)
- [x] 79-05-PLAN.md — System as a list of expandable rows with unique ids, /device check, Battery, Prepare a frame and frame label flat (wave 5)
- [x] 79-06-PLAN.md — new admin-only Console components page (the existing Components page stays unchanged) with the interactive wizard sample, drift manifest console section, closing sweep and references (wave 6)
- [x] 79-07-PLAN.md — Release surfaces (Versions, release policy card, Releases) flat after Phase 73 has landed, final references (wave 7)
- [x] 79-08-PLAN.md — Console design system reference: one skill reference (`references/console.md`) for tokens, type scale, components, touch rules, contrast and usage, linked to the token manifest and the Console components page (wave 8)
**Deferred from Phase 79**: show how far a frame's flashing has got on the pending screen. Flashing runs from the Prepare a frame flow (Phase 74), so the app has no flash progress to read today; the pending screen shows Flash as a plain done step. Pick this up with or after Phase 74, by having the Prepare flow report its progress to the server.
**UI hint**: yes

### Phase 80: One Kind of Frame (Live Frame Unification)
**Goal**: The historical ("live") frame behaves exactly like every other frame, and every special case that exists only for it is deleted. Reassigning any frame keeps its settings, history and gallery.
**Depends on**: Phase 79 (Console dialog strings), Phase 71 (history files per frame)
**Requirements**: UNI-01, UNI-02, UNI-03
**Success Criteria** (what must be TRUE):
  1. An explicit, idempotent, atomic, backed-up deploy step moves the live frame's files from the state root into `devices/<its id>/` and sets its `state_path`; running it twice changes nothing, a half-done run is finished or undone by the next run, and a documented rollback exists.
  2. The service stays consistent while code and data are on different versions: the release that ships the step reads both layouts, and the previous release serves the migrated layout as an ordinary frame.
  3. Reassigning any frame changes the owner, removes the co-managers and keeps the frame's data; the Console dialog has one variant (a tick line saying settings, history and gallery are kept, plus the co-managers warning).
  4. The former live frame can be retired, removed by its owner and reassigned; it is polled and rendered through the same path, hardware profile and time budget as every other frame, with the same status, health and empty states and the same default name.
  5. No code, constant, string, test or document describes a live-frame exception any more.
**Not in this phase**: the Console stylesheet and templates (Phase 79), Phase 74 files, any production deploy (the owner deploys).
**Incident of 2026-12-09**: the deploy that shipped the poll and device-server changes of 80-03 (PR 886 and 888) reached production while the live frame's files were still at the state root. The poll then served one frame instead of two (`fleet ok=2` before, `ok=1` after, in the journal), so the owner's large frame stopped receiving new images and the Console raised "Frame not responding" and "Flight data is stale". The owner reported the problem fixed by Phase 80 the next day (owner-reported, not re-checked here). Rule for the remaining plans: a plan that deletes a code path for a state must first check that state on production, and 80-03 merges and deploys only after the data move of 80-01 has run there and its result is seen.
**Plans:** 3/3 plans executed

Plans:
- [x] 80-01-PLAN.md — the data move: `server/live_frame_migrate.py`, deploy integration with a service quiet window, backup coverage, fixtures with rollback and half-done cases, documented rollback (PR 1, merge and deploy first)
- [x] 80-02-PLAN.md — reassign keeps data for every frame: server operation, single Console dialog variant, strings, docs (PR 2, independent of 80-01)
- [x] 80-03-PLAN.md — contract: delete the `.` state path, the live context, `is_live` everywhere, the live-macs record, the legacy poll path and their tests, docs and skill references (PR 3, merge only after 80-01 has been deployed and reported "done")

### Phase 81: Server-Level Metrics Store (System View Describes the Server)
**Goal**: The Console System view (`/fleet?view=system`) describes the server, not one frame. The blocks that are not about a frame (sources agreement, identification, route directories, unresolved prefixes) read one server-level store at the state root, written by the poll; they show the same numbers whichever frame is selected, and a frame that is offline or has never checked in no longer empties them.
**Depends on**: Phase 80 (every frame lives in `devices/<id>/`, so the store has one writer path and no live-frame layout; 80-03 edits `server/poll_cycle.py`, `server/history_db.py` and `companion/health_signals.py`, so Phase 81 plans 81-01 and 81-03 start after 80-03 has merged). PR 906 (System view shows platform rows for a never-checked-in frame) is merged and is the starting point.
**Requirements**: MET-01, MET-02, MET-03, MET-04
**Success Criteria** (what must be TRUE):
  1. One database file at the state root (`metrics.db`, SQLite, WAL) holds server-level counters only: route-directory requests per directory and outcome, identification outcomes per route source and route directory, source comparison (corroborated, not corroborated, none), and the unresolved-prefix registry. No frame id, MAC, callsign beyond the existing example callsign of an unresolved prefix, or position is stored.
  2. The poll writes it once per frame cycle, after that frame's own history write, with additive writes only (hourly buckets updated by `INSERT ... ON CONFLICT DO UPDATE n = n + excluded.n`; "last answer" and "reachable" updated only by a newer timestamp), so two overlapping cycles (the timer run and a companion-triggered run, two frames served in one run) never lose or double an update and never hold a lock across network I/O.
  3. A fault of the store (locked, full, corrupt, missing directory) is caught, logged in one line and skipped: no poll cycle fails, no frame image is delayed, and the frame's own `history.db` rows are written exactly as before. A busy wait is bounded (at most one second).
  4. Retention is bounded without a roll-up: counters are hourly buckets (size grows with hours and keys, never with traffic), pruned past the longest window the System view shows (30 days plus a margin); the unresolved-prefix registry keeps its existing entry cap.
  5. The System view's blocks read only the store: Identification, Sources agreement, Route directories, Answered by and Airlines we could not name. They show identical values for any selected frame, for a frame that never checked in and for a frame whose `history.db` is unreadable. A store that cannot be read shows each block's existing "unavailable" state. The frame page keeps reading the frame's own rows; the Console markup, CSS and templates are not touched.
  6. The nightly backup carries the store as a WAL-safe snapshot (not left out as drift), and the restore steps and the state-root map in `ARCHITECTURE.md` and `deploy/README.md` name it.
  7. The tests that seeded one frame's database to feed the System view are replaced by tests that seed the store, with one uniform case set (no frame, two frames, offline frame, unreadable frame database, unreadable store, overlapping writers, store fault during a cycle).
  8. The Flight data "off" state says the poll has not run yet (English and French), since it can only occur before the first poll run.
**Not in this phase**: the Console stylesheet and templates (Phase 79), Phase 74 files, per-frame pages and their rows (unchanged), the poll heartbeat read (`fleet_heartbeat` already spans every frame; moving it is an owner option, see below), any production deploy (the owner deploys).
**Owner decisions needed before 81-02 and 81-03** (the plan states a recommendation for each):
  - Old data (decided: back-fill once; heartbeat decided: moved into the store; unresolved prefixes decided: one merged registry): start the store from zero (the System view shows "No flights in the last 30 days" for up to a month) or back-fill once from every frame's `history.db` (route requests of 14 days, identifications of 30 days) and the frames' unresolved registries. Recommended: back-fill, once, idempotent, in one transaction with its done marker, run by the first poll cycle after the release (no deploy step); the read switch (81-03) then waits no time for data.
  - Heartbeat: keep `fleet_heartbeat` reading every frame's `meta` (recommended: it is already fleet-wide and works), or move the three meta keys into the store too.
  - Unresolved prefixes: the store keeps one merged registry (counts summed, first and last seen), while each frame keeps its own `poll_state.json` registry for the poll's own logic. Confirm that the System table may show the merged one.
**Plans:** 4/4 plans executed (+ one follow-up change, see 81-05-SUMMARY.md)

Plans:
- [x] 81-01-PLAN.md — the store and its write path: `server/metrics_store.py` (schema, versioned migration, bounded busy wait, additive upserts, prune), one isolated call from the poll's record step, fixtures for overlapping writers and every fault (PR 1; reads nothing yet)
- [x] 81-02-PLAN.md — the old data and the safety net: one-time back-fill (per the owner's decision), backup snapshot and drift list in `deploy/backup/skypane_backup.py`, restore notes, `ARCHITECTURE.md` and `deploy/README.md` (PR 2)
- [x] 81-03-PLAN.md — the read switch: System view blocks read the store only, uniform tests replace the single-frame ones, unavailable states, French and English strings checked (PR 3; after 81-01 and 81-02 are deployed and the store holds data)
- [x] 81-04-PLAN.md — wording: the Flight data "off" text says the poll has not run yet, in English and French (PR 4; independent, tiny; merge before 81-03 because both touch `companion/pages/health_page.py`)

### Phase 82: Flat Console on Phone

**Goal**: Below 960px, the administrator Console pages (Fleet, a frame and its pages, Users, Activity, Editor, System, Battery, Prepare a frame, Release policy) use the desktop Console's flat design system: the one white page colour, flat key-value rows and list rows with the zebra tint, 13px bold uppercase section headings, text tabs, 6px controls, the desktop status dots and pills. The floating navigation pill (Fleet, Users, Editor, System, More) and 44px touch hit areas stay.
**Depends on**: Phase 79 (the desktop Console design system and its tokens). Keeps clear of Phase 74.1 (`companion/console/prepare*.py` and the frame-preparation static files) and rebases onto its merged work often.
**Requirements**: CON-05
**Success Criteria** (what must be TRUE):

  1. The Console scope applies to the phone widths the Console serves (the sheets' `min-width: 960px` gates are split into shared rules and desktop-only rules), so the tokens, the flat rows and the controls of the Console are the ones a phone draws; the personal pages, a plain user's pages and the desktop Console compute exactly what they did.
  2. The ten reviewed views (Fleet, frame State and Settings, Users, Activity, Editor, System, Battery, Prepare a frame, Release policy) match the owner-reviewed phone mockup: key-value rows with a caption under the label, a stepper under its description, secondary buttons at the right of a row, a three-line user row, text tabs, and the Editor's More filters menu, Expand all and Show the others.
  3. The current floating pill navigation is kept as it is (one landmark named Primary navigation, five entries, the More sheet), restyled only where the flat page colour needs it; every control keeps a 44px hit area and contrast stays at 4.5:1 in light and dark.
  4. The skill's Console reference gains the phone section, the drift manifest and the Console components page show the phone rules, in the same pull requests that change the CSS.

**Decisions** (owner, 2026-12-13): a frame's sections are stacked on the phone as on the desktop (no State, Settings, Access, Diagnostics tabs); rows are 44px tall on the phone (the row is the hit area); the Console components page describes the phone rules but shows no 390px sample. Still open for planning: how the Fleet frame pager and the System details rows adapt.
**Not in this phase**: the personal pages, the bottom tab bar and More sheet design, the top-bar variant, new Console features, and any production deploy (the owner deploys manually).
**Must not break**: the personal pages' served CSS, the desktop Console's computed styles (the Console sweep and the computed-style snapshots), the design-system drift test, the one Primary navigation landmark, the touch hit-area rule.
**Research**: standard patterns, one pass over the Console sheets to split the shared rules from the 960px-only ones; the mockup is the visual reference.
**Plans:** 8/8 plans complete (6 waves)

Plans:
- [x] 82-01-PLAN.md — Tracer: the phone sheet `style-console-phone.css` (Console pages only, below 960px), the flat page and the Fleet list; the below-960 guard is replaced (wave 1)
- [x] 82-02-PLAN.md — The frame page: stacked sections, key-value rows, steppers under their description, Frame buttons (wave 2)
- [x] 82-03-PLAN.md — Users and Activity (wave 2)
- [x] 82-04-PLAN.md — The Editor: text tabs, More filters, Expand all, Show the others, the open airline block (wave 3)
- [x] 82-05-PLAN.md — System, Battery and the version pages (wave 3)
- [x] 82-06-PLAN.md — Prepare a frame, Factory reset and the label page (wave 4)
- [x] 82-07-PLAN.md — The navigation pill on the flat page, the phone instrument, the closing sweep and the skill, manifest and components references (wave 5)
- [x] 82-08-PLAN.md — Retire the old Console look (desktop and phone) from the shared sheets, with a guard against its return (wave 6)

### Phase 83: Faster Frame Check-Ins

**Goal**: A frame reacts fast while someone is looking at it, and says plainly when it is slow on purpose. A visit to a frame's page or an action on it arms a 15 s cadence for 10 minutes, starting at the frame's next check-in; the getting-started wizard uses the same rule; the normal interval stays 5 minutes; a frame with its display off checks in every 15 minutes; the personal app explains the slow states (display off, quiet hours, battery) in short info panels; pages refresh every 10 s while the window is armed or open; the firmware failure backoff is capped at 1 hour in fw-v1.2.9.
**Depends on**: Phase 77's fast window (`server/wizard_fast.py`, on main). The backoff cap ships with fw-v1.2.9 (Phase 77 frame pages, PR 1098).
**Requirements**: CHK-01, CHK-02, CHK-03, CHK-04, CHK-05
**Success Criteria** (what must be TRUE):

  1. After a listed visit or action, the frame's first check-in starts a 10-minute window in which every answer's `sleep_s` is at most 15 s; a new visit or action re-arms it; an arming no check-in picks up within 15 minutes is dropped; quiet hours, battery critical and battery low win; the display-off cadence (now 15 minutes) does not.
  2. The wizard's fast check-ins use the same 15 s and 10 minutes, restarted by each completed wizard step.
  3. Turning the display off, turning quiet hours on and tapping the Home battery icon each show the owner-approved info panel, in English and French.
  4. Pages refresh every 10 s while the window is armed or open; an automatic refresh never arms or extends it.
  5. The firmware caps its failure backoff at 1 hour (host tests), released in fw-v1.2.9.
  6. The cadence rules and their battery cost are in `ARCHITECTURE.md`; the EE04 is seen checking in about every 30 s (15 s sleep plus the wake) for 10 minutes after a visit, then every 5 minutes.

**Decisions**: `83-CONTEXT.md` (owner, 2026-12-16).
**Not in this phase**: Wi-Fi light sleep (SEED-025, v1.5), waking during quiet hours, a shorter normal interval, battery measurements (Phase 78, v1.5).
**Plans:** 6/6 plans complete (3 waves)

Plans:
- [x] 83-01-PLAN.md — One fast window for reactive mode and wizard, in the sleep composition; display off 15 min (wave 1)
- [x] 83-02-PLAN.md — Arming from visits and actions (app and Console), never from auto-refresh (wave 2)
- [x] 83-03-PLAN.md — Pages refresh every 10 s while armed or open; next-wake estimate knows the window (wave 2)
- [x] 83-04-PLAN.md — The three animated info panels in the personal app, per the approved mockup (wave 2)
- [x] 83-05-PLAN.md — Firmware backoff capped at 1 hour, released in fw-v1.2.9 (wave 1, release owner-gated; code merged, the release goes out with fw-v1.2.9)
- [x] 83-06-PLAN.md — ARCHITECTURE.md cadence rules, deploy, EE04 live check, verification (wave 3)

### Phase 84: Beta Telemetry and Tester Feedback

**Goal**: The first frames reach beta testers around 2026-12-25. From then on the owner learns from them without visiting their homes: one Console view per beta frame and one fleet summary that bring together what the frames already report (check-ins and missed check-ins, battery level and its daily drop, crashes and failed wakes, Wi-Fi failures, update results, display redraws, quiet hours and display off), plus a feedback channel in the personal app where a tester says what works, what does not and what they would like, with the frame's state attached automatically. The owner gets the information he needs to decide the next fixes and to start the v1.5 battery work (Phase 78, SEED-019) from field data.
**Depends on**: Phases 72 and 75 (diagnostics already stored), Phase 77 (the testers' accounts and frames), Phase 83 (the cadence rules that make check-ins readable). Server and companion only by default; a firmware field is added only if discuss-phase finds a gap that matters.
**Requirements**: TEL-01, TEL-02, TEL-03, FBK-01, FBK-02, FBK-03
**Success Criteria** (what must be TRUE):

  1. The administrator sees, for each frame, a health summary over a chosen period (24 h, 7 days, since delivery) built from the stored telemetry: check-ins expected and received, battery level and drop per day, crashes, failed wakes, Wi-Fi failures, update results, redraws; and a fleet view that ranks frames by what needs attention.
  2. Every telemetry field the frames already send is read somewhere useful, or its absence from the views is a recorded choice (no field collected and never looked at).
  3. A tester can send feedback from the personal app in a few taps (a mood or rating, a free text, optionally a photo of the frame), in English and French; the frame's state at that moment is attached without the tester typing it; the owner sees the feedback in the Console, per frame and as a list, and can mark it read or done.
  4. The owner can export the telemetry summary and the feedback for his own analysis (CSV or JSON), from the Console, without SSH.
  5. Privacy: the feedback, any photo and the new views are described on `/frame-data` and in `COMPLIANCE.md` (what is kept, how long, who sees it), in English and French; nothing new identifies a home (no SSID, BSSID or location), as DIAG-02 already rules.

**Open before the first beta frame leaves home (owner, legal reading)**: telemetry about other households is personal data under the owner's own answers in `COMPLIANCE.md` ("Frame telemetry" section). The owner has answered the reviewer's questions himself, but the legal reading (CNIL/GDPR, ideally confirmed by a lawyer) is still open, and the checklist item "the setup flow and the frame's label link to `/frame-data`" is still unchecked. Tester feedback (free text, photos) adds new personal data and needs the same reading. This phase records the outcome; it does not replace it.
**Decisions to take at discuss-phase**: where the feedback entry sits (Home, the frame page, a prompt after N days), whether a photo is allowed, retention of feedback, whether the owner is notified of new feedback (e-mail is out of scope today: in-app only), the list of health indicators and their thresholds, and whether a short bounded frame log (LOG-01, v2) is pulled forward.
**Not in this phase**: battery reference and discharge measurements (Phase 78, v1.5), third-party analytics or telemetry services (out of scope), Wi-Fi light sleep (SEED-025, v1.5).
**Plans:** 8/8 plans complete (5 waves). Locked decisions in 84-CONTEXT.md override criterion 3 and 5 wording: free text only, no rating, no photo.
- Wave 1: [x] 84-01 feedback store (fleet.db schema 8, retention, deletion with author); [x] 84-02 update events + frame health read model
- Wave 2: [x] 84-03 Fleet "À surveiller"; [x] 84-04 Diagnostic period and counts; [x] 84-05 Home pill, invitation, feedback sheet
- Wave 3: [x] 84-06 Console Retours
- Wave 4: [x] 84-07 CSV exports
- Wave 5: [x] 84-08 /frame-data, COMPLIANCE.md, docs

### Phase 85: Global Audit Before Delivery

**Goal**: The last phase of v1.3 looks at the whole product as the testers and the owner will live with it, and leaves it clean. One audit pass covers UX (the tester's journey from the box to the first plane, the personal app, the frame's own screens), UI (the design system, light and dark, phone and desktop, English and French), security (device protocol, companion, Console, update path, deploy and secrets, since Phase 66), code quality and tidiness (dead code, duplication, function size, naming, comments, test quality and coverage, mypy and ruff exceptions), architecture and documentation (`ARCHITECTURE.md`, `deploy/README.md`, `COMPLIANCE.md` against the code), and the firmware. Each finding is fixed, or recorded with the owner's decision.
**Depends on**: Phases 76, 77, 83 and 84 merged (the audit reads the code that ships to the testers). It can start on the parts that are already final.
**Requirements**: AUD-01, AUD-02, AUD-03, AUD-04
**Success Criteria** (what must be TRUE):

  1. One audit register lists every finding with its area (UX, UI, security, code, docs, firmware), severity, evidence and outcome (fixed with a PR, or kept with the owner's decision); no critical or high finding stays open.
  2. The UX and UI parts are run on the deployed site, on a phone and a desktop, in English and French, light and dark, following the tester's real journey, with screenshots for each finding.
  3. The security part re-checks the Phase 66 areas against everything added since (Wi-Fi setup, the wizard and the first-owner rule, frame preparation, calibration, the reactive cadence, feedback and exports).
  4. The code part ends with the CI gates green and tightened where the audit allows (coverage floor, function size, type checks), and dead code removed.
  5. A short closing note says what changed, what was kept and why, and what goes to v1.4 or v1.5.

**Decisions to take at discuss-phase**: the audit's order and depth per area, which model runs it (the UI/UX audit of 2026-12-14 is the format to reuse: register in a doc, fixes in grouped PRs), and whether it runs before 25 December or right after, given the delivery date.
**Not in this phase**: new features, a redesign, a lawyer's review (the owner's own action).
**Plans:** 8/8 plans complete (5 waves)

Plans:
- [x] 85-01-PLAN.md — Security re-check of the Phase 66 areas and every surface added since; held high/critical outside the repo (wave 1)
- [x] 85-02-PLAN.md — UX/UI walk: deployed site on the owner's Mac, local seeded copy for sign-up/wizard/preparation, frame screens from renders, iPhone confirmation; held items only outside the repo (wave 1, checkpoint)
- [x] 85-03-PLAN.md — Code quality with measured gate baseline, docs against code, firmware code reading; held items only outside the repo (wave 1)
- [x] 85-04-PLAN.md — Record every held item as a SEC- placeholder, compile 85-AUDIT.md, owner triage of medium/low rows, D-16 and prose-only doc exemption decisions (wave 2, checkpoint)
- [x] 85-05-PLAN.md — Security fixes: every held item (any area, firmware via signed release) on neutral PRs then deploy, medium/low grouped PR then owner-approved deploy (wave 3, checkpoint)
- [x] 85-06-PLAN.md — UX/UI fixes and visible security rows after owner-approved mockups, tester journey first, owner-approved deploy per batch (wave 4, checkpoint)
- [x] 85-07-PLAN.md — Docs fixes with consistency and served-page tests, 85-06 doc handovers; non-security high/critical firmware fixes and signed release (wave 4, checkpoint)
- [x] 85-08-PLAN.md — Doc handover pickup, code tidiness and dead code, gates tightened to the measured state (RUF100 enforced, E402 kept), final owner-approved deploy, final register and closing note (wave 5, checkpoint)

### Phase 86: Account and Data

**Goal**: Before the first frame reaches a tester, a person can erase their SkyPane account and the personal data tied to it without asking anyone, and the administrator can do it for them. A red "Delete my account" row on the Account page opens a short confirmation and ends on a "Account deleted" page; the Console's "Delete user" works for an owner too. The person's frames go to Retired with their data wiped, their places, sessions, memberships and Auth0 identity are erased, and the audit log keeps the event with the address replaced.
**Depends on**: Phase 77 (accounts and frames as testers will have them); PR 1122 (public `/frame-data`). Found by the data-compliance check of 2026-12-16.
**Requirements**: DEL-01, DEL-02, DEL-03, DEL-04, DEL-05, ACC-01, ACC-02
**Success Criteria** (what must be TRUE):

  1. A signed-in person who is not the last active administrator deletes their account from the Account page (phone and desktop), confirms once, is signed out and sees the done page; signing in again with the same address is refused like any unknown address.
  2. The Console deletes any account but the signed-in administrator's and the last active administrator's, owners included, with the table-form confirmation of the approved mockup.
  3. After a deletion: no row of `fleet.db` but the redacted audit rows names the person; each frame they owned is a retired pending row whose directory and history archives are gone; frames they only co-managed keep everything but the membership; the Auth0 user is gone or the failure is audited.
  4. `/frame-data` and `COMPLIANCE.md` say how to delete, what is erased and that backups age out within 14 days, in English and French.
  5. Interrupting the deletion at any step leaves the database and the files as they were (tests with injected failures).
  6. From the Account page a person changes their password: Auth0 asks for the current one first, then the new one, and the person lands back on Account with "Password changed".
  7. From the Account page a person changes their e-mail address: they confirm their password at Auth0, the new address becomes their sign-in and the Account page shows it, and Auth0 sends a confirmation link to it.

**Decisions**: `86-CONTEXT.md` (owner, 2026-12-16); mockups in project files `suppression-compte/` and `compte-auth0/maquettes-v1/` (approved 2026-12-16).
**Not in this phase**: journald and Caddy log retention, a data export, the lawyer's reading.
**Plans:** 8/8 plans complete (4 waves)

Plans:
- [x] 86-01-PLAN.md — Audit-log redaction: schema v7 and the redaction helper (wave 1)
- [x] 86-02-PLAN.md — One account deletion: frames retired and emptied, places, user row, archives (wave 2)
- [x] 86-03-PLAN.md — Auth0: delete the sign-in identity (wave 2)
- [x] 86-04-PLAN.md — Personal app: Delete my account row, confirmation and done page (wave 3)
- [x] 86-05-PLAN.md — Console: delete a person who owns a frame, table-form confirmation (wave 3)
- [x] 86-07-PLAN.md — Account: change my password after a fresh sign-in (wave 3)
- [x] 86-08-PLAN.md — Account: change my e-mail address after a fresh sign-in (wave 3)
- [x] 86-06-PLAN.md — Privacy text, docs, deploy and verification (wave 4, owner steps)

## Progress

**Execution Order:**
Phases 71, 72 and 74 may start together (71 and 72 order their `history.db` schema steps; 74 touches no firmware behaviour). Phase 73 follows 72. Phase 75 follows 72 and 73; Phase 76 follows 75. Phase 77 follows 74 and 76. Phase 78 follows 71 and 74, with the live frame's discharge after the Phase 47.1 baseline window (moved to v1.5). Phase 84 follows 77 and 83; Phase 86 follows 77 and goes before the first beta frame leaves; Phase 85 comes last, after 76, 77, 83, 84 and 86.

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 71. Battery History Retention and Fleet Read-Out | v1.3 | 10/10 | Complete    | 2026-12-08 |
| 72. Diagnostics Server and Privacy Disclosure | v1.3 | 8/8 | Complete | 2026-12-02 |
| 73. Fleet-Aware Update Policy and Release Safety | v1.3 | 13/13 | Complete    | 2026-12-06 |
| 74. Frame Preparation from the Admin Console | v1.3 | 17/17 | Complete    | 2026-12-11 |
| 74.1. Frame Preparation Self-Test and Live Flashing Detail | v1.3 | 15/15 | Complete | 2026-12-14 |
| 74.2. Per-Frame Screen Calibration | v1.3 | 15/15 | Complete    | 2026-12-14 |
| 75. Firmware Release 1 (Frame Observability) | v1.3 | 6/6 | Complete | 2026-12-11 |
| 76. Firmware Release 2 (Wi-Fi Setup Without a Cable) | v1.3 | 9/9 | Complete | 2026-12-16 |
| 77. Getting-Started Wizard and Gift Frames | v1.3 | 8/8 | Complete | 2026-12-18 |
| 78. Battery Reference and Validation per Hardware Type | v1.5 | 0/TBD | Moved to v1.5 | - |
| 79. Flat Console (Sidebar Layout) | v1.3 | 11/11 | Complete | 2026-12-14 |
| 80. One Kind of Frame (Live Frame Unification) | v1.3 | 3/3 | Complete | 2026-12-11 |
| 81. Server-Level Metrics Store (System View Describes the Server) | v1.3 | 4/4 | Complete | 2026-12-11 |
| 82. Flat Console on Phone | v1.3 | 8/8 | Complete | 2026-12-15 |
| 83. Faster Frame Check-Ins | v1.3 | 6/6 | Complete | 2026-12-16 |
| 84. Beta Telemetry and Tester Feedback | v1.3 | 8/8 | Complete | 2026-12-17 |
| 85. Global Audit Before Delivery | v1.3 | 8/8 | Complete | 2026-12-18 |
| 86. Account and Data | v1.3 | 8/8 | Complete | 2026-12-17 |
