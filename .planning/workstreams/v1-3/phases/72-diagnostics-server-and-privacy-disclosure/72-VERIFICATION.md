---
phase: 72-diagnostics-server-and-privacy-disclosure
verified: 2026-12-02T12:00:00Z
status: human_needed
score: 4/4 must-haves verified
covered_files:
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-01-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-01-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-02-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-02-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-03-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-03-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-04-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-04-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-05-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-05-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-06-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-06-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-07-PLAN.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-07-SUMMARY.md
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-08-PLAN.md
  - COMPLIANCE.md
  - companion/diag_plain.py
  - companion/diag_view.py
  - companion/frame_data.py
  - companion/pages/diag_card.py
  - companion/pages/frame_data_page.py
  - companion/pages/home_diag_note.py
  - deploy/Caddyfile
  - server/diag_report.py
  - server/history_db.py
  - server/history_diag.py
  - server/history_maintenance.py
  - stub-server/byos_server.py
covered_digest: "v4:sha256:d8bc3566c591f4599a910d479d7d7b4b064753b47f6d1721d4159a83ae9ffc1a"
behavior_unverified: 1
overrides_applied: 0
behavior_unverified_items:
  - truth: "The Caddy device access log no longer records X-Diag and X-Wake-Stats (owner decision D-05)"
    test: "On the server after the post-gate deploy, run `caddy validate` on the rendered site file, then count lines mentioning `X-Wake-Stats` or `X-Diag` in the newest log file written after the deploy"
    expected: "Validation passes and the count is 0; the connecting address and the other headers are still logged"
    why_human: "Only the rendered Caddyfile text is asserted by tests; no `caddy` binary is available here, so the filter has never been run by Caddy"
human_verification:
  - test: "Owner reads /frame-data in English and in French on a real phone (Account, About, 'What your frame reports')"
    expected: "Every item shows purpose and retention, nothing is clipped, the footer sentence is present, and the wording is what the owner is willing to publish"
    why_human: "Visual quality and the owner's willingness to publish the wording cannot be checked by grep; the browser tests run a headless desktop engine"
  - test: "Owner reviews the COMPLIANCE.md section 'Frame telemetry and privacy' (a draft written by Claude, not legal advice) and the ten reviewer questions, and decides the open points"
    expected: "The CNIL/GDPR reading is done or delegated; decisions recorded for device-server log retention, hosting location, pulled-copy retention, history archives, hourly summary end date, duplicate X-Diag headers"
    why_human: "Legal reading is the owner's (D-04); it is a hand-over gate, not a code blocker"
  - test: "Real phone, owner's Home with a frame that reported trouble, then a frame with no data; Fleet frame page as administrator (last section 'Diagnostics')"
    expected: "Home unchanged without data; with data one calm sentence plus one tip, no crowding of the flight card; Diagnostics block last, reads 'Not reported by this firmware' / 'Non communiqué par ce firmware', matches neighbouring blocks, EN/FR, light/dark"
    why_human: "A past computed-style-only check missed a real mobile bug; real-device visual sign-off is budgeted"
  - test: "Run `caddy validate` on the server against the rendered site file, and check the access log after the deploy"
    expected: "Valid configuration; zero lines carry the two telemetry header names"
    why_human: "Caddy is not available here (see behavior_unverified_items)"
  - test: "Deploy gate: confirm the Phase 47.1 baseline window is recorded (or release in writing), back up, deploy through the reviewer-gated workflow, read the migration report (every history.db at version 3), check the live frame is unchanged"
    expected: "As the 72-ROLLOUT.md section 5 steps; /frame-data and the COMPLIANCE.md claims about the filtered log and the 90-day clean-up are only true once deployed"
    why_human: "Production action outside this phase; deliberately not performed"
---

# Phase 72: Diagnostics Server and Privacy Disclosure Verification Report

**Phase Goal:** The server is ready to receive and show what a frame reports about its own health, and every owner can read in plain words what a frame reports and who sees it, before any frame sends it and before any frame leaves the owner's home.
**Verified:** 2026-12-02
**Status:** human_needed
**Re-verification:** No, initial verification
**Branch verified:** `phase-72-07-docs-rollout` (contains all eight plan branches; phase commits `450de6a6..ceec797a`; base `182db25b`)

## Goal Achievement

