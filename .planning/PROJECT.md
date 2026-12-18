# SkyPane

## What This Is

An e-ink wall/desk frame that shows the real-time flight taking off or landing near it. v1 detects traffic on Paris-Orly (ORY) runway 3; v1.2 turns it into a fleet platform where several users each own frames of different hardware types, placed anywhere in France, each with its own detection mode. Built on the same "wake → poll → display → deep sleep" architecture as the flightportrait reference project, running on battery power, with a small always-on cloud server generating the display images. The frame is a single-view (plane-only) device; the RER view has been dropped from the project (2026-10-28).

**Milestone status (2026-09-30):** V1.0 (MVP) is complete and archived. V1.1 is now being scoped around field battery viability and companion interface polish.

## Core Value

Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.

## Current Milestone: v1.1 Battery and Companion!

**Goal:** Make the battery-powered frame viable for daily field use and refine the companion's day-to-day experience.

**Target features:**
- Measure and model the split between per-wake consumption and deep-sleep leakage.
- Choose a production wake interval and determine whether a higher-capacity battery pack is warranted.
- Polish the companion interface through a focused usability and visual-consistency walkthrough.

## Shipped Milestone: v1.3 Ready to give (2026-12-18)

Shipped and archived in `.planning/workstreams/v1-3/milestones/` (17 phases, 71 to 86 with 74.1 and 74.2; 157 plans; Phase 78 moved to v1.5). A frame can now be prepared from the admin Console, handed to a relative, set up with a phone only (Wi-Fi without a cable, getting-started wizard), updated automatically behind a safety net, watched through telemetry and tester feedback, and its owner can delete their account and data. A global audit closed the milestone (73 findings, 60 fixed). Audit status tech_debt, no blocker. v1.1 (Phase 47.2) is still open; v1.4 Photo is next.

## Shipped Milestone: v1.2 Fleet (2026-12-01)

Shipped and archived in `.planning/workstreams/v1-2/milestones/`; tagged before v1.1 by owner decision (v1.1 is closed separately). v1.3 followed (workstream `v1-3`). The text below is kept as the milestone's original scope.

Runs in parallel with v1.1 (Phase 47, field validation, still open and untouched). Its planning artifacts live in the `v1-2` workstream (`.planning/workstreams/v1-2/`); phase numbering continues after Phase 47, starting at Phase 48.

**Goal:** SkyPane becomes a fleet platform: several users each own frames of different hardware types, placed anywhere in France, each frame with its own detection mode, managed by an admin from a remote console.

**Target features:**
- User / device / hardware-type / location model with roles (admin, user), and migration of the current frame.
- Firmware registry and OTA indexed by hardware type first.
- Common, versioned image format (width, height and palette in the header), backward compatible with existing frames.
- Per-device config, image and state in the BYOS server and the poll loop, with a global request budget (≤ 1 request/s) and zone grouping.
- Two detection modes per device: airport + runway of choice, or aircraft around a position.
- Auth0 sign-in (authorization code + PKCE, no extra crypto dependency), account ownership of devices, pairing of a new frame; shared password kept temporarily as a fallback.
- Admin console for remote fleet management; users get a reduced view and fewer options.
- Per-hardware-type rendering, battery and health, plus a credits page for the data sources.
- Selection and validation of a second hardware type (not chosen yet).
- Comment-history guard debt.

**Key context:** small fleet (the owner and a few relatives) on the same OVH VPS; adsb.fi / adsb.lol / adsbdb usage constraints apply (research of 2026-10-28); phases 1–7 are tested against a simulated hardware type, only the second-hardware phase needs a purchase.

## Next Milestone: v1.4 Photo (scoped 2026-12-18)

Scoped with the owner on 2026-12-18 through `/gsd-new-milestone`, after most of v1.3 "Ready to give" shipped. Planning artifacts live in the `v1-4` workstream (`.planning/workstreams/v1-4/`); phase numbering continues after v1.3 (last Phase 86), starting at Phase 87. v1.3 closed on 2026-12-18. Sources: SEED-013, SEED-023, `.planning/notes/photo-mode-concept.md`; SEED-016 is out of this milestone.

