# Phase 85: Global Audit Before Delivery - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning

<domain>
## Phase Boundary

The last phase of v1.3. One audit pass looks at the whole product as the beta
testers and the owner will live with it, and leaves it clean before the frames
are handed over on 2026-12-25 (AUD-01..AUD-04):

- **UX**: the tester's journey from the box to the first plane (welcome QR,
  sign-up, wizard, Wi-Fi setup, first image), the personal app day to day,
  feedback, the frame's own on-panel screens.
- **UI**: the design system on the companion and the Console, light and dark,
  phone and desktop, English and French.
- **Security**: the Phase 66 areas re-checked against everything added since
  (Wi-Fi setup, the wizard and the first-owner rule, frame preparation,
  calibration, the reactive cadence, feedback and exports, account deletion).
- **Code quality and tidiness**: dead code, duplication, function size, naming,
  comments, test quality and coverage, mypy and ruff exceptions.
- **Architecture and docs**: `ARCHITECTURE.md`, `deploy/README.md`,
  `COMPLIANCE.md`, `SECURITY.md` and the README read against the code.
- **Firmware**: code reading of `firmware/main/`.

Output: one audit register, fixes in grouped PRs, CI gates green and tightened
where the audit allows, and a short closing note. Not in this phase: new
features, a redesign, a lawyer's review.

</domain>

<decisions>
## Implementation Decisions

