---
phase: 82-flat-console-on-phone
plan: 01
subsystem: companion-ui
tags: [console, phone, stylesheet, fleet-list]
requires: []
provides:
  - companion/static/style-console-phone.css, linked last on Console pages only, gated by max-width 959.98px under the Console scope class
  - the flat page colour, the flat radius and shadow scale and the Fleet list as 44px zebra rows on a phone
  - the below-960 guard replaced by phone assertions (D-07)
affects: [82-02, 82-03, 82-04, 82-05, 82-06, 82-07, 82-08]
key-files:
  created:
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_phone.py
  modified:
    - companion/page_styles.py
    - companion/test_page_styles.py
    - companion/test_console_stylesheet.py
    - companion/browser/test_browser_console_tokens.py
    - .claude/skills/sketch-findings-skypane/references/console.md
    - companion/testdata/render_baseline.json
status: complete
commits: 1
pull_request: 995
completed: 2026-12-13
---

# 82-01 Summary: the phone sheet, the flat page and the Fleet list

Landed in PR #995 (merge 38348eb, 2026-12-13), written before this summary.

- The phone sheet exists and is linked after the two Console sheets on Console routes only
  (`companion/page_styles.py`); every rule sits under `.dashboard-shell--console` inside a
  `screen and (max-width: 959.98px)` query, so the desktop Console and the personal pages are
  untouched by construction.
- On a phone the Console page is one flat colour (`--console-page`), surfaces do not blur, the
  section headings use the 13px bold uppercase voice, and the Fleet list is flat 44px rows with the
  zebra tint, name and caption on one line, the state dot, last seen and a chevron.
- The old below-960 guard ("a Console page computes the same with and without its sheet") was
  replaced by phone assertions in `test_browser_console_phone.py` (D-07).
- The same PR carried the frame page's stacked sections (see 82-02).
