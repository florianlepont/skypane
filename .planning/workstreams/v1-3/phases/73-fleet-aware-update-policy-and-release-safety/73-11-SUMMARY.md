---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 11
subsystem: companion-owner-update-card
tags: [ota, update-policy, owner, cancel, i18n, csrf, browser-test]
requires: ["73-10"]
provides:
  - "POST /devices/<id>/update-settings/cancel: device-scoped (owner-device) for the owner, a co-manager and an administrator, CSRF; clears an accepted version only while that exact release is accepted and waiting to install"
  - "A secondary Cancel form on the Update on its way card of Frame settings when the owner's own acceptance (automatic updates off) is what makes the release install"
  - "Important-update wording on the card: installs without approval at the next wake, outside quiet hours and with enough battery"
affects: [73-12, 73-13]
tech-stack:
  added: []
  patterns:
    - "cancel compares the posted version with the frame's own facts (is_cancellable) and with the stored acceptance, so a stale, forged or repeated value changes nothing"
key-files:
  created: []
  modified:
    - companion/software_actions.py
    - companion/pages/update_settings_page.py
    - companion/pages/frame_settings_page.py
    - companion/i18n_fr/update_settings.py
    - companion/flash.py
    - companion/routes.py
    - test-support/matrix_rows_update_settings.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - companion/test_update_settings_routes.py
    - companion/test_update_settings_page.py
    - companion/test_update_settings_leakage.py
    - companion/test_access_matrix.py
    - companion/test_csrf.py
    - companion/test_device_routes.py
    - companion/test_route_table.py
    - companion/browser/test_browser_update_settings.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
key-decisions:
  - "Cancel exists only for an acceptance made by the owner: automatic frames and important (critical) updates, which install regardless, have no Cancel and the route refuses them"
  - "The administrator's summary stays off the owner card (owner feedback of 73-10)"
requirements-completed: [UPD-02, UPD-07]
status: complete
completed: 2026-12-04
plan_head_before: ceb3d2e282f8689d15540427730c2fbe38c22c1b
plan_head_after: c19c94621f87bddb79a0134acf6541348e064df7
actuals:
  tokens: 18000
  tasks: 3
  commits: 1
---

# Phase 73 Plan 11: Cancel an accepted update, critical wording Summary

An owner who pressed Install can now change their mind before the frame installs: the Update on its way card on Frame settings carries a Cancel button that brings the Update available offer back, and the important-update card says in one sentence that it installs at the next wake, outside quiet hours with enough battery, whatever the mode.

## Superseded scope