### Timing and scope of fixes
- **D-01:** Everything happens BEFORE 25 December: the audit AND all its fixes,
  code tidiness included (owner's choice, over the recommended "security and
  visible defects first, tidiness after").
- **D-02:** Order of work so that the delivery is never at risk: security and
  the tester journey first, then UI, docs, code tidiness last. A tidiness fix
  that touches a path the testers use needs the same tests as a feature change;
  if one cannot be made safe before the 25th, it is kept with the owner's
  decision rather than rushed.
- **D-03:** Every finding ends fixed (with its PR) or kept with the owner's
  decision. No critical or high finding stays open. Medium and low findings may
  go to v1.4/v1.5 only with the owner's decision recorded in the register.

### How the UX/UI part is run
- **D-04:** UX and UI are walked on the DEPLOYED site in the built-in browser
  of Florian's Mac (his own signed-in account), at phone (390 px) and desktop
  (1440 px) widths, English and French, light and dark. Every finding has a
  screenshot.
- **D-05:** Florian confirms the key findings on his real iPhone. Claude lists
  the exact pages and states to check; he sends back what he sees.
- **D-06:** Steps that would create a new account or a new frame on the live
  fleet (sign-up, wizard on a fresh frame, frame preparation) are walked on a
  local copy of the same release with seeded data, so the production fleet
  stays clean. The deployed site covers everything his account can reach.
- **D-07:** The frame's on-panel screens are audited from their renders
  (the existing mockup/render tooling and the published screen captures),
  not on the bench.

### Firmware
- **D-08:** Firmware is audited by reading the code only (no EE04 bench
  session). A firmware fix ships in a new release before the 25th ONLY if the
  finding is high or critical; everything else goes to v1.5 in the register.

### Carried forward from Phase 66 (security handling)
- **D-09:** The repository is PUBLIC. No unfixed high or critical finding is
  written in the repository (commits, PR titles and bodies, comments, planning
  documents). Such findings go to the owner in the chat only (short, French),
  are fixed, and are described in the repository only after the fix is
  deployed, without a working exploit recipe.
- **D-10:** Medium and low findings are recorded with category, location and
  recommendation, never with a working exploit recipe.
- **D-11:** A secret, token, key or personal data found anywhere: tell the
  owner file and line, never repeat the value, never commit it.
- **D-12:** No test against the production host beyond normal use: no scan, no
  fuzzing, no login attempts, no probing. The UX/UI walk is normal use of the
  owner's own account.
- **D-13:** Every fixed finding gets a test (behaviour over source: served
  HTML/CSS/JS or a browser, never source text).

### Register and fixes
- **D-14:** Reuse the format of the 2026-12-14 UI/UX audit: the register is a
  Claude Doc (one table: id, area, severity, evidence/screenshot, outcome, PR),
  fixes land in grouped PRs by area. A copy of the register without unfixed
  high/critical details is committed as `85-AUDIT.md` at closure.
- **D-15:** Any visible change (companion, Console, frame screens) is shown to
  Florian as mockup images (phone and desktop, light and dark when colours
  change) before code, grouped per batch of fixes. Pure text/spacing fixes can
  share one board.
- **D-16:** For Phase 77 Florian said: once CI is green, merge and deploy
  without waiting for his "oui". Claude confirms once, at the first fix PR,
  that this also holds for Phase 85 before merging or deploying anything.
- **D-17:** Questions and cards to Florian in French; written artefacts in
  English.

### CI gates (AUD-04)
- **D-18:** At the end, the gates are tightened to the measured state where
  possible: coverage `fail_under` (today 96) raised to the new measured floor,
  function-size exceptions removed where code was split, mypy module list
  widened to modules that now pass, ruff exceptions reviewed. Dead code removed.

### Claude's Discretion
- Audit order inside each area, severity scale wording, how areas are split
  across plans and waves, test design for each fix.
- The model: the audit runs in this thread (Claude Opus 5.5); subagents only
  as the GSD execute workflow uses them.
- Whether a UI-SPEC is needed: the phase designs no new UI; visible fixes go
  through mockups (D-15) instead of a phase-wide UI-SPEC.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase definition
- `.planning/workstreams/v1-3/ROADMAP.md` section "Phase 85" — goal, success criteria
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — AUD-01..AUD-04
- `.planning/workstreams/v1-3/STATE.md` — current position (Phase 77 still open in parallel)

### Earlier audits (format and baseline)
- `.planning/workstreams/v1-2/phases/66-security-audit/66-CONTEXT.md`, `66-AUDIT-PROTOCOL.md`, `66-AUDIT.md`, `66-FIX-LEDGER.md`, `sections/` — security baseline and method to re-check
- `.planning/workstreams/v1-2/phases/67.1-second-audit-project-tree-code-architecture-bugs/` — last code/architecture audit
- `.planning/audits/2026-09-23-code-audit.md`, `.planning/ui-reviews/` — older audit formats
- Project files `mockups/audit-fix/` — mockups of the 2026-12-14 UI/UX audit fixes (format to reuse)

### Phases added since Phase 66 (security re-check scope)
- `.planning/workstreams/v1-3/phases/76-firmware-release-2-wifi-setup-without-a-cable/`
- `.planning/workstreams/v1-3/phases/77-getting-started-wizard-and-gift-frames/`
- `.planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/`, `74.1-*`, `74.2-per-frame-screen-calibration/`
- `.planning/workstreams/v1-3/phases/83-faster-frame-check-ins/`
- `.planning/workstreams/v1-3/phases/84-beta-telemetry-and-tester-feedback/`
- `.planning/workstreams/v1-3/phases/86-account-and-data-deletion/`

### Repository documents to check against the code
- `ARCHITECTURE.md`, `deploy/README.md`, `COMPLIANCE.md`, `SECURITY.md`, `README.md`, `CONTRIBUTING.md`
- `firmware/SIGNING.md`, `firmware/VENDOR.md`, `hardware/BOM.md`

### Design system
- `.claude/skills/sketch-findings-skypane/` — the companion/Console design system the UI part audits against

### Gates
- `pyproject.toml` (`[tool.ruff]`, `[tool.mypy]` files list, `[tool.coverage.report] fail_under`)
- `scripts/check_function_size.py`, `scripts/check_comment_history.py`, `scripts/run-all-tests.sh`, `scripts/exposure_scan.py`
- `.github/workflows/` (ci.yml, deploy.yml, firmware*.yml, frame-prep-tools.yml)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scripts/exposure_scan.py`: value-free secret scan of tree and history.
- `test-support/console_screenshots.py`, `test-support/co_manager_browser_support.py`, `test-support/companion_app_server.py`: seeded local app server and screenshot helpers for the local part of the UX walk (D-06) and for mockups (D-15).
- `test-support/companion_render_snapshot.py`: render baseline (rewrite with `--write` when a visible fix changes it).
- Frame-screen render scripts and captures in project files `ecrans-cadre/`.

### Established Patterns
- Tests assert behaviour (served HTML/CSS/JS or a browser), enforced by `companion/test_suite_guards.py`; pytest-socket blocks non-loopback traffic.
- Gates: ruff (E4/E7/E9/F only), mypy module list, function size max 80 lines, comment-history guard (no phase/plan IDs in comments), coverage floor 96, hash-locked requirements, 1500-line CSS ceiling, pinned page digests in `companion/test_sign_in_surfaces.py`.

### Integration Points
- Companion `companion/` (routes, access, auth, console pages, export API), device server `stub-server/byos_server.py`, poll `server/`, deploy `deploy/`, firmware `firmware/main/`.

</code_context>

<specifics>
## Specific Ideas

- Phase 77 (wizard) is still open in another thread; audit its parts last or
  once it closes, and check open PRs before touching a file.
- Known follow-up from Phase 84 to take into the register: a long-silent frame
  shows a huge "N missed check-ins" in "À surveiller".
- Florian's taste for every visible fix: minimal text, site style, no emoji,
  native OS controls, illustrations rather than text-only panels.

</specifics>

<deferred>
## Deferred Ideas

- Outside penetration test before any commercial launch (carried from Phase 66).
- EE04 bench re-check of the firmware (owner chose code reading only).
- Medium/low firmware findings: v1.5 (D-08).

</deferred>

---

*Phase: 85-global-audit-before-delivery*
*Context gathered: 2026-12-17*
