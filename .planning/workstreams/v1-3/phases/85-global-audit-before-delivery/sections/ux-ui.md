# UX and UI (plan 85-02)

Areas `ux` (journey, behaviour, wording, frame screens) and `ui` (look, design
system). Screenshots live only in the project-files folder `audit-85/`; none is
in the repository. This file holds the local seeded walk and the frame-screen
audit; the walk of the deployed site and the owner's iPhone checks are merged
in by the orchestrator.

## Walk matrix

Cells: `L` = walked on the local seeded copy (headless Chromium,
deviceScaleFactor 1, 390x844 with touch and 1440x900). The orchestrator adds
`D` for the deployed walk.

Personal pages were walked as the administrator (all 8 combinations) and as a
plain tester (390 EN/FR light/dark and 1440 FR light/dark; 1440 EN was not
repeated for the tester because the markup is the administrator's at that
width). Console pages were walked at all 8 combinations.

| Page or state | 390 EN light | 390 EN dark | 390 FR light | 390 FR dark | 1440 EN light | 1440 EN dark | 1440 FR light | 1440 FR dark |
|---|---|---|---|---|---|---|---|---|
| Sign-in page / signed-out page | L | L | L | L | L | L | L | L |
| Welcome link refused page | L | L | L | L | L | L | L | L |
| Welcome email page (wizard step 4) | L | L | L | L | L | L | L | L |
| Wizard: name, frame name, place (airport, search, runway), style, colour, ready | L | L | L | L | L | L | L | L |
| Home (notices, info panels, battery panel, feedback pill and sheet) | L | L | L | L | L | L | L | L |
| Home after the wizard, feedback sent and thank-you | L | L | L | L | L | L | L | L |
| Flights | L | L | L | L | L | L | L | L |
| Airlines | L | L | L | L | L | L | L | L |
| Location (Place) | L | L | L | L | L | L | L | L |
| Style (Display) | L | L | L | L | L | L | L | L |
| Account (theme and language rows, delete-account dialog) | L | L | L | L | L | L | L | L |
| Frame settings (updates card, Wi-Fi change row and dialog, access) | L | L | L | L | L | L | L | L |
| What your frame reports (`/frame-data`) | L | L | L | L | L | L | L | L |
| Credits (signed in and signed out) | L | L | L | L | L | L | L | L |
| Console Fleet list (Needs attention, Live, Waiting, Retired) | L | L | L | L | L | L | L | L |
| Console frame page: silent frame with Diagnostics, live frame, pending frame | L | L | L | L | L | L | L | L |
| Console frame Versions and Battery | L | L | L | L | L | L | L | L |
| Users | L | L | L | L | L | L | L | L |
| Activity | L | L | L | L | L | L | L | L |
| Versions / release policy | L | L | L | L | L | L | L | L |
| System | L | L | L | L | L | L | L | L |
| Editor | L | L | L | L | L | L | L | L |
| Feedback / Retours list and message | L | L | L | L | L | L | L | L |
| Prepare a frame (opened) | L | L | L | L | L | L | L | L |
| Prepare a frame through the simulated chip to Frame ready and label |  | L | L |  | L |  |  | L |
| Factory reset (opened) | L | L | L | L | L | L | L | L |
| Factory reset through the simulated chip to Frame reset |  | L | L |  | L |  |  | L |
| Frame label page | L | L | L | L | L | L | L | L |
| Console components page | L | L | L | L | L | L | L | L |

Automated checks on every captured page: horizontal overflow, broken images,
emoji, English lines on French pages, phone controls under 44px (probed with
`elementFromPoint` around the centre), text contrast against the composited
background, and a 12-press keyboard focus walk at 1440 light. Results: no
overflow, no emoji, no broken image apart from the OpenStreetMap tiles the
sandbox blocks, every focused control drew a ring. The contrast and English
scans were read by hand; their only real hits are rows below.