**Goal:** A frame can show still pictures instead of planes: the owner's own photos or an artist's collection, rotating at a chosen pace, fitted to the frame's visible window and orientation, without the admin ever seeing a user's photo.

**Target features:**
- Frame profile set by the admin in the Console at preparation: Photo, Plane, or Both (early testers only, never sold). Photo and Plane frames have one fixed mode; only the admin changes the profile. A Both frame switches mode freely in its settings.
- Getting-started wizard: a "Planes or photos?" step for a Both frame; the photo path skips the place step.
- Own photos uploaded from the companion, 50 per frame; each upload is reduced to panel size and recompressed, the original is never kept.
- One provided collection: the artist collection (Atelier Jacqueline Suzanne) under a written agreement, credited and withdrawable. Per frame the source is either "my photos" or the collection, never mixed. The artist's images are stored on the server only, never in the repository.
- Rotation per frame: hourly, 6 h, 12 h or daily (daily by default), random without repeats or upload order; the frame wakes at the rotation pace (server-driven sleep, no new firmware expected).
- Fit: fill the frame's calibrated visible window by default, adjustable crop, 6-colour preview before saving; skin tones tested before the rendering is frozen. Photo rendering is a separate path: plane rendering and its golden fixtures stay untouched.
- Orientation per frame (portrait, landscape, upside down) in photo mode only; the plane screen is unchanged.
- A "my photos" frame with no photo shows an invitation screen ("Ajoutez vos photos" + QR code to the upload page), in the frame-screens style.
- Privacy: only the owner and co-managers see photos, never the admin; deleting a photo removes the file; account deletion removes all photos; `/frame-data` and `COMPLIANCE.md` describe photo storage; backup scope decided.
- Last step: the repository switches to private (SEED-023, pre-flip gate re-run at that date).

**Out of this milestone:** short messages with photos (MSG-01), public-domain collections, the user-chosen power-saving mode (SEED-016, revisit with v1.5 telemetry).

## Requirements

### Validated

