# Phase 88: Frame Profile and Mode - Context

**Gathered:** 2026-12-19
**Status:** Ready for planning

<domain>
## Phase Boundary

An administrator gives each frame a profile (Photo, Plane or Both) in the
Console. The profile decides which modes the frame can show. Every frame that
existed before the deploy is a Plane frame and nothing changes on its wall or
in its owner's companion. A Photo frame stops being polled for ADS-B traffic
and its owner no longer sees plane-only settings.

Not in this phase: the photo render (87), photo storage and upload (89), the
photo cycle, rotation, sleep and invitation screen (90), the companion Photos
pages and the Both-frame mode switch (91, PROF-03), the wizard photo path (93).

Requirements: PROF-01, PROF-02, PROF-04.

</domain>

<decisions>
## Implementation Decisions

### Where the profile is set
- **D-01:** The administrator chooses the profile in the Console **Prepare**
  flow, then can change it later from the frame's Console page (its
  settings). Every change writes an audit row. The profile is admin-only; the
  owner and co-managers never change it.
- **D-02:** In Prepare the profile has **no default**: Photo, Plane or Both
  must be clicked before the step can continue. No pre-selection.
- **D-03:** The Both choice is labelled in the Console as reserved for early
  testers (PROF-04).
- **D-04:** A frame with no profile row (every frame prepared before v1.4, and
  any frame paired without going through the new Prepare step) is a Plane
  frame, in every reader (poll, device server, companion, fleet CLI).

### What a Photo frame shows before the photo cycle exists (Phase 90)
- **D-05:** A frame switched to Photo **keeps its last panel image** until
  Phase 90 ships. It is not polled for ADS-B, no new screen is drawn, the
  served image hash does not change, so the frame does not redraw and spends
  no extra battery. No placeholder or "coming soon" screen on the panel.

### What the owner of a Photo frame sees in the companion (before Phase 91)
- **D-06:** Plane-only navigation and settings are hidden for a Photo frame:
  Flights, Airlines, Location (place) and Style/Looks (style, colours).
- **D-07:** Home shows a short bilingual note instead of the plane content,
  along the lines of "This frame will show your photos. Uploading photos is
  coming soon." / « Ce cadre affichera vos photos. L'envoi de photos arrive
  bientôt. » Phase 91 replaces it with the Photos pages. Battery and last
  update stay visible.
- **D-08:** Owners and co-managers of a Photo or Plane frame see no mode
  switch anywhere, and the server refuses a mode change for those frames even
  when the request is forged (PROF-02, success criterion 3). A Both frame
  stays in plane mode in this phase (its switch is Phase 91).

### Changing the profile of an installed frame
- **D-09:** Changing the profile **keeps every setting**: place, style,
  colours (and, from Phase 89, photos) stay stored and are only hidden.
  Switching back restores the frame exactly as before; nothing has to be
  redone. No admin action silently deletes the owner's data.

### Claude's Discretion
- Storage: research recommends the `fleet.db` meta row
  `frame_profile:<mac>` (no schema bump, survives claim/Reset/retire like
  `frame_window:<mac>`) and, for a Both frame's chosen mode, a
  `device_config.json` key `display_mode` left out at its default. Follow it
  unless planning finds a blocker.
- Naming: the code already uses "profile" for `hardware.HardwareProfile`;
  pick module and variable names that cannot be confused (e.g.
  `frame_profile` / `usage profile`).
- Whether the Console frame page offers a confirmation before a profile
  change, and the exact wording of labels, follow the existing Console
  lifecycle patterns.
- Whether a Photo frame is served like a held frame in `fleet_cycle`
  (no ADS-B zone) or excluded earlier.
- Decided during planning (Claude, from research open questions, 19 Dec):
  calibration is refused for a Photo frame until Phase 90 (otherwise the
  calibration screen would stay on the panel or cap sleep at 60 s); a newly
  claimed Photo frame counts the wizard's place, style and colour steps as
  done (the real photo path of the wizard is Phase 93).