## Register

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|
| UX-01 | ux | medium | Frame settings, "Change Wi-Fi" dialog: the frame picture is the committed `companion/static/wifi-setup-*.png` (grey field, left-aligned title, a "Sans appareil photo" line), which no longer matches what the frame shows (black field, centred title, no such line, `server/plane/render/giant/setup_screen.py`), so a tester is shown a screen the frame will not display; rerun `scripts/render_wifi_setup_previews.py` and add a check that the committed previews equal a fresh render. audit-85/UX-01-frame-settings-wifi-390-fr-light.png, audit-85/UX-01-wifi-preview-vs-render-panel-fr-na.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-02 | ux | medium | Phase 84 item. Console Fleet "Needs attention" / "À surveiller": a frame silent for 23 h at a 5 min cadence reads "276 missed check-ins in a row" ("276 contacts manqués d'af…", cut on a phone); the number is too large to mean anything and the days-without-contact wording only starts after 24 h. Cap the count or switch to elapsed time sooner. audit-85/UX-02-console-fleet-390-fr-light.png, audit-85/UX-02-console-fleet-1440-en-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UX-03 | ux | medium | Frame screen (render, `status.build_retired`, portrait and landscape): "CADRE RETIRÉ · Réactivez-le dans la console." sends a tester to the administrator-only Console; the companion says to contact an administrator. audit-85/UX-03-frame-retired-panel-fr-na.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UX-04 | ux | low | Prepare a frame and Factory reset, after Skip at step 4: French reads "Autotest · Autotest passé", which a reader takes for "passed" (English says "Self-test skipped"); the step keeps its number badge. Use "ignoré". audit-85/UX-04-prepare-frame-ready-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UX-05 | ux | low | Runway names differ along the journey: the wizard's runway step offers only 02/20, 06/24, 07/25; Home's pill then says "ORY · piste 3"; Location shows both ("07/25 · Piste 3"). Show the runway name in the wizard too. audit-85/UX-05-wizard-runway-390-fr-light.png, audit-85/UX-05-home-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-06 | ux | low | Layout names differ between the wizard ("Nez et queue", "Avion entier", "Lettres en haut") and Style ("A : nez et queue", "B : avion entier", "C : lettres en haut, avion en bas", plus "A avec bande diagonale"). audit-85/UX-06-wizard-style-390-fr-light.png, audit-85/UX-06-style-1440-fr-dark.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-07 | ux | low | Wizard step bar says "Étape 9 sur 9" / "Step 9 of 9" on both the colour page and the ready page. audit-85/UX-07-wizard-colour-390-fr-light.png, audit-85/UX-07-wizard-ready-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UX-08 | ux | low | Change Wi-Fi of a frame whose version is not reported: Frame settings says "Ce cadre doit d'abord être mis à jour." while Updates shows "Pas encore signalée" and offers no update, a dead end; the Console's disabled "Changer de Wi-Fi" button at 1440 gives no reason at all. audit-85/UX-08-frame-settings-390-fr-light.png, audit-85/UX-08-console-frame-1440-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-09 | ux | low | Console frame page of a frame silent for 20 h: Last contact reads "Sans contact · il y a 20 h · prochain réveil 03:14", a next wake that passed 20 h ago. Hide the next wake once it is past. audit-85/UX-09-console-frame-1440-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-10 | ux | low | Frame screens (renders): status screens, pairing, retired and welcome are French only, while the Wi-Fi, scan and continue screens follow the companion language; the flight image itself is English ("DEPARTING", "AF1789 to New York"). A frame shows two languages whichever the owner picked. audit-85/UX-10-frame-status-screens-panel-fr-na.png, audit-85/UX-10-style-preview-1440-fr-dark.png | kept: owner decision 2026-12-18: v1.4 | - |
| UX-11 | ux | low | Frame screen "HORS LIGNE · Nouvel essai automatique." gives no next step when it lasts (power, Wi-Fi changed: hold A, B or C); Home says "Vérifiez son alimentation et votre Wi-Fi". audit-85/UX-11-frame-offline-panel-fr-na.png | kept: owner decision 2026-12-18: v1.5: D-08 | - |
| UX-12 | ux | low | Airport names stay English on French pages ("Paris-Orly Airport") in the wizard's airport search and runway step and on Location. audit-85/UX-12-wizard-airport-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-13 | ux | medium | Deployed (build 7506efb, 18 Dec 09:37): the frame's Home says "46 vols aujourd'hui, 36 arrivées, 10 départs" while Flights for the same frame and morning says "Tous 67, Départs 10, Arrivées 49" under "Aujourd'hui". The two pages count the day differently and the tester sees two numbers. audit-85/UX-13-home-counts-390-fr-light.jpg. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-14 | ux | low | Deployed: the Home place pill reads "votre position · rayon 5 km" (lowercase first letter, unlike "Réglages", "Heures calmes"). audit-85/UX-14-home-place-pill-390-fr-light.jpg. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UX-15 | ux | low | Deployed: a recent overflight without route shows the thumbnail title "UNKNOWN FLIGHT" (English, reads as an error) on the French Home; the list writes "FHANN" while the image shows "F-HANN". audit-85/UX-15-home-unknown-flight-390-fr-light.jpg. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-01 | ui | medium | Factory reset step 3: "Reset this frame" is the primary accent button, not a danger button, and "It starts over from scratch" is a neutral grey box, not the warning box `references/page-patterns.md` describes; the helper "Check the address, type it back, then reset the frame." also stays under Back after the address is confirmed. audit-85/UI-01-factory-reset-1440-en-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-02 | ui | low | Factory reset: "Cette adresse correspond bien au cadre." / "This address matches the frame." uses the status green on light at 3.3:1 (14px), below 4.5:1; the darker Copied green (5.02:1) exists. audit-85/UI-02-factory-reset-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-03 | ui | low | Home, recent-flights strip writes ages as "138 d" in French (`home_recent_strip.py` assumes the same text in both languages) while the flight card above says "il y a 138 j". audit-85/UI-03-home-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-04 | ui | low | Home feedback sheet at 390 FR: both buttons wrap to two lines ("Fermer sans envoyer", "Envoyer le message"). audit-85/UI-04-home-feedback-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-05 | ui | low | Printable frame label: the hardware name "XIAO ePaper EE02 13.3in Spectra 6" wraps and leaves "6" alone on a line. audit-85/UI-05-frame-label-1440-en-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UI-06 | ui | low | Console feedback message on a phone: the sender's name wraps and the status, frame and date are squeezed into a four-line column beside "Marquer comme traité". audit-85/UI-06-console-feedback-message-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-07 | ui | low | Wizard email page (and other wizard pages with the footer) at 390: the "Ce que le cadre envoie et qui le voit" link is a 20px-tall target, under the 44px rule. audit-85/UI-07-welcome-email-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18) | fixed | #1167 |
| UI-08 | ui | low | Console Fleet list on a phone cuts the state of every waiting frame ("En attente d'associat…") and long attention reasons; the state could take its own line as the attention row does in the phone sheet. audit-85/UI-08-console-fleet-390-fr-light.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-09 | ui | low | Airlines in French: the badge line starts lower-case and reads as a fragment ("encore 4 pour le badge 5"). audit-85/UI-09-airlines-390-fr-dark.png. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-10 | ui | low | Prepare a frame, Frame ready panel: the two secondary buttons "Prepare the next frame" and "Open in Fleet" are drawn with different fills. audit-85/UI-10-prepare-frame-ready-1440-en-light.png | kept: owner decision 2026-12-18: not a defect: hover state | - |
| UI-11 | ui | low | Deployed: the Fleet list at 1440 px cuts the "À surveiller" reason to "1 plantage en…" (the full text "1 plantage en 24 h · +1" only shows in the frame pane). audit-85/UI-11-fleet-reason-1440-fr-dark.jpg. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |
| UI-12 | ui | low | Deployed: the Console frame State rows mix capitalisation: "Dernier contact" then "prochain réveil", "dernière exécution" in lowercase. audit-85/UI-12-console-frame-state-1440-fr-dark.jpg. mockup: /mnt/project-files/mockups/audit-85/ (owner approved 2026-12-18). iPhone: confirmed 2026-12-18 | fixed | #1167 |

