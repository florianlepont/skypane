---
phase: 84-beta-telemetry-and-tester-feedback
plan: 05
subsystem: companion
tags: [feedback, home, pill, invitation, sheet, csrf, access-matrix, snapshot]

requires: [84-01, 84-02]
provides:
  - "Home Feedback pill (Avis/Feedback), 7-day invitation, one-field sheet and thank-you (companion/pages/home_feedback.py)"
  - "POST /devices/<id>/feedback and /devices/<id>/feedback/dismiss (companion/tester_feedback.py), owner and co-managers only, CSRF"
  - "companion/feedback_snapshot.py: build_snapshot(device, now) -> sorted JSON of six allow-listed keys"
  - "frame_health.first_checkin(state_dir)"
  - "Sprite symbols icon-message and icon-download (icon-download used by plan 07)"
  - "ui_modal.result_dialog_html(hero_html=...)"
affects: [84-06, 84-07, 84-08]

tech-stack:
  added: []
  patterns:
    - "Refused POST re-renders Home in the POST response (400/429/503), typed text only in the escaped textarea"
    - "Owner-device gate plus a handler check (can_send) that gives administrators no bypass"

key-files:
  created:
    - companion/pages/home_feedback.py
    - companion/i18n_fr/home_feedback.py
    - companion/tester_feedback.py
    - companion/feedback_snapshot.py
    - test-support/matrix_rows_feedback.py
    - companion/test_feedback_send.py
    - companion/test_feedback_snapshot.py
    - companion/browser/test_browser_feedback_home.py
  modified:
    - companion/pages/home_page.py
    - companion/pages/home_pills.py
    - companion/ui/base.py
    - companion/ui/modal.py
    - companion/static/style-home.css
    - companion/static/modal.js
    - companion/flash.py
    - companion/app.py
    - companion/routes.py
    - companion/frame_health.py
    - pyproject.toml
    - test-support/companion_render_snapshot.py
    - companion/testdata/render_baseline.json
    - companion/test_access_matrix.py
    - companion/test_csrf.py
    - companion/test_device_routes.py
    - companion/test_route_table.py
    - companion/test_companion_app_01.py
    - companion/browser/test_browser_overhaul_sweep.py

key-decisions:
  - "The invitation clock starts at the frame's first check-in (frame_health.first_checkin), never devices.created_at"
  - "The thank-you rides the `feedback_sent` flash (registered in flash.py, success tone); Home suppresses its toast and shows the result dialog (once=True) instead"
  - "Character counter and the aria-disabled empty-state of Send live in the shared modal.js (generic textarea[data-char-counter]); the empty refusal with scripts is the native validation bubble with the translated text (data-msg-missing, submit-guard.js)"
  - "An INVALID message (control characters) is refused with the generic 'Message not sent. Try again.' line (no copy exists for it)"

requirements-completed: [FBK-01]

duration: 75min
completed: 2026-12-17
---

# Phase 84 Plan 05: Home tester feedback Summary

**A tester sends free-text feedback from Home in two taps: the compact Avis/Feedback pill or the day-7 invitation opens a one-field sheet. The server attaches an allow-listed frame snapshot and shows a thank-you once. Owners and co-managers only, CSRF on both POSTs.**

## Accomplishments
- Home: the pill sits after Place and before Battery (pills markup unchanged when `feedback_html=""`). The invitation is a docked info toast: a 40px sky chip with the bubble, the title, the "Give feedback" link under it and a 44px POST cross. The facts priority is notice > admin attention row > diagnostic note > invitation. The sheet (`variant="sheet"`, no scrim close, hero bubble with three dots) and the thank-you (bubble with a check and a spark) are siblings outside the swapped regions.
- Routes: `handle_send` checks the text with `feedback.check_message` and stores it with `feedback.add`: 400 for empty or too long, 429 for the sixth message in a day, 503 when the store fails. Each refusal re-renders Home with the sheet open and the text kept. A sent message redirects 303 to `<home>?flash=feedback_sent`. `handle_dismiss` stores the dismissal and redirects 303 to Home. An admin who neither owns nor co-manages the frame gets 404.
- Snapshot keys: battery_percent (0 when the battery is critical), last_checkin_at (epoch), firmware_version (only when `parse_version` accepts it), crashes_24h and failed_wakes_24h (`frame_health.summarize(period="24h")`), update_failed (`frame_attention.update_failed`). Nothing is copied from storage. A leak test seeds an SSID, BSSID, IP, coordinates and an address into the config, a side file and the history; none of them appears in the stored rows.

## Task Commits
1. **Task 1: Home markup** - `3720317` (feat)
2. **Task 2: routes, eligibility, snapshot** - `e1927db` (feat)
3. **Task 3: browser test** - `c8e7b2e` (test)

## Deviations from Plan

**1. [Rule 3 - Blocking] Route inventories updated**
- `companion/test_csrf.py`, `test_device_routes.py` (52 -> 54), `test_route_table.py` (owner routes 35 -> 37), and `DEVICE_SCOPED` in `test_access_matrix.py` each list routes by hand. `companion_render_snapshot.py` gained the two POST paths, and the baseline was regenerated: the only new entries are the two unauthenticated 303s.
- The sprite count test went from 67 to 69. The render baseline diff is only the sprite symbols and asset hashes (checked with a normalised compare).

**2. [Rule 1 - Bug] Invitation layout**
- On a phone, `.toast` becomes a grid, which wrapped the cross onto its own line. `.toast--docked.home-invite` now forces a centred flex row.
- On desktop, the frame-button clearance on `.home-facts` (56px) made the gap 80px. It is now 0 when the facts hold the invitation. The browser test checks the 24px gaps and that the invitation still clears the frame button.

**3. [Rule 1] `test_browser_overhaul_sweep.py`** compares an admin's view of a user's Home with the user's own view. The test now leaves out the owner-only feedback elements, which D-04 makes a deliberate difference.

**4. Additions:** `frame_health.first_checkin()`, `result_dialog_html(hero_html=)`, the `feedback_sent` flash key in `flash.py`, a toast suppression line in `app.py`, and `feedback_snapshot.py` added to the mypy list.

## Verification
- `test_feedback_send.py` (markup + HTTP, EN/FR), `test_feedback_snapshot.py`, `test_access_matrix.py`, `test_csrf.py`, `test_device_routes.py`, `test_route_table.py`, `test_post_origin.py`, `test_render_baseline.py`, `test_structure_guards.py`, `test_suite_guards.py`, `test_frame_health.py`: all pass.
- Companion non-browser `-k "home or i18n or flash or route or csrf or diag or co_manager ..."` (4246 passed) and `-k "css or style or motion or token or modal ..."` (2032 passed).
- Browser (`SKYPANE_REQUIRE_BROWSER=1`): `test_browser_feedback_home.py` (15), design-system drift, home notice/diag note/info panels/quiet hours, one-toast-one-sheet, french fit, surfaces, sheet keyboard, motion sheets, overhaul sweep, form validation, contrast edges, admin personal scope, route walkthrough: all pass.
- ruff, mypy (105 files), function size (none over 80), comment history: clean.

## Notes for later plans
- The design-system skill and the Console components page do not describe the pill, the invitation, the sheet or the two icons yet. Plan 08 owns that.
- `/frame-data` still lacks the "What is sent with your message" group (plan 08).

## Self-Check: PASSED
