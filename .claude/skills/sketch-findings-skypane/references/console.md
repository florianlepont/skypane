# The Console design system

The Console is the administrator's set of pages, flatter and denser than the personal pages, from 960px up. Personal
pages and a plain user's pages are untouched. Below 960px the Console takes the same flat look through its phone sheet (see Phone below). This file describes the Console as built and
is the one place its rules are written; the page that shows every variant in the real Console look is
`/components/console`. Where the code and this file disagree, the code wins and this file gets fixed.

## Scope and breakpoints

- **Which pages.** Fleet (the list, a frame and its pages, Battery, Versions), the fleet release policy, Releases,
  System, Users, Editor, Activity, Prepare a frame, Factory reset, the frame label on screen and the Console
  components page. The server puts `dashboard-shell--console` on the shell element of such a page, chosen from the
  page and the signed-in principal and never from the request. There is no body class, and a bare page or an error
  page never carries it. The Console components page is itself a Console page, so its samples need no scope of their
  own.
- **Two sheets.** `companion/static/style-console.css` holds the tokens, the remaps and the shared components;
  `companion/static/style-console-lists.css` holds the Editor, Users and Activity lists, the System list, and the filter
  bar, row menu and pager they share (the Fleet page links both sheets). Both are linked after every other sheet, on Console pages only, and a Console rule never goes
  in another sheet.
- **Floor.** Every selector is written under the scope, and every declaration that paints sits in a `screen` media
  query of 960px or wider, so a phone, a personal page and a printed page are drawn as if the sheets were absent. Only
  the custom properties are declared outside the query, so that the toast regions, which sit outside the shell, read
  them too.
- **Breakpoints above the floor.**

| From | What changes |
|------|--------------|
| 960px | the flat sidebar, compact controls, flat rows and lists; up to 1199px a frame is a screen of its own with a back link |
| 1200px | the Fleet list becomes a 360px column beside the frame and the back link is no longer shown |
| 70rem | the Editor switches from flat card-form rows to table rows on one grid |
| 79.5rem | Users switches from single-line rows to a table of 34px rows |

- **Console-only markup.** An element that exists only for the Console desktop carries `data-console-only` and
  `hidden`; the Console sheet shows it with a `display` rule under its scope (an author `display` beats the
  user-agent `hidden` rule), so a phone and a personal page render as if it were absent and the phone comparison
  leaves it out. The builders are in `companion/ui/console_only.py`. Shared markup is restyled, not changed.

## Phone

Below 960px a Console page takes the flat look of the desktop Console. The one sheet that draws it is
`companion/static/style-console-phone.css`, linked after the two desktop Console sheets on Console pages only. Every rule is
scoped to `dashboard-shell--console` and sits in a `screen` media query that ends at 959.98px, so the desktop sheets and
every personal page are untouched by construction; the tokens are the desktop's. The floating navigation pill (Fleet,
Users, Editor, System, More) stays, drawn on `--console-page` with a `--console-line` hairline in place of the personal
pages' glass surface and edge (its shape, size, shadow and accent slider are the personal pages').

- **One page colour, no card, no shadow, no blur**, and the same type scale as the desktop (title 19px, text 14px, caption 13px).
- **Rows are 44px**, so the row is the touch target; every second row of a list or section is on `--console-zebra`.
- **Section and group headings** use the sub-heading voice (13px bold uppercase, 0.05em tracking).
- **Shared with the desktop.** The rules of the Fleet page and a frame's page that do not depend on the width (flat groups,
  tiles drawn as rows, one-line settings) are in a plain `screen` query in `companion/static/style-console.css`, so a phone reads them too;
  the phone sheet only changes what a phone needs differently: 44px rows and controls, the key column at 8rem.
- **A frame's page** reads like a phone's settings list, with no anchor strip and no tabs; a section the server names after
  a save is scrolled to. The order is State, Settings, Access, Tools, then the support sections Identity and Diagnostics
  (Diagnostics is left out only when the frame never checked in and reports none). Every row is 52px at least, every second row of a section on
  `--console-zebra`, a name in full ink (15px, semibold) over one muted line. A State row leads with a status dot
  (`--color-status-ok/warn/error`, `--color-switch-off` for none) and a row with a detail page is a link marked by a
  chevron alone. A setting is one row with its value at the right in the native list (`select`) that the phone opens in
  its own picker: the wake interval offers 1, 2, 5, 10, 15, 30 and 60 min (`[data-minutes-menu]`, a stored value outside
  them is listed too) and copies the choice into the minutes field; the image refresh shows its own list. Change Wi-Fi,
  the Tools rows and the owner's Reassign are rows with a chevron: the row's button is laid over the whole row with its
  text kept for assistive technology, a danger action names itself in `--color-status-error`, an unavailable action
  keeps the line that says why, and Cancel the request stays a button.
