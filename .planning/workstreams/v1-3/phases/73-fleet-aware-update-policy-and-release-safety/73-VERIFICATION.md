---
phase: 73-fleet-aware-update-policy-and-release-safety
verified: 2026-12-06T08:40:00Z
status: passed
score: 4/4 must-haves verified
overrides_applied: 0
behavior_unverified: 3
behavior_unverified_items:
  - truth: "On the day the policy ships on the production host, no frame (the live one included) is offered anything"
    why_human: "Nothing is deployed. Proven on a real device server with a legacy registry and a live-like frame (test_the_live_frame_is_offered_nothing_while_its_type_has_no_pointer), not on the production host; the check belongs to the first deploy (73-ROLLOUT.md section 5, step 3)"
  - truth: "A real frame installs a promoted release through the new path and keeps its previous firmware when the install fails"
    why_human: "No firmware change in this phase and no release has passed through the policy yet; the first real run is the Phase 75 release"
  - truth: "The owner's Frame settings page, Versions page and Frames in error block on a real phone"
    why_human: "Browser tests at 360 and 1280 px pass (50 tests, English and French); a look on a real handset is the owner's"
covered_files:
  - server/firmware/versions.py
  - server/firmware/offer_policy.py
  - server/firmware/offer.py
  - server/firmware/registry.py
  - server/firmware/frame_update.py
  - server/update_settings.py
  - server/device_config.py
  - stub-server/byos_server.py
  - companion/release_policy.py
  - companion/software_actions.py
  - companion/firmware_frames.py
  - companion/pages/release_policy_card.py
  - companion/pages/update_settings_page.py
  - companion/pages/frame_settings_page.py
  - companion/frame_settings.py
  - ARCHITECTURE.md
  - deploy/README.md
  - pyproject.toml
covered_digest: "v4:sha256:0f790652c0400dbf3a89fa459325cad075e96088ff195dd254e54c7203d2c1fe"
---

# Phase 73: Fleet-Aware Update Policy and Release Safety Verification Report

**Phase goal:** Every frame updates itself automatically, as the owner decided, and an administrator keeps the brakes: a recommended release per hardware type, a pause switch, a critical override and a breaker that stops a bad release on its own, with several frames of one type handled correctly.
**Verified:** 2026-12-06 on `origin/main` at `bc889e2a` (all twelve code and documentation plans merged as PRs 780 to 794; the branch of this report is cut from it, nothing to merge).
**Status:** passed. No override is needed: the roadmap and requirements wording was corrected on 2026-12-06 to match what shipped (see Owner review 4). The owner-review items below are resolved by the owner.
**Re-verification:** No, first report.

## Verdict

All four roadmap success criteria and UPD-01 to UPD-08 are met in the merged code and proven by tests that were run again on this tree. Every gate is green except the known local-only failures, which are identical in count and file to the base before the phase. **Nothing is deployed**: no production host was touched and no deploy workflow run was started by this phase (evidence in "No-deploy evidence").

The shipped product differs in three places from the wording the roadmap and requirements first carried (postponement, the owner page placement, release notes in English). They are owner decisions taken during execution, recorded in the plan summaries and listed under "Owner review". On 2026-12-06 the owner confirmed them and the tracking files were reworded to match, so the report no longer carries an override. A Phase 73 follow-up, the battery gate extended to the administrator's schedule (Owner review 1), is done in a separate pull request and is not part of this verification.

## Gates run on this tree

Host: macOS laptop, the repository venv, `origin/main` at `bc889e2a`. Python is the repository interpreter.

| Gate | Command | Result |
|------|---------|--------|
| Full suite and coverage floor | `PYTHON=<venv python> ./scripts/run-all-tests.sh` | exit 1: 15613 passed, 5012 skipped, 168 failed, 49 errors; coverage 96.48 (floor 96 reached). The 168 failures are the known local-only set (listed below) and equal the count the plan summaries record on the base before this phase; the 49 errors are in one Phase 74 file (see below). |
| Lint | `ruff check .` | exit 0, all checks passed |
| Types | `mypy` | exit 0, 90 source files, no issues |
| Function size | `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts` | exit 0, 3933 functions, none over 80 |
| Comment history | `scripts/check_comment_history.py check` | exit 0 |
| SPDX headers | `scripts/check_spdx_headers.py check` | exit 0 |
| Docs test | `pytest deploy/tests/test_docs.py` | 34 passed |
| Freeze guard | `git diff --quiet 6de23a26 origin/main -- stub-server/test_ota_offer.py stub-server/test_measured_fields_freeze.py stub-server/measured_fields_freeze.json firmware/` (6de23a26 is the commit before the first Phase 73 merge) | exit 0, no diff. The `main`-relative form in the plan is trivially true here because the work is already merged. |
| Server, device server, offer, registry (quick set) | `pytest -n 4 server/firmware server/test_update_settings.py server/test_firmware_reconcile.py stub-server/test_ota_offer.py test_ota_fleet_regression.py test_update_policy_offer.py test_update_policy_fleet.py test_measured_fields_freeze.py test_hw_claim.py` | 870 passed (three further runs 870 passed, see flake note) |
| Offer table and invariant sweep | `pytest server/firmware/test_offer_policy.py -k "invariant or table"` | 80 passed; the 36288-case sweep sets up in 1.2 s |
| Companion pages, routes, matrix, i18n | `pytest -n 4` over the 16 phase files (release policy, per-frame versions, firmware frames, update settings routes, page and leakage, frame settings, access matrix, route table, console audit, i18n, csrf) | 2925 passed |
| Further per-task rows of 73-VALIDATION.md | config, quiet-hours and Home files, `companion -k "audit or activity"` | 416 passed; 186 passed, 140 skipped (skips are browser files, see next row) |
| Real browser | `PLAYWRIGHT_BROWSERS_PATH=<scratch dir with symlinks to the installed Chromium> pytest companion/browser/test_browser_release_policy.py test_browser_update_settings.py test_browser_frame_settings.py` | 50 passed |