The code half of the goal is achieved and proven by behavioural tests I ran. The "before any frame leaves home" half is, by design, a hand-over gate: nothing is deployed, so the page and the COMPLIANCE.md section exist only in the repository, and the owner's review is still to come. No gap was found; the status is `human_needed` because of the owner and real-device items below.

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | A display request with a valid `X-Diag` has its fields stored; a header that is too long, malformed or carries a field outside the allow-list is dropped and counted; that wake's `X-Wake-Stats` is stored exactly as before | VERIFIED | `server/diag_report.py`: closed key table (`FIELDS`), closed token vocabularies, `DIAG_MAX_BYTES = 256` checked before parsing, whole-header drop on any violation. Ran the parser directly: a full valid header parses; `v=1;ssid=Home`, `cs=MyWifi`, 60 repeated keys, `ch=15`, `v=2`, a header without `v`, and a 264-byte value all return `None`; the cap test in `server/test_diag_report.py` covers the over-cap refusal and the exact-cap boundary. `server/history_db.py::record_device_health(diag_header=)` parses independently of `wake_stats`, writes the nine `diag_*` columns plus events, and calls `history_diag.record_dropped` (atomic upsert on `meta.diag_dropped`) for a sent-but-invalid header, even when the row is a duplicate. `stub-server/byos_server.py` diff is one keyword argument plus a docstring clause (6 lines). `stub-server/test_diag_header.py` (invalid header dropped, counted once, wake stats kept; wake stats identical whatever X-Diag carries; response identical with and without the header, on a fleet frame and the live frame; header never in stdout) and `server/test_diag_firmware_agreement.py` (compiled C formatter against the parser, not skipped) pass. `server/wake_stats.py` and its tests are untouched by the phase (empty diff). |
| 2 | An administrator sees a diagnostics card per frame: crash cause, free-heap marks, Wi-Fi reason and channel, recent failed wakes, panel fault codes, or "not reported by this firmware" | VERIFIED | `companion/diag_view.py` (markup-free model, 90-day horizon enforced at read time, never raises) and `companion/pages/diag_card.py` (rows: Last report, Last restart with crash step and reset-reason name and code, Lowest free memory internal/external, Wi-Fi connection with channel, Recent failed wakes, Screen; states reported, not_reported, refused, unavailable). Wired into `companion/console/fleet_view.py::frame_html` as the last block (`diagnostics` section) plus a fourth phone anchor. `items_html` returns `""` for a non-platform-visible user. EN text "Not reported by this firmware", FR "Non communiqué par ce firmware" (`companion/i18n_fr/diag_admin.py`). `companion/test_diag_card.py`, `test_diag_view.py`, `test_console_fleet_view.py` and the real-browser `companion/browser/test_browser_diag_card.py` (28) pass. |
| 3 | Owners and co-managers see a plain-language state of their frame, in English and French, with no raw codes and no administrator concept | VERIFIED | `companion/diag_plain.py` maps the last three days of reports to one of four fixed sentences (restarted, power, wifi, screen) and returns nothing else; no value from the data flows into the output. Home shows it through `companion/pages/home_diag_note.py` (wired in `home_page.py`). The sentences and tips (EN and `companion/i18n_fr/diag_plain.py`) contain no digit, code, step name or the word administrator. `companion/test_diag_no_leak.py` seeds a distinctive report through the real writer and fetches every signed-in GET route of the route table (device routes under the frame prefix) as owner and as co-manager, in EN and FR, asserting none of the seeded values, code names or admin markers appear, and asserts the Home note is present so the scan is not vacuous. The Diagnostics block is a 404 for owner and co-manager. 56+ tests pass. |
| 4 | A page "what your frame reports and who sees it" (EN/FR) and a COMPLIANCE.md section list every reported field, retention and who sees it, state that no SSID, BSSID, password or location is ever sent, and are published before any frame leaves home | VERIFIED for content and wiring; publication is the owner's gate (human items) | `/frame-data` route (`companion/frame_data.py`, `route_types.SIGNED_IN`, behind sign-in per D-03), linked from Account, About (`account_page.py`). `companion/pages/frame_data_page.py` lists each stored item with purpose and retention (battery, signal, software, update result, start reason, timings, wake result, frame kind, report time, and the six health items), "Never sent" (network name, router identifier, password, address on the home network, where you live, any free text), "Who can see it", and "Copies and logs". Retention figures come from the constants of the code that deletes the data (`RAW_RETENTION_DAYS`, `DIAG_RETENTION_DAYS`), and `companion/test_frame_data_page.py` fails on an undisclosed `device_health` or `diag_*` column. `COMPLIANCE.md` adds "Frame telemetry and privacy" (what a frame sends table, never sent, identifiers, retention, who sees what, copies and logs, hosting, ten reviewer questions, pre-departure checklist), marked "Draft written by Claude, not legal advice" (D-04), plus a status-table row. FR strings in `companion/i18n_fr/frame_data.py`. Browser test `test_browser_frame_data_page.py` passes. Nothing is deployed (`72-ROLLOUT.md` section 1), so nothing is published yet. |

