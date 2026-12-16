---
phase: 77-getting-started-wizard-and-gift-frames
plan: 05
tags: [wizard, place, look]
key-files:
  - companion/wizard/choices.py
  - companion/wizard/place.py
  - companion/static/wizard-place.js
  - companion/pages/wizard_look_page.py
  - companion/pages/wizard_place_page.py
  - companion/pages/wizard_ready_page.py
status: complete
pull_request: 1093, 1094
commits: 6d1355f, a61c79e
completed: 2026-12-15
---

# 77-05 Summary: which planes, style, colour, ready

Landed in PRs #1093 (6d1355f) and #1094 (a61c79e), 15 Dec 2026.

- `/start/place` (step 6): Ceux autour de moi (address, then Jusqu'où ? full-screen map with a 2-28 km slider) or Ceux d'un aéroport (search, then Quelle piste ? on the real map). Saved through `detection_actions.save_place`; Orly runways save as the legacy `tracked_runway`.
- Deviation: the maps use their own small Leaflet script `wizard-place.js`, not `place-map.js`, with the OpenStreetMap credit.
- `/start/style` (step 7), `/start/colour` (8), `/start/ready` ("C'est prêt", or "Encore un instant" while an update is pending, at most 20 min, refresh every 15 s).
- `wizard.json` records `chosen` steps (the default layout is never written to the config, so config keys cannot mark a step done), `choices_done_at` (the panel leaves POURSUIVEZ) and `first_image_at`.
