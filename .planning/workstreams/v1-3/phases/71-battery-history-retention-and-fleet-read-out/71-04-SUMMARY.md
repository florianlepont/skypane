---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 04
subsystem: database
tags: [sqlite, history-db, archive, vacuum-into, gzip, fleet-ops, fleet-cli, backup]
status: complete

requires:
  - phase: 71-01
    provides: history.db step 2 (device_health_hourly), incremental auto_vacuum on new files
provides:
  - server/history_archive.py archive_history(), ArchiveResult, ArchiveError, ARCHIVE_DIRNAME, REASONS
  - fleet_ops.archive_history_or_refuse(), ArchiveFailed, FAIL_ARCHIVE, ACTION_HISTORY_ARCHIVE
  - archive-before-wipe in reactivate_frame and reassign_frame; archive-before-remove in fleet_cli
  - history-archive/ in the nightly backup allow-list
affects: [71-07, 71-09, 71-10]

plan_head_before: 186bc24a8af6d3ad7f4128112de223830daaba31
plan_head_after: f54f49f0fc2be67686ec16a8412b0e82580b079f
actuals:
  tokens: 9000
  tasks: 2
  commits: 2

key-files:
  created:
    - server/history_archive.py
    - server/test_history_archive.py
  modified:
    - server/fleet_ops.py
    - server/test_fleet_ops.py
    - stub-server/fleet_cli.py
    - stub-server/test_fleet_cli.py
    - deploy/backup/skypane_backup.py
    - deploy/tests/test_backup.py
    - companion/test_console_lifecycle.py

key-decisions:
  - "The archive is a gzip of a VACUUM INTO copy named <id>-<UTC stamp>-<reason>-<8 hex>.sqlite.gz, written under a .tmp name, fsynced, published with one os.replace and read back whole (gzip CRC and decompressed size equal to the copy) before the plain copy is deleted"
  - "archive_history refuses a state_path that is neither '.' nor devices/<device_id>, so a mismatched id and path can never archive another frame's file"
  - "A history.db that cannot be copied (corrupt, not a database) refuses the action: the operator must resolve it, nothing is wiped"
  - "A frame with no history.db is not an error: no file, an ok audit row with archived=false"
  - "The ok audit row is written after the file is published, in its own transaction; an archive failure writes one failed row (reason archive_failed, via <action>) and raises ArchiveFailed"
  - "`devices remove` of a retired pending row archives the previous frame's history under previous_device_id before the row is deleted"

requirements-completed: [BAT-01]
---

# Phase 71 Plan 04: Archive a frame's history before it is wiped or orphaned

Re-activate, reassign and `devices remove` now write a gzip of a consistent copy of the frame's `history.db` to `<state>/history-archive/` and audit it before anything is wiped or removed; when the archive cannot be written the action is refused with nothing changed, and the nightly backup carries the archives.

## What was built

- **`server/history_archive.py`** (new leaf, strictly typed): `archive_history(root, state_path, device_id, reason, now=None)`. Validates the id (`DEVICE_ID_RE`), the reason (`reactivate`, `reassign`, `remove`) and that the state path belongs to the id; resolves the directory with `device_dirs.resolve_state_dir` (live layout `.` archives the root `history.db`); returns None when there is no `history.db`; refuses a symlinked or non-regular `history.db` and an archive path that is a file or a symlink. `VACUUM INTO ?` (bound parameter) into `.sqlite.tmp`, `quick_check` and a `device_health` count on the copy, gzip into `.sqlite.gz.tmp` (mode 0640), fsync, `os.replace`, directory fsync, full read-back. The directory is created 0750. Any failure removes every partial file and raises `ArchiveError`.
- **`server/fleet_ops.py`**: `FAIL_ARCHIVE` (member of `FAILURE_REASONS`), `ArchiveFailed(OpsError)`, `ACTION_HISTORY_ARCHIVE = "device.history_archive"`, `archive_history_or_refuse(conn, root, state_path, device_id, reason, actor)`. Called in `reactivate_frame` (when a directory exists) and in `reassign_frame` (non-live only), inside `_guarded` and before `_transaction_keeping_directory`, so nothing has moved when it fails. The live frame's reassign touches no file and writes no archive.
- **`stub-server/fleet_cli.py`**: `cmd_devices_remove` archives (reason `remove`) before `remove_device` and now passes `CLI_ACTOR` to it; `_remove_pending` archives a retired row's previous history before `delete_pending`. The directory is never deleted. `ArchiveFailed` is an `OpsError`, so `main` prints it and exits 2 for remove, reactivate and assign.
- **`deploy/backup/skypane_backup.py`**: `"history-archive"` in `INCLUDE_DIRS`. `*.tmp` partials are already skipped by `KNOWN_EXCLUDED`.