**Score:** 4/4 truths verified (1 present-but-behaviour-unverified item beyond the criteria, see below).

### Owner Decisions (72-CONTEXT.md)

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01 content, 256-byte cap, whole-header drop, own constant pair plus compiled agreement test | VERIFIED | `diag_report.py` (nine counters and codes, ring of 4 `step:backoff`, no free text); `server/test_diag_firmware_agreement.py` compiles a reference C formatter and feeds the parser. |
| D-02 90-day retention | VERIFIED | `history_diag.DIAG_RETENTION_DAYS = 90`; `history_maintenance.prune_diagnostics_file` NULLs the nine columns and deletes `device_events` older than the cut-off, in batches, never deleting a `device_health` row, running after each file's roll-up (`_diagnostics_entry` after `_run_entry`) and on the live file even while its roll-up is gated; dry-run line `diagnostics would_clear_rows=... would_delete_events=...`. `server/test_diag_retention.py` (593 lines) passes. |
| D-03 behind sign-in, bilingual | VERIFIED | `SIGNED_IN` route; FR catalogue; sign-in surface and access-matrix tests updated and passing. |
| D-04 legal draft for the owner | VERIFIED as a draft; review pending | See human items. |
| D-05 Caddy filter, ships with the post-gate deploy | Content VERIFIED; runtime unverified | `deploy/Caddyfile` device block: `format filter { wrap json; request>headers>X-Diag delete; request>headers>X-Wake-Stats delete }`, output file, `roll_size` and `roll_keep` kept; same syntax style as the companion block already in the file. `deploy/tests/test_caddyfile.py::test_device_log_drops_telemetry_headers_and_keeps_file_output` passes on the rendered file. Real Caddy never ran it (no binary here). |
| D-06 archives disclosed as-is | VERIFIED | Disclosed on the page ("Removed or handed-over frames", no end date) and in COMPLIANCE.md; no scrubbing code added. |
| D-07 closed vocabularies, no freeze-file change now, readers hide data past 90 days | VERIFIED | `STEP_TOKENS`/`STAGE_TOKENS` closed; `stub-server/measured_fields_freeze.json` and its test have an empty diff; `diag_view._since` and `diag_plain._since` apply the horizon at read time. |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `server/diag_report.py` | Strict parser, field table, 256-byte cap | VERIFIED | 183 lines, imported by `history_db.py`, exercised by tests and directly |
| `server/history_diag.py` | Step 3 schema, event store, readers, drop counter | VERIFIED | `apply_diag_schema` is additive and idempotent (nullable columns via `add_column_if_missing`, `CREATE ... IF NOT EXISTS`) |
| `server/history_db.py` | Step 3 registered after step 2; `record_device_health(diag_header=)` | VERIFIED | `HISTORY_STEPS` has `Step(2, "device-health-hourly")` then `Step(3, "diagnostics")`; `HISTORY_SCHEMA_VERSION = 3` |
| `server/history_maintenance.py` | 90-day prune in the nightly job | VERIFIED | Wired in `run()` for every file |
| `server/diag_codes.py` | Reset-reason and Wi-Fi-reason tables, state helpers | VERIFIED | Used by `diag_view` and `diag_plain` |
| `companion/diag_view.py`, `pages/diag_card.py` | Admin model and rows | VERIFIED | Wired in `fleet_view.py` |
| `companion/diag_plain.py`, `pages/home_diag_note.py` | Plain state | VERIFIED | Wired in `home_page.py` |
| `companion/frame_data.py`, `pages/frame_data_page.py`, route | Disclosure page | VERIFIED | In `routes.py` via `frame_data.ROUTES`; linked from Account |
| `COMPLIANCE.md` | Telemetry section | VERIFIED | 155 lines added |
| `deploy/Caddyfile` | Log filter | VERIFIED (text) | See D-05 |
| `72-ROLLOUT.md` | No-deploy note | VERIFIED | Matches the repository facts I checked |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `byos_server._record_device_health` | `history_db.record_device_health` | `diag_header=headers.get("X-Diag")` | WIRED |
| `history_db.record_device_health` | `diag_report.parse_diag`, `history_diag` | direct calls | WIRED |
| `history_db.HISTORY_STEPS` | `history_diag.apply_diag_schema` | `Step(3, ...)` after step 2 | WIRED |
| `history_maintenance.run` | `prune_diagnostics_file` | `_diagnostics_entry` per file | WIRED |
| `fleet_view.frame_html` | `diag_card.frame_items_html` | last `_block` | WIRED |
| `home_page.render` | `home_diag_note.note_html` | fallback after the frame's own notice | WIRED |
| `account_page` | `/frame-data` | About group row | WIRED |
| `routes.ROUTES` | `frame_data.ROUTES` | tuple concatenation | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| Admin diagnostics card | `AdminDiag` | `history_diag.latest_diag_row` / `recent_events` over the frame's `history.db`, filled by the header write path | Yes (tests seed through the real writer) | FLOWING |
| Home plain note | `PlainState` | same readers, 3-day window | Yes | FLOWING |
| `/frame-data` | static messages plus three integers from code constants | constants of the deleting code | n/a (static by design) | FLOWING |

