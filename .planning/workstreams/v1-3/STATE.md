---
gsd_state_version: "1.0"
milestone: v1.3
current_phase: 71
current_phase_name: Battery History Retention and Fleet Read-Out
current_plan: N/A
status: executing
stopped_at: Phase 73 context gathered
last_updated: "2026-12-03T09:32:34.118Z"
last_activity: 2026-12-03
last_activity_desc: Phase 72 complete, transitioned to Phase 71
state_head: 0581834fd61762bc450ea4a1a21ca6d89a7e1cb6
progress:
  total_phases: 8
  completed_phases: 1
  total_plans: 35
  completed_plans: 21
milestone_name: Ready to give
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-10-28) and `.planning/workstreams/v1-3/ROADMAP.md`

**Core value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.
**Current focus:** Phase 71 — Battery History Retention and Fleet Read-Out (Phases 72 and 74 may start alongside)

## Current Position

Phase: 71 — Battery History Retention and Fleet Read-Out
Plan: 10
Status: Ready to execute
Last activity: 2026-12-03 — Phase 72 complete, transitioned to Phase 71

Progress: [█░░░░░░░░░] 13%

## Progress

**Phases Complete:** 0 of 8
**Current Plan:** N/A

## Performance Metrics

- Total plans completed: 0 (no plan executed in this milestone yet)

## Accumulated Context

### Decisions

- Phase numbering continues from v1.2 (Phase 70); Phase 70.1 belongs to v1.4 and is not used here.
- Owner decisions of 2026-11-29: automatic updates for every frame, the live one included; the safety net is an admin-promoted recommended release per type, a pause per release and type, and a breaker. No staged rollout, no soak delay (SOAK-01 is v2).
- Two firmware releases with one risk class each: Phase 75 observability only, Phase 76 Wi-Fi setup only. Each runs on the EE04 first, then on the live frame, then is promoted to recommended.
- Frame preparation (flash, provision, register, label) is done from the admin console (Phase 74); browser flashing over USB is that phase's first research question (the research had deferred it).
- Phase 79 (Flat Console, sidebar direction A) added on the owner's decision of 2026-12-06: a new phase of v1.3, Console only from 960px, personal pages and phone untouched.
- The open owner decisions of `research/SUMMARY.md` are settled at the discuss step of the phase the roadmap assigns them to.

### Pending Todos

None yet.

### Blockers/Concerns

- [Phase 47.1 gate] Production deploys of Phases 71, 72 and 73 and any v1.3 firmware on the live frame wait until the 47.1 baseline window is recorded (47.1-09) or the owner releases them; `stub-server/test_phase47_freeze.py` and the golden hashes stay green in every phase.
- [v1.2 Phase 67.1] The second audit is still to come; a v1.3 phase that edits files a 67.1 fix touches is sequenced after that fix.
- [Phase 74] Flashing from the browser: the server has no USB, Docker or signing key, Web Serial is desktop Chrome and Edge only and needs JavaScript (companion pages otherwise work with scripts blocked). A frame prepared before Phase 76 also needs a first network without its password reaching the console or the server.
- [Phase 72] The owner's legal reading (CNIL or equivalent) on telemetry about other households is needed before the first frame leaves the owner's home.
- [Phase 78 / v1.1 Phase 47.2] The live frame's full discharge (BAT-06) is the data WAKE-04 also waits for: one run, recorded once, after the 47.1 baseline window.

## Deferred Items

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-03T09:32:34.035Z
Stopped at: Phase 73 context gathered
Resume file: .planning/workstreams/v1-3/phases/73-fleet-aware-update-policy-and-release-safety/73-CONTEXT.md