- **Profile row on a phone.** The Profile row (first in a frame's Settings) has no shown-value select: its three tiles
  `.profile-choice__option` sit full width under the row's name and line, equal columns 64px tall with the icon above
  the label, the "early testers" hint (12px, 70% ink) under Both; the tiles keep a 44px hit area and the confirmation
  opens as a bottom sheet.
- **Users and Activity.** Users is flat two-line rows on the page: the address (with a muted "(you)" on your own), then a
  status dot (green active, amber invited, grey archived) and "Role · frames", ending with the status word when the
  person is not active ("· Invited"); no pill and no switch, the row menu at the right and every second row on
  `--console-zebra`. Every menu item has an icon, and Archive the account (Reactivate once archived) is one of them. Activity is one flat list of hairline rows, 44px at least,
  under day headings (13px bold uppercase on a strong rule); a successful event does not repeat its outcome.
- **Editor.** The search field leads on its own line with one "Show <choice> ›" row under it, on the zebra tint: the
  system's own list of the filters lies over the whole row and chooses the filter's radio (`.filter-pick`, Console phone
  only; the desktop keeps its text tabs and More filters menu). Expand all goes with the Airlines table when a filter
  leaves the table empty. The airlines are one flat list of hairline rows with no card, an airline still to illustrate keeps its picture button at
  the right of its row, and Expand all sits at the right of the Airlines heading, clear of the Unidentified rows. On every
  width the Airlines heading is one section gap (56px) under the last Unidentified row, and Expand all is centred on its line.
- **Versions page.** The sections are one section gap (56px) apart, like a frame's page. The update on offer is a flat tinted
  band with no border or corner (from 960px it spans the section like a row, in line with the running version under it), the
  release list is a hairline list with no card, and a release's Install is a bordered 44px button. One note reads "Notes", a
  count only says more than one; the Install automatically row keeps its sentence under its label.
- **System.** The desktop's list of expandable rows, in place of the tiles and the topic groups: its rules sit in a plain
  `screen` query in the lists sheet. On a phone a row's summary is two lines, 56px at least (the icon and the name over the
  state word with its dot and the headline, which wraps rather than ending in an ellipsis, the chevron at the right),
  every second row is on `--console-zebra`, and a row
  opens in place; a card in the detail puts its value under its name.
- **Battery.** The desktop's flat Battery page, its rules in a plain `screen` query in the lists sheet: no box, no ring, the
  history download as the header button from 960px. On a phone the 44px figure and its bar lead, then one line "state ·
  voltage · age"; the chart is headed Trend with discreet text tabs 7 d / 30 d / All at its right (over a daily series only;
  each shorter period is its own server-drawn chart in hidden Console-only markup, the script shows one), no unit switch and
  no off-range low-battery caption; the readings are 48px zebra rows of time, level and voltage with no column headings, the
  Show all row and the history download as chevron rows, the download last on the page.
