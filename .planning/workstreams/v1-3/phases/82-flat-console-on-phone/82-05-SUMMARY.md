---
phase: 82-flat-console-on-phone
plan: 05
subsystem: companion-ui
tags: [console, phone, system, battery, release-policy]
requires: [82-01]
provides:
  - System on a phone is the desktop's list of expandable rows, drawn as two-line rows (56px at least) that open in place
  - Battery on a phone is the desktop's flat page (no box, no ring, the download as a 44px header button, 44px reading rows)
  - the release policy on a phone has Pause and Stop promotion side by side, no title icon, a 6px bar and zebra rows
key-files:
  modified:
    - companion/static/style-console-lists.css
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_pages.py
    - companion/browser/test_browser_console_releases.py
    - companion/browser/test_browser_battery_card.py
    - companion/browser/test_browser_system_tiles.py
    - companion/browser/test_browser_system_route_sources.py
    - companion/browser/test_browser_ux_health_drawings.py
    - companion/browser/test_browser_fleet_export.py
    - companion/browser/test_browser_fleet_page.py
    - companion/browser/test_browser_surfaces.py
    - companion/browser/test_browser_charging_pill.py
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - companion/testdata/render_baseline.json
decisions:
  - "Owner approved the phone mockups of System, Battery and the release policy (2026-12-14) before any code"
  - "The System and Battery blocks of the lists sheet moved from a 960px query to a plain screen query (as the Editor's shared block already did), so a phone reads the desktop rules and the phone sheet adds only what differs; the old guard 'a phone computes the same without the lists sheet' now covers Prepare and the label page only (D-07)"
  - "System details rows open in place on a phone (the open question of the CONTEXT); a headline wraps instead of ending in an ellipsis"
  - "The Console's battery readings are time and voltage on a phone too (the level is the chart's); the off-range caption has no swatch"
  - "The battery ring is no longer drawn on any Console page; its geometry test measures it with the lists sheet switched off until 82-08 retires it"
status: complete
pull_request: 1038
completed: 2026-12-14
---

# 82-05 Summary: System, Battery and the release policy on a phone

Mockups shown as images on the real pages and approved by the owner, then coded on PR #1038.
The frame Versions page had already been made flat on a phone by PR #1029.

Tests: `test_a_phone_draws_system_as_the_list_of_two_line_rows`,
`test_a_phone_opens_a_system_row_in_place`,
`test_the_phone_battery_page_is_flat_with_its_download_button_in_the_header`,
`test_the_phone_release_policy_puts_pause_and_stop_side_by_side`; eleven older browser tests that
expected the tiles, the topic cards, the ring or the text download link on a phone now check the
list and the flat page.
