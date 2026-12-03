# Phase 72 rollout note: deployed 2026-12-02

Read this before any production deploy of a release that contains Phase 72.
It states what is and is not live, what a deploy changes, the owner's steps
after the gate, and what the next phases inherit. It names no host, address,
hardware identifier or secret; the production host and the deploy workflow are
referred to by their role.

## 1. Status

- **Deployed on 2026-12-02.** The owner released the deploy in writing in chat
  (the alternative to waiting for the Phase 47.1 baseline window, plan 47.1-09).
  The manual production workflow was started on the tip of `main`
  (`83f73d8b`, CI green) and approved at the reviewer gate. The release was
  staged, the Caddy site file was rendered and `caddy validate` reported a valid
  configuration, the services restarted and the probe passed, with no rollback.
  The release also carried what Phase 74 had already merged to `main`.
- **Checked after the deploy, on the host:**
  - the device access log no longer carries `X-Wake-Stats`: 2,455 of 2,931 lines
    before the deploy had it, none of the 8 lines after it do, and the other
    headers (battery voltage and the rest) are still logged. `X-Diag` shows
    nothing either way yet, because no frame sends it; its filter is the same
    rule and is proven only by the first frame on the new software;
  - `history.db` is at schema version 3 for the live frame and for one other
    frame; one further frame's file is still at version 0 and migrates when it
    is first opened (it looks inactive; unconfirmed);
  - the maintenance dry run reported every file with `failed=0` and nothing to
    clear.
- **Nightly maintenance enabled the same day** by the owner, after a backup taken
  by the deploy: `skypane-history-maintenance.timer`, first run 2026-12-03
  04:04 UTC (pending when this was written). From then on diagnostic data older
  than 90 days is deleted, as `/frame-data` says. The live frame's battery
  roll-up stays closed until its clean cut-off date is recorded.
- **Still open for the owner:** a lawyer's review of the `COMPLIANCE.md`
  section if wanted; the links to `/frame-data` from the setup wizard
  (Phase 77) and the frame label (Phase 74); the first frame running firmware
  that sends `X-Diag`, to prove its log filter and fill the Diagnostics block.

## 2. What a deploy of any release containing this phase changes

The `history.db` schema step 3 is applied by whichever process opens a history
file first: the device server (on a display request), the poll oneshot or the
companion. A companion-only deploy of this phase therefore also migrates the
live frame's history file. Any release containing this phase migrates it, so
treat the Phase 47.1 gate as applying to every such release, not only to a
device-server one.

Added by the phase:

- **Header.** `X-Diag` is accepted on the display request, parsed strictly by
  `server/diag_report.py` (256-byte cap, closed vocabularies, whole-header drop
  on any violation), independently of `X-Wake-Stats`. The response is unchanged.
  The only change on the device-server display path is the `diag_header`
  argument of `_record_device_health` (six lines in `stub-server/byos_server.py`).
- **Schema (`history.db` step 3, `user_version` 3).** Nine nullable diagnostic
  columns on `device_health`, the `device_events` table with a unique index
  (one row per distinct event per UTC day), and the `diag_dropped` counter in
  the `meta` table.
- **Retention.** The nightly maintenance job clears diagnostic columns and
  deletes `device_events` rows older than 90 days, never a battery reading, and
  does it on the live frame's file even while its battery roll-up still waits
  for the clean cut-off. Every reader also hides data older than 90 days, so
  data past the limit is not shown even before the job has run.
- **Companion.** A Diagnostics block as the last section of a frame's Fleet page
  (administrators only), a plain-language note on a frame's Home (owner,
  co-manager, administrator's personal view), the signed-in `/frame-data` page
  linked from the About group of Account, and French strings for all three.
- **Caddy access-log filter.** The device site block's access log now deletes
  the `X-Diag` and `X-Wake-Stats` request headers (owner decision D-05). It is
  part of the rendered site file, so it reaches the host with the deploy of the
  release that contains it, not before. The log still records each request's
  connecting address and the other headers. `activate.sh` runs `caddy validate`
  and rolls back on a failed probe. Until that deploy, the host's log still
  holds the two health headers; `COMPLIANCE.md` and the page describe the
  filtered state, so the page must not be shown to the household before this
  deploy has happened.