- **Compact title bar.** On every Console page on a phone, once the page's `<h1>` scrolls away a 48px bar at the top of the
  screen repeats it centred (a frame's state dot before its name) beside the way back at the left ("Fleet" on a frame,
  the frame's name on Battery, nothing on Team or Activity). The shell script (`companion/static/nav-dropdown.js`) builds it from the page,
  hidden from assistive technology and out of the tab order. On Activity the day heading sticks under it.
- **Release policy.** The rollout block leads with its title (no icon), a 6px bar, and Pause and Stop promotion side by side
  as two 44px buttons; every second policy row is on `--console-zebra`. The type strip stays the desktop's segmented track.
- **Prepare a frame and Factory reset.** No card around the steps: each step is a section under a hairline, the open
  one titled in the sub-heading voice, a finished one collapsed to its line with the green check; the write's 6px bar and
  its stage and check rows on the zebra tint as from 960px, with 44px fields and buttons. The label page is unchanged.
- **Every page on a phone** (the closing sweep, `companion/browser/test_browser_console_phone_sweep.py`, over the desktop sweep's routes at
  390px in both themes): every button, row link, chip, field, disclosure and tab of the bar keeps a 44px hit area, so the
  Editor's text tabs are 44px tall; every line of text reads at 4.5:1 against what is painted behind it; a control reached
  with the keyboard shows its 2px focus ring. There is no 390px sample on the Console components page: its samples are the
  desktop's, and the phone draws the same components through the phone sheet.
- Done: the Fleet list (flat 44px rows, name and caption on one line, state dot, last seen, chevron), a frame's page,
  Users, Activity, the Editor, System, Battery, the Versions page, the release policy, Prepare a frame, Factory reset and
  the navigation pill.

**No older look.** The Console is drawn by its own sheets (`companion/static/style-console.css`,
`companion/static/style-console-lists.css`, `companion/static/style-console-phone.css`) over the shared base. The older
Console look (glass cards, tiles, splits, the phone anchor strip, the Editor's card rows, the wake interval's preset
chips) is gone from the shared sheets and from the markup. `companion/browser/test_browser_console_old_look.py` keeps it
gone: it names any shared rule that a Console page matches, that the Console sheets fully override and that no personal
page matches. Such a rule is deleted, not overridden again.

## Rules that never bend

- No shadow and no blur anywhere in the scope, a dialog backdrop included, and one flat page colour.
- A radius is at most 6px (4px for a chip); circles, switches and status dots keep their round shape.
- No card, tile or glass: a block is a run of rows on the page colour. A row carries no rule of its own, and neither does a section: the room above a heading (`--console-section-gap`, 56px, never above the first) and below it (`--console-heading-gap`, 18px) separates sections. A table header is plain over one hairline. Every second row of a list, table or section has the light `--console-zebra` tint; a selected, hovered or warning row keeps its own. The Editor and Activity are the exceptions: their rows are told apart by a hairline under each, with no tint.
- A control is drawn 30px high for every pointer; a coarse pointer adds only an invisible 44px hit area, never a bigger
  control and never more space (see [Touch](#touch)).
- A hairline is never the only edge of a control: a field, select, search field and chip use the strong edge.
- A state is never colour alone: it is words, with a dot.
- Only the type scale below, and the 13px bold uppercase voice only for sub-headings.
- Icons are existing sprite symbols only; a decorative one is hidden from assistive technology, an action row has no
  icon, and an icon-only control has an accessible name.
- A Console rule lives in the two Console sheets, under the scope, inside a screen query of 960px or wider, with no
  colour literal outside a custom-property definition.
- The Console sidebar has no Console link; a "My frames" link sits above Account.
- A type row of the Editor keeps the dimmed picture it inherits.
- Every new string is an `i18n.msg` with a French entry and fits the 196px sidebar.

## Which component for which job

| Job | Use | Not |
|-----|-----|-----|
| Move between Console pages | [Sidebar item](#sidebar-item) | tabs or a top bar |
| Go back to the personal space | [My frames link](#my-frames-link) | a segmented space control |
| Name facts about one thing | [Key-value row](#key-value-row) | a card of tiles |
| Many things of one kind that each open a page | [List row](#list-row) | a table |
| Many things with several columns | [Table](#table) | rows with columns faked by spacing |
| Blocks of detail most readers skip, state first | [Details row](#details-row) | tiles with a topic group below |
| Return from a frame screen to the list between 960 and 1199px | [Back link](#back-link) | the phone's frame chips |
| A picture beside a name | [Editor thumbnail](#editor-thumbnail), or the [Dashed slot](#dashed-slot) when it is missing | a large picture |
| Something just happened | [Toast](#toast) | a dialog |
| Anything else: buttons, fields, switches, filters, menus, steps | [Other Console controls and patterns](#other-console-controls-and-patterns) | a new look for a shared component |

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
| `--console-zebra` | `#F4F6F9` | `#1A1F2D` | every second row of a list, table or section: lighter than the tint, with no border |
| `--console-line-strong` | `#79818F` | `#737B8E` | the edge of an input, select, search field, chip, pager button and dashed slot |

### Lengths

| Token | Value | Used for |
|-------|-------|----------|
| `--console-sidebar-w` | `196px` | the sidebar column; the shell grid, the docked unsaved-changes bar and the toast regions all read it |
| `--console-control-h` | `30px` | the drawn height of a button, field, select, switch button, add chip and segmented track |
| `--console-item-h` | `34px` | a sidebar item |
| `--console-dialog-gap` | `40px` | the space between the last part of a dialog and its buttons |
| `--console-row-h` | `36px` | a list row, a key-value row, a details summary, a version row |
| `--console-table-row-h` | `34px` | a table row and its header |
| `--console-list-w` | `360px` | the Fleet list column from 1200px |
| `--console-key-w` | `11.5rem` | the label column of a key-value row and the name column of a details row |
| `--console-title-size` | `19px` | the page title |
| `--console-text-size` | `14px` | headings, body, labels, fields and controls |
| `--console-caption-size` | `13px` | captions, hints, state words, the table header |
| `--console-hit` | `44px` | the invisible hit area added under a coarse pointer |
| `--console-radius` | `6px` | the radius of a surface outside the shell, such as a toast |
| `--console-field-touch-size` | `16px` | the text size of an input or select under a coarse pointer |
| `--console-subheading-size` | `13px` | the sub-heading voice |
| `--console-subheading-tracking` | `0.05em` | the letter spacing of the sub-heading voice |
| `--console-section-gap` | `56px` | the room above a section heading after the first |
| `--console-heading-gap` | `18px` | the room below a section heading |

### Remapped on the scope

The scope also re-declares shared tokens, so every shared component flattens without a rule of its own. These are not
`--console-*` tokens and are not in the manifest.

- **Radius:** the control, card, sheet and the 8, 10 and 12px radii become 6px, the chip radius 4px. The pill radius
  and the spacing scale are deliberately not remapped, so switches, dots and layout keep their shape.
- **Shadow:** every glass, control, card and pop shadow is `none`.
- **Surface:** the glass fill, the solid glass and the dominant colour are the page colour; the glass border, the
  glass hairline and the shared border colour are the hairline; the secondary colour is the tint; the glass highlight
  is transparent.
- **Type:** the sizes of the next section.

## Type scale

| Role | Size | Weight | Used for |
|------|------|--------|----------|
| Page title | 19px | bold, tracking -0.01em | the one page heading |
| Heading, card title | 14px | semi-bold | headings inside a page, dialog titles |
| Body, label | 14px | regular | rows, fields, controls, sidebar items |
| Caption | 13px | regular, secondary ink | a row's detail line, state words, hints, Activity and Editor figures |
| Table header | 13px | semi-bold, secondary ink in the Editor | the head row of a table |
| Sub-heading | 13px | bold, uppercase, 0.05em tracking, text colour | `.section-label`, `.update-hist__title`, `.nav-group__label`, the Editor's missing-pictures label, the step titles of Prepare a frame |
| Field text | 14px | regular | an input or select; 16px under a coarse pointer |

Mono is for identifiers only. Secondary ink is the text colour at 70%, as everywhere.

## Components

| Component | Class | Drawn size | Sample |
|-----------|-------|------------|--------|
| Sidebar item | `.sidebar-link`, `.sidebar-link--active` | 30px high, 16px icon | [sample](/components/console#components-console-sidebar-item) |
| My frames link | `.sidebar-link--to-personal` | 30px high | none |
| Key-value row | `.row`, `.console-row-icon` | 36px or more, 14px icon | [sample](/components/console#components-console-key-value-rows) |
| List row | `.fleet-frame-row` | 36px | [sample](/components/console#components-console-list-rows) |
| Table | `.users-table` | 34px rows | [sample](/components/console#components-console-table) |
| Details row | `.system-list__row` | 36px summary, 14px icon | [sample](/components/console#components-console-details-rows) |
| Back link | `.console-back` | 30px high, 16px chevron | [sample](/components/console#components-console-back-link) |
| Editor thumbnail | `.airlines-lead` | 44 by 26px | [sample](/components/console#components-console-editor-pictures) |
| Dashed slot | `.airlines-missing__slot` | 44 by 26px | [sample](/components/console#components-console-editor-pictures) |
| Toast | `.toast` | flat, 6px radius | [sample](/components/console#components-console-toast) |
| Attention row | `.fleet-frame-row--attention` | 36px, reason on the line (its own line on a phone) | [sample](/components/console#components-console-attention-row) |
| Diagnostic count row | `.diag-count`, `.diag-count--warn`, `.diag-count--error`, `.diag-count--none` | 36px, 14px icon | [sample](/components/console#components-console-diagnostic-counts) |
| Feedback row | `.retours-row`, `.retours-row--unread`, `.retours-day` | 56px, 8px state dot | [sample](/components/console#components-console-feedback-rows) |
| Sidebar unread count | `.sidebar-link__count` | caption-size numeral at the right edge | [sample](/components/console#components-console-feedback-entry) |
| Download menu | `.export-menu` | 30px trigger, items with a 16px icon | [sample](/components/console#components-console-download-menu) |
| Button and icon button | none | 30px high, icon 30 by 30px | none |
| Field and select | none | 30px high | none |
| Segmented track | none | 30px track, 24 or 26px choices | none |
| Switch | none | 32 by 18px track, 14px thumb, in a 30px button | none |
| Add chip | none | 30px square, 16px icon | none |
| Filter bar and chips | `.filter-chip`, `.filter-more__toggle` | 30px | [sample](/components/console#components-console-filters) |
| Text link action | `.airlines-expand-all__button`, `.airlines-show-others__button` | bold text, 44px hit area | [sample](/components/console#components-console-text-actions) |
| Row menu | none | 30px trigger and items | none |
| Zebra rows | `.row` | every second row on `--console-zebra`, no rule | [sample](/components/console#components-console-key-value-rows) |
| Dialog action row | none | 30px buttons | none |
| Unsaved-changes bar | none | docked beside the sidebar | none |
| Plain steps | none | hairline steps | none |
| Release surfaces | none | sections under one hairline, 36px version rows | none |

### Sidebar item

A link of 34px (`--console-item-h`) at 14px with a 16px icon, 10px inline padding and a 10px icon gap; 8px under a group label, 12px above and below the hairline between groups. The current item is a plain tint (`--console-tint`) with
semi-bold text and `aria-current="page"`, never an accent fill; hover is a lighter tint. The sidebar is a flat,
full-height column on `--console-sidebar` with one hairline on its right edge. Its group label ("Admin") uses the
sub-heading voice, the only hairline is the one between two groups, and the last group (My frames, Account) is pinned
above Sign out. One landmark named "Primary navigation" is exposed. The markup is the personal sidebar's.

### My frames link

The sidebar's way back to the personal space: a plain item with a decorative chevron, named by its text ("My frames",
"Mes cadres" in French), above Account. It goes to the personal Home and is never current. The personal sidebar keeps its single
Console link and the phone More sheet its row.

### Key-value row

A hairline row of the shared row markup: the label, then the value and its muted line, on one line that wraps when it
must. A label may lead with `.console-row-icon`, a 14px decorative icon (`aria-hidden`, so the label stays the
accessible name) built by `row_icon_html` in `companion/ui/console_only.py` from an existing symbol: person rows
`icon-person`, Diagnostics rows `icon-nav-history` (Last report), `icon-refresh` (Last restart), `icon-server`
(Memory), `icon-radio` (Wi-Fi), `icon-warning` (Failed wakes) and `icon-device` (Screen). The Diagnostics section
opens with six period counts (Check-ins received, Crashes, Failed wakes, Wi-Fi failures, Updates, Redraws; icons
`icon-nav-history`, `icon-warning`, `icon-warning`, `icon-radio`, `icon-nav-update`, `icon-device`): a count's status is
its icon and value in the status colour (`.diag-count--error` red for crashes and failed updates, `.diag-count--warn`
amber otherwise and for check-ins under 80%, the amber value mixed 55% with the ink for 4.5:1; `.diag-count--none` muted
for "Not reported"). Its period is a quiet native select at the right end of the heading line (caption size, muted, no
edge or fill, a 14px chevron, 16px text under a touch pointer, its box pulled back to the heading's line height), a GET
form that submits on change and keeps the section anchor; Since delivery adds one muted caption under it. An action row (Add a
co-manager, Reassign, the Tools section buttons, Pair frame, Re-activate) never has an icon, and the plus of Add a co-manager is a plain
14px icon in the icon column because the row is the control. On a frame, the State and Settings tiles are drawn as these rows: icon and
label in the `--console-key-w` column, the value (its state in words with a 6px dot), an optional Details link, and the
controls of a Settings row under the value. Every section of the frame page shares one left text edge: the 14px icon
column and its gap (22px) are left empty where a row has no icon, so Identity, Frame and the add row line up with the
rows that do. The three setting rows are 60px each whatever the wrapping of their name; the unit after a stepper's field
keeps a fixed width, so the steppers line up. The Tools section's rows are a label over its sentence with one
10rem-wide button at the right; a copyable identifier shows a 14px copy icon on hover and focus.

The frame's Battery and Versions pages leave the fleet list and take the column of every other Console page without it
(Users, Editor, Activity, Version policy, System): the page width cap of 1440px less the 64px side padding, centred, so
the title and the content start and end at the same edges on all of them.

### List row

One 36px line: a status dot, the name, the state and owner, the last-seen word, with no rule between rows. The word
"Online" is not drawn (the last-seen word says it; the word stays in the accessibility tree, clipped like visually
hidden text), and any other state keeps its visible word. The dot is 8px and coloured only for a problem (no contact,
a warning): a healthy, resting, waiting or retired frame keeps the dot's place empty so names share one edge. The State
rows of a frame follow the same rule, and its Last contact row has the colour of the list's verdict. The owner's address is not drawn (it is the Access
section's; the row still carries it). The selected row has the tint and a semi-bold name. Group labels use the
sub-heading voice with a hairline above each group. The chevron is hidden from 1200px, where the list is a flat 360px
column beside the frame. Users and Activity draw 36px rows of their own columns without a rule under each row.

### Table

No card and no fill: a plain header (13px) with one hairline under it, over 34px rows with no rule of their own, on one grid. Users is a table
from 79.5rem and the Editor from 70rem; below that they are flat list rows. A row's tint is only for a selected or
opened row. A pill is a 4px-radius chip.

### Details row

`companion/pages/system_list.py`: one native `details` per block, so a click, Enter or Space opens it with no script.
The summary is one 36px line: a 14px decorative icon, the name (semi-bold, in the key column), the state in words with
a 6px dot, the headline and a chevron that turns when the row opens. A block that needs attention (warning or error)
is open on first view. The body is the block's own card drawn as plain rows (its head is left out when the summary
already says it), without the card's `id`, so the page keeps one element per id. The list is Console-only markup and
replaces the tiles and the topic groups at every width (a phone draws its summary on two lines). A row with no card is a summary-only line with no marker.

### Back link

`.console-back`, built by `back_link_html` in `companion/ui/console_only.py`: a 30px "Fleet" link with a 16px chevron
at the top of a frame screen. It is shown from 960 to 1199px, where the list and a frame are two screens and the
phone's frame chips are hidden; elsewhere its `hidden` attribute keeps it out of layout and out of the accessibility
tree. The Battery and Versions pages have their own 30px back link to the frame (`.fleet-back`).

### Editor thumbnail

A decorative 44 by 26px picture on the tint before an airline's name (`.airlines-lead`, Console-only markup). The sheet
sets `object-fit: cover`: the picture fills its frame and is cropped, while a personal Editor page shows the whole
picture. A type row keeps its own picture in the same box, or, without one, the dimmed picture it inherits; an
airline with no picture shows a dashed empty frame. The unidentified prefixes are flat hairline rows (no frame, the prefix as plain mono text, "Name it" as a bold
text link underlined on hover).
airline with no picture shows a dashed empty frame. A type row that has its own picture offers one action at the right, drawn as an underlined text link (the
control's name, which stays its tooltip on a phone) rather than an icon button; a type without one keeps the dashed add slot.
Once eight or more airlines have no sighting and nothing to illustrate, the Console folds them
behind a "Show the N others" text link under the table (rows marked `data-fold`); a search or a chip shows them
like any row, and the phone and personal pages list every airline.
The table caption carries an "Expand all" text link at its right (Console only) that opens every airline
in view, then reads "Collapse all" and folds them back.
The Editor's filter tabs stop at three (All, Unidentified, To illustrate); the other two (Seen, Not seen yet)
are in a "More filters" menu whose toggle is a tab that takes the name of the chip in force, while a phone and a
personal page keep all five chips.

### Dashed slot

Where a type can take a picture, a dashed 44 by 26px slot on the tint holds the add-picture button
(`.airlines-missing__slot` on the Components sample). The dashed edge is `--console-line-strong`.

### Toast

Flat: no shadow, no blur, a hairline edge and the `--console-radius` radius. The toast regions sit outside the shell,
so their rules are written under `html:has(...)` of the scope, and they start at the right edge of the sidebar
(`left: var(--console-sidebar-w)`). A personal page keeps its floating toast.

### Attention row

A frame in the Fleet list's first group, "Needs attention · N" / "À surveiller · N": the dot is red when the frame
itself misbehaved (failed update, crash, failed wake) and amber otherwise, and the caption is its first reason, then
" · +N" when it has more (`fleet_frames_list.attention_line`). The caption carries `data-status="attention"` and the
full line as its title; the owner is not appended. Below 960px the row's text becomes a column, so the reason sits on
its own line. The zebra runs on across groups. The reasons and their order are `companion/frame_attention.py`.

### Diagnostic count row

The first rows of a frame's Diagnostic section, built by `diag_card.counts_items_html`: Check-ins received ("412 of
480", the percentage, "outside quiet hours"), Crashes, Failed wakes, Wi-Fi failures, Updates and Redraws, in that order;
battery is not counted there. Status sits on the icon and the value: `diag-count--error` (red) for crashes and failed
updates, `diag-count--warn` (amber, the value text mixed 55% with the ink for 4.5:1) for failed wakes, Wi-Fi failures
and check-ins under 80%, `diag-count--none` (muted) for "Not reported". The number always shows. Before the first
check-in there is one "No contact yet" row.

### Feedback row

One message of the Feedback / Retours list (`retours_page.row_html`) under an uppercase caption-size day heading
(`.retours-day`, a strong hairline under it, sticky on the page colour while the list scrolls: at the top of the
desktop list column, under the 48px compact title bar on a phone): line 1 the sender's name, semibold while Unread; line 2 the state dot and
word (Unread the accent dot, Read a hollow dot, Done green), the frame and the relative time. The text of the message is
never in the list. 56px rows, zebra from the first row of each day, the current row on the tint.

### Sidebar unread count

The Feedback entry (`icon-message`, after Users) ends in a plain numeral at the right edge, caption size, tabular,
muted; no pill. It is `aria-hidden` and a visually-hidden ", N unread" / ", N non lus" says it. Nothing shows at zero.

### Download menu

A list head's ⋮ "More actions" menu (`entity_list.row_menu_html` with `extra_class="export-menu"`), in the list
column's `.fleet-list__actions`, on the title's line at every width: the Fleet list's "Download health (CSV)" and the
Feedback list's "Download feedback (CSV)", each with `icon-download` before its label, on one line. The open panel
covers the list. The Feedback list has no ⋮ while no message is kept (nothing to download).

### Other Console controls and patterns

The page does not sample these; each is shown by the page that uses it, described in `page-patterns.md`.

- **Buttons and fields.** A button is 30px high, an icon button 30 by 30px; an input, select and search field are 30px
  with the strong edge and 14px text. A dialog's action row uses the same 30px buttons.
- **Profile tiles.** A frame's Profile row (`companion/pages/frame_profile_row.py`): from 960px one line in the value column, a
  400px group of three equal tiles (`.profile-choice`, `.profile-choice__option`) 30px tall (`--console-control-h`)
  with a 16px icon beside the label and the 11px hint under Both; the segmented control's idle and selected tokens;
  under a coarse pointer each radio reaches 7px past its tile for a 44px hit area. See
  [page-patterns.md](page-patterns.md) for the confirmation.
- **Segmented track.** A 30px track of 24px choices (26px on the Battery unit switch and the release type strip).
- **Switch.** Every switch (the frame's diagnostic LED, Users, Versions) is a 32 by 18px track with a 14px thumb in a 30px
  button; the checked and unchecked track colours are the shared ones, and touch adds the 44px hit area.
- **Add chip.** The plus chip of an add row (Add a co-manager) is a 30px square with a 16px icon; the row is the control and
  keeps the 44px hit area under touch.
- **Filter bar and chips.** A 30px search field and 30px chips with the strong edge; the scrolling strip keeps its edge
  and its checked colour. In the Editor the chips are plain text tabs (semi-bold, the count in a quieter weight, the
  current one underlined); the chips after the third are replaced by a "More filters" menu whose toggle is a tab that
  takes the name of the chip in force. Both are shown on the Console components page.
- **Text link action.** A bold accent-coloured text with no frame and an underline on hover, for an action that
  belongs to a whole table: "Expand all" at the right of its caption and "Show the N others" under it. It is Console-only
  markup with a 44px invisible hit area under a coarse pointer. Shown on the Console components page.
- **Row menu.** A 30px icon trigger, a flat panel on a hairline, 30px items, the danger entry kept.
- **Diagnostic period.** The Diagnostic section's heading line carries a native select (Last 24 hours, Last 7 days
  by default, Since delivery) inside a GET form that submits on change (`data-autosubmit`); a "Since 12 Dec" caption,
  or "Since delivery · last 90 days" when retention caps the period, sits under it (`diag_card.period_select_html`,
  `period_caption_html`).
- **Feedback message page.** One page per message: the h1 is the sender's name with a caption line (state · frame ·
  date); header actions are a "Mark as done" secondary button and a ⋮ menu (Mark as unread, Reopen feedback, Open the
  frame, each with an icon). The Message section is the escaped text in a pre-wrap block on the zebra tint (6px
  radius, 12 by 16px padding, line height 1.5); "Frame state when sent" is key-value rows (Frame, Sent by with the
  e-mail muted under the name, Battery, Last contact, Software version, Recent problems), an unknown value's row hidden.
  The page is a Fleet split (`fleet-split` with `data-fleet-mode="message"`): from 1200px the 360px list column stays
  beside it with the message's row current, and the message sits on a Fleet frame page's margins (the h1 is a
  `fleet-head__title`, 19px at the pane's 48px top and 32px left padding; the two sections are a `fleet-blocks` at the
  frame page's first-block top and width, one section gap between them); below 1200px the message is alone with a
  "Feedback" back link.
- **Feedback list page.** Laid out like the Fleet list: a list column whose head holds the title and the ⋮ download menu
  on one line, then the frame filter (from two frames with feedback: a chip menu from 960px, a native row below), the
  day groups above and 50 rows per page with a pager. From 1200px the pane beside it shows the Fleet placeholder (the
  `icon-message` bubble in a halo, "Select a message" / "Sélectionnez un retour", one muted hint); below 1200px the list
  is alone. With no message kept there is no ⋮ and the placeholder reads "No feedback yet" / "Aucun retour pour
  l’instant" (in the pane from 1200px, centred under the list title below). A frame filter with nothing to show keeps
  its caption with an "All frames" link.
- **Compact dialog.** The rename, invite and reassign dialogs (and the other compact ones): a 16px semi-bold title, a
  13px muted label over a 30px field, an optional muted 13px helper line under it (`.modal__helper`, Console-only markup:
  "This name appears in your list of frames.", "You get a link to send them. It is shown only once."), 16px between
  blocks, and Cancel and the action at their natural width (at least 76px, text centred) at the right edge, Cancel
  first. The Reassign dialog has no sentence, no "More details" disclosure and no choose-an-owner hint; what the change
  does is a box (0.5px edge, 8px radius, a hairline between lines, 10px above and below each, 13px text, 16px icons) in
  view, a second copy of the disclosure's list that is Console-only markup. The invite field is a plain text field with
  `inputmode="email"`, `autocapitalize="off"` and `autocorrect="off"` so a browser offers no address suggestions; the
  server validates the address. The Administrator checkbox stays under the field.
- **Battery summary.** The Battery page has one title and no frame: one line of the level, the voltage, a status tag and,
  at the right edge, when it was read; a 180px chart with the low-battery line dashed and no tinted band; the history
  download is a 30px secondary button with a download icon at the end of the page header (Console-only markup; the link
  under the card is not drawn; its label is "Download the history"). No ring gauge.
  The page is flat: no box, every part 8px in from the column. The summary is a 32px level with a thin level bar
  under it (a tick at the 20% low-battery mark), then Status, Voltage and Last reading as small captions over their
  values, one hairline under them. "Probably charging" is plain green text. "Last readings" and "Readings" are small
  uppercase headings. The readings table has two columns (Time, Voltage: the level is derived from the voltage, so
  it is not repeated), 36px rows, the age in brackets on the newest row only and seven rows until the "Show all"
  tick-box (no script) opens the rest. The chart's time ticks carry the day when they span several days; its fill
  is 8%, the low-battery note under it is a grey caption, and the selected unit is a white segment with a hairline.
- **State row of Versions.** One row under the "State" heading: "Software", what the frame runs (or the update on
  offer, with its Install button at the right) and when it was installed. The frame's facts and the link to the fleet
  policy are not drawn; a release is a line with 20px pills and a 30px secondary button (76px at least, text centred) at
  the right edge.
  the right edge. An update on offer (or a failure, or a wait) is a tinted band with its one dark button and, for a
  critical release, a pill; the label is not drawn because the title says it, and a quiet "Installed software" line
  under it states the running version. The releases are columns (version, state chips, release day, notes) under their
  own heads, the day only, in 10px/6rem/8rem/3.5rem tracks below 1200px and roomier from 1200px.
- **Users table.** Quiet rows: a hairline under each row (none under the last), a faint tint under the pointer and no
  zebra; the Active word is not drawn (the switch says it), "Invited, not signed in yet" is drawn as "Invited" (the
  sentence stays the title and the accessible name), a person who never signed in is a dash, and the header "Last
  sign-in" stays on one line. The role is text: its select shows an edge and its chevron under the pointer or the
  keyboard. Reset sign-in is not red; only Delete is.
- **Question dialog.** The install confirmation the script builds is a compact dialog like the others (400px, 16px title,
  30px buttons at the right, Cancel then the action); the script attaches it inside the page shell so the Console
  styles reach it.
- **Pending and retired frames.** A frame that is not paired is named by its MAC address (list row, page title and dialogs). An "Identity" key-value section (the identifiers first, in the order of a live frame's: Pairing ID, MAC address and Label ID, copyable, the label saying "Not printed yet" until one exists; for a retired frame the former Frame ID, MAC address and Label ID, then Former owner and Retired on)
  sits above the one action, drawn as an explanation and a 30px button at the right on the same left edge; the action
  row's own title is not drawn because the heading and the button already say it.
- **Release policy page.** A top-level page with no back link at any width, the hardware-type strip is compact (no
  status dot on a type), a
  rollout is the lead block (a 1px edge, the light row tint, the title at body size; its state is the bar and its
  counts) with Pause and Stop at its right while it is in progress, rows carry hairlines, the remaining actions sit at
  the right and every section is a section gap from the last (the page's flex gap is zero). The promote card (headed Version to roll out) is the frame page's key and value rows at every width: Version (the version in 14px semibold mono with a small Newest mark and, with more than one release, a chevron: the system's own list of releases lies over the whole row), Released, Frames running it, Owner note, the critical switch (its sentence in the value column) and, only when frames lag behind the newest release, Effect, every second row tinted, and one primary button under them. From 960px the key column is muted and the value column full ink; on a phone the rows are the frame settings' rows (the name in ink semibold at the left, the value muted at the right in 14px, the owner note under its title), and the effect sentence is counted (Install on their own, asked first) so it needs no plural agreement. With
  nothing promoted the page opens with one framed notice (a 1px strong hairline, 6px radius, on the tint, "No promoted
  release" in bold then its sentence), a section gap above the promote section; the newest release is one line (its mark, its
  version, its facts), a sentence says how many frames are behind it, and the critical row has no tile and uses the
  Console's 32 by 18px switch, never the 52 by 32px form switch. The promotion history (Console only, last five promotions from the
  audit log: version, critical mark, who, replaced, stopped or current, when) closes the page. The action that clears
  the promotion is "Stop promotion": it undoes no install.
- **Suggestion check.** The button that accepts an unidentified prefix's suggested name is a 30px square with the strong
  edge and a 16px check (a 44px target under a coarse pointer), not the 44px filled round button of the personal pages.
- **Frame page title.** The title block is followed by its first section with the section gap, the same room that separates two sections. Its state line keeps a coloured dot beside the status word (green for an online frame); the Fleet list and the State rows still show a dot for a problem only. On a frame page a setting is named in full ink and explained in muted ink, while the State rows keep the key muted and the value in full ink.
- **Unsaved-changes bar.** Docked, filling the content column beside the sidebar (and beside the Fleet list from
  1200px).
- **Plain steps.** Prepare a frame and Factory reset lose their card: a hairline above each step, the sub-heading voice
  for step titles, 30px controls and a 30px address box. Markup and script are untouched.
- **Progress of a write.** A flat 6px bar (radius 3px, accent over the 12% text tint) under a 30px stage line, and the
  stage list as key-value rows of 36px with the zebra tint on every second row, the size in the caption size and the
  state as a dot and a word (`dot--ok` done, `dot--run` in progress, `dot--off` waiting).
- **Release surfaces.** A card is a section under one hairline; the rollout card keeps its 2px outline in the colour
  of its state; a version is one 36px row with its chips and a quiet text action; the policy groups share the
  key-value row rules; the Releases type chooser and the policy type strip are 30px tracks, and the promote version
  keeps its large mono size. The rollout segments, chips, dots and buttons keep their base colours, and Pause, Cancel
  promotion and the Critical chip keep their words.
  The invite dialog's Administrator choice is an 18px box, the role in full ink and a muted caption line under it (what the role grants). The invite field's name and id are neutral (`invitee`, `invite-person`): Safari ignores `autocomplete="off"` on a field it recognises as an e-mail address and offers saved addresses.

## Touch

Every pointer sees the same drawing. Under `(any-pointer: coarse)` or `(pointer: coarse)` from 960px the only changes
are an invisible 44px hit area (`--console-hit`) around each control and 16px text in fields, so iPad Safari does not
zoom on focus. Nothing drawn grows and nothing is spaced further apart.

### Recipes

- **Pseudo-element.** A button, link, summary or choice gets a 44px `::after` centred on it (`::before` where `::after`
  already carries a hover label, as on a picture button): it reaches 44px in height, and in width when the control is
  narrower than 44px.
- **Field.** An input or select cannot draw a pseudo-element, so it carries the hit area as a transparent border (7px) above and below with an equal negative margin, `background-clip: padding-box`, an elliptical radius, the edge and the
  focus ring redrawn as inset shadows on the 30px box, and 16px text.
- **Stacks.** Where controls sit closer than 44px, the container is `isolation: isolate`, every wrapper between it and
  the controls lets a tap through (`pointer-events: none`), the controls take it, and each extension sits at z-index
  -1, under its neighbours' drawn boxes. A tap inside a drawn control always reaches that control; an extension takes
  only free space.
- **Forced colours.** A transparent border would show as a heavy band, so a field returns to a plain bordered 30px box.

### Adding a control

Add its container, the wrappers and the control to the stack lists of the coarse block of
`companion/static/style-console.css` (or of `companion/static/style-console-lists.css` for a list or table), then
cover it in the sweep.

### How it is proved

`assert_touch_target` (with `stacked=True` for a flush stack), `drawn_rects` and `assert_same_drawing` are in
`companion/browser/test_browser_console_helpers.py`, together with `SWEPT_CONSOLE_ROUTES`, the routes the closing sweep
visits (`companion/browser/test_browser_console_sweep.py`): fine and coarse pointers draw the same boxes, every hit
area is at least 44px, and French fits.

### Known limits

- A segmented choice clips its label with a margin, and neighbouring hit areas overlap by design.
- A role select in a 34px table row cannot carry the extension under the next row's select, so the last row's select
  is the one checked.
- Flat rows can wrap, so a row can be taller than 36px.
- Every Console media query is screen-only, so a printed page is unchanged.

## Contrast and focus

The edge `--console-line-strong` reaches 3:1 against each Console surface in both themes, so an input, select or search
field keeps a visible boundary:

| Edge against | Light | Dark |
|--------------|-------|------|
| the page | 3.93 | 4.10 |
| the sidebar | 3.53 | 4.30 |
| the tint | 3.37 | 3.56 |

- Text, secondary ink and the accent reach 4.5:1 on the page, the sidebar and the tint in both themes, and error text
  on the page and the tint (`companion/test_console_stylesheet.py`, read from the served sheet).
- The row hairline `--console-line` is between 1.07 and 1.31:1 and is for separators only.
- Focus is the global 2px accent ring; the sidebar's current item keeps it; a field under a coarse pointer draws it
  inside its 30px box as an inset shadow; forced colours show the transparent outline.
- A state is read from its words and a dot, never from colour alone.

## Where it is checked

- **The manifest.** The `console` section of `companion/testdata/design_system_tokens.json` records every token above
  with its Light and Dark value. `companion/test_console_stylesheet.py` compares it with the served sheets,
  `companion/browser/test_browser_console_tokens.py` resolves it on a Console page and on the Console components page
  in Light, Dark and Auto-dark, and `companion/test_console_reference.py` compares it with the two token tables and the
  contrast table of this file, resolves every link, path, class and sample anchor, and refuses identifiers and
  addresses. The drift test of the personal design reads only its own named sections.
- **The scope.** `companion/test_console_scope.py` and `companion/test_console_only.py` hold the scope and the
  Console-only markup; the browser tests under `companion/browser/` (the sidebar, the pages, the tables, the releases
  and the sweep) hold the sizes, the flatness and the touch rule.
- **Instruments.** `test-support/console_screenshots.py` takes the full-page captures and
  `test-support/console_phone_snapshot.py` proves the layouts below 960px compute what they did.
- **A change.** A token changes in the sheet, the manifest, the two token tables here and the "as of" line of the skill
  together. A new component gets a sample on the Console components page in English and French and a row in the
  Components table.
- **Activity page** (960px and up): a search (GET `q`, over who, action, target, id, address, outcome; the newest 2000 events of the chip) sits right of the chips; rows are hairlines with a hover tint (no zebra), the target is grey beside the action, the outcome shows only for a failure, headings per local day ("Today · 11 Dec"), and the expanded detail is a flat line (Target, From, internal id; no repeated date or author).
