# Phase 77: Getting-Started Wizard and Gift Frames - Context

**Gathered:** 2026-12-15
**Status:** D-01 to D-07 settled by the owner on 2026-12-15; D-08 onwards proposed, to confirm with the mockups

<domain>
## Phase Boundary

A person who receives a frame goes from the box to the first plane on the wall
with a phone and nothing else: no invitation from the owner, no pairing code.
The frame arrives switched off, its panel showing a welcome screen with a QR
code. Scanning it opens the getting-started wizard, which creates the person's
account, makes them the frame's owner, and walks them through switching the
frame on, its Wi-Fi, its place, its look and its first image.

This replaces the "gift frame" idea of the roadmap (an administrator pairs the
frame and invites the recipient before shipping): there is no pre-registration.
A prepared frame has no owner; the first person who signs up from its welcome
QR code becomes its owner.

Not in this phase: photo-mode steps (v1.4; the step list must accept them later
without a rewrite), a flashing tool for customers, Bluetooth provisioning,
any change to the `/frame-data` page text.
</domain>

<decisions>
## Implementation Decisions

### Owner decisions (2026-12-15)

- **D-01 Journey.** Welcome screen on the switched-off frame, then in the
  wizard: (1) sign up, (2) switch the frame on, (3) Wi-Fi, (4) place,
  (5) look ("Allure"), (6) first image. Every frame has Wi-Fi setup mode
  (Phase 76), so the Wi-Fi step is always there. Open: the owner may move
  place and look before "switch the frame on" so nothing is left to wait for
  after the Wi-Fi (suggested 2026-12-15, not yet answered).
- **D-02 Welcome screen.** At the end of a preparation the frame shows a large
  welcome ("Bienvenue" / "Welcome") and a QR code that opens the wizard; the
  frame is then switched off and the e-ink keeps the screen while it travels.
  Same rules as the other firmware screens: few words, fallback text small at
  the bottom, one language.
- **D-03 No pre-registration, first one owns it.** A prepared frame has no
  owner. The first person who signs up (or signs in) from its welcome QR code
  becomes its owner; after that the QR code no longer gives ownership.
- **D-04 Sign-up is the first step.** The wizard creates the account. The
  account process changes accordingly (today: invitation only).
- **D-05 First and last name.** Asked at sign-up, stored on the account,
  editable in the account settings; shown where a person is named (Users list,
  co-managers).
- **D-06 No pairing step.** The QR code identifies the frame, so the wizard has
  no "enter the code shown on the frame" step. The existing pairing page stays
  for a frame that was reset (Phase 74/76 rules unchanged).
- **D-07 Faster cadence while the wizard waits.** The frame may wake much more
  often than the old 1 min idea while the wizard waits for it (owner: "it can
  wake more often").

### Proposed (to confirm with the mockups)

- **D-08 Claim token.** Each prepared frame gets a random claim token,
  generated on the administrator's machine with the enrolment secret (Phase 74
  flow), written to the frame, carried in the welcome QR URL, and stored on the
  server as a hash only. It is single use and is consumed when the first account
  claims the frame. It never goes on the printed label (Phase 74 rule: the
  label carries no secret).
- **D-09 Sign-up gated by a frame.** Self sign-up is open only through a valid,
  unclaimed claim token. A visitor without one still meets the default-deny
  page; invitations keep working as today. The new account has the ordinary
  user role.
- **D-10 Fast first contact.** Right after the frame joins the new network, it
  stays awake and checks in every 15 s for at most 10 min (the server says when
  to stop, for example once the first image is delivered), then returns to its
  normal cadence. One-off battery cost, measured on the bench.
- **D-11 Steps derived from real state.** Signed up = the account exists and
  owns the frame; Wi-Fi = the frame's first check-in after the claim; place,
  look = saved settings; first image = a delivered image recorded. Leaving and
  coming back resumes at the first unfinished step.
- **D-12 Roles.** Only the owner of a frame that has not finished the wizard
  sees it. A co-manager never does. No Console word (MAC, version, preparation,
  enrolment) appears in the wizard.
- **D-13 `/frame-data`.** The sign-up step links to the signed-in
  `/frame-data` page (what the frame reports, who sees it, how long it is
  kept); roadmap criterion 5 is met there, before the first image.
- **D-14 Firmware release.** The welcome screen and the fast cadence need a
  firmware release after fw-v1.2.7; it follows the Phase 76 rules (EE04 first,
  then the wall frame, then promoted).

### Earlier decisions that bind this phase

- Phase 76: setup mode opens automatically for a frame with no network
  (D-02 there); the captive page is in the companion's look; the password never
  reaches the server; on iPhone the captive sheet may not open by itself
  (bench 14 Dec), so the Wi-Fi step must say how to open the page by hand.
- Phase 74: the label carries no secret; the enrolment secret is stored on the
  server as a hash only.
- Phase 72: the wizard points to `/frame-data` before the first image.
- UI: mockups as images, phone and desktop, before any code; minimal text;
  one step per page; the site's look; native components.
</decisions>

<open>
## Still open

- Order of place and look relative to switching the frame on (D-01).
- What an owner does if someone else claimed their frame first (likely: the
  administrator dissociates it from the Console and gives a new welcome screen).
- How the welcome screen is drawn before shipping (firmware screen with a QR at
  the end of the USB preparation, then switched off) and what the first power-on
  shows (Wi-Fi setup screen directly): confirmed in research on the EE02 power
  switch and the EE04.
- Whether a claim token expires.
- Roadmap and requirements text: WIZ-01 drops "pair", WIZ-02 becomes "the first
  person who signs up from the welcome QR code becomes the owner", success
  criterion 2 rewritten accordingly (to change once D-08 to D-13 are confirmed).
</open>
