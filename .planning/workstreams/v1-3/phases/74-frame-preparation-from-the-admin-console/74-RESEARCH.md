# Phase 74: Frame Preparation from the Admin Console - Research

**Researched:** 2026-12-02
**Domain:** Browser-side USB flashing (Web Serial + esptool-js), NVS partition image generation in JS, transactional frame registration in the companion, first-contact status, printable label
**Confidence:** HIGH on the NVS format and the server design (both exercised this session); MEDIUM on real-hardware behaviour of Web Serial against the XIAO ESP32-S3 USB-Serial/JTAG (not testable without hardware; see Open Questions and the hardware-only list)

## Summary

**Verdict on D-01/D-03: feasible and safe enough, no blocker found.** Three pieces were proven in this session instead of assumed. (1) The vendored candidate, esptool-js 0.7.1 (Apache-2.0, official Espressif package), ships a single self-contained ES module (`bundle.js`, 315 949 bytes) with no `eval`, no `new Function`, no `WebAssembly`, no `fetch`, no worker and no storage use, so the existing companion CSP (`script-src 'self'`) already admits it with **no policy change**. (2) The real esptool-js bundle was run, unmodified, against a fake ESP32-S3 serial port written for this research: it detected the chip, read the MAC, uploaded the stub, wrote the four published release files plus a 12 288-byte secret image with compression, and read every region back with a matching SHA-256; a link drop mid-write and a corrupted read-back were both detected. That makes the "fake serial port seam that exercises the real protocol logic" a proven design, not a proposal. (3) A 75-line JavaScript NVS builder produced output **byte-identical** to the real ESP-IDF generator (`esp_idf_nvs_partition_gen`, the module that IDF v5.3.1's `nvs_partition_gen.py` wrapper calls) on 124 vectors, including multi-entry strings, an empty password, UTF-8, leading/trailing spaces and maximum-length values.

What is **not** feasible as the context assumes: (a) the server cannot serve the four files today, because the deploy download step only fetches the app image pairs (`scripts/fw_release_assets.py`) and the registry stores only the app image; the bootloader, partition table and `ota_data_initial` are published on every release since fw-v1.0.4 but never imported. (b) A frame prepared **without Wi-Fi** (D-09 default) cannot reach the server with the current firmware: `fp_device_creds_load` returns `FP_ERR_CONFIG` when `wifi_ssid` is missing, and the wake ends at `step=config`; so "first contact" (TOOL-04, D-13) can only be observed in Phase 74 for frames that were given Wi-Fi in the optional bench field, until Phase 76 ships setup mode. (c) The owner's note "Firefox has no Web Serial" is out of date: Firefox 151 desktop ships it (see State of the Art). This widens, not narrows, D-01.

**Primary recommendation:** Build the flow as five independent layers, each testable alone: (1) a registry extension that imports and serves the four-file "frame set" per hardware type from the published release; (2) a transactional server operation `prepare_frame` with a check step (read-only verdict) and a commit step (after verified flash), both admin-only, CSRF-protected and audited; (3) a vendored esptool-js plus a thin flasher module with an injectable port; (4) a JS NVS builder pinned by golden vectors generated with the real IDF command; (5) the guided page. Register **after** the verified flash, never before; hold the secret only in a JS closure; keep pack identity in `fleet.db`'s existing `meta` table so no schema step is added.

## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Flash from the browser with Web Serial. Chromium-family desktop browsers only (Chrome, Edge, Brave, Arc, Opera); Safari and Firefox have no Web Serial and get a clear "use a Chromium browser" message. The owner has Chromium on the preparation machine. No local helper program in this phase. — **Reversibility:** costly — the flow, its tests and its docs are built around it.
- **D-02:** The flow needs JavaScript; the rest of the companion keeps working with scripts blocked. The flasher library is vendored and served by the companion itself (no CDN, no third-party request).
- **D-03:** The research must still prove D-01 is feasible and safe (Web Serial permission and chip detection, esptool-js write/verify, the CSP, the server's lack of USB, Docker and signing key). If it is not feasible, stop and ask the owner for the fallback that keeps the flow in the console.
- **D-04:** Only published, signed releases: the bootloader, partition table, ota_data_initial and signed app image of a release already imported into the registry for that hardware type. The server serves them; the browser checks each SHA-256 before writing and reads back after. No local build, no signing key, no file upload of local images, no bench-image path in the console. — **Reversibility:** costly — the release import must keep the extra three files.
- **D-05:** The enrolment secret is generated in the browser, built into the secret NVS partition image in the browser, written to the frame, and never leaves the browser. Only its SHA-256 goes to the server (register-pending). Nothing secret in logs, the repository, URLs or stored page state. A search of server logs, browser-to-server traffic and the repository after a preparation finds no secret.
- **D-06:** The registration is transactional: the server record is created only after a verified flash and provision (or created pending and removed on failure, as the research decides); a failed flash leaves no registered or half-registered device.
- **D-07:** The live-frame guards of `firmware/provision.sh` and `firmware/flash-second.sh` move into the flow and are never weakened: refuse the live frame's MAC, refuse a MAC already registered unless the administrator explicitly chooses replacement, and make the administrator type back the MAC shown from the chip before anything is written. The refusal is enforced on the server too, not only in the page.
- **D-08:** Several frames in a row: each confirmed by its MAC, nothing carried over from one frame to the next (fresh secret each time).
- **D-09:** By default no Wi-Fi is written (the frame is ready for Phase 76 setup). An optional Wi-Fi field in the page is kept in browser memory only, written to the frame, and never sent to the server, for the owner's own bench frames. Credential validation mirrors `provision.sh` and the firmware's creds rules.
- **D-10:** No frame is given to anyone without Phase 76, so the first network of a delivered frame comes from the setup mode.
- **D-11:** The label is a simple printable page of the console: stable id, hardware type, QR to the pairing page, small-label print layout. No secret, no pairing code. No file download, no printer integration. The identity shown on the frame's own screen at reception belongs to Phases 76 and 77. — **Reversibility:** reversible.
- **D-12:** Recorded automatically per frame from its hardware type (13.3-inch: 10,000 mAh pack; 7.3-inch: 3,000 mAh pack) with the preparation date. Nothing typed by hand by default; an optional note/lot field for a pack that differs from the standard one.
- **D-13:** The console shows whether the frame has reached the server for the first time (waiting, seen, not yet), reading the existing first-seen state; the page updates by polling.

### Claude's Discretion

Page layout and step wording within the design system (`sketch-findings-skypane`), the NVS image builder's implementation, how the browser-to-server contract is shaped, the plan split into small PRs.

### Deferred Ideas (OUT OF SCOPE)

- Local helper program for non-Chromium browsers.
- Label file export and direct label-printer support.
- On-screen identity at reception (Phases 76 and 77).

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TOOL-01 | Admin picks hardware type and release; one guided flow flashes over USB, provisions, registers | Q1 (esptool-js flow proven against a fake chip), Q3 (frame-set registry), Q4 (check/commit contract) |
| TOOL-02 | Secret generated and written without ever being stored in clear on server/repo/logs; server keeps only hash | Q2 (browser NVS builder, byte-exact), Q4 (leak surfaces and canary test), Pitfalls 1, 3, 9 |
| TOOL-03 | Flow refuses the live frame and a registered MAC unless replacement is explicit; transactional | Q4 (verdict table, register-after-verify, server-side live detection) |
| TOOL-04 | Console shows whether the frame reached the server for the first time | Q5 (pending row `last_seen_at`/token states, status route); Wi-Fi caveat (Summary, Open Question 3) |
| TOOL-05 | Identity label with stable id, type, QR to pairing; no secret, no pairing code | Q6 (server-rendered SVG QR via vendored qrcodegen, print CSS) |
| TOOL-06 | Several frames in a row, each confirmed by MAC | Q4 (typed-back MAC, per-frame state reset), Architecture Pattern 5 |
| TOOL-07 | Battery pack identity recorded per frame | Q7 (hardware profile constant + `meta` snapshot) |
| TOOL-08 | Tests exercise real commands and real browser-to-server contract | Q2 (real `nvs_partition_gen.py` command in the pinned container), Q8 (real esptool-js against a fake port, real HTTP contract), Validation Architecture |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Extracted from `.claude/CLAUDE.md` (project instructions); the planner must verify compliance:

- English for code, identifiers, comments, docstrings, docs and commit messages; the companion UI is bilingual (English and French strings in `companion/i18n_fr/`, every user-facing literal).
- Comments say what and why (invariants, security invariants, units, spec pointers); **no plan, ticket, decision, review or phase IDs in comments** (`scripts/check_comment_history.py check` enforces it in CI). This applies to every JS file, test and doc string added.
- Server stack is stdlib + Pillow + requests only (`server/requirements.txt`, hash-locked). No new pip dependency in production: vendor single files instead.
- Companion is a stdlib `ThreadingHTTPServer` with default-deny route table (`companion/routes.py`) and an access-matrix completeness test.
- Tests: pytest (+ xdist, cov), `pytest-socket` non-loopback guard, Playwright browser tests (a missing browser fails CI), behaviour-over-source rule (tests assert served HTML/CSS/JS or a browser, never source text or `.planning/`; `companion/test_suite_guards.py` enforces it), ruff, mypy (module list in `pyproject.toml`), function-size gate (max 80 lines, `scripts/check_function_size.py`), coverage gate at the measured floor.
- Work starts through a GSD command; no direct repo edits outside a GSD workflow.
- Public repository: no hostnames, MACs, secrets or personal data in committed artifacts (hardware logs use placeholders such as `<device-mac>`).
- Phase 47.1 coordination (`ROADMAP.md`): no change to the live frame's poll responses, offers, cadence, stored telemetry or battery history; `stub-server/test_phase47_freeze.py` and every golden hash stay green; a deploy before the gate must run the previous release correctly on post-migration state (forward-only, expand-only).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| USB access, chip reset, flash write, read-back | Browser (Web Serial + esptool-js) | — | The server has no USB, Docker or key; only the administrator's machine can reach the port |
| Secret generation and NVS image build | Browser (WebCrypto + JS builder) | — | D-05: the secret must never leave the browser |
| Published release bytes (four files, SHA-256, offsets) | API / Backend (registry) | Browser (verifies SHA-256 before and after) | Registry owns what was published; the browser is the last verifier |
| Live-frame and duplicate-MAC refusal | API / Backend | Browser (pre-check, typed-back MAC) | D-07: server-side enforcement is authoritative; the page is convenience |
| Registration (pending row, audit, pack snapshot) | Database / Storage (`fleet.db`, one transaction) | API / Backend | One `BEGIN IMMEDIATE` transaction via `fleet_ops` |
| First-contact state | Database / Storage (`pending_devices`) | API / Backend (status route), Browser (polling) | State is written by the device server on enrolment and first poll |
| Label (QR, id, type) | Frontend Server (server-rendered HTML + inline SVG) | Browser (print CSS) | Works without JavaScript; QR generated in Python |
| Pack identity default | API / Backend (hardware profile constant) | Database / Storage (`meta` snapshot per MAC) | D-12: derived from type, snapshotted at preparation |
| Release/hardware picker | Frontend Server (rendered from registry) | — | Lists only real, non-bench releases that have a complete frame set |

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| esptool-js | 0.7.1 (published 2026-11-02, Apache-2.0, maintainers Espressif) | ROM/stub protocol, flash write, read, reset sequences, USB-JTAG reset | The only maintained browser implementation of esptool; used as `bundle.js` single ES module [VERIFIED: npm view esptool-js + tarball inspected this session] |
| Web Serial API | browser built-in | Port permission (`navigator.serial.requestPort`), streams, control signals | Required by D-01; secure context only (HTTPS in production) [CITED: developer.mozilla.org/en-US/docs/Web/API/Web_Serial_API] |
| WebCrypto (`crypto.getRandomValues`, `crypto.subtle.digest`) | browser built-in | 32 random bytes → 64 hex secret; SHA-256 of secret and of files | Standard, secure-context API; no JS crypto library to vendor |
| qrcodegen (Python) | 1.8.0 (MIT, Project Nayuki), vendored as one stdlib-only file | Server-side QR for the label | Production is stdlib-only; single-file library, ran under Python 3.14.7 this session |
| ESP-IDF NVS generator | `esp_idf_nvs_partition_gen` 0.4.0 (pip) / container `espressif/idf:v5.3.1` | **Reference only**: golden vectors and the CI drift guard | The exact tool `firmware/provision.sh` runs today; never shipped |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pako 2.x, atob-lite 2.x | bundled inside esptool-js `bundle.js` | zlib deflate for compressed writes; base64 for the stub | Not installed separately; their licences (MIT and Zlib; MIT) ship with the vendored directory |
| pytest-playwright (already in CI) | existing | Runs JS logic and the page in the real Chromium | Golden NVS test, fake-chip protocol tests, page E2E |
| Fake serial port + fake ESP32-S3 chip | new, `test-support/` JS, never served | Drives real esptool-js without hardware | Protocol and failure-injection tests |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Own NVS builder in JS | Compile the IDF generator to WASM/Pyodide | Hundreds of kB of third-party runtime for a 75-line format; the golden vectors already pin byte equality |
| Read-back by SHA-256 (`readFlash`) | `calculateMD5Hash` + on-chip `SPI_FLASH_MD5` | MD5 is not in WebCrypto; needs an extra implementation. Read-back costs transfer time but verifies the real bytes and reuses SHA-256 |
| JS-side RSA-PSS signature verification | Modulus-only check of the signature block | Modulus check is cheap and mirrors the server's own policy (`server/firmware/image.py`); full verification is Open Question 8 |
| Pending-then-rollback registration | Register-after-verify | Rollback would, for a replacement, overwrite the live hash before the flash succeeded; register-after-verify has no such window (Q4) |
| New `fleet.db` table for pack identity | `meta` row per MAC | A schema step makes the previous release refuse the file (`FleetDbTooNew`); `meta` needs no step (Q7) |

**Installation / vendoring (no package manager, same as Leaflet):**

```bash
# in an empty scratch directory, never inside the repo
npm pack esptool-js@0.7.1           # tarball only; nothing is installed or run
tar xzf esptool-js-0.7.1.tgz
# copy package/bundle.js and package/LICENSE unmodified into
#   companion/static/vendor/esptool-js/
# record sizes and SHA-256 in a VENDOR.md next to them (precedent: companion/static/vendor/leaflet/VENDOR.md)
```

**Version verification (this session):** `npm view esptool-js version` → `0.7.1`; `license` → `Apache-2.0`; `dependencies` → `{ pako: '^2.1.0', 'atob-lite': '^2.0.0' }`; `scripts.postinstall` → empty; registry integrity `sha512-vw1isT5ROHgpRmMG3y6B81dceeZ7O1WhF1x05qFbAlH8N0N/pOQqODzJLA+36lCbOXCw06iA4CWctyrQQ7VeSA==`. Extracted `bundle.js`: 315 949 bytes, SHA-256 `d6a4b0b7c9b747a7370cfa976164a962f56332d5faa7c3b45cdb95a2a8b1d456`; `LICENSE`: 11 365 bytes, SHA-256 `1c25f29242785d63e9adb0be7fdc137551dfbbc0756b622fcd26d9cd7de3a4f3` [VERIFIED: tarball inspected this session]. qrcodegen 1.8.0 `qrcodegen.py`: 909 lines, SHA-256 `b089855caf16185c61421ea4927c1b213cf9468940d71fa8ab11ef83662dcc84`, imports `collections, itertools, re, typing` only [VERIFIED: wheel inspected this session].

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| esptool-js | npm | versions since 2022; 0.7.1 published 2026-11-02 | 86 284/wk | github.com/espressif/esptool-js | OK | Approved (vendored tarball, not installed) |
| pako | npm (bundled in esptool-js) | years | 188 314 096/wk | github.com/nodeca/pako | OK | Approved (transitive, inside the bundle) |
| atob-lite | npm (bundled in esptool-js) | 2017 | 800 647/wk | github.com/hughsk/atob-lite | OK | Approved (transitive, inside the bundle) |
| qrcodegen | PyPI | 1.8.0 published 2022-04-17 | unknown (registry gives none) | nayuki.io (Project Nayuki) | SUS (reason: `unknown-downloads`) | Flagged: `qrcodegen` [WARNING: flagged as suspicious — verify before using.] The planner must add a `checkpoint:human-verify` before vendoring: compare the file hash above with the wheel downloaded by hand and with the upstream repository file. Vendored as one file, never pip-installed in production. |
| esp-idf-nvs-partition-gen | PyPI | latest version published 2026-11-24 | unknown | github.com/espressif/esp-idf-nvs-partition-gen | SUS (reasons: `too-new`, `unknown-downloads`) | **Not a runtime dependency.** Named in ESP-IDF v5.3.1's own `tools/requirements/requirements.core.txt` (line `esp-idf-nvs-partition-gen`, fetched from the tag). Used here only in a throwaway virtualenv for the golden vectors; CI uses the pinned `espressif/idf:v5.3.1` container, so nothing is installed. |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** `qrcodegen` (vendoring checkpoint), `esp-idf-nvs-partition-gen` (reference tool only; CI path is the container).

`npm view esptool-js scripts.postinstall` returned nothing: no install script. Cross-ecosystem check: each name was confirmed on its own registry (npm for esptool-js/pako/atob-lite, PyPI for qrcodegen/esp-idf-nvs-partition-gen); the PyPI names come from official sources (IDF requirements file; Nayuki's project page), so they are not WebSearch-only names.

## Architecture Patterns

### System Architecture Diagram

```
 Administrator's machine (Chromium)                              VPS (companion + device server)
 ───────────────────────────────────                             ───────────────────────────────
  GET /fleet/prepare (admin session) ───────────────────────────► page + picker (types, releases with a frame set)
  (no JS: noscript notice, label pages still work)
          │
  [1] pick hardware type + release
          │   GET manifest (type, tag) ──────────────────────────► registry: offsets, sizes, SHA-256 of 4 files
          │   GET files/<sha256>.bin x4 ─────────────────────────► content-addressed bytes (admin only)
          │   browser: SHA-256 of every file == manifest, signature-block modulus == pinned key
          ▼
  [2] requestPort() (user gesture) ──► USB-Serial/JTAG (ROM loader via reset sequence)
          │   ESPLoader.main(): detect S3, stub, flash id;  chip.readMac()  (nothing written yet)
          ▼
  [3] POST check {mac,type} ───────────────────────────────────► verdict: new | pending | registered | LIVE | retired
          │                                                       (read-only; live = devices.state_path '.' or live_frame_macs.json)
          │   LIVE or retired => refuse, hard-reset chip, stop
          ▼
  [4] admin types the MAC back (page compares with chip MAC); "replace" is a separate explicit tick
          ▼
  [5] secret = 32 random bytes -> 64 hex          (module-scope variable only)
      nvs image = build(secret [+ wifi] + api_base)  (12 288 bytes)
      writeFlash: bootloader 0x0, table 0x8000, otadata 0xf000, app 0x20000, secret 0x13000
      [+ erase main nvs 0x9000..0xf000 for a new frame]
      readFlash each region -> SHA-256 == expected     <-- any mismatch/exception: STOP, nothing registered
          ▼
  [6] POST commit {mac,type,release,sha256(secret),replace,note} ► BEGIN IMMEDIATE: re-check verdict,
          │                                                       register_pending | replace secret,
          │                                                       meta frame_prep:<mac>, audit frame.prepare, COMMIT
          ▼
  [7] chip.after(hard_reset); drop secret and Wi-Fi from memory
          ▼
  [8] poll GET status/<pending id> every ~5 s  ◄──────────────── pending_devices: token (enrolled), last_seen_at (seen), fw_version
          ▼
  [9] label page (server-rendered, inline SVG QR, @media print)
```

### Recommended Project Structure

```
companion/static/vendor/esptool-js/     # bundle.js + LICENSE + VENDOR.md (byte-pinned, like leaflet/)
companion/static/frame-prep/            # our own ES modules, served unminified (subdirectory)
├── nvs-image.js        # CRC32 + NVS v2 single-page builder, no DOM
├── credentials.js      # validators mirroring provision.sh and creds.c
├── flasher.js          # thin wrapper over esptool-js; takes an injectable port
├── plan.js             # manifest -> write plan, SHA-256 checks, signature-block modulus check
└── app.js              # page state machine, DOM, fetch calls
companion/static/frame-prep-boot.js     # classic script: dynamic import("/static/frame-prep/app.js")
companion/console/prepare.py            # routes: page, manifest, files, check, commit, status, label
companion/pages/prepare_page.py         # server-rendered page and label
companion/i18n_fr/admin_prepare.py      # French strings
server/firmware/frame_set.py            # import + read of the four-file set per (tag, type)
server/fleet_ops.py                     # + prepare_check / prepare_commit (one transaction)
server/hardware.py                      # + pack profile constant per type
test-support/fake_esp32s3.js            # fake chip + fake SerialPort (injected by Playwright, never served)
companion/testdata/frame_prep/          # golden NVS vectors (inputs + .bin from the real tool)
server/vendor_qrcodegen/ (or similar)   # one vendored file + VENDOR.md
```

### Pattern 1: Register after verify (transactional by ordering)

**What:** The server holds no record until the browser has written and read back every region. Order: connect, read MAC, `check` (read-only), typed confirm, write, read-back verify, `commit`. A failure at any step before `commit` leaves the server untouched; a failure of `commit` leaves a frame with a fresh secret and no record, which a rerun with a new secret repairs. **When to use:** always. **Why not pending-then-rollback:** for a *replacement* the hash on the server is overwritten before the chip carries the matching secret, so a flash failure strands the frame that previously worked; for a new frame the rollback would need a delete that can itself fail. The window left by register-after-verify (flash done, commit not yet) harms only the frame being prepared.

### Pattern 2: Injectable port (the fake-serial seam)

**What:** `flasher.js` receives a `SerialPort`-shaped object (`getInfo`, `open`, `close`, `readable`, `writable`, `setSignals`). Production passes the object from `navigator.serial.requestPort()`; tests pass a fake chip. esptool-js's `Transport` takes whatever it is given and never calls `navigator.serial` itself (bundle contains zero occurrences of `navigator.serial`). **Proven this session** (see Q8 and Code Examples).

### Pattern 3: One verdict function, two callers

**What:** `fleet_ops.prepare_verdict(conn, mac, hardware_type)` computes `new | pending | registered | live | retired | unknown_type`; `check` returns it, and `commit` recomputes it inside the write transaction and refuses when the caller's `replace` flag does not match. The page's refusal is a convenience; the commit is authoritative (D-07).

### Pattern 4: Manifest-driven offsets

**What:** The server derives every offset from the published partition table at import time and serves a manifest; the JS never hard-codes `0x13000`. This mirrors `provision.sh`, which parses `partitions.csv` instead of hard-coding (lines 386-423) so it cannot drift from the flashed image.

### Pattern 5: No state between frames

**What:** Each frame run constructs a new context object (secret, image, Wi-Fi, MAC, port) and drops it on completion, failure or "next frame". The Web Serial permission is the only thing reused. A test asserts that two consecutive runs produce different secrets and that the second run's requests carry no value from the first.

### Anti-Patterns to Avoid

- **Registering before the flash** (breaks D-06 for replacement; see Pattern 1).
- **`debugLogging: true` or `new Transport(port, true)` in production**: esptool-js then hex-dumps every written byte, including the secret image, to the terminal sink (`lib/webserial.js` write path logs `Write N bytes: <hex>` when tracing).
- **Putting the secret, image or Wi-Fi password in the DOM** (hidden inputs, `data-*`, `value` attributes), in `sessionStorage`, `localStorage`, history state, cookies or a URL.
- **Hard-coding offsets in JS** or reading `flasher_args.json` (it is not published).
- **A second CSP or `unsafe-eval`/`wasm-unsafe-eval`**: not needed, and `test_page_policy_headers.py` pins the policy pair.
- **Putting the MAC in a query string**: the companion's Caddy block logs the request URI to journald (only `code`, `state`, `error_description` are filtered); use POST bodies and an opaque pending id in paths.

## Findings by Research Question

### Q1. esptool-js over Web Serial: feasibility and safety

- **Licence, version, vendoring.** esptool-js 0.7.1, Apache-2.0, `files: ["lib","bundle.js"]`, `"type": "module"`, dependencies `atob-lite` and `pako` (both bundled). Vendor `bundle.js` + `LICENSE` byte-for-byte under `companion/static/vendor/esptool-js/`, following the Leaflet precedent exactly: a `VENDOR.md` with upstream, tarball source, sizes, SHA-256, scan result and upgrade note, plus a test that pins the served bytes and repeats the scan. Apache-2.0 code inside an AGPL-3.0-only service is a one-way-compatible combination [ASSUMED: owner may want a one-line confirmation]; the repo already mixes Apache-2.0 (`firmware/`, `stub-server/byos_server.py`) and AGPL. Add credits entries beside the Leaflet one (`companion/credits.json`, `companion/test_compliance_credits.py`) for esptool-js, and the bundled pako (MIT AND Zlib) and atob-lite (MIT).
- **Bundle scan (this session, on `bundle.js`):** counts of `eval(` 0, `new Function` 0, `XMLHttpRequest` 0, `fetch(` 0, `sendBeacon` 0, `WebAssembly` 0, `document.write` 0, `importScripts` 0, `new Worker` 0, `localStorage` 0, `sessionStorage` 0, `indexedDB` 0, `navigator.serial` 0; `navigator.usb` 2 (a WebUSB transport class that is never constructed by our code). It is an ES module ending in `export{... ESPLoader ... Transport ... UsbJtagSerialReset ...}`.
- **CSP.** `companion/page_policy.py:17-21`: `"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; form-action 'self'; frame-ancestors 'none'"`. A same-origin module script and a same-origin dynamic `import()` are covered by `script-src 'self'`; `fetch()` of the four files and the API is covered by `default-src 'self'` (no `connect-src` is set). No `worker-src`, `wasm-unsafe-eval` or `blob:` is needed. **No new policy.** Optional hardening: add `serial=()` to the default Permissions-Policy and `serial=(self)` for the prepare page (the default allowlist for `serial` is `'self'`, so this only narrows other pages) [CITED: MDN, `Permissions-Policy` `serial` directive: "Controls whether the current document is allowed to use the Web Serial API"].
- **Serving.** `companion/static_files.py:288` minifies only scripts sitting directly in `STATIC_DIR` (`os.path.dirname(abs_path) == STATIC_DIR`), so anything in a subdirectory (vendor or `frame-prep/`) is served verbatim; every file still needs an exact key in `STATIC_ROUTES` (no path is ever built from the request). `version_static_urls` adds `?v=` only to `href`/`src` attributes in HTML, so modules loaded by `import()` are not versioned; the shared policy `public, no-cache` revalidates by ETag on every load, so a deploy cannot leave a stale module. The page loads a tiny classic boot script that calls `import("/static/frame-prep/app.js")`.
- **Browser support and permission.** Web Serial is secure-context only and needs a user gesture for `requestPort()` [CITED: MDN Web Serial API]. Chrome and Edge 89+ and Opera 76+ on desktop; Chrome 158 on Android; **Firefox 151+ desktop**; Safari none [CITED: caniuse.com/web-serial; hacks.mozilla.org/2026/05/web-serial-support-in-firefox/]. caniuse does not list Brave or Arc; Brave's current default is unconfirmed [ASSUMED]. esptool-js's own README names "Google Chrome and Microsoft Edge" 89+ [CITED: github.com/espressif/esptool-js README]. Use feature detection (`"serial" in navigator`), not user-agent sniffing; show the Chromium message when absent; treat Firefox as untested until the owner tries it once.
- **Chip detection and boot-mode entry.** `ESPLoader.main()` runs `detectChip` (GET_SECURITY_INFO chip id 9, magic-register fallback), reads the description, the MAC, uploads the stub, then reads the flash id. For a port whose USB ids are `303a:1001` (the XIAO's native USB-Serial/JTAG, recorded in `hardware/BRINGUP-LOG.md` as "the board's native VID/PID (`0x303a/1001`, "USB JTAG/serial debug unit")") `constructResetSequence` chooses `UsbJtagSerialReset` (RTS/DTR toggling), and `after("hard_reset")` uses `HardReset`. `BRINGUP-LOG.md` (line ~1205): "The board has only a RESET button, no BOOT button. `esptool` enters the ROM loader over USB-Serial/JTAG by itself, so no button sequence is needed to flash." The Python esptool already does this on the same boards; whether Chrome's Web Serial drives the same DTR/RTS sequence on the owner's OS is the one hardware-only question (A2). A frame that is in deep sleep has no USB device: the page must say "plug in, press Reset, then Connect".
- **Write and verify.** `writeFlash({fileArray:[{data,address}], flashSize:"keep", flashMode:"keep", flashFreq:"keep", eraseAll:false, compress:true})`. With all three params `"keep"`, `_updateImageFlashParams` returns the image unchanged ("Not changing the image"), so the flashed bytes equal the published file bytes. That is correct here: the released bootloader's header bytes 2 and 3 are `0x02 0x3f` (DIO, 8 MB, 80 MHz) [VERIFIED: bytes read from `bootloader-fw-v1.2.2.bin`], which is what `flash.sh` would patch in anyway. Verification: after the writes, `readFlash(addr, length)` for each region (stub-only command, available because `main()` runs the stub) and compare SHA-256 with the manifest and, for the secret region, with the SHA-256 of the image just built. Do not use `calculateMD5Hash` (needs MD5, which WebCrypto lacks). Worst-case transfer for the app is 1 380 352 bytes; timing over USB is unmeasured (A7).
- **What can go wrong half-way, and recovery** (no eFuse is ever touched: `SIGNING.md` "Forbidden" lists `espefuse.py burn_*`, secure boot and flash encryption):

  | Failure | State left | Server state | Recovery |
  |---|---|---|---|
  | Cable pulled or tab closed during write | Partial flash, possibly bootloader without table (boot loop) | None | Reopen the flow, reconnect (a Reset press re-enters the loader), run again with a fresh secret |
  | Read-back mismatch | Written but wrong bytes | None (no commit) | Auto-retry the write up to two more times, then stop with the region named |
  | Exception from esptool-js (lost port, `WritableStream is locked` observed in the drop test) | As above | None | Treat every thrown error as failure; never inspect its text for secrets (none is printed) |
  | Commit refused or network error after a verified flash | Frame carries a new secret, no record | None | Retry commit with the same in-memory hash while the tab lives; otherwise rerun the whole flow |
  | Replacement of a registered frame, flash fails | Old secret may be gone from the chip | Old hash still stored | Run the flow again with "replace" |
  | Wrong board type chosen (13.3-inch image on a 7.3-inch frame or the reverse) | Boots, wrong panel driver | Registered with the chosen type | Not detectable at flash time: both boards are ESP32-S3 and `SIGNING.md` states "An image built for one board therefore passes the structure checks of the other". Surface the device's `X-Hw-Type` claim mismatch at first contact (Open Question 12) |
  | Connecting to the live frame by mistake | Chip parked in the ROM loader (`BRINGUP-LOG.md`: `--after no-reset` "leaves the chip parked in the loader") | None | Page refuses at `check`, then **hard-resets the chip** so the live frame resumes; warn in the first step "unplug the live frame" |

- **No Docker or Python in the browser:** nothing in the flow needs them (the NVS builder is JS; signing happened at publish time).

### Q2. The NVS format for the `secret` partition and the golden test

**Layout, derived from the real tool and byte-checked.** Partition: `secret, data, nvs, 0x13000, 0x3000` (3 pages of 4096 bytes) [VERIFIED: firmware/partitions.csv:10, `secret,     data, nvs,      0x13000, 0x3000`]. Namespace `#define FP_NVS_NAMESPACE "skypane"` [VERIFIED: firmware/main/nvs_schema.h:17]; keys `enrol_secret` (line 62), `wifi_ssid`, `wifi_pass`, `api_base`, `static_ip`, `static_mask`, `static_gw`, `static_dns` (lines 70-76), written by `provision.sh` in exactly this order (lines 480-495: `printf 'skypane,namespace,,\n'` then `enrol_secret`, `wifi_ssid`, `wifi_pass`, `api_base`, then the four static keys when all four are given).

Format (one active page; everything after it stays `0xFF`; maximum 24 entries for the largest legal input, far below the 126 a page holds, so no multi-page logic is ever needed):

- Page header, 32 bytes at offset 0: state `0xFFFFFFFE` (active) LE; sequence `0` LE; version byte `0xFE` (NVS v2) at offset 8; bytes 9-27 `0xFF`; CRC32 LE at 28 over bytes 4..27.
- Entry-state bitmap, 32 bytes at offset 32: two bits per entry, `11` empty, `10` written.
- Entries of 32 bytes from offset 64. Header entry: `ns` (u8), `type` (u8), `span` (u8), chunk index `0xFF`, CRC32 LE at bytes 4-7 over bytes 0-3 and 8-31, key (16 bytes, NUL padded, 1 to 15 characters), data (8 bytes). Namespace entry: `ns=0`, type `0x01`, span 1, data byte 0 = namespace index (1). String entry: `ns=1`, type `0x21`, span `1 + ceil((len+1)/32)`, data = size u16 LE **including the NUL**, `0xFFFF`, CRC32 LE of the NUL-terminated bytes; the string bytes follow in `ceil((len+1)/32)` data entries padded with `0xFF`.
- CRC rule: Python `zlib.crc32(data, 0xFFFFFFFF)`, i.e. the standard table-driven CRC-32 with the start value passed through `crc ^ 0xFFFFFFFF`. Consequence worth a test: the one-byte NUL string (the empty password) has data CRC `0xFFFFFFFF`.
- An empty `wifi_pass` is written as a present string of size 1 (observed: entry span 2, size `0100`), which the firmware requires (`creds.c`/`enrol_secret.c:77-83`: "a missing key and a stored empty string are not the same thing here").

**Proof of byte equality.** A prototype (listed in Code Examples) was compared with `python -m esp_idf_nvs_partition_gen generate <csv> <bin> 12288` (the call that IDF v5.3.1's `nvs_partition_gen.py` wrapper makes: file content `subprocess.run([sys.executable, '-m', 'esp_idf_nvs_partition_gen'] + sys.argv[1:])`) on 3 hand vectors and 124 generated vectors (random printable SSIDs of 1-32 characters, passwords of 0/8/13/40/63 characters, API bases up to 127 bytes, optional static IP set, plus explicit edge cases: maximum lengths, `Café réseau` / `pässwörd12` UTF-8, leading and trailing spaces, embedded double quotes): **0 differing bytes in all 127**. Caveat: the reference run used `esp_idf_nvs_partition_gen` 0.4.0 from PyPI, not the container itself (the Docker daemon was not running in this session), so equality with the container's exact version is [ASSUMED] until the CI drift job runs.

**Golden test design (the real command, real arguments).**

1. Inputs live as small JSON files (secret, ssid, pass, api_base, optional static set) under `companion/testdata/frame_prep/`, with the expected `.bin` produced by the real command. Use clearly synthetic values; check them with `scripts/exposure_scan.py tree` first because its `assigned-secret` class may flag `secret = "..."`-shaped literals (build such strings from fragments, as that script's own tests do).
2. **Drift guard in CI, with Docker** (the `firmware.yml` workflow already runs `./firmware/build.sh`, i.e. containerised builds, on `ubuntu-latest`): a shell script next to the other `firmware/tests/*.sh` regenerates every vector exactly as `provision.sh` does (lines 482-495 for the CSV, lines 508-513 for the command):

   ```sh
   docker run --rm -v "$WORK:/work" -u "$(id -u):$(id -g)" -e HOME=/tmp espressif/idf:v5.3.1 \
     sh -c "python \"\$IDF_PATH/components/nvs_flash/nvs_partition_generator/nvs_partition_gen.py\" generate /work/secret.csv /work/secret.bin 12288"
   ```
   and `cmp`s the result with the committed `.bin`. Add the fixture directory and `companion/static/frame-prep/**` to the workflow's `paths:` filter so a change to either side runs it.
3. **Fast comparison in the browser test job:** a `@pytest.mark.browser` test loads the page's real served module (`/static/frame-prep/nvs-image.js`) in Chromium, builds each vector and compares it with the committed `.bin` (passed in as base64). This needs no Node and tests the bytes the administrator actually receives. A Node entry point over the same module is a cheap local convenience (Node 22 is present on the owner's machine) but must not be the only gate; ubuntu-latest's Node is [ASSUMED] (A3).
4. **Validator parity (also with the real command):** table-driven cases run `firmware/provision.sh --dry-run aa:bb:cc:dd:ee:ff --wifi-ssid ... --api-base ...` with `SKYPANE_WIFI_PASS` set (exit 0 vs exit 2, same strings: comma, newline, leading `"`, SSID 1-32 bytes and no control characters, password empty or 8-63 printable ASCII, API base `https://` and at most 127 bytes, static set all-or-none with dotted-quad rules) against `credentials.js`. Note `--dry-run` still runs the Docker generator (step 10 is outside the dry-run guard), so this belongs in the same Docker-enabled job.

### Q3. Bytes and offsets, the registry, signing

- **What is published.** `scripts/fw_publish_signed.py:73-83` `asset_names(tag)`: `skypane-<tag>.bin`, `release.json`, `bootloader-<tag>.bin`, `partition-table-<tag>.bin`, `ota_data_initial-<tag>.bin`, `skypane-<second key>-<tag>.bin`, `release-<second key>.json`. Every release since fw-v1.0.4 carries the three shared files [VERIFIED: `gh release view` listings this session for fw-v1.0.4, v1.1.0, v1.2.0, v1.2.1, v1.2.2]. For fw-v1.2.2: bootloader 21 024 bytes, partition table 3 072, `ota_data_initial` 8 192 (all `0xFF`), app 1 380 352 (13.3-inch) and 1 118 208 (7.3-inch).
- **Offsets.** `flasher_args.json` is a build-directory file and is **not** published. Offsets are derivable from the published partition table, which this session decoded: `nvs 0x9000/0x6000`, `otadata 0xf000/0x2000`, `phy_init 0x11000/0x1000`, `nvs_keys 0x12000/0x1000`, `secret 0x13000/0x3000`, `factory 0x20000/0x250000`, `ota_0 0x270000/0x250000`, `ota_1 0x4c0000/0x250000`. Bootloader at `0x0` (ESP32-S3 `BOOTLOADER_FLASH_OFFSET = 0x0` in esptool-js's S3 target) and table at `0x8000` are IDF constants; the recorded flash log confirms `partition-table.bin at 0x00008000`, `ota_data_initial.bin at 0x0000f000`, app at `0x00020000` (`hardware/BRINGUP-LOG.md`, Flash Attempt). The importer should derive otadata/factory/secret/nvs offsets from the parsed table and the manifest should carry them.
- **What the registry stores today.** `firmware/registry.json` (legacy type) and `firmware/registry.<key>.json` (other types), each a list of `{version, sha256, size, released_at, published_at, commit, notes, bench, installed_at}`; images content-addressed at `firmware/<sha256>.bin` (`server/firmware/registry.py:20-30`). `_normalise_release` (lines 237-271) rebuilds each entry from a fixed key list, so an extra key written by a new release would be **dropped and lost** by an older release that rewrites the document. **Therefore store the frame set in its own document** (for example `firmware/frame-sets.json`, written only by the new importer and read only by the new code), keyed by `(hardware_type, tag)`, referencing content-addressed files by SHA-256. The three shared files hash to the same bytes for both types, so they are stored once.
- **What must be added.**
  1. `scripts/fw_release_assets.py` `wanted_assets` (line 33) allow-lists only the legacy pair and typed pairs; extend it to also return `bootloader-<tag>.bin`, `partition-table-<tag>.bin`, `ota_data_initial-<tag>.bin` when all three exist (names built from the validated tag only, as the script's docstring requires). `.github/workflows/deploy.yml` downloads exactly what this script prints, so no workflow edit is needed beyond the script.
  2. `server.firmware.cli import-dir` (`_import_tag_dir`) calls a new `frame_set.import_frame_set(state_dir, tag, subdir)` after the app pairs; failure of a frame set for an already-registered tag must not block a deploy (same "old news" rule as `cmd_import_dir`'s comment block).
  3. Validation at import, with no signing key: bootloader starts `0xE9` and carries chip id 9 at header offset 12 (the released file's bytes 12-13 are `09 00`); partition table parses (`0xAA50` entries, MD5 entry) and contains the expected names and subtypes with a `secret` data/nvs partition; `ota_data_initial` is 8 192 bytes and every byte `0xFF`; header mode/size/frequency bytes recorded into the manifest; the app was already validated by `publish_release` (signature sector present, modulus equals the committed key).
  4. A CI check in `firmware-release.yml` that the second board's build produces the same bootloader and partition table as the live board's (`cmp`), because the workflow collects these three files from `firmware/build-ee02/` only (workflow lines 115-117) while `flash-second.sh` flashes the second board's own build output (A5). Until that check exists, the second type's frame set is built on an unverified equality.
- **Serving without a key.** Yes. All four files are immutable published bytes; signing happened on the owner's Mac (`SIGNING.md` "Releasing"). The server only stores, hashes and serves them. Browser-side defence in depth against a compromised companion serving an attacker-signed image: pin the committed public-key modulus in the page and compare it with the modulus in the app's signature block (layout: `server/firmware/image.py` `_SIG_MAGIC = (0xE7, 0x02)`, digest bytes 4-36, modulus 36-420) before writing; `flash.sh` does the stronger `espsecure.py verify_signature` locally. Full RSA-PSS verification in WebCrypto is possible but unverified here (Open Question 8). A device that boots an image signed by another key trusts that key for every later OTA (`SIGNING.md` "What is signed and why"), so this guard has real value.
- **Second hardware type.** `seeed-ee04-7in3-spectra6` is gated (`SKYPANE_ENABLE_SECOND_HARDWARE`); the picker must list `hardware.available_types()` minus simulated types and only releases that have both an app image and a frame set for that type. Its release app is `skypane-seeed-ee04-7in3-spectra6-<tag>.bin`; the other three files are shared.

### Q4. Transactional registration and the security surface

**Today.** `fleet_ops.register_frame(conn, mac, secret_sha256, hardware_type, actor)` (`server/fleet_ops.py:170-205`) validates the MAC (`aa:bb:cc:dd:ee:ff`), the 64-hex hash and `hardware.available_types()`, raises `DuplicateFrame("MAC is already registered")` when the MAC is in `devices` **or** `pending_devices`, inserts the pending row, and appends `ACTION_REGISTER = "frame.register"` (line 55) with detail `{"mac": mac, "hardware_type": hardware_type}`, all in one `fleet_db.transaction`. `fleet_cli.py` `replace-secret` (lines 333-352) refuses a pending MAC ("remove it, then register it again") and calls `fleet_db.set_device_secret` for a registered one, keeping owner, state and issued token. `remove` is `fleet_cli.py:313-330`. The existing console form `POST /fleet/register` (`companion/console/pairing.py`, admin-only, `csrf=True`) already accepts an administrator-typed MAC and hash; the new flow therefore adds no new capability beyond replacement and the guards.

**Live frame, server-side.** The live frame is the `devices` row whose `state_path` is `"."` (`server/device_dirs.py:24`: `LIVE_STATE_PATH = "."`), and its MAC is also recorded in the state-root file `live_frame_macs.json` (`device_dirs.py:38`: `LIVE_MACS_FILENAME = "live_frame_macs.json"`, `read_live_macs` at line 213) precisely so it survives an unreadable `fleet.db`. `check` and `commit` must refuse when the MAC is in either; if `fleet.db` cannot be read, fail closed (503) so no flash is authorised without a verdict. The live frame is always already registered, so the duplicate rule refuses it first, but the explicit live rule is what stops "replace" from ever applying to it (`LiveFrameProtected` exists, `fleet_ops.py:88`).

**Verdicts and actions** (decided on the server in one transaction; the typed-back MAC and the "replace" tick come from the page):

| Verdict | New-frame flow | With explicit replace | Server action on commit | Main nvs partition |
|---|---|---|---|---|
| `new` (no `devices` or `pending_devices` row) | allowed | n/a | `register_pending` | erase `0x9000..0xf000` |
| `pending` (status pending) | refused | allowed | delete the row and its pairing directory, register again (new pending id, code and token cleared), one transaction | erase |
| `registered` (non-live device) | refused | allowed, and the chosen hardware type must equal the stored one | `set_device_secret` (owner, state and token kept, as `replace-secret`) | keep (the token stays valid) |
| `retired` | refused ("reactivate it first") | refused | none | n/a |
| `live` | refused | refused | none, ever | n/a |
| `unknown_type` | refused | refused | none | n/a |

Erasing main `nvs` for new and pending frames is the equivalent of `provision.sh --reset-device-state`; leaving it for a replaced registered frame mirrors `provision.sh`'s default and `replace-secret`'s "token kept" (A bench item: confirm what the firmware does when a stale token meets a re-created pending row; Open Question 5).

**Routes** (all admin-only, none device-scoped, so the owner dimension is empty; each needs a row in the access matrix, `test-support/matrix_rows_*.py`, or the completeness test fails):

| Route | Method | Purpose | Anonymous | User (owner, co-manager, other) | Admin | CSRF |
|---|---|---|---|---|---|---|
| `/fleet/prepare` | GET | page, picker | redirect to `/login` | unknown-path 404 | page | n/a |
| `/fleet/prepare/manifest` | GET | frame-set manifest for `type`+`release` | redirect | 404 | JSON, `no-store` | n/a |
| `/fleet/prepare/files/<sha256>.bin` | GET | one file; only a bare 64-hex name that belongs to a registered frame set | redirect | 404 | bytes | n/a |
| `/fleet/prepare/check` | POST | read-only verdict for `mac`+`hardware_type` | `/login?expired=1` | 404 | JSON | yes |
| `/fleet/prepare/commit` | POST | commit after verified flash | `/login?expired=1` | 404 | JSON | yes |
| `/fleet/prepare/status/<pending id>` | GET | first-contact state | redirect | 404 | JSON, `no-store` | n/a |
| `/fleet/prepare/label/<pending id>` | GET | label page | redirect | 404 | HTML | n/a |

The anonymous and user answers are the existing table behaviour [VERIFIED: `companion/test_access_matrix.py` docstring and `_LOGIN_ANSWER = {"GET": "/login", "POST": "/login?expired=1"}`: "a role below the route's minimum gets the unknown-path 404"]. CSRF: set `csrf=True` on the two POST routes; the token is a form field named `csrf_token` (`companion/routes.py:378`, `CSRF_FIELD = "csrf_token"`) and requests are form-encoded under `MAX_FORM_BYTES = 8192` (`companion/app.py:83`), which fits MAC, hash, tag and a short note. The page forwards the token from a hidden input exactly as `airline-suggest.js` does; the dispatcher also applies the Origin/Sec-Fetch-Site gate before routing. Responses on fetch routes are JSON via `send_bytes(200, "application/json; charset=utf-8", payload)` (pattern at `companion/airline_suggest_actions.py:46`).

**Rate limits.** Reuse `companion/throttle.py` `LockoutThrottle` keyed by the same session key function as pairing (`console/pairing.py` `session_key`), with generous counts per session for `check` and `commit` (a batch of frames is the normal case), checked before the database is touched. They protect the database and the audit table, not a secret: the endpoints are admin-only.

**Audit.** New action `frame.prepare` with outcomes `ok` (detail: `mac`, `hardware_type`, `release`, `mode` = `new|replace_pending|replace_registered`, `pack_mah`) and `denied` (detail: reason enum only: `live_frame`, `already_registered`, `retired`, `unknown_type`, `type_mismatch`, `release_unavailable`). `record_failure` currently accepts only `FAILURE_REASONS = (FAIL_REFUSED, FAIL_INVALID_PATH, FAIL_STORAGE, FAIL_ARCHIVE)` and outcome `failed` (`fleet_ops.py:48-52, 137-150`), and the audit table's `outcome` CHECK allows `ok`, `failed`, `denied`; add a prepare-specific reason set rather than widening it. The audit page and its labels need the new action (`companion/test_console_audit_page.py` exists). The hash itself is **not** put in the audit row (the existing register row does not either).

**No secret in logs: every surface and how to prove it.**

| Surface | Can it carry the secret? | Why / control |
|---|---|---|
| Browser to server requests (URL, headers, body) | No | The secret never leaves the page; `commit` carries only SHA-256 of its ASCII hex form (same as `provision.sh` line 554: `hashlib.sha256(sys.stdin.read().encode("ascii")).hexdigest()` of the hex text). Wi-Fi credentials are never sent. |
| Companion stdout/journald | No | `Handler.log_message` prints `"%s %s" % (self.command, urlsplit(self.path).path)` only (`companion/app.py:1172-1177`). Keep MAC and ids out of paths where avoidable; use a pending id. |
| Caddy console log | Only URIs | The companion block logs the request URI (filtering only `code`, `state`, `error_description`). No sensitive query keys are introduced: all inputs are POST bodies. |
| Caddy device log (`caddy-access.log`, JSON, telemetry headers) | No | Device protocol unchanged. |
| `audit_log.detail`, `meta`, `pending_devices` | Hash only, and not even in audit | See Audit. |
| Exception text | Possible if a handler formats input into a message | Handler errors must be fixed strings (as `register_frame` does); never `%r` a request field. |
| Browser: DOM, `sessionStorage`, `localStorage`, `history.state`, `window.name`, cookies, console | Possible by mistake | Closure-only variables; no `data-*`; password input `autocomplete="off"`/`new-password`, cleared on every exit path; `Cache-Control: no-store` on the page keeps it out of the back/forward cache [ASSUMED: Chrome's current bfcache rules, A11]. `debugLogging`/tracing off. |
| CI artefacts (Playwright traces, videos) | Test canaries only | Tests use synthetic Wi-Fi values; secrets are test-generated. |

**Test strategy for "no secret anywhere"** (browser test, real servers): (1) run the full flow against the fake chip; (2) read the secret that was actually written by decoding the fake chip's flash at `0x13000` (the test parses its own NVS image), not from page internals; (3) assert `sha256(secret)` equals the hash now stored by the server, which proves end-to-end consistency; (4) assert the secret and the Wi-Fi canary do not occur in: every captured request URL, header and body (`page.on("request"/"response")` plus `route` interception), the server's captured stdout/stderr, every `audit_log` row, the raw bytes of `fleet.db` and its WAL (use `PRAGMA wal_checkpoint` then scan the files), the label and status responses, the page's DOM, `localStorage`, `sessionStorage`, cookies and `history.state`; (5) a negative-control run that deliberately leaks a canary through each channel to prove the scanner fails when it should (the repo's own rule: prove new checks non-vacuous); (6) a repo-wide `scripts/exposure_scan.py tree` run after adding fixtures.

### Q5. First-contact display (TOOL-04)

The device server stamps two things on a **pending** frame: enrolment (`_enrol`, `stub-server/byos_server.py:255`) issues a bearer token only after `secret_matches`, storing it with `set_pending_token` (`fleet_db.py:1442`); every display poll of a pending frame calls `fleet_db.touch_pending(conn, row["id"], now, battery_mv, fw_version)` (`byos_server.py:800`; `fleet_db.py:1472`), setting `last_seen_at`, `battery_mv`, `fw_version`. So three states exist for a new frame: **waiting** (row exists, no token, no `last_seen_at`), **enrolled** (token present: the chip's secret provably matches the registered hash), **seen** (`last_seen_at` set, with the firmware version it reports). After the owner pairs the frame the pending row is deleted and a `devices` row exists (the id changes from `p_…` to `d_…`), so the status route must also answer **paired** by looking the MAC up in `devices`. `_PENDING_LIST_COLS` (`fleet_db.py:1369`) deliberately omits the token, so add a function in `fleet_db`/`fleet_ops` returning `(token IS NOT NULL)`, `last_seen_at`, `fw_version` for a pending id (the companion must not run SQL on these tables, `ARCHITECTURE.md` lines 320-323).

**Polling design.** `GET /fleet/prepare/status/<pending id>` returns `{"state": "waiting|enrolled|seen|paired|missing", "fw_version": "...", "seen_at": <epoch>}`; the id comes from the `commit` response; `Cache-Control: no-store`. The page polls every 5 seconds with `fetch`, stops at `seen` or `paired`, and gives up after about 10 minutes with "not yet". A frame polls immediately after a hard reset, then sleeps `PENDING_SLEEP_S = 300` (`server/pairing/code.py:26`) between polls, so a frame that misses its first contact waits up to five minutes. For a **replaced registered** frame there is no pending row: report `seen` when the device's last check-in (`device_scope.last_check_in_epoch`) is newer than the preparation time stored in the pack record. The status can also show the reported firmware version next to the flashed tag as a cheap end-to-end confirmation.

**Wi-Fi consequence (decision needed).** With no `wifi_ssid` key the current firmware stops at `step=config` (`firmware/main/state_machine.c:48-49`, `wifi.c:167-171`; `enrol_secret.c:64-69` marks a missing or invalid SSID as `bad_key`), so a default (no Wi-Fi) preparation can never reach `waiting → seen` until Phase 76's setup mode ships; `STACK.md` (v1.3 research, line 74) names exactly this condition as the setup-mode trigger ("first boot with no usable credentials (`fp_device_creds_load` returns `FP_ERR_CONFIG` today)"). In Phase 74 the status panel must therefore say "needs Wi-Fi setup (Phase 76)" for such frames and the end-to-end first-contact proof comes from bench frames prepared with the optional Wi-Fi field (Open Question 3).

### Q6. Label

- **QR generation.** Server-side, so the label works without JavaScript and without a second library. Nothing in the repo generates QR codes today (a repo search found none). Vendor Nayuki's `qrcodegen.py` 1.8.0 (MIT, stdlib-only, 909 lines, ran on Python 3.14.7 this session: version 3, 29×29 modules for a short HTTPS URL at medium error correction) as one file with a `VENDOR.md` and a pinned-hash test, then render the matrix to an inline `<svg>` (a single `<path>` of unit squares plus a quiet zone). SPDX: `scripts/check_spdx_headers.py` accepts any `SPDX-License-Identifier`, and the vendored file's own MIT header should be left intact (add an `SPDX-License-Identifier: MIT` line only if the gate requires it). Mark `qrcodegen` as the checkpoint item (Package Legitimacy Audit).
- **QR content.** The absolute pairing page URL only, `<companion origin>/pair-frame` (`PAIR_FRAME_PATH = "/pair-frame"`, `console/pairing.py:34`), no id, no code. Obtain the origin from the existing public-URL logic (`companion/oidc.py`: `ENV_PUBLIC_URL = "SKYPANE_COMPANION_PUBLIC_URL"`, `_public_url` derives `https://` + `SKYPANE_COMPANION_HOST` otherwise); add a small public accessor rather than calling the private function, and do **not** build the URL from the request's Host header.
- **Stable id.** The pending id `p_xxxxxxxx` is not stable: claiming deletes it and creates a fresh random `d_xxxxxxxx` (`fleet_ops._add_device_with_free_directory`, `claim_pairing_code`). Recommended: a short label id derived from the MAC (for example six characters of a base-32 digest of `"label" + mac`), shown also on the Fleet row so the printed label can be matched to a frame; it needs no storage and survives pairing. This is an owner decision (Open Question 4); the alternative is to store a label id in the `frame_prep:<mac>` record.
- **Print CSS.** A server-rendered page with `@media print { @page { size: <w>mm <h>mm; margin: 2mm } }`, no navigation chrome in print, black on white, QR at a fixed physical size with a quiet zone, monospace id. The physical label size is not stated anywhere (Open Question 4). Test with Playwright `page.emulate_media(media="print")` plus a PDF page-count check [ASSUMED: `page.pdf` works in the headless shell used by CI].
- No secret, no pairing code, no MAC on the label unless the owner wants the MAC-derived id to be printed in clear.

### Q7. Pack identity per hardware type

Hardware types and battery profiles live in `server/hardware.py`: `LEGACY_KEY = "xiao-ee02-13in3-spectra6"` (line 29), `EVALUATION_KEY = "seeed-ee04-7in3-spectra6"` (line 32), a frozen `HardwareProfile` with a `BatteryProfile` (curve, thresholds, provenance), registered in `REGISTRY`; `available_types()` gates simulated and second-hardware types (`SECOND_ENV_VAR = "SKYPANE_ENABLE_SECOND_HARDWARE"`, line 34). **No pack capacity exists in the code**: the only capacity in the repo is the 3 000 mAh pack of the first bill of materials (`hardware/BOM.md`) and the `--capacity-mah 3000` rated value in `hardware/BATTERY-MODEL.md`. D-12's 10 000 mAh (13.3-inch) and 3 000 mAh (7.3-inch) come from the owner and need a source line.

Recommendation: add a frozen `PackProfile(nominal_mah, description, source)` to `server/hardware.py` as an optional field of `HardwareProfile` (default `None`), set for the two real types, validated in `registry_problems()` (non-empty source, positive capacity) in the same style as the battery provenance checks. At commit time snapshot the values into a per-frame record so later edits of the default never rewrite history: `fleet_db.meta_set(conn, "frame_prep:<mac>", json)` (`fleet_db.py:281`; `meta` is an existing `key TEXT PRIMARY KEY, value TEXT NOT NULL` table, with a precedent key `META_LIVE_BATTERY_CLEAN_SINCE`, line 68). Value: `{"hardware_type", "release", "pack_nominal_mah", "pack_note", "prepared_at", "prepared_by"}` with the note length-capped and stripped of control characters, written **in the same transaction** as the registration. **Why not a new table:** `ARCHITECTURE.md` ("Schema 5 and the previous release") states a newer `fleet.db` "cannot be opened by the previous release", and `ROADMAP.md` requires that a deploy before the Phase 47.1 gate "run the previous release correctly on post-migration state (forward-only, expand-only)"; a `meta` row needs no schema step. A real table can come with Phase 77/78 after the gate if structured queries need it.

### Q8. Bilingual UI, JavaScript-disabled behaviour, tests

- **Bilingual.** New French module `companion/i18n_fr/admin_prepare.py` registered in `companion/i18n_fr/registry.py`; messages declared with `i18n.msg("<area>.<slug>", "English")` (ids lowercase, `<area>.<slug>`). Client-side strings reach JS through server-rendered `data-*` attributes or a `<script type="application/json">` block (data blocks are not executed, so CSP is unaffected) [ASSUMED: JSON-island behaviour under the existing policy, A10; a `data-*` attribute set is the fully safe choice]. Run `companion/test_console_wording_sweep.py` and the i18n completeness tests.
- **JavaScript disabled.** The page is server-rendered with the explanation, the picker and a `<noscript>` notice that the flow needs JavaScript; the submit controls render disabled; the label pages and the status route are plain server output and keep working. Unsupported browser (no `navigator.serial`): the same notice, worded for Safari and, by feature detection, for any browser lacking the API.
- **Why browser tests cannot use real Web Serial in CI.** Headless Chromium has no serial devices and `requestPort()` needs a user gesture and a chooser. The seam: tests inject, with `page.add_init_script`, a `navigator.serial` stub whose `requestPort()` resolves to a fake port backed by a fake chip. The page then runs the **real** `esptool-js` bundle and the **real** modules; only the bytes on the wire are simulated.
- **Fake-chip prototype (proven, Node, this session).** ~90 lines implemented a SLIP-framed ROM loader plus stub: `SYNC` (eight replies), `GET_SECURITY_INFO` (chip id 9), `READ_REG` (MAC eFuse words, SPI flash-id register), `WRITE_REG`, `MEM_BEGIN/DATA/END` followed by the `OHAI` frame, `FLASH_DEFL_BEGIN/DATA/END` with zlib inflate into an 8 MiB flash array, `FLASH_BEGIN/DATA/END`, `SPI_FLASH_MD5`, and `READ_FLASH` streaming with host acknowledgements. Result with the unmodified 0.7.1 bundle and `flashSize/flashMode/flashFreq: "keep"`, `compress: true`: chip detected as `ESP32-S3 (QFN56)`, MAC read, writes `[[0,21024],[32768,3072],[61440,8192],[131072,1380352],[77824,12288]]` seen by the chip, all five regions read back with equal SHA-256, 16 control-signal changes recorded (the USB-JTAG reset sequences). Failure injection: dropping the link at the app write made `writeFlash` throw (`TypeError: Invalid state: WritableStream is locked`) after ~0.5 s; flipping the first read-back byte made the host's SHA-256 comparison fail. For the browser version, replace `node:zlib`/`node:crypto` with `DecompressionStream("deflate")` and drop the MD5 reply (the host never asks for MD5 because `calculateMD5Hash` is unset). The simulator lives in `test-support/`, is never served, and models the *protocol*; timing, USB re-enumeration, and stub behaviour on silicon stay hardware-only.
- **Recorded-session alternative (rejected):** replaying captured bytes cannot work because the secret, and so the written bytes, differ on every run.
- **Verified only on hardware** (one recorded EE04 session, never the live frame, in `hardware/BRINGUP-LOG.md` with placeholders for MAC and host): Chrome's Web Serial drives the USB-Serial/JTAG reset into the ROM loader on the owner's OS; baud handling on the CDC port; real throughput and total duration; behaviour of `hard_reset` and port re-enumeration; that the frame boots the flashed image and enrols; that a stale token meets a new pending row sensibly; that connecting to a second plugged board and refusing it leaves it running after the hard reset; Brave/Arc/Firefox behaviour if they are to be supported; the EE02 (13.3-inch) board, which has not been seen over Web Serial.

### Q9. Proposed split into small PRs, one concern each

Order respects dependencies; each PR is shippable and leaves the live frame untouched. Server-only PRs may deploy before the Phase 47.1 gate **only with the owner's agreement** (`ROADMAP.md` coordination), none changes a poll response, and `stub-server/test_phase47_freeze.py` must stay green.

1. **Frame-set import and storage.** `scripts/fw_release_assets.py` allow-list, `server/firmware/frame_set.py`, `import-dir` hook, import-time validation (Q3.3), `firmware-release.yml` bootloader/table equality check for both boards, tests with synthetic images (`test-support/skypane_fw_image.py`) plus one real fw-v1.2.2 set as a fixture-free CI check.
2. **Server prepare operation.** `fleet_ops.prepare_verdict` / `prepare_commit`, pack constants in `server/hardware.py`, `meta` snapshot, audit action and denial reasons, live-frame refusal incl. `live_frame_macs.json`, first-contact read function; tests in `server/test_fleet_ops*.py` style, no HTTP.
3. **Companion routes.** `companion/console/prepare.py` routes (manifest, files, check, commit, status), CSRF, throttles, access-matrix rows, audit page label, no-secret log tests over real HTTP.
4. **Vendored esptool-js.** `companion/static/vendor/esptool-js/`, `STATIC_ROUTES` entries, `VENDOR.md`, byte-pin and scan test (clone of `test_vendored_leaflet.py`), credits and compliance entries.
5. **NVS builder, validators, golden vectors.** `nvs-image.js`, `credentials.js`, vectors from the real command, the Docker drift script in `firmware.yml`, `provision.sh --dry-run` parity cases, browser-run comparison.
6. **Flasher module and fake chip.** `flasher.js`, `plan.js` (SHA-256 and signature-modulus checks), `test-support/fake_esp32s3.js`, protocol and failure-injection browser tests. No page yet.
7. **The guided page.** Server-rendered page, `app.js` state machine, EN/FR strings, noscript and unsupported-browser states, batch ("next frame"), typed-MAC gate, status polling UI, end-to-end Playwright test with the no-secret scan.
8. **Label page.** Vendored `qrcodegen`, label route and print CSS, id scheme, Fleet-row id, Playwright print test.
9. **Docs, hardware session and closure.** `ARCHITECTURE.md` (frame-set storage, routes, the browser as an enrolment actor), `deploy/README.md` ("Per-hardware-type releases" section), `hardware/BRINGUP-LOG.md` EE04 session, mypy module list, requirement traceability. The hardware session needs the owner.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| ROM/stub serial protocol, SLIP, flash commands, reset sequences | Own SLIP and command code | esptool-js `ESPLoader` + `Transport` | Timeouts, retries (`WRITE_BLOCK_ATTEMPTS = 3`), USB-JTAG reset, stub upload, compressed writes |
| zlib compression for writes | Own deflate | pako inside the bundle (`compress: true`) | Already bundled |
| Secret randomness and SHA-256 | JS crypto or `Math.random` | `crypto.getRandomValues`, `crypto.subtle.digest` | Standard CSPRNG; secure context in production and on `127.0.0.1` |
| QR codes | Own Reed-Solomon/masking | Vendored `qrcodegen.py` | Mask selection and error correction are easy to get subtly wrong |
| Partition offsets | Hard-coded numbers in JS | Offsets parsed from the published table, served in the manifest | `provision.sh` already refuses to hard-code (lines 386-423) |
| Registration and duplicate rules | A second register path | `fleet_ops` (one function, used by the existing form and the new flow) | One place for the transaction, the audit row and the live rule |
| Replace semantics | New SQL in the companion | `fleet_db.set_device_secret`, `delete_pending`, `register_pending` via `fleet_ops` | The companion may not run SQL on `devices`/`pending_devices` (`ARCHITECTURE.md` 320-323) |

**Hand-rolled by necessity, and pinned:** the NVS image builder and its CRC-32 (no vendored library exists for this format in JS; 75 lines; equality is enforced by golden vectors from the real tool, not by review).

**Key insight:** every piece that touches silicon, a signature or an encoding with an upstream reference implementation is either vendored unmodified or pinned byte-for-byte against the upstream tool; only the thin glue is ours.

## Runtime State Inventory

Not a rename or migration phase: omitted. (Related fact, checked rather than assumed: the new frame-set document and `meta` rows are additive; no existing key, file, partition or NVS namespace is renamed.)

## Common Pitfalls

### Pitfall 1: Tracing or debug logging leaks the secret
**What goes wrong:** `ESPLoader({debugLogging:true})` and `new Transport(port, true)` hex-dump written packets, which include the NVS image with the secret. **Why:** convenient during development. **Avoid:** construct both with logging off in production code and assert it in a test (a canary written through the fake chip must not appear in any terminal sink). **Warning sign:** hex dumps in the page's log area.

### Pitfall 2: Hashing the wrong thing
**What goes wrong:** the server hash must be SHA-256 of the **ASCII hex string** (64 characters), not of the 32 raw bytes: `provision.sh` hashes `SECRET` text (`encode("ascii")`), the firmware sends the string (`fp_token_valid` = `fp_hex_lower_valid(token, 64)`), and `secret_matches` compares hashes. **Avoid:** build one function used by both the image and the hash, and test it against the Python `hashlib` result for a fixed vector.

### Pitfall 3: Registering before the flash is verified
See Pattern 1. A "register first, delete on failure" design strands a working frame on replacement and needs a delete that can fail.

### Pitfall 4: Connecting to the live frame parks it in the ROM loader
`BRINGUP-LOG.md`: a command with `--after no-reset` "leaves the chip parked in the loader". `loader.main()` does the same. **Avoid:** warn before connecting; on any refusal call `after("hard_reset")` and close the port before showing the message.

### Pitfall 5: Empty password versus missing key
The firmware requires the `wifi_pass` key to exist; an open network is `""`. With the D-09 default (no Wi-Fi) omit `wifi_ssid` and `wifi_pass` **both** (the frame then fails closed with `config`, the Phase 76 trigger); when Wi-Fi is given, write both even if the password is empty. Always write `api_base`, which the firmware requires non-empty (`enrol_secret.c:89-95`).

### Pitfall 6: Validation drift from `provision.sh`
`provision.sh` also rejects a leading double quote and commas/newlines because its CSV route would mangle them; the NVS image has no such limit, but D-09 says validation mirrors the script, so keep the same rules (and the same messages' meaning) and test parity through the real script. `api_base` must be `https://` and at most 127 bytes; an `http://` base is never allowed in the console.

### Pitfall 7: The device base URL is not guaranteed
`SKYPANE_PUBLIC_HOST` is documented as "Operator convenience only; Caddy reads the real hostname from deploy/Caddyfile" (`deploy/skypane.env.example`), and the owner's notes say the device host and the companion host differ. Showing the base URL the page will write, and requiring a confirmation of it, costs one line; a wrong value silently makes a delivered frame unreachable. Do not accept a free-text base in the default path.

### Pitfall 8: Page state that outlives the flow
Autofill, the back/forward cache and restored forms can resurrect a password field; `session-guard.js` already asks the server before showing a restored page. Clear fields and drop references on success, failure and `pagehide`; send `Cache-Control: no-store`.

### Pitfall 9: Fixtures that look like secrets
Committed golden `.bin` files embed their (synthetic) secret in ASCII; the `exposure_scan` classes (`assigned-secret`, `bearer-literal`) may flag fixtures. Use obviously synthetic repeated patterns, build string literals from fragments in tests, and run `exposure_scan.py tree` in the PR.

### Pitfall 10: Background-tab throttling
A flow left in a background tab has its timers throttled; esptool-js uses `sleep()` between reset steps and per-command timeouts. Tell the administrator to keep the tab in front; do not rely on it for correctness.

### Pitfall 11: Registry document rollback
`_normalise_release` drops unknown keys; putting the frame set into the release entries would lose it whenever an older release rewrites the registry. Keep a separate document (Q3).

## Code Examples

### NVS builder (prototype that matched the real tool byte for byte)

```javascript
// Single-page NVS v2 image for the "secret" partition. Matches
// esp_idf_nvs_partition_gen output; see companion/testdata/frame_prep/.
const PAGE = 4096, HDR = 32, BITMAP = 32, ENTRY = 32, MAX_ENTRIES = 126;
const TYPE_U8 = 0x01, TYPE_STR = 0x21;

const TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

// Same contract as Python's zlib.crc32(data, start).
export function crc32(data, start = 0) {
  let c = (start ^ 0xffffffff) >>> 0;
  for (const b of data) c = (TABLE[(c ^ b) & 0xff] ^ (c >>> 8)) >>> 0;
  return (c ^ 0xffffffff) >>> 0;
}

function put32(buf, off, v) { new DataView(buf.buffer, buf.byteOffset).setUint32(off, v >>> 0, true); }

function entryHeaderCrc(e) {
  const d = new Uint8Array(28);
  d.set(e.subarray(0, 4), 0);
  d.set(e.subarray(8, 32), 4);
  return crc32(d, 0xffffffff);
}

function keyBytes(key) {
  const k = new TextEncoder().encode(key);
  if (k.length < 1 || k.length > 15) throw new Error("bad key");
  const out = new Uint8Array(16);
  out.set(k);
  return out;
}

export function buildNvs(namespace, items, size) {   // items: [[key, string], ...] in provisioning order
  if (size % PAGE || size < 3 * PAGE) throw new Error("size");
  const img = new Uint8Array(size).fill(0xff);
  const entries = [];
  const ns = new Uint8Array(ENTRY).fill(0xff);
  ns[0] = 0; ns[1] = TYPE_U8; ns[2] = 1; ns[3] = 0xff;
  ns.set(keyBytes(namespace), 8);
  ns[24] = 1;
  put32(ns, 4, entryHeaderCrc(ns));
  entries.push(ns);
  for (const [key, value] of items) {
    const data = new Uint8Array([...new TextEncoder().encode(value), 0]);
    const dataEntries = Math.ceil(data.length / ENTRY);
    const h = new Uint8Array(ENTRY).fill(0xff);
    h[0] = 1; h[1] = TYPE_STR; h[2] = 1 + dataEntries; h[3] = 0xff;
    h.set(keyBytes(key), 8);
    h[24] = data.length & 0xff; h[25] = data.length >> 8;
    put32(h, 28, crc32(data, 0xffffffff));
    put32(h, 4, entryHeaderCrc(h));
    entries.push(h);
    for (let i = 0; i < dataEntries; i++) {
      const e = new Uint8Array(ENTRY).fill(0xff);
      e.set(data.subarray(i * ENTRY, (i + 1) * ENTRY));
      entries.push(e);
    }
  }
  if (entries.length > MAX_ENTRIES) throw new Error("too many entries");
  const hdr = img.subarray(0, HDR);
  put32(hdr, 0, 0xfffffffe); put32(hdr, 4, 0); hdr[8] = 0xfe;
  put32(hdr, 28, crc32(hdr.subarray(4, 28), 0xffffffff));
  const bitmap = img.subarray(HDR, HDR + BITMAP);
  entries.forEach((e, i) => {
    img.set(e, HDR + BITMAP + i * ENTRY);
    bitmap[i >> 2] &= ~(1 << ((i & 3) * 2));   // 11 -> 10 = written
  });
  return img;
}
```

Production code must additionally take the validated item list from `credentials.js` and compute the hash of the secret's ASCII hex. UTF-8 values go through `TextEncoder`; the real tool produced identical bytes for the UTF-8 vectors.

### Flash flow with the real esptool-js (ran unmodified in Node against the fake chip)

```javascript
import { ESPLoader, Transport } from "/static/vendor/esptool-js/bundle.js";

// `port` is navigator.serial.requestPort(...) in production, a fake in tests.
const transport = new Transport(port, false);             // tracing off: it would hex-dump the secret
const loader = new ESPLoader({
  transport, baudrate: 115200, romBaudrate: 115200,       // equal rates: no host reopen on a USB CDC port
  terminal: sink,                                         // sink: UI progress lines only, never persisted
  debugLogging: false,
});
await loader.main();                                       // detect S3, read MAC, upload stub, read flash id
const mac = await loader.chip.readMac(loader);             // "aa:bb:cc:dd:ee:ff" lower case; nothing written yet
// ... check(mac), typed-back confirmation ...
await loader.writeFlash({
  fileArray: files,                                        // [{ address, data: Uint8Array }]
  flashSize: "keep", flashMode: "keep", flashFreq: "keep", // header bytes of the published bootloader are already DIO/8MB/80m
  eraseAll: false, compress: true, reportProgress,
});
for (const f of files) {
  const back = await loader.readFlash(f.address, f.data.length);
  if (!sha256Equal(back, f.data)) throw new Error("verify");
}
// commit(...) only now
await loader.after("hard_reset");
```

### Fake port shape (what the seam must provide)

```javascript
class FakeSerialPort {
  getInfo() { return { usbVendorId: 0x303a, usbProductId: 0x1001 }; }   // selects UsbJtagSerialReset
  async open() { /* new ReadableStream({start: c => chip.out = c}), new WritableStream({write: b => chip.onHost(b)}) */ }
  async close() { this.readable = null; this.writable = null; }
  async setSignals(s) { this.signals.push(s); }
}
```

### Hash of the secret (server contract)

```javascript
const hex = [...crypto.getRandomValues(new Uint8Array(32))].map(b => b.toString(16).padStart(2, "0")).join("");
const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(hex)))]
  .map(b => b.toString(16).padStart(2, "0")).join("");   // equals provision.sh: sha256 of the ASCII hex text
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Web Serial only in Chromium | Firefox 151 desktop ships it, with add-on-style permission prompts | 2026-05 (Mozilla Hacks announcement) | D-01's "Firefox gets the Chromium message" is out of date; feature detection decides |
| `nvs_partition_gen.py` was the implementation inside ESP-IDF | In IDF v5.3.1 the script is a 12-line wrapper around the pip module `esp_idf_nvs_partition_gen` | IDF 5.x | The CI reference is the container's module; format unchanged for this use |
| esptool-js examples use `calculateMD5Hash` with an extra MD5 library | Verify by reading flash back and comparing SHA-256 | n/a (project choice) | One fewer vendored piece |

**Deprecated/outdated:** the milestone research proposal of a `scripts/frame_prep.py` local script and `provision.sh --no-wifi/--json` (`SUMMARY.md`, line 108) is superseded by D-01; do not extend the shell scripts.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Brave and Arc expose `navigator.serial` and work with esptool-js on the owner's machine | Q1 | D-01 names them; if Brave ships it disabled the owner must flip a flag or use Chrome |
| A2 | Chrome's Web Serial drives the USB-Serial/JTAG reset sequence into the ROM loader on the owner's OS and the XIAO boards (EE02 and EE04) | Q1, Q8 | The flow cannot connect; the only fallback is the deferred local helper, so keep NVS builder and server contract transport-independent |
| A3 | `ubuntu-latest` has Node preinstalled | Q2 | Only matters for an optional Node entry point; the gating test uses Playwright |
| A4 | The pinned container's NVS generator produces the same bytes as `esp_idf_nvs_partition_gen` 0.4.0 | Q2 | A format difference would fail the Docker drift job (that is its purpose) |
| A5 | The second board's bootloader and partition table equal the live board's | Q3 | Flashing the wrong bootloader bricks nothing permanently but can boot-loop; the CI `cmp` check removes the assumption |
| A6 | Apache-2.0 vendored code inside the AGPL service is acceptable | Q1 | Compliance rework; owner to confirm (one line) |
| A7 | Total flash plus read-back time is acceptable (tens of seconds) | Q1 | Longer runs would need progress UI and retry design; measure on the bench |
| A8 | The EE04 has no BOOT button, so manual boot-mode entry is not available as a recovery path in an enclosure | Q1 | If the ROM loader cannot be re-entered by reset sequence alone, a failed bootloader write would need a physical step |
| A9 | `SKYPANE_PUBLIC_HOST` equals the host the device must poll in production | Pitfall 7 | A wrong base URL on delivered frames; mitigated by displaying and confirming it |
| A10 | A JSON data island is not blocked by the existing CSP | Q8 | Use `data-*` attributes instead |
| A11 | `Cache-Control: no-store` keeps the prepare page out of the bfcache | Q4 | Add a `pagehide` wipe regardless |
| A12 | esptool-js works with Firefox 151 | Q1 | Treat Firefox as unsupported until tried once |
| A13 | `page.pdf` works in the CI headless shell | Q6 | Check the print layout through screenshots with emulated print media instead |
| A14 | Windows/macOS CDC drivers behave the same as the tested Python esptool path | Q1 | Bench item |

## Open Questions

1. **Firefox and browser list (owner).** Firefox 151+ ships Web Serial. Accept any browser exposing `navigator.serial` and say "untested" for Firefox, or keep the "Chromium only" message by user-agent? Recommendation: feature detection, tested on Chrome/Edge, Firefox tried once on the bench, Brave/Arc confirmed by the owner.
2. **Which bytes are "signed" in the browser's eyes.** Add the pinned-modulus check before writing (recommended, cheap, mirrors `server/firmware/image.py`), or full RSA-PSS verification in WebCrypto (stronger, unverified here), or neither (trust the companion)? A compromised companion could otherwise install an attacker-signed image on a frame whose later OTAs then trust the attacker's key.
3. **Default preparation cannot show first contact.** With no Wi-Fi, today's firmware stops at `step=config`, so TOOL-04 is observable only for bench frames with Wi-Fi in Phase 74; the frame also shows whatever the fault screen is for `config`. Is that acceptable for D-09/D-13, with the full proof deferred to Phase 77 (as `ROADMAP.md` already says for the hand-over)?
4. **Stable id and label size.** Pending ids change at pairing. Use a MAC-derived short id (recommended) or store a label id? What is the physical label size and printer (drives `@page`)? Print the id in clear next to the QR?
5. **Main `nvs` erase.** Erase it for new and pending frames (recommended: a frame that carries another server's token or counters is not "blank") and keep it for a replaced registered frame? Bench-check how the firmware reacts when a stale token meets a re-created pending row.
6. **Device base URL source.** Derive from `SKYPANE_PUBLIC_HOST` (documented as convenience only) or introduce one explicit setting for the base URL the console writes into frames?
7. **Deploy timing against the Phase 47.1 gate.** The registry extension runs inside `activate.sh`'s firmware import and the companion gains routes; no poll response changes. May PRs 1 to 3 deploy before the gate (needs the owner's agreement per `ROADMAP.md`)?
8. **Pack storage.** `meta` row now (no schema step, recommended) versus a table later. Also: is the optional note enough for "a pack that differs from the standard one"?
9. **Second type bootloader.** Approve the CI equality check, or publish the second board's own three files as separate assets?
10. **Wrong board selected.** Both boards are ESP32-S3 and `SIGNING.md` says images of the two boards pass each other's structure checks. Surface the device's `X-Hw-Type` claim mismatch in the first-contact panel (needs the claim to be stored, today "never stored")? Or accept it as an administrator error caught at the first image?
11. **Replacement of a registered frame.** Should it also revoke the stored token and force re-enrolment, or keep the token as `replace-secret` does today?
12. **Where the entry point lives.** A button on the Fleet page ("Prepare a frame") rather than a new navigation tab (`CONSOLE_NAV_ENTRIES` has six); confirm.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Node.js | Optional local NVS/protocol runner; this research's prototypes | ✓ | v22.22.3 | Playwright runs the same modules in CI |
| Python | Server, tests, reference NVS tool | ✓ | 3.14.7 | — |
| Docker CLI | Real NVS command (`espressif/idf:v5.3.1`) in the drift job and `provision.sh --dry-run` parity | ✓ CLI 29.4.3; daemon **not running** in this session | — | CI runs it (`firmware.yml` already builds with Docker on ubuntu-latest) |
| esptool (Homebrew) | The recorded hardware session; local cross-checks | ✓ | 5.4.0 in the Homebrew Cellar; `BRINGUP-LOG.md` recorded 5.3.1 | — |
| `gh` | Release asset inspection | ✓ | — | — |
| Chromium with Web Serial | The administrator's machine | ✓ per D-01 (owner), not testable here | — | Chrome or Edge |
| Playwright Chromium headless shell | Browser tests | ✓ in CI (`ci.yml`); local runs are not the gate | — | — |
| Real frame (EE04 or spare board) | Hardware session | ✗ in this session (forbidden to touch) | — | The fake chip covers protocol only |

**Missing dependencies with no fallback:** none for planning; the hardware session needs the owner and a bench board.
**Missing dependencies with fallback:** Docker daemon locally (CI has it).

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9 with xdist/cov/socket guard; pytest-playwright for `@pytest.mark.browser`; shell scripts for Docker-backed firmware checks (`firmware/tests/*.sh`) |
| Config file | `pyproject.toml` (`[tool.pytest.ini_options]`); shared app-server fixtures in `companion/conftest.py` and `test-support/companion_app_server.py` |
| Quick run command | `pytest -n auto companion/test_prepare_*.py server/test_fleet_ops_prepare.py` (new files) |
| Full suite command | `./scripts/run-all-tests.sh` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TOOL-01 | Flow flashes five regions on the fake chip and commits once | browser E2E, real esptool-js, fake port | `pytest -m browser companion/browser/test_browser_frame_prep_flow.py` | ❌ Wave 0 |
| TOOL-01 | Release picker lists only non-bench releases with a complete frame set | unit + HTTP | `pytest companion/test_prepare_manifest.py` | ❌ |
| TOOL-02 | Secret/Wi-Fi canaries absent from traffic, logs, audit, `fleet.db`+WAL, DOM, storage; scanner non-vacuous | browser E2E + canary control | `pytest -m browser companion/browser/test_browser_frame_prep_no_secret.py` | ❌ |
| TOOL-02 | `sha256(secret)` stored equals hash of the secret decoded from the chip's flash | browser E2E | same file | ❌ |
| TOOL-02/08 | NVS builder equals the real tool on all vectors | browser (served module) + Docker drift script | `pytest -m browser companion/browser/test_browser_nvs_golden.py`; `sh firmware/tests/check_nvs_golden.sh` | ❌ |
| TOOL-03 | Live MAC refused at check and commit, also with replace; unreadable `fleet.db` fails closed | unit + HTTP | `pytest server/test_fleet_ops_prepare.py companion/test_prepare_routes.py` | ❌ |
| TOOL-03 | Duplicate MAC refused without replace; replace pending and registered semantics; retired refused | unit | same | ❌ |
| TOOL-03 | A failed flash (link drop, read-back mismatch, wrong chip) sends no commit and leaves `fleet.db` untouched | browser fault injection | `test_browser_frame_prep_faults.py` | ❌ |
| TOOL-03 | Commit is idempotent for the same (mac, hash); concurrent commits have one winner | unit (threads) | `server/test_fleet_ops_prepare.py` | ❌ |
| TOOL-04 | Status states waiting/enrolled/seen/paired/missing from real pending rows driven by the real device server | HTTP integration | `pytest companion/test_prepare_status.py` | ❌ |
| TOOL-05 | Label page: id, type, QR decodes to the pairing URL, no secret/code/MAC; print layout single page | HTTP + browser print | `pytest companion/test_prepare_label.py`, `-m browser ...label_print` | ❌ |
| TOOL-06 | Two frames in a row: fresh secrets, typed MAC mismatch blocks writes, no carry-over | browser E2E | `test_browser_frame_prep_batch.py` | ❌ |
| TOOL-07 | Pack snapshot in `meta` matches the type's profile; note capped; written in the commit transaction | unit | `server/test_fleet_ops_prepare.py`, `server/test_hardware.py` | ❌ / ✅ (extend) |
| TOOL-08 | Validator parity through real `provision.sh --dry-run` | Docker job | `sh firmware/tests/check_prepare_validation_parity.sh` | ❌ |
| matrix | Every new route has a row; anonymous/user/admin outcomes; CSRF; throttle | existing matrix harness | `pytest companion/test_access_matrix.py` | ✅ (add rows) |
| CSP | Prepare page keeps the default policy; vendored bundle byte-pinned and scanned; module imports allowed | HTTP | `pytest companion/test_vendored_esptool_js.py companion/test_page_policy_headers.py` | ❌ / ✅ |
| i18n | Every new message has French; wording sweep green | existing | `pytest companion/test_console_wording_sweep.py companion/i18n*` | ✅ |
| freeze | Poll responses unchanged | existing | `pytest stub-server/test_phase47_freeze.py` | ✅ |

### Sampling Rate
- **Per task commit:** the new focused test file(s) plus `pytest -n auto companion/test_access_matrix.py`.
- **Per wave merge:** `./scripts/run-all-tests.sh`, ruff, mypy, `scripts/check_function_size.py`, `scripts/check_comment_history.py check`, `scripts/exposure_scan.py tree`.
- **Phase gate:** full suite green, the Docker NVS drift job green in CI, then the recorded EE04 hardware session before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `test-support/fake_esp32s3.js` (fake chip and port, browser-compatible: `DecompressionStream`, no Node built-ins)
- [ ] `companion/testdata/frame_prep/` golden vectors from the real command, plus `firmware/tests/check_nvs_golden.sh`
- [ ] Playwright fixture that injects the fake `navigator.serial` and exposes the chip's flash to the test
- [ ] No-secret scanner helper with a negative control
- [ ] Access-matrix rows for the seven routes

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (existing) | Auth0 sign-in, admin role required; no new credential |
| V3 Session Management | yes (existing) | Companion sessions; CSRF token on both POST routes |
| V4 Access Control | yes | `ADMIN_ONLY` routes, default-deny table, access-matrix rows |
| V5 Input Validation | yes | MAC regex via `fleet_db.is_mac`, 64-hex hash, type from `hardware.available_types()`, tag by `RELEASE_TAG_RE`, file names by bare 64-hex only, capped note, form cap 8 192 bytes |
| V6 Cryptography | yes | `crypto.getRandomValues` for the secret, `crypto.subtle.digest` for SHA-256; no hand-rolled cryptography (the CRC-32 is a checksum, not a security control) |
| V7 Error handling and logging | yes | Fixed-string errors, method-and-path-only access log, audit rows without hash or secret |
| V8 Data protection | yes | Secret and Wi-Fi in a JS closure only; `no-store` on the page and the JSON routes |
| V12 Files and resources | yes | `files/<sha256>.bin` serves only registered frame-set hashes; no path is built from request text |
| V14 Configuration | yes | Default CSP unchanged (`script-src 'self'`); optional `Permissions-Policy: serial` narrowing |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Cross-site request to `commit` registering an attacker's hash | Tampering / Spoofing | Per-session CSRF token + Origin/Sec-Fetch-Site gate (existing dispatcher) |
| Registration or replacement of the live frame | Tampering / DoS | Server-side live detection (`state_path "."`, `live_frame_macs.json`), fail closed, typed-back MAC, hard reset after a refusal |
| Compromised or tampered firmware bytes served by the companion | Tampering / Elevation | SHA-256 against the manifest before and after writing, pinned signing-key modulus check, optional RSA-PSS verification; unsigned images abort at boot (`SIGNING.md`) |
| Secret disclosure through logs, URLs, DOM or storage | Information disclosure | Never sent; closure-only; tracing off; canary test over every channel |
| Replay or double submission of `commit` | Repudiation / Tampering | Idempotent on the same (mac, hash); `BEGIN IMMEDIATE` re-check; audit row per outcome |
| Host-header injection into the QR URL | Spoofing | Origin from configuration (`SKYPANE_COMPANION_PUBLIC_URL` / host setting), never from the request |
| Path traversal on the file route | Tampering | Exact 64-hex match against registered hashes, same shape check as `firmware_image_path` |
| Wrong device flashed | Tampering | MAC read from the chip, server verdict, typed-back MAC, no writes before confirmation |

## Sources

### Primary (HIGH confidence)
- Repository files read this session: `firmware/provision.sh`, `flash.sh`, `flash-second.sh`, `SIGNING.md`, `partitions.csv`, `main/enrol_secret.c`, `main/creds.c`, `main/nvs_schema.h`, `main/validate.c`, `main/state_machine.c`, `main/wifi.c`; `stub-server/fleet_cli.py`, `byos_server.py`; `server/firmware/registry.py`, `cli.py`, `image.py`; `server/fleet_ops.py`, `fleet_db.py`, `fleet_db_migrations.py`, `device_dirs.py`, `hardware.py`, `pairing/code.py`; `scripts/fw_publish_signed.py`, `fw_release_assets.py`, `fw_release_manifest.py`, `exposure_scan.py`; `companion/routes.py`, `route_types.py`, `console/routes.py`, `console/pairing.py`, `page_policy.py`, `static_files.py`, `app.py`, `audit.py`, `throttle.py`, `oidc.py`; `.github/workflows/firmware.yml`, `firmware-release.yml`, `deploy.yml`; `deploy/Caddyfile`, `skypane.env.example`, `deploy/README.md`; `hardware/BRINGUP-LOG.md`, `BOM.md`; `ARCHITECTURE.md`; `companion/static/vendor/leaflet/VENDOR.md`, `companion/test_vendored_leaflet.py`, `companion/test_access_matrix.py`.
- esptool-js 0.7.1 npm tarball (extracted in an isolated scratch directory): `lib/esploader.js`, `lib/webserial.js`, `lib/reset.js`, `lib/targets/esp32s3.js`, `bundle.js`, `package.json`, `LICENSE`.
- ESP-IDF v5.3.1 `components/nvs_flash/nvs_partition_generator/nvs_partition_gen.py` (wrapper) and `tools/requirements/requirements.core.txt`, fetched from the tag; `esp_idf_nvs_partition_gen` 0.4.0 source and output (run locally).
- Released fw-v1.2.2 assets (bootloader, partition table, `ota_data_initial`, both app images) downloaded into an isolated scratch directory and decoded.
- MDN Web Serial API (secure context, user activation, `Permissions-Policy: serial`, `getPorts`).

### Secondary (MEDIUM confidence)
- github.com/espressif/esptool-js README (browser support, example options).
- caniuse.com/web-serial; hacks.mozilla.org/2026/05/web-serial-support-in-firefox/ (Firefox 151 desktop).
- PyPI JSON for qrcodegen 1.8.0 (MIT) and the vendored wheel contents.

### Tertiary (LOW confidence)
- Brave and Arc Web Serial status: no authoritative current source found (a 2021 discussion suggests Brave once disabled it); marked A1.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH for esptool-js and the NVS builder (inspected and executed); MEDIUM for qrcodegen (hash and import verified, legitimacy check says SUS only for missing download data)
- Architecture: HIGH for registry, server and route design (read against the code); MEDIUM for the browser page flow until the hardware session
- Pitfalls: HIGH for the repository-derived ones, MEDIUM for browser-behaviour ones (bfcache, throttling)

**Research date:** 2026-12-02
**Valid until:** 2026-12-30 (esptool-js and Firefox support are moving; re-check esptool-js and the browser list before the vendoring PR)
