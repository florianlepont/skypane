---
phase: 73-fleet-aware-update-policy-and-release-safety
plan: 10
subsystem: companion-owner-update-page
tags: [ota, update-policy, owner, per-frame, i18n, csrf, browser-test]
requires: ["73-07", "73-09"]
provides:
  - "GET /update-settings, POST /update-settings/mode and POST /update-settings/accept: device-scoped (owner-device) for the owner, a co-manager and an administrator, CSRF on both POSTs"
  - "companion/pages/update_settings_page.py: the owner's Update page (installed version, last installation, Install automatically switch, offered / pending / important card) and the shared mode_group_html"
  - "companion/software_actions.py: the page handler, the mode action and the accept action"
  - "Account page: an Updates group, one row per frame linking to that frame's Update page with the version it runs (the only entry to the page)"
  - "the administrator's frame Versions view carries the same Install automatically switch, returning to that view"
affects: [73-11, 73-12, 73-13]
tech-stack:
  added: []
  patterns:
    - "the page and the actions read only firmware_frames.frame_update_for facts: no address, token, attempt count or other frame's version"
    - "an accepted version is stored only when it equals the release the frame's own facts say is offered to it (owner state available)"
key-files:
  created:
    - companion/software_actions.py
    - companion/pages/update_settings_page.py
    - companion/i18n_fr/update_settings.py
    - test-support/update_settings_support.py
    - test-support/matrix_rows_update_settings.py
    - companion/test_update_settings_routes.py
    - companion/test_update_settings_page.py
    - companion/test_update_settings_leakage.py
    - companion/test_account_update_link.py
    - companion/test_versions_update_mode.py
    - companion/browser/test_browser_update_settings.py
  modified:
    - companion/routes.py
    - companion/flash.py
    - companion/page_styles.py
    - companion/pages/account_page.py
    - companion/sign_in.py
    - companion/console/fleet_view.py
    - companion/test_access_matrix.py
    - companion/test_route_table.py
    - companion/test_csrf.py
    - companion/test_device_routes.py
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
key-decisions:
  - "Page address /update-settings and its single entry from Account were an orchestrator default (option A) awaiting the owner's confirmation; the address is a one-word change (UPDATE_SETTINGS_ROUTE) and the owner may still choose another"
  - "No Home pill and no Home element: Home, home_pills.py and the Home goldens are untouched. The Home update note belongs to 73-11 and needs the owner's decision"
  - "No postponement anywhere: no Later, no postponed-until, no 1/7/30 days. With automatic updates off the promoted release stays offered on the page until it is installed or automatic updates are switched on"
  - "Switching to Automatic clears the accepted version; accept compares the posted version with the facts' target while the owner state is available, so a stale, forged or critical value changes nothing"
  - "A stored update_mode that is not recognised reads as off (ask me), as the loader already normalises it"
requirements-completed: [UPD-01, UPD-07]
duration: ~4h
completed: 2026-12-04
status: complete
plan_head_before: 717f0a1e64b0f2db76b1b86524c557facb335b9f
plan_head_after: 32f3b4b09d5268cdbfec7aef11e05bea72c733ff
actuals:
  tokens: 36000
  tasks: 3
  commits: 6
---

# Phase 73 Plan 10: Owner Update page and mode switch Summary

An owner, a co-manager or an administrator opens a frame's own Update page from Account, sees the version it runs and how its last installation ended (a failure says "Your frame stays on <version>"), switches Install automatically on or off, and, with it off, installs the promoted release from a card; the same switch sits in the administrator's frame Versions view.

## What was built

