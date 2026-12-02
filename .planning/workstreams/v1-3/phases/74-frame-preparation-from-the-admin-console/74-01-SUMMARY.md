---
phase: 74-frame-preparation-from-the-admin-console
plan: 01
subsystem: companion / vendored flasher library / browser test seam
tags: [esptool-js, web-serial, vendoring, playwright, fake-chip]
status: complete
requirements: [TOOL-01, TOOL-08]
requires: []
provides:
  - vendored esptool-js 0.7.1 served by the companion, byte-pinned and scanned
  - credits and COMPLIANCE.md entry for esptool-js
  - companion/static/frame-prep/flasher.js (connect, writeRegions, verifyRegions, finish)
  - test-support/fake_esp32s3.js and test-support/frame_prep_browser_support.py (fake chip seam)
affects: [74-03, 74-08, 74-12, 74-14]
key-files:
  created:
    - companion/static/vendor/esptool-js/bundle.js
    - companion/static/vendor/esptool-js/LICENSE
    - companion/static/vendor/esptool-js/VENDOR.md
    - companion/static/frame-prep/flasher.js
    - companion/test_vendored_esptool_js.py
    - companion/browser/test_browser_esptool_seam.py
    - test-support/fake_esp32s3.js
    - test-support/frame_prep_browser_support.py
  modified:
    - companion/static_files.py
    - companion/credits.json
    - companion/test_credits_page.py
    - companion/test_compliance_credits.py
    - COMPLIANCE.md
plan_head_before: 4eb0d3669c6db787d8224f093e227908a92b488f
plan_head_after: 8536803a64d6d5dcafba0f8072983b60f0ef6ab5
commits: 4
actuals:
  tokens: 11000      # chars/4 over the added lines, vendored bundle and licence excluded (44321 chars)
  tasks: 3
  commits: 4
---

# Phase 74 Plan 01: Vendored esptool-js and the fake-chip seam Summary

esptool-js 0.7.1 is in the tree byte for byte, served publicly by the companion, credited, pinned and scanned. The real unmodified bundle was driven in headless Chromium against a simulated ESP32-S3 injected as `navigator.serial`: it detects the chip, reads the MAC, uploads the stub, writes five compressed regions, reads each back with equal SHA-256, and a link drop and a flipped read-back byte can both be injected and are both detected, under the unchanged default Content-Security-Policy.

## Commits (branch phase-74-01-vendored-esptool-js, from origin/main 4eb0d366)

| Hash | Message |
|------|---------|
| 098a73c1 | feat(74-01): vendor esptool-js 0.7.1 unmodified and serve it from the companion |
| b5f3a402 | docs(74-01): credit esptool-js on the credits page and in COMPLIANCE.md |
| 80b3a54f | feat(74-01): flasher wrapper, fake ESP32-S3 chip and the browser seam test |
| 8536803a | docs(74-01): name the esptool-js tarball by version, not by package spec |

## Task 1: vendoring (verified independently, not trusting the earlier download)

- Fresh curl download of `esptool-js-0.7.1.tgz` into a new empty dir: SHA-512 integrity `vw1isT5R...VeSA==` equals the plan value and the registry's `dist.integrity`; registry says Apache-2.0, no postinstall script.
- `bundle.js` 315949 bytes, SHA-256 `d6a4b0b7...b1d456`; `LICENSE` 11365 bytes, SHA-256 `1c25f292...a4f3`: both match the plan. Copied unmodified.
- My own scan of the bundle: zero of `eval(`, `new Function`, `Function(`, `XMLHttpRequest`, `fetch(`, `sendBeacon`, `WebAssembly`, `document.write`, `importScripts`, `new Worker`, `Worker(`, `localStorage`, `sessionStorage`, `indexedDB`, `navigator.serial`, `WebSocket`, `postMessage`, `import(`, `import.meta`, `new Blob`, `document.`, `location.`; `navigator.usb` twice (WebUSB transport class, not constructed); one `navigator.clipboard` use inside the trace-copy helper (only runs when tracing is on); the only URL is the pako link in a licence header. VENDOR.md records all of this, including the clipboard mention, which the plan did not list.
- Routes added for `bundle.js`, `LICENSE`, `VENDOR.md` (verbatim, `public, no-cache`), served-bytes pin plus scan test, `VENDOR.md` served as `text/plain` (its bytes are deliberately not pinned).
- RED seen first (404s), then GREEN.