- Decided during planning (orchestrator, plan check, 19 Dec):
  a pending frame's profile is changeable too, from its Console page (PROF-01
  says "change it later from the frame's Console page", and a pending frame has
  a page): the pending page carries the same Profile tiles row and the route
  accepts pending ids (`p_…`, status pending only; retired frames show no
  profile). Switching a frame to a mode that shows photos is refused while its
  calibration-screen record is active ("Finish the calibration screen first,
  then change the profile." / « Terminez d’abord l’écran de calibrage, puis
  changez de profil. »), so the calibration screen is never left on a Photo
  frame's panel.

### Owner review of the mockups (19 Dec)
- **D-10:** Console frame page Profile control = three icon tiles (Photo,
  Plane, Both + "early testers" hint), not a dropdown. Prepare keeps a native
  select with "Choose…".
- **D-11:** Home of a Photo frame = the usual flight card shown empty,
  variant B2 (message inside the empty frame, "Photos" pill, "coming soon"
  line). See 88-UI-SPEC.md "Owner review amendments".
- **D-12:** The Both-frame switch stays in Phase 91 (Florian confirmed).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Milestone scope
- `.planning/workstreams/v1-4/ROADMAP.md` — Phase 88 goal, success criteria, must-not-break list
- `.planning/workstreams/v1-4/REQUIREMENTS.md` — PROF-01..04
- `.planning/PROJECT.md` — section "Next Milestone: v1.4 Photo"

### Research
- `.planning/workstreams/v1-4/research/ARCHITECTURE.md` — Pattern 1 (profile in meta, mode in device_config, effective mode), module table (`server/frame_profile.py`, `fleet_cycle`, `device_config`, `redraw_policy`, Console prepare/frame page), Anti-Pattern 4 (no new `devices` column)
- `.planning/workstreams/v1-4/research/PITFALLS.md` — Pitfall 11 (profile/mode defaults that break frames on testers' walls)
- `.planning/workstreams/v1-4/research/SUMMARY.md` — Phase 88 delivery list

### System
- `ARCHITECTURE.md` (repo root) — persistent-state map, meta keys `frame_prep:` / `frame_window:`, the previous-release compatibility rule
- `.claude/skills/sketch-findings-skypane/SKILL.md` — companion design system for the Console and Home changes

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `server/frame_calibration.py`: `WINDOW_META_PREFIX = "frame_window:"` and `fleet_windows()` — the model for a per-MAC meta key and a one-query fleet read.
- `server/fleet_ops.py`: `PREPARE_META_PREFIX = "frame_prep:"`, `prepare_commit()` (BEGIN IMMEDIATE transaction + audit row) — where the profile is written at preparation.
- `server/device_config.py`: `normalise_*` helpers and the "left out at default" key pattern (`update_mode`).
- `companion/console/prepare.py` + `companion/static/frame-prep/app.js`: the Prepare flow step 1.
- `companion/console/lifecycle.py`: Console frame page actions (audited, CSRF).
- `companion/frame_menu.py`, `companion/layout.py`, `companion/pages/home_*`: frame navigation and Home.

### Established Patterns
- Meta rows instead of schema bumps so the previous release still opens `fleet.db`.
- Every admin action is audited; admin-only routes go through the route x role x owner matrix.
- Tests assert served HTML/JS or a browser, never source text.

### Integration Points
- `server/polling/fleet_cycle.py` `_fleet_rows()` / `plan_zones()` — exclude Photo frames from ADS-B zones.
- `server/poll_cycle.py` `run_once()` — Photo frame keeps its last `panel.bin` (no render).
- `stub-server/byos_server.py` — must keep serving the same image for a Photo frame.

</code_context>

<specifics>
## Specific Ideas

- The Home note is temporary and is replaced by the Photos pages in Phase 91.
- Nothing visible changes for existing frames: byte-identical plane renders
  for existing config fixtures is a hard check.

</specifics>

<deferred>
## Deferred Ideas

- Both-frame mode switch in the frame settings — Phase 91 (PROF-03).
- Invitation screen for a Photo frame with no photo — Phase 90.
- Profile choice in the getting-started wizard ("Planes or photos?") — Phase 93.

</deferred>

---

*Phase: 88-frame-profile-and-mode*
*Context gathered: 2026-12-19*
