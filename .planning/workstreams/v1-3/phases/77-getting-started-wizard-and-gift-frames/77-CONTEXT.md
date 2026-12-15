# Phase 77: Getting-Started Wizard and Gift Frames - Context

**Gathered:** 2026-12-15
**Status:** settled by the owner on 2026-12-15; D-04, D-05, D-09, D-16 and D-17 corrected at 08:24 (accounts stay created by the administrator)

<domain>
## Phase Boundary

A person who receives a frame goes from the box to the first plane on the wall
with a phone and nothing else: no pairing code, no help from the administrator
once the frame is shipped. The administrator creates the person's account
beforehand in the Console (invitation). The frame arrives switched off, its
panel showing a welcome screen with a QR code. Scanning it opens the
getting-started wizard, which asks the email of that invited account, signs the
person in, makes them the frame's owner, and walks them through switching the
frame on, its Wi-Fi, its place, its look and its first image.

This replaces the "gift frame" idea of the roadmap (an administrator pairs the
frame to the recipient before shipping): the frame is not pre-assigned.
A prepared frame has no owner; the first invited person who signs in from its
welcome QR code becomes its owner.

Not in this phase: photo-mode steps (v1.4; the step list must accept them later
without a rewrite), a flashing tool for customers, Bluetooth provisioning,
any change to the `/frame-data` page text.
</domain>

<decisions>
## Implementation Decisions

### Owner decisions (2026-12-15)

- **D-01 Journey.** Welcome screen on the switched-off frame, then in the
  wizard: (1) email of the invited account, (2) switch the frame on, (3) Wi-Fi, (4) place,
  (5) look ("Allure"), (6) first image. Every frame has Wi-Fi setup mode
  (Phase 76), so the Wi-Fi step is always there. Open: the owner may move
  place and look before "switch the frame on" so nothing is left to wait for
  after the Wi-Fi (suggested 2026-12-15, not yet answered).
- **D-02 Welcome screen.** At the end of a preparation the frame shows a large
  welcome ("Bienvenue" / "Welcome") and a QR code that opens the wizard; the
  frame is then switched off and the e-ink keeps the screen while it travels.
  Same rules as the other firmware screens: few words, fallback text small at
  the bottom, one language. Look: the "one family, giant title" style the owner chose
  for all panel screens on 2026-12-15 (replaces variant A): label chip
  NOUVEAU CADRE, giant "BIENVENUE", big QR code, one line, small fallback at
  the bottom (project files ecrans-cadre/maquettes-v1/01-bienvenue-*.png,
  generator sketch ecrans-cadre/mk_render.py; words and sizes may still move).
- **D-03 The frame is not pre-assigned, first one owns it.** A prepared frame
  has no owner. The first invited person who signs in from its welcome QR code
  becomes its owner; after that the QR code no longer gives ownership.
- **D-04 Accounts stay created by the administrator (owner, corrected
  2026-12-15 08:24).** The owner creates every account beforehand in the
  Console, as today (invitation). The wizard creates no account: its first
  step asks the email, checks that it belongs to an invited user, and signs
  the person in the way an invitation does. An unknown email gets "Cette
  adresse n'a pas d'invitation". This replaces the self sign-up written here
  earlier the same morning.
- **D-05 First and last name.** Stored on the account and shown where a
  person is named (Users list, co-managers); asked by the wizard on its own
  page "Votre nom", right after the email page (owner, 2026-12-15) and editable later on the Account page.
- **D-06 No pairing step.** The QR code identifies the frame, so the wizard has
  no "enter the code shown on the frame" step. The existing pairing page stays
  for a frame that was reset (Phase 74/76 rules unchanged).
- **D-07 Faster cadence while the wizard waits.** The frame may wake much more
  often than the old 1 min idea while the wizard waits for it (owner: "it can
  wake more often").

### Accepted by the owner (2026-12-15)

- **D-08 Claim token.** Each prepared frame gets a random claim token,
  generated on the administrator's machine with the enrolment secret (Phase 74
  flow), written to the frame, carried in the welcome QR URL, and stored on the
  server as a hash only. It is single use and is consumed when the first account
  claims the frame. It never goes on the printed label (Phase 74 rule: the
  label carries no secret).
