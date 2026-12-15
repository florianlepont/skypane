# Phase 77: Getting-Started Wizard - Research

**Done:** 2026-12-15, on main after PR 1072; updated the same day for the
one-QR journey (77-CONTEXT D-21 to D-27)
**Question:** how to build the journey of 77-CONTEXT.md (D-01 to D-18) on the
code as it is, and what stays open.

## 1. Email check and sign-in after the frame's Continuer button (D-04, D-09, D-16, D-17, D-21)

The administrator creates every account beforehand in the Console
(invitation); the wizard creates no account.

What exists:
- `companion/auth0_management.create_invitation()` (Console invitation)
  creates the Auth0 database user and a password-change ticket
  (`mark_email_as_verified: true`); the Console shows or re-sends that link.
- `companion/sign_in.py` admits an identity only when a local `users` row
  matches its verified email (`fleet_sessions.sign_in_user`).

Proposed flow (no Auth0 setting change, no account creation):
1. `GET /welcome?t=<token>`, the link of the frame page's Continuer button:
   the email page (D-16) if the token's hash matches an unclaimed frame, else
   a neutral "this code is no longer valid" page. The landing page is now
   served by the frame (section 6).
   The token is kept in a short-lived, HttpOnly cookie, never in a log: it
   rides in the query key `t`, which the companion log strips and the
   companion Caddy log filter deletes (a path segment would be logged).
   The companion origin is not the device API origin in NVS: 77-07 must
   give the frame the companion origin.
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
- The frame builds `<companion origin>/welcome?t=<token>` from NVS and puts it behind
  the Continuer button of its own Connecté page (D-23). No QR code carries
  it. The page is served on the frame's own network to the phone that just
  typed the Wi-Fi password, so the token is exposed to no one else.
- The label (Phase 74) keeps carrying no secret.

## 3. Welcome screen on the panel (D-22)

- Drawn by the firmware like the other fixed screens: the casing drawing and
  the line are masks generated in CI (`firmware/tools/gen_fault_screen.py`),
  no runtime QR. Source picture: the dithered render of the casing back
  (mockup generator kept with the masks), switch in yellow, ring in red,
  board in green, 1200x1600 and 800x480.
- Trigger: first boot after preparation with no network and an unclaimed
  token in NVS draws the welcome screen, sets an NVS flag, and goes to deep
  sleep with no timer. The next power-on (reset reason power-on, flag set)
  opens Wi-Fi setup mode directly (76 D-02 already opens it for a frame with
  no network), which shows the Wi-Fi QR. To check on the bench: the EE02
  kit's power switch and the self-test of 74.1 that also runs at first start.
- "POURSUIVEZ SUR VOTRE TÉLÉPHONE" (D-24) is a server-drawn status screen
  (`server/plane/render/giant/status.py` family) sent while the wizard is
  between Wi-Fi and Couleur; the firmware needs nothing for it.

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
delivery record). Pages: one route per step under `/start/` (email, name, place with its
sub-pages, style, colour, ready), server-rendered, working without script.
The Wi-Fi steps live on the frame (section 6). The place maps reuse the Place
page's map (`companion/static/place-map.js`, OpenStreetMap tiles already
allowed by the page policy): full-screen map, floating bottom card, as the
Place page already does on a phone.

## 6. Pages served by the frame (D-23)

What exists: the Phase 76 portal (`firmware/main/setup_portal.c`,
`setup_page.h`) serves the network list, Autre réseau, the password page and
a "C'est enregistré" page, then the frame leaves setup mode and tries the
network. `wifi_setup.c` already runs the radio in APSTA mode.

Changes:
- Bienvenue page first (D-15): the A320 picture as one small WebP or SVG in
  flash, the movement in CSS; budget to check against the app partition.
- Trial join while the frame's network stays up: after the password, the
  frame joins the home network in APSTA and the page polls a small status URL
  (`/status`: trying, joined, refused, not found) every second, then shows
  Connecté or Mot de passe refusé. On refusal the frame forgets the
  password and stays in setup mode (Réessayer). Known ESP32 limit: the
  frame's network moves to the home network's channel, so the phone may drop
  for a moment; the page must retry its poll quietly.
- Connecté page: Continuer = `<companion origin>/welcome?t=<token>` (section 2). The
  frame closes its network a short time after Connecté is shown (or when the
  phone fetches a `/bye` URL on tap), so the phone returns to its usual
  network and the link opens on the internet.

Bench questions (EE04, iPhone and Android, as the 76 phone matrix):
- B-1: does the APSTA trial join keep the phone connected long enough to
  show the result?
- B-2: in the iPhone captive sheet, does Continuer open the link in Safari,
  or must the page say "open in Safari" (76 bench: the sheet may not open by
  itself)?
- B-3: flash budget of the Bienvenue picture.

## Open

- O-1: the accepted risk of section 1 (email not proven). Alternative: send
  the ticket by email instead of redirecting (one more step for the person).
- O-2: names (D-05) for existing users: empty until they edit them.
- O-3: what happens if someone else claimed the frame first: the
  administrator dissociates it in the Console, which issues a new token on
  the next preparation (needs the USB flow), or a Console action "new welcome
  code" that the frame fetches at its next check-in (firmware change).
- O-4 (settled by D-28): resume QR on the POURSUIVEZ panel. Server side:
  while a frame has joined Wi-Fi and is unclaimed, each POURSUIVEZ render
  uses a resume code (random, single use, hash stored on the frame row,
  replaced at each render, gone at claim) at `/r/<code>`, which accepts it
  like a claim token; once claimed, the QR points to `/start` with no secret.