The 168 local-only failures, by file: `server/test_golden_giant_render.py` 84, `deploy/tests/test_activate.py` 63, `server/test_updating_screen_mask.py` 3, `server/test_fault_screen_mask.py` 3, `server/pairing/test_pairing_image.py` 3, `companion/test_theme_preview_profile.py` 3, `server/test_history_maintenance.py` 2, `deploy/tests/test_install_backup_key.py` 2, `companion/test_app_server_fixture.py` 2, `server/test_golden_render.py` 1, `deploy/tests/test_mac_pull.py` 1, `deploy/tests/test_backup.py` 1. None is in a file this phase owns; they are image-hash, shell-tool and `/proc` differences on a macOS host.

The 49 errors are `test-support/test_frame_prep_leak_scan.py` (Phase 74), raised inside the full run because the host's Chromium build differs from the one Playwright wants. The same file passes (77 passed) when `PLAYWRIGHT_BROWSERS_PATH` points at a directory that links the installed build. Not a Phase 73 file.

Flake note: the first quick-set run after the full suite reported one failure, `stub-server/test_ota_offer.py::test_third_counted_failure_withdraws_offer_in_the_same_response` (a pinned, unchanged file). It passed in the full suite and in three repeats of the same set, in three isolated runs and in twelve repeats of the three device-server files under `-n 4`. I could not reproduce it and have no failure text; recorded, not explained.

## Observable Truths (roadmap success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | An owner sets a frame's update mode (automatic by default, live frame included, or ask me); in ask-me mode an update card shows the release notes and lets the owner install it and cancel an accepted update; the frame's page shows the installed version and the last result; a failed installation is shown while the frame keeps its previous firmware | VERIFIED (the tracking wording now matches the shipped surface) | Mode and accept: `companion/software_actions.py` (POST mode, accept, cancel, all `OWNER_DEVICE`, CSRF), `companion/pages/update_settings_page.py`, `server/update_settings.py`. Tests: `test_update_settings_routes.py` (39: mode both values, closed set, accept only the offered release, stale and forged versions, co-manager and administrator allowed, cancel), `test_update_settings_page.py` (45: version in mono, last result, switch, card states, French typography, "stays on" sentence in both languages for a failure and a rollback), `stub-server/test_update_policy_offer.py::test_the_live_frame_follows_automatic_updates_by_default`. Browser: `test_browser_update_settings.py` at 360 px with scripts blocked, English and French. Owner controls on the frame's Frame settings page: Install, and Cancel for an accepted update. D-07 superseded: the pages carry no "Later" in either language (`test_the_card_has_no_later_choice_and_no_postponement_anywhere`, `test_there_is_no_postponement_keyword`). Notes: shown behind a closed "What's new" bar, the notes keep their own (English) text, the interface around them is French (`test_the_notes_title_and_disclosure_are_in_french_and_the_notes_keep_their_own_text`); the owner accepted English-only notes (Owner review 3). |
| 2 | Automatic frames are offered only the recommended release of their type; on ship day no frame, the live one included, starts an installation nobody chose | VERIFIED | `server/firmware/registry.py::set_recommended` (refuses unknown, paused, bench, below-floor and image-missing releases), `server/firmware/offer_policy.py` (`no_target` without a pointer), `stub-server/byos_server.py` (decision through `decide_offer`). Tests: `test_no_pointer_offers_nothing_to_any_frame_and_leaves_the_registry_bytes` and `test_the_live_frame_is_offered_nothing_while_its_type_has_no_pointer` (real device-server process, legacy registry, byte-identical afterwards), `test_a_promoted_release_reaches_every_frame_of_its_type`, `server/firmware/test_recommended_pointer.py` (bench, below floor, missing and wrong-size image all refused with the registry unchanged), `test_offer_policy.py::test_no_pointer_offers_nothing_to_any_frame`. |
| 3 | An administrator can pause a release for a type at any time, even after frames acknowledged it; a critical release is offered to ask-me frames too, but never on low battery or in quiet hours | VERIFIED | `registry.pause_release`, `resume_release`, `set_critical`; `offer_policy` checks `paused` first on both sources and lets `critical` lift only the mode gate. Tests: `stub-server/test_update_policy_offer.py::test_a_pause_stops_the_offer_to_a_frame_that_acknowledged_it` (offered event recorded, then both frames get nothing; resume offers again), `test_a_critical_release_reaches_an_ask_me_frame_without_acceptance`, `test_a_critical_release_never_passes_quiet_hours_or_a_low_battery` (3650 mV and no reading refused); `test_offer_policy.py::test_invariant_a_paused_release_is_never_offered`, `test_invariant_critical_changes_only_ask_me_decisions_that_lacked_the_accept`, `test_invariant_quiet_hours_hold_every_recommended_offer`, `test_invariant_a_recommended_offer_needs_a_known_good_battery` (sweep of 36288 decisions); admin routes `test_release_policy_routes.py` (admin-only, CSRF, confirmation first for promote, resume and critical, one Activity row per action, registry bytes unchanged on every refusal). |
| 4 | With two or more frames of one type: the first completed installation no longer cancels the offer for the others, one frame's repeated failures no longer fail the type, and a release with too many early failures or rollbacks across frames pauses itself with a reason the administrator sees | VERIFIED | `server/firmware/offer.py` (per-frame rows `_record_install`, `_record_failure`, `_settle_schedule`, `_note_early_failure`, `_trip_breakers`; `BREAKER_EARLY_WINDOW_S = 72 * 3600`, `BREAKER_DISTINCT_FRAMES = 2`). Tests: `test_update_policy_offer.py::test_a_promoted_release_reaches_every_frame_of_its_type`; `stub-server/test_update_policy_fleet.py` (one frame's failures stop only that frame; two frames failing early pause the release for the whole type; a schedule survives one frame's failures); `test_reconcile_policy.py` (52, among them `test_one_frame_failing_three_times_exhausts_only_that_frame`, `test_two_frames_failing_the_recommended_release_early_pause_it`, `test_one_frames_repeated_failures_never_pause_the_release`, `test_the_window_is_half_open_from_the_promotion`, `test_resuming_after_a_breaker_pause_starts_the_release_over`). Reason shown: `release_policy_card` breaker card (window and distinct-frames count from the constants), `test_release_policy_card.py::test_a_breaker_pause_says_why_with_the_number_of_frames` and `test_the_breaker_row_counts_the_failures_it_has_seen`. |

