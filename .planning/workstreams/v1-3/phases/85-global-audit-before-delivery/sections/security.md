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

- Reactive cadence: `server/fast_checkins.py`, `companion/fast_arming.py`,
  `server/check_interval.py`, `server/wizard_fast.py`, the display path of
  `stub-server/byos_server.py`.
- Feedback, exports and telemetry: `companion/tester_feedback.py`,
  `companion/feedback_snapshot.py`, `server/feedback.py`,
  `companion/console/retours.py`, `companion/pages/retours_page.py`,
  `companion/pages/home_feedback.py`, `companion/console/csv_export.py`,
  `companion/health_csv.py`, `companion/console/export.py`,
  `companion/export_api.py`, `server/history_export.py`,
  `server/diag_report.py`.
- Account and data deletion: `companion/account_delete.py`,
  `server/account_deletion.py`, `companion/identity_delete.py`,
  `companion/step_up.py`, `server/fleet_db.py` (user deletion),
  `server/fleet_sessions.py`.
- Phase 66 baseline: every file changed under `companion`, `server`,
  `stub-server`, `deploy`, `firmware`, `.github` and `scripts` between the last
  commit of 2026-11-27 and the audited tip (1562 files, 711 outside tests),
  read by area as listed below; `deploy/ops/skypane_ops.py` and
  `deploy/skypane-ops.service` (new since then).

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
- The local worktree is a shallow checkout, so the list of changes since
  2026-11-27 and the history secret scan were taken from a separate full
  clone of the public repository in a temporary directory (GitHub only, not
  the production host).
- `scripts/run-all-tests.sh -- companion -k "access or matrix or feedback or
  export or delete or fast"`: 4218 passed, 1 skipped, 1 failed. The failure is
  a test about the owner's legal-reading checklist item, unrelated to
  security, already corrected on `main` by #1163 after this worktree was cut.
- `scripts/exposure_scan.py` (value-free) over the tree and the full history;
  counts only below.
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

### Reactive cadence

- [x] Arming is written only by the companion after the access gate, for the
  frame the matched path resolved to (owner, co-manager or administrator);
  automatic page refreshes do not arm.
- [x] The window starts at the frame's own authenticated check-in and is
  bounded: an arming expires if no check-in picks it up, the window lasts a
  fixed time from its start, and the battery-empty hold and quiet hours are
  applied after it. A frame's request only reads and writes its own state
  directory.
- [x] The pending wizard frame's fast window starts only on a check-in that
  reports, in the closed X-Diag grammar, a join of a network typed on its own
  setup page.

### Feedback, exports and telemetry

- [x] Feedback POST and dismiss: device-scoped to owner or co-manager (no
  administrator bypass), anti-forgery token, 1000-character limit, rate limit,
  frame snapshot built from an allow-list.
- [x] Feedback text escaped on Home (textarea), in the Console list and the
  message page (pre-wrap text, never a link).
- [x] CSV downloads (feedback, health) neutralise cells starting with `=`,
  `+`, `-`, `@`, tab or carriage return; administrator-only; one audit row per
  download with scope and row count only.
- [x] The bearer-token export API: header-only authentication, constant-time
  comparison, failures throttled before comparison.
- [x] Telemetry pages are per frame through the device scope; the access
  matrix tests cover co-manager reach.

### Account and data deletion

- [x] The account deleted is always the caller's own (user id from the
  session); the POST needs a signed-in session and the anti-forgery token.
- [x] The last active administrator is not offered the action and is refused
  by the store.
- [x] One transaction removes sessions, co-manager rows, places, feedback
  rows and the user row, retires owned frames and wipes their directories;
  the audit log keeps redacted rows only.
- [x] The identity-provider deletion runs after the local commit; its failure
  is audited with a reason only.
- [x] A deleted person's session cookie no longer resolves (sessions deleted
  in the same transaction).
- [x] Whether a fresh sign-in (step-up) is required before deletion.

## Phase 66 baseline

