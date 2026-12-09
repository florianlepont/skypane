# The Console design system

The Console is the administrator's set of pages, flatter and denser than the personal pages, from 960px up. Personal
pages, a plain user's pages and every layout below 960px are untouched. This file describes the Console as built and
is the one place its rules are written; the page that shows every variant in the real Console look is
`/components/console`. Where the code and this file disagree, the code wins and this file gets fixed.

## Scope and breakpoints

- **Which pages.** Fleet (the list, a frame and its pages, Battery, Versions), the fleet release policy, Releases,
  System, Users, Editor, Activity, Prepare a frame, the frame label on screen and the Console components page. The
  server puts `dashboard-shell--console` on the shell element of such a page, chosen from the page and the signed-in
  principal and never from the request. There is no body class, and a bare page or an error page never carries it.
  The Console components page is itself a Console page, so its samples need no scope of their own.
- **Two sheets.** `companion/static/style-console.css` holds the tokens, the remaps and the shared components;
  `companion/static/style-console-lists.css` holds the Editor, Users and Activity lists and the filter bar, row menu
  and pager they share. Both are linked after every other sheet, on Console pages only, and a Console rule never goes
  in another sheet.
- **Floor.** Every selector is written under the scope, and every declaration that paints sits in a `screen` media
  query of 960px or wider. A phone, a personal page and a printed page are therefore the same with or without the
  sheets. The custom properties themselves are declared outside the query so that the toast regions, which sit
  outside the shell, can read them.
- **Breakpoints above the floor.**

| From | What changes |
|------|--------------|
| 960px | the flat sidebar, compact controls, flat rows and lists; Fleet is two screens joined by a back link |
| 1200px | the Fleet list becomes a 320px column beside the frame and the back link is no longer shown |
| 70rem | the Editor switches from flat card-form rows to table rows on one grid |
| 79.5rem | Users switches from single-line rows to a table of 32px rows |

- **Console-only markup.** An element that exists only for the Console desktop carries `data-console-only` and
  `hidden`; the Console sheet shows it with a `display` rule under its scope (an author `display` beats the
  user-agent `hidden` rule), so a phone and a personal page render as if it were absent. The builders are in
  `companion/ui/console_only.py`.

## Tokens

Every `--console-*` token is declared on the scope and on the page element that holds it, in the three theme blocks of
`tokens-and-theming.md` (Light, Auto-dark and explicit Dark). Text, accent and the ok, warning and error colours stay
the shared tokens.

### Colours

| Token | Light | Dark | Used for |
|-------|-------|------|----------|
| `--console-page` | `#FFFFFF` | `#161A24` | the one flat page colour behind a Console page; Dark is the shared canvas colour |
| `--console-sidebar` | `#F1F3F6` | `#12151D` | the sidebar column; Light is the shared canvas colour, Dark the sky top |
| `--console-line` | `#E3E7ED` | `#262C3B` | row separators and section hairlines, never the only edge of a control |
| `--console-tint` | `#EAEEF3` | `#202636` | the current item, a selected row, hover, the picture box of an Editor row, an opened detail panel |
| `--console-line-strong` | `#79818F` | `#737B8E` | the edge of an input, select, search field, chip, pager button and dashed slot |

### Lengths

| Token | Value | Used for |
|-------|-------|----------|
| `--console-sidebar-w` | `176px` | the sidebar column; the shell grid, the docked unsaved-changes bar and the toast regions all read it |
| `--console-control-h` | `28px` | the drawn height of a button, field, select and segmented track |
| `--console-item-h` | `28px` | a sidebar item |
| `--console-row-h` | `34px` | a list row, a key-value row, a details summary, a version row |
| `--console-table-row-h` | `32px` | a table row and its header |
| `--console-list-w` | `320px` | the Fleet list column from 1200px |
| `--console-key-w` | `11rem` | the label column of a key-value row and the name column of a details row |
| `--console-hit` | `44px` | the invisible hit area added under a coarse pointer |
| `--console-radius` | `6px` | the radius of a surface outside the shell, such as a toast |
| `--console-field-touch-size` | `16px` | the text size of an input or select under a coarse pointer |
| `--console-subheading-size` | `11px` | the sub-heading voice |
| `--console-subheading-tracking` | `0.06em` | the letter spacing of the sub-heading voice |

### Remapped on the scope

The scope also re-declares shared tokens, so every shared component flattens without a rule of its own. These are not
`--console-*` tokens and are not in the manifest.

- **Type:** page title 18px (tracking -0.01em), headings and card titles 13px, body and labels 13px, captions 12px.
- **Radius:** the control, card, sheet and the 8, 10 and 12px radii become 6px, the chip radius 4px. The pill radius
  and the spacing scale are deliberately not remapped, so switches, dots and layout keep their shape.
- **Shadow:** every glass, control, card and pop shadow is `none`.
- **Surface:** the glass fill, the solid glass and the dominant colour are the page colour; the glass border, the
  glass hairline and the shared border colour are the hairline; the secondary colour is the tint; the glass highlight
  is transparent.

## Where it is checked

- **The manifest.** The `console` section of `companion/testdata/design_system_tokens.json` records every token above
  with its Light and Dark value. `companion/test_console_stylesheet.py` compares it with the served sheets,
  `companion/browser/test_browser_console_tokens.py` resolves it on a Console page and on the Console components page
  in Light, Dark and Auto-dark, and `companion/test_console_reference.py` compares it with the two tables of this
  file. The drift test of the personal design reads only its own named sections.
- **The page.** The Console components page is the living catalogue of the Console variants.
