# Phase 85 audit: code quality and tidiness (area `code`)

Read-only audit of plan 85-03, measured on branch `wt-85-03` (base `78220aa`,
whose code is main at `fae0386`) on 2026-12-17. Nothing is fixed here: the
tidiness fixes and the gate tightening are plan 85-08. Severity follows
`85-AUDIT-PROTOCOL.md`.

## Gate baseline

Measured on 2026-12-17 with the repository's own virtualenv (Python 3.14.6)
and the project configuration. Plan 85-08 reuses these values as the new
floors (D-18).

1. **Coverage.**
   - Source: the latest green push run of `ci.yml` on main, run
     `50150946195` (commit `ef62e1e`, 2026-12-17 20:31 UTC), aggregate job
     "Lint, test, coverage, attribution", all shards including the browser
     shards. A local full run (`SKYPANE_REQUIRE_BROWSER=1
     scripts/run-all-tests.sh`, Chromium headless shell installed) was
     started and stopped at 23 % of the suite after about 100 minutes
     on the 4-core audit host; it gives no total, so CI is the figure of
     record, as the protocol allows.
   - Total: **96.37 %** (42,781 statements, 1,554 missed; reported `96%`
     against `fail_under = 96`). Measured headroom over the floor: 0.37
     points. A candidate floor for 85-08 is `96` (the whole-number part);
     raising it needs the post-fix measurement.
   - The run after it on main (`50158943502`, commit `fae0386`) is red, see
     CODE-01.
   - The 15 least covered modules (CI report, percent / statements /
     missed):

     | Module | Cover | Stmts | Miss |
     |---|---|---|---|
     | `companion/account_password.py` | 81 % | 54 | 10 |
     | `companion/wizard/place.py` | 82 % | 84 | 15 |
     | `server/plane/render/hold_screens.py` | 82 % | 76 | 14 |
     | `companion/account_address.py` | 83 % | 95 | 16 |
     | `server/plane/calendar_rules/match.py` | 83 % | 94 | 16 |
     | `stub-server/byos_calibration.py` | 83 % | 106 | 18 |
     | `companion/preview_images.py` | 84 % | 63 | 10 |
     | `companion/wizard/choices.py` | 84 % | 89 | 14 |
     | `stub-server/byos_identity.py` | 84 % | 136 | 22 |
     | `companion/flight_card.py` | 85 % | 33 | 5 |
     | `companion/server_error.py` | 85 % | 101 | 15 |
     | `companion/wizard/frame_name.py` | 85 % | 39 | 6 |
     | `server/plane/airline_default_types.py` | 85 % | 85 | 13 |
     | `server/plane/route_sanity.py` | 85 % | 52 | 8 |
     | `companion/co_managers.py` | 86 % | 162 | 22 |

2. **Function size.** `scripts/check_function_size.py check --max 80` over
   the `ci.yml` roots: 6,027 functions scanned, none over 80 (green). The
   script has no exception list. Largest (`report --top 30`, code lines):

   | Lines | Location |
   |---|---|
   | 80 | `companion/ui/shell.py:562` `page_shell` |
   | 80 | `test-support/fake_auth0.py:474` `_make_handler` |
   | 79 | `companion/ui/modal.py:173` `dialog_html` |
   | 78 | `companion/page_context.py:372` `build_page_context` |
   | 77 | `hardware/logtools.py:1287` `build_run_report` |
   | 77 | `firmware/tools/gen_fault_screen.py:506` `main` |
   | 74 | `hardware/logtools.py:2859` `build_parser` |
   | 73 | `server/history_db.py:198` `_create_initial_schema` |
   | 73 | `stub-server/byos_server.py:1295` `Handler._handle_display` |
   | 73 | `companion/js_minify.py:91` `strip_comments` |
   | 70 | `companion/post_actions.py:266` `_handle_illustration_replace` |
   | 69 | `server/plane/render/layout.py:239` `build_canvas` |
   | 66 | `companion/settings/wake_interval.py:420` `wake_interval_group` |
   | 66 | `companion/pages/components_page.py:735` `_dialogs` |
   | 65 | `server/plane/calendar_rules/__init__.py:181` `fetch_ics` |

   The next 15 run from 65 down to 52 lines. Two functions sit exactly on
   the ceiling, so `--max` cannot be lowered without splitting them.

