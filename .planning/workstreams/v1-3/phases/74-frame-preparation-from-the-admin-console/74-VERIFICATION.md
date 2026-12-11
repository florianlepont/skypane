---
phase: 74-frame-preparation-from-the-admin-console
verified: 2026-12-11T16:30:00Z
status: passed
score: 5/5 success criteria and 8/8 requirements verified
requirements: [TOOL-01, TOOL-02, TOOL-03, TOOL-04, TOOL-05, TOOL-06, TOOL-07, TOOL-08]
behavior_unverified: 0
covered_files:
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-01-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-01-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-02-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-02-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-03-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-03-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-04-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-04-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-05-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-05-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-06-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-06-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-07-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-07-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-08-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-08-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-09-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-09-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-10-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-10-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-11-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-11-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-12-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-12-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-13-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-13-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-14-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-14-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-15-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-15-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-16-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-16-SUMMARY.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-17-PLAN.md
  - .planning/workstreams/v1-3/phases/74-frame-preparation-from-the-admin-console/74-17-SUMMARY.md
  - companion/console/prepare.py
  - companion/console/prepare_label.py
  - companion/console/reset.py
  - companion/static/frame-prep/api-base.js
  - companion/static/frame-prep/app.js
  - companion/static/frame-prep/flasher.js
  - companion/static/frame-prep/md5.js
  - companion/static/frame-prep/nvs-image.js
  - companion/static/frame-prep/plan.js
  - companion/static/frame-prep/signing-key.js
  - firmware/provision.sh
  - firmware/tests/check_nvs_golden.sh
  - firmware/tests/check_prepare_validation_parity.sh
  - firmware/tests/check_shared_boot_files.sh
  - hardware/BRINGUP-LOG.md
  - server/firmware/frame_set.py
  - server/fleet_db.py
  - server/fleet_ops.py
  - server/hardware.py
  - server/label_qr.py
  - server/vendor/qrcodegen.py
covered_digest: "v4:sha256:913eb8bd48d71d0d49d7242afed6a7de47a46300768acb97f1329678b6051f48"
re_verification:
  previous_status: passed
  previous_score: "5/5 criteria (record of 2026-12-07, updated 2026-12-11)"
  gaps_closed: []
  gaps_remaining: []
  regressions: []
---

# Phase 74 verification: frame preparation from the admin console

**Phase goal:** An administrator turns a blank frame into a registered, labelled frame from the admin console in one guided flow, without a secret ever leaking and without any risk to the live frame.

