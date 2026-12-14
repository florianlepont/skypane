---
phase: 82-flat-console-on-phone
plan: 04
subsystem: companion-ui
tags: [console, phone, editor]
requires: [82-01]
provides:
  - the Editor on a phone: the search leads on its own line, text tabs with a More filters menu, Expand all, flat hairline airline list
  - an airline to illustrate keeps its picture button at the right of its row
  - Expand all and More filters keep a 44px hit area
key-files:
  modified:
    - companion/static/style-console-phone.css
    - companion/static/style-console-lists.css
    - companion/browser/test_browser_console_phone.py
    - companion/browser/test_browser_console_editor.py
    - companion/browser/test_browser_airline_table.py
status: complete
commits: 2
pull_requests: [1010, 1020]
completed: 2026-12-13
---

# 82-04 Summary: the Editor on a phone

Landed in PR #1010 (merge 2cd850c) and PR #1020 (merge 18b0691, the filter bars' text tabs stay
from 960px and the Editor's phone copy is scoped to the Editor), written before this summary.
Tests: `test_the_phone_editor_is_a_search_over_text_tabs_and_a_flat_hairline_list`,
`test_a_phone_airline_to_illustrate_has_its_picture_button_at_the_right_of_its_row`; the existing
Editor tests pass at the desktop width.