3. **mypy.** `server/.venv/bin/mypy` with the project config: success, no
   issues in 106 source files (green). **mypy candidates**: every non-test
   module of `server/**`, `companion/**`, `stub-server/*`, `deploy/**` not
   in `[tool.mypy] files` (301 modules) was run alone with the project
   config (`mypy --cache-dir <tmp> <module>`). **243 pass with zero
   errors**, 58 report errors. The 243 passing modules:
   `companion/__init__.py`, `companion/access.py`,
   `companion/account_address.py`, `companion/account_delete.py`,
   `companion/account_name.py`, `companion/account_password.py`,
   `companion/airline_actions.py`, `companion/airline_display.py`,
   `companion/airline_suggest_actions.py`, `companion/artwork_airline.py`,
   `companion/audit.py`, `companion/auth.py`, `companion/battery.py`,
   `companion/battery_card.py`, `companion/browser/__init__.py`,
   `companion/build_info.py`, `companion/co_managers.py`,
   `companion/console/__init__.py`, `companion/console/components.py`,
   `companion/console/csv_export.py`, `companion/console/export.py`,
   `companion/console/fleet_view.py`, `companion/console/lifecycle.py`,
   `companion/console/prepare_label.py`, `companion/console/retours.py`,
   `companion/console/routes.py`, `companion/console/users.py`,
   `companion/credits_page.py`, `companion/detection_summary.py`,
   `companion/fast_arming.py`, `companion/flash.py`,
   `companion/fleet_moves.py`, `companion/flight_card.py`,
   `companion/frame_menu.py`, `companion/frame_rename.py`,
   `companion/frame_settings.py`, `companion/frame_state.py`,
   `companion/frame_status.py`, `companion/freshness.py`,
   `companion/health_rows.py`, `companion/health_sections.py`,
   `companion/health_signals.py`, `companion/history_query.py`, every
   `companion/i18n_fr/*.py` catalogue except `__init__.py` and
   `registry.py` (51 files), `companion/identity_delete.py`,
   `companion/layout.py`, `companion/legacy_pages.py`,
   `companion/login_page.py`, `companion/oidc.py`,
   `companion/page_cache.py`, `companion/page_policy.py`,
   `companion/page_styles.py`, `companion/pages/__init__.py`,
   `companion/pages/account_address_page.py`,
   `companion/pages/account_delete_page.py`,
   `companion/pages/account_name_page.py`,
   `companion/pages/account_page.py`,
   `companion/pages/account_password_page.py`,
   `companion/pages/airline_families.py`,
   `companion/pages/airline_missing.py`, `companion/pages/airline_rows.py`,
   `companion/pages/airline_sheet.py`,
   `companion/pages/airline_types_fragment.py`,
   `companion/pages/audit_page.py`, `companion/pages/co_managers_card.py`,
   `companion/pages/components_console.py`,
   `companion/pages/components_page.py`, `companion/pages/config_page.py`,
   `companion/pages/detection_page.py`,
   `companion/pages/fleet_frames_list.py`,
   `companion/pages/fleet_options.py`, `companion/pages/fleet_page.py`,
   `companion/pages/fleet_tiles.py`, `companion/pages/frame_name_page.py`,
   `companion/pages/frame_settings_page.py`,
   `companion/pages/health_page.py`, `companion/pages/history_fragment.py`,
   `companion/pages/home_battery_row.py`,
   `companion/pages/home_feedback.py`,
   `companion/pages/home_flight_card.py`,
   `companion/pages/home_info_panels.py`,
   `companion/pages/home_notice.py`, `companion/pages/home_page.py`,
   `companion/pages/home_pills.py`, `companion/pages/home_recent_strip.py`,
   `companion/pages/home_state.py`, `companion/pages/home_stats.py`,
   `companion/pages/home_title.py`, `companion/pages/pair_console_page.py`,
   `companion/pages/pair_frame_page.py`,
   `companion/pages/personalisation_cards.py`,
   `companion/pages/prepare_calibration_step.py`,
   `companion/pages/prepare_label_page.py`,
   `companion/pages/prepare_page.py`,
   `companion/pages/release_history_card.py`,
   `companion/pages/release_policy_card.py`,
   `companion/pages/reset_page.py`, `companion/pages/resolve_forms.py`,
   `companion/pages/retours_page.py`,
   `companion/pages/route_sources_card.py`,
   `companion/pages/system_cards.py`, `companion/pages/system_list.py`,
   `companion/pages/update_settings_page.py`,
   `companion/pages/users_page.py`,
   `companion/pages/welcome_email_page.py`,
   `companion/pages/welcome_page.py`,
   `companion/pages/wifi_change_card.py`,
   `companion/pages/wizard_frame_name_page.py`,
   `companion/pages/wizard_look_page.py`,
   `companion/pages/wizard_name_page.py`,
   `companion/pages/wizard_place_art.py`,
   `companion/pages/wizard_place_page.py`,
   `companion/pages/wizard_ready_page.py`,
   `companion/pages/wizard_shell.py`, `companion/preload_assets.py`,
   `companion/quiet_server.py`, `companion/release_history.py`,
   `companion/release_policy.py`, `companion/request_body.py`,
   `companion/resolve_dialog.py`, `companion/route_types.py`,
   `companion/screens.py`, `companion/settings/__init__.py`,
   `companion/settings/form.py`, `companion/settings/form_post.py`,
   `companion/settings/layout_picker.py`,
   `companion/settings/quiet_hours.py`,
   `companion/settings/redraw_period.py`,
   `companion/settings/runway_led.py`, `companion/settings/theme.py`,
   `companion/settings/wake_interval.py`, `companion/sign_in_config.py`,
   `companion/software_actions.py`, `companion/tester_feedback.py`,
   `companion/throttle.py`, `companion/ui/__init__.py`,
   `companion/ui/components.py`, `companion/ui/console_only.py`,
   `companion/ui/entity_list.py`, `companion/ui/filter.py`,
   `companion/ui/groups.py`, `companion/ui/modal.py`,
   `companion/ui/nav.py`, `companion/ui/save_bar.py`,
   `companion/ui/segmented.py`, `companion/ui/shell.py`,
   `companion/ui/splash.py`, `companion/ui/time.py`,
   `companion/upload_form.py`, `companion/user_pairing.py`,
   `companion/user_view.py`, `companion/wake.py`, `companion/welcome.py`,
   `companion/welcome_email.py`, `companion/wifi_change.py`,
   `companion/wizard/__init__.py`, `companion/wizard/choices.py`,
   `companion/wizard/flow.py`, `companion/wizard/frame_name.py`,
   `companion/wizard/place.py`, `companion/wizard/steps.py`,
   `deploy/backup/backup_gate.py`, `deploy/backup/skypane_backup.py`,
   `server/companion_origin.py`, `server/firmware/__init__.py`,
   `server/firmware/offer.py`, `server/frame_options.py`,
   `server/net/__init__.py`, `server/pairing/__init__.py`,
   `server/plane/__init__.py`, `server/plane/airline_prefixes.py`,
   `server/plane/calendar_rules/__init__.py`,
   `server/plane/calendar_rules/registry.py`, `server/plane/detect.py`,
   `server/plane/enrich.py`, `server/plane/name_overrides.py`,
   `server/plane/render/__init__.py`, `server/plane/render/__main__.py`,
   `server/plane/render/cli.py`,
   `server/plane/render/giant/continue_screen.py`,
   `server/plane/render/giant/step_bar.py`,
   `server/plane/render/glyphs.py`, `server/plane/render/identifier.py`,
   `server/plane/render/landscape.py`,
   `server/plane/render/landscape_card.py`,
   `server/plane/render/layout.py`, `server/plane/render/style.py`,
   `server/plane/route_sanity.py`, `server/plane/runway_geometry.py`,
   `server/plane/unresolved_prefixes.py`, `server/poll_loop.py`,
   `server/polling/__init__.py`, `server/result_band.py`,
   `server/update_result.py`, `server/wifi_setup_request.py`,
   `server/wizard_fast.py`, `stub-server/make_test_panel.py`.
   A module passing alone does not prove the whole list passes together;
   85-08 adds them and runs `mypy` once on the widened list.