**Verified:** 2026-12-11, regenerated at branch `close-phase-74` (`main` at `1691ae9e`, plus one documentation commit). The first goal-backward record was written on 2026-12-07 at `main` commit `b5531a84`; this one re-reads the code as it is now, after Phases 79 and 80 and the later fixes to the Prepare and Reset pages (#863 to #944). Every test name cited below was grepped against the test sources on this tree, and the frame-preparation suites were run (see "Gates").

**Status: `passed`.** Five of five roadmap success criteria and eight of eight requirements (TOOL-01 to TOOL-08) are supported by the code, its tests, CI and the owner-attended hardware sessions. The limits that remain are listed under "Open points"; the owner accepted them and none of them blocks the phase.

Nothing was deployed by this plan or by any plan of the phase.

## What changed since the record of 2026-12-07

The old record carried tests and claims that the code no longer matches. They are corrected here:

1. **Phase 80 removed the live-frame exception.** The former live frame is now an ordinary registered frame (`devices/<id>/`), and `server/fleet_ops.py` no longer has a `live` verdict, a `PREPARE_LIVE` constant, a `live_frame` refusal reason or a state-root record of the live address (#920, #922). The refusal of "the live frame" is therefore now the refusal of a **registered** MAC. See "Guards moved into the flow" and "Open points" 1 for what that means for Reset.
2. **Seven test names no longer exist**, because they tested the removed live verdict. They are replaced in the tables below by the tests of the registered refusal.
3. **Four more names were renamed** by later work: `test_bad_readback_registers_nothing` is now `test_bad_digest_registers_nothing` (each written region is checked with the chip's own MD5, #870); `test_give_up_after_about_ten_minutes_keeps_the_line_and_the_hint` is now `test_give_up_after_about_ten_minutes_keeps_the_line`; `test_not_yet_hint_explains_the_missing_network` is now `test_first_contact_line_says_not_yet_and_the_done_panel_has_no_network_sentence`; `test_label_and_list_the_new_frame_has_its_label_link_and_its_state` is now `test_label_the_new_frame_has_its_label_link_and_no_list_follows` (the recently prepared list was removed, #865).
4. **The Prepare page was simplified** after the owner's review: step 3 has no notice, no ready line and one retry button (#867), a board whose flash is at least the image's size is accepted (#866), the flash result is checked with the chip's MD5 and the library's error text is kept (#870), the Reset confirmation is a calm card (#938), and any frame can have a label (#878).

## Success criteria

| # | Criterion (roadmap wording, shortened) | Result | Evidence |
|---|---|---|---|
| 1 | An administrator picks a hardware type and release, and one guided flow flashes a frame over USB, provisions and registers it; the console shows whether the frame reached the server | Met | Flash, provision and register against a simulated ESP32-S3 driven through the real, unmodified esptool-js bundle: `test_new_frame_is_flashed_then_registered_with_the_hash_of_the_secret_on_the_chip` (`companion/browser/test_browser_frame_prep_tracer.py`), `test_steps_follow_the_flow` and `test_prepare_button_gate` (`..._flow.py`), `test_two_frames_in_a_row_each_get_their_own_secret_and_label_and_carry_nothing` (`..._batch.py`). First-contact reading: `test_real_server_walk_waiting_enrolled_seen_paired` (`companion/test_prepare_status.py`, against the real device server) and `test_panel_walk_waiting_enrolled_seen_with_the_reported_firmware` (`..._states.py`). On real boards: the owner flashed, provisioned and registered EE04 boards from the production console on 2026-12-09 and 2026-12-11 (`hardware/BRINGUP-LOG.md`, "Frame preparation from the console" and "Second session"). **Limit:** a prepared frame has no network, so a first contact cannot be observed in this phase and the panel reads "Not yet" with the reason (owner decisions D-18 and D-20) |
| 2 | The enrolment secret is generated and written without ever being stored in clear on the server, in the repository or in logs; only its hash is held | Met | The secret is made in the browser and only its SHA-256 is sent. `test_full_flow_two_frames_leave_the_secret_nowhere_and_the_hash_only_where_allowed` and `test_failure_flows_leave_the_secret_nowhere` (`..._no_secret.py`) scan 20 channels (`len(CHANNELS)` is 20 in `test-support/frame_prep_leak_scan.py`: traffic, page, storage, console, server output, audit rows, meta table, database file and log) for a canary secret over full, failed and retried runs against a companion in its own process; the scanner is itself proven by one negative control per channel (`test_negative_controls_*`, `test-support/test_frame_prep_leak_scan.py`); `test_no_trace_leak_the_secret_is_in_no_request_console_line_or_page_state` (`..._tracer.py`); the reset flow is scanned the same way (`test_reset_no_secret_leak_a_whole_run_finds_the_secret_nowhere`, `test_browser_frame_reset.py`); server-side `test_no_secret_in_output_nothing_canary_shaped_is_stored_or_printed` (`companion/test_prepare_routes.py`, `companion/test_reset_routes.py`). The repository holds no secret by construction (the value exists only at run time in the browser) and the exposure scan below shows no row for a Phase 74 file |
| 3 | The flow refuses the live frame, and a registered MAC unless replacement is explicit; a failed flash leaves no registered or half-registered device | Met in the form the owner validated | Refusals and replacement: see "Guards moved into the flow", rows 2, 4 and 6. The former live frame is a registered frame and is refused as such by Prepare; replacement is explicit and exists only in Reset a frame, with the address typed back. Failed flash: `test_bad_digest_registers_nothing`, `test_a_lost_cable_during_the_write_registers_nothing` (`..._tracer.py`), `test_persistent_mismatch_fails_naming_the_region_and_registers_nothing` (`..._faults.py`), `test_a_failure_inside_the_transaction_leaves_no_half_registered_frame` and `test_two_simultaneous_commits_for_one_mac_have_exactly_one_winner` (`server/test_fleet_ops_prepare.py`). Real boards (owner session of 2026-12-11): a registered board was refused with nothing written, and the live frame was refused with nothing modified. **Note:** the dedicated `live` verdict no longer exists in the code (Phase 80); see "Open points" 1 |
| 4 | An identity label (stable id, hardware type, QR to the pairing page) carrying no secret or pairing code; several frames in a row, each confirmed by its MAC address; each frame's battery pack identity recorded | Met in the form the owner validated | Label: `test_label_content_carries_no_secret_hash_mac_name_or_owner`, `test_qr_target_is_the_pairing_page_of_the_configured_origin`, `test_route_content_reading_the_label_never_issues_or_changes_a_pairing_code` (`companion/test_prepare_label.py`), `test_label_the_new_frame_has_its_label_link_and_no_list_follows` (`..._states.py`). Several frames: `test_back_to_step_two_keeps_only_the_type_and_release`, `test_address_read_per_frame_is_the_second_chips_and_never_the_first` (`..._batch.py`). "Confirming each by its MAC" is built as: the address is read from each frame's own chip and shown, one deliberate click per frame (see "Requirement wording"). Pack identity: `test_meta_snapshot_holds_the_pack_the_type_had_at_commit_time` (`server/test_fleet_ops_prepare.py`), `test_pack_identity_each_type_states_the_pack_that_is_recorded` (`companion/test_prepare_page.py`). Real printer: a 62 mm by 29 mm label was printed on 2026-12-11 and its QR scanned from paper (`hardware/BRINGUP-LOG.md`, owner-reported) |
| 5 | Tests run the real flashing and provisioning commands with their real arguments and the real browser-to-server contract, not stubs, **and** one recorded hardware session on the EE04 (never the live frame) is kept in `hardware/BRINGUP-LOG.md` | Met | First half: the browser-built secret image equals the real ESP-IDF NVS generator's output on nine cases and the address rule equals the real `firmware/provision.sh --dry-run` on seventeen (`test_golden_equality_with_the_real_generators_vectors`, `test_validator_parity_with_the_real_provision_script` in `test_browser_frame_prep_golden.py`). **Both Docker-backed checks were run in this verification:** `sh firmware/tests/check_nvs_golden.sh` printed "ok: 9 vectors equal the real generator's output" and `sh firmware/tests/check_prepare_validation_parity.sh` printed "ok: 17 cases judged by the real provision.sh"; they also run as the "Frame preparation tools" workflow in CI. The real esptool-js bundle and the real device server are driven by the browser tests. Second half: two owner-attended sessions on EE04 boards, 2026-12-09 and 2026-12-11, both through the production console, are recorded in `hardware/BRINGUP-LOG.md`. The second covers the refusal of a registered board, the refusal of the live frame, Reset a frame with its address check, several frames in a row, the first-contact panel and the printed label. These are owner-reported; this verification could not re-run hardware |

## Requirements

Wording is the text of `REQUIREMENTS.md`, shortened where it is long. All eight IDs appear in the frontmatter `requirements` of the plans and in `REQUIREMENTS.md`; no other ID is mapped to Phase 74 (TOOL-09 is Phase 74.1), so nothing is orphaned.

| ID | Result | Evidence |
|---|---|---|
| TOOL-01 prepare a new frame from the console in one guided flow | Met | Criterion 1. The page shows one numbered step at a time; on Fleet an administrator sees "Prepare a frame" as the primary button and no "Add a frame" (`test_entry_link_an_administrator_finds_the_flow_from_the_fleet_page`, `test_entry_link_an_administrator_no_longer_has_add_a_frame_in_the_fleet_header`, `test_entry_link_a_person_who_is_not_an_administrator_still_finds_add_a_frame` in `companion/test_prepare_page.py`; `test_steps_present_*` there). Done on real boards by the owner |
| TOOL-02 secret never stored in clear, server keeps only its hash | Met | Criterion 2 |
| TOOL-03 refuses the live frame and a registered MAC unless replacement is explicit; transactional | Met in the form the owner validated | Criterion 3, guard rows 2, 4, 6. Replacement only through Reset a frame with the address typed back (see "Requirement wording") |
| TOOL-04 the console shows whether the frame reached the server for the first time | Met with a limit | The status route and the panel (waiting, enrolled, seen, paired) are proven against the real device server and in the browser: `test_real_server_walk_waiting_enrolled_seen_paired`, `test_real_server_walk_for_a_reset_registered_frame_is_that_of_a_new_pending_frame`, `test_the_reading_never_carries_the_token_the_hash_or_the_mac` (`server/test_prepare_contact.py`), `test_first_contact_line_says_not_yet_and_the_done_panel_has_no_network_sentence`, `test_give_up_after_about_ten_minutes_keeps_the_line` (`..._states.py`). The owner saw the panel move through its states as frames reached the server (second session). Limit: a frame prepared by this phase has no network of its own, so the hand-over on hardware belongs to Phases 76 and 77 |
| TOOL-05 identity label, never a secret or a pairing code | Met | Criterion 4, including the printed label scanned from paper |
| TOOL-06 several frames in a row, confirming each by its MAC address | Met in the form the owner validated | Criterion 4 (see "Requirement wording"); several boards were prepared one after another on the bench |
| TOOL-07 battery pack identity recorded per frame | Met | The standard pack of the frame's hardware type is recorded with the preparation date at commit time (`test_meta_snapshot_holds_the_pack_the_type_had_at_commit_time`, `test_a_type_without_a_pack_records_null`, `test_a_commit_takes_no_note_and_stores_none`, `test_pack_identity_the_page_has_no_battery_note_field`). The optional pack note was removed after the plans were written (#810); the type's battery capacity stays recorded and shown. The capacity values are the owner's statement, not a measurement (`hardware/BOM.md`) |
| TOOL-08 tests exercise the real commands and the real browser-to-server contract, not stubs | Met | The real esptool-js bundle, the real NVS generator, the real `provision.sh --dry-run`, the real device server and a companion in its own process are used (criterion 5). The chip is simulated in CI, and real boards were used in the owner's sessions |

## Guards moved into the flow

The refusals of `firmware/provision.sh` and `firmware/flash-second.sh` were re-read for the first record (exit 3 for the port and MAC refusals and the typed-back address, exit 2 for usage and validation, exit 1 for tool and hardware errors, `espsecure.py verify_signature` in `flash-second.sh`). Both scripts keep their own guards, and `sh firmware/tests/check_provision_guard.sh` passes on this tree. Every test name below was grepped on this tree.

| # | Refusal or behaviour in the scripts | Exit | Replaced in the flow by | Proof found | Result |
|---|---|---|---|---|---|
| 1 | The serial port equals the declared live-frame port, refused before any esptool call | 3 | No equivalent: a browser hands over an opaque port with no stable path. Compensated by rows 2 to 5 and by the live frame not being on the cable | Compensation tests are those of rows 2 to 5. On the bench the owner tried the refusal of the live frame and of a registered board on real boards | **Accepted difference** (no port guard); the compensation was seen working on real boards |
| 2 | The chip's MAC equals the live-frame MAC, case-insensitively; nothing written | 3 | Server verdict at check and again inside the commit transaction. Since Phase 80 the live frame is a registered frame, so its MAC gets the `registered` verdict: Prepare refuses it, offers no way in and hard-resets the chip, writing nothing | `test_a_registered_pending_and_retired_frame_each_get_their_own_verdict`, `test_commit_refuses_a_known_mac_and_changes_nothing`, `test_verdict_table_names_every_case_and_when_replacement_is_allowed` (`server/test_fleet_ops_prepare.py`); `test_refused_mac_resets_chip` (`..._tracer.py`); `test_already_registered_alert_offers_no_way_in_only_the_link_to_reset`, `test_a_retired_frame_is_refused_in_plain_text_with_no_control` (`..._flow.py`); `test_status_mapping_a_known_frame_is_a_409_with_its_reason_word` (`companion/test_prepare_routes.py`); `test_reset_refused_cases_write_nothing_and_say_why` (`test_browser_frame_reset.py`). Replaced names: the seven live-verdict tests of the first record no longer exist (Phase 80) | Met. **Changed by Phase 80:** the former live frame is also resettable as an ordinary frame (Open points 1) |
| 3 | The administrator types the MAC back; a wrong or empty answer writes nothing | 3 | Reset a frame: the control stays disabled until the typed address equals the chip's; zero writes before. Prepare a frame, new frames only: no typed-back address; the address read from the chip is shown and one click on "Prepare this frame" is needed, nothing written before it | `test_typed_address_gate_the_control_stays_off_until_the_address_is_typed_back`, `test_prefill_mismatch_refused_before_any_server_check_or_write` (`test_browser_frame_reset.py`); `test_no_write_before_prepare_click_and_no_address_is_typed` (`..._tracer.py`); `test_prepare_button_gate` (`..._flow.py`); `test_address_read_per_frame_is_the_second_chips_and_never_the_first` (`..._batch.py`). On a real board a chip whose address differed from the frame being reset was refused before anything was written | Met for Reset. **Accepted difference** for a new frame (owner decision, D-22): no typed-back address; compensated by the server verdict (rows 2 and 6) and the board guard |
| 4 | Nothing is written on any refusal | 3 | Zero writes asserted on every refused path; `check` is read-only; the commit is the only server write and follows the verified flash | `test_the_verdict_never_writes`, `test_verdict_is_read_only`, `test_commit_refuses_a_known_mac_and_changes_nothing` (`server/test_fleet_ops_prepare.py`); `test_refused_mac_resets_chip`, `test_bad_digest_registers_nothing` (`..._tracer.py`); `test_reset_refused_cases_write_nothing_and_say_why`, `test_reset_failure_leaves_record_untouched_and_a_retry_uses_a_new_secret` (`test_browser_frame_reset.py`) | Met |
| 5 | Both guards work only when the owner exported the live frame's MAC or port; unsetting them is the override | n/a | Not environment-dependent: the verdict reads `fleet.db`; there is no override in the page; an unreadable database fails closed (503, no flash) | `test_fail_closed_an_unreadable_database_gives_no_verdict` (`server/test_fleet_ops_prepare.py`); `test_status_mapping_an_unreadable_database_is_a_fixed_503_without_detail` (`companion/test_prepare_routes.py`); `test_refusals_when_the_registry_cannot_be_read_say_nothing_was_written` (`..._flow.py`). The first record's `test_an_unreadable_live_record_alone_does_not_block_a_readable_database` belonged to the removed live record | Met |
| 6 | A MAC already registered: the script says the stored hash must be replaced by hand | n/a | Prepare shows an alert and writes nothing; replacement exists only in Reset a frame (pending or registered, same hardware type, never retired, address typed back); no Prepare request can replace a frame | `test_a_pending_or_registered_mac_needs_the_replace_mode`, `test_a_retired_mac_is_refused_even_with_replace`, `test_replace_pending_swaps_the_row_and_drops_the_old_pairing_directory`, `test_replace_registered_takes_the_frame_off_its_owner_and_parks_it_pending`, `test_replace_needs_a_record` (`server/test_fleet_ops_prepare.py`); `test_no_replace_on_prepare_a_replace_field_is_a_400_and_changes_nothing` (`companion/test_prepare_routes.py`); `test_prepare_cannot_reset_a_pending_or_registered_frame`, `test_reset_commit_http_over_a_pending_frame_replaces_its_row_and_keeps_its_label` (`companion/test_reset_routes.py`); `test_reset_pending_flow_replaces_the_hash_and_keeps_the_label`, `test_reset_registered_flow_takes_the_frame_off_its_owner_and_keeps_its_label` (`test_browser_frame_reset.py`) | Met |
| 7 | Validation and usage errors: network name, password, API base, static-IP set | 2 | API base: the browser validator with stable codes, judged against the real script; an error that disables the flow when the server's address setting is unset or invalid. Network name, password, static IP: no equivalent, the flow writes no network | `test_validator_parity_with_the_real_provision_script`, `test_no_network_keys_any_other_key_is_refused` (`..._golden.py`); `test_address_state_unset_or_invalid_shows_an_error_and_disables_the_flow` (`companion/test_prepare_page.py`); `test_no_network_inputs_the_page_has_only_the_two_selects` (`..._batch.py`) | API base Met. **Accepted difference**: no network or static-address validation, because no network is written (D-20) |
| 8 | Tool or hardware errors: no MAC readable, a failed write | 1 | Failed states naming the step and the region, a fresh secret on retry, in both flows | `test_failures_in_words_and_try_again_starts_from_a_fresh_secret` (`..._flow.py`); `test_persistent_mismatch_fails_naming_the_region_and_registers_nothing`, `test_link_drop_during_the_app_write_fails_in_time_and_the_retry_uses_a_new_secret` (`..._faults.py`); `test_reset_failure_leaves_record_untouched_and_a_retry_uses_a_new_secret` (`test_browser_frame_reset.py`) | Met |
| 9 | `flash-second.sh` verifies the app image signature with `espsecure.py` against the committed key | 1 | SHA-256 of every file against the manifest and the signature block's modulus compared with the pinned committed key, before the port opens. Full RSA-PSS verification is not done in the browser; the registry validated the image against the committed key at import | `test_hash_before_port_a_file_with_a_flipped_byte_stops_the_flow`, `test_signing_key_constant_equals_the_committed_public_key`, `test_signing_key_a_release_signed_with_another_key_stops_before_the_port` (`..._flasher.py`); `test_bad_boot_files_are_refused`, `test_tampered_table_is_refused_and_nothing_is_stored` (`server/firmware/test_frame_set.py`); `test_import_bench_refuses_another_signing_key_unless_explicitly_allowed` (`server/firmware/test_firmware_cli.py`) | Met with a limit: **accepted difference** (modulus match, not a full signature check, in the browser) |
| 10 | `provision.sh --reset-device-state` is optional | n/a | The main configuration partition is always erased for a new or reset frame | `test_dirty_chip_has_the_plan_written_over_stale_bytes_and_nothing_else_touched` (`..._faults.py`); `test_reset_pending_flow_replaces_the_hash_and_keeps_the_label` | Met |
| 11 | `provision.sh --dry-run <mac>`: the live-MAC refusal alone | 0 or 3 | `check`, the read-only verdict | `test_verdict_is_read_only` (`server/test_fleet_ops_prepare.py`) | Met |

Accepted differences, stated plainly:

1. **No port-based refusal** (row 1). A browser gives the page an opaque serial-port object, so a declared live-frame port cannot be compared. It is compensated by the server verdict on the chip's own address, by the hard reset of a refused chip, and by the live frame not being on the cable. The owner tried both refusals on real boards.
2. **No typed-back address for a new frame** (row 3). The owner removed it on the mockups; it is kept for Reset a frame, where the address must be typed back before any write.
3. **No network or static-address validation** (row 7), because the flow writes no network at all.

A fourth, smaller one: the browser compares the signing key's modulus but does not run the RSA-PSS verification of `espsecure.py` (row 9).

## Decisions honoured

| Decision | Implemented by | Note |
|---|---|---|
| D-01 Web Serial from the browser | 74-01 (vendored esptool-js, simulated chip), 74-08 (flasher), 74-12 | feature detection per D-14 |
| D-02 JavaScript needed, library vendored and served by the companion | 74-01, 74-11 (no-script state: `test_noscript_state_explains_the_need_and_keeps_the_steps_as_text`) | |
| D-03 feasibility and safety shown first | 74-RESEARCH, 74-01 seam under the default policy, `test_single_origin_no_violation_under_the_default_policy` (74-03) | |
| D-04 only published signed releases | 74-02, 74-04 (frame set per release, deploy download of three extra files, validation, `shared-boot-files` check), 74-08 (hash and key checks) | |
| D-05 secret made and kept in the browser | 74-03, 74-06 (browser-built NVS image equal to the real generator), 74-13 (leak scanner) | |
| D-06, D-16 register after the verified flash, no half-registered frame | 74-03, 74-05, 74-08 | |
| D-07 guards moved in, never weakened | 74-05, 74-07, 74-12, 74-17 | **Narrowed on the mockups**: no typed-back address for a new frame; replacement only in Reset a frame (D-22, D-23). Already-registered refusal unchanged and server-side. **Changed by Phase 80**: the live frame has no dedicated guard any more, it is covered as a registered frame |
| D-08 several frames in a row | 74-13 | **Narrowed**: each frame's address read from its own chip with one click, not retyped (D-22, D-24) |
| D-09 optional Wi-Fi field | superseded by D-20; 74-06 (validators shrunk to the API base), 74-11, 74-13 (`no_network_inputs`) | **Superseded** |
| D-10 first network from Phase 76 setup mode | 74-12 (the "Not yet" hint) | |
| D-11, D-25 label page, 62 mm by 29 mm, no secret or pairing code | 74-09 (vendored QR encoder), 74-10 | |
| D-12 pack identity recorded from the type | 74-05, 74-11 | **Narrowed** after the plans: the optional note was removed (#810) |
| D-13 first-contact state shown | 74-07 (status route), 74-12 (panel) | **Narrowed** by D-20: reads "Not yet" with a hint; the instruction to power the frame is dropped |
| D-14 feature detection of Web Serial | 74-12, `test_unsupported_browser_is_told_plainly_and_nothing_is_attempted` | |
| D-15 random UUID label id in `meta`, no schema step | 74-05, `test_the_label_id_is_random_not_derived_from_the_mac`, `test_no_schema_step_and_only_four_tables_change` | |
| D-17 defaults (erase main nvs, key modulus check, board guard, explicit device base URL, shared boot files) | 74-04, 74-08, 74-11 | **Narrowed**: board guard is chip family and a flash at least the image's size (#866); the device address setting is neither shown nor confirmed per run |
| D-18 a frame without Wi-Fi cannot reach the server before Phase 76 | 74-07, 74-12 | **Narrowed** by D-20: first contact cannot be observed on hardware in this phase |
| D-19 no deploy by this work | confirmed: no deploy workflow was dispatched by any plan; see "What changes on the VPS if deployed" | |
| D-20 no Wi-Fi step at all | 74-06, 74-11, 74-13 | |
| D-21 three steps, device address from configuration | 74-11, 74-12; after the owner's review the page was reworked to one step at a time (#803) | changed in execution |
| D-22 new frame not retyped, one button | 74-03, 74-12 | |
| D-23 Reset a frame is its own flow | 74-17 (routes, page, `frame.reset` audit, link from the Prepare alert, Fleet link) | Reset also detaches the owner (below) |
| D-24 one frame at a time on one cable | 74-13 | |

## The summaries written on 2026-12-11 (74-03, 74-04, 74-09)

Plans 74-03, 74-04 and 74-09 were merged (#764, #762, #766) with no summary; the orchestrator wrote one for each when the phase was closed, from the merged pull requests. Each claim was checked against the code and the tests on this tree.

| Summary | Claim | Result |
|---|---|---|
| 74-03 | The Prepare page, release files, verdict and commit routes exist and a new frame is flashed then registered only after the verified write | Supported: `test_new_frame_is_flashed_then_registered_with_the_hash_of_the_secret_on_the_chip` passes; routes in `companion/console/prepare.py` (`CHECK_PATH`, `COMMIT_PATH`, files and manifest routes, `test_console_prepare.py`) |
| 74-03 | Three failure paths register nothing, evidenced by `test_bad_readback_registers_nothing`, `test_a_lost_cable_during_the_write_registers_nothing` and a refused chip | **Partly stale**: the lost-cable test and the refused-chip test (`test_refused_mac_resets_chip`) exist and pass, but `test_bad_readback_registers_nothing` was renamed `test_bad_digest_registers_nothing` by #870, so the name cited in `74-03-SUMMARY.md` does not exist on this tree. The behaviour it names is proven by the renamed test |
| 74-04 | A release's bootloader, partition table and OTA data are imported as a frame set per hardware type and tag and validated before anything is stored | Supported: `server/firmware/frame_set.py`; `test_bad_boot_files_are_refused` and `test_tampered_table_is_refused_and_nothing_is_stored` pass; `test_import_bench_refuses_another_signing_key_unless_explicitly_allowed` exists and passes |
| 74-04 | A CI job checks both boards share the boot files | Supported: job `shared-boot-files` in `.github/workflows/firmware.yml` runs `firmware/tests/check_shared_boot_files.sh`. This job needs built boot files and was not run here; it passed on #762, #766 and #768 |
| 74-09 | The QR encoder is vendored with recorded hashes, a credit in English and French and a `COMPLIANCE.md` section | Supported: `server/vendor/VENDOR.md` records both SHA-256 values and `server/test_label_qr.py::test_pinned_bytes` pins them; `companion/credits.json` carries the `qrcodegen` entry with `en` and `fr` descriptions; `COMPLIANCE.md` has a `qrcodegen` section |
| 74-09 | `qr_svg` draws the module matrix as one inline SVG with a quiet zone | Supported: `server/label_qr.py::qr_svg` builds one `<svg>` with a white rect and one `<path>`, with a quiet zone of `border` modules; `test_the_border_is_a_parameter` and `test_svg_is_inert` pass |
| 74-09 | The owner scanned a printed label on 2026-12-11 | Supported by `hardware/BRINGUP-LOG.md` ("Label"); owner-reported, not re-run |

The one stale name in `74-03-SUMMARY.md` is a documentation defect, not a missing behaviour. It was left unedited in this regeneration.

## Reset a frame: what the merged code does with the owner's account

Resolved by an owner decision during plan 74-17. `server/fleet_ops.py` (`_detach_registered`) and `companion/console/reset.py`: resetting a **registered** frame removes its device row and its co-managers in one transaction (`fleet_db.remove_device(..., via="reset")`), revokes its token, and registers a new **pending** row with the same label id and the new secret hash, so the frame must be paired again from a phone by whoever receives it. The audit row `frame.reset` records `detached`, the previous device id, the previous owner's user id, the co-manager count and the new pending id, and no email, name, hash or token. A reset of a pending frame detaches nothing. Evidence: `test_replace_registered_takes_the_frame_off_its_owner_and_parks_it_pending`, `test_a_reset_removes_the_co_managers_with_the_owner_and_says_so`, `test_the_reset_audit_row_records_the_detachment_and_nothing_secret`, `test_a_second_identical_reset_of_a_registered_frame_is_a_replay_and_writes_nothing` (`server/test_fleet_ops_prepare.py`); `test_reset_registered_flow_takes_the_frame_off_its_owner_and_keeps_its_label` (`test_browser_frame_reset.py`); `74-17-SUMMARY.md`. The owner ran a Reset on a real registered EE04 on 2026-12-11 and saw the frame leave its owner's account as designed. This point is closed.

## Requirement wording

`REQUIREMENTS.md` still reads:

- **TOOL-03**: "The flow refuses the live frame and a MAC that is already registered unless replacement is explicit, and is transactional: a failed flash leaves no half-registered device."
- **TOOL-06**: "An administrator can prepare several frames in a row, confirming each by its MAC address."

What was built, in the form the owner validated on the mockups: replacement happens only through Reset a frame, with the chip's address typed back before anything is written (Prepare a frame only shows an alert with a link, and no Prepare request can replace a frame); each frame's address is read from its own chip and shown, with one deliberate click per frame, and nothing is carried from one frame to the next. Since Phase 80 there is no separate "live frame": the former live frame is refused by Prepare as a registered frame. Both requirements are met in that form. Whether to reword them is the owner's call; this record does not reword them.

## Gates

Run in this regeneration on branch `close-phase-74` (macOS, the worktree's own `server/.venv`, Docker daemon running).

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed |
| `mypy` | Success: no issues found in 94 source files |
| `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware` | 5106 functions scanned, none over 80 |
| `scripts/check_comment_history.py check` | exit 0 |
| `scripts/check_spdx_headers.py check` | exit 0 |
| Frame-preparation server and route suites: `server/test_fleet_ops_prepare.py`, `server/test_label_qr.py`, `server/firmware/test_frame_set.py`, `server/firmware/test_firmware_cli.py`, `companion/test_prepare_routes.py`, `test_reset_routes.py`, `test_prepare_label.py`, `test_prepare_page.py`, `test_console_prepare.py`, `test_prepare_status.py`, `test-support/test_frame_prep_leak_scan.py`, plus the two freeze tests `stub-server/test_measured_fields_freeze.py` and `test_pairing_freeze.py` | **696 passed** |
| `server/test_prepare_contact.py` and every `companion/browser/test_browser_frame_prep_*.py` and `test_browser_frame_reset.py` (Chromium, simulated chip) | **229 passed** |
| `sh firmware/tests/check_nvs_golden.sh` (Docker) | ok: 9 vectors equal the real generator's output |
| `sh firmware/tests/check_prepare_validation_parity.sh` (Docker) | ok: 17 cases judged by the real provision.sh |
| `sh firmware/tests/check_provision_guard.sh` | all PASS, including the live-MAC dry-run refusal and the typed-MAC requirement |
| `scripts/exposure_scan.py tree --format tsv`, rows other than `email-non-noreply` | 38 rows; none in a Phase 74 file or in `hardware/BRINGUP-LOG.md`. The earlier record counted 39; no row was added by this phase |
| Full `./scripts/run-all-tests.sh` | **Not re-run** in this regeneration. The first record's run on macOS (205 failures, none in a frame-preparation file) is not authoritative; CI on `main` is |

CI, read through `gh`:

- `main` at `1691ae9e` (#942): workflow "CI" run 48800277018 succeeded. The two runs before it (#944, #939) also succeeded.
- At the first record, "Frame preparation tools" (jobs "NVS vectors equal the real generator's output" and "Address rule equals the real provision.sh") and `shared-boot-files` were green, and every Phase 74 pull request (#756, #757, #762, #764, #766, #767, #768, #775, #776, #777, #778, #789, #792, #799, #803, #810, #820) passed its checks. The later Phase 74 fixes (#863 to #902, #938) merged to `main` with green CI.

## Not changed

No Phase 74 commit touched `firmware/main/`, `stub-server/`, `server/poll_cycle.py`, a firmware image, a render golden hash, `history.db` or display-path code (checked per commit on 2026-12-07 over the 20 commits of the phase; the only `firmware/` paths were three new CI shell scripts). The later fixes of the phase (#863 to #902, #938) changed the companion Prepare, Reset and label pages and `server/fleet_ops.py` only, and `firmware/provision.sh` gained a hint that names the hardware type in the registration command it prints (#940). The two freeze tests pass on this tree. Phase 74's server-side edits are `server/fleet_ops.py`, `server/fleet_db.py` (the `via` parameter of `remove_device` and the prepare record helpers), `server/hardware.py` (an additive per-type `PackProfile`; no display or discharge value), `server/firmware/frame_set.py` and `cli.py` (the frame set), `server/label_qr.py` and the vendored `server/vendor/qrcodegen.py`.

## What changes on the VPS if deployed

Nothing has been deployed by this phase. If the owner deploys, these are the changes to what runs:

- New administrator-only routes of the companion: `/fleet/prepare` with `manifest`, `check`, `commit`, `status/<label id>` and `label/<label id>`, and `/fleet/reset` with `check` and `commit`; the page script and styles under `companion/static/frame-prep/`, and the vendored flasher library and QR encoder.
- Three extra files per release (`bootloader-<tag>.bin`, `partition-table-<tag>.bin`, `ota_data_initial-<tag>.bin`) are downloaded by the deploy and imported by the import step as a frame set per hardware type and tag.
- A setting `SKYPANE_DEVICE_BASE_URL` (documented in `deploy/skypane.env.example`): while it is unset or invalid the Prepare and Reset pages show an error and keep the flow off.
- Two audit actions, `frame.prepare` and `frame.reset`, and `meta` rows in `fleet.db` (label id and pack record). No new table and no schema step; the previous release still opens the file.
- No poll response changes, no firmware on the live frame, no change to the device server (`stub-server/`).

The owner ran the flow from the production console on 2026-12-09 and 2026-12-11, so these changes are already deployed as of the sessions in `hardware/BRINGUP-LOG.md`; the list above is what the phase adds, not a pending deploy.

## Open points

Accepted limits and later work. None of them blocks the phase.

1. **Reset can now apply to the former live frame.** Before Phase 80 a Reset refused the live frame ("never replaceable"). Phase 80 deleted the live-frame exception on purpose (its criterion 5), so the former live frame is an ordinary registered frame: Prepare refuses it, and Reset accepts it like any registered frame of the same hardware type, guarded only by the address typed back and the chip on the cable (`test_reset_of_the_administrators_own_frame_is_an_ordinary_reset`). The roadmap line "live-frame guards, never weakened" of Phase 74 predates that decision. This follows from a Phase 80 owner decision, not from a Phase 74 defect, and is recorded so the owner knows the guard is now the typed-back address alone. The owner's session of 2026-12-11 saw the live frame refused on the production console; whether that console already ran the Phase 80 code is not recorded.
2. **First contact of a prepared or reset frame.** No network is written, so a frame stops at its configuration step until it is set up from a phone (Phase 76) and the hand-over is proven end to end in Phase 77. In this phase the reading of the states is proven against the real device server, and the panel was seen to move on real boards.
3. **A hardware type chosen that does not match the board.** Both boards are ESP32-S3 and cannot be told apart at flash time; the page names the type beside the address. Detecting the mismatch at first contact would need the device's type claim to be stored, which belongs to the display path another phase owns. A frame registered by hand with the wrong type was sent an image of the wrong size on the bench; `firmware/provision.sh` now prints a registration command that names the type (#940).
4. **A valid but unintended device address.** The page never shows it (owner decision), so a wrongly configured `SKYPANE_DEVICE_BASE_URL` that is syntactically valid would be written to frames.
5. **Reset leaves the old data directory on disk** after detaching a registered frame. Cleaning it is not done by Reset.
6. **Browsers other than the one tested.** Browser tests ran in Chromium against a simulated chip; the owner's bench sessions used Chrome. No Edge or other browser was tried.
7. **The 13.3-inch board over Web Serial** was never on the bench; both sessions used EE04 boards.
8. **Credit and licence reading of Apache-2.0 code inside the service.** `COMPLIANCE.md` records the check of 2026-12-02 and the credits page names the library; an owner confirmation of that reading is not recorded in the Phase 74 artifacts.
9. **Plan 74-11's mockup comparison** was not done by the executor (the mockup could not be opened); the owner's later review led to the one-step page of #803, but no side-by-side record exists.
10. **Missing or late summaries.** Plans 74-03, 74-04 and 74-09 got their summaries on 2026-12-11 (checked above; one stale test name remains in 74-03). `74-14-SUMMARY.md` is `status: partial` (launcher done, "Task 2 and Task 3 pending"). It is stale: the owner's two sessions ran through the production console, not the bench launcher, and are recorded in `hardware/BRINGUP-LOG.md`; the summary was left unedited. Several fixes after plan 74-17 (#863 to #902, commit names carry "74-21") have no plan file.
11. **A rare browser-test stall** is recorded in the 74-13 and 74-17 summaries (under load the page's script had not set its state 60 seconds after load in a few runs). All 229 browser tests of this phase passed in this regeneration.
12. **Local unit-suite result on macOS** is not authoritative; CI on `main` is.
13. **Stale wording in code**: the docstring of `prepare_verdict` in `server/fleet_ops.py` still lists a `live` verdict that no longer exists. It is a comment only, outside this record's scope to edit.

## Tracking files

Phase 74's roadmap entry, `REQUIREMENTS.md` and `STATE.md` are updated by the orchestrator through the GSD tools after this record; this verification does not edit them. At this commit the roadmap still shows 74-03, 74-04 and 74-09 unchecked and "16 plans", `REQUIREMENTS.md` shows TOOL-01 to TOOL-08 pending.