## Tests

- `server/test_history_archive.py` (19): raw and hourly row round trip through gunzip and sqlite3, live layout, no history, six refused inputs, symlinked `history.db`, archive path as file or symlink, 0750, corrupt database, injected failure at compress, read-back and directory fsync leaving no file, same-second names, corrupted trailer detected.
- `server/test_fleet_ops.py` (+8): `archive_before_wipe` (reactivate and reassign, asserted from inside `_move_aside`), the archived rows equal the wiped readings, `archive_failure` for both (directory byte-identical, pending row still retired, one failed audit row with `archive_failed`, no ok archive row, no `device.reactivate`/`device.reassign` row), no-history audit row, live reassign writes no archive, `FAIL_ARCHIVE` accepted by `record_failure`.
- `stub-server/test_fleet_cli.py` (+8, all run the real script as a subprocess with real argv): remove of a non-live, the live and a retired frame, remove without history, and exit 2 with unchanged rows and directory bytes for remove, reactivate and assign when `history-archive` is a file; a success path for assign and reactivate.
- `deploy/tests/test_backup.py` (+3): archive reaches the tarball with no drift line and the `.tmp` partials do not, byte-identical restore, a symlink inside the directory is not archived.
- Mutation check (reverted): disabling the archive call in `cmd_devices_remove` fails 4 of the CLI archive tests.

## Verification

- `pytest server/test_history_archive.py server/test_fleet_ops.py stub-server/test_fleet_cli.py deploy/tests/test_backup.py stub-server/test_phase47_freeze.py`: 164 passed, 1 failed (`test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived`, macOS case-insensitive filesystem, fails identically on the base).
- `-k "archive_before_wipe or archive_failure"` selects 5 tests; `stub-server/test_fleet_cli.py -k archive` selects 8; all pass. Grep gates: `FAIL_ARCHIVE` in fleet_ops, `archive_history_or_refuse` 3 in fleet_ops and 2 in fleet_cli, `"history-archive"` in the backup script.
- `ruff check .`, `mypy` (58 files), strict mypy flags on `server/history_archive.py`, `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts` (none over 80), `scripts/check_comment_history.py check`: all clean.
- Full non-browser run (`pytest server stub-server companion deploy scripts -m "not browser"`): 12402 passed, 146 failed; the 146 are the known macOS-only failures on the base (BSD `mv`, `/proc`, raqm goldens, case-insensitive filesystem; same count as the 71-01 base measurement). The browser group was not run.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Existing tests assumed a wipe changes nothing but the wiped frame**
- **Found during:** Task 1
- **Issue:** `companion/test_console_lifecycle.py` (outside `files_modified`) compared the whole state root and the new audit rows of two failed lifecycle actions; the archive that now precedes the wipe adds a `history-archive/` file and a `device.history_archive` audit row. `server/test_fleet_ops.py` fixtures wrote `history.db` as a text marker (not a database, which the archive correctly refuses) and its fleet.db dumps and one audit spy assumed no earlier audit row.
- **Fix:** `companion/test_console_lifecycle.py` ignores `history-archive/` files and the archive audit rows in the two failure tests (and asserts the one ok archive row in the reassign case); `server/test_fleet_ops.py` seeds a real `history.db` carrying the previous owner's marker in `fw_version`, compares dumps and trees without the archive artefacts, and the audit spy only triggers on `device.reassign`.
- **Files modified:** companion/test_console_lifecycle.py, server/test_fleet_ops.py
- **Commit:** 6e36ae5b

### Notes

- The console (`companion/console_lifecycle.py`) was not changed: an `ArchiveFailed` there is an `OpsError`, so it flashes the generic "Action failed" and audits `refused` after the `archive_failed` row. The dedicated message and Activity labels are plan 71-07.
- `pyproject.toml`'s mypy module list was not touched (`server.history_archive` joins it in 71-09); the strict flags were checked on the file directly.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: T-71-15 to T-71-19 are mitigated as listed; T-71-20 (a row may land between the archive and the move-aside when an active frame is reassigned) is accepted and to be documented in the README by 71-09.

## Self-Check: PASSED

- server/history_archive.py, server/test_history_archive.py, this SUMMARY: present.
- Commits 6e36ae5b and f54f49f0 are ancestors of HEAD.
