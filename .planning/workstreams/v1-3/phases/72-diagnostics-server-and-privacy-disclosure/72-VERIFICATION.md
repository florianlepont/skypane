---
phase: 72-diagnostics-server-and-privacy-disclosure
verified: 2026-12-03T10:00:00Z
status: passed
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
  - .planning/workstreams/v1-3/phases/72-diagnostics-server-and-privacy-disclosure/72-08-SUMMARY.md
  - COMPLIANCE.md
  - companion/diag_plain.py
  - companion/diag_view.py
  - companion/frame_data.py
  - companion/i18n_fr/frame_data.py
  - companion/pages/diag_card.py
  - companion/pages/frame_data_page.py
  - companion/pages/home_diag_note.py
  - companion/test_frame_data_page.py
  - deploy/Caddyfile
  - server/diag_codes.py
  - server/diag_report.py
  - server/history_db.py
  - server/history_diag.py
  - server/history_maintenance.py
  - server/test_history_maintenance.py
  - stub-server/byos_server.py
covered_digest: "v4:sha256:2434002139ab65d62c7513903b6541f3b217b3cd69e22f21d4c4dda40453c267"
behavior_unverified: 1
overrides_applied: 0
behavior_unverified_items:
  - truth: "The Caddy device access log no longer records X-Diag (and X-Wake-Stats), owner decision D-05"
    test: "When the first frame on firmware that sends X-Diag has woken, count lines mentioning `X-Diag` in the newest device access-log file written after that wake"
    expected: "The count is 0 while the connecting address and the other headers are still logged"
    why_human: "Observed on the host after the deploy for X-Wake-Stats only (2,455 of 2,931 lines before, 0 of 8 after, per 72-ROLLOUT.md section 1). X-Diag uses the same filter rule but no frame sends it yet, so the rule has never been exercised on that header; no test can observe the real Caddy log here"
human_verification_outcome: "2026-12-03: owner checked /frame-data on a phone against production (deployed 6a66e20); the other points are deferred with the owner's agreement, listed in the section 'Human verification outcome'"

---

# Phase 72: Diagnostics Server and Privacy Disclosure Verification Report

**Phase Goal:** The server is ready to receive and show what a frame reports about its own health, and every owner can read in plain words what a frame reports and who sees it, before any frame sends it and before any frame leaves the owner's home.
**Verified:** 2026-12-03
**Status:** passed
**Re-verification:** Yes, regenerated. The previous report (2026-12-02, written before the merge) had no `gaps:`; it was stale because covered source files changed. Every truth was re-checked against the code on `phase-72-close` (equal to `origin/main`, tip `badff59c`; the phase merged and deployed on 2026-12-02, main tip `83f73d8b`).

## Goal Achievement

The code half of the goal is achieved and proven by behavioural tests I ran again on this tree. The "before any frame leaves home" half is now largely discharged: the release is deployed (2026-12-02), the owner read the page and the COMPLIANCE.md section and confirmed the wording (recorded in COMPLIANCE.md "Owner's answers" and the ticked checklist), and a household contact address is on the page. What remains is not a code gap: a real-phone look at the page, Home and the Fleet block, the first real `X-Diag` to prove its log filter (no frame sends it before Phase 75), and the cross-phase links to `/frame-data` from the wizard and the frame label.

### What changed since the previous report (each checked in the code)

