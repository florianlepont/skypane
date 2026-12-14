---
phase: 82-flat-console-on-phone
plan: 08
subsystem: companion-ui
tags: [console, css, cleanup, guard]
requires: [82-07]
provides:
  - 84 rules of the older Console look removed from the shared sheets (style.css, style-admin.css, style-airlines.css, style-c-lists.css), with no computed change on any Console page or personal page
  - a guard, companion/browser/test_browser_console_old_look.py, that names a shared rule a Console page matches, the Console sheets fully override and no personal page matches
  - the phone anchor strip (markup, CSS, its part of fleet-anchors.js) and the wake interval's preset chips (markup, CSS, JS, string) removed
key-files:
  created:
    - companion/browser/test_browser_console_old_look.py
  modified:
    - companion/static/style.css
    - companion/static/style-admin.css
    - companion/static/style-airlines.css
    - companion/static/style-c-lists.css
    - companion/static/style-console.css
    - companion/static/style-console-phone.css
    - companion/static/fleet-anchors.js
    - companion/static/value-controls.js
    - companion/console/fleet_view.py
    - companion/settings/wake_interval.py
    - companion/i18n_fr/display.py
    - companion/testdata/render_baseline.json
decisions:
  - "Usage was measured in the served pages, not guessed: every rule of every non-Console sheet was matched against the swept Console routes and twenty personal routes at 390 and 1280px, then each rule a Console element matches was removed from the live page and the computed style of its elements compared, at 390, 768, 960, 1280 and 1440px in both themes"
  - "A rule was deleted only when it changed nothing on any Console page and matched nothing on a personal page; every deletion was then checked with a full computed-style capture of the Console (all routes, five widths, two themes) and of the personal pages, before and after: no difference beyond run-to-run noise (relative times, animation timing, random pairing ids)"
  - "That check caught two rules the per-rule probe had called dead because a colour transition hid the change (.fleet-option__button--danger, .users-table .users-row:first-child); both stay, and the guard now turns transitions off while it measures"
  - "Kept on purpose: rules a personal page can draw in a state the guard does not open (a dialog's select, drawings and sparklines, the battery card rules that the contrast and status tests read), rules behind a user state (hover, focus, checked, [hidden], the script gate), rules that declare a custom property or an animation, and the frame-preparation and calibration views (Phases 74.1 and 74.2 still change them)"
  - "fleet-anchors.js keeps its name and its two remaining jobs: centring the selected frame in the wide list and bringing a section the server named to the top of a phone's screen"
  - ".airline-group and .users-row leave the glass @supports list (Console only, fully overridden there; checked unchanged); test_sky_contrast now checks a plain data table for the glass instead of the Editor table"
status: complete
completed: 2026-12-14
---

# 82-08 Summary: the older Console look retired from the shared sheets

## Inventory

Measured on the served pages (Console routes of the sweep, twenty personal routes):

| Measure | Rules |
|---|---|
| Rules of a shared sheet that match a Console element | 1041 |
| ... that no personal page matches (Console only) | 669 |
| ... of those, changing nothing on any Console page (dead) | 123 |
| Deleted (dead, Console only, outside the kept groups) | 84 |

Five rules first taken as dead were put back after a before/after capture of every route with transitions frozen showed a change: the danger fleet option button, the first users row, the rollout bar's error and wait segments, and the battery status icon colour. A per-rule probe read the old value mid-transition, so the guard now freezes transitions.

Deleted, by sheet and family:

| Sheet | Family | Rules |
|---|---|---|
| style-admin.css | Fleet list and frame page (old cards, splits, tiles) | 20 |
| style-admin.css | Users table and phone cards | 14 |
| style-admin.css | Battery page | 11 |
| style-admin.css | Versions page and rollout | 4 |
| style-admin.css | Activity | 2 |
| style-airlines.css | Editor table (old card rows) | 27 |
| style-c-lists.css | Editor table | 1 |
| style.css | Editor table, Fleet block, Users row | 5 |

The remaining Console-only rules are live: they still draw part of a Console page (layout the Console
sheets build on). Moving them into the Console sheets is a refactor with no visible gain and was not done.

## Markup

The phone anchor strip of a frame's page (its nav, its CSS in style-admin.css, style.css and the phone
sheet, and its part of fleet-anchors.js) and the wake interval's preset chips (hidden at every width
since the Console's one-line settings) are gone, with their tests updated to say they are absent.

Phase 82 closes only on the owner's go.