### Behavioural Spot-Checks (run by me, `server/.venv/bin/python`)

| Behaviour | Command | Result | Status |
|-----------|---------|--------|--------|
| Parser accepts valid, drops invalid/over-cap | `python -I` inline over `parse_diag` | valid parsed; 6 rule violations and a 264-byte value give `None` | PASS |
| Server side: parser, storage, migrations, retention, device-server proofs, freeze, Caddyfile | `pytest -n 4 --no-cov server/test_diag_report.py test_diag_codes.py test_diag_firmware_agreement.py test_history_diag.py test_history_diag_compat.py test_diag_retention.py test_sqlite_migrations.py test_wake_stats*.py stub-server/test_diag_header.py test_wake_stats_header.py test_pairing_freeze.py test_measured_fields_freeze.py deploy/tests/test_caddyfile.py` | 332 passed | PASS |
| Companion: card, plain state, leakage, page, route table, access matrix, sign-in surfaces, account, groups, suite guards, history maintenance | `pytest -n 4 --no-cov companion/test_diag_*.py test_home_diag_note.py test_frame_data_page.py test_route_table.py test_access_matrix.py test_sign_in_surfaces.py test_account_page.py test_console_fleet_view.py test_ui_groups.py test_suite_guards.py server/test_history_maintenance.py` | 2850 passed | PASS |
| i18n and render baseline | `pytest companion/test_i18n.py companion/test_render_baseline.py` | 35 passed | PASS |
| Real browser | `pytest companion/browser/test_browser_diag_card.py test_browser_frame_data_page.py test_browser_home_diag_note.py test_browser_fleet_anchors.py` | 93 passed | PASS |
| Static gates | `ruff check .`; `mypy`; `check_function_size.py --max 80`; `check_comment_history.py check` | all clean (mypy: 83 source files; 3559 functions, none over 80) | PASS |

No known macOS-only failure appeared in the targeted sets; I did not run the full core group (the rollout note records 167 failed on the branch against 166 on the base, the same ids, plus one Phase 71 timing test that is load-flaky).

### Must-Not-Break and Scope Checks

