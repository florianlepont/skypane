---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 07
subsystem: companion
tags: [console, lifecycle, audit, i18n, flash]
status: complete

requires:
  - phase: 71-04
    provides: fleet_ops.ArchiveFailed, device.history_archive audit rows
  - phase: 71-02
    provides: device.battery_clean_since audit action
  - phase: 71-05
    provides: device.history_export audit action (companion/console_export.py)
provides:
  - FLASH_ARCHIVE_FAILED and the ArchiveFailed branch in handle_reactivate and handle_reassign
  - Activity labels for device.history_archive, device.history_export, device.battery_clean_since
affects: [71-08, 71-10]

plan_head_before: 4aee47d1d0a6c6d62557a5be69d34f66b6dfb56e
plan_head_after: 7c5622fa
actuals:
  tokens: 5500
  tasks: 2
  commits: 2

key-files:
  modified:
    - companion/console_lifecycle.py
    - companion/i18n_fr/admin_lifecycle.py
    - companion/pages/audit_page.py
    - companion/test_console_lifecycle.py
    - companion/test_console_audit_page.py

key-decisions:
  - "ArchiveFailed is caught before _OPERATION_ERRORS and redirects to /fleet with a fixed bilingual flash, without _failed: fleet_ops already wrote the failed device.history_archive row, so the Activity page shows one failed row, not two"
  - "French detail uses a no-break space before the colon, as the catalog punctuation test requires"

requirements-completed: [BAT-01]
---

# Phase 71 Plan 07: Archive refusal message and Activity labels

Re-activate and Reassign now tell the administrator, in English or French, that nothing was changed because the battery history could not be archived, and the Activity page names the three audit actions this phase writes.

## What was built

- **`companion/console_lifecycle.py`**: `FLASH_ARCHIVE_FAILED = "lifecycle.archive_failed"` registered as an error flash ("History not archived" / "Nothing was changed: the frame's battery history could not be archived. See the activity log."). `handle_reactivate` and `handle_reassign` catch `fleet_ops.ArchiveFailed` before the generic branch. The text is fixed: no exception message, path or file name reaches the page.
- **`companion/pages/audit_page.py`**: `ACTION_LABELS` entries for `device.history_archive` ("History archived"), `device.history_export` ("Battery history downloaded"), `device.battery_clean_since` ("Clean battery date recorded"). The `device.` prefix already puts them under the Frames chip; a failed archive row appears under Failed.
- **`companion/i18n_fr/admin_lifecycle.py`**: the French pairs ("Historique non archivé", "Rien n’a été modifié : ...", "Historique archivé", "Historique de batterie téléchargé", "Date de début propre enregistrée").

## Tests

- `companion/test_console_lifecycle.py` (+6, all selected by `-k archive`): reactivate and reassign with the archive path pre-created as a file redirect to /fleet with the new flash, leave the frame directory byte-identical (minus the busy guard's poll.lock), the pending or device row unchanged, and exactly one new audit row (`device.history_archive` failed); the flash leaks no path or archive directory name; the French flash for both actions; success path unchanged with a usable archive directory.
- `companion/test_console_audit_page.py` (+7): three labels in English and in French on the served page (never "Other action"), and the frames and failed chips listing the rows. The tests were red before the labels and the branch were added.

## Verification

- `pytest companion/test_console_lifecycle.py companion/test_console_audit_page.py companion/test_i18n.py companion/test_access_matrix.py`: 2089 passed.
- `pytest companion -m "not browser" -n auto`: 7513 passed, 5 failed; the 5 are known macOS-only (`/proc` in `test_app_server_fixture.py`, raqm golden hashes in `test_theme_preview_profile.py`).
- `ruff check .`, `mypy` (58 files), `scripts/check_function_size.py check --max 80 ...` (none over 80), `scripts/check_comment_history.py check`: clean.
- Not run: browser (Playwright) tests and `./scripts/run-all-tests.sh` as a whole; no browser rendering was changed (a flash string and table labels only).

## Deviations from Plan

None - plan executed as written. The sketch skill's reference files were not edited: no token, component or layout changed, only strings.

## Known Stubs

None.

## Threat Flags

None. T-71-28 (fixed text, no path) is asserted by a test; T-71-29 (failed rows visible) by the chip test.

## Self-Check: PASSED

- companion/console_lifecycle.py, companion/pages/audit_page.py, this SUMMARY: present.
- Commits 5701b55a and 7c5622fa are ancestors of HEAD.
