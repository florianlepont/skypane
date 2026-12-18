---
phase: 77-getting-started-wizard-and-gift-frames
plan: 07
tags: [firmware, setup-portal]
key-files:
  - firmware/main/welcome.c
  - firmware/main/welcome_gate.c
  - firmware/main/welcome_screen.c
  - server/plane/render/giant/welcome_screen.py
  - firmware/main/wizard_portal.c
  - firmware/main/wizard_page.h
  - firmware/main/wifi_setup.c
  - firmware/main/wifi.c
  - companion/static/frame-prep/nvs-image.js
status: complete
pull_request: 1097, 1098
commits: 07e10a8, 6819b7b
completed: 2026-12-16
---

# 77-07 Summary: welcome screen and the frame's own pages

Code landed in PRs #1097 (07e10a8) and #1098 (6819b7b), 16 Dec 2026. Task 2 (EE04 bench) not done: status partial.

- Welcome screen (D-22): drawn once when the frame holds a claim token, has no network and has not shown it (`welcome_gate.c`, u8 `welcome_shown`), then deep sleep with no timer. Masks for both panels from `welcome_screen.py` via `gen_fault_screen.py --setup-all`. Order with the first-start self-test pinned by `check_welcome_order.sh`.
- Preparation writes the companion origin as NVS key `companion` (after `claim`, `https://host[:port]`, max 96).
- First-setup pages (`wizard_portal.c`, host-tested): Bienvenue, Votre Wi-Fi (step 1), Mot de passe (2), then a trial join with the access point kept up (`fp_wifi_trial_*`, run from the main task on the scanned channel) and `/join` (3) polling `/status`: Connecté with Continuer = `<companion>/welcome?t=<token>`, or Mot de passe refusé / Réseau introuvable with Réessayer. Refused: candidate dropped; joined: kept staged for the next wake. `POST /bye` closes the access point 2 s later; Continuer opens the link 4 s after it.
- Deviations: the refused page has no panel thumbnail (the panel cannot change during the trial); a "Réseau introuvable" state was added.
- Release: fw-v1.2.8 was tagged on 07e10a8 (welcome screen only, inert on the owner frames). The pages ship in 1.2.9 after the bench (B-1 phone stays joined during the trial, B-2 Continuer from the iPhone captive sheet, B-3 flash budget, pictures 21 KB + 5 KB). Record the bench in hardware/BRINGUP-LOG.md.
