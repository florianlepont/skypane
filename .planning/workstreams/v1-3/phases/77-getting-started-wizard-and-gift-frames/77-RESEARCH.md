# Phase 77: Getting-Started Wizard - Research

**Done:** 2026-12-15, on main after PR 1072
**Question:** how to build the journey of 77-CONTEXT.md (D-01 to D-18) on the
code as it is, and what stays open.

## 1. Email check and sign-in from the welcome QR (D-04, D-09, D-16, D-17)

The administrator creates every account beforehand in the Console
(invitation); the wizard creates no account.

What exists:
- `companion/auth0_management.create_invitation()` (Console invitation)
  creates the Auth0 database user and a password-change ticket
  (`mark_email_as_verified: true`); the Console shows or re-sends that link.
- `companion/sign_in.py` admits an identity only when a local `users` row
  matches its verified email (`fleet_sessions.sign_in_user`).

Proposed flow (no Auth0 setting change, no account creation):
1. `GET /welcome/<token>`: landing page (D-15) if the token's hash matches an
   unclaimed frame, else a neutral "this code is no longer valid" page.
   The token is kept in a short-lived, HttpOnly cookie, never in a log.
2. `POST` the email form (D-16): look the address up in the local `users`
   table (active rows only).
   - unknown: the page answers "Cette adresse n'a pas d'invitation. Vérifiez-la
     ou demandez une invitation." and claims nothing.
   - known: redirect to the normal sign-in with `login_hint` and the wizard as
     next page. A person who never set a password uses the invitation link
     they received (Auth0 "forgot password" works too); the wizard never
     issues a ticket, so a frame holder cannot reset anyone's password.
3. First successful sign-in carrying a valid token cookie: the frame's owner
   is set to this user and the token hash is deleted, in one transaction
   (claim at sign-in, not at form submit, so a typed address claims nothing).
- The email answer reveals whether an address is invited; only someone
  holding an unclaimed frame's token can ask, and the POST is throttled per
  token and per address like the pairing code.

## 2. Claim token (D-08)

- The enrolment secret is generated in the administrator's browser
  (`companion/static/frame-prep/nvs-image.js`, `newSecretHex`), written to
  the `secret` NVS partition with `api_base`, and only its SHA-256 reaches the
  server (`server/fleet_ops.py`). The claim token follows the same path: a new
  NVS string key (`claim`, 16 random bytes in base32, 26 characters), its hash
  sent with the prepare request, stored on the pending row in `fleet.db`.
- Firmware older than the release that reads `claim` ignores the key
  (nvs-image.js already documents unknown keys as ignored).
- The welcome QR URL is `<public origin>/welcome/<token>`; the short code under
  it is the token's first 8 characters plus the frame's label id, typed at
  `/welcome`.
- The label (Phase 74) keeps carrying no secret.

## 3. Welcome screen on the panel (D-02)

- Drawn by the firmware like the Wi-Fi setup screen: fixed text as a mask
  generated in CI (`firmware/tools/gen_fault_screen.py`), runtime QR from the
  NVS token. Look chosen: variant A (grey field). A parallel thread is
  redesigning all panel screens ("one family, giant title"); the welcome
  screen follows that family if Florian approves it (style change only).
- Trigger: first boot after preparation with no network and an unclaimed
  token in NVS draws the welcome screen, sets an NVS flag, and goes to deep
  sleep with no timer. The next power-on (reset reason power-on, flag set)
  opens Wi-Fi setup mode directly (76 D-02 already opens it for a frame with
  no network). To check on the bench: the EE02 kit's power switch and the
  self-test of 74.1 that also runs at first start.

## 4. Fast first contact (D-10)

- The firmware already accepts any `sleep_s` from 1 to 86400 s
  (`firmware/main/validate.c`); only the server enforces 60 s
  (`WAKE_INTERVAL_MIN_S`) and 300 s for a pending frame
  (`server/pairing/code.py`). So the fast cadence is server-only: while the
  frame is claimed and the wizard has not reached "first image", answer
  `sleep_s` 15 for at most 10 minutes after the first check-in, then the
  normal cadence. No firmware change.
- The 13.3" panel's refresh spacing (57 s) still applies to redraws, not to
  check-ins.

## 5. Wizard state (D-11)

Each step reads real state, nothing new to keep except the step pointer is
derived: claimed (owner set), Wi-Fi done (first check-in after the claim),
place and look saved (existing settings), first image delivered (existing
delivery record). Pages: one route per step under `/start/`, server-rendered,
working without script; the Wi-Fi waiting page refreshes itself.

## Open

- O-1: the accepted risk of section 1 (email not proven). Alternative: send
  the ticket by email instead of redirecting (one more step for the person).
- O-2: names (D-05) for existing users: empty until they edit them.
- O-3: what happens if someone else claimed the frame first: the
  administrator dissociates it in the Console, which issues a new token on
  the next preparation (needs the USB flow), or a Console action "new welcome
  code" that the frame fetches at its next check-in (firmware change).
