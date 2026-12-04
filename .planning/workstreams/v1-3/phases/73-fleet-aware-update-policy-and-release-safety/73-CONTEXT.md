# Phase 73: Fleet-Aware Update Policy and Release Safety - Context

**Gathered:** 2026-12-03
**Status:** Ready for research and planning

<domain>
## Phase Boundary

Every frame updates itself automatically (the live one included). An administrator keeps the brakes: a recommended release per hardware type, a pause switch per release and type, a critical override, and a breaker that pauses a release after early failures or rollbacks across frames. With several frames of one type, one frame's install or failures must not affect the offer to the others. Server and companion only; no firmware change.

Not in this phase: staged rollout or test groups, soak delay (SOAK-01, v2), update e-mail or push notifications, permanent refusal of updates.

Production deploy waits for the Phase 47.1 gate (baseline window 47.1-09) or the owner's explicit release. This phase must not deploy and must not trigger the deploy workflow.

</domain>

<decisions>
## Implementation Decisions

### Fixed by the owner earlier (2026-11-29, not reopened)
- **D-01:** Updates are automatic for every frame, the live one included (UPD-01).
- **D-02:** Automatic frames follow only the administrator-promoted `recommended` release of their hardware type (UPD-06). On the day the policy ships no type has a recommended release, so no frame (the live one included) starts an installation the owner did not choose.
- **D-03:** Pause per release and type, even after frames acknowledged it (UPD-03). A critical release overrides a frame's mode but never the low-battery rule or quiet hours (UPD-04).
- **D-04:** With several frames of one type, the first completed installation must not cancel the offer for the others (UPD-08); one frame's repeated failures must not fail the whole type (UPD-05).
- **D-05:** Every migration is forward-only and expand-only; the previous release must still run on post-migration state.

### Decided in this discussion (2026-12-03)
- **D-06:** Per-frame update settings (`update_mode`, accepted version, postpone-until) live in `device_config.json`, read fail-open, not in `fleet.db` — **Reversibility:** costly — moving to `fleet.db` later needs a schema migration that the previous release cannot open; accepted for now, revisit when the fleet exceeds a few dozen frames.
- **D-07 (superseded 2026-12-03 by the owner, artifact review):** there is no "Later" button and no postpone. With automatic updates off, the promoted release simply stays offered on the Update page until the owner installs it or switches automatic updates on. The 1, 7 and 30 day postpone presets and the "postponed until" state are dropped; no permanent refusal either.
- **D-08:** An automatic install starts at the next wake that is allowed (outside quiet hours, battery above the gate). No calm-state or night-only window.
- **D-09:** The breaker pauses a release for a hardware type when two different frames of that type report an early failure or rollback on it. The administrator sees the reason. One frame's failures alone only stop that frame after its own attempts (max 3 per device and release), never the type.

### Decided after research (2026-12-03)
- **D-10:** The automatic path is upgrade-only: a frame is never offered a build older than the one it runs. A fleet rollback is the administrator's explicit scheduled install ("Revert"), which may downgrade.
- **D-11:** Server-side install battery gate: refuse unless this request's reported battery is at least 3700 mV (the profile's recover level, stricter than the device's 3500 mV); an unknown battery is refused; critical never overrides it.
- **D-12:** Quiet hours hold automatic installs and critical offers. An administrator-scheduled manual install keeps ignoring quiet hours, as today (existing test unchanged).
- **D-13:** Breaker window is 72 h from promotion and counts every failure token in `COUNTED_FAILURES`, download failures included. Evidence is keyed by the event's version. The administrator resumes a paused release, which clears the evidence.
- **D-14 (defaults taken, not asked, owner may veto):** the administrator types a short EN and FR owner summary when promoting a release (the manifest notes are English commit subjects); the administrator gets a "Retry this frame" action for a frame that used up its 3 attempts; co-managers may change a frame's update mode and accept or postpone updates like other frame settings; an unrecognised `update_mode` value reads as "ask me"; postpone presets are 1, 7 and 30 days.

### Claude's Discretion
- "Early" window details beyond D-13, the data layout of the persistent per-type target, per-device attempts, the pure offer function and its offer-table test.
- The initial recommended release of each type: none (see D-02).
- Companion UI layout: the "update available" card and the admin Releases page follow the existing design system (`sketch-findings-skypane`), bilingual in `companion/i18n_fr/`.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Planning
- `.planning/workstreams/v1-3/ROADMAP.md` — Phase 73 section, "Owner decisions", "Phase 47.1 coordination"
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — UPD-01 to UPD-08
- `.planning/workstreams/v1-3/STATE.md`
- `.planning/workstreams/v1-3/research/SUMMARY.md` — item 5, pitfalls 1-3, 25, 33
- `.planning/workstreams/v1-3/research/FEATURES.md`, `ARCHITECTURE.md`, `PITFALLS.md`
- `.planning/seeds/SEED-018-firmware-update-policy.md`
- `.planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-CONTEXT.md`, `72-VERIFICATION.md`

### Code
- `server/firmware/registry.py`, `server/firmware/offer.py`, `server/firmware/frame_set.py`, `server/firmware/cli.py` — release registry, `compute_offer()`, `reconcile()`, `update_view()`
- `stub-server/byos_server.py` — display path that records reports and serves offers
- `stub-server/test_measured_fields_freeze.py`, `stub-server/test_ota_offer.py`, `stub-server/test_ota_fleet_regression.py`
- `companion/pages/update_page.py` — owner update page (885 lines, size guard)
- `firmware/main/ota_policy.c`, `ota_policy.h` — `fp_ota_decide()` trial rules and battery gate
- `firmware/SIGNING.md`, `hardware/BATTERY-MODEL.md`
- `ARCHITECTURE.md`, `.claude/CLAUDE.md`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `compute_offer()` and `reconcile()` in `server/firmware/offer.py`: current one-schedule-per-type logic to replace with a pure offer function.
- `device_report.json` events with seq numbers; `RESULT_TOKENS` and `COUNTED_FAILURES` for failure classification.
- Per-type registry documents (`load_registry(state_dir, hardware_type)`).

### Established Patterns
- Registry locking (`registry_lock`), forward-only normalisation on load, fail-open reads.
- Behaviour-over-source tests; offer-table test is the planned core test.

### Integration Points
- `byos_server.py` `_record_device_report_and_offer` (shared display path, now free after Phase 72).
- `companion` owner page and an admin Releases page; `device_config.json` writers.

</code_context>

<specifics>
## Specific Ideas

No specific requirements beyond the owner decisions above. Short French questions for the owner; all artefacts in English.

</specifics>

<deferred>
## Deferred Ideas

- Moving update settings to `fleet.db` once the fleet is large (revisit after a few dozen frames).
- Staged rollout, soak delay (SOAK-01), update notifications: out of scope (v2).

</deferred>

---

*Phase: 73-Fleet-Aware Update Policy and Release Safety*
*Context gathered: 2026-12-03*