- [x] User can see flight number, airline, and destination for the next plane departing from Orly runway 3 (Phase 2, 02-05 Task 3 — on-glass verified 2026-08-26)
- [x] User can see flight number, airline, and origin for the next plane landing on runway 3 (Phase 2, 02-05 Task 3 — on-glass verified 2026-08-26 with a real flight, DAH1112 from Béjaïa)
- [x] Plane view updates one flight at a time, as real aircraft use runway 3, detected via free public ADS-B aggregator APIs — not a fixed schedule (Phase 2, 02-05 Task 3 — real end-to-end pipeline confirmed against the live OVH deployment)
- [x] Device wakes on a schedule, polls the server over HTTPS, downloads a new image if one is available, displays it, then returns to deep sleep (mirrors flightportrait's wake/poll/backoff model) (Phase 1, 01-01..01-07 on real hardware against the stub server, 2026-08-26; against the real OVH deployment since 02-05; the wake interval became web-configurable in Phase 11 and the off-state cadence was pinned by Phase 12 — reconciled here 2026-09-06, the Active → Validated move had never been replayed)
- [x] User can see a low-battery indicator on the frame when the battery is running low (Phase 5, DEVICE-04 — 05-02 server half, 05-03 device half with the calibrated ADC read, icon confirmed on real glass 2026-08-27; reconciled here 2026-09-06)
- [x] Device runs on battery power for v1 (no wall power, no solar) (in daily use on battery since the Phase 1 flash, telemetry `X-Battery-Mv` on every poll; the *measured* multi-day viability is DEVICE-05, still open — this line validates the constraint, not the measurement; reconciled here 2026-09-06)
- [x] Server (small cloud VPS) ingests public ADS-B aggregator data for runway detection, renders display images, and serves them via a poll protocol the device calls (Phase 2 end to end on the OVH VPS-1 since 2026-08-26, Phase 4's gated deploy since then; the "fetches RER data" clause of the original line is v2 and moved to Active below — reconciled here 2026-09-06)

### Active

- [ ] (v1.1) Device battery consumption is measured well enough to distinguish per-wake energy from deep-sleep leakage.
- [ ] (v1.1) The production wake interval and battery-pack decision are documented from measured field data.
- [ ] (v1.1) The companion interface is improved from a focused usability and visual-consistency walkthrough.
- [x] (v1.2, shipped 2026-12-01) Several users each own frames of different hardware types, anywhere in France, each with its own detection mode (airport + runway, or aircraft around a position).
- [x] (v1.2, shipped 2026-12-01) An admin manages the whole fleet remotely from a console; ordinary users see only their own frames with fewer options.
- [x] (v1.3, shipped 2026-12-18) A frame can be prepared by the admin, given to a relative and set up with a phone only, then watched, updated and supported from afar; a person can delete their account and data.
- [ ] (v1.4) A frame shows the owner's photos or an artist collection instead of planes, per frame profile, with rotation, fit and orientation, and photos visible only to the owner and co-managers.
- [ ] (v2/later) Companion phone app can push a short message that appears on the frame

### Out of Scope

- Solar charging — deferred until real battery life and frame placement are known; indoor solar is unreliable without a well-lit window
- Public flight-data/schedule API (e.g. AeroDataBox) as the plane-detection source — reversed after scoping: the actual goal is "the specific plane using runway 3 right now," which schedule APIs don't expose (no runway/operational data); local ADS-B detects real aircraft directly
- Wall power — battery-only for v1, to force realistic power-budget decisions early
- Freshness timestamp / graceful stale-offline handling on the display — explicitly deferred by user for v1 despite research flagging it as a risk (frame could show stale data without indicating it); revisit if staleness becomes a real problem
- Additional views (weather, transit lines, etc.) — the frame stays a single plane view to preserve focus
- RER view and physical button view-switching — dropped from the project (2026-10-28); no RER content anywhere
- Status LEDs, on-device settings/menu UI, gate/terminal/check-in fields, push notifications to phone, animated transitions — anti-features that would make the frame read as a gadget rather than ambient art

## Next Milestone (planned): v1.1

Earmarked by the developer on 2026-09-24, to be opened with
`/gsd-new-milestone` once v1.0 (including the audit remediation,
Phases 32–41) is complete. Scope seeds:

- **SEED-007** — second discharge run, to separate per-wake energy from
  deep-sleep leakage.
- **SEED-008** — choose the real field wake interval together with the
  battery pack (keep the 3000 mAh pack or move to a bigger one).
- ~~SEED-009 — remote firmware update (OTA)~~ — promoted 2026-09-25 to
  Phase 42 of milestone **v1.0** at the developer's request; it is no
  longer v1.1 scope. See `.planning/ROADMAP.md`'s Phase 42 entry.

## Context

- **Reference project**: [flightportrait/frame](https://github.com/flightportrait/frame) — 13.3" E Ink Spectra 6 display (1200×1600, color), ESP32-S3 (reTerminal E1004 or XIAO ESP32-S3 Plus + EE02 driver board), microSD for offline images, BLE Security 2 provisioning, exponential-backoff polling (caps at 6h), SHA-256 verified downloads, persistent error logging, 3-endpoint HTTPS polling protocol (`docs/PROTOCOL.md`), reference Python server included. The device never accepts incoming connections — poll-only, no open ports.
- **Plane detection approach**: free public ADS-B aggregator APIs, geofenced to runway 3's flight path, detect real aircraft directly (one plane at a time, departure or arrival depending on current wind-driven runway configuration), rather than pulling a schedule from a public flight-data API. Originally planned around a local RTL-SDR receiver; Phase 1 plan 01-04 validated the aggregators clear the coverage bar (~92min real traffic, 38/37 distinct aircraft, 2/2 on-ground) with no RTL-SDR hardware needed — corrected here 2026-08-26 at Phase 1 close, see Key Decisions. **Correction (2026-08-27):** adsb.fi is now the sole default provider — airplanes.live discontinued its free API tier that day; see Key Decisions. **Correction (2026-08-27, later the same day):** adsb.lol was added as a second default provider alongside adsb.fi, so a production poll now cross-validates two independent sources instead of running single-source; see Key Decisions.
- **Address / reception feasibility**: <street-address> — this commune borders/partially contains Orly airport itself; runway 3 (the 08/26 runway, ~3,320m) is close by. Low-altitude ADS-B coverage at this range was validated early with real traffic against the two aggregators above, confirming reception is reliable without needing dedicated RTL-SDR hardware.
- **Airport**: Paris-Orly (ORY), specifically runway 3
- **Motivation**: equal parts satisfying hardware build / ambient art piece, and genuinely useful daily tool (e.g. glancing at which plane is using the runway right now)

## Constraints

- **Budget**: Hardware ≤ €300 total (display + compute) — user-set ceiling, roughly matches flightportrait-class hardware cost
- **Power**: Battery-only for v1, no solar, no wall power — indoor solar placement is unreliable, and the user wants real battery-life data before considering solar
- **Server hosting**: Small always-on cloud VPS, not a home server — a home server/Raspberry Pi is only reachable while powered and networked; the device should always find a reachable server

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Free public ADS-B aggregator APIs (airplanes.live primary, adsb.fi secondary), geofenced to runway 3, instead of a public flight-data/schedule API or a local RTL-SDR receiver | The real goal is "the specific plane using runway 3 right now" (departure or arrival) — schedule APIs don't expose runway/operational data; ADS-B detects real aircraft directly. Originally planned around a local RTL-SDR receiver, but Phase 1 plan 01-04 validated the free aggregators clear the coverage bar with no dedicated hardware needed | Validated 2026-08-05 (01-04): ~92min real traffic, 38/37 distinct aircraft ≤3000ft, 2/2 on-ground; no RTL-SDR ordered. Superseded 2026-08-27 — the provider-ordering half only, see row below. |
| Hardware mirrors flightportrait (13.3" E Ink Spectra 6 + ESP32-S3-class board) | Proven reference design, fits the €300 budget | — Pending |
| Battery-only power for v1, defer solar | Indoor solar reliability is unknown until placement and battery life are validated | — Pending |
| Physical button switches plane/RER view and triggers a fresh poll | Matches flightportrait's wake/poll/deep-sleep model while giving on-demand refresh on interaction | Superseded 2026-08-11 — deferred to v2, see below |
| Server on a small cloud VPS, not a home server | Reliability — the device should always find a reachable server, not one that depends on home power/network uptime | — Pending |
| No freshness timestamp / stale-data indicator in v1 | User explicitly chose to keep v1 simpler and accept the risk, despite research flagging this as a common pitfall (device could show stale data with no indication) | — Pending, revisit if staleness becomes a real problem |
| Defer RER view and physical button view-switching to v2; v1 ships single-view (plane-only) | User-requested scope reduction to focus v1 on shipping the plane view well rather than two views at once; ROADMAP.md's Phase 3 (RER View) removed, old Phase 4 renumbered to Phase 3 and trimmed to just the low-battery indicator (DEVICE-04) | Decided 2026-08-11 |
| OVH VPS-1 instead of Hetzner CX22 for hosting | Same spec/price class; user explicit redirect after a live price/locale comparison; D-P2-06 already left infrastructure specifics to discretion | Deployed and live-verified 2026-08-25/26 (`<public-host>`) |
| Device NVS partition is never cleared by a normal app-region firmware flash | Discovered live during 02-05 Task 3: after repointing firmware at the real server, the device kept sending a bearer token issued by the Phase 1 local-stub server, since only the app region (not the `nvs` partition at 0x9000) is rewritten by `flash.sh`. The firmware also never detects/clears a stale token on a 401 — it just retries with the same one forever under backoff | Fixed by erasing the NVS region directly (`esptool erase-region 0x9000 0x6000`); worth remembering for any future backend/secret rotation on already-flashed hardware |
| adsb.fi promoted to sole default ADS-B provider; the airplanes.live entry retained in `server/plane/detect.py` as an explicit `--provider` opt-in but never queried by an automated poll | airplanes.live discontinued its free API tier on 2026-08-27, gating access behind running a feeder, a paid sponsorship, or a commercial licence — all three declined. adsb.fi independently cleared the same Phase 1 coverage bar (see `adsb-test/RESULTS.md`: 38 vs 37 distinct aircraft ≤3000ft, 2/2 on-ground, both PASS), and staying on a free source preserves the original reason for choosing free aggregators over a paid schedule API. adsb.fi's median position-update gap (36.2s) is slower than airplanes.live's (22.4s), and RESULTS.md also recorded one sample error for adsbfi against zero for airplaneslive over that window; RESULTS.md's own verdict already judged the cadence miss immaterial against the device's multi-minute refresh cycle — this is not a claim that adsb.fi is the better provider, only that it independently clears the same bar | Decided 2026-08-27 and live-verified the same day — the production airplanes.live endpoint returns HTTP 403, adsb.fi returns HTTP 200. Tradeoff accepted: one default provider, no automatic fallback, so an adsb.fi outage renders the Empty state. Superseded 2026-08-27 (later the same day) — the single-default-provider half only, see the row below. |
| adsb.lol registered as the second default ADS-B provider behind adsb.fi | The runway3-false-positive fix built per-poll cross-source validation that could never run with one default source; adsb.lol is CC0, drop-in compatible with the existing provider abstraction, and live-verified — with the disclosed future-API-key caveat named honestly | Decided 2026-08-27. Tradeoffs accepted: two requests per cycle instead of one, and a genuinely reachable disagreement branch that holds the panel rather than guessing (D-04's "leave the panel alone") |
| Device wake interval (`SKYPANE_SLEEP_S`) made web-configurable, delivered via the existing `/device/v1/display` poll response, layered underneath Phase 10's quiet-hours `sleep_s` extension rather than replacing it | `SEED-002`'s own recommended delivery mechanism; avoids SSH-only edits + a service restart for a setting the developer already needed to change by hand during Phase 5's battery run | Decided and shipped 2026-09-04 (Phase 11, 4/4 plans). Bounds locked to 60-3600s — the 60s floor reuses `firmware/main/Kconfig.projbuild`'s existing `FP_MIN_REFRESH_SPACING_S` engineering margin, corrected live from an initial ungrounded "10s" auto-guess. Settings-page pre-fill reads `SKYPANE_SLEEP_S` from the process environment (same pattern as the companion password), not by parsing `skypane.env`. Real consequence: the deployed `SKYPANE_SLEEP_S=30` is now below the form's own floor and can no longer be re-entered through the web UI (shows the placeholder instead). Verified 22/22 automated + 1/1 human must-haves; 0 open security threats (`11-SECURITY.md`) |
| Scheduled quiet hours (curfew) pauses the wake/poll/display cycle by extending the server-computed `sleep_s` past the window's end, instead of keeping the normal wake cadence and only skipping the display refresh | `SEED-001`'s own premise assumed the fuller pause needed firmware changes; corrected live during `/gsd-discuss-phase 10` — `sleep_s` is already a fully server-controlled, per-response value the firmware just deep-sleeps for, so the bigger battery win needed zero firmware changes. Promoted ahead of its original trigger (Phase 5's still-pending real battery-discharge verdict) at the developer's direct request | Decided and shipped 2026-09-03 (Phase 10, 5/5 plans). One recurring Europe/Paris start/end window + independent enabled flag, set on the companion Settings page; a dedicated "QUIET HOURS / Back at HH:MM" panel screen at window entry, no symmetric screen at exit. DST-safe window arithmetic duplicated byte-for-byte across `server/device_config.py` and the vendored, stdlib-only `stub-server/byos_server.py`. Verified 27/28 automated + 2/2 human must-haves; 0 open security threats (`10-SECURITY.md`) |
| The companion may create illustration/identity keys at runtime, in a `state_dir` registry, instead of only editing the git-tracked `_ICAO_AIRLINE_PREFIXES` / `_ILLUSTRATION_TARGETS` tables | Closing a coverage gap from the web UI is impossible otherwise: those two tables are coupled by a test drift guard and only change through a commit and a redeploy. The runtime registry is consulted *after* the static table, so the curated source stays authoritative and a later upstream correction wins (with the superseded manual entry flagged, never silently dropped). This is the project's first runtime-mutable identity state — previously `illustration_overrides/` could only replace the pixels of an already-known key, never mint one | Shipped Phase 13, verified 14/14 must-haves (`13-VERIFICATION.md`) |
| `enrich.airline_from_callsign()` gives up its documented purity (pure, no I/O, returns only fixed-table values) so it can consult that registry | Unavoidable consequence of the decision above. The safety invariant did not disappear — it moved upstream to `manual_resolutions.add_entry()`'s positive slug allowlist, re-applied on every read, with a raw-name traversal guard in front of it (`normalise_airline_key()` is total and would otherwise reduce `../../etc/passwd` to the innocuous-looking slug `etc-passwd`). The downstream path-construction boundaries now carry the weight alone and were re-verified as sufficient | Shipped Phase 13; threat `T-hyy-01` re-argued rather than deleted, and `T-v26-02-01`'s validate-then-join property re-established over the widened membership set |
| CI test suite: split `companion/test_browser_ux.py` (96 checks) into a shared helper module plus 2 standalone harnesses (11 + 9 checks), joining the existing `scripts/run_all_tests.py` worker pool; stopped after 2 of the allowed 2-3 extractions rather than taking the optional 3rd (Flights, 8 checks) | Measured, not assumed: the ~30-40% CI-job wall-time gate was missed on every one of 5 local samples (9.1%-29.6%) AND on the real CI run that followed (PR #78: 3.8%-8.6%). Root cause identified and confirmed on real CI: 3 Chromium-launching harnesses now compete for the pool's 4 worker slots (only 1 did before), slowing every other harness 22-77% locally and similarly on the real 4-vCPU runner — a 4th concurrent Chromium (Flights) would very likely add contention rather than relieve it | Shipped Phase 31 (5/5 plans), verified 9/10 must-haves programmatically + 2/2 human (real CI: 24/24 harnesses green, no new flakiness). Explicit recommendation against opening a follow-up settings-mega-cluster decomposition phase under the current pool mechanism — `31-TIMINGS.md` has the full arithmetic |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-10-28, after starting milestone v1.2 Fleet platform (in parallel with v1.1) and dropping the RER view from the project.*
*Last updated: 2026-09-27, after Phase 40 (Companion architecture: routes, pages, templates, i18n keys) closed at 16/16 plans with verification passed (12/12 must-haves). An audit-remediation phase (CMP-01..09, plus developer-confirmed CFG-34/CFG-39/CFG-52), not a v1 user-facing requirement, so this document's Requirements section is unchanged. The companion now dispatches every route through one table (`companion/routes.py`) proven by a session-gating test against a committed pre-refactor baseline; static files are served through one `{route: path}` allowlist; every page reads a typed, lazy `PageContext`; `page_shell()` fills named templates instead of positional `%s`; no companion file sits over the file-length guard and no function over 80 code lines; CSS has zero duplicated selectors and zero hard-coded colours outside tokens; and every UI string is looked up by a stable message ID that can never silently drop its French translation on an English reword (`i18n.t()` now rejects a plain string outright). The battery chart draws through the shared `draw.py` module (CFG-39); the artwork drop zone's keyboard operability is measured, not assumed (CFG-52); and three ages on screen (Flights' "When" cell, Calendar's "refreshed Xm ago", Health's unresolved-prefix cells) now tick live via `<time data-relative>` (CFG-34) — the battery-trend tooltip is the one documented exception. Full suite: 3211 passed, 94.86% coverage.*
*Last updated: 2026-09-30, after starting milestone v1.1 Battery and Companion! The active scope is the two retained field-battery studies (SEED-007 and SEED-008) and companion interface polish (SEED-010).*
*Last updated: 2026-09-27, after Phase 38 (Efficiency: companion, poll cycle, storage) closed at 13/13 plans with verification passed. It was an audit-remediation phase (EFF-01..EFF-06), not a v1 user-facing requirement, so this document's Requirements section is unchanged. The companion now serves zstd-compressed, revalidatable static files (confirmed live: style.css 140 KB to 39 KB, 304 on revalidation) and each page loads only its own scripts. Each page request and each poll cycle uses one SQLite connection. The freshness tick answers 304 without rendering, `poll_state.json` is written once per cycle and only when it changed, and the fixed 1.1 s sleep between providers is gone. The before/after record is in `38-EFF-BASELINE.md`.*
*Last updated: 2026-09-22, after Phase 31 (CI test suite — parallelize `companion/test_browser_ux.py`) closed at 5/5 plans and merged to `main` as PR #78 (squash commit `8c6788a`). Test-infrastructure phase, not a v1 user-facing requirement — REQUIREMENTS.md and this document's Requirements section are unaffected. The one Key Decisions row added records the measured (not assumed) D-05 wall-time verdict, confirmed on both the local proxy and the real CI run that followed. Phase 30 (Aspect rebuilt) merged independently right after, as PR #79 — the two landed back-to-back on `main` from separate sessions; this PR carries only phase 31's own real-CI-confirmation follow-up (the original branch was squash-merged before that follow-up could land, so it is re-applied here fresh against current `main`). The v1.0 milestone's one still-open item this document knows of remains `DEVICE-05`, the unattended multi-day battery discharge run, deliberately deferred to "end of project" — worth revisiting now that the highest-numbered phase has closed.*
*Last updated: 2026-09-06, close-out pass after Phases 12 and 13 both landed on `main` (PRs #49/#50 and #51). Requirements list reconciled for the first time since Phase 2: four lines that had sat un-ticked under Active despite the phases delivering them (Phases 1, 2, 5) moved to Validated with their evidence; the original server line was split so its "fetches RER data" clause stays Active as v2 rather than being ticked along with the delivered ADS-B/render/serve half. The battery line is validated as a constraint held in daily use, explicitly not as the measured viability DEVICE-05 still owes. Phase 13's own footer facts stand: unmapped phase promoted from SEED-005, 14/14 must-haves in `13-VERIFICATION.md`, two review blockers fixed and 11 non-blocking warnings open in `13-REVIEW.md`. Phase 12 closed on glass 2026-09-06 with all three hold screens redesigned on the panel (recorded in `12-CONTEXT.md` D-03 and `hardware/BRINGUP-LOG.md`). The stale claim carried by an earlier footer — that `06.6.4.1-09-PLAN.md` was never executed — is reconciled: STATE.md and `06.6.4.1-09-SUMMARY.md` record that phase closed at 9/9 with its 28-item developer checklist passed. The v1.0 milestone's one genuinely open item remains `DEVICE-05`, the unattended multi-day battery discharge run.*

---
*Last updated: 2026-12-01, after closing milestone v1.2 Fleet (tag to be created after the close PR is merged).*
*Last updated: 2026-12-18, after scoping milestone v1.4 Photo (workstream `v1-4`, phases from 87) with the owner.*
*Last updated: 2026-12-18, after closing milestone v1.3 Ready to give (tag to be created after the close PR is merged).*