| Check | Result |
|-------|--------|
| `X-Wake-Stats` v=1 parsing unchanged | `server/wake_stats.py` and wake-stats tests: empty diff; `test_wake_stats_header.py` passes |
| `stub-server/byos_server.py` diff small | 6 lines (one keyword argument, two docstring lines); `log_telemetry` and the response untouched; no "X-Diag" print |
| Freeze test, measured-fields freeze list, golden hashes | `test_measured_fields_freeze.py`, `measured_fields_freeze.json`, `test_pairing_freeze.py` and `server/fixtures/golden/*`: empty diff. Note: `stub-server/test_phase47_freeze.py`, named in the ROADMAP and CONTEXT, does not exist in the repository; the equivalent freeze tests above exist and pass |
| No workflow, deploy script or unit change | `git diff` over `.github`, `deploy/deploy.sh`, `deploy/activate.sh`, `deploy/systemd`: empty. The only `deploy/` changes are `Caddyfile`, its test, `README.md` and docs |
| No deploy performed | No deploy artifact, workflow run or host touch in the phase commits; `72-ROLLOUT.md` states nothing is deployed |
| No SSID, BSSID, password or location path | Grammar admits only digits and fixed tokens; no key can carry text (parser run above); the raw value is never logged (test) |
| Route x role x owner matrix | `test_access_matrix.py` and `test_route_table.py` pass with the new route |
| Companion render baseline | Changed only for stylesheet version strings, the new anchor script and the new route sample (documented in the summaries), `test_render_baseline.py` passes |

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DIAG-01 | 72-01, 72-02, 72-03 | Server accepts a separate, bounded `X-Diag`; an invalid header is dropped without affecting `X-Wake-Stats` | SATISFIED | Truth 1 |
| DIAG-03 | 72-04, 72-05 | Per-frame admin diagnostics card; plain-language state for owners and co-managers | SATISFIED | Truths 2 and 3 |
| DIAG-04 | 72-06, 72-07, 72-08 | Disclosure page (EN/FR) and COMPLIANCE.md section exist before any frame leaves home | SATISFIED in the repository; publication and the owner's review are open hand-over gates | Truth 4, human items |

DIAG-02 and DIAG-05 belong to Phase 75 and are correctly not claimed. No orphaned requirement is mapped to Phase 72.

### Anti-Patterns Found

None blocking. No `TBD`, `FIXME` or `XXX` in any new module; no stubs; the comment-history and function-size gates pass.

### Warnings (documentation and bookkeeping, not goal gaps)

| # | Item | Severity |
|---|------|----------|
| 1 | `72-08-SUMMARY.md` does not exist, although the plan's work (commit `50aa8817`, Caddy filter) is merged. The plan-to-summary record for 72-08 is missing. | WARNING |
| 2 | `ROADMAP.md` lists 7 plans for Phase 72 and omits `72-08-PLAN.md` (the Caddy filter, added after D-05). | WARNING |
| 3 | The page and COMPLIANCE.md describe the filtered access log and the 90-day clean-up as the current state, which is only true after the post-gate deploy. `72-ROLLOUT.md` already says the page must not be shown to the household before that deploy; keep that order. | WARNING |
| 4 | Duplicate `X-Diag` headers: the server reads the first only (`headers.get`). Bounded by the grammar and the unique index; recorded as an open owner point in the rollout note. | INFO |

### Human Verification Required

1. **Owner reads `/frame-data` in English and French on a real phone.** Expected: every item shows purpose and retention, nothing clipped, footer present, wording publishable.
2. **Owner reviews the COMPLIANCE.md draft** (not legal advice) and the ten reviewer questions; records decisions on server-log retention, hosting location, pulled-copy retention, history archives, hourly-summary end date and duplicate headers (`72-ROLLOUT.md` section 6).
3. **Real-phone visual checks** of Home (with and without a seeded report) and of the Fleet frame page's last section, EN/FR, light/dark (`scripts/run-local-verify.sh`).
4. **`caddy validate` on the server** for the rendered site file, then a zero count of `X-Diag`/`X-Wake-Stats` in the post-deploy log (the one behaviour-unverified item).
5. **The deploy gate:** Phase 47.1 baseline recorded (or written release), backup, reviewer-gated deploy, migration report at version 3 for every `history.db` including the root file, live frame unchanged. Any release containing this phase migrates the live frame's history file, so the gate applies to companion-only deploys too.

### Gaps Summary

No goal-blocking gap. All four success criteria and all seven owner decisions are met in the code, backed by tests I ran (332 server/device/deploy, 2850 companion, 93 browser, plus ruff, mypy, function-size and comment-history gates). The phase is `human_needed` for the owner's review of the page and the compliance draft, real-phone checks, the Caddy validation and the deploy gate, none of which can be done from the repository. Two bookkeeping gaps (missing 72-08 summary, ROADMAP plan list) should be fixed by the orchestrator when it closes the phase.

---

_Verified: 2026-12-02_
_Verifier: Claude (gsd-verifier)_