Changed files since 2026-11-27 were read per Phase 66 area and the Phase 66
check list re-run on them.

- **Sign-in and sessions** (`companion/sign_in.py`, `oidc.py`, `auth.py`,
  `login_page.py`, `next_route.py`, `sign_in_config.py`, `step_up.py`,
  `server/fleet_sessions.py`): [x] PKCE, state, nonce and claim checks
  unchanged; [x] step-up binds the attempt to the starting user and checks a
  fresh `auth_time`; [x] an unknown subject is linked only through a verified
  address to an enabled, unlinked local row.
- **Roles and default-deny** (`companion/routes.py`, `route_types.py`,
  `access.py`, `device_scope.py`, `page_policy.py`): [x] a route cannot be
  built without an access policy; [x] the access matrix tests enumerate the
  registered table and passed in the run above; [x] every POST carries the
  anti-forgery token except the public getting-started email POST, which is
  only answered when the SameSite=Lax welcome cookie is present and passes the
  POST origin check.
- **Device protocol and enrolment** (`stub-server/byos_server.py`,
  `byos_identity.py`, `byos_wizard.py`, `byos_calibration.py`,
  `byos_sleep.py`, `server/pairing/`, `server/device_policy.py`,
  `firmware/main/api_client.c`, `creds.c`, `enrol_secret.c`, `validate.c`):
  [x] new answer fields (Wi-Fi change, wizard screens, calibration) are
  computed for the authenticated frame only; [x] X-Diag stays a closed
  grammar; [x] pairing code alphabet, length, lifetime and throttles
  unchanged.
- **Firmware signing, update and rollback** (`firmware/main/ota.c` and
  `ota_policy.c` unchanged; `ota_policy.h`, `server/firmware/`,
  `firmware/SIGNING.md`, `sdkconfig.defaults`, `partitions.csv` changed):
  [x] signature check on the device unchanged; [x] server changes choose which
  signed release is offered (promotion, breaker, per-frame facts) and cannot
  bypass the device check; [x] the configuration changes raise the socket
  table and the request-header limit for the setup page only.
- **Companion inputs** (new routes of the wizard, Wi-Fi change, feedback,
  account, preparation and calibration): [x] closed forms, length limits,
  escaping, no request text in redirects or logs, as listed per surface above.
- **Server, deploy, CI and dependencies** (`.github/workflows/ci.yml`,
  `deploy.yml`, `firmware.yml`, `firmware-release.yml`,
  `frame-prep-tools.yml`, `deploy/` units, `Caddyfile`, `activate.sh`,
  `deploy.sh`, `provision.sh`, `deploy/ops/`): [x] read-only token at
  workflow level, actions pinned by commit hash, no `pull_request_target`;
  [x] the production deploy stays bound to the reviewer-gated environment;
  [x] both lock files hash every entry (no VCS or URL dependency) and CI
  installs with `--require-hashes`; [x] Dependabot now opens weekly update
  PRs for pip and actions; [x] which jobs can reach the self-hosted runner on a
  pull request; [x] the new owner command endpoint and its unit.
- **Secrets, backups, logs and data** (`deploy/backup/`, logging call sites
  of the new modules, `COMPLIANCE.md` retention table): [x] no token, code,
  address or network value in new log lines; [x] backups keep deleted
  accounts' rows until they roll off, as COMPLIANCE.md states; [x] secret scan
  below.

### Phase 66 low items, re-checked

| 66 item | State on 2026-12-17 |
|---------|---------------------|
| DP-2 (device token stored in clear) | still present |
| DP-3 (device-supplied telemetry text logged as sent) | still present |
| DP-5 (software-only anti-rollback) | still present (update policy code unchanged) |
| DP-6 (no rate limit on enrolment at the proxy) | still present |
| DP-7 (checkout credentials persisted in the chain check) | still present |
| C-02 (inline styles allowed by the content policy) | still present |
| D-2 (no checksum check between release download and transfer) | still present |
| D-3 (build image pinned by tag) | still present |
| D-4 (no known-vulnerability check) | partly addressed: weekly Dependabot update PRs; no scheduled vulnerability check in CI |
| D-5 (companion unit has no IP filter) | still present |
| D-6 (no request body limit at the proxy) | still present for the companion and device sites; a limit exists only for the new owner command path |
| S-7 (maintainer contact in history) | still present; one contact address on the project's own domain is also on a public page (reported to the owner by file and line) |
| A-01, DP-1, DP-4, DP-8, C-01, C-03, C-04, S-1, S-4, S-5, S-6 | not re-verified line by line: their modules were not reworked in a way that touches them; no sign of worsening seen |