- `/devices/<id>/update-settings` (title Update / Mise à jour, a chevron back to Account): a docked error notice when the last installation failed or rolled back; the `.update-cta` card (Update available with the administrator's summary in the page language and a primary Install form; Update on its way, naming quiet hours when they hold it; Important update, which installs without asking and never on low battery or in quiet hours); a Software group (installed version in mono, last installation as a pill with its date); an Updates group with the one Install automatically row whose trailing control is the shared `.switch` inside a plain POST form (works with scripts blocked).
- `POST .../mode` accepts `auto` or `ask` only (anything else shows the error toast and saves nothing); `auto` also clears an accepted version. `POST .../accept` saves `update_accepted_version` only for the release currently offered to that frame. Both need the anti-forgery token and act on the frame named in the address. Owner settings changes are not audited, like the other frame settings.
- Account gets an Updates group between My frames and Identity: one row per owned or co-managed frame, named for it, the running version at the right, linking to that frame's page.
- The administrator's frame Versions view shows the same Updates group below its This frame facts; its form carries `view=versions` so an administrator returns there (a person who is not an administrator is never sent to the console).
- French strings in `companion/i18n_fr/update_settings.py` (U+2019, U+00A0 before `: ; ? !`); flash keys for the result toasts; the route is linked to `style-admin.css` through `page_styles`.

## Tests

- `companion/test_update_settings_routes.py` (36): access for owner, co-manager, administrator, stranger and anonymous; the mode switch (both values, refused values, CSRF, frame named in the address, return to the Versions view); accept (offered release only, stale, forged, already running, critical, no release promoted); an unwritable store.
- `companion/test_update_settings_page.py` (28): version, last result (success, failure, rollback), the switch (on by default, off, unknown stored value, its form, accessible name), the card states (offered, accepted, automatic, quiet hours, important, nothing), French wording and typography, no postpone or Later word in either language, plain forms.
- `companion/test_update_settings_leakage.py` (10): two frames of one type, the other with three failed attempts, a different running version and a paused release; owner and co-manager, English and French, over Account, Home and the Update page: no MAC pattern, no address, no token, no other frame's version, no attempts / breaker / paused words.
- `companion/test_account_update_link.py` (6), `companion/test_versions_update_mode.py` (4), access-matrix rows (`owner-device` for the three routes, all in `DEVICE_SCOPED`), and `companion/browser/test_browser_update_settings.py` (5): Chromium at 360px with scripts blocked, reached from Account, no sideways scroll in English and French, controls 44px, the switch and Install post and come back, no postpone word.
- Mutation tried once by hand and reverted: Account's running version taken from another frame fails four leakage tests.
- Coverage of the two new modules is 100%.

## Verification run

- companion (non-browser, 8418 passed): 5 failures, all in the known baseline (`test_app_server_fixture` 2, `test_theme_preview_profile` 3). server, stub-server and test-support: 96 failures, all baseline (golden giant render 84, golden render 1, masks 6, pairing 3, history maintenance 2). deploy: 67 failures, the baseline count. No new failure.
- The new browser file and the Account and admin-personal-scope browser files pass with Chromium (the sandbox's Playwright build was missing; a temporary symlinked browsers directory outside the repository pointed at the installed build; nothing in the repository changed for it).
- ruff, mypy, the 80-line function gate, the comment-history and SPDX gates all exit 0. `update_page.py` is unchanged.

## Deviations from Plan

**1. [Owner decision, supersedes the plan] No Software page, no `/software` route, no Home pill.** The plan's `software_page.py`, `/software` routes, `matrix_rows_software.py`, Home pill and Home edits were not written. The page is the Update page at `/update-settings`, built from `update_settings_page.py` and `software_actions.py`.

**2. [Orchestrator default awaiting the owner] The page address `/update-settings` and its single entry, an Account row.** The existing `/update` is an administrator-only console page whose v1.2 tests (access matrix, legacy redirect, co-manager 404, personal-space parity) fix it that way, so it could not become the owner's page without breaking them. The address and the Account entry were chosen by the orchestrator as a reversible default; the Account row was an owner addition. A first default of a Home pill was dropped by the owner's correction: Home, `home_pills.py` and their goldens are untouched.

**3. [Rule 3 - Blocking] Route inventories and the unauthenticated baseline list the new routes.** `test_route_table.py` (owner route count 27 to 30), `test_csrf.py` (the two POSTs), `test_device_routes.py` (three entries, count 44 to 47), `test_access_matrix.py` (rows module) and `test-support/companion_render_snapshot.py` plus `render_baseline.json` (three new unauthenticated entries, additions only) are explicit inventories that must name a new route. No existing assertion was weakened.

**4. [Rule 1 - Bug] Two defects found by the full run, fixed.** `software_actions` imported `flash` at load time and created an import cycle through the route table (`test_access.py` could not be collected); it now imports it when it renders. `sign_in._frame_summary` kept its signature (the running version is a defaulted parameter) because `test_battery_curve_call_sites.py` calls it unbound.

**5. [Judgement] Install (accept) shipped here.** The plan's 73-10 had no accept action; the owner's note puts the Update available card in this plan, and a card without Install would be dead, so `POST .../accept` is here. 73-11 should treat it as done.

**6. [Judgement] The account page docstring** no longer says the page carries no firmware version: its Updates row shows the running version of the frame itself.

## Left for 73-11

- The Home "update available" or "installation failed" note (needs the owner's decision; nothing on Home exists).
- Cancelling an accepted update (the card "Update on its way" has no Cancel yet), and any further wording of the card (release age, the critical card's detail).
- A browser proof of the Home note; the remaining part of 73-11's browser test is already covered for the Update page itself.
- Postpone, Later, 1/7/30 days and the `update_postponed` key stay out (D-07 superseded); 73-11's route contract for `/software/postpone` is void.

## Known Stubs

None.

## Threat Flags

None: the three routes are covered by the matrix rows, CSRF, the closed mode set and the offered-release check, and the leakage test covers the owner pages.

## Self-Check: PASSED

All created files exist, and the six task commits are ancestors of HEAD.

## Design change 2 (2026-12-04, owner decision): a per-frame Frame settings page

The owner replaced the separate "Updates" group on Account with one page per frame that groups the frame's settings.

**New address and entry.** `GET /devices/<id>/frame-settings` ("Frame settings" / "Réglages du cadre"), device-scoped with the same gate as before (owner, co-manager, administrator; `OWNER_DEVICE`). It is reached from one 44px settings gear (`icon-settings`, `aria-label` "Frame settings: <name>") at the right of each frame row in Account's My frames group. The row itself still opens the frame's Home. Account's Updates group, its strings and its tests are gone.

**What moved onto the page.**

- **Frame group:** Name (opens the existing Rename dialog; owner or administrator, a plain value row for a co-manager) and Access (opens the existing Manage access dialog, including its "Remove this frame" confirmation; owner or administrator).
- **Leave this frame** (a co-manager who is not the owner) opens the existing Leave dialog.
- **Updates group:** installed version, last installation and the Install automatically switch in one group; the update card and the failure toast sit above the groups. `update_settings_page.py` now holds only this content (`updates_group_html`, `mode_row_html`, `card_html`, `trouble_html`) and the two POST routes; `mode_group_html` stays for the administrator's Versions view.
- **Your frame's data:** a row to `/frame-data`. After owner feedback this is the only link to it: Account's About group holds Credits alone (the page and its route stay).
- The rename, access and leave icon buttons and their dialogs left Account. Their POST routes, CSRF, owner-only and owner-or-co-manager gating are unchanged; only the entry point moved. `return_to` for the access forms is now Fleet or the settings page of the frame the form acts on (exact match on the authorised frame, nothing else); `/account` is no longer a return target. A rename form with no `return_to` falls back to the frame's settings page for a non-administrator.
- `GET /devices/<id>/update-settings` now redirects (303) to the new page; `POST .../update-settings/mode` and `.../accept` keep their addresses and return to the new page (the administrator's Versions view still returns to Versions).

**Home is untouched:** no link, no dialog and no element on Home; its goldens did not change.

**Verification.** Companion non-browser suite: only the five known local failures remain. Browser tests were moved to the new page and kept meaningful (Account gear geometry and tap targets at 360 and 1280px in both languages and themes; settings rows and dialogs; the access, leave and rename flows with and without scripts; the 73-10 update flows). `render_baseline.json` regenerated: the 72 changed pages differ from main only by the added gear symbol in the shared sprite, plus one new unauthenticated entry for `GET /frame-settings`.

**Left.** Nothing new for 73-11. A future per-frame setting joins the Frame settings page as a group; Home still has no entry to it.

### Owner feedback on the Frame settings page (2026-12-04)

- **Release notes.** `frame_update_for` now also returns the target release's `notes` (plain strings, the existing registry data). The card shows them as a bulleted list: the first three in plain view, the rest behind one closed "Show all" / "Tout voir" `<details>` that opens with scripts blocked. A blank line inside a note starts a new paragraph; everything is escaped and wraps. The test fixture carries eight notes, one with two paragraphs and one with markup; a 360px browser test checks no sideways scroll and 44px targets.
- **Card redesign.** A toned strip, a tinted band with a solid circle badge and the title with the version as a filled pill, the notes with tone-coloured bullets, a hint and a calm full-width Install on a phone. An important update uses the amber tone throughout. No "Later" anywhere; both themes are checked.
- **Hints.** Helper sentences (the purpose line, the card's sentence, and the detail line of the Frame, Updates and data rows) use the caption size in the secondary ink (`.text-hint`, `.group-block--hints`), at AA contrast in both themes. The pending sentences no longer repeat the version, which now sits in the pill.
- **One link.** "What your frame reports" lives on Frame settings only; the Account About group keeps Credits. Its strings moved from the `account.` to the `frame_settings.` ids.
- `render_baseline.json` was regenerated: the only differences are the asset version hash of `style.css` on every page.

### Owner feedback, round 2 (2026-12-04)

- The owner card drops the administrator's one-line summary (it stays on the admin promote and rollout cards); the notes are the content, the first three in view and the rest behind "Show all" / "Tout voir".
- The card is richer within the tokens: strip, tinted band, solid accent badge, accent-filled version pill and accent bullets (amber for an important update). The design system's accent is deliberately neutral (graphite, ivory), so the card gets its colour from the tone variable, not from a new hue; no new colour value was added.
- Group label bug: the card had no space under it, so "Frame" / "Cadre" sat against it. The card now keeps one group gap, and a browser test compares the left edge and the space above and under each label with Account's.

### Owner feedback, round 3 (2026-12-04)

- The owner did not like round 2's extra colour. The card is back to the round-1 look: a 44px tinted circle badge with the update icon, the title, the version pill, a hint and a calm Install; an important update keeps the amber badge and pill. The top strip, tinted band, tinted border and accent bullet markers are gone.
- The administrator's summary stays off the owner card.
- The release notes are back behind one closed "What's new" / "Nouveautés" bar for any number of notes, with no note text in view until it is opened; the "first three in view" list and the inner "Show all" disclosure are removed.
- Kept: the quieter hints, the single frame-data link and the 24px space under the card with its label-rhythm browser test.

### Owner feedback, round 4 (2026-12-04): access on the page, no modal

- **Manage access dialog removed.** The Access row and its modal are replaced by an **Access** group on Frame settings, between Frame and Updates: the owner (initials avatar and an Owner pill), each co-manager with a plain Remove action (You and Disabled pills kept), one quiet row when nobody has been added, and the add control as the last row (the picker of invited people for an administrator, the typed address with its one-line hint for an owner, with Add). Avatar, address and pills stay on one line at 360px in both languages; only a long address ellipsises (its full value is the title). Targets are 44px.
- **Same behaviour.** The forms are inline POSTs to the same `/devices/<id>/co-managers/add|remove` routes with the CSRF token and the same validation errors and toasts; they return to Frame settings (`?flash=`), work with scripts blocked, and show only to the owner or an administrator (a co-manager sees no access items). The `?access=` reopen parameter is gone.
- **Danger row.** "Remove this frame" (owner or administrator) moved from the modal to a danger row after the data group, with the existing confirmation dialog (Keep this frame returns here); a co-manager still gets "Leave this frame".
- **Dead code removed.** The dialog builder, its strings (`co_managers.heading/dialog_title/done/section_owner`, `frame_settings.access_detail`), the access-sheet CSS and the split-actions branch of the sections dialog. Fleet's own Access section and Add dialog are untouched.
- **Tests.** Unit tests cover the group (owner, members, empty state, picker versus typed field, gating, escaping, no dialog, return target). Browser tests were retargeted and kept meaningful: the access group fits 360px and the 44px targets in EN and FR, add and remove work in place with and without scripts, error toasts, the remove-frame danger row, the keyboard and lighter-dialog cases that used the sheet, and the label rhythm now counts four groups. `render_baseline.json` regenerated: the only differences are the asset version hashes of the changed stylesheets.
- **Verification.** Companion non-browser suite: only the five known local failures. Touched browser files green.