**Score:** 4/4.

## Requirements Coverage

| ID | Requirement | Status | Code | Proving tests (names are in the files above) | Result |
|----|-------------|--------|------|-----------------------------------------------|--------|
| UPD-01 | Owner sets a frame's mode: automatic (default, live frame included) or ask me | SATISFIED | `server/update_settings.py`, `server/device_config.py` (`update_mode` stored only as `ask`), `companion/software_actions.py`, `update_settings_page.py` | `server/test_update_settings.py` (an unknown stored value reads as ask me, an unreadable file as automatic, an untouched file keeps its bytes); `test_update_settings_routes.py`; `test_update_policy_offer.py::test_the_live_frame_follows_automatic_updates_by_default`, `test_an_unrecognised_update_mode_is_never_offered_automatically` | pass |
| UPD-02 | Ask-me card on the Frame settings page: Install and cancel of an accepted update; release notes in English behind "What's new", interface in English and French | SATISFIED | `update_settings_page.card_html`, `software_actions.accept`, `offer_policy._mode_gate` | Accept: `test_an_ask_me_frame_is_offered_nothing_until_its_owner_accepts`, `test_an_acceptance_of_another_version_offers_nothing`, `test_update_settings_routes.py` accept rows, `test_offer_policy.py::test_invariant_ask_me_without_the_accept_gets_no_plain_recommended_offer`. Cancel: `test_update_settings_routes.py` cancel rows. No postponement exists (D-07 superseded). Notes: the owner accepted English-only notes, Owner review 3 | pass |
| UPD-03 | Pause per release and type, also after acknowledgement; resume | SATISFIED | `registry.pause_release`, `resume_release`; `offer_policy` (paused first) | `test_a_pause_stops_the_offer_to_a_frame_that_acknowledged_it`, `test_registry_policy.py::test_pause_ignores_acknowledgement`, `test_invariant_a_paused_release_is_never_offered`, `test_release_policy_routes.py` pause and resume rows | pass |
| UPD-04 | Critical overrides the mode, never low battery or quiet hours | SATISFIED | `offer_policy._mode_gate`, `decide_offer`; `registry.set_critical` | `test_a_critical_release_never_passes_quiet_hours_or_a_low_battery`, `test_invariant_critical_changes_only_ask_me_decisions_that_lacked_the_accept`, `test_invariant_quiet_hours_hold_every_recommended_offer`, `test_invariant_a_recommended_offer_needs_a_known_good_battery`; moving the pointer clears critical (`test_moving_the_pointer_resets_critical`) | pass |
| UPD-05 | A release pauses itself after early failures across frames; one frame's failures no longer fail the type | SATISFIED | `server/firmware/offer.py` reconcile and breaker; `registry.apply_reconcile` | `test_reconcile_policy.py`, `stub-server/test_update_policy_fleet.py`, `test_registry_policy.py::test_resuming_a_breaker_pause_clears_the_evidence_of_that_release_only`; admin visibility `test_release_policy_card.py` | pass |
| UPD-06 | Administrator sets the recommended release per type; automatic frames follow only it | SATISFIED | `registry.set_recommended`, `clear_recommended`; `companion/release_policy.py` (promote with confirmation) | `test_recommended_pointer.py` (16), `test_offer_policy.py` (offer table, 64 rows), `test_update_policy_offer.py`, `test_release_policy_routes.py` promote rows | pass |
| UPD-07 | Installed version and last installation result on the frame's page; a failed installation leaves the previous firmware and is shown to the owner | SATISFIED | `server/firmware/frame_update.py` (`frame_update_state`, `LastResult`), `companion/firmware_frames.py`, `update_settings_page`, `fleet_view` (administrator's per-frame Versions view) | `server/firmware/test_frame_update.py` (34, including a rollback keeping the old build running), `companion/test_firmware_frames.py` (26), `test_update_settings_page.py::test_a_failed_installation_says_the_frame_keeps_its_previous_firmware_in_both_languages`, `test_versions_per_frame.py` (12), leakage `test_update_settings_leakage.py` (5, no address, token or other frame's fact on an owner page in either language) | pass |
| UPD-08 | With several frames of one type the first completed installation no longer cancels the offer for the others | SATISFIED | `offer_policy.decide_offer` reads only the requesting frame; `offer.py` per-frame rows | `test_a_promoted_release_reaches_every_frame_of_its_type`, `test_offer_policy.py::test_several_frames_table`, `test_one_frames_install_or_failures_leave_another_frames_decision_alone`, `test_invariant_other_frames_rows_never_change_this_frames_decision`, `test_a_schedule_survives_one_frames_failures_and_reaches_the_rest` | pass |

All eight IDs appear in the plan frontmatter and in REQUIREMENTS.md; no requirement mapped to Phase 73 is unclaimed.

## Owner Decisions (73-CONTEXT.md)

| Decision | Status | Where implemented | Test |
|----------|--------|-------------------|------|
| D-01 automatic for every frame, live one included | VERIFIED | `update_settings.offer_settings` (absent key reads automatic); 73-02, 73-06 | `test_the_live_frame_follows_automatic_updates_by_default` |
| D-02 follow only the promoted release; no type has one on ship day | VERIFIED | `offer_policy` (`no_target`); `set_recommended`; nothing written at deploy (73-01) | `test_no_pointer_offers_nothing_to_any_frame_and_leaves_the_registry_bytes` |
| D-03 pause even after acknowledgement; critical never beats battery or quiet hours | VERIFIED | `offer_policy` gate order (73-03), setters (73-04) | the invariant sweep, `test_a_pause_stops_the_offer_to_a_frame_that_acknowledged_it` |
| D-04 first install does not cancel others; one frame's failures do not fail the type | VERIFIED | per-frame rows and `_settle_schedule` (73-05) | `test_update_policy_fleet.py`, `test_reconcile_policy.py` |
| D-05 forward-only, expand-only migrations; the previous release still runs | VERIFIED | `_serialisable` omits an empty policy; update keys omitted at default (73-01, 73-02, 73-04) | `server/firmware/test_policy_compat.py` (10), `test_update_settings.py::test_the_previous_release_reads_a_file_holding_the_new_keys`, `test_a_frame_with_no_update_setting_keeps_its_bytes` |
| D-06 settings in `device_config.json`, read fail-open, not `fleet.db` (costly to reverse, accepted) | VERIFIED | `server/update_settings.py`, `server/device_config.py` (73-02); one read per poll before any lock (73-06) | `test_an_unreadable_file_reads_as_automatic`, `test_an_unreadable_config_reads_as_automatic` (HTTP). Reversibility note carried: moving to `fleet.db` later needs a schema migration the previous release cannot open; revisit above a few dozen frames |
| D-07 no Later, no postpone (superseded) | VERIFIED as decided | no key, field, reason or route; 73-02, 73-03, 73-07, 73-10, 73-11 | `test_there_is_no_postponement_keyword`, `test_the_retired_postponement_key_never_reaches_a_caller`, `test_there_is_no_postponed_state_or_field`, `test_the_card_has_no_later_choice_and_no_postponement_anywhere` |
| D-08 automatic install at the next allowed wake, no calm state | VERIFIED | no extra window in `decide_offer` (quiet hours, then battery) | `test_a_recommended_frame_inside_quiet_hours_is_offered_nothing`, `test_quiet_hours_hold_the_recommended_release_before_the_battery_is_looked_at` |
| D-09 breaker on two different frames; one frame stops only itself after 3 attempts | VERIFIED | `BREAKER_DISTINCT_FRAMES = 2`, `MAX_ATTEMPTS = 3` | `test_one_frames_repeated_failures_never_pause_the_release`, `test_one_frames_failures_stop_only_that_frame` |
| D-10 automatic path upgrade-only; rollback is the administrator's explicit schedule | VERIFIED | `offer_policy._version_gate`; the schedule source may downgrade | `test_recommended_path_never_offers_a_downgrade`, `test_schedule_may_downgrade`, `test_invariant_a_recommended_offer_is_strictly_an_upgrade` |
| D-11 server battery gate at 3700 mV on this request, unknown refused, critical never overrides | VERIFIED (recommended path only, see Owner review 1) | `offer_policy.DEFAULT_BATTERY_MIN_MV = 3700`, `_POLICY_GATED_SOURCES`; `byos_server` passes the profile's recover level | `test_battery_gate_boundary_is_the_profile_recover_level`, `test_the_recommended_release_needs_the_profile_battery_level`, `test_a_critical_release_never_passes_quiet_hours_or_a_low_battery` |
| D-12 quiet hours hold automatic and critical offers; an administrator's scheduled install ignores them (existing test unchanged) | VERIFIED | `decide_offer`, `_POLICY_GATED_SOURCES` | `test_schedule_still_offered_in_quiet_hours_without_battery_header`, `test_the_administrators_schedule_still_reaches_an_ask_me_frame`; `stub-server/test_ota_offer.py` has no diff against the phase base |
| D-13 breaker window 72 h from promotion, every counted failure including download failures, evidence keyed by the event's version, resume clears evidence | VERIFIED | `offer.py` (`BREAKER_EARLY_WINDOW_S`, `COUNTED_FAILURES` from `versions.py`, anchors `set_at` then `scheduled_at`), `registry.resume_release` | `test_the_window_is_half_open_from_the_promotion`, `test_every_counted_token_is_recorded_as_a_failure_or_a_rollback`, `test_evidence_from_two_batches_trips_the_breaker`, `test_resuming_after_a_breaker_pause_starts_the_release_over` |
| D-14 defaults: (a) EN and FR owner summary typed by the administrator, (b) Retry this frame, (c) co-managers may change mode and accept, (d) unrecognised mode reads as ask me, (e) postpone presets 1, 7, 30 | (b), (c), (d) VERIFIED; (a) changed, (e) void with D-07 | (b) `release_policy` POST `/update/retry`, `registry.reset_attempts`; (c) `OWNER_DEVICE` routes; (d) `normalise_update_mode` | (b) `test_retry_gives_that_frame_its_attempts_back_and_nobody_elses`; (c) `test_a_co_manager_and_an_administrator_may_switch_the_mode`, `test_a_co_manager_may_accept`; (d) `test_update_mode_reads_unknown_values_as_ask_me`. (a): the administrator types nothing; the promote card shows the release's first note as a read-only owner note (`test_the_note_is_never_taken_from_the_request`); the owner card no longer shows a summary at all. See Owner review 3 |

## Threat register

Mitigations are correctness requirements; each is backed by a test in the files named in the requirement tables.

| Threat | Disposition | Backing |
|--------|-------------|---------|
| T-73-01 unchosen install on day one | mitigate | no pointer gives `no_target`; byte-identical legacy registry; `test_no_pointer_offers_nothing_to_any_frame_and_leaves_the_registry_bytes` |
| T-73-02 wrong image offered to a type | mitigate | integrity gate in `eligibility`; `test_an_untrustworthy_pointer_is_never_offered`, `test_a_frame_of_another_type_is_not_offered_this_types_pointer`, `test_an_image_file_of_another_size_is_refused_and_changes_nothing` |
| T-73-03 install on low battery | mitigate | `test_battery_gate_boundary_is_the_profile_recover_level`, HTTP `test_the_recommended_release_needs_the_profile_battery_level` |
| T-73-04 hostile pointer in the file | mitigate | `test_a_malformed_stored_pointer_loads_as_no_pointer`, `test_summaries_are_cut_to_three_hundred_characters` |
| T-73-05 MAC or token in new log lines | mitigate | no new log line in 73-01; the one later line (breaker) is T-73-18 |
| T-73-06 unknown `update_mode` | mitigate | `test_update_mode_reads_unknown_values_as_ask_me`, HTTP `test_an_unrecognised_update_mode_is_never_offered_automatically` |
| T-73-07 malformed accepted version (and postponement) | mitigate; the postponement half is void with D-07 | `test_an_invalid_value_raises_and_leaves_the_bytes_alone`, `test_accepted_version_keeps_only_a_well_formed_release_tag` |
| T-73-08 concurrent saves losing a choice | mitigate | `test_concurrent_saves_of_different_fields_keep_both` |
| T-73-09 critical forcing an install in quiet hours or on low battery | mitigate | invariants I4, I5, I8 |
| T-73-10 a paused release reaching an acknowledging frame | mitigate | invariant I6, HTTP pause-after-offer |
| T-73-11 one frame's data changing another's decision | mitigate | invariant I9, `test_several_frames_table` |
| T-73-12 oversized or hostile policy object | mitigate | `test_registry_policy.py` bounds (64 versions, 512 rows, malformed rows dropped) |
| T-73-13 a pause lost on rollback re-enabling a bad release | mitigate | `test_policy_compat.py::test_a_rewrite_offers_no_frame_anything_automatic`; the one exception (a pause on the scheduled release) is pinned by `test_a_pause_on_the_scheduled_release_is_lost_by_the_rewrite` and written into `73-ROLLOUT.md` section 3 |
| T-73-14 a corrupt registry silently reset by a setter | mitigate | `test_a_setter_refuses_a_corrupt_registry_and_moves_it_aside` |
| T-73-15 a brake with no trace | transfer to the companion handlers | setters store `by` and `at`; Activity rows by `test_promote_stores_the_pointer_with_the_release_note_and_an_activity_row` and the cancel, pause, resume, critical, retry rows |
| T-73-16 one frame pausing a release for everyone | mitigate | `test_one_frames_repeated_failures_never_pause_the_release`, `test_update_policy_fleet.py` |
| T-73-17 a bad release still reaching frames after early failures | mitigate | `test_two_frames_failing_early_pause_the_release_for_the_whole_type` |
| T-73-18 MAC in the breaker log line | mitigate | `test_the_wrapper_stores_the_pause_and_logs_the_version_and_type_only` |
| T-73-19 unbounded per-frame rows | mitigate | `test_a_result_for_a_version_that_is_not_a_release_records_nothing`, `test_attempts_never_exceed_the_bound_the_loader_accepts` |
| T-73-20 ask-me frame installing unasked | mitigate | HTTP `test_an_ask_me_frame_is_offered_nothing_until_its_owner_accepts` and the two neighbours |
| T-73-21 critical in quiet hours or low battery (device server) | mitigate | `test_a_critical_release_never_passes_quiet_hours_or_a_low_battery` |
| T-73-22 pause not reaching an acknowledging frame | mitigate | `test_a_pause_stops_the_offer_to_a_frame_that_acknowledged_it` |
| T-73-23 settings read slowing every poll | accept | one small file read per poll, outside the locks (73-06) |
| T-73-24 MAC reaching an owner page | mitigate | `companion/test_firmware_frames.py` leak tests; `frame_mac` is the only reader |
| T-73-25 another frame's data on a frame's view | mitigate | `test_another_frames_install_and_failures_never_change_a_frames_state`, `test_versions_per_frame.py` |
| T-73-26 page disagreeing with the device server | mitigate | `test_the_state_agrees_with_the_offer_rule_over_a_table_of_frames` |
| T-73-27 non-administrator promoting or resuming | mitigate | `test_a_plain_user_changes_nothing_on_any_route`, matrix rows `matrix_rows_release_policy.py`, CSRF test |
| T-73-28 unchosen install through an accidental promotion | mitigate | `test_promote_without_confirmation_asks_first_and_stores_nothing`, `test_the_confirmation_counts_frames_by_mode` |
| T-73-29 script or oversized text in version or note | mitigate | `test_a_malformed_version_is_refused_before_anything_renders`, `test_a_long_release_note_is_cut_and_stripped_of_control_characters`, `test_the_note_is_never_taken_from_the_request` |
| T-73-30 a brake with no record | mitigate | one Activity row per action; `test_console_audit_page.py` labels in both languages |
| T-73-31 MAC on a confirmation page | mitigate | `test_release_policy_card.py` (no address or token in any rendered page) |
| T-73-32 non-administrator resetting attempts | mitigate | `/update/retry` admin-only matrix row and plain-user test |
| T-73-33 retry aimed at a forged frame or another type | mitigate | `test_a_frame_that_is_not_a_frame_of_that_type_is_named_and_nothing_changes` |
| T-73-34 MAC in the per-frame view or Retry form | mitigate | `test_no_address_reaches_the_frames_pages` |
| T-73-35 a retry with no record | mitigate | `test_retry_writes_one_activity_row_with_the_version_and_the_frame` |
| T-73-36 changing the mode of a frame one cannot reach | mitigate | `test_a_stranger_cannot_change_the_mode_of_someone_elses_frame`, `test_the_address_names_the_frame_that_changes` |
| T-73-37 arbitrary mode value stored | mitigate | `test_a_mode_outside_the_two_values_is_refused_and_nothing_is_saved` |
| T-73-38 MAC, token or another frame's data on an owner page | mitigate | `test_update_settings_leakage.py` (5), EN and FR, owner and co-manager |
| T-73-39 administrator facts on owner pages | mitigate | `test_no_administrator_word_of_the_release_policy_reaches_the_frame_settings_page` |
| T-73-40 accepting a release that is not the recommended one | mitigate | `test_a_version_that_is_not_the_offered_release_stores_nothing`, `test_a_stale_version_after_the_pointer_moved_stores_nothing` |
| T-73-41 postponement beyond 30 days | void: the surface was removed (D-07) | no postponement key, route or field exists, see D-07 tests |
| T-73-42 script in the administrator summary | mitigate, narrowed: the owner card shows no summary; the admin cards escape the note | `test_release_policy_card.py`, `test_release_notes_are_shown_as_text_never_as_markup` |
| T-73-43 MAC or other data in the owner card | mitigate | leakage tests over every card state including the cancel state |
| T-73-44 host names or MACs in the runbook | mitigate | `deploy/tests/test_docs.py` (34 passed); placeholders in `73-ROLLOUT.md` |
| T-73-45 trusting a lost pause after a rollback | mitigate | runbook steps in `deploy/README.md` and `73-ROLLOUT.md` sections 3 and 7; `test_policy_compat.py` |
| T-73-46 phase marked complete without proof, or deploy without record | mitigate | this report; tracking updated only after a passed status; no-deploy evidence below |
| T-73-SC package installs | accept | no plan of the phase records an installed package (`tech-stack.added` empty in the summaries that list it); none in this plan |

## Tests changed on purpose

Existing assertions were extended, never weakened, skipped or deleted. Every case:

- 73-01: `server/firmware/test_firmware_registry.py::test_load_registry_missing_dir_returns_defaults` lists the new `policy` key.
- 73-02: loader key-count literals in `server/test_retired_notifications.py` (13 to 15, its message), `server/test_config_history.py` (nine literals) and `companion/test_config_page_02.py` (one literal) gained `update_mode` and `update_accepted_version`.
- 73-05: two tests in `server/firmware/test_firmware_registry.py` changed setup only (their prior failures now sit on the frame's own row, through the new helper `_prior_failures`): `test_reconcile_third_failure_marks_failed_and_reports_the_outcome` and the second case of `test_reconcile_does_not_wait_for_a_frame_the_offer_rule_refuses`. Assertions unchanged.
- 73-08 to 73-11: route and baseline inventories that must name every new route (`test_csrf.py`, `test_route_table.py`, `test_device_routes.py`, `test_companion_app_04.py` motion-block count, `render_baseline.json`, the access matrix) and the Releases chip count in `test_console_audit_page.py` (5 to 6); fixtures keyed by a made-up id now also carry the frame's registered address (`seed_two_releases`, `test_browser_version_rows.py`), a fixture bug the per-frame reads exposed. The accepted-state tests of 73-11 now assert the single Cancel form instead of "no form".
- Pinned and unchanged: `stub-server/test_ota_offer.py`, `stub-server/test_measured_fields_freeze.py`, `measured_fields_freeze.json`, `server/test_firmware_reconcile.py`, `companion/testdata/update_page_one_type_golden.json`, `firmware/` (no diff against the phase base).

## Must-not-break checks

| Check | Result |
|-------|--------|
| v1.2 per-type integrity checks (no mismatched manifest served, no older build offered) | `test_ota_offer.py`, `test_ota_fleet_regression.py`, `test_hw_claim.py` pass; the schedule source still may downgrade only on an explicit administrator schedule |
| `fp_ota_decide()` trial rules and firmware | `firmware/` has no diff; a trial result holds the frame (`trial_pending`, `test_offer_policy.py` table) |
| Measured-fields freeze, golden hashes | `test_measured_fields_freeze.py` (20) passes; `measured_fields_freeze.json` has no diff. `stub-server/test_phase47_freeze.py`, named in the roadmap, does not exist; the equivalent is `test_measured_fields_freeze.py` (see Owner review 4) |
| Route by role by owner matrix | `test_access_matrix.py`, `test_route_table.py` pass with every new route default-denied except the stated roles |
| Live frame's release path | HTTP tests with a live-like frame; the explicit schedule still reaches it in quiet hours |
| Public repository hygiene | `deploy/tests/test_docs.py` passes; this report and `73-ROLLOUT.md` carry no host name, hardware address, token or secret (checked by pattern before commit) |

## No-deploy evidence

- Command: `gh run list --workflow deploy.yml --limit 100 --json headBranch,createdAt,event,headSha`. Result: 26 runs, the newest on 2026-12-03 at 08:02 UTC for commit `6a66e20a` (the Phase 72 deploy), all started by hand (`workflow_dispatch`). One run is on a branch other than `main` (a guard proof of 2026-11-25); **none is on a Phase 73 branch** (a name match on `phase-73` or `73-` returns 0).
- The newest deployed commit `6a66e20a` is an ancestor of `6de23a26`, the commit before the first Phase 73 merge (PR 780, merged 2026-12-04). So no deployed build contains any Phase 73 code, and no run was started after the first Phase 73 merge.
- This plan, like every plan of the phase, started no workflow and touched no host. Production keeps running what it ran on 2026-12-03. The next deploy waits for the baseline-measurement gate or the owner's explicit release (`73-ROLLOUT.md` section 1).

## Owner review

1. **Server battery gate applies to the recommended path only.** D-11 says "refuse unless this request's reported battery is at least 3700 mV". Implemented for the recommended source (and so for critical and ask-me offers). The administrator's explicit schedule keeps today's rules (the battery-low latch and the device's own 3500 mV refusal) so the pinned schedule test in `test_ota_offer.py` stays unchanged. It is one constant to extend it: `_POLICY_GATED_SOURCES` in `server/firmware/offer_policy.py`. **Resolved by the owner, 2026-12-06:** the owner asked for the administrator's schedule to be gated by battery too. That change (`_POLICY_GATED_SOURCES` and the pinned schedule test) is a Phase 73 follow-up done in a separate pull request; this report verifies the tree at `bc889e2a`, where the gate covers the recommended path only, and does not claim the follow-up.
2. **Owner page placement.** The plan named a new device-scoped `/software` page with a Home pill. Owners have no Device page, so the owner decided otherwise during execution: a per-frame Frame settings page at `/devices/<id>/frame-settings` (gear on each frame's row in Account, My frames), grouping name, access (inline, no dialog), updates, "what your frame reports" and Remove or Leave this frame. The page `/update-settings` redirects to it. Home carries no update pill or note. Consequence for UPD-07: the installed version and last result are on Frame settings (and in the administrator's per-frame Versions view), one step from Home. **Resolved by the owner, 2026-12-06:** the owner confirmed this placement; the roadmap and requirements now name the Frame settings page.
3. **Release notes are English; the owner summary of D-14 is gone.** D-14 had the administrator type an English and a French owner summary because the manifest notes are English commit subjects. Owner feedback of 73-10 removed the summary from the owner card; the card now shows the notes behind a closed "What's new" or "Nouveautés" bar, and the notes keep their own English text inside a French page. UPD-02 says "release notes in English and French": only the interface around the notes is bilingual. **Resolved by the owner, 2026-12-06:** the owner accepted English-only notes. UPD-02's "English and French" now applies to the interface around the notes only, and the requirement says so (`registry.set_recommended` and the normaliser still carry `summary.en` and `summary.fr`, so a bilingual summary stays possible without a storage change).
4. **Stale wording in the tracking files.** (a) The roadmap section and UPD-02 said "postpone it for a bounded time" and listed plan titles with a Software page, postponement and Later; the shipped behaviour is D-07. **Resolved 2026-12-06 on the owner's decision:** the Phase 73 sections of `ROADMAP.md` (criterion 1, the open decisions line and the plan titles of 73-02, 73-03, 73-06, 73-08, 73-10, 73-11) and UPD-02 in `REQUIREMENTS.md` were reworded to the shipped behaviour: the per-frame Frame settings page, an automatic/ask switch, Install and cancel of an accepted update, a critical update installing at the next wake without approval (outside quiet hours, enough battery), notes in English behind "What's new". No override remains. (b) The roadmap names `stub-server/test_phase47_freeze.py`, which does not exist; the Phase 73 section is corrected to `stub-server/test_measured_fields_freeze.py`. The same stale name remains in the Phase 71, 72, 75 and 76 sections, which belong to their own sessions.

## Known limits and follow-ups (not goal gaps)

- Phase 73 follow-up in a separate pull request: the server battery gate (3700 mV, unknown refused) is extended to the administrator's schedule, as the owner asked on 2026-12-06 (Owner review 1). Until it merges, the schedule keeps the battery-low latch and the device's own 3500 mV refusal, as verified here.
- Rolling the server back to the previous release loses the pointer, pauses and breaker evidence; a pause that coincides with the scheduled release is lost and the schedule is offered again; an owner's "ask first" choice is dropped on that frame's next settings save by the previous release. Documented in `73-ROLLOUT.md` section 3 and `deploy/README.md`, pinned by tests.
- A schedule in progress at deploy time restarts its attempts per frame (3 fresh attempts each). Check the Releases page before the deploy (`73-ROLLOUT.md` caveat 1).
- Process note from 73-08: `git stash` was run once while comparing against the base; the tree and the stash list were left intact and no commit was affected.
- 73-09 recorded that its Task 2 tests were committed before the implementation but not run red first; every behaviour was then verified green.
- Browser tests need the Chromium build Playwright expects. On this host they skip by default; they were run here with a scratch directory linking the installed build (50 passed). CI fails on a missing browser instead of skipping.

## Human verification

Not blocking the status; the rollout checklist is `73-ROLLOUT.md` section 9.

1. Owner review items 1 to 3 are resolved by the owner (2026-12-06); item 4(a) is resolved by the tracking correction of the same date; item 4(b) stays with the sessions of the other phases. The battery-gate follow-up of item 1 is a separate pull request.
2. Owner looks at Frame settings, the Versions page and Frames in error on a real phone, English and French.
3. At the first deploy (after the baseline-measurement gate or the owner's release): confirm the day-one state on the production host (each type reads "No promoted release", frames receive no offer), then promote per type as `73-ROLLOUT.md` section 5 orders.

---

_Verified: 2026-12-06_
_Verifier: Claude (gsd-executor, plan 73-13), tests run on `origin/main` at `bc889e2a`_
