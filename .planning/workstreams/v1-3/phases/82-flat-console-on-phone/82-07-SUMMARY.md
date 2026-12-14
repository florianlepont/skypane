---
phase: 82-flat-console-on-phone
plan: 07
subsystem: companion-ui
tags: [console, phone, navigation, accessibility, sweep]
requires: [82-03, 82-04, 82-05, 82-06]
provides:
  - the floating navigation pill on a Console page below 960px is on --console-page with a --console-line hairline
  - a closing phone sweep over every Console route at 390px in both themes (44px hit areas, 4.5:1 text, visible focus)
  - the Editor's text tabs 44px tall on a phone
key-files:
  created:
    - companion/browser/test_browser_console_phone_sweep.py
  modified:
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_phone.py
    - companion/pages/components_console.py
    - companion/i18n_fr/components.py
    - test-support/console_phone_snapshot.py
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - companion/testdata/render_baseline.json
decisions:
  - "Owner approved the before/after pill mockup (2026-12-14): light theme border becomes the Console hairline, dark theme fill becomes the Console page colour; shape, size, icons, slider and the pill's shadow are kept as the mockup showed, so the plan's 'no shadow' is not applied"
  - "The pill rules are scoped by html:has(.dashboard-shell.dashboard-shell--console) because the tab bar sits outside the shell; personal pages keep their glass bar (tested)"
  - "The landmark name (Primary navigation), five entries and the More sheet were already held by existing tests; nothing new was needed there"
  - "The sweep reuses the desktop sweep's seed and routes (SWEPT_CONSOLE_ROUTES plus the seeded pages), so a page joins both sweeps at once"
  - "Only finding: the Editor's text tabs were 36px; they are now 44px on a phone. Contrast and focus passed everywhere with no change"
  - "No new token, so the drift manifest is unchanged; the Console components page has no 390px sample (D-03) and its description now says the phone takes 44px rows and controls"
  - "test-support/console_phone_snapshot.py is now described as a diff tool: the phone Console differs from its base on purpose, the personal pages' own probe must still compare equal"
status: complete
completed: 2026-12-14
---

# 82-07 Summary: the navigation pill and the closing phone sweep

The phone Console's floating navigation pill now sits on the Console page colour with the Console
hairline in both themes, as approved on the before/after mockup. A new closing sweep opens every
Console route at 390px, in Light and Dark, and checks that every control keeps a 44px hit area,
that every line of text reads at 4.5:1 against what is behind it, and that a control reached
with the keyboard shows its focus ring. It found one gap, the Editor's 36px text tabs, which are
now 44px on a phone. The design reference, the skill's as-of line, the Console components page
description and the phone probe's docstring are updated.

Owner review of the phone captures remains; Phase 82 closes only on the owner's go.