- **D-09 No self sign-up.** Access stays default-deny and invitation-only;
  the claim token only decides which invited account becomes the frame's
  owner. It never creates an account.
- **D-10 Fast first contact.** Right after the frame joins the new network, it
  stays awake and checks in every 15 s for at most 10 min (the server says when
  to stop, for example once the first image is delivered), then returns to its
  normal cadence. One-off battery cost, measured on the bench.
- **D-11 Steps derived from real state.** Signed in = the invited account
  owns the frame; Wi-Fi = the frame's first check-in after the claim; place,
  look = saved settings; first image = a delivered image recorded. Leaving and
  coming back resumes at the first unfinished step.
- **D-12 Roles.** Only the owner of a frame that has not finished the wizard
  sees it. A co-manager never does. No Console word (MAC, version, preparation,
  enrolment) appears in the wizard.
- **D-13 `/frame-data`.** The email step links to the signed-in
  `/frame-data` page (what the frame reports, who sees it, how long it is
  kept); roadmap criterion 5 is met there, before the first image.
- **D-14 Firmware release.** The welcome screen and the fast cadence need a
  firmware release after fw-v1.2.7; it follows the Phase 76 rules (EE04 first,
  then the wall frame, then promoted).

### Wizard mockup approved by the owner (2026-12-15, 08:15 Paris)

Interactive canvas https://claude.ai/artifact/34K3XCG32qZNptLGBrCfHK
(phone flow and welcome screens), built over three rounds of owner comments.

- **D-15 Landing page.** The welcome QR opens a landing page with no step bar:
  a big real Air France A320 illustration crossing a drawn frame,
  horizontally, in 9 s (still under reduced motion), "Bienvenue", one line ("Votre cadre va montrer l'avion qui décolle
  ou atterrit près de chez vous."), one button "Commencer". No "I already
  have an account" button (owner: useless).
- **D-16 Email page.** "Votre adresse mail": the email of the invitation
  alone (first and last name follow on the next page, D-05), "Continuer", and the `/frame-data` link ("Ce
  que le cadre envoie et qui le voit") under the card. A known invited email
  goes to the sign-in (first sign-in: the invitation's password page; later:
  the password); an unknown one gets the red message on the same page.
- **D-17 A second frame.** An invited person who already owns a frame follows
  the same email page; the new frame is added to their account.
- **D-18 Step pages.** One page per step with a 8-part step bar and no
  navigation bar: email, name (D-05), switch on (full-width animation
  rendered from the casing CAD: the frame turns over, zoom on the switch at
  the OFF/ON marks of the lid opening; transparent background; button
  "J'ai allumé le cadre"), Wi-Fi (waiting row that moves on by itself, help
  "Ouvrez Safari ou Chrome"; states connected (full success page: green check, network
  name, thumbnail of the CONNECTÉ panel, Continuer), password refused with "scan
  the QR again", nothing after 10 min with "check it is on, hold a back
  button 5 s"),
  place (address or airport field, "Ma position actuelle" row), style = screen layout, not colour (owner, 15 Dec):
  Classique, Nez et queue, Avion entier, Lettres en haut, real server
  previews in two small columns so the page fits; then colour on its own
  page (Blanc, Gris, Bleu clair, Rouge clair, Jaune clair, each previewed in
  the chosen layout, three columns), first image ("C'est prêt", preview,
  "Voir mon cadre").
- **D-19 Panel after Wi-Fi.** Once the frame has joined the Wi-Fi and until
  place, style and colour are chosen, the panel shows "RÉGLAGES" (Wi-Fi icon,
  "Continuez sur votre téléphone.") in the giant-title family (owner asked
  for a short word, 15 Dec; wording may still move); no live preview on the
  panel while choosing; then the first image.
- **D-20 Firmware update during setup (owner OK, 15 Dec 09:48).** An update
  offered at first contact runs in the background while the person chooses
  place, style and colour; the panel shows the family's "MISE À JOUR" screen.
  If it is still running at the last step, the phone shows "Encore un
  instant" (installing, keep it on, progress bar, first image greyed) and
  moves to "C'est prêt" by itself.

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
</open>
