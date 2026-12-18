---
gsd_state_version: "1.0"
milestone: v1.3
milestone_name: Ready to give
current_plan: N/A
status: Awaiting next milestone
stopped_at: Milestone v1.3 closed; tag created after the close PR is merged
last_updated: "2026-12-18T14:00:00.000Z"
last_activity: 2026-12-18
last_activity_desc: Milestone v1.3 audited (tech_debt, no blocker), completed and archived
state_head: ff06dd2e0815d61116c296204a6260a699372675
progress:
  total_phases: 17
  completed_phases: 17
  total_plans: 157
  completed_plans: 157
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-10-28) and `.planning/workstreams/v1-3/ROADMAP.md`

**Core value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.
**Current focus:** v1.3 shipped and archived; next milestone v1.4 Photo (workstream `v1-4`)

## Current Position

Phase: Milestone v1.3 complete
Plan: —
Status: Awaiting next milestone (v1.4 Photo is open in workstream `v1-4`)
Last activity: 2026-12-18 — Milestone v1.3 completed and archived (`milestones/v1.3-ROADMAP.md`, `milestones/v1.3-REQUIREMENTS.md`, `milestones/v1.3-MILESTONE-AUDIT.md`)

Progress: [██████████] 100%

## Progress

**Phases Complete:** 17 of 17
**Current Plan:** N/A

## Performance Metrics

- Total plans completed: 43 of 55 plans on disk (Phase 71: 10 of 10, Phase 72: 8 of 8, Phase 73: 13 of 13, Phase 74: 11 of 17, Phase 79: 1 of 7); Phases 75 to 78 have no plan yet. Counted from the plan and summary files on 2026-12-08.

**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 79 P03 | ~1 session | 3 tasks | 24 files |
| Phase 79 P04 | long | 3 tasks | 35 files |
| Phase 79 P05 | long | 3 tasks | 25 files |
| Phase 79 P06 | long | 3 tasks | 21 files |
| Phase 79 P07 | one session | 2 tasks | 12 files |
| Phase 79 P08 | one session | 3 tasks | 9 files |
| Phase 74.2 P01 | 45min | 3 tasks | 6 files |
| Phase 74.2 P03 | 40min | 2 tasks | 5 files |
| Phase 74.2 P04 | 60min | 3 tasks | 7 files |
| Phase 74.2 P05 | 45min | 3 tasks | 6 files |
| Phase 74.2 P06 | 70min | 3 tasks | 16 files |
| Phase 74.2 P07 | 75min | 3 tasks | 4 files |
| Phase 74.2 P08 | 75min | 3 tasks | 17 files |
| Phase 74.2 P09 | n/a | 3 tasks | 6 files |
| Phase 74.2 P10 | 1h | 3 tasks | 16 files |
| Phase 74.2 P11 | 1h | 3 tasks | 8 files |
| Phase 74.2 P12 | 75min | 3 tasks | 8 files |
| Phase 74.2 P13 | 2h | 2 tasks | 12 files |
| Phase 74.2 P14 | n/a | 3 tasks | 15 files |

## Accumulated Context

### Decisions

