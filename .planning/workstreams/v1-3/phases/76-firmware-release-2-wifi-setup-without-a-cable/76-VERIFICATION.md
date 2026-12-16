---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
status: passed
verified: 2026-12-16T17:00:00Z
score: 6/6 success criteria hold on the EE04 and the iPhone, with the deferred checks below; owner closed the phase on 2026-12-16
behavior_unverified: 0
gaps: []
deferred:
  - "fw-v1.2.9: HORS LIGNE fault screen drawn inside the calibrated window and 1 KB HTTP tx buffer (PR 1117), released with the Phase 77 frame pages and the Phase 83 backoff cap"
  - "Phone matrix: the two Android phones (one with Private DNS automatic) not run; iPhone only"
  - "Bench B5 (router off for hours), B6 (server unreachable), B10 (currents) and the setup screen on the 13.3-inch glass not run; the window budget is covered by host tests"
human_verification: []
---

# Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable) Verification Report

**Phase Goal:** Someone with only a phone can put a frame on their home network, and a frame that loses its network neither drains its battery nor forgets the network that worked.
**Verified:** 2026-12-16
**Status:** passed. The owner ran the live bench on the EE04 on fw-v1.2.8 (16 Dec), saw every new screen on glass and every Wi-Fi state in the app and the Console, and asked for the phase to be closed the same day. The one defect found (HORS LIGNE screen cropped by the mat) is fixed for fw-v1.2.9.

## Plans

| Plan | Status | Delivered in |
|------|--------|--------------|
| 76-01 to 76-04 firmware setup session | complete | PRs 962, 963, 964, 966; first released in fw-v1.2.6 |
| 76-05 server side, Change Wi-Fi | complete | PRs 972, 975 |
| 76-06 bench | complete (three runs, some checks deferred) | this phase's checklist and phone matrix |
| 76-07 releases and closure | complete | fw-v1.2.6, fw-v1.2.7, fw-v1.2.8; this PR |
| 76-08 firmware fixes | complete | PRs 1070, 1089, 1092, 1095 |
| 76-09 feedback on server, app, Console | complete | PRs 1070, 1089, 1100, 1101 |

## Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Setup screen with QR and passphrase, access point, phone enters the network, frame reaches the server, no password on the server; iPhone and two Android phones | VERIFIED for the iPhone; Android deferred | Bench runs 1 to 3 (76-06-SUMMARY); `stub-server/test_no_wifi_secret_in_logs.py`; X-Diag carries reason and channel only. The captive page opens by itself on fw-v1.2.8; after a Camera-app QR join iOS shows it only once the Camera is left (owner kept the QR as is, 16 Dec) |
| 2 | A new network replaces the working one only after one check-in; a wrong password keeps the known-good network | VERIFIED | Runs 2 and 3: wrong password falls back in the same wake, red band and Refusé row; right password, green band then normal image |
| 3 | Setup opens only unprovisioned or after association failures, within a budget; deliberate gesture | VERIFIED (gesture on glass, budget in host tests) | Key held 3 s with LED blink (run 2); `firmware/tests/test_setup_gate.c`; B5/B6 on the bench deferred |
| 4 | Setup screen replaced by the normal image on both panels | VERIFIED on the 7.3-inch; 13.3-inch glass deferred | Runs 2 and 3 on the EE04; the wall frame runs the same release and draws the same screens inside its own calibrated window |
| 5 | Change Wi-Fi on the companion and the Console opens setup at the next check-in, nothing typed on the site | VERIFIED | Run 1 (B7), runs 2 and 3 from the app and the Console, with the confirmation sheet and waiting block (PR 1100) |
| 6 | Updated frames keep their network; the `secret` partition never written; EE04 first, then the live frame | VERIFIED | Both owner frames updated through fw-v1.2.6, 1.2.7, 1.2.8 with no action and no lost network; the application only reads `secret` |

## Requirements Coverage

| Requirement | Status | Evidence |
|-------------|--------|----------|
| WIFI-01 | SATISFIED | criterion 1 |
| WIFI-02 | SATISFIED | criterion 2 |
| WIFI-03 | SATISFIED | criterion 3 (host tests) |
| WIFI-04 | SATISFIED | criterion 3 (gesture) |
| WIFI-05 | SATISFIED | criterion 4 |
| WIFI-06 | SATISFIED for iOS; Android deferred | criterion 1, `76-PHONE-MATRIX.md` |
| WIFI-07 | SATISFIED | criterion 6 |
| WIFI-08 | SATISFIED | criterion 5 |

## Deviations

- Feedback beyond the plans, each from an approved mockup: the red band and refused screen for a wrong password, the green band for success, the confirmation sheet and waiting block before Change Wi-Fi, the hint screen with the back of the casing.
- The release shipped in three steps (1.2.6, 1.2.7, 1.2.8) instead of one, because the bench ran on production firmware.
- Found during the bench, fixed outside this phase's scope: the Console "Dissocier" dialog now says that pairing again erases the frame's settings and history (PR 1113).