4. **ruff.** `ruff check .` (gate rule set): all checks passed (green).
   - **unused noqa** (`--extend-select RUF100`): **531** unused
     suppressions: 517 `E402` (inert because `E402` is in the global
     `ignore`), 9 `BLE001`, 2 `PLC0415`, 1 `F401`, 1 `SLF001`, 1 `A002`
     (rule families not enabled). 532 `noqa` comments in total across the
     Python roots.
   - With the global ignore removed (`ruff check --isolated --select
     E402,RUF100 --exclude server/vendor .`): 24 real `E402` sites carry no
     `noqa` (12 in `stub-server`, 5 in `server/polling`, 4 in `companion`,
     3 in `server`) and 113 suppressions are stale (34 of them under
     `design-exploration/`, 2 under `.planning/`).
   - Report only, not a gate (`--extend-select F401,F841,B,ARG`): 1,204
     findings; `ARG001` 657, `ARG005` 268, `B905` 167, `ARG002` 58, `B904`
     25, `B007` 15, `B023` 6 (all in test files), `B026` 3 (a `.planning`
     spike), `B017` 2, `B018` 2, `B008` 1 (an immutable `NamedTuple`
     default, not a defect). No `F401`/`F841` outside existing `noqa`.

5. **Guards and ceilings.**
   - `scripts/check_comment_history.py check`: exit 0 (green).
   - `scripts/check_spdx_headers.py check`: exit 0 (green).
   - Size ceilings: `companion/test_structure_guards.py` holds the
     1500-line file ceiling and the 80-line function ceiling for
     companion production code; eight stylesheets are named exceptions
     (`style.css` 9,357 lines, `style-admin.css` 4,961,
     `style-console-lists.css` 2,436, `style-console.css` 2,161,
     `style-place.css` 1,838, `style-airlines.css` 1,550,
     `style-console-phone.css` 1,545, `style-display.css` 1,523). Nearest
     unlisted companion files: `style-home.css` 1,415,
     `static/frame-prep/app.js` 1,337, `ui/base.py` 1,311, `app.py` 1,268.
     `scripts/ci_gates.py` checks JUnit totals (executed floor, skipped
     ceiling), not file sizes.
   - `mypy` override list: 77 modules under the strict flags; two of them
     are not in `files` (CODE-03).

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| CODE-01 | code | high | CI gate red on main at the audit base: `ci.yml` push run `50158943502` on `fae0386` fails `companion/test_frame_data_page.py:530` (`test_the_owners_legal_reading_of_feedback_is_an_open_checklist_item`); a fix commit `7506efb` was on main with its CI still running at audit time. Recommendation: confirm the run on `7506efb` (or later) is green and that `fail_under` holds on it. | fixed (main CI green on 7506efb, run after #1163) | #1163 |
| CODE-02 | code | low | `pyproject.toml:141` `[tool.mypy] files` lists 106 modules; 243 more non-test modules pass alone with zero errors (Gate baseline item 3). Recommendation: add them in 85-08 and run `mypy` on the widened list. | to fix | - |
| CODE-03 | code | low | `pyproject.toml:269-270` the strict override names `server.wizard_state` and `server.companion_origin`, which are not in `files`, so the strict flags are never applied to them (`server/wizard_state.py` alone reports mypy errors). Recommendation: add both to `files` after fixing `server/wizard_state.py`, or drop them from the override. | to fix | - |
| CODE-04 | code | low | `pyproject.toml:35` `ignore = ["E402"]` makes 517 `# noqa: E402` comments inert (for example `companion/app.py:46`); with E402 enabled 24 sites lack a `noqa` (for example `stub-server/byos_server.py`) and 113 `noqa` are stale. Recommendation: pick one mechanism: drop the global ignore and keep exact per-line `noqa`, or remove the per-line comments. | to fix | - |
| CODE-05 | code | low | Unused non-E402 suppressions: `companion/app.py:50` (`F401`, unused), `companion/health_signals.py:566` (`BLE001`), `deploy/ops/skypane_ops.py:228` (`A002`), `stub-server/test_ota_offer.py:698` (`SLF001`), `BLE001` in `companion/test_oidc.py:343`, `server/test_fleet_db.py:370,453`, `server/test_fleet_schema3.py:91`, `server/test_fleet_schema4.py:109`, `server/test_sqlite_migrations.py:297,675,767`. Recommendation: remove, then enable `RUF100` in the gate. | to fix | - |
| CODE-06 | code | low | `companion/app.py:46-50` imports `airlines_page` only so tests can reach `app.airlines_page.*` (`companion/test_post_origin.py`); production carries an import for a test. Recommendation: have the test import `companion.pages.airlines_page` directly and drop the import. | to fix | - |
| CODE-07 | code | low | Functions with no caller anywhere in the repository: `companion/pages/airline_missing.py:66` `_family_label`, `companion/pages/diag_card.py:377` `frame_items_html`, `companion/pages/users_page.py:378` `_guard_ids`, `companion/ui/console_only.py:73` `brief_html`, `server/device_dirs.py:159` `devices_dir_exists`, `server/fleet_ops.py:531` `_reset_directory`, `test-support/companion_app_server.py:363` `served_core_stylesheet`, `test-support/frame_menu_support.py:59,65` `click_add`, `click_add_without_script`, `test-support/update_settings_support.py:102` `stored_result`. Recommendation: delete. | to fix | - |
| CODE-08 | code | low | CSS blocks no Python, JS or template of the companion emits: `companion/static/style.css:5233` `.now-showing*`, `:1288` `.wake-slider`, `:5027` `.quick-actions`, `:3586` `.illustration-grid`, `:4593` `.home-section`, `:3313` `.status-page`, `companion/static/style-admin.css:68` `.fleet-confirm__form`. About 60 more element or modifier classes are not found as literal strings (for example `style-admin.css` `.prepare-mark--*`, `.data-card__*`, `style.css` `.battery-trend-section--*`, `.stat-tile__gauge`) and need a per-class check, since some blocks build their class names with `%s__`. Recommendation: delete the confirmed blocks; verify the candidates in a browser before deleting. | to fix | - |
| CODE-09 | code | low | Near-identical helpers in two or three files: `companion/console/csv_export.py:113` and `companion/console/export.py:50` `_send_plain`; `companion/console/prepare.py:428`, `prepare_calibration.py:68`, `prepare_label.py:30` `_label_id`; `companion/export_api.py:115` `_presented_token` and `deploy/ops/skypane_ops.py:115` `presented_token`; `companion/pages/audit_page.py:490` and `retours_page.py:168` `_day_label`; `companion/pages/update_page.py:298` `_fill_html` and `update_settings_page.py:135` `_fill`; `server/plane/render/giant/compose.py:64` `_lettering_box` and `compose_c.py:29` `lettering_box`; `server/wifi_setup_request.py:127` `cancel` and `server/wifi_setup_result.py:143` `clear`; `test-support/companion_app_server.py:531` `read_stdout` and `test-support/skypane_frame_server.py:103` `stdout_text`. Recommendation: one shared helper each, except where a module must stay import-free (the ops endpoint). | to fix | - |
| CODE-10 | code | medium | Tests outside `companion/` assert production source text, which the behaviour-over-source rule forbids but `companion/test_suite_guards.py:36` only enforces for `companion/` and `companion/browser/`: `server/test_config_history.py:1327-1332` (constant names in `server/history_db.py`), `:1350-1356` (banned words in `server/history_db.py` and `server/wake.py`), `:1491-1500` (regex over `execute(` calls), `:1456-1470` (readers of `wake_epochs`). Recommendation: rewrite as behaviour tests (schema read from a created database, query plans) and extend the guard to the other test roots. | to fix | - |
| CODE-11 | code | low | Production comments that narrate project history rather than the code: `companion/frame_state.py:28,45` and `companion/ui/time.py:79,208` ("untouched by this plan; migrated later"), `companion/ui/base.py:396-397,473,492`, `server/plane/illustrations.py:125` ("newly live-resolved this phase"), `hardware/logtools.py:114` ("this phase's"), `firmware/main/api_client.c:450` ("before this plan"), `firmware/main/ota.h:22` ("a later plan"). Recommendation: reword to the invariant, or delete; extend `scripts/check_comment_history.py` to the phrases "this plan" / "this phase". | to fix | - |
| CODE-12 | code | low | 48 test comments and docstrings narrate plans or phases (`companion/test_structure_guards.py:10-19,29`, `companion/test_status_pages_07.py:216,601,612`, `companion/test_companion_app_02.py:1016`, `companion/browser/test_browser_ux_helpers.py:1451`, ...), and `companion/test_status_pages_07.py:892` carries ticket-style ids that the comment-history guard does not catch. Recommendation: reword; widen the guard's patterns. | to fix | - |
| CODE-13 | code | low | `server/test_plane_detection.py:167-176` test names and docstrings name `select_runway3_aircraft`, which no longer exists (`server/plane/detect.py:511` `select_aircraft_for_runway`). Recommendation: rename the tests. | to fix | - |
| CODE-14 | code | low | Browser tests that skip on the state of their own seeded app, so a seed change can turn them into silent skips: `companion/browser/test_browser_perf_quick_wins.py:43` ("shows no ambient loop"), `:146` ("no flights list to pull"). Recommendation: make the seed guarantee the state and assert it, instead of skipping. | to fix | - |
| CODE-15 | code | low | Large production files outside the companion ceiling, which no gate bounds: `hardware/logtools.py` 2,972 lines, `server/poll_cycle.py` 1,765, `server/fleet_db.py` 1,706, `stub-server/byos_server.py` 1,520; `companion/static/style-home.css` 1,415 is 85 lines under the companion ceiling. Recommendation: either extend the file ceiling to `server/` and `stub-server/` with named exceptions, or record the choice. | to fix | - |
| CODE-16 | code | medium | `deploy/backup/skypane_backup.py:118-125` `DEVICE_INCLUDE_FILES` lists six per-frame files; the newer per-frame files `fast_checkins.json` (`server/fast_checkins.py:33`), `wizard.json` (`server/wizard_state.py:33`), `wifi_setup_request.json`, `wifi_setup_handed.json`, `wifi_setup_result.json` and `update_result.json` are neither archived nor in `KNOWN_EXCLUDED`, so a restore loses them and each night prints one drift line per frame and file (`:258-275`). Recommendation: decide per file (include or known-excluded) and add a test that every per-frame file name the server writes is in one of the two lists. | to fix | - |
| CODE-17 | code | low | `ruff` bug-prone patterns in tests (report only): `B023` loop variable captured late in `companion/browser/test_browser_ux_02.py:235`, `companion/test_diag_card.py:66`, `companion/test_diag_card_period.py:79`, `companion/test_fleet_tiles.py:59`, `companion/test_system_tiles.py:79`, `server/test_poll_loop.py:3235`; `B017` blind `pytest.raises(Exception)` in `server/test_fleet_sessions.py:256,289`; `B018` useless expressions in `companion/test_page_context.py:122,134`. Recommendation: fix these 10 sites; consider adding `B023` and `B017` to the gate. | to fix | - |
