---
gsd_state_version: "1.0"
milestone: v1.3
current_phase: 71
current_phase_name: Battery History Retention and Fleet Read-Out
current_plan: N/A
status: planning
stopped_at: "Phase 72 deployed to production 2026-12-02 (main 83f73d8) and checked on the host; nightly history maintenance enabled; owner items open: legal review, wizard and label links to /frame-data"
last_updated: "2026-12-02T18:04:30.217Z"
last_activity: 2026-11-29
last_activity_desc: "Roadmap created: 8 phases (71–78), 37/37 v1.3 requirements mapped"
state_head: ceec797a185e99817b744842f413debc0f55f5db
progress:
  total_phases: 8
  completed_phases: 0
  total_plans: 18
  completed_plans: 17
milestone_name: Ready to give
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-10-28) and `.planning/workstreams/v1-3/ROADMAP.md`

**Core value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.
**Current focus:** Phase 71 — Battery History Retention and Fleet Read-Out (Phases 72 and 74 may start alongside)

## Current Position

Phase: 71 (first of Phases 71–78) — Battery History Retention and Fleet Read-Out
Plan: — (not planned yet)
Status: Ready to discuss
Last activity: 2026-11-29 — Roadmap created: 8 phases (71–78), 37/37 v1.3 requirements mapped

Progress: [░░░░░░░░░░] 0%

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

Last session: 2026-12-02T18:04:30.144Z
Stopped at: Phase 72 executed and verified (human_needed): owner review gates and Phase 47.1 deploy gate pending
Resume file: .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-CONTEXT.md