## iPhone confirmation

On 2026-12-18 the owner checked 12 points on his iPhone on the deployed site
after the fix deploy (D-05): UX-05, UX-06, UX-08, UX-12, UX-13, UX-14, UX-15
(through Home), UI-03, UI-04, UI-06, UI-08 and UI-11, UI-09, UI-12, UX-09,
UI-01 and UI-02, UX-01, a native select (Frame settings, wake interval) and
spot checks of Home on his real frame. His answer at 13:37 UTC: "tout est
bon". Each of those rows carries "iPhone: confirmed 2026-12-18" in Evidence.
No new finding was reported.

## Deployed walk

Walked on 2026-12-18 in the built-in browser of the owner's Mac, signed in as the owner, deployed build 7506efb: Home, Flights, Account at 390 px light FR; Console Fleet and a frame page at 1440 px dark FR. Normal use only: nothing submitted, language and theme preferences untouched. English and the other width/theme combinations were covered by the local seeded walk on the same code (the companion tree of the walked commit equals main). Screenshots of the deployed walk are JPEG captures of the browser pane.

## Local seeded walk

- Commit walked: `22b6bba` (branch `wt-85-02`). Its `companion/` tree is
  identical to `main` at `6f88b6e`, the merge base; the commits on top change
  planning documents plus a few firmware and `server/` files the companion
  pages do not render. The walk ran in this worktree; no temporary worktree
  was added.
- Server: the real companion in-process (`test-support/companion_app_server.py`
  `InProcessAppServer`) with a loopback `fake_auth0.FakeAuth0` advertised as
  `localhost:<port>`, every non-loopback request blocked in the browser.
