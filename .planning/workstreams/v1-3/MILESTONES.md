# Milestones

## v1.3 Ready to give (Shipped: 2026-12-18)

**Phases completed:** 17 phases (71 to 86, with 74.1 and 74.2 inserted; Phase 78 moved to v1.5), 157 plans.

**Delivered:** frames that only the owner could set up became frames a relative can receive, set up with a phone and run in another home, with the owner able to watch and update them from afar.

**Key accomplishments:**

- Bounded battery history for every frame, archived before a wipe and readable for the whole fleet (Phase 71).
- Frame health reports received and shown on the server, with a privacy page that says what a frame reports and who sees it (Phases 72, 75).
- Automatic updates with a safety net: recommended release per hardware type, pause, critical override and an automatic breaker (Phase 73).
- Frame preparation from the admin Console: flashing over USB from the browser, provisioning, registration, label, live flashing progress, self-test and per-frame screen calibration (Phases 74, 74.1, 74.2).
- Wi-Fi setup without a cable (setup network and QR code on the panel), and a frame that keeps the last network that worked (Phase 76).
- A getting-started wizard: welcome QR code on a prepared frame, e-mailed code, password, frame name, place, look and first image; the first invited person to sign in owns the frame (Phase 77).
- One kind of frame (the historical live frame is now a normal frame), a server-level metrics store, and a flat Console on desktop and phone (Phases 79 to 82).
- Faster check-ins while someone is looking, plain reasons when a frame is slow on purpose, backoff capped at one hour (Phase 83).
- Beta telemetry and tester feedback in the Console, inside the privacy record (Phase 84).
- Account and data deletion, password and e-mail change, from the personal app and from the Console (Phase 86).
- A global audit before delivery: 73 findings, 60 fixed, 1 kept, 1 to v1.4, 11 to v1.5 (Phase 85).

**Known deferred items at close:**

- Phase 78 (battery reference per hardware type, BAT-04 to BAT-06) moved to v1.5 with field battery data (SEED-019).
- Phase 85 register: UX-10 to v1.4; UX-11, SEC-01 and FW-01 to FW-09 to v1.5.
- Accepted limitations recorded in the phase verifications (74.1, 74.2, 75, 76, 77, 86), and four small tech-debt items from the milestone audit (deleted user's id left in the update breaker's evidence rows, two unused history helpers, a duplicated Console constant).
- v1.1 (Phase 47.2) is still open in the root `.planning/`.

Audit: `milestones/v1.3-MILESTONE-AUDIT.md` (status tech_debt, no blocker).

---
