---
phase: 82-flat-console-on-phone
plan: 02
subsystem: companion-ui
tags: [console, phone, frame-page]
requires: [82-01]
provides:
  - a frame's sections stacked on a phone with no anchor strip and no tabs (D-01)
  - 44px rows (D-02), the setting's text at full width with its control under it
  - a frame waiting to be paired opens on Pair frame with Label and Factory reset rows
affects: [82-06, 82-08]
key-files:
  modified:
    - companion/static/style-console-phone.css
    - companion/static/fleet-anchors.js
    - companion/browser/test_browser_console_phone.py
    - companion/browser/test_browser_fleet_anchors.py
    - companion/pages/fleet_frames_list.py
    - companion/pages/fleet_options.py
status: complete
commits: 3
pull_requests: [995, 1026, 1031]
completed: 2026-12-14
---

# 82-02 Summary: the frame page on a phone

Landed with the tracer (PR #995) and refined by PR #1026 (pending frame rows) and PR #1031 (a
setting named in full ink, explained in muted ink), written before this summary.

- The frame page is stacked sections on a phone: the section anchors and their strip are gone,
  every row is at least 44px, a setting keeps the full width for its text and puts its control
  (stepper, switch) under it, controls are whole 44px targets.
- Tests: `test_the_phone_frame_page_is_stacked_sections_with_no_anchor_strip`,
  `test_every_phone_frame_row_is_at_least_44px_tall`,
  `test_a_phone_setting_keeps_the_full_width_for_its_text_and_puts_the_control_under_it`,
  `test_a_setting_is_named_in_full_ink_and_explained_in_muted_ink`.
- Frame pager (open item of the CONTEXT): kept as the chips row above the frame (All frames,
  then one chip per frame) scrolling sideways on a phone.
- The dead anchor-strip markup and script are retired in 82-08.
