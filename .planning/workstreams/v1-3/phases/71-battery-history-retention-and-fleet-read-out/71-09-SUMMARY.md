---
phase: 71-battery-history-retention-and-fleet-read-out
plan: 09
subsystem: deploy
tags: [systemd, timer, activate-sh, runbook, architecture, mypy]
status: complete

requires:
  - phase: 71-03
    provides: server/history_maintenance.py CLI (--state-dir, --dry-run, exit codes)
  - phase: 71-04
    provides: history-archive/ and the archive-before-wipe behaviour documented here
  - phase: 71-05
    provides: the administrator read-out documented here
provides:
  - skypane-history-maintenance.service and .timer (04:00 UTC, hardened oneshot)
  - activate.sh installs, smoke-tests and try-restarts the job, never enables it
  - deploy/README.md "History maintenance" runbook (dry run before the owner's one-time enable)
  - ARCHITECTURE.md: history.db version 2, hourly table, history-archive/, eight units, new modules
  - server.history_maintenance, history_export, history_archive in the mypy list and strict override
affects: [71-10]

plan_head_before: 727c93048004c9443b5e9545462d30caa037dc2b
plan_head_after: f964b1b5fd4acaf841e32ece26578773a5e2d0a6
actuals:
  tokens: 14000
  tasks: 3
  commits: 3

key-files:
  created:
    - deploy/skypane-history-maintenance.service
    - deploy/skypane-history-maintenance.timer
  modified:
    - deploy/tests/test_units.py
    - deploy/activate.sh
    - deploy/tests/test_activate.py
    - deploy/tests/conftest.py
    - deploy/README.md
    - deploy/tests/test_docs.py
    - ARCHITECTURE.md
    - pyproject.toml

key-decisions:
  - "activate.sh restarts the timer with `systemctl try-restart ... || :` right after daemon-reload in the install block; the timer is in no enable line, start line or probe, so an owner-disabled timer is never a failed deploy"
  - "The unit's real ExecStart is run in a test by mapping the three production paths (venv python, /opt/skypane/current, /opt/skypane/state) to the test interpreter, the checkout and a seeded tmp state; the seeded history is created through history_db.connect so it follows the real schema"
  - "The three server modules needed no annotation fix: mypy was clean once they joined the list"

requirements-completed: [BAT-01, BAT-02, BAT-03]
---

# Phase 71 Plan 09: Nightly job as a unit, deploy wiring, runbook and docs

The nightly history maintenance is a hardened systemd oneshot with a 04:00 UTC timer; every deploy installs it and smoke-tests its script, but only the owner turns it on, after a dry run.

## What was built

- **Unit and timer**: `skypane-history-maintenance.service` (`Type=oneshot`, `User=skypane`, `After=skypane-backup.service`, `TimeoutStartSec=900`, `ReadWritePaths=/opt/skypane/state`, the full common hardening block, `PrivateNetwork=true`, `RestrictAddressFamilies=AF_UNIX`, no `[Install]`); timer `OnCalendar=*-*-* 04:00:00 UTC`, `Persistent=true`, `RandomizedDelaySec=10m`, `Unit=` the service, `WantedBy=timers.target`.
- **activate.sh**: `server/history_maintenance.py --help` joins the release smoke chain (a failure blocks the swap); `systemctl try-restart skypane-history-maintenance.timer || :` after `daemon-reload`; the maintenance service joins the failure journal loop. Unit install already globbed `skypane-*.service|timer`.
- **Tests**: `test_units.py` covers the new unit in the common-directive, AF_UNIX, release-layout-path and offline-score parametrisations, plus service shape, timer shape, the real ExecStart run as a subprocess against a seeded frame (old rows roll up: 1 raw + 3 rolled), and the `--help` smoke command from an unrelated cwd. `test_activate.py` has five new tests (smoke failure blocks the swap and keeps the previous release; both unit files installed; no `systemctl enable`/`start`/`restart` line names the timer over a first deploy, a second deploy and a redeploy; `try-restart` after `daemon-reload`; journal printed on a failed probe). `conftest.py` writes a fake smoke script at `server/history_maintenance.py`. `test_docs.py` pins the runbook order (`--dry-run` before `systemctl enable --now`, `sudo -u skypane`, `-I server/history_maintenance.py`).
- **README**: file-table row; new `## History maintenance` (what the job does, why the live frame waits, the numbered first-time order with the exact dry-run command and what to read in it, by-hand run, disable, exit codes, the rollback note); a "Battery history archives" paragraph under "Pairing, retiring and re-activating a frame" including the accepted gap (a reading arriving between the archive and the move-aside of an active frame's directory is in neither place); an "Administrator read-out" paragraph under the battery-history export.
- **ARCHITECTURE.md**: history.db row (version 2, `device_health_hourly`, the maintenance job as a writer), a `history-archive/` row, the migrations text (step 2, incremental auto-vacuum, next step is 3) and the "no schema 2" sentence corrected, "Eight systemd units" with a bullet for the job, backup coverage lists `history-archive/`, module-map bullet for the three modules, companion paragraph names the read-out route.
- **pyproject.toml**: the three modules are in `[tool.mypy] files` and the strict override list.

## Verification

- `deploy/tests/test_units.py deploy/tests/test_docs.py`: 55 passed, 5 skipped (offline security score needs `systemd-analyze`; CI runs it, so the score of the new unit is unmeasured here).
- `-k history_maintenance` on test_units: 4 selected, pass. `ruff check .`, `mypy` (61 files, no issues), `check_function_size.py` (3519 functions, none over 80), `check_comment_history.py check`: clean. `stub-server/test_phase47_freeze.py` and `server/test_history_maintenance.py`: 56 passed.
- Mutation checks (reverted): `--state-dir` renamed in the unit fails the real-ExecStart test (an abbreviation like `--state` still passes, argparse accepts prefixes; the test uses a misspelling); adding the timer to the `systemctl enable` line fails only the never-enabled test.

## Activate tests could not run here

On this Mac every `deploy/tests/test_activate.py` test that needs a successful deploy fails on the base too (BSD `mv` has no `-T`, no `install -D`, bash 3.2 has no `declare -A` and trips `set -u` on an empty array). The five new activate tests are in that set and were not run unmodified. To check them anyway, a scratch PATH shim (`mv -T` and `install -D` emulation, `sha256sum` via `shasum`) plus a temporary `exit 0` before the prune step (reverted, `deploy/activate.sh` was restored byte for byte from a saved copy) made all five pass, and the enable-line mutation above failed exactly the one test meant to catch it. CI (Linux) runs the real thing. The other macOS-only failures in `deploy/tests` (`test_mac_pull`, `test_install_backup_key`, `test_backup::test_bad_directory_name_is_drift_not_archived`) are unchanged from the base.

## Deviations from Plan

None - plan executed as written. Notes:

- The plan's Task 1 acceptance grep `history_maintenance.py --state-dir /opt/skypane/state` matches the single-line ExecStart used (no backslash continuation).
- Task 3 left `server/history_maintenance.py`, `history_export.py` and `history_archive.py` untouched: mypy with the strict flags was already clean.
- The plan's `PLAN_HEAD_BEFORE` ledger file was written after the first task commit (from its parent), because the run began after the ledger step; the value is the parent of the first commit.

## Known Stubs

None.

## Threat Flags

None beyond the register: T-71-33 (hardening block, PrivateNetwork, AF_UNIX, one writable path; shape tests, offline score in CI), T-71-34 (call-log test that the timer is never enabled or started; README order backup, cut-off, dry run, enable), T-71-35 accepted and documented, T-71-36 (placeholders only; doc test pins the command form).

## Self-Check: PASSED

Files exist: the two unit files, deploy/activate.sh, the four deploy test files, deploy/README.md, ARCHITECTURE.md, pyproject.toml. Commits present: 99c765d5, 110d8e45, f964b1b5.
