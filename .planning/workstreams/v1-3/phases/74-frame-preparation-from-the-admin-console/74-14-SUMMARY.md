---
phase: 74-frame-preparation-from-the-admin-console
plan: 14
subsystem: bench-tooling
tags: [bench-launcher, loopback, throwaway-state, hardware-session]
requires: [74-04, 74-10, 74-12, 74-13, 74-17]
provides:
  - scripts/frame_prep_bench.py, a throwaway loopback console seeded from release assets with a one-time administrator session
  - scripts/test_frame_prep_bench.py (15 tests over the real launcher as a subprocess)
affects: [74-14 Task 2 (the owner's bench session), 74-14 Task 3 (the hardware log)]
tech-stack:
  added: []
  patterns: [fresh private state seeded through the deploy CLI, live MAC supplied only through the owner's environment, state and child removed on SIGINT/SIGTERM]
key-files:
  created:
    - scripts/frame_prep_bench.py
    - scripts/test_frame_prep_bench.py
  modified:
    - pyproject.toml
requirements: [TOOL-01, TOOL-03, TOOL-05, TOOL-08]
status: complete
commits: 1
plan_head_before: c8d439f0b92bc19d765e790577a91d81007235f1
plan_head_after: 45f06fb0
actuals:
  tokens: 4200    # chars/4 over the added lines of the code commit
  tasks: 1
  commits: 1      # this SUMMARY is committed after it
---

# Phase 74 Plan 14: Bench launcher Summary (Task 1 only)

Task 1 of 3 was done by this plan: the owner can start a safe local console for the bench with one command, and it leaves nothing behind. Tasks 2 and 3 were done later, on 2026-12-09 and 2026-12-11: the owner ran the flow on EE04 boards through the production console (not through this launcher) and the sessions are recorded in `hardware/BRINGUP-LOG.md`.

## Commits (branch phase-74-14-bench-launcher, not pushed, no PR)

| Task | Commit | What |
|------|--------|------|
| 1 | 45f06fb0 | the launcher, its 15 tests, the mypy module list entry |

## What was built

- **Launcher** (`scripts/frame_prep_bench.py`, stdlib plus the repository's own modules). Arguments: `--release-dir` (required), `--state-dir`, `--port`, `--device-base-url` (default `https://bench.example.invalid`), `--second-hardware`. It creates a fresh state directory (a `skypane-bench-*` temporary directory of mode 0700, or the given path when that does not exist or is empty), imports the releases through `python3 -m server.firmware.cli import-dir` (the deploy path, run with the second-hardware gate set exactly as asked), adds one administrator and one session through the real `fleet_db` and `fleet_sessions` calls, records the live MAC from `SKYPANE_BENCH_LIVE_MAC` when set, and starts `companion/app.py` with `--bind 127.0.0.1`, the placeholder sign-in settings of `scripts/run-local-verify.sh`, insecure cookies, the device base URL and the gate variable when asked. On SIGINT or SIGTERM it stops the companion's process group and removes the state directory, also when setup fails.
- **Refusals.** A `--state-dir` that holds anything (a `fleet.db`, a `panel.bin`, any file) exits 2 with a fixed message and writes nothing; a missing release directory, a release directory that imports nothing, a malformed live MAC (never echoed) and `--bind` (not an option) are refused; a failed import exits 1 and removes the state it made.
- **Secrets.** The only secret printed is the `sp_session=<token>` pair, once. The live MAC is read, normalised, written to `live_frame_macs.json` and removed from the environment of the child processes; the tests show it appears in neither the launcher output nor the companion log after a request for it.

## Gates

- `pytest scripts/test_frame_prep_bench.py -q`: 15 passed; the acceptance selection (`serves_release or loopback_only or refuses_existing_state or live_mac_from_environment or cleans_up`) selects 9.
- ruff, mypy (the launcher added to `[tool.mypy] files`), function size (max 80, 4925 functions), comment-history, SPDX headers: all clean. `scripts/` is not in the coverage `source`, so the coverage floor is unaffected.
- Break-and-revert: with the non-empty-state guard disabled both `refuses_existing_state` cases fail; with the live-record write disabled `live_mac_from_environment` and the log test fail; with the state removal disabled all four `cleans_up` cases and the failed-import test fail. Restored afterwards.

## Deviations from Plan

- **[Rule 1 - Bug, test only]** A first test run showed the helper lost buffered launcher output after the banner (`communicate()` reads the file descriptor, not the text buffer); the test helper now drains output on a thread.
- **[Rule 2 - hardening]** The launcher refuses any non-empty `--state-dir`, not only one holding `fleet.db`, and refuses a release directory that imports nothing.
- The mypy list in `pyproject.toml` gained `scripts/frame_prep_bench.py` (the module is annotated end to end).

## Pending

- Task 2, the owner's bench session (a blocking human checkpoint): done on 2026-12-09 and 2026-12-11, through the production console.
- Task 3, `hardware/BRINGUP-LOG.md`: written, two sessions.

## Known Stubs

None.

## Self-Check: PASSED

Files found: scripts/frame_prep_bench.py, scripts/test_frame_prep_bench.py. Commit 45f06fb0 is on the branch.