- [Phase 85]: closed 2026-12-18 (85-VERIFICATION.md, passed). Register 85-AUDIT.md: 73 findings, 60 fixed (#1163, #1165, #1166, #1167, #1169, #1171, #1172), UI-10 kept (not a defect), UX-10 to v1.4, UX-11, SEC-01 and FW-01..FW-09 to v1.5 (D-08). Security and UX/UI fixes deployed (runs 50279940933, 50293755676); the final deploy of #1171 and #1172 is recorded in sections/code.md.
- Phase numbering continues from v1.2 (Phase 70); Phase 70.1 belongs to v1.4 and is not used here.
- Owner request of 2026-12-16: two last phases close v1.3, Phase 84 (beta telemetry and tester feedback; the legal reading of telemetry about other households is still open) and Phase 85 (global audit: UX, UI, security, code, docs, firmware).
- Owner decisions of 2026-12-16: frames are delivered on 2026-12-25. Phase 83 (reactive check-ins) is v1.3; Phase 78 (battery reference) moves to v1.5 to use field battery data from telemetry; staying connected in Wi-Fi light sleep is v1.5 work (SEED-025).
- Owner decisions of 2026-11-29: automatic updates for every frame, the live one included; the safety net is an admin-promoted recommended release per type, a pause per release and type, and a breaker. No staged rollout, no soak delay (SOAK-01 is v2).
- Two firmware releases with one risk class each: Phase 75 observability only, Phase 76 Wi-Fi setup only. Each runs on the EE04 first, then on the live frame, then is promoted to recommended.
- Frame preparation (flash, provision, register, label) is done from the admin console (Phase 74); browser flashing over USB is that phase's first research question (the research had deferred it).
- Phase 79 (Flat Console, sidebar direction A) added on the owner's decision of 2026-12-06: a new phase of v1.3, Console only from 960px, personal pages and phone untouched.
- The open owner decisions of `research/SUMMARY.md` are settled at the discuss step of the phase the roadmap assigns them to.
- [Phase 80] Incident of 2026-12-09: the 80-03 poll and device-server changes were deployed while the live frame was still at the state root, so the poll stopped serving it (journal `fleet ok=2` then `ok=1`). Owner reports it fixed by Phase 80 on 2026-12-10. Lesson: before a plan removes a special case, check the production state it assumes, and deploy the data move first. Closed 2026-12-11: all three plans delivered (80-01 #875, 80-02 #877, 80-03 #880 to #926) and deployed (`dbc6d7e`); see 80-VERIFICATION.md.
- [Phase 73]: Phase 73 is deployed to production: three manual workflow dispatches on 2026-12-06 (08:15Z, 14:50Z, 16:42Z), released ahead of the 47.1 baseline window on the owner's explicit release, with the owner approving the `production` environment each time (the latest at 448ecd44 carries every merged Phase 73 change). 73-VERIFICATION.md does not reflect these deploys and still says nothing is deployed; it is sealed and describes the state when it was written. Verified passed, security audit SECURED (73-SECURITY.md). Three behaviours stay unverified on the real host and phone (see its behavior_unverified items).
- [Phase 79]: 79-03: pending wizard shows Pair as current step (Step 3 of 4), presentational only; Flash rendered plain (no flash data on frame row)
- [Phase 79]: 79-04: Console tables live in style-console-lists.css; Editor rows are grids that keep the table tags (no explicit roles needed); lead picture is airlines-lead, outside the row-picture contract
- [Phase 79]: 79-05: System list wrapper uses the reveal class (motion budget forbids new --motion-enter users); rows carry data-topic and strip_card_ids handles multi-card topics
- [Phase 79]: 79-06: the Console components page is /components/console (Fleet slug, admin only, console-only System footer link); the manifest console section is checked by the Console tests, not the drift test; the sweep treats an inset zero-blur spread as an edge
- [Phase 79]: 79-07: release surfaces are flat by CSS only; the policy type strip (44px) and the promote version (28px) stay as Phase 73's tests pin them; cards are two 1px hairlines, the rollout card in its state colour
- [Phase 79]: 79-08: the Console design system has one reference (references/console.md, order B, rules first); the other references keep a heading and a pointer, and its token, contrast, link, path, class and anchor claims are checked by companion/test_console_reference.py
- [Phase 75]: complete 2026-12-11. `fw-v1.2.3` (observability plus the energy bundle) runs on both frames and is the recommended release for both types after a pause drill. The owner shortened the soak to a few hours and closed the energy bound without measurement, because the bundle in the same release makes the comparison meaningless. See 75-VERIFICATION.md.
- [Phase 81]: added 2026-12-10 on the owner's decision: a server-level metrics store (`metrics.db` at the state root, written by the poll, read only by the Console System view) so System describes the server and not one frame; delivered 2026-12-10/11 in #909, #913, #915, #914 and the follow-up #918 (heartbeat moved into the store, per-frame `route_lookups` dropped); the owner chose back-fill for old data, and all of it is deployed (last deploy `9100774`)
- [Phase 74.2]: Per-frame margins and the calibration record live in fleet.db meta keyed by MAC (no schema change); validate refusals are (field, code) pairs, window_too_small, outside_panel and not_landscape on field window
- [Phase 74.2]: 74.2-03: a derived profile reaches a preview cache path only if equal to its registry profile except an integer window
- [Phase 74.2]: Top and bottom calibration rulers sit at columns 260, 400, 540 (not the quarters): 200 px rulers from adjacent edges would cross at the quarters
- [Phase 74.2]: FleetDevice.calibrating is false for a type that takes no window, so a stray record never removes the portrait frame from its zone
- [Phase 74.2]: Device server: pending frames served the calibration screen with a 60 s cap, 30 min counted from the first real fetch, registered first fetch recognised by the served bytes, pairing and retired screens cached by window with a new code when the window changes
- [Phase 74.2]: 74.2-06: a refused Console save re-renders the frame page (400) with the dialog open through FleetView.calibration; Back to the type's window is a second submit with formaction
- [Phase 74.2]: Plan 07: the Screen window dialog's button row wraps (one Console rule) so the French Back to the type's window button stays inside the 400 px dialog; frame page with dialog not added to SWEPT_CONSOLE_ROUTES (generated frame id)
- [Phase 74.2]: 74.2-08: the sample screen reuses the device-scoped frame preview route (no new route); the time left reads 'ends in N' via relative_future_text
- [Phase 74.2]: Photo reader fits a step per ruler (two-strip unmixing), averages agreeing rulers, rounds ceil(edge-0.6), adds a fifth refusal reason margin_over_limit; confidence threshold 0.6; accuracy measured on synthetic photos only
- [Phase 74.2]: 74.2-10: photo block below the four fields; reader refusals map to marks/slanted/rulers sentences; a reading with a non-integer side fills nothing; no stylesheet rule added
- [Phase 74.2]: 74.2-11: a save writes one frame.calibration audit line per call and ends the screen; the step controller posts save once, on leaving the step; the hold refusal applies to start only
- [Phase 74.2]: Plan 12: Save is leaving the calibration step (one save post); Skip posts finish after any start in flight; the step model has no clock, the server's state route ends a screen
- [Phase 74.2]: 74.2-13: the calibration step begins from settleSelfTest and its result callback shows the finished panel; no step markup or no label id shows the panel at once
- [Phase 74.2]: 74.2-14: the photo reader attaches to the calibration step through a dynamic import and returns a detach function; the identity scan is scoped to the calibration routes and the step's element because the check and commit requests carry the address by design
- [Phase 74.1]: closed formally on 2026-12-16 with 74.1-VERIFICATION.md (passed, accepted limitations): the EE02 self-test is host-tested only and the normal-wake energy cost rests on the structural guard; field telemetry (Phase 84) can close the energy comparison

### Pending Todos

None yet.

### Blockers/Concerns

- [Phase 47.1 gate] Phase 73 was deployed to production on 2026-12-06 by manual workflow dispatch, released ahead of the 47.1 baseline window on the owner's explicit release (the owner said to deploy after being told the window was not closed and what it could cost the measurement); each run was dispatched from the orchestrating session and the owner approved the `production` environment on GitHub each time. The 47.1 measurement log should note the three deploy times of 2026-12-06 (08:15Z, 14:50Z, 16:42Z) so the owner can judge whether the window stays usable. Production deploys of Phases 71 and 72 and any v1.3 firmware on the live frame wait until the 47.1 baseline window is recorded (47.1-09) or the owner releases them; `stub-server/test_phase47_freeze.py` and the golden hashes stay green in every phase.
- [v1.2 Phase 67.1] The second audit is still to come; a v1.3 phase that edits files a 67.1 fix touches is sequenced after that fix.
- [Phase 74] Flashing from the browser: the server has no USB, Docker or signing key, Web Serial is desktop Chrome and Edge only and needs JavaScript (companion pages otherwise work with scripts blocked). A frame prepared before Phase 76 also needs a first network without its password reaching the console or the server.
- [Phase 72] The owner's legal reading (CNIL or equivalent) on telemetry about other households is needed before the first frame leaves the owner's home.
- [Phase 78 / v1.1 Phase 47.2] The live frame's full discharge (BAT-06) is the data WAKE-04 also waits for: one run, recorded once, after the 47.1 baseline window.

## Deferred Items

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| tech_debt | Deleted user's id left in the update breaker's evidence rows (`firmware/registry.json`) | open | 2026-12-18 | v1.5 |
| tech_debt | `history_diag.count_events` and `report_count` used only by tests | open | 2026-12-18 | v1.5 |
| tech_debt | `USER_DELETE_SUFFIX` defined twice in `companion/console/routes.py` | open | 2026-12-18 | v1.5 |
| phase | Phase 78 battery reference per type (BAT-04 to BAT-06, SEED-019) | moved | 2026-12-16 | v1.5 |
| audit | Phase 85 register: UX-10 | moved | 2026-12-18 | v1.4 |
| audit | Phase 85 register: UX-11, SEC-01, FW-01 to FW-09 | moved | 2026-12-18 | v1.5 |

## Session Continuity

Last session: 2026-12-18T14:00:00.000Z
Stopped at: Milestone v1.3 closed and archived
Resume file: None
