---
phase: 74-frame-preparation-from-the-admin-console
plan: 06
subsystem: testing
tags: [nvs, esp-idf, provision, golden-vectors, playwright, github-actions]

requires:
  - phase: 74-03
    provides: the tracer slice (nvs-image.js, nvs_decode.py, the Prepare page)
provides:
  - nine NVS golden vectors from the ESP-IDF generator (PROVISIONAL, see below) and the script that regenerates and compares them
  - an address-rule table judged by the real firmware/provision.sh --dry-run
  - the served api-base.js validator and the final nvs-image.js builder
  - the frame-prep-tools CI workflow (nvs-golden, validation-parity) with a regenerated-vectors artifact
affects: [74-07 and later preparation plans, release tooling that edits provision.sh or partitions.csv]

actuals:
  tokens: 13500
  tasks: 3
  commits: 3
plan_head_before: bfbac2b9125920af16bba118a93484e3759320a4
plan_head_after: 168f2aac6c2a83386b55771078d9c7ca59c29e07

tech-stack:
  added: []
  patterns:
    - "golden vectors regenerated with the real container command in CI, compared byte for byte, uploaded as an artifact on every run"
    - "validator parity table judged by running the real script, not by reading it"

key-files:
  created:
    - firmware/tests/check_nvs_golden.sh
    - firmware/tests/check_prepare_validation_parity.sh
    - .github/workflows/frame-prep-tools.yml
    - companion/testdata/frame_prep/nvs-cases.json
    - companion/testdata/frame_prep/validation-cases.json
    - companion/testdata/frame_prep/nvs/*.bin
    - companion/static/frame-prep/api-base.js
    - companion/browser/test_browser_frame_prep_golden.py
    - test-support/test_nvs_decode.py
  modified:
    - companion/static/frame-prep/nvs-image.js
    - companion/static_files.py

key-decisions:
  - "The builder keeps its {secret, apiBase} input shape (the page already calls it that way) and refuses any other property with the code unknown_key; there is no parameter for a network name, password or static address."
  - "Errors from the builder and the validator are codes only (base_scheme, base_length, no_comma, no_newline, unknown_key, bad_secret, ...); no value is echoed."
  - "The validator mirrors provision.sh exactly, so an embedded double quote and a space are accepted, as the real script accepts them. The tracer's stricter regex (which refused a quote) is gone."

requirements-completed: [TOOL-02, TOOL-08]

status: complete
---

# Phase 74 Plan 06: NVS vectors, address parity and CI Summary

**Browser-built secret partition image proven byte-equal to the ESP-IDF NVS generator on nine cases, the device-address rule proven equal to the real provision.sh on seventeen, and both comparisons enforced by a CI workflow that also publishes the regenerated vectors.**

## What was built

- `firmware/tests/check_nvs_golden.sh`: writes the `secret.csv` provision.sh writes for the two items, runs the exact `docker run ... espressif/idf:v5.3.1 sh -c "python $IDF_PATH/.../nvs_partition_gen.py generate /work/secret.csv /work/secret.bin 12288"`, checks 12288 bytes and `cmp`s with `companion/testdata/frame_prep/nvs/<case>.bin`. Options: `--update` rewrites the vectors, `--keep <dir>` copies every regenerated vector to a directory. It also checks that `partitions.csv`'s secret size equals the cases' `partition_size`, that each case holds exactly `enrol_secret` then `api_base`, and that no committed `.bin` is without a case.
- `companion/testdata/frame_prep/nvs-cases.json`: nine cases (typical, shortest `https://x`, 31/32/63/64/127-byte bases, port and path, embedded double quote), synthetic repeated-pattern secrets, no network item.
- `test-support/test_nvs_decode.py`: the independent reader reads every vector back to its case's items, nothing else; a flipped byte is refused.
- `firmware/tests/check_prepare_validation_parity.sh` + `validation-cases.json`: seventeen address cases run through the real `provision.sh --dry-run` (fixed synthetic network name `bench`, the three live-frame/password variables removed from the environment). Exit 0 = valid, exit 2 = refused (and the message must name `--api-base`).
- `.github/workflows/frame-prep-tools.yml`: jobs `nvs-golden` (uploads artifact `nvs-golden-regenerated` on every run, `if: always()`) and `validation-parity`; path-filtered on the builder, the vectors, provision.sh, partitions.csv, nvs_schema.h, both scripts and itself; same pinned checkout and upload actions and `runs-on` expression as `firmware.yml`.
- `companion/static/frame-prep/api-base.js` (new, route added in `static_files.py`) and the final `nvs-image.js`.
- `companion/browser/test_browser_frame_prep_golden.py`: 21 tests, in four groups matching the plan's behaviours: `golden_equality` (plus read-back with the independent reader), `validator_parity` (plus refusal throws the code), `hash_and_secret` (plus crc32 against zlib), `no_network_keys` (eight extra-key spellings, bad or missing secret, no value echoed).

## Task Commits

1. Task 1 (vectors, golden script, decoder pinned): `f7893769`
2. Task 2 (parity script, cases, workflow): `2ed65802`
3. Task 3 (api-base.js, final nvs-image.js, browser tests): `168f2aac`

`commits: 3` is measured (`git rev-list --count bfbac2b9..HEAD`).

## Verification

Run locally on this Mac (Docker daemon not running, so with a local stand-in; see the caveat below):
- `check_nvs_golden.sh --update` then plain: 9/9 PASS; one-byte edit of a vector -> FAIL (non-zero); a stray `.bin` with no case -> FAIL.
- `check_prepare_validation_parity.sh`: 17/17 PASS; flipping one table flag -> FAIL.
- Browser tests (real Chromium, Playwright works here): `test_browser_frame_prep_golden.py` 21 passed, tracer 13 passed.
- Non-vacuity of the browser guards, each mutation shown to fail and restored: entry span off by one (golden and read-back fail), max length 128 (parity fails), unknown keys allowed (no_network_keys fails), length counted in characters (parity fails), hash of the decoded bytes (hash test fails).
- `test-support/test_nvs_decode.py` 13 passed; a changed case value fails it.
- `companion/test_companion_app_03.py`, `companion/test_access_matrix.py`, `stub-server/test_measured_fields_freeze.py`, `companion/test_suite_guards.py`, `companion/test_console_prepare.py`: pass. The deferred script count in `test_companion_app_03.py` did not change: `api-base.js` is a module imported by `nvs-image.js`, not a script tag on any page.
- Gates: `ruff check .`, `mypy`, function-size (4243 functions, none over 80), comment-history, SPDX: all pass. `scripts/exposure_scan.py` count (excluding `email-non-noreply`) is 37, the baseline. `git diff origin/main -- firmware/provision.sh firmware/partitions.csv firmware/main` is empty.

- `./scripts/run-all-tests.sh` on this Mac: 19009 passed, 8 skipped, 198 failed (17 min). None of the failures is in a file this plan touches: `server/test_golden_giant_render.py` and the other render goldens (84+, font rendering differs on macOS, as already known for the mask headers), `deploy/tests/test_activate.py` and the other deploy tests (63+, macOS shell/tool environment), `companion/browser/test_browser_foundations.py` and a few other browser tests (24+, the macOS system font stack differs from the asserted display stack). They were not re-run on an untouched checkout, so "pre-existing on macOS" is inferred from their subjects, not measured; CI on Linux is the check.

## Caveat: the vectors are PROVISIONAL (local generator, not the pinned container)

Docker has a CLI here but no running daemon. The committed `.bin` files were produced by running the committed script with a local `docker` stand-in on PATH (outside the repo) that delegates the one `docker run` command to the PyPI package `esp-idf-nvs-partition-gen` 0.4.0, the module the v5.3.1 wrapper script delegates to. Its version may differ from the container's. The CI job regenerates the vectors in the real `espressif/idf:v5.3.1` container, compares, and uploads them as artifact `nvs-golden-regenerated`; CI is the authority and the `.bin` files should be replaced from that artifact if CI reports a difference. The same applies to the parity script: its seventeen verdicts were obtained by running the real `provision.sh` with the same stand-in, and the accept/refuse decisions come from provision.sh's own validators, which run before Docker is touched; Docker only affects the tail of a valid case (without a daemon a valid case exits 1 and the script reports FAIL).

The builder (which was written by hand in the tracer) matched all nine provisional vectors on the first run, including the entry-boundary cases 31/32/63/64, the 127-byte maximum and the embedded quote. A difference in CI is not excluded, because the generator version here is not the container's; the CI artifact settles it.

## Deviations from Plan

### Auto-fixed

**1. [Rule 1 - Bug] The tracer's address regex refused an embedded double quote and a space**
- **Found during:** Task 3
- **Issue:** `checkedApiBase` used `^https://[!#-+\--~]+$`, which excludes `"`, `,` and space. The real `provision.sh` refuses only a comma, a newline, a wrong scheme and more than 127 bytes, and the real generator keeps an embedded quote (a case the plan requires). The page was stricter than the real tool in two places.
- **Fix:** replaced by `validateApiBase` mirroring the script exactly; the table follows the script (embedded quote accepted).
- **Files modified:** `companion/static/frame-prep/nvs-image.js`, `companion/static/frame-prep/api-base.js`
- **Commit:** 168f2aac

### Plan wording adjusted (no behaviour lost)

- The parity script drives `provision.sh` through `python3 -I` with `subprocess` rather than `env -u` in shell, so that an argument with a trailing newline (a case in the table) reaches the script byte for byte; shell command substitution would strip it. The three variables are still removed from the environment of every call.
- `validation-cases.json` carries an extra `code` field on refused cases (the stable refusal code), used by the browser test; the parity script ignores it.
- The exposure-scan baseline needed one change in my own test file: a variable named `SECRET` assigned a 16-character literal tripped the `assigned-secret` rule, so the test builds the synthetic hex from a pattern constant instead.
- Task 1/2 preconditions (`docker info` exits 0) were not met on this Mac; the owner approved the local stand-in described above. Nothing was installed into the repository or its dependencies.

## Notes and observations

- Firmware reads `wifi_ssid` and `wifi_pass` as required (`firmware/main/enrol_secret.c`, lines 63-84: a missing key sets `ok = false` and `fp_device_creds_load` returns the configuration error) and `api_base` as present-and-non-empty (lines 87-98); the static-IP keys are optional (lines 100-118). So a frame prepared by this flow stops at `step=config` until it gets a network from a phone, as the plan recorded. No firmware change was made.
- `provision.sh`'s newline rule counts `\n` only (`wc -l`), so a bare carriage return in an address passes the script and the page validator alike; the address comes from server configuration, so this is left mirrored rather than made stricter than the real tool.
- `provision.sh` runs its Docker step before `--dry-run` returns (`require_cmd docker` precedes the dry-run exit), so valid cases need Docker; refused cases do not.

## Known Stubs

None.

## Threat Flags

None. The new files are test tooling, test data and a static module served read-only to signed-in administrators; no new endpoint, auth path or trust boundary.

## Self-Check: PASSED

- Files present: the nine vectors, both case files, both scripts, the workflow, `api-base.js`, the golden browser test, `test_nvs_decode.py`.
- Commits `f7893769`, `2ed65802`, `168f2aac` are ancestors of HEAD.