- **Documentation.** `ARCHITECTURE.md`, `deploy/README.md` ("History
  maintenance", "Battery history source"), `COMPLIANCE.md` and the mypy file
  list in `pyproject.toml`.

## 3. Why the previous release still runs afterwards

Step 3 only adds: nullable columns and one new table, no `NOT NULL`, no rename,
no type change. A previous release opens a file stamped 3 (the policy for
`history.db` keeps a newer file), runs its two steps as no-ops and inserts
`device_health` rows with the new columns left empty. A rollback therefore
needs no restore of the history file. (A rollback also restores the previous
Caddy site file, so the telemetry headers are logged again until the next
deploy.)

Proved by tests, by name:

- `server/test_history_diag_compat.py::test_previous_release_steps_change_nothing_on_a_migrated_file`
- `server/test_history_diag_compat.py::test_previous_insert_adds_a_row_with_every_diag_column_null`
- `server/test_history_diag_compat.py::test_roll_up_still_folds_old_rows_and_leaves_events_alone`
- `server/test_history_diag_compat.py::test_battery_exports_carry_no_diagnostic_key_or_column`
- `server/test_history_diag_compat.py::test_a_file_restored_at_the_previous_stamp_is_repaired_on_connect`
- `server/test_history_diag_compat.py::test_step_three_is_the_current_version_with_nullable_columns`
- `server/test_sqlite_migrations.py` (fresh, version-1 and version-2 files reach step 3; the report lines)
- `stub-server/test_diag_header.py` (response identity with and without the header, on a fleet frame and on the live frame; no new file in the state root; the server's own stdout carries no header value)
- `stub-server/test_measured_fields_freeze.py` (the measured fields did not change)
- `deploy/tests/test_caddyfile.py::test_device_log_drops_telemetry_headers_and_keeps_file_output`

## 4. Order

The server deploy comes before any firmware sends `X-Diag`. No frame sends it
until the firmware release of Phase 75, so after the deploy every frame shows
"Not reported by this firmware" ("Non communiqué par ce firmware") in the
Diagnostics block and no household note appears. Nothing in the display or
update path depends on the header, and a frame that never sends it behaves
exactly as before.

## 5. The owner's steps after the gate, in order

1. Confirm the Phase 47.1 baseline window is recorded, or release this phase in
   writing.
2. Take a backup and keep its name (`deploy/README.md`, "Backups").
3. Deploy through the reviewer-gated production workflow (manual dispatch,
   reviewer approval).
4. Read the migration report on the server:
   `python3 -m server.sqlite_migrations report --state-dir <state root>`
   (run as the `skypane` user, from the current release, as the History
   maintenance runbook does). Every `history.db` line, the root file included,
   should read version 3 with no pending step.
5. Check the live frame is unchanged: the admin Fleet page and the Home page
   look as before, with the new Diagnostics block as the last section reading
   "Not reported by this firmware", and the frame's next wake and battery
   reading are recorded as usual.
6. Check the access-log filter: in the lines the device site block wrote after
   the deploy, the names `X-Wake-Stats` and `X-Diag` do not appear (a count of
   matching lines in the newest rolled log file written after the deploy is 0).
7. Make sure the nightly maintenance timer of Phase 71 is enabled
   (`skypane-history-maintenance.timer`; the owner enables it once, after a dry
   run, see "History maintenance" in `deploy/README.md`). The diagnostics clean-up
   rides on that timer. Until it runs, data older than 90 days is hidden by the
   readers but not deleted. The dry run now prints a second line per file
   (`diagnostics would_clear_rows=... would_delete_events=...`) and the next
   morning's journal prints `diagnostics cleared_rows=... events_deleted=...`.

## 6. Hand-over gates before the first frame leaves home

1. The deploy of section 5 has happened (after the Phase 47.1 gate): the page,
   the section's claims about the filtered access log and the 90-day clean-up
   are only true of a deployed release.
2. The owner reads the `/frame-data` page in English and in French on a real
   phone (screenshots of the page are not committed), and the new
   "Frame telemetry and privacy" section of `COMPLIANCE.md`, a draft written by
   Claude that is not legal advice (D-04). The CNIL/GDPR reading, the ten
   reviewer questions and the section's "Before the first frame leaves home"
   checklist are the owner's to answer or delegate. This is a hand-over gate,
   not a code blocker.
3. Open owner points, recorded in the 72-06 summary:
   - **Server log retention.** The device server's own log (journald) has no
     retention set by this project; it carries a per-wake line with battery
     voltage, version, restart reason and signal strength. Decide a retention.
   - **Hosting location.** `deploy/README.md` names the datacenter as one of
     two sites; confirm which against the hosting account, and state it in the
     section.
   - **Pulled-copy retention.** The Mac pull keeps the 30 newest backups plus
     one per month for twelve months (`deploy/backup/mac/skypane-backup-pull.sh`);
     the page says only "a limited time". Confirm the figure and whether to
     state it.
   - **History archives.** Archives kept when a frame is removed have no end
     date and are disclosed as they are (D-06, no scrubbing). Confirm the
     disclosure is acceptable.
   - **Hourly summary.** The hourly battery summary has no end date; the
     reviewer questions ask whether it needs one.
   - **Duplicate `X-Diag` headers.** The device server reads the first header
     only (`headers.get`), so a request with several valid `X-Diag` headers
     stores the first one's report; several invalid ones store nothing and count
     one drop. This is bounded by the same grammar and the same unique index.
     Refusing duplicates would be a one-line change (`get_all`) in a later
     phase; the owner decides whether it is wanted.
4. After sign-in, `/frame-data` must be reachable from where a household member
   looks: a link from the identity label (Phase 74) and from the getting-started
   wizard (Phase 77). Today it is linked only from Account, About (D-03).

## 7. Hand-overs to the next phases

- **Phase 73 (update policy).** It edits the same display path of
  `stub-server/byos_server.py`. This phase's only change there is the
  `diag_header=headers.get("X-Diag")` keyword argument of the
  `_record_device_health` call plus a docstring clause; the response and
  `log_telemetry` are untouched, and tests prove the response is identical
  with and without the header.
- **Phase 75 (firmware release 1).** The grammar of `server/diag_report.py` and
  its closed token vocabularies (`STAGE_TOKENS`, `STEP_TOKENS`) are the
  contract. Replace the embedded C formatter of
  `server/test_diag_firmware_agreement.py` with the firmware's own file and keep
  every assertion. A new step or stage token goes into the server list first,
  before any firmware uses it (D-07). Measure the energy cost before and after
  (Phase 47.1 method). Ask the owner whether to add `X-Diag` to
  `stub-server/measured_fields_freeze.json` when a frame really sends it
  (D-07: not now). The meaning of the two panel counters shown as "Busy" and
  "Driver" is defined there; the labels are neutral until then.
- **Phases 74 and 77.** Link to `/frame-data` after sign-in: from the identity
  label (Phase 74) and from the wizard (Phase 77) (D-03).
- **Any later phase** that adds a page must keep the leakage proof of
  `companion/test_diag_no_leak.py` passing (it enumerates the signed-in routes
  from the route table), and any later stored column must be disclosed on the
  page (the parity test in `companion/test_frame_data_page.py` fails on an
  undisclosed column).

## 8. Checks that were run

Run by the executing agent on a macOS host with the repository's `server/.venv`.
No production host, state or deploy was touched.

- `server/.venv/bin/mypy`: Success, no issues found in 83 source files (74
  before this plan; three server and six companion modules added).
- `ruff check .`: All checks passed. `scripts/check_function_size.py check --max 80`
  over server, stub-server, companion, deploy, scripts, adsb-test, hardware,
  test-support and firmware: 4141 functions scanned, none over 80.
  `scripts/check_comment_history.py check` and `scripts/check_spdx_headers.py check`:
  exit 0.
- `pytest deploy/tests/test_docs.py deploy/tests/test_units.py`: 57 passed, 5
  skipped (`systemd-analyze` not on PATH, the only accepted skip reason).
  `pytest deploy/tests/test_caddyfile.py`: 20 passed.
- The non-browser ("core") test group through `scripts/run-all-tests.sh` on the
  branch tip, coverage off: 167 failed, 13783 passed, 8 skipped. The same group
  on a clean checkout of the phase's base commit: 166 failed, 13373 passed, 8
  skipped. The 166 failures are the same test ids on both sides: they are
  macOS-only (golden renders and font-dependent masks, BSD tools in
  `deploy/tests/test_activate.py`, `test_install_backup_key.py`, `test_mac_pull.py`,
  a case-insensitive-filesystem case in `test_backup.py`, the pairing image,
  `companion/test_app_server_fixture.py`, `companion/test_theme_preview_profile.py`).
  The one id that failed only on the branch,
  `server/test_history_maintenance.py::test_concurrent_writer_loses_no_row_and_never_waits_over_a_second`,
  is a Phase 71 timing assertion (a writer must wait under one second while the job
  runs) that fails under the load of a parallel run: it passed in 8 of 8 serial
  runs on the branch and 8 of 8 on the base, and once took 5 s in a serial run
  right after the parallel run. Run it again on a quiet Linux or CI image.
- Not run here: the coverage floor of `./scripts/run-all-tests.sh` (run it on CI
  or a Linux image), and the browser group (no browser-test file or companion page
  is touched by this plan; the plans that touched them recorded their browser runs
  in their own summaries).
- `git diff --stat ec7d235a..HEAD` (the phase's commits) over `.github`,
  `deploy/deploy.sh`, `deploy/activate.sh`, both history-maintenance units,
  `stub-server/measured_fields_freeze.json` and `stub-server/test_measured_fields_freeze.py`:
  empty. The phase touched `deploy/Caddyfile` (the access-log filter) and
  `stub-server/byos_server.py` (the six-line `diag_header` change) and nothing else
  in `deploy/` or `stub-server/` outside tests.
- Hostname, address and hardware-identifier scan of this file: 0 matches.
