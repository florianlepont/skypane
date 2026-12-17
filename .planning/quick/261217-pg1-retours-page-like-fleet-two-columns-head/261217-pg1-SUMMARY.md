---
phase: quick-261217-pg1
plan: 01
status: complete
subsystem: companion-console
tags: [console, feedback, retours, layout, fleet-split]
key-files:
  modified:
    - companion/pages/retours_page.py
    - companion/console/retours.py
    - companion/i18n_fr/retours.py
    - companion/static/style-console.css
    - companion/static/style-console-phone.css
    - companion/test_console_retours.py
    - companion/test_console_csv_export.py
    - companion/browser/test_browser_console_retours.py
    - companion/browser/test_browser_console_csv_menus.py
    - companion/testdata/render_baseline.json
    - .claude/skills/sketch-findings-skypane/references/console.md
    - .claude/skills/sketch-findings-skypane/SKILL.md
commits:
  - 6620f2c feat(console): lay the Feedback pages out like the Fleet page
  - 43a3142 style(console): draw Feedback with the Fleet split and sticky day headings
  - dcc428f test(console): prove the Fleet-style Feedback layout in a browser
---

# Quick task 261217-pg1: Feedback (Retours) page laid out like the Fleet page

## What changed

- **Markup (D-01..D-05, D-07).** `/console/feedback` and `/console/feedback/<id>` render a
  `fleet-split retours-split` (`data-fleet-mode` "list" / "message") with the Fleet list column
  (`fleet-list retours-listing` > `fleet-list__head` > `fleet-list__title` with the h1 narrow / h2 wide
  heading and the ⋮ export menu in `fleet-list__actions`, then `fleet-list__body`). The pane shows the
  Fleet halo placeholder with `icon-message`: "Select a message" / "Sélectionnez un retour", or, with no
  kept message, "No feedback yet" / "Aucun retour pour l’instant" (also inline under the title below
  1200px). No ⋮ when nothing is kept (also on the 503 page). The message page head is
  `fleet-head retours-head` with an h1 `fleet-head__title retours-head__title`; both sections sit in a
  `fleet-blocks retours-blocks` wrapper. The list handler passes `omit_title=True` and no `action_html`.
  New strings `retours.select_title/select_hint/empty_title/empty_hint` (EN + FR); `retours.empty` removed.
- **CSS (D-03, D-06).** The Feedback-only 1200px grid and `.retours-split__list {display:none}` are gone
  (shared Fleet split rules draw both columns). `.retours-head` lost its extra margin; the sections stack
  with one section gap (group-block bottom margin zeroed inside `.retours-blocks`). `.retours-day` is
  sticky on the page colour: top 0 (−space-sm inside the 1200px list body so it meets the body's top edge,
  Chromium insets sticky by the scroller's padding), `calc(48px + var(--safe-top))` on a phone. The list
  title line keeps the 30px control height with no ⋮. style-console.css net −7 lines.

## Measured in Chromium at 1440×800 (before writing tests)

| | Fleet frame page | Feedback message (after) |
|---|---|---|
| h1 left / top / size | 588 / 48 / 19px | 588 / 48 / 19px |
| first block left / top / width | 588 / 148.4 / 760 | 588 / 148.6 / 760 |

Before the change the message pane sat 32px further right (left 620). Stuck day heading at 1440: 62 = list
body top; at 1000: 0; at 390: 48. ⋮ on the title's line at 390 and 1440.

## Tests

- New/updated unit tests in `companion/test_console_retours.py` (list split + head menu, message split +
  head classes + fleet-blocks, empty-state placeholders and no menu, no menu on the storage failure) and
  `companion/test_console_csv_export.py` (menu now on the list head; a message is seeded since an empty
  store has no menu).
- New browser tests in `companion/browser/test_browser_console_retours.py` (select pane + 360px column +
  ⋮ on the title line at 1280; phone list alone with ⋮ on the title line; empty store with no ⋮ and the
  placeholder at 1280 and 390; sticky day headings at 1280 and 390; message h1 and first section equal to
  a frame page's within 1px), light/dark, EN/FR. CSV menu browser test selector updated.
- Render baseline regenerated: only stylesheet digests moved (16 Fleet/console-shell entries); no
  pinned digest in `test_sign_in_surfaces.py` needed a change.

## Deviations

- [Rule 2] Sections inside `.retours-blocks` get `margin-bottom: 0` so the gap between Message and Frame
  state equals a frame page's section gap (it was 56 + 24px).
- [Rule 2] `.retours-listing .fleet-list__title { min-height: var(--console-control-h) }` so the list head
  does not shrink when the ⋮ is absent.
- `companion/test_console_csv_export.py` was touched (not in the plan's file list) for the moved menu.

## Gates

- ruff (companion), mypy (106 files), function size ≤ 80 (6016 functions over every listed tree),
  comment-history guard: all pass.
- Whole companion suite, browser tests included (`pytest -n 4 companion`): **18170 passed, 3 skipped**
  (root-euid permission-bit skips), 0 failed, 54 min.
- `./scripts/run-all-tests.sh` (coverage gate) was not run separately; the companion suite above
  covers every touched module.
