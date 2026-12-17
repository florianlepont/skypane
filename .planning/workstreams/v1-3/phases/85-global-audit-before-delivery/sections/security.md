# Area: security

Plan 85-01. Audited on 2026-12-17 from the tree at the tip of `main` on that
day. This file is written for a public repository: it names what was checked
and how, and records medium and low items with category, location and
recommendation only. An unfixed high or critical weakness appears here only
as a placeholder row (`held`), wherever it was found.

## Scope read

Generic file and module names only.

- Wi-Fi setup: the frame's setup access point, captive DNS, setup pages and
  first-setup pages (`firmware/main/wifi_setup.c`, `setup_portal.c`,
  `wizard_portal.c`, `dns_server.c`, `dns_reply.c`, `setup_key.c`,
  `setup_gate.c`, `setup_screen.c`), the server side of a Wi-Fi change
  (`server/wifi_setup_request.py`, `server/wifi_setup_result.py`), the
  companion card and its routes (`companion/wifi_change.py`,
  `companion/pages/wifi_change_card.py`).
- Wizard and first owner: `companion/welcome.py`, `companion/welcome_email.py`,
  `companion/user_pairing.py`, `companion/pair_code_cookie.py`,
  `companion/wizard/`, `companion/pages/wizard_*.py`, `server/wizard_state.py`,
  `server/wizard_fast.py`, `server/fleet_ops.py` (claim functions),
  `server/fleet_sessions.py` (identity linking), `companion/auth0_management.py`
  (ticket helpers), `stub-server/byos_wizard.py`.
- Frame preparation, reset and label: `companion/console/prepare.py`,
  `reset.py`, `prepare_label.py`, `companion/pages/prepare_page.py`,
  `prepare_label_page.py`, `server/label_qr.py`,
  `companion/static/frame-prep/` (secret and claim token generation),
  `firmware/main/enrol_secret.c`, `.github/workflows/frame-prep-tools.yml`.
- Calibration: `companion/console/calibration.py`,
  `companion/console/prepare_calibration.py`,
  `companion/pages/frame_calibration.py`, `prepare_calibration_step.py`,
  `server/frame_calibration.py`, `server/calibration_screen.py`,
  `server/frame_window.py`, `companion/upload_form.py`.
- Access layer for all of the above: `companion/routes.py`,
  `companion/route_types.py`, `companion/access.py`, `companion/page_policy.py`,
  `companion/device_scope.py`.

## Method

- Code and configuration reading of the modules above, on the local tree.
- The registered route table was loaded locally (no server started) and
  listed with method, access level, device scope and anti-forgery flag: 230
  routes, 84 of them POST.
- Existing local tests, unmodified, Python 3.14.6 in the repository's own
  virtualenv (browser tests ran with the local Playwright shell):
  - `scripts/run-all-tests.sh -- companion -k "wifi or wizard or welcome or
    pair or prepare or flash or label or calibration"`: 2515 passed.
  - `scripts/run-all-tests.sh -- stub-server -k "wifi or setup or enrol"`:
    28 passed.
- No request to the production host; no deploy; no workflow run.
- Per-check verdicts are not written next to the checks below: a verdict per
  line would point at an unfixed high or critical item. Medium and low items
  are in the register at the end with their location.

## Checks performed

### Wi-Fi setup

- [x] The setup access point opens only on the frame's own triggers (setup
  key held, or the automatic rule for an unprovisioned frame or repeated
  association failures, with a spacing and a maximum count kept across
  sleeps), and closes at the end of its window, on the wake budget, or after a
  save.
- [x] The access point is WPA2 with a passphrase drawn per window from the
  hardware RNG (noise source enabled while the radio is still off) and shown
  only on the panel; at most two stations.
- [x] No network name or password is written to the frame's log: request
  paths are logged without their query; saves and trial joins log outcomes
  only; the typed password is wiped after it is handed to the driver.
- [x] The frame sends no free text to the server: the X-Diag header is a
  closed allow-list of counters and tokens (`server/diag_report.py`), and the
  device log endpoint is not fed from the setup code.
- [x] Captive DNS: answers A questions with the portal address on the setup
  interface only (wildcard by design, so phones open the page); parser bounds
  on label length, name length, question count and reply size; compressed
  names refused.
- [x] Input limits on the setup form: SSID 1 to 32 bytes, password 8 to 63
  (or none for an open network), control bytes refused, body capped at 512
  bytes, every echoed value HTML-escaped or percent-encoded.
- [x] A Wi-Fi change request can be made or cancelled only by the frame's
  owner, a co-manager or an administrator (device-scoped route, anti-forgery
  token), stores no network value, is refused for firmware that cannot act on
  it, and is handed to the frame once (taken at the check-in that delivers
  it), every action audited.

### Wizard and first owner

- [x] A frame prepared for the wizard is claimed in one transaction that
  deletes the pending row (claim token hash or code), so it has exactly one
  owner; a racing second claim finds no row.
- [x] The welcome token and the resume code: format, hash-only comparison
  against pending frames, uniform refusal page, per-caller and global
  lockouts, short-lived HttpOnly SameSite=Lax cookie, no-referrer, token kept
  out of the request log.
- [x] The pairing code path: session and global throttles before any code is
  evaluated, identical refusal, the refused code kept only in a two-minute
  session-bound cookie.
- [x] The wizard pages under `/start`: signed-in only, shown only to the owner
  of a frame whose wizard is open, writes go to the caller's own account row,
  every POST carries the anti-forgery token.
- [x] The getting-started email step and its sign-in hand-over (address
  check, throttles, what is returned to the browser, how the sign-in that
  follows is linked to a local account).
- [x] The frame's wizard screens carry only the configured companion address
  and the frame's own pairing code; the claim token never leaves the frame.

### Frame preparation

- [x] Every preparation, reset and label route is administrator-only; every
  POST carries the anti-forgery token (route table listing).
- [x] The enrolment secret and the claim token are generated in the
  administrator's browser; the server receives only their SHA-256, and each
  POST refuses any field name outside a fixed list before reading values.
- [x] Reset: replace mode is reachable only from the reset commit route; the
  live frame, retired and unknown frames and another hardware type are
  refused before and inside the commit transaction; refusals are throttled.
  Reset is decided by the chip plugged into the administrator's computer, not
  by a typed address; there is no typed-address step to check server-side.
- [x] The label page shows the label id, type, MAC and the configured public
  origin only, as an inline QR built from module coordinates; no secret, hash,
  name or owner.
- [x] The two jobs of `frame-prep-tools.yml`: read-only token, pinned actions
  (the runner choice is covered in the Phase 66 baseline below).

### Calibration

- [x] All calibration routes are administrator-only with the anti-forgery
  token; the form is closed (no repeated or extra field) and each margin is a
  plain integer from 0 to 200, checked again by the store.
- [x] The calibration photo is read in the administrator's browser only; no
  request carries it (covered by an existing browser test), so no user or
  administrator photo is stored or served by the server.
- [x] The calibration screen window on the device server is bounded in time
  (30 minutes from its first fetch) and capped to a short sleep only while it
  shows.

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| SEC-01 | security | low | Data at rest on the frame: the secret NVS partition holds the home Wi-Fi password, the enrolment secret and the claim token in clear (no flash or NVS encryption, `firmware/sdkconfig.defaults` lines 30-39, `firmware/partitions.csv` secret partition). Frames now leave the owner's home. Recommendation: say in the tester guide and COMPLIANCE.md that a returned or disposed frame is reset first, and plan NVS encryption with the v1.5 firmware work. | to fix | - |
