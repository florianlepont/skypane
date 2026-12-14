---
phase: 82-flat-console-on-phone
plan: 06
subsystem: companion-ui
tags: [console, phone, prepare, factory-reset, label]
requires: [82-02]
provides:
  - Prepare a frame and Factory reset on a phone draw their steps as flat sections under hairlines, with no card
  - the open step's title in the sub-heading voice, the write's 6px bar and its stage and check rows on the zebra tint
key-files:
  modified:
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_pages.py
    - companion/browser/test_browser_frame_prep_progress.py
    - companion/browser/test_browser_frame_prep_progress_failure.py
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - companion/testdata/render_baseline.json
decisions:
  - "Owner approved the phone mockups (2026-12-14) before any code"
  - "CSS only, in the phone sheet: no Phase 74.1 file (companion/console/prepare*.py, flash.py, the frame-preparation static files) is touched, and the lists-sheet guard still holds for Prepare and the label page"
  - "The label page is already flat on a phone and is left as it is"
  - "A phone browser has no Web Serial, so these pages cannot write a frame from a phone; nothing is added for that"
  - "Two frame-preparation tests that pinned the old look below 960px now check the Console look there (zebra stage rows, the same 6px bar at 959 and 960px)"
status: complete
pull_request: 1038
completed: 2026-12-14
---

# 82-06 Summary: Prepare a frame and Factory reset on a phone

Test: `test_a_phone_draws_the_frame_steps_as_flat_sections` (Prepare and Factory reset, both
themes: no card, a 1px rule per step, the title 13px bold uppercase, nothing rounder than 6px).