## Task 2: credits

`companion/credits.json` entry (EN and FR, U+2019 apostrophes, Apache-2.0, link), `## esptool-js` section in COMPLIANCE.md (also the intro count and the status table row). Tests: credits listed in both languages; compliance heading present with licence and bundled pako/atob-lite.

## Task 3: flasher wrapper, fake chip, seam test

- `flasher.js`: `Transport(port, false)`, `ESPLoader` with both baud rates 115200 and `debugLogging: false`; `writeFlash` with all three flash parameters `"keep"`, `compress: true`, `eraseAll: false`; SHA-256 read-back verdicts; `finish()` is idempotent and bounded (see deviations).
- `fake_esp32s3.js` models SYNC, GET_SECURITY_INFO, READ_REG/WRITE_REG, MEM_*, the OHAI stub greeting, FLASH_DEFL_* (inflate via `DecompressionStream`), FLASH_*, READ_FLASH with host acks, into an erased flash of configurable size. `window.__fakeChip`: `configure`, `reset`, `prefill`, `dropLinkAfter`, `flipReadback`, `readFlashBase64`, `snapshot` (writes, signals, resets, events).
- Seam test (9 tests, all green, 4 consecutive runs stable, also under `-n 4`): round trip, USB-JTAG ids and reset signals, link drop (write rejects in about 5.3 s, finish returns within the bound), flip detected (only that region mismatches; flash itself still holds the written bytes), no trace leak, trace-detector control, origin and policy, fake never served, flasher served verbatim.
- **Non-vacuity proofs (required by the plan, done once and reverted):** with `new Transport(port, true)` the no-leak test fails (`'CANARY!!' is contained` in the console text, in the hex dump ASCII column); with `debugLogging: true` it fails on `Debug: ...` terminal lines. A permanent control test (`..._sees_the_canary_when_tracing_is_on`) drives the bundle directly with tracing on and asserts the canary does reach the console, so the detector cannot silently go blind.

## Findings worth knowing for later plans

1. **`debugLogging: true` alone does not leak written bytes** in 0.7.1: it adds `Debug: ...` lines to the terminal sink (register reads, block numbers). The byte hex dump comes from `Transport(port, true)`. Both are off; the test asserts both (canary absent and no `Debug:` line).
2. **Unconditional console lines remain** even with tracing off: the library's `Transport.trace()` logs `TRACE ... readLoop exited` and `... Unrecoverable serial port error: ...` regardless of the flag. They carry no data. The no-leak test therefore asserts no `Write ` trace line and no canary, not an empty console.
3. **`after("hard_reset")` in 0.7.1 only sends RTS=false** (`HardReset.reset` is `sleep(100); setRTS(false)`). After the USB-JTAG connect sequence the line state is already DTR=0, RTS=0, so on a USB-Serial/JTAG port this may not restart the chip at all. The fake records exactly what the library sends, and the test asserts that (`{requestToSend: false}` after `finish()`), but whether the real XIAO restarts is a bench-session question. If it does not, `finish()` needs a custom reset sequence (`after("custom_reset", ..., "R1|W100|R0")` style). Flag for the bench plan (74-14).
4. After a lost link the library leaves the writable stream locked; `transport.disconnect()` then never returns. `finish()` bounds each step at 3 s so the page cannot hang; the port itself stays held until unplugged.
5. Sizes written must be multiples of 4 for the recorded `(address, length)` to equal the request (the library pads); the sample regions respect that.

## Deviations from Plan

### Auto-fixed / adaptations

**1. [Rule 3 - Blocking] Existing test pinned the credits list to seven sources**
- `companion/test_credits_page.py::test_shipped_file_lists_the_seven_sources` asserts the exact id list; adding esptool-js required updating it (renamed `..._eight_sources`, list extended). Not a skipped or deleted test; the assertion is stricter-or-equal.