- Seed (`fleet_console_support.seed_fleet` plus walk extras): administrator
  "Alex Martin" with "Orly frame" (online, flights history, healthy
  diagnostics) and "Desk" (silent 20 h at 5 min, a crash report); owner
  "Claire Dubois" with "Kitchen" (silent 3 days, failed update); plain tester
  with "Living room" (online); a pending and a retired frame; a published
  release with its frame set and the rollout pages; three tester messages; a
  prepared frame for the label page; eight unpaired frames prepared for the
  wizard, each with its claim token and an invited tester address. A second
  short run added "Hallway" (silent 23 h, no crash) for the missed check-ins
  row.
- Tester journey, run 8 times (390/1440 x EN/FR x light/dark), each on its own
  fresh unpaired frame: welcome QR link (`/welcome?t=…`) to the email page;
  email submitted; sign-up and sign-in through the fake Auth0; the claim;
  wizard name; frame name; place (airport, search "Orly", runway); style;
  colour; ready; "See my frame" to Home; feedback sheet opened (sent once,
  on the first run, with the thank-you dialog); Account; delete-account
  dialog opened (not confirmed); sign out to the sign-in page.
- Administrator, run 4 times (1440 EN light, 1440 FR dark, 390 FR light,
  390 EN dark) with `fake_esp32s3.js`: Prepare a frame step 1, step 2, Connect
  the frame, step 3, Prepare this frame, writing, step 4 self-test, Skip,
  calibration (not needed for this type), Frame ready, Print the label (label
  page); then Factory reset of the same chip: step 1, step 2, step 3, address
  typed back, Reset this frame, step 4, Frame reset.
- Script and raw results: `/tmp/walk85/walk.py`, `/tmp/walk85/missed.py`,
  `/tmp/walk85/results.json` (outside the repository; screenshots in
  `/tmp/walk85/shots/`, 547 files).
- Not checkable here: map tiles (blocked network; the Location page showed its
  own "map images could not load" note, which is the intended fallback), real
  Safari behaviour (iPhone check by the owner).

## Frame screens

Rendered from the current code into `/tmp/skypane-85-renders/` at 1200x1600
and 800x480 (`/tmp/walk85/render_all.py`, `/tmp/walk85/render_frames.py`
calling `scripts/render_wifi_setup_previews.py`'s own `preview()`). The
project-files `ecrans-cadre/inventaire` sheet (2026-12-15) shows English status
screens and is older than the code, which is now French; it was read but the
renders are the reference.

| Screen | Render source | Languages | Notes |
|---|---|---|---|
| Welcome (switch on the back) | `server/plane/render/giant/welcome_screen.py` `build_welcome`; firmware `welcome_*_mask.h` | FR only (before the server sets a language) | clear next step |
| Wi-Fi setup, QR and fallback | `setup_screen.build_setup`; firmware `setup_*_mask.h` | FR, EN | legible at panel size; preview in the companion is stale (UX-01) |
| Wi-Fi refused | `setup_screen.build_setup(failed=True)` | FR, EN | says what to do |
| Wi-Fi window closed, hold A/B/C | `setup_screen.build_setup_hint` | FR, EN | |
| Scan this new code (wizard step 4) | `continue_screen.build_scan` | FR, EN | matches the companion's step 4 |
| Continue on your phone (step 5) | `continue_screen.build_continue` | FR, EN | |
| Pairing code | `status.build_pairing` | FR only | |
| Watching (no plane yet) | `status.build_status("watching")` | FR only | |
| Quiet hours | `status.build_status("quiet_hours")` | FR only | |
| Display off | `status.build_status("display_off")` | FR only | |
| Battery empty | `status.build_status("battery_empty")` | FR only | |
| No connection / HORS LIGNE (fault) | `status.build_status("no_connection")`; firmware `fault_screen_mask*.h` via `firmware/tools/gen_fault_screen.py` | FR only | UX-11 |
| Updating | `status.build_status("updating")`; firmware `updating_screen_mask*.h` | FR only | |
| Retired | `status.build_retired` | FR only | UX-03 |
| Hold screen on the device | firmware `hold_screen.c` stamping the fault and updating masks | FR only | same as the two rows above |
| Calibration screen | `server/calibration_screen.py` `render_canvas` (landscape types only) | no text | driven from the Console |
| Normal flight image | companion frame previews (`/devices/<id>/frame-preview/…`), same renderer as `server/poll_cycle.py` | EN text on the image | UX-10 |
