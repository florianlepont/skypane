---
phase: 82-flat-console-on-phone
plan: 03
subsystem: companion-ui
tags: [console, phone, users, activity]
requires: [82-01]
provides:
  - Users as flat zebra rows with no card on a phone
  - Activity as one flat hairline list of 44px rows under day headings; a successful event says nothing about its outcome
key-files:
  modified:
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_phone.py
    - .claude/skills/sketch-findings-skypane/references/console.md
    - companion/testdata/render_baseline.json
status: complete
commits: 1
pull_request: 1005
completed: 2026-12-13
---

# 82-03 Summary: Users and Activity on a phone

Landed in PR #1005 (merge d2a85d6, 2026-12-13), written before this summary. Markup, role and
status words, row menus and dialogs are unchanged; only phone rules were added.
Tests: `test_the_phone_users_list_is_flat_rows_with_the_zebra_tint`,
`test_the_phone_activity_list_is_flat_with_44px_rows_and_day_headings`.
The same PR added 82-08-PLAN.md.