| Change | Checked | Result |
|--------|---------|--------|
| Contact address at the foot of `/frame-data` | `companion/pages/frame_data_page.py`: `CONTACT_ADDRESS` constant, `_CONTACT` message, rendered in the last `group_panel` after the footer; FR text in `companion/i18n_fr/frame_data.py` (`frame_data.contact`). `git log -S` places it in `1e9afab1` (merged, 2026-12-02), so the pre-merge report never saw it | PRESENT, wired, EN and FR |
| The e-mail-off-the-page test allows only that address | `companion/test_frame_data_page.py::test_the_page_carries_no_frame_person_or_token` strips quoted attribute values and `CONTACT_ADDRESS`, then asserts no other `x@y.z` remains; `test_the_page_gives_an_address_for_requests` asserts the sentence in EN and FR. Both pass (non-vacuous: the check is a regex over the served body) | VERIFIED |
| COMPLIANCE.md "Owner's answers" and ticked checklist | `COMPLIANCE.md` lines 710-744: eleven owner answers, checklist with the owner's read, the answered questions, the log, archive and hourly-summary decisions, wording and footer, contact address ticked; "setup flow and the frame's label link" and "Caddy filter deployed" unticked | PRESENT. See warnings 1 and 2 for stale text around it |
| Deployed 2026-12-02; nightly timer enabled | `72-ROLLOUT.md` section 1 records the deploy, `caddy validate` valid, no rollback, post-deploy host checks, timer enabled, first run 2026-12-03 04:04 UTC; the brief records that run as `done files=2 failed=0 skipped=1`. I cannot reach the host: these two are taken from the repository record and the brief, not re-observed | RECORDED (not independently re-observed) |
| `test_concurrent_writer_loses_no_row_and_never_waits_near_the_busy_timeout` changed | `e104f875` (#765) adds 12 lines to `server/test_history_maintenance.py` doing the one-time conversion before the writer starts. I ran it alone and inside the 327-test server set: passes. This removes the load-flaky failure the previous rollout note recorded | VERIFIED |

### Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | A display request with a valid `X-Diag` has its fields stored; a header that is too long, malformed or carries a field outside the allow-list is dropped and counted; that wake's `X-Wake-Stats` is stored exactly as before | VERIFIED | `server/diag_report.py` (183 lines): closed field table `FIELDS` (`cs rr rc hi hp wr ch pb pd`), `DIAG_MAX_BYTES` checked before parsing, whole-header drop. I ran `parse_diag` directly: `v=1` parses; `v=1;ssid=Home`, `v=1;cs=MyWifi` (text in a numeric/token field), `v=2`, a header without `v`, `ch=15` without `v`, 60 repeated keys, a 264-character value and a trailing `;` all return `None`. `byos_server.py` line 517 passes `diag_header=headers.get("X-Diag")` into the existing health call, and `history_db.record_device_health` parses it independently of the wake stats and counts a sent-but-invalid header. Tests `server/test_diag_report.py`, `test_history_diag.py`, `stub-server/test_diag_header.py` (response identical with and without the header, wake stats identical whatever X-Diag carries, header never in stdout), `server/test_diag_firmware_agreement.py` (compiled C formatter against the parser): all pass in the 327-test run. `server/wake_stats.py` unchanged since the phase (empty diff against `83f73d8b`) |
| 2 | An administrator sees a diagnostics card per frame: crash cause, free-heap marks, Wi-Fi reason and channel, recent failed wakes, panel fault codes, or "not reported by this firmware" | VERIFIED | `companion/diag_view.py` (markup-free model, 90-day horizon at read time) and `companion/pages/diag_card.py`, wired as the last block of `companion/console/fleet_view.py::frame_html`; empty for a non-platform user; EN "Not reported by this firmware", FR "Non communiqué par ce firmware". `companion/test_diag_card.py`, `test_diag_view.py`, `test_console_fleet_view.py` and real-browser `companion/browser/test_browser_diag_card.py` pass (3004 companion tests, 93 browser tests) |
| 3 | Owners and co-managers see a plain-language state of their frame, in English and French, with no raw codes and no administrator concept | VERIFIED | `companion/diag_plain.py` maps the last three days of reports to one of four fixed sentences; no value from the data reaches the output. `companion/pages/home_diag_note.py` is wired in `home_page.py`. `companion/test_diag_no_leak.py` seeds a distinctive report through the real writer and fetches every signed-in GET route of the route table as owner and co-manager, EN and FR, asserting no seeded value, code name or admin marker appears, and that the Home note is present (not vacuous); the Diagnostics block is a 404 for them. Pass |
| 4 | A page "what your frame reports and who sees it" (EN/FR) and a COMPLIANCE.md section list every reported field, how long it is kept and who sees it, state that no SSID, BSSID, password or location is ever sent, and are published before any frame leaves home | VERIFIED (content, wiring and publication); owner confirmation recorded | `/frame-data` (`companion/frame_data.py`, in `routes.py` via `frame_data.ROUTES`, signed-in, D-03) is linked from Account, About (`account_page.py` line 258). `frame_data_page.py` lists each stored item with purpose and retention (retention numbers come from the deleting code's constants), "Never sent" (network name, router identifier, password, address on the home network, where you live, free text), "Who can see it", "Copies and logs", the footer and now the contact address; `test_frame_data_page.py` fails on an undisclosed `device_health` or `diag_*` column. `COMPLIANCE.md` "Frame telemetry and privacy" plus "Owner's answers". Published: deployed to production 2026-12-02 and no frame sends `X-Diag` yet, so the page precedes any frame report. The owner read both and confirmed the wording (COMPLIANCE.md checklist). Browser test `test_browser_frame_data_page.py` passes |

**Score:** 4/4 truths verified (1 present-but-behaviour-unverified item beyond the criteria, see below).

### Owner Decisions (72-CONTEXT.md)

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01 content, 256-byte cap, whole-header drop, closed grammar, agreement test | VERIFIED | `diag_report.py`; compiled agreement test passes |
| D-02 90-day retention | VERIFIED | `history_diag.DIAG_RETENTION_DAYS`; `history_maintenance` prune after each file's roll-up, never deleting a `device_health` row; `server/test_diag_retention.py` passes. Nightly timer enabled by the owner 2026-12-02; first run 2026-12-03 `done files=2 failed=0 skipped=1` (brief) |
| D-03 behind sign-in, bilingual | VERIFIED | `SIGNED_IN` route; FR catalogue; access-matrix and sign-in-surface tests pass |
| D-04 legal draft for the owner | VERIFIED | Draft stands; owner read it and recorded answers; lawyer's review remains open and is recorded as such |
| D-05 Caddy access-log filter | Content VERIFIED; runtime partly observed | `deploy/Caddyfile` device block: `format filter { wrap json; request>headers>X-Diag delete; request>headers>X-Wake-Stats delete }`; `deploy/tests/test_caddyfile.py` passes. Deployed with `caddy validate` valid; the host log shows `X-Wake-Stats` gone after the deploy (72-ROLLOUT.md). `X-Diag` unproven until a frame sends it (behavior_unverified_items) |
| D-06 archives disclosed as-is | VERIFIED | Disclosed on the page and in COMPLIANCE.md; the owner's answer keeps it |
| D-07 closed vocabularies, no freeze-file change, 90-day read-time horizon | VERIFIED | `stub-server/measured_fields_freeze.json` and `server/wake_stats.py` have an empty diff against `83f73d8b` |

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `server/diag_report.py` | Strict parser, field table, cap | VERIFIED | 183 lines, imported by `history_db.py`, exercised directly and by tests |
| `server/history_diag.py` | Step 3 schema, events, readers, drop counter | VERIFIED | 214 lines; additive, idempotent |
| `server/history_db.py` | Step 3 registered; `record_device_health(diag_header=)` | VERIFIED | Called from `byos_server.py:517` |
| `server/history_maintenance.py` | 90-day prune | VERIFIED | Wired in the nightly run |
| `server/diag_codes.py` | Reset and Wi-Fi reason tables | VERIFIED | 158 lines, used by view and plain-state modules |
| `companion/diag_view.py`, `pages/diag_card.py` | Admin model and rows | VERIFIED | Wired in `fleet_view.py` |
| `companion/diag_plain.py`, `pages/home_diag_note.py` | Plain state | VERIFIED | Wired in `home_page.py` |
| `companion/frame_data.py`, `pages/frame_data_page.py`, `i18n_fr/frame_data.py` | Disclosure page and contact address | VERIFIED | Route registered; Account link |
| `COMPLIANCE.md` | Telemetry section and owner's answers | VERIFIED | See warnings 1 and 2 for stale wording |
| `deploy/Caddyfile` | Log filter | VERIFIED (text and deployed) | See D-05 |
| `72-ROLLOUT.md` | Rollout note | VERIFIED | Records the deploy and host checks |

### Key Link Verification

| From | To | Via | Status |
|------|----|-----|--------|
| `byos_server._record_device_health` | `history_db.record_device_health` | `diag_header=headers.get("X-Diag")` (line 517) | WIRED |
| `history_db.record_device_health` | `diag_report.parse_diag`, `history_diag` | direct calls | WIRED |
| `history_db.HISTORY_STEPS` | `history_diag.apply_diag_schema` | `Step(3, ...)` | WIRED |
| `history_maintenance.run` | diagnostics prune | per-file entry | WIRED |
| `fleet_view.frame_html` | `diag_card.frame_items_html` | last block | WIRED |
| `home_page.render` | `home_diag_note.note_html` | fallback note | WIRED |
| `account_page` | `/frame-data` | `FRAME_DATA_ROUTE`, About group | WIRED |
| `routes.ROUTES` | `frame_data.ROUTES` | tuple concatenation (line 412) | WIRED |
| `frame_data_page.render` | `CONTACT_ADDRESS` | `_CONTACT` in the last group panel | WIRED |

### Data-Flow Trace (Level 4)

| Artifact | Data | Source | Real data | Status |
|----------|------|--------|-----------|--------|
| Admin diagnostics card | `AdminDiag` | `history_diag` readers over the frame's `history.db`, filled by the header write path | Yes (tests seed through the real writer) | FLOWING |
| Home plain note | `PlainState` | same readers, 3-day window | Yes | FLOWING |
| `/frame-data` | static messages, retention integers from code constants, contact constant | the deleting code's constants | Static by design | FLOWING |

### Behavioural Spot-Checks (run by me this session, `server/.venv/bin/python`)

| Behaviour | Command | Result | Status |
|-----------|---------|--------|--------|
| Parser accepts valid, drops invalid, over-cap, text-bearing headers | `python -I` inline over `parse_diag` | 1 accepted, 7 refused as listed in Truth 1 | PASS |
| Server side: parser, codes, agreement, storage, compat, retention, migrations, maintenance, device-server proofs, freezes, Caddyfile | `pytest -n 4 --no-cov` over `server/test_diag_*.py`, `test_history_diag*.py`, `test_sqlite_migrations.py`, `test_history_maintenance.py`, `stub-server/test_diag_header.py`, `test_wake_stats_header.py`, `test_pairing_freeze.py`, `test_measured_fields_freeze.py`, `deploy/tests/test_caddyfile.py` | 327 passed | PASS |
| The reworked concurrent-writer test | `pytest --no-cov "server/test_history_maintenance.py::test_concurrent_writer_loses_no_row_and_never_waits_over_a_second"` | 1 passed | PASS |
| Companion: card, view, plain state, leakage, page and contact address, route table, access matrix, sign-in surfaces, account, console, groups, suite guards, i18n, render baseline | `pytest -n 4 --no-cov` over the matching files | 3004 passed | PASS |
| Real browser | `pytest -n 4 --no-cov companion/browser/test_browser_diag_card.py test_browser_frame_data_page.py test_browser_home_diag_note.py test_browser_fleet_anchors.py` | 93 passed | PASS |
| Static gates | `ruff check .`; `mypy`; `check_function_size.py check --max 80` over the nine roots; `check_comment_history.py check` | clean; 84 source files; 4258 functions, none over 80; exit 0 | PASS |

I did not run the full core group or the coverage floor (macOS host: the rollout note documents 166 macOS-only failures common to base and branch).

### Must-Not-Break and Scope Checks

| Check | Result |
|-------|--------|
| `X-Wake-Stats` v=1 parsing | `server/wake_stats.py` unchanged; wake-stats tests pass |
| Device display path | `byos_server.py` carries one keyword argument; response identity proved by `test_diag_header.py` |
| Measured-fields freeze, pairing freeze, golden hashes | `measured_fields_freeze.json` empty diff; freeze tests pass. `stub-server/test_phase47_freeze.py`, named in ROADMAP and CONTEXT, does not exist; the equivalent freeze tests above exist and pass (carried from the previous report, ROADMAP name unchanged) |
| Workflow, deploy script, unit changes | `deploy/deploy.sh`, `deploy/activate.sh`, `deploy/systemd`, `deploy/Caddyfile`, `byos_server.py`: empty diff between `83f73d8b` and `HEAD`. `.github/workflows/firmware.yml` and `frame-prep-tools.yml` changed after Phase 72, by Phase 74, not by this phase |
| No SSID, BSSID, password or location path | Grammar admits only digits and fixed tokens; parser refused every text-bearing header above |
| Route x role x owner matrix | `test_access_matrix.py`, `test_route_table.py` pass with the new route |

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|--------------|-------------|--------|----------|
| DIAG-01 | 72-01, 72-02, 72-03 | Server accepts a separate, bounded `X-Diag`; an invalid header is dropped without affecting `X-Wake-Stats` | SATISFIED | Truth 1; REQUIREMENTS.md `[x]`, mapped to Phase 72, Complete |
| DIAG-03 | 72-04, 72-05 | Per-frame admin card; plain-language state for owners and co-managers | SATISFIED | Truths 2 and 3; REQUIREMENTS.md `[x]`, Complete |
| DIAG-04 | 72-06, 72-07, 72-08 | Disclosure page (EN/FR) and COMPLIANCE.md section exist before any frame leaves home | SATISFIED | Truth 4 (deployed, owner read and confirmed); REQUIREMENTS.md `[x]`, Complete |

The three IDs match the PLAN frontmatter and ROADMAP. DIAG-02 and DIAG-05 belong to Phase 75 and are correctly unclaimed. No orphaned requirement is mapped to Phase 72.

### Anti-Patterns Found

None blocking. No `TBD`, `FIXME` or `XXX` in the phase's modules (grep over all new files); no stubs; function-size and comment-history gates clean.

### Warnings (documentation, not goal gaps)

| # | Item | Severity |
|---|------|----------|
| 1 | `COMPLIANCE.md` was internally stale after the owner's review (opening note, status-table row, duplicated introduction sentence). Fixed after this report was first written: the note now says the owner read and answered it and no lawyer reviewed it, the row reads "Draft, read by the owner; no lawyer's review", and the sentence appears once | resolved |
| 2 | The checklist item "The Caddy filter has been deployed" was unticked. Ticked after this report was first written, with the 2026-12-02 deploy and the `X-Wake-Stats` count recorded; the `X-Diag` filter stays unproven until a frame sends it (see the unverified item above) | resolved |
| 3 | The two earlier bookkeeping warnings are resolved: `72-08-SUMMARY.md` now exists and ROADMAP.md lists `72-08-PLAN.md` ("8/8 plans executed") | resolved |
| 4 | Duplicate `X-Diag` headers: the server reads the first only (`headers.get`); bounded by the grammar and the unique index; an open owner point, not a gap | INFO |

### Human Verification Required

1. **Real phone: `/frame-data` in English and French.** Not recorded as done. The owner read the text and confirmed the wording; a real-device look at layout, clipping and the contact sentence is separate.
2. **Real phone: Home note and Fleet Diagnostics block**, EN/FR, light/dark, with and without a seeded report. Not recorded as done.
3. **First frame sending `X-Diag`: prove the Caddy log filter for that header and see the block fill.** Not possible yet (no frame sends `X-Diag` before Phase 75); this is the one behaviour-unverified item.
4. **Links to `/frame-data` from the setup wizard (Phase 77) and the frame label (Phase 74).** Open hand-over to those phases; the Phase 77 roadmap now carries the wizard link as a criterion.
5. **Optional lawyer's review of the COMPLIANCE.md section.** The owner's decision; recorded as open.

Satisfied since the previous report and so no longer listed: the owner's read of the page and the COMPLIANCE.md wording with the decisions on log retention, archives, hourly summary and contact (COMPLIANCE.md "Owner's answers", ticked checklist); the production deploy with `caddy validate`, migration to version 3 and the host log check for `X-Wake-Stats` (72-ROLLOUT.md section 1, not re-observed by me); the nightly timer enabled and its first run (brief).

### Gaps Summary

No goal-blocking gap. All four success criteria and all seven owner decisions are met in the code, backed by tests I ran this session (327 server/device/deploy, 3004 companion, 93 browser, plus ruff, mypy, function-size and comment-history gates). The status is `human_needed` only because of real-device sign-off, the first real `X-Diag` to prove its log filter, and the cross-phase links, none of which can be completed from the repository today.

---

_Verified: 2026-12-03_
_Verifier: Claude (gsd-verifier)_

## Human verification outcome (2026-12-03)

| Check | Outcome |
|-------|---------|
| Owner reads `/frame-data` on a real phone, EN/FR, including the contact sentence | DONE. The owner looked at the page on a phone against production after the deploy of `6a66e20` (PR #772), which also gave each row's retention line a tinted box (`.frame-data-kept`; the wording is unchanged) and confirmed it ("ok, c'est bon") |
| Home note and the Fleet Diagnostics block on a real phone | DEFERRED with the owner's agreement. No frame reports diagnostics before the Phase 75 firmware, so there is no data to look at; the no-data states are covered by the browser tests |
| `X-Diag` Caddy log filter and the Diagnostics block filling with real values | DEFERRED to the first frame on Phase 75/76 firmware (nothing sends `X-Diag` before). Tracked as `behavior_unverified_items` above |
| Links to `/frame-data` from the setup wizard and from the frame's label | DEFERRED to Phase 77 (success criterion 5, merged in #771) and Phase 74 |
| Optional lawyer's review of the COMPLIANCE.md section | Open by the owner's decision (D-04); recorded as "not reviewed by a lawyer" |

### Re-check after the `.frame-data-kept` change

`companion/pages/frame_data_page.py` changed after the previous regeneration (the retention sentence moved from a `<br>` line into a `<span class="frame-data-kept">`; no wording, figure or constant changed). Checked on `origin/main` at `6a66e20`: `companion/test_frame_data_page.py` passes (including the new per-item box test), the rendered-HTML baseline was regenerated and passes, CI on `main` is green, and the deploy of `6a66e20` completed. The four truths above are unaffected.


<!-- deferred human checks, kept for the record -->
<!--
human_verification:
  - test: "Owner reads /frame-data in English and in French on a real phone (Account, About, 'What your frame reports'), including the contact sentence at the foot"
    expected: "Every item shows purpose and retention, nothing is clipped, the footer sentence and the contact address are present and readable"
    why_human: "Not recorded as done. The owner has read the page text and confirmed the wording (COMPLIANCE.md 'Owner's answers', ticked checklist), but a real-phone look is a separate check; the browser tests run a headless desktop engine"
  - test: "Real phone, owner's Home with a frame that reported trouble, then a frame with no data; Fleet frame page as administrator (last section 'Diagnostics')"
    expected: "Home unchanged without data; with data one calm sentence plus one tip, no crowding of the flight card; Diagnostics block last, reads 'Not reported by this firmware' / 'Non communiqué par ce firmware', matches neighbouring blocks, EN/FR, light/dark"
    why_human: "Not recorded as done. A past computed-style-only check missed a real mobile bug; real-device visual sign-off is budgeted"
  - test: "First frame on firmware that sends X-Diag: prove the Caddy log filter for X-Diag (see behavior_unverified_items) and see the Diagnostics block fill"
    expected: "Zero X-Diag lines in the device access log; the Diagnostics block shows the reported values"
    why_human: "Not possible yet: no frame sends X-Diag before the Phase 75 firmware release"
  - test: "Links to /frame-data from the setup wizard (Phase 77) and from the frame's label (Phase 74)"
    expected: "A household member signed in reaches the page from where they look first (COMPLIANCE.md checklist items still unticked; today only Account, About links to it)"
    why_human: "Cross-phase hand-over owned by Phases 74 and 77; open owner point of 72-ROLLOUT.md section 6"
  - test: "Optional lawyer's review of the COMPLIANCE.md 'Frame telemetry and privacy' section"
    expected: "Owner decides whether to commission it; the owner's own answers are recorded as 'not reviewed by a lawyer'"
    why_human: "Legal reading is the owner's decision (D-04); recorded as still open in COMPLIANCE.md"-->