No Phase 66 item has worsened.

## Secret and personal-data scan

`scripts/exposure_scan.py`, value-free, counts only:

- Tree: 197 hits (154 e-mail, 20 public IPv4 literal, 22 assigned-secret
  pattern, 1 bearer pattern). Every assigned-secret and bearer hit outside
  tests was read: constant names (environment variable names, a route, a data
  attribute) or prose; test hits are fixtures. E-mail hits outside tests and
  planning notes are reserved test domains, one data-source contact and one
  project contact on a public page.
- Full history (separate full clone): 579 hits (504 e-mail, 41 public IPv4
  literal, 33 assigned-secret pattern, 1 bearer pattern). The extra
  assigned-secret hits outside tests are environment variable names.
- No secret, token or key value found in the tree or the history.

## Result

findings recorded

Not checked by this plan: the firmware host tests and the release signing
run on CI only; no repository or environment setting on the forge was read
(the fork-approval setting, the `CI_RUNS_ON` variable, environment
reviewers); the production host was not contacted, so no deployed unit or
setting was confirmed; no outside penetration test.

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| SEC-01 | security | low | Data at rest on the frame: the secret NVS partition holds the home Wi-Fi password, the enrolment secret and the claim token in clear (no flash or NVS encryption, `firmware/sdkconfig.defaults` lines 30-39, `firmware/partitions.csv` secret partition). Frames now leave the owner's home. Recommendation: say in the tester guide and COMPLIANCE.md that a returned or disposed frame is reset first, and plan NVS encryption with the v1.5 firmware work. | v1.5: D-08 | - |
| SEC-02 | security | medium | Account deletion without a fresh sign-in: `companion/account_delete.py` `handle_delete` (POST `/account/delete`) runs the irreversible deletion on the session and anti-forgery token alone, while password and address changes go through `companion/step_up.py`. Recommendation: route deletion through the same step-up purpose mechanism; test that a stale session cannot delete. | fixed | #1166 |
| SEC-03 | security | medium | Self-hosted runner reach on pull requests: the fork guard (`head.repo.full_name == github.repository`) is on three jobs of `.github/workflows/ci.yml` but not on its `test` job (which runs under `always()`), nor on the jobs of `firmware.yml` and `frame-prep-tools.yml`, which all take `vars.CI_RUNS_ON`. A fork pull request can reach the runner VM when that variable is set, unless the forge's approval setting stops it. Recommendation: add the guard to every job that can run on the self-hosted runner and a `deploy/tests` check that enforces it. | fixed | #1166 |
| SEC-04 | security | medium | Owner command endpoint: `deploy/ops/skypane_ops.py` with `deploy/skypane-ops.service` gives a root-equivalent shell over HTTPS on the companion hostname behind one long-lived bearer token, outside the reviewer-gated deploy path; command text is logged to the journal (first 300 characters). Recommendation: keep the unit disabled except during an operator session, rotate the token after each session, do not put secrets in command text, and record the residual risk in SECURITY.md. | fixed | #1166 |
| SEC-05 | security | high | Getting-started address step (held until deployed): it issued the password-setting step for an invited, never-signed-in address without proof that the person controls that mailbox. Fixed by asking for a 6-digit code that Auth0 e-mails to the address first (`companion/welcome_code.py`, tests `companion/test_welcome_code.py`); deployed 2026-12-18 (main b93639a). | fixed | #1165 |
