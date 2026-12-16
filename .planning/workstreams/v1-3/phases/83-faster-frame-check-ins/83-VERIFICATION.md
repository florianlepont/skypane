---
phase: 83-faster-frame-check-ins
status: passed
verified: 2026-12-16T12:30:00Z
score: 6/6 success criteria hold (criterion 5 in code and host tests; it reaches the frames with fw-v1.2.9); owner closed the phase on 2026-12-16
behavior_unverified: 0
gaps: []
deferred:
  - "fw-v1.2.9 release carrying the 1-hour backoff cap (signed from the owner's Mac, with the Phase 77 frame pages)"
human_verification: []
---

# Phase 83: Faster Frame Check-Ins Verification Report

**Phase Goal:** A frame reacts fast while someone is looking at it, and says plainly when it is slow on purpose.
**Verified:** 2026-12-16
**Status:** passed. The owner asked for the phase to be closed on 2026-12-16; the backoff cap reaches the frames with the next firmware release, fw-v1.2.9 (Phase 77 frame pages).

## Plans

| Plan | Status | Delivered in |
|------|--------|--------------|
| 83-01 fast window, display off 15 min | complete | PR 1106 (merged 16 Dec), deployed 12:32 Paris |
| 83-02 arming | complete | PR 1109 (merged 16 Dec), deployed 13:03 Paris |
| 83-03 10 s page refresh | complete | PR 1109 |
| 83-04 info panels | complete | PR 1109 |
| 83-05 backoff cap 1 h | complete (ships in fw-v1.2.9) | PR 1106 (code + host tests) |
| 83-06 docs, deploy, EE04 check | complete | this PR |

## Success criteria

1. **Reactive window.** Holds. Server: `server/test_fast_checkins.py`,
   `stub-server/test_wizard_fast.py` (start at the next check-in, re-arm,
   15-minute arming lifetime, quiet hours, battery critical and battery low
   win, display off does not). Production: EE04 window opened at its first
   check-in after the visit and lasted 10 minutes (83-06-SUMMARY).
2. **Wizard aligned.** Holds: `server/wizard_fast.py` reads the shared
   15 s / 600 s constants; a chosen wizard step re-arms
   (`stub-server/test_wizard_fast.py`).
3. **Info panels.** Holds: the three panels from the approved mockup, EN and
   FR, phone and desktop, light and dark (`companion/test_home_info_panels.py`,
   `companion/browser/test_browser_home_info_panels.py`, captures in project
   files `phase-83/captures/`).
4. **Page refresh.** Holds: `companion/test_fast_refresh.py` (10 s only while
   armed or open), `companion/test_fast_arming.py` (a freshness request never
   arms).
5. **Backoff cap.** Holds in code: `firmware/tests/test_backoff.c` and
   `test_sleep_decision.c` (5, 10, 20, 40 min, then 1 h). Ships to frames
   with fw-v1.2.9 (deferred, owner-gated).
6. **Documentation and EE04.** Holds: `ARCHITECTURE.md` (composition order,
   fast check-ins, cadence table, battery cost, state map); the EE04 checked
   in every 16-17 s for 10 minutes after the owner's visit, then went back to
   5 minutes.
