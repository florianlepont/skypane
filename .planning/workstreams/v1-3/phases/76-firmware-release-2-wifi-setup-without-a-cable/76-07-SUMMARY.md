---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 07
status: complete
requirements: [WIFI-05, WIFI-07]
---

# 76-07 Summary: releases and closure

- The Wi-Fi setup code first reached both owner frames in fw-v1.2.6; the bench fixes followed in fw-v1.2.7 (15 Dec, main c93a14a) and fw-v1.2.8 (16 Dec, tagged on 07e10a8 so the Phase 77 frame pages of PR 1098 stay out). Each was tagged, signed and published from the owner's Mac, imported by a deploy run after publishing, run on the EE04 first, then on the wall frame. Both owner frames run fw-v1.2.8.
- Capability floors in `server/firmware/versions.py`: `wifi_setup` = fw-v1.2.6 (PR 1035), `setup_panel` = fw-v1.2.7 (language and calibrated window sent to the frame).
- WIFI-07: both frames stayed on their provisioned network through every update with nothing done by anyone; the application reads the `secret` partition and never writes or erases it.
- 76-VERIFICATION.md written; ROADMAP, REQUIREMENTS, STATE and state.json updated by hand on the owner's request to close the phase (16 Dec).
- Carried to fw-v1.2.9 (with the Phase 77 frame pages and the Phase 83 backoff cap): the HORS LIGNE screen inside the calibrated window and the HTTP tx buffer (PR 1117).

Checks: deploy runs 49477537057 (1.2.7 server), the import deploys after each publish, check-ins of both frames after each update.
