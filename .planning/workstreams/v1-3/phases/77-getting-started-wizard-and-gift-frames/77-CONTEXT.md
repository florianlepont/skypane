# Phase 77: Getting-Started Wizard and Gift Frames - Context

**Gathered:** 2026-12-15
**Status:** settled by the owner on 2026-12-15; D-04, D-05, D-09, D-16 and D-17 corrected at 08:24 (accounts stay created by the administrator); journey replaced at 10:38 by the one-QR flow (D-21 to D-27), whole mockup validated at 11:03 Paris

<domain>
## Phase Boundary

A person who receives a frame goes from the box to the first plane on the wall
with a phone and nothing else: no pairing code, no help from the administrator
once the frame is shipped. The administrator creates the person's account
beforehand in the Console (invitation). The frame arrives switched off, its
panel showing a drawing of its back with the switch circled. Once switched on
it shows its Wi-Fi QR code (Phase 76); the phone scans it once, joins the
frame's own network, and the frame's own pages welcome the person and put the
frame on the home Wi-Fi. A "Continuer" button then opens the getting-started
wizard on the internet, which asks the email of the invited account, signs the
person in, makes them the frame's owner, and walks them through name, place,
style, colour and the first image. One QR code in the whole journey
(D-21).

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

- **D-01 Journey (superseded by D-21 on 2026-12-15 10:38).** Welcome screen on the switched-off frame, then in the
  wizard: (1) email of the invited account, (2) switch the frame on, (3) Wi-Fi, (4) place,
  (5) look ("Allure"), (6) first image. Every frame has Wi-Fi setup mode
  (Phase 76), so the Wi-Fi step is always there. Open: the owner may move
  place and look before "switch the frame on" so nothing is left to wait for
  after the Wi-Fi (suggested 2026-12-15, not yet answered).
- **D-02 Welcome screen (superseded by D-22: no QR on the welcome screen).** At the end of a preparation the frame shows a large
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
  flow), written to the frame, carried in the link of the frame page's
  "Continuer" button (D-21; no longer in a QR code), and stored on the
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

- **D-15 Landing page.** Now the first page served by the frame itself (D-23): a landing page with no step bar:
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
- **D-18 Step pages (switch-on and Wi-Fi steps replaced by D-21 to D-23; style and colour pages unchanged).** One page per step with a 8-part step bar and no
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
- **D-19 Panel after Wi-Fi (wording replaced by D-24).** Once the frame has joined the Wi-Fi and until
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

### One-QR journey validated by the owner (2026-12-15 10:38, mockup validated 11:03)

Why: an iPhone web page can neither join a Wi-Fi network nor use Web
Bluetooth, and the frame cannot report anything before it has a network, so
the phone has to join the frame's own network once. The owner did not want a
second QR code to scan.

- **D-21 Journey.** Frame arrives switched off (D-22) -> the person switches it
  on, it shows its Phase 76 Wi-Fi setup screen -> the phone camera scans that
  QR and joins the frame's network -> pages served by the frame: Bienvenue,
  Votre Wi-Fi, Mot de passe, Connexion du cadre… then Connecté (or Mot de
  passe refusé with Réessayer) -> "Continuer" opens the wizard on the
  internet: Votre adresse mail, Votre nom, Quels avions afficher, Style,
  Couleur, C'est prêt. The step bar has 8 parts, from Votre Wi-Fi to Couleur.
  No back link from the email page into the frame's pages.
- **D-22 Welcome panel.** No QR code. A dithered black-and-white drawing of the
  casing back seen straight on, the switch in yellow inside a red ring, the
  board in green, and one line "Basculez l’interrupteur au dos." (mockups in
  project files phase-77/maquettes/accueil-dos-v4-*.png).
- **D-23 Pages served by the frame.** Bienvenue (the animated A320 landing of
  D-15, kept on the owner's request), Votre Wi-Fi (networks in range with
  signal, Autre réseau…), Mot de passe (its own page), then the frame tries
  the network while its own network stays up and the page shows the result:
  Connexion du cadre… (spinner), Connecté (green check, network name, panel
  thumbnail, Continuer) or Mot de passe refusé (red cross, "Vérifiez-le et
  réessayez.", Réessayer back to the password page). This replaces the Phase
  76 "C'est enregistré" page for a frame being set up.
- **D-24 Panel while choosing.** After the Wi-Fi join and until place, style
  and colour are saved, the panel shows a phone icon and "POURSUIVEZ SUR VOTRE
  TÉLÉPHONE" (giant-title family, no body line; project files
  phase-77/maquettes/poursuivez-*.png). Replaces "RÉGLAGES".
- **D-25 Quels avions afficher.** Two illustrated cards, "Ceux autour de moi"
  first (detection by position), then "Ceux d’un aéroport" (runway detection,
  real Air France A320 picture).
  - Autour de moi: address field with typed results and a "Ma position
    actuelle" row, then "Jusqu’où ?": the map fills the whole screen behind
    the header, the circle at true scale around the address, a floating card
    at the bottom with the title, one line (the address), a free slider from
    2 to 28 km (server RADIUS_KM_MIN/MAX), default 9 km, and Continuer.
  - Un aéroport: "Quel aéroport ?" search with result rows (code chip and
    city), then "Quelle piste ?": full-screen real map of the airport with the
    chosen runway drawn over it and its end numbers, floating card with the
    title, one line (the airport), one button per runway and Continuer.
  - Maps are real OpenStreetMap maps, credited, like the Place page.
- **D-26 Retour.** Every step page has a "‹ Retour" link to the previous page
  (inside Quels avions afficher it goes back through the sub-pages), except
  the email page and a Connecté page.
- **D-28 Closing the page midway (owner OK 2026-12-15 11:19, canvas board
  "Si on ferme la page").**
  1. Closed on the frame's pages before the Wi-Fi password: the frame still
     shows its Wi-Fi QR; scanning it again starts over at Bienvenue.
  2. Closed after the Wi-Fi join, before signing in: the POURSUIVEZ panel
     carries a small QR code at the bottom with "Page fermée ? Scannez ce
     code." (project files phase-77/maquettes/poursuivez-secours-*.png). It
     opens the email page. The server draws it with a single-use resume code
     of its own; the frame's claim token never leaves the frame.
  3. Closed after signing in: the same QR code, or the site itself, signs
     the person in if needed and opens the first unfinished step.
  4. Left for days: the panel keeps POURSUIVEZ with its QR until the wizard
     ends; the frame is back on its normal cadence after the 10 min window.
- **D-27 Fallback text.** None on the phone pages; mockup annotations never
  appear on real screens.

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

- What an owner does if someone else claimed their frame first (likely: the
  administrator dissociates it from the Console and prepares it again).
- Whether a claim token expires.
- Bench answers listed in 77-RESEARCH section 6 (trial join with the frame's
  network up, the iPhone captive sheet and the Continuer link).
</open>
