---
phase: "79"
slug: flat-console-sidebar-layout
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
register_authored_at_plan_time: true
created: "2026-12-14"
---

# Phase 79 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Retroactive verification (`/gsd-secure-phase 79`, workstream v1-3), ASVS L1, `block_on: high`.
> T-79-01..T-79-23 and T-79-SC come from the `<threat_model>` blocks of plans 79-01..79-08.
> Plans 79-12 and 79-13 (pair page, Frame section, Console link order) carry no formal threat
> model: T-79-24..T-79-37 were derived from what they changed. Plan 79-13 also covers the
> Console components page and the invite dialog (`invitee`) work that followed the plans.

**Verdict: SECURED.** 38 of 38 threats are closed (33 mitigated, 5 accepted with a
rationale re-checked against the code, T-79-SC counted once). 0 open at or above `high`.
Four test-pin gaps are listed under "Advisories" (non-blocking, not counted in `threats_open`).
The one that matters is A1: the CSRF flag on `POST /fleet/pair/<id>` is in the code but no test
fails if it is removed.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| request -> route table (origin gate, `access.decide`, CSRF gate) | `companion/app.py` `_dispatch`: origin check, `routes.match`, access decision, then the per-session CSRF token for `csrf=True` routes | session cookie, form body, `Origin`/`Sec-Fetch-Site` |
| server principal and page slug -> shell class and sidebar | the Console class and the Console links are chosen server-side (`current_space`, `_shell_modifier`, `console_link_html`); no request value names them | role, active slug |
| administrator browser -> Console POST routes | pair a pending frame, reset a frame's settings, delete its history, invite a user | pending id and frame id (path), `owner_user_id`, `invitee`, `role` |
| Console routes -> frame directory and `fleet.db` | the two frame options touch only the frame's own `device_config.json` and `history.db`; the pair writes the device row, directory and audit row in one transaction | frame state, audit rows |
| static stylesheets -> every signed-in browser | public static assets; presentation only | none |
| repository (public) -> anyone | console reference, its test, screenshot instrument | no private data may reach them |

---

## Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation (evidence) | Status |
|-----------|----------|-----------|----------|-------------|-----------------------|--------|
| T-79-01 | Information disclosure | Console class or sheet on a plain user's page | low | mitigate | `nav.current_space` returns None for a user principal (`companion/ui/nav.py:143`); `test_console_scope.py` (personal slugs, both roles, user never scoped) and `test_page_styles.py::test_a_personal_page_links_no_console_sheet`, `test_a_served_personal_page_links_no_console_sheet` | closed |
| T-79-02 | Tampering | shell modifier chosen from request data | low | mitigate | `_shell_modifier` returns a fixed literal from `current_space(active)` (`companion/ui/shell.py:543-554`); reads no query or cookie; pinned by `test_console_scope.py` | closed |
| T-79-03 | Spoofing | flat styling hides a destructive action or the focus ring | medium | mitigate | no `.btn--danger` rule in any Console sheet (grep of `style-console*.css`, `style-c-console.css`); focus ring redrawn in accent (`style-console.css:1534-1540`); `test_browser_overhaul_sweep.py -k focus_ring` (4 passed); danger item kept in `test_browser_console_tables.py` (passed) | closed |
| T-79-04 | Information disclosure | owner screenshots committed to the public repository | medium | mitigate | `console_screenshots.inside_repository` and exit 2 (`test-support/console_screenshots.py:55,180-183`); run by hand during this audit: `--out ./x` exits 2 and creates nothing; no phase PNG in the tree. No automated test (advisory A3) | closed |
| T-79-05 | Spoofing | My frames link leading out of the Console | low | mitigate | fixed `HOME_ROUTE` entry, no slug, not active (`nav.py:365-366`); Console sidebar only; `test_console_sidebar_link.py::test_the_my_frames_link_is_a_plain_never_current_sidebar_link_with_a_decorative_icon` | closed |
| T-79-06 | Information disclosure | Console entries shown to a non-administrator (includes 79-13 link order) | low | mitigate | `console_link_html` returns "" unless `is_admin_principal()` (`nav.py:214`); `test_console_link.py::test_a_user_and_a_signed_out_page_never_get_the_link`, `::test_a_user_cannot_open_the_console_the_link_points_to`; `test_console_sidebar_link.py`; `test_nav_spaces.py` (all passed) | closed |
| T-79-07 | Spoofing | frame state shown by colour only | medium | mitigate | `test_browser_console_fleet.py::test_a_state_is_never_shown_by_colour_alone` (passed, both themes); the wizard bar named in the plan was removed by owner feedback (#882), so only the state-word part remains | closed |
| T-79-08 | Tampering | back link target and wizard step labels | low | mitigate | `back_link_html` writes the fixed `console_routes.FLEET_ROUTE` and escapes the label (`companion/ui/console_only.py:66-72`); `test_console_only.py` (passed). `wizard_progress_html` no longer exists (removed in #882), so that part of the vector is gone | closed |
| T-79-09 | Spoofing | row menu danger item and role chips lose emphasis | medium | mitigate | `test_browser_console_tables.py::test_a_row_menu_is_a_compact_trigger_and_a_flat_panel_with_a_kept_danger_item` (Light and Dark, passed) | closed |
| T-79-10 | Tampering | Editor thumbnail markup | low | accept | rationale holds: `_lead_thumb_html` wraps `_thumb_html` unchanged, key escaped in `airlines_page._illustration_url`, `alt=""`; shape pinned by `test_airline_table_console.py` | closed (accepted) |
| T-79-11 | Information disclosure | System list content | low | accept | rationale holds: `system_list.list_html` is fed by `health_page._platform_parts`, which returns nothing unless `user_view.platform_visible()` (`health_page.py:824`); `GET /fleet` is ADMIN_ONLY | closed (accepted) |
| T-79-12 | Tampering | printed frame label altered by screen styling | medium | mitigate | Console media queries are `screen`-only (`style-console.css`, every `@media screen ...`); `test_browser_console_pages.py::test_the_printed_label_is_the_same_with_and_without_the_console_sheets` (en, fr) | closed |
| T-79-13 | Spoofing | Pause, Cancel, critical and danger release actions lose emphasis | high | mitigate | `test_browser_console_releases.py` (all passed: colours equal with Console sheets off, words kept, Light and Dark); release routes still ADMIN_ONLY + `csrf=True` (`companion/release_policy.py:407-426`), flag set pinned by `test_csrf.py` | closed |
| T-79-14 | Information disclosure | Console components page samples | low | accept | rationale holds: fixed samples, no query read, no form; the route is ADMIN_ONLY (see T-79-37) | closed (accepted) |
| T-79-15 | Tampering | invisible touch hit areas in the sidebar stack | medium | mitigate | `assert_touch_target` in `test_browser_console_sidebar.py` (passed) | closed |
| T-79-16 | Tampering | hit areas next to Retire and Reassign rows | low | mitigate | `assert_touch_target` in `test_browser_console_fleet.py` (touch cases passed); both dialogs still confirm | closed |
| T-79-17 | Tampering | hit areas over a row menu's danger item | low | mitigate | `assert_touch_target` in `test_browser_console_tables.py`; destructive menu items still confirm in a dialog | closed |
| T-79-18 | Spoofing | duplicate ids misrouting an in-page link or label | low | mitigate | `system_cards.without_card_id` raises unless the id occurs once (`system_cards.py:43-50`); `test_console_pages.py` (removal, raise on missing or repeated, no id twice) | closed |
| T-79-19 | Tampering | wizard sample actions | low | mitigate | the wizard sample was removed (#882); `test_components_console_page.py::test_the_page_has_no_wizard_sample_in_either_language`; direct render shows 0 `<form>` and only `#` and `/fleet` links. "No form" itself is not asserted (advisory A4) | closed |
| T-79-20 | Tampering | styling a release surface while Phase 73 still changes it | medium | mitigate | process control: precondition and diff gate recorded in `79-07-SUMMARY.md`; release routes' access and CSRF lines unchanged in later commits (checked with `git log -p`) | closed |
| T-79-21 | Information disclosure | console.md and its test in a public repository | medium | mitigate | `HYGIENE_PATTERNS` (web address, MAC, e-mail) with a negative test per kind (`companion/test_console_reference.py:501-536`, passed) | closed |
| T-79-22 | Tampering | reference keeps stale token values | medium | mitigate | `test_console_reference.py` compares colour and length tables with `console_manifest` (`:125-175`); `test_console_stylesheet.py` compares the manifest with the served sheets (90 passed together) | closed |
| T-79-23 | Tampering | the cut-down removes a rule that exists nowhere else | low | mitigate | fate table in `79-08-SUMMARY.md` (section "Fate table"); the owner's read of Task 3 is recorded there | closed |
| T-79-SC | Tampering | npm/pip/cargo installs (plans 01-08) | low | accept | rationale holds: no dependency manifest changed in the Phase 79 commits (#872, #881, #882, #883, #885, #1042 and the 39 commits mentioning 79 touch none of `pyproject.toml`, `requirements*.txt`, `package*.json`, `uv.lock`) | closed (accepted) |
| T-79-24 | Elevation of privilege | `GET/POST /fleet/pair/<id>` reachable by a non-administrator | high | mitigate | both routes `route_types.ADMIN_ONLY` (`companion/console/lifecycle.py:523-527`); rows in `test-support/matrix_rows_lifecycle.py:23-24` and the route-table sample; `test_access_matrix.py`, `test_route_table.py`, `test_console_pair_page.py::test_a_plain_user_and_a_signed_out_visitor_cannot_open_the_page`, `test_console_frame_label.py::test_a_user_who_is_not_an_administrator_cannot_associate_a_frame`. Mutation (route set to SIGNED_IN, in memory): both gate tests fail | closed |
| T-79-25 | Tampering (CSRF) | `POST /fleet/pair/<id>` forged cross-site | high | mitigate | `csrf=True` on the Route (`lifecycle.py:524`); dispatcher refuses a missing or wrong token with 403 and an off-site `Origin` before the handler (`companion/app.py:834-835,872-875`); the page form carries the token (`pair_console_page.py:render`, `test_console_pair_page.py:52`). Behaviour proved with a scratch probe: tokenless POST 403, foreign `Origin` 403, frame stays pending. **Not pinned by a repository test: advisory A1** | closed |
| T-79-26 | Tampering | pair input: malformed pending id, retired or non-pending row, non-integer or disabled owner | medium | mitigate | `PENDING_ID_RE` before any lookup (`lifecycle.py:303`), `_owner_choice` integer parse (`console/pairing.py` `owner_choice`), `claim_pending` selects only `status = pending` (`server/fleet_ops.py:357-362`), `_require_owner` rejects disabled or unknown owner inside the claim transaction (`fleet_ops.py:134-136,280`); `test_console_frame_label.py` (retired, unknown, inactive, missing, `"x"` owner), `test_console_pair_page.py::test_a_retired_malformed_or_unknown_frame_gets_the_not_found_page` | closed |
| T-79-27 | Repudiation | pairing without an audit row | medium | mitigate | `_claim_row` writes the `pairing.claim` row in the claim transaction with `via: console`; a failed audit removes the new directory and rolls back (`fleet_ops.py:290-296`); `server/test_fleet_ops.py:667`, `test_console_pair_page.py::test_submitting_the_page_associates_the_frame_with_the_chosen_person_and_audits_it` | closed |
| T-79-28 | Spoofing | an administrator pairs a pending frame by id, with no code and no proof of possession | low | accept | owner decision "No pairing code on this page" (`79-13-PAIR-PAGE-PLAN.md`, Owner decisions applied); admin-only, CSRF, audited with `via: console`; see Accepted Risks Log | closed (accepted) |
| T-79-29 | Tampering / Information disclosure | pair page markup: owner e-mails, hardware type, pending id | medium | mitigate | every dynamic value goes through `_esc` or `_t` (`companion/pages/pair_console_page.py`); pending id is shape-checked before render. Direct render with `"><x`, `<b>`, `<i>`, `<s>` payloads returned them all escaped | closed |
| T-79-30 | Elevation of privilege | Frame section actions (`/reset-settings`, `/delete-history`) reachable by a non-administrator | high | mitigate | `ADMIN_ONLY` (`lifecycle.py:513-518`); matrix rows `matrix_rows_lifecycle.py:16-17`; `test_console_lifecycle.py::test_the_frame_option_routes_are_admin_only_and_need_the_csrf_token` (user 404, anonymous to sign-in). Mutation (SIGNED_IN): `test_route_table.py` fails | closed |
| T-79-31 | Tampering (CSRF) | the same two POSTs forged cross-site | high | mitigate | `csrf=True` (`lifecycle.py:515,518`); served dialog forms carry the token (probe: both forms have `csrf_token`); same test above asserts 403 and unchanged history. Mutation (csrf off): that test fails | closed |
| T-79-32 | Tampering | frame id or stored state path steering the change to another directory | medium | mitigate | `DEVICE_ID_RE` shape check (`lifecycle.py:188`), lookup in `fleet.db`, `_require_own_path` (`server/frame_options.py:55-59`), `device_dirs.resolve_state_dir` refuses bad shape, links and escapes (`server/device_dirs.py:83-106`); `test_a_frame_option_on_an_unknown_frame_changes_nothing` (`d_ffffffff`, `p_ffffffff`, `..`, `x`). `_require_own_path` has no negative test (advisory A2) | closed |
| T-79-33 | Tampering | reset or delete while a poll writes the frame | medium | mitigate | `busy_guard` takes the in-process lock and the cross-process poll-cycle lock, never waits (`lifecycle.py:133-150`); `frame_options._guarded` refuses with `FrameBusy`; `test_a_busy_frame_refuses_a_frame_option_without_changes`, `server/test_frame_options.py` busy tests | closed |
| T-79-34 | Repudiation | reset or delete without an audit row | medium | mitigate | `audit_append` for `device.reset_settings` and `device.delete_history` (`frame_options.py:88,109`); failures audited by `_failed`; `test_console_lifecycle.py:553,580`, `server/test_frame_options.py:91,120` | closed |
| T-79-35 | Information disclosure | delete-history audit row copies flight or owner data | low | mitigate | detail is `{"flights": n, "battery": n}` only; no archive copy (`server/test_frame_options.py::test_delete_history_keeps_no_archive_copy`, `detail == {...}`) | closed |
| T-79-36 | Tampering / Information disclosure | invite dialog: field renamed `invitee`; browser offers saved addresses | low | mitigate | one constant `EMAIL_FIELD = "invitee"` (`users_page.py:28`) feeds both form and `_parse_invite` (`console/users.py:240`); `autocomplete="off"` and password-manager ignore flags on the field; `POST /users/invite` is `ADMIN_ONLY, csrf=True` (`users.py:519-520`); pinned by `test_console_users.py:261,309-336`, `test_console_users_invitation.py:276`, `test_csrf.py::test_the_invitation_post_needs_its_token_and_a_same_origin_post`, access matrix. Safari check confirmed by the owner after the deploy (`79-VERIFICATION.md`) | closed |
| T-79-37 | Elevation of privilege | `GET /components/console` reachable by a non-administrator | low | mitigate | `ADMIN_ONLY` (`companion/console/components.py:38-40`); matrix row `matrix_rows_lifecycle.py:11`; `test_components_console_page.py::test_a_signed_in_user_and_a_visitor_get_the_unknown_path_answer`. Mutation (SIGNED_IN): `test_route_table.py` fails | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above `workflow.security_block_on` (`high`) count toward `threats_open`*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-79-01 | T-79-10 | The Editor thumbnail span wraps the existing `_thumb_html` output (escaped URL, `alt=""`); no request value is added. Re-checked in `airline_table.py` and `airlines_page._illustration_url`. | Plan 79-04 (threat model) | 2026-12-14 |
| AR-79-02 | T-79-11 | The System list repeats data the administrator's System view already shows, gated by `platform_visible()`; `/fleet` is admin-only. | Plan 79-05 (threat model) | 2026-12-14 |
| AR-79-03 | T-79-14 | Components page renders fixed sample strings; admin-only. | Plan 79-06 (threat model) | 2026-12-14 |
| AR-79-04 | T-79-SC | No package was installed by the phase. | Plans 79-01..79-08 (threat models) | 2026-12-14 |
| AR-79-05 | T-79-28 | `claim_pending` binds a pending frame chosen by id, without a pairing code, so possession of the frame is not proven. Owner decision: no code on this page. Bounded by admin-only access, CSRF, an active-owner check and a `pairing.claim` audit row with `via: console`. | Owner (79-13 PAIR-PAGE plan, "Owner decisions applied") | 2026-12-14 |

*Accepted risks do not resurface in future audit runs.*

---

## Advisories (non-blocking, not counted in `threats_open`)

Each control below exists in the code and was verified. The gap is only that no repository
test fails if the control is removed. Confirmed by changing the control in memory (a scratch
pytest plugin outside the repository, nothing in the repository was modified) and running the
related tests.

| ID | Control | Finding | Suggested follow-up |
|----|---------|---------|---------------------|
| A1 | `csrf=True` on `POST /fleet/pair/<id>` (T-79-25) | With the flag cleared, 2997 tests across `test_console_pair_page`, `test_console_frame_label`, `test_console_pairing`, `test_csrf`, `test_csrf_reopen`, `test_route_table`, `test_access_matrix`, `test_console_lifecycle` all passed. `test_csrf.py::test_only_the_known_routes_and_the_console_posts_are_flagged` builds its console side from the flags themselves, so it cannot notice a dropped flag. `test_console_pairing.py:398-401` pins only the old `/pair-frame` page. | Add a tokenless-POST test for `/fleet/pair/<id>` (403, frame still pending), mirroring `test_console_lifecycle.py:612`. |
| A2 | `frame_options._require_own_path` (T-79-32) | Replaced by a no-op: `server/test_frame_options.py` and `test_console_lifecycle.py` still passed (65). Shape and link checks in `resolve_state_dir` stay in force; only "the stored path names another frame's directory" is unpinned. Needs a tampered database row to reach. | Add a test that a device row whose `state_path` names another frame raises `OpsError` and changes nothing (as `test_fleet_ops.py:524` does for reactivate). |
| A3 | Screenshot instrument refusal (T-79-04) | Verified by hand (exit 2, no folder created); no test calls `inside_repository` or `main`. | A small test of `inside_repository` and the exit status. |
| A4 | No `<form>` on the Console components page (T-79-19) | Holds today (direct render), not asserted. | Optional: assert `<form` is absent in `test_components_console_page.py`. |

## Observations (no register entry)

- `frame_options.reset_settings` and `delete_history` change the frame first and write the audit
  row in a separate transaction afterwards. If that insert failed, a completed deletion would
  have no success row (the handler then tries to audit a failure). Low residual; the pair claim
  does not have this shape (its audit row is in the same transaction).
- The Retire route and `dlg-unpair` dialog are still served (admin-only, CSRF, pinned by the route
  table). Plan 79-12 PR 3 (removal of the retired-frame concept) is deferred on purpose.
- `79-UAT.md` test 2 still reads "issue / not yet confirmed in Safari"; `79-VERIFICATION.md` records
  the owner's confirmation. The UAT record is stale, not the code.

---

## Verification run (targeted, no full suite)

`PYTHONPATH=.:test-support:companion`, venv python, `-p no:cacheprovider`:

- `test_access_matrix.py`, `test_csrf.py`, `test_route_table.py`: 2882 passed.
- Console server tests (pair page, lifecycle, scope, components, users, sidebar link, nav spaces,
  pairing, page styles, console link, nav personal console, `server/test_frame_options.py`): 311 passed.
- `test_console_reference`, `test_console_stylesheet`, `test_console_only`, `test_console_shell`,
  `test_console_wording_sweep`: 90 passed.
- Browser (Chromium): `test_browser_console_releases`, `_link`, `_sidebar`: 147 passed; row menu: 2;
  state-not-by-colour and touch targets: 12; focus ring sweep: 4; user pairing and fleet dialogs: 42.
- Scratch probes (outside the repository): pair POST without token 403, foreign origin 403, plain
  user 404, disabled owner refused (frame stays pending); served frame-option and pair forms carry
  `csrf_token`; pair page escaping; five in-memory mutations as described above.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-14 | 38 | 38 | 0 | gsd-security-auditor (retroactive, ASVS L1, block_on high) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-14