**2. [Rule 2 - Missing critical] `finish()` timeouts**
- A lost link made `finish()` hang forever (locked stream). Added a 3 s bound per step in `flasher.js`; the link-drop test asserts finish returns under 10 s.

**3. [Rule 1 - Bug in my first fake] SPI command register**
- First run failed with "SPI command did not complete in time": the fake must read register `0x60002000` as 0 (command done). Fixed in the fake.

**4. Extra test beyond the plan list**
- The trace-detector control test and the Debug-line assertion (finding 1) were added; `COMPLIANCE.md` intro count changed from Thirteen to Fourteen. `VENDOR.md` is also served (plan lists three files; the plan says "three vendored files ... pinned": the two code/licence files are byte-pinned, `VENDOR.md` is served and content-type checked only).

**5. Small follow-up commit** 8536803a rewrote one COMPLIANCE.md phrase (`esptool-js@0.7.1` to "version 0.7.1") to avoid an email-lookalike for the exposure scanner. The scanner still reports one pre-existing `email-non-noreply` line in COMPLIANCE.md and many in other files, all present on main; not mine.

None of: package installs, deploys, pushes, workflow triggers, serial ports or hardware were touched. No Rule 4 situation.

## What ran green (real arguments)

- `server/.venv/bin/python3 -m pytest companion/test_vendored_esptool_js.py companion/test_access_matrix.py companion/test_compliance_credits.py companion/test_credits_page.py companion/test_suite_guards.py companion/browser/test_browser_esptool_seam.py stub-server/test_measured_fields_freeze.py`: 2518 passed.
- Seam test in a real headless Chromium (Playwright 1.65.2, browsers already installed locally): 9 passed, repeated 3 more times with `-n 4`, no flake.
- `ruff check .`, `mypy` (74 files), `check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware` (4096 functions, none over), `check_comment_history.py check`, `check_spdx_headers.py check`: all exit 0.
- Server venv created as the plan says: `python3 -m venv server/.venv` and `pip install --require-hashes -r server/requirements-dev.txt` (python 3.14.7).

## Full suite: `PYTHON=server/.venv/bin/python3 ./scripts/run-all-tests.sh`

201 failed, 18170 passed, 8 skipped; coverage 96.51% against the 96.0% floor (reached). **None of the failures is caused by this plan:**
- 161 are in `server/` (golden renders, mask headers, pairing image) and `deploy/tests/test_activate.py` (`mv: illegal option -- T`, GNU-only flag) and similar macOS-versus-Linux/raqm environment mismatches (the repo's own notes say mask headers and goldens need python:3.14 + libraqm as in CI).
- 40 in `companion/`: I re-ran exactly those 40 on a detached worktree of origin/main (4eb0d366) with the same venv: 31 fail identically there; the other 9 are load-sensitive browser tests that fail under the full parallel run and pass in isolation on this branch (9 passed). The baseline worktree was removed afterwards.
- No test was skipped, deleted or relaxed to get here. `MIN_EXECUTED` in `scripts/ci_gates.py` (18313) is a minimum; this branch executes more tests, so it was not touched.

## What could not run

- Real hardware, a real Web Serial port, and Chrome's own reset handling (by design; bench plan).
- A clean-green full suite on this macOS machine (pre-existing failures above); CI on Linux is the authority.
- The firmware host tests and drift jobs (not in this plan's scope).

## Known Stubs

None. `frame-prep/flasher.js` is complete for this plan; later plans extend it (checks, retries, wrong-board guard in 74-08). No hard-coded empty values flow to UI.

## Threat Flags

None new. Mitigations T-74-01..04 and T-74-SC implemented as planned: registry integrity compared before copy, served bytes pinned, primitive scan, tracing off with a canary test and a live control, fake hooks only in `test-support/` and a test that no static route serves it.

## Self-Check: PASSED

- Files exist (checked): bundle.js, LICENSE, VENDOR.md, flasher.js, fake_esp32s3.js, frame_prep_browser_support.py, both new test modules.
- Commits 098a73c1, b5f3a402, 80b3a54f, 8536803a are ancestors of HEAD; `git ls-files --error-unmatch` on the three vendored files exits 0; `git status` clean.