The plan text (written before the owner's decisions of 2026-12-03 and 2026-12-04) is largely void:

- D-07 is superseded: no Later, no postpone, no "postponed until", no 1, 7 or 30 day presets, no `update_postponed` key, no `POST /software/postpone`.
- No separate Software page and no `/software` routes: the owner page is the per-frame Frame settings page (`/devices/<id>/frame-settings`), merged earlier (73-10 and its addenda).
- Nothing on Home: no note, no pill (owner decision). The plan's Home half of UPD-07 is dropped; UPD-07's visible installed version and last installation result are on Frame settings, and a failed installation shows a docked notice there.
- `POST /update-settings/accept` already shipped in 73-10 and was reused.

## Audit of UPD-02 and UPD-07 against what was shipped

| Truth | State before this plan | This plan |
|-------|------------------------|-----------|
| UPD-02 card with notes in EN and FR, accept it | Shipped (card, Install, "What's new" notes bar, French strings) | none |
| UPD-02 bounded postponement | Superseded by the owner (no postpone) | none |
| Install accepted only for the currently recommended release; stale or forged version changes nothing | Shipped (`_is_offered`) and tested | none |
| Co-managers may accept | Shipped (owner-device policy) and tested | none |
| Owner can undo an accepted-but-not-installed update | Missing | Cancel route and button |
| Critical wording: next wake, outside quiet hours, enough battery, overrides the mode, no Later | Partly: "without your approval ... never on low battery or during quiet hours", no "next wake" | Wording changed; tests cover both modes and both languages |
| UPD-07 installed version and last result visible; failed installation keeps the previous firmware, stated to the owner | Shipped (EN and FR "Your frame stays on %s and keeps working.") | Test added that pins the sentence in both languages for a failure and a rollback |

## What was built

- `POST /devices/<id>/update-settings/cancel` (`companion/software_actions.py`, access `OWNER_DEVICE`, CSRF, device-scoped): reads the frame's own facts; if the posted version is a string, equals the target and the frame's stored acceptance, automatic updates are off and the update is not critical, it clears `update_accepted_version` through the existing `CLEAR_UPDATE_ACCEPTED` sentinel and redirects to Frame settings with an "Installation cancelled. The update stays offered here." toast. Anything else (stale, forged, repeated, automatic frame, important update, already installed, pointer moved) changes nothing and shows "Nothing to cancel". A write failure shows the existing could-not-change toast.
- `update_settings_page.is_cancellable` and `_cancel_form`: the Update on its way card of an accepted update carries one secondary full-width plain POST form (CSRF, hidden version, `aria-label` naming the version). It works with scripts blocked. The mode stays Ask me, so the Update available card returns.
- Critical card sentence: "It installs without your approval at the next wake, outside quiet hours and with enough battery." French in `i18n_fr/update_settings.py`.
- Flash keys `update_cancelled` (success) and `update_cancel_unavailable` (info) in `companion/flash.py` with their French texts (U+2019, no-break space rules checked by the existing typography test).
- Route table, access-matrix rows module, `DEVICE_SCOPED`, CSRF inventory, device-route inventory (48 to 49 entries), owner route count (31 to 32) and the unauthenticated baseline entry `POST /update-settings/cancel` were extended. `render_baseline.json` differs from origin/main by exactly that one added entry.
- Design skill notes: the Cancel form on the pending card and the new important-update sentence in page-patterns.md, and the "As of" line of SKILL.md.

## Tests

- `test_update_settings_routes.py` (+14): owner, co-manager and administrator may cancel; only that frame changes; the offer comes back; stale and forged versions (older release, other release, markup, 40 characters, newline injection, missing) change nothing; nothing accepted, automatic frame, important update, moved pointer and already installed change nothing; CSRF; stranger gets the unknown-page answer; the address names the frame; an unwritable store.
- `test_update_settings_page.py` (+8): Cancel form content, none for an automatic frame or an important update, French "Annuler", two plain forms in the accepted state, critical wording in both modes and languages with no Later, the stays-on sentence in both languages for a failure and a rollback.
- `test_update_settings_leakage.py` (+4): the cancel state and its replies carry no address, token, other frame's version or administrator word in either language for the owner and a co-manager.
- `browser/test_browser_update_settings.py` (+3, 18 pass): at 360px with scripts blocked in English and French, accept then Cancel restores the Update available card with 44px controls and no sideways scroll; a stale Cancel form (the frame installed meanwhile) changes nothing and says so.
- Companion non-browser suite: 8836 passed, 5 failures, all the known local baseline (`test_app_server_fixture` 2, `test_theme_preview_profile` 3). One further failure found by the run (`test_toasts`, the new flash keys had no tone) was fixed in this branch and passes.
- ruff, mypy (85 files), the 80-line function gate, the comment-history and SPDX gates exit 0. Chromium 1248 was missing locally, so `PLAYWRIGHT_BROWSERS_PATH` pointed at a scratchpad directory whose `chromium-1248` entry symlinks the installed build; nothing in the repository changed for it.
- The full CI script with the 96 coverage floor was not run locally (the companion suite was run with coverage off); new code is exercised by the tests above.

## Deviations from Plan

**1. [Owner decisions, supersede the plan]** See Superseded scope. Files in the plan's `files_modified` that were dropped: `companion/pages/software_page.py`, `companion/pages/home_software_note.py`, `companion/pages/home_page.py`, `companion/test_software_page.py`, `companion/test_software_routes.py`, `companion/test_software_leakage.py`, `companion/browser/test_browser_software_page.py`, `companion/i18n_fr/software.py` and `test-support/matrix_rows_software.py` (the equivalent work lives in the `update_settings` and Frame settings files shipped in 73-10); `companion/software_actions.py`, `companion/routes.py`, `companion/test_access_matrix.py` and the two design-skill files are modified as planned.

**2. [Rule 1 - Bug]** The new flash keys lacked a toast tone (`test_toasts` failed); added `_SUCCESS` and `_INFO` entries.

**3. [Judgement]** The existing "accepted" tests and the browser test asserted no form or button on the accepted card; they now assert the single Cancel form (the assertions were narrowed to that, not removed).

**4. [Judgement]** STATE.md and ROADMAP.md were not touched on this branch, to leave them to the orchestrator and avoid shared-file conflicts; the plan frontmatter requirement ids UPD-02 and UPD-07 are listed above.

## Known Stubs

None.

## Threat Flags

None: the new route is covered by the access-matrix row, CSRF, the version check against the frame's own facts and the leakage test.

## Self-Check: PASSED

The commit exists on `phase-73-11-owner-update-card` and every file listed under key-files was changed in it.
