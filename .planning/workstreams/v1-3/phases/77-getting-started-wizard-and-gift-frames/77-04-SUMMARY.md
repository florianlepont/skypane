---
phase: 77-getting-started-wizard-and-gift-frames
plan: 04
tags: [wizard, panel]
key-files:
  - companion/wizard/steps.py
  - companion/wizard/flow.py
  - server/wizard_state.py
  - companion/pages/wizard_name_page.py
  - server/plane/render/giant/continue_screen.py
  - stub-server/byos_wizard.py
  - server/companion_origin.py
status: complete
pull_request: 1090, 1091
commits: 05eecc6, 9cd7e11
completed: 2026-12-15
---

# 77-04 Summary: step registry, name step, POURSUIVEZ panel

Landed in PRs #1090 (05eecc6) and #1091 (9cd7e11), 15 Dec 2026.

- `devices/<id>/wizard.json` (`server/wizard_state.py`) is written at the claim; the registry `companion/wizard/steps.py` lists the internet steps; `/start` opens the first unfinished one and marks the wizard finished when all are done. Home sends the owner to `/start` while it is open; administrators and co-managers never see it.
- Name step `/start/name` (step 5), Back links per D-26.
- Panel: a pending frame with a claim hash shows POURSUIVEZ SUR VOTRE TÉLÉPHONE with the resume QR `<companion>/welcome?c=<pairing code>`; a claimed frame with an open wizard shows it with `<companion>/start`. The companion origin comes from the environment only (`server/companion_origin.py`).
