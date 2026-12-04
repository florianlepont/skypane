---
phase: 74-frame-preparation-from-the-admin-console
plan: 13
subsystem: companion-console
tags: [prepare-page, batch-preparation, leak-scanner, canary, negative-controls, browser-tests]
requires: [74-06, 74-12]
provides:
  - companion/static/frame-prep/app.js with a per-frame run object and a "Prepare another frame" action that returns the page to step 2 keeping only the hardware type and release
  - the Prepare another frame button and its English and French strings
  - test-support/frame_prep_leak_scan.py (LeakScanner: 20 named channels, canaries searched in plain, percent-encoded, base64 and hex forms, an allow rule for the secret's hash)
  - test-support/test_frame_prep_leak_scan.py (77 tests: one deliberate-leak control per channel, encoded forms, clean run, allowed hash)
  - companion/browser/test_browser_frame_prep_batch.py (9 tests) and test_browser_frame_prep_no_secret.py (4 tests, subprocess companion)
  - frame_prep_browser_support.seed_state and new_rig_factory(files=...) so a rig can sit on a subprocess server
affects: [74-17 (Reset a frame reuses LeakScanner, its channel names and Run-style full-flow scan), 74-14 to 74-16]
tech-stack:
  added: []
  patterns: [fresh run object per frame, canary scanner with one control per channel, scan after the server has stopped so its buffered output is complete]
key-files:
  created:
    - test-support/frame_prep_leak_scan.py
    - test-support/test_frame_prep_leak_scan.py
    - companion/browser/test_browser_frame_prep_batch.py
    - companion/browser/test_browser_frame_prep_no_secret.py
  modified:
    - companion/static/frame-prep/app.js
    - companion/pages/prepare_page.py
    - companion/i18n_fr/admin_prepare.py
    - test-support/frame_prep_browser_support.py
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
requirements: [TOOL-02, TOOL-06, TOOL-08]
status: complete
commits: 2
plan_head_before: c723e6bc0d861273723924967696fe0131b69161
plan_head_after: 9cfbe1d354189551587cb6fbd4429044388ec076
actuals:
  tokens: 13300   # chars/4 over every added line of the two code commits, tests included (the non-test code alone is about 4300)
  tasks: 2
  commits: 2      # the two feature commits; this SUMMARY is committed after them
---

# Phase 74 Plan 13: Frames in a row, and a scan shown to find a leak in every channel Summary

An administrator can now prepare frame after frame on one cable: "Prepare another frame" returns the page to step 2 keeping only the hardware type and release, each chip is read on its own, and every frame gets a new secret and label id. A canary scanner covering 20 channels (traffic, page, storage, console, server output, audit, meta, raw database bytes) is shown by a deliberate leak through each channel to report exactly that channel, and then finds the secret nowhere after full, failed and retried runs against a companion in its own process.

## Commits (branch phase-74-13-secret, not pushed)

| Task | Commit | What |
|------|--------|------|
| 1 | f9f7afbd | run object per frame, Prepare another frame (markup, strings, script), the skill's page note, 9 batch browser tests |
| 2 | 9cfbe1d3 | LeakScanner, its 77 controls, the subprocess full-flow and failure-flow scans, the rig's `seed_state` |

## What was built

- **A run per frame** (`app.js`). `newRun()` returns the small object that holds what the page knows about one frame (the chip that was read and the server's verdict); `start()` keeps one `run` and replaces it on every exit of a preparation, on a failure, on a new release choice and on page hide. `beginRun()` is the return to step 2: it drops the run, stops first-contact polling and hides the finished panel, empties the technical-details terminal (the library prints the chip's address there), clears the pack note, the address, the alert and the status, and leaves `ui.type`, `ui.release` and the loaded release files alone. The enrolment secret, the image and the write plan stay in function scope of `prepareFrame` and are dropped in its `finally`; nothing was added that can hold one.
- **The button.** A secondary "Prepare another frame" (`Préparer un autre cadre`, `#prepare-another`) sits in the same actions row as Prepare and Try again. It is shown once a frame was written: after success (where the Prepare button is now hidden) and beside Try again after a failed write, read-back or registration. Choosing the next port straight after a finished frame does the same reset, so the old way still works and leaves nothing behind.
- **The scanner** (`frame_prep_leak_scan.py`). Its module docstring is the API contract the Reset plan reuses: `LeakScanner`, `add_canary(name, value, allow=...)`, `watch(page)`, `scan_page`, `scan_server_output`, `scan_tables`, `scan_database`, `scan_state`, `fork`, `assert_clean`, the `Finding(channel, canary, where)` shape, the channel constants and `ALLOW_HASH`. A finding carries only the channel, the canary's name and the request's method and path with any canary blanked out. Canaries must be 24 characters or longer, and are searched in plain, percent-encoded (three variants), base64 (standard and URL-safe, at all three alignments inside a longer string) and hex forms, and in the percent-decoded and form-decoded form of every haystack.
- **Channels.** request url, request header, request body, response header, response body, console message, page error, dom text, dom attribute, input value, local storage, session storage, cookie, history state, window name, server output, audit row, meta table, database file, database wal. Browser channels come from event listeners (bodies read as each response arrives) and one `page.evaluate`; cookies also come from the context so HttpOnly ones are covered.
- **The full-flow scans** (`test_browser_frame_prep_no_secret.py`). A companion subprocess (own state directory, `SKYPANE_DEVICE_BASE_URL` set through its environment) and a signed-in administrator's page. The canary of each frame is its secret decoded from the simulated chip's flash by `nvs_decode`, and its SHA-256 is registered with `ALLOW_HASH`. After the run the page is scanned, then the live server state (output, audit rows, meta table, raw `fleet.db` and `-wal`), then the server is stopped and its output (block-buffered into a file while it runs) and the database are scanned again.

## Tests added

- `test_browser_frame_prep_batch.py` (9, Chromium, fake chip): `two_frames_in_a_row` (two pending rows, two label ids, two different secrets each hashing to its own stored row, no request after the click of "Prepare another frame" carries the first frame's secret, hash, address in four spellings or label id), `back_to_step_two` after success and after failure (second hardware type with two releases, the non-default release kept; note, address, alert, status, terminal, done panel, Try again and the new button reset; step 2 active; Prepare disabled; the first chip's address nowhere in the page), French wording, the button only appears once a frame was written, `address_read_per_frame` (the second chip's address is shown and the first's is not anywhere on the page; a registered second chip is refused, nothing is written to it, only one commit was made, and a good chip after the refusal is prepared), `no_network_inputs` (the only editable controls are the two selects and the note, no password field, no network words in the page; every prepared chip's secret partition holds `enrol_secret` and `api_base` exactly).
- `test_frame_prep_leak_scan.py` (77): one control per channel (15 browser channels each reported alone and the value never in the report; stdout and stderr of a real child process; audit row and meta table on an in-memory migrated database; database file after a checkpoint; database wal with auto-checkpoint off, so the log holds the value and the main file does not); a clean run with near-miss values in every channel reports nothing; URL forms (percent, partly encoded, plus for space, hex, base64 at three alignments, URL-safe base64), body forms, base64 at 16 prefix and suffix lengths in two alphabets; the report never holds a value; a canary in a request path is shown as `<name>`; a short canary is refused; `allowed_hash` (commit body allowed, database file and log allowed, the same value without the rule is a finding, every other browser channel flags it, the commit address's query and a header on the commit request flag it, audit row, meta table and server output flag it).
- `test_browser_frame_prep_no_secret.py` (4): `full_flow` (two frames in a row on one page, then the label page, a probe run with no place allowed shows the hash in the commit body and the database and nowhere else) and `failure_flows` for a refused chip (no secret is generated at all, then a good chip), a failed read-back then Try again, and a failed registration then Try again.

## Guards proven non-vacuous

- **Page behaviour (batch tests).** Against the 74-12 `app.js`, 8 of the 9 batch tests fail (the one that passes, the page's only editable controls, asserts what the markup already guaranteed). Removing in turn the terminal reset, the note reset and the finished-panel reset from `beginRun` each turned exactly one batch test red.
- **Each scanner channel (negative controls).** A scratch plugin (not committed) made `_search` blind to one channel at a time: for each of the 20 channels exactly that channel's control failed and no other control did.
- **The page broken three ways (acceptance).** Each change made once and reverted: the secret in a `data-*` attribute (`dom attribute: secret-1`), in a console message (`console message: secret-1`) and in the commit request's query (`request url: secret-1 (POST /fleet/prepare/commit)`). Each turned all 4 tests of `test_browser_frame_prep_no_secret.py` red (full flow and the three failure flows), naming the channel and the canary and not the value.

## Gate results (run in this checkout, macOS)

- Plan verify commands: `test-support/test_frame_prep_leak_scan.py companion/browser/test_browser_frame_prep_no_secret.py stub-server/test_pairing_freeze.py`; and the plan's verification set (leak scan, batch, no-secret, flow, `test_access_matrix.py`, `test_measured_fields_freeze.py`, `test_pairing_freeze.py`): 2449 passed.
- All frame-preparation browser files (`batch flow states tracer faults page flasher golden label no_secret`), the leak-scan tests, `test_prepare_page.py`, `test_console_prepare.py`, `test_i18n.py` (383 tests): passed 5 times without load (25 s each), twice more under 8 busy loops, and in two earlier runs described below. `companion/test_suite_guards.py`, `test_render_baseline.py`, `test_page_policy_headers.py`, `test_access_matrix.py`, `scripts/` and the CI shard check: 3116 passed.
- `ruff check .`, `mypy` (85 files), `check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware` (4612 functions, none over 80), `check_comment_history.py check`, `check_spdx_headers.py check`: clean.
- `git diff --quiet c723e6bc -- stub-server firmware server/frame_data` exits 0.

## Not run

- `./scripts/run-all-tests.sh` (coverage floor) and the rest of the suite: about an hour here; the new Python files are in `test-support`, which coverage does not measure, and the edits to `prepare_page.py` are covered by the page tests.
- Real hardware, a real Web Serial prompt and a real cable swap between two frames. No deploy, no push, nothing under `firmware/`, `stub-server/`, `server/frame_data` or Phase 71 to 73 touched.

## Flakiness observed

Three failures occurred, all in earlier-plan browser tests of the page's first load (`test_failures_in_words_and_try_again...[write-fr]`, `test_every_exit_resets_the_chip...[link-drop-in-the-write]`, `test_link_drop_during_the_app_write...`): the page's script had not set its state 60 seconds after `goto` (`[None, '', '']`). They happened in the first run of a batch while the machine's load average was 11 to 16 from other sessions (those runs took 43 to 79 s against 25 s when quiet). Fifteen further runs of the same files (5 full-set, 2 full-set under 8 busy loops, 4 and 6 rounds of the affected tests under 6 and 14 busy loops, one with extra diagnostics in the rig) passed, and the same test set on the 74-12 script passed 4 of 4 under load, so I could not reproduce it or tie it to this plan: the stall is before any new code path runs and the batch tests only use the waits the other files use. It is recorded here as an unexplained, rare stall under heavy external load.

## Decisions made (owner may amend)

- **"Prepare another frame" is offered after a failure only when a frame was being written** (plan, write, read-back, registration failures), next to Try again; for a failure at the release or the port the existing controls already restart the step.
- **After success the Prepare button is hidden**, not left disabled, so the actions row offers one next step.
- **Choosing a port after a finished frame resets the run too**, so nothing depends on the new button being used.
- **The finished panel is dropped by the reset** (the label link stays in the prepared list), as it already was when the next port was chosen.
- **The SHA-256 may be found in the commit request's body, the main database file and the log, not in audit rows or the meta table** (neither holds it today; flagging it there is stricter than "the database").

## Deviations from Plan

**1. [Rule 3 - design] The scanner does not checkpoint the write-ahead log.** The plan says to checkpoint with `PRAGMA wal_checkpoint(TRUNCATE)` and then read both files. A checkpoint moves a value from the log into the main file, so a leak in the log would be reported as one in the file and the negative control for "a log page" could not report exactly that channel. The scanner reads the log and the main file as they are, separately, which finds a value living in either and keeps the channels distinct. The module docstring says so.

**2. [Rule 3 - blocking] `test-support/frame_prep_browser_support.py` edited (not in the plan's file list).** `new_rig_factory` could only sit on an in-process server (`apply_env`); the plan asks for a subprocess one. It gained `seed_state(state_dir, scratch)` and a `files` argument (an in-process server is configured and seeded as before; a subprocess server is started with the setting in its environment and the bytes of `seed_state`).

**3. [Rule 2 - project rule] `.claude/skills/sketch-findings-skypane/references/page-patterns.md`** describes the new button, as the earlier plans did for their page changes. No token changed.

**4. Exposure scan count is 39, not 37.** The plan's `awk ... | wc -l` expectation was measured at `a369e082`; the same command on the base commit `c723e6bc` of this branch prints 39, and with this plan's files it still prints 39 (none of its rows is in a file of this plan). The guard mutation was not re-run.

**5. Channel list.** The plan's "DOM text and attributes" is two channels here (`dom text`, `dom attribute`) so each has its own control, and "server stdout and stderr" is one channel (`server output`) with a control for each stream, because the server writes both to one captured file.

**6. The leak-scan test file is in the browser CI group** (it carries the `browser` marker because its browser controls need Chromium), so its pure-Python controls run there too. `ci_shards.py check` passes.

## Known Stubs

None.

## Threat Flags

None new. T-74-49 (the secret in no channel) and T-74-50 (nothing of one frame in the next) are covered by the full-flow and batch tests; T-74-51 (a scanner that cannot fail) by the per-channel controls, the one-channel-blind runs and the three page breaks above.

## Self-Check: PASSED

Files present (`test-support/frame_prep_leak_scan.py`, `test-support/test_frame_prep_leak_scan.py`, `companion/browser/test_browser_frame_prep_batch.py`, `companion/browser/test_browser_frame_prep_no_secret.py`) and commits f9f7afbd and 9cfbe1d3 are ancestors of HEAD.
