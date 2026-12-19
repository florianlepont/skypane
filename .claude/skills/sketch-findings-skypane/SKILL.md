---
name: sketch-findings-skypane
description: The companion web app's current design system — colour and contrast, typography, spacing, cards, control density, navigation, page patterns and the administrator Console — maintained continuously across phases and auto-loaded during UI implementation on skypane.
---

# SkyPane companion design system

**As of:** 2026-12-19 (the frame profile: Prepare step 1's required Profile select; a frame page's Profile row of three icon tiles with a compact confirmation per target, also the only row of a pending frame's Settings section, `references/console.md` and `references/page-patterns.md`; a Photo frame's navigation of Home alone with its plane pages answering 303 to Home, `references/navigation.md`; and its Home drawn as the empty flight card, variant B2, `.photo-empty`; before that, 2026-12-18: the getting-started wizard's "Your code" page after the email step, see `references/page-patterns.md`; before that, 2026-12-17: the Console Feedback / Retours pages laid out like the Fleet page: a list column with the ⋮ on its head's title line, a "Select a message" or "No feedback yet" placeholder pane, sticky day headings and the open message on a Fleet frame page's margins; before that, beta telemetry and tester feedback: a Feedback pill, a day-7 invitation toast with a sky chip, a feedback sheet with a hero and a counter and a thank-you result dialog on Home, `icon-message` and `icon-download` in the sprite, the Console Feedback / Retours list, message page and master-detail from 1200px with an unread numeral on its sidebar entry and a More-cell dot on a phone, the Fleet list's "Needs attention" group, the Diagnostic section's period select and count rows with warn, error and muted modifiers, ⋮ download menus on the Fleet and Feedback list heads, and a "What is sent with your message" group on `/frame-data`, with five new samples on the Console components page; before that, 2026-12-16: Home's three info panels: screen off, quiet hours on and battery, `.modal--info` with animated illustrations, the battery pill opens its panel; third round of the owner's Console review: the release policy is a top-level page with no back link and no dot on its type strip, its Version row opens the system's list of releases and Effect shows only when frames lag; Users rows have no Active switch, Archive the account is a menu item and every menu item has an icon, a card says the status with a dot; the Editor on a phone has one native "Show" row and Expand all goes with an empty table; the foreign-frame marker is one soft amber line in Light and Dark; the older Console look is gone from the shared sheets and the markup, with a guard against its return, see `references/console.md`; the invite dialog's Administrator choice is a small box with its grant in a muted line, and the invite field carries a neutral name so Safari offers no saved addresses; the Console's floating navigation pill on a phone is on the Console page colour with the Console hairline, and every Console page at 390px keeps 44px hit areas, 4.5:1 text and a visible focus ring; on a phone the Console's System view is the desktop's list of expandable rows, drawn as two-line rows, and the Battery page is the desktop's flat page with the download in the header, as are the release policy, Prepare a frame and Factory reset (steps as flat sections, no card), all described in `references/console.md` under Phone; the release policy's promote card is the frame page's key and value rows; the phone More sheet no longer holds Theme and Language (the Account page has them); Change Wi-Fi is a row of a frame page's Settings section, not of Tools; a frame's Tools section has one "Calibrate the screen" row, "Recalibrate…" once calibrated, and one dialog in place of the Screen window and Calibration screen rows: it always shows the Prepare a frame calibration view (frame schematic, four prefilled fields, photo block, one shared builder and one set of `.calibration-view` styles), with the rulers an optional part of its status line (Show the rulers or Finish) and Save as the primary button; a frame page names a setting in full ink and explains it in muted ink; the Versions page has one gap between sections, a flat update band and a flat release list; a frame's Frame section is now Tools and gains an Unpair row; the printable frame label carries the frame's MAC address and a dashed cut frame at its edge; the Console below 960px has its own sheet, `style-console-phone.css`, with the flat page, the Fleet list, Users, Activity, the Editor and a frame's page (stacked sections, no anchor strip, 44px rows and controls, settings stacked) so far, described in `references/console.md` under Phone; the Console components page now has samples for the filter chips with their More filters menu and for the text link actions (Expand all, Show the N others), both built from the real helpers; the Prepare a frame steps are named Setup, Connection and Installation, each collapsed line leads with the step name, step 3 stays collapsed once done, and the Frame ready panel is two rows, Battery and First contact with a status dot, then Print the label, Prepare the next frame and Open in Fleet (the frame's own Fleet page); a pending frame's Fleet page reads Identity (with a Print button on the label row), State (Hardware, Software, Battery, First contact) and Pair frame; a "Wi-Fi" group on Frame settings after the Frame group: one icon row "Change Wi-Fi" with a chevron, which becomes "Change requested" with its sentence and a "Pending" pill plus a centred "Cancel the request" row (`pages/wifi_change_card.py`); the Console's Frame section leads with a "Change Wi-Fi" row (a secondary button, or "Cancel the request" with who asked and when); the frame's wake interval setting is named "How often the frame connects to the server"; the Image refresh stepper offers 2 min and 5 min debug choices to administrators only, with a warning-coloured field and a "Debug mode" row that returns to 15 min after 24 h; the Console after the owner's second review, from 960px only: no hairline between sections (56px above a heading after the first, 18px below, the table header keeps its rule), every second row of a list, table or section on `--console-zebra`, a frame's last-contact row on one line, State rows with the status in words first and the value before Details, one-line settings in three columns (key, short description, control) with the wake interval's preset strip hidden, a Battery page of one summary line over a 180px chart with the history download as a header button, a Versions page whose State row says what the frame runs and with no "This frame" or "For all frames" section, and compact rename, invite and reassign dialogs with a helper line; a frame's Fleet page ends with a "Frame" section of four rows, Reset settings, Delete history, Label and Factory reset (USB), each a secondary button opening a compact confirmation (Label posts to the label page); the Retire row and the "Reset a frame" link above the Fleet list are gone and the reset page is titled "Factory reset"; an administrator enters the Console through one plain "Console" link above the personal sidebar's navigation, the two-segment My frames | Console switch is gone; the Image refresh tile is a "-" / "+" stepper with a read-only spinbutton field over the list that still posts (15 min to 12 h, plus the administrator-only 2 min and 5 min debug choices), drawn like the Wake interval stepper in the Console and on a phone; removing a co-manager asks first in a compact confirmation (a 16px question with the address, one bordered box with a warning line, Cancel and a danger Remove, right-aligned, 76px at least); a frame's wake interval and image refresh are two tiles, each with its own heading, caption and sentence, on every page; the Console scale grew by about 1.06 after the owner's first review: page title 19px, text 14px, captions 13px, controls 30px, rows 36px, sidebar 196px, Fleet list column 360px, with three new type tokens in the manifest; rows carry no rule and each section has one hairline above its strong 13px heading; every Console switch is 32 by 18px and the add chip a 30px square; an Online frame's row does not spell out "Online"; the System list's rules moved to the lists sheet, which the Fleet page now links; the Console design system has its own reference, `references/console.md`, and its token and contrast tables are checked against the `console` section of the drift manifest and its components against the Console components page (`/components/console`); the Home Quiet-hours dialog leads with a banded "Use quiet hours" switch row; off dims and locks the presets and hours below it while the stored times stay; the Prepare a frame and Reset a frame pages show one step at a time with numbered badges and collapsed finished steps, and an administrator's Fleet header leads with a primary Prepare a frame button instead of Add a frame; the Frame settings update card carries a secondary Cancel form once an update is accepted, and its important-update sentence says it installs at the next wake outside quiet hours with enough battery; a frame's access is an inline "Access" group on Frame settings, with no Manage access dialog: the owner row, each co-manager with Remove, and the add control as the last row, and "Remove this frame" is a danger row; the Frame settings update card is a plain card with a tinted icon badge, the version pill and the release notes behind a closed "What's new" bar (no headline, no note text in view), and its helper sentences are caption-size hints (`.text-hint`, `.group-block--hints`); "What your frame reports" is linked from Frame settings only; Account's frame rows carry one settings gear to a per-frame Frame settings page that groups Name, Access (inline), Updates, What your frame reports and Leave or Remove this frame), checked against the code of origin/main `c44daf8d` plus the "What your frame reports" page (`/frame-data`, a static signed-in disclosure page linked from Account's About group, with a decorative icon on every group label and row), plus the download link under a frame's Battery card, plus the spacing and radius tokens (`--space-6/10/12/14`, `--radius-8/10/12`) and the two-step Add a frame page, plus the printable frame label page (`/fleet/prepare/label/<id>`, a fixed 62 mm by 29 mm print box in `style-c-console.css`), plus the Prepare a frame page (`/fleet/prepare`, three numbered steps on one card showing ONE step at a time: the current step is open with an accent-filled round badge and `aria-current="step"`, finished steps collapse to one line with a green check badge, later steps are not shown; step 1 ends with a primary Continue, step 2 with Connect the frame, step 3 lists Chip / Type / Address; failures are titled "Not prepared" with Try again (the only way back; there is no Start over) and a "Details for support" disclosure, the finished panel is "Frame ready" with Print the label and Prepare the next frame; the entry is the primary "Prepare a frame" button in an administrator's Fleet list header, which no longer carries "Add a frame"; the script-driven alert and finished panel are in `style-admin.css`; the page has no list of recently prepared frames and no sentence under the type picker), plus the Reset a frame page (`/fleet/reset`, the same card, steps and script as Prepare a frame with a warning box, a typed-address field and a danger button in step 3, a quiet link under the Fleet list's Prepare button, and a "Reset this frame..." link in the Prepare alert), plus the removal of the optional battery pack note: the Prepare a frame page has no typed field, the finished panel states the recorded pack capacity only, and the commit refuses a `note` field, plus the removal of the "Recently prepared frames" list from the Prepare a frame page (the label page and the finished panel's label link stay) and of the pack sentence under the type picker on the Prepare and Reset pages, plus the removal of the Start over button from both pages (a failed or refused frame offers Try again only). Product names are one simple name per page: Fleet/Flotte, Admin, Activity/Activité, Software/Logiciel, Last contact/Dernier contact. The Users and Editor wide tables sit inside their rounded card with a tinted header and no last rule. Confirmation dialogs ask one question in one sentence with the detail behind a 44px disclosure. Flights and Airlines write their count line with one helper (`ui.filter.count_line_html`). A copy confirms with an ink check that springs in (see `references/motion.md`), instant under reduced motion. Add a frame (`/pair-frame`) is two numbered steps on one card (Step 1 name it, optional; Step 2 enter its pairing code). Account ends with a quiet build line ("SkyPane build <id>", tap to copy for support). The Copied label uses a darker green text token in Light (5.02:1). The hover wash (`--color-control-wash`) is theme-aware and visible in Dark (8% of the text colour). The Editor's Missing illustrations list says its "no sighting yet" sentence once, as a caption above the list. The Components page now also shows `.page-section`, `.fleet-tile`, `.dot--off` and `.dot--hollow` and wraps its samples. A frame's Fleet page carries a Diagnostics block (administrators only) as its last section, after Access: one group of plain rows (`pages/diag_card.py`), no control, and one `style-admin.css` rule that lets a row's value wrap (up to 55% of the row) instead of ending in an ellipsis. Home can carry one plain-language note of a frame's recent trouble (a docked information toast with a fixed sentence and tip, `pages/home_diag_note.py`), only when no notification is shown.
The fleet Versions page (`/console/versions`, administrators) shows one hardware type at a time under a segmented strip of links (`?type=`, hidden with a single type, no status dot) and carries the release policy card: a rollout card with a segmented progress bar that animates only while a rollout is in progress and never under reduced motion, Promoted, Paused and Critical chips, one-click Pause and Stop promotion, one confirmation card for Promote, Resume and Mark as critical, and one read-only owner note (`pages/release_policy_card.py`); with nothing promoted the promote card is key and value rows whose Version row opens the native list of releases, with the critical release as a settings row.
`.planning/workstreams/v1-2/ROADMAP.md` is the live record of plan status.

**Keeping it current.** This skill is not updated automatically. Any PR that changes companion CSS
tokens, navigation, a component or a page layout (`companion/static/style*.css`, `companion/ui_*.py`,
`companion/pages/`) updates the matching file in `references/` and the "as of" line in the same PR; a change to a Console token or
component also updates `references/console.md`.
Between that rule and review, the skill can be behind: when code and skill disagree, the code wins
and the skill gets fixed.

The numbers of this skill (colour tokens in Light and Dark, radii, spacing, type sizes, motion
tokens, the 44px target, the 4.5:1 pairs) are checked against the served site by
`companion/browser/test_browser_design_system_drift.py`, using `companion/testdata/design_system_tokens.json`
as the one comparison point. A PR that changes a token updates that manifest, this skill and its
"as of" line together; the manifest is a hand-copied transcript, so skill = manifest holds by review only.
The Console numbers are in the manifest's `console` section, checked by the Console tests, and the tables of
`references/console.md` are checked equal to it by `companion/test_console_reference.py`.

## Stack and boundaries

The companion is a stdlib-only Python HTTP service under `companion/` (`ThreadingHTTPServer`),
sign-in for administrators and users, English and French. Its look is hand-written CSS with no build
step: `companion/static/style.css` (tokens, shared components) plus per-area sheets
(`style-home|flights|place|airlines|display|admin|c-console|c-lists|console.css`, and `style-console-lists.css`
for the Editor, Users and Activity) linked per page by
`page_styles.py`; the served CSS and JS are comment-stripped. Vanilla ES5 scripts in `companion/static/`,
all optional: every page works with scripts blocked. Vendored Leaflet 1.9.4 and OpenStreetMap tiles
serve the Location page only. The e-ink frame's own palette and fonts never cross into the companion.
Rendering helpers: `ui/base.py`, `ui/shell.py`, `ui/nav.py`, `ui/components.py`, `ui/groups.py`,
`ui/segmented.py`, `ui/modal.py`, `ui/save_bar.py`, `ui/filter.py`, `ui/entity_list.py`.
Size limits that shape the code: `companion/app.py` at most 1500 lines, a script file at most 1500
lines, a function at most 80 lines.

## Core rules at a glance

- **Direction:** a pale sky (Light) or ink (Dark) background painted on `<html>`, frosted glass
  groups and bars, system sans only, a neutral accent. No serif, no warm beige, no terracotta.
- **Colour:** Light canvas `#F1F3F6`, secondary `#E9EEF5`, border `#DAE1EB`, text `#17191F`, accent
  graphite `#1F2430` (hover `#343B4D`, on-accent white). Dark canvas `#161A24`, secondary `#1C222D`,
  border `#2A3040`, text `#F1F3F6`, accent ivory `#F2EFE9` (hover `#E2DED5`, on-accent `#14171F`).
  Status ok/warn/error `#16A34A/#D97706/#BE123C` (Dark `#4ADE80/#FBBF24/#FB7185`).
- **Secondary ink:** the text colour at 70% (`color-mix(in srgb, var(--color-text) 70%, transparent)`),
  used for every muted line, the first-visit hint, the 404 caption and the idle segment label. On a
  tinted panel (the opened Audit event) a label uses 80% so it still reaches 4.5:1.
- **Sky + glass:** sky `#E7EEF7 > #F1F3F6 > #EDF1F6` (Dark `#12151D > #161A24 > #1A1F2B`);
  `--glass-bg` white .72 / .09, blur 22px (tab bar and More sheet are opaque; only the More scrim blurs, 8px); the glass blur sits in one `@supports` block, and the
  exceptions outside it are the More scrim and two Location scrims (8px) and the Location sidebar (26px).
- **Radii:** control 14, card 22, sheet 28 (top corners), pill 32; portrait frame picture 5.
  **Console, from 960px:** at most 6px (chip 4), no shadow, no blur, one flat page colour.
- **Type:** page title clamp 30-34px phone / 40-44px desktop, 700, tracking -0.03em; section/sub-page
  22px 600; card title 17px 600; body 16; secondary 15; caption and section label 13 (the caption size
  also sets the first-visit hint, tile meta lines and hints under controls); tab label 11, chart axis 12
  (Home statistics hours and bars 11). Headings carry -0.01em and display numerals -0.02em to -0.04em.
  No uppercase label voice (three exceptions in `tokens-and-theming.md`). Mono only for identifiers.
  **Console, from 960px:** page title 19px, headings and body 14px, captions 13px, sub-headings 13px
  bold uppercase with 0.05em tracking in the main text colour.
- **Spacing:** 4, 8, 16, 24, 32, 48, 64px (`--space-xs..3xl`); sibling-card gap 24px.
- **Console, from 960px:** the administrator pages are flat and dense (a 196px sidebar, 30px controls, rows with no rule of their own and one hairline above each section,
  no shadow or blur). Every Console rule, token, component and the touch rule is written once in
  [references/console.md](references/console.md); the tokens are in the `console` section of the drift manifest.
- **Motion:** two durations plus a documented set of tokens (`--motion-fast` 180ms, `--motion-slow`
  2s, `--motion-enter` 400ms, stagger 60ms, spring, view-transition 260ms ...); no bare duration
  literal; budget enforced by `companion/test_companion_app_04.py`; reduced motion switches it off.
  Ambient loops (the Home dot halo) stop under an open dialog or sheet.
- **Targets:** every control is 44px (an icon-only control draws a 44px hit area). Minimum width
  360px, no horizontal scroll (320px is the floor the More sheet and tab bar are still measured at).
  **Console, from 960px:** controls are drawn 30px for every pointer; a coarse pointer adds an
  invisible 44px hit area and 16px field text ([Touch](references/console.md#touch)).
- **Names:** an icon-only control has an accessible name (`aria-label` and a tooltip), always.
- **Bilingual:** every user-facing string is an `i18n.msg` with a French entry in `companion/i18n_fr/`;
  French must fit.
- **Dark / light:** Auto follows the OS; Light and Dark are explicit (`html[data-ui-theme]`);
  `theme-color` metas follow it. Every token lives in four blocks: edit all. The Location map is a
  dark map in Dark and in Auto-dark.
- **Navigation:** below 960px one floating bottom tab bar (Personal: Home, Flights,
  Airlines, Style, Location, More, but a plain user's last cell is Account; Console: Fleet, Users, Editor, System, More with Audit inside);
  from 960px a glass sidebar (**Console, from 960px:** a flat 196px column with 34px items, a tint for
  the current item, no Console link, "My frames", Account and Sign out at the bottom). The same page
  order everywhere.
- **Sheets and dialogs:** a bottom sheet with a field lifts above the on-screen keyboard
  (`--keyboard-inset`, set by `modal.js`); a short dialog uses the compact modifier; a question
  dialog has two equal answers and a cross.
- **Components:** use a catalogue helper (`.btn`, `ui_groups`, `ui_segmented`, `pill_html`,
  `toast_html`, one Save bar); the admin `/components` page is the living catalogue.
  **Console, from 960px:** the Console variants live on the separate `/components/console` page.

## References

| File | Read when |
|------|-----------|
| `references/tokens-and-theming.md` | colours, secondary ink, sky and glass, radii, type, spacing, safe areas, dark/light, the dark map, iOS Home Screen app |
| `references/components.md` | buttons, groups and rows, pills, segmented, switch, toast, foreign-frame marker, dialogs (compact, result, question), Save bar and leave dialog, app bar, frame menu, tiles |
| `references/navigation.md` | tab bar, More panel, sidebar, spaces, the single page order and names EN/FR |
| `references/page-patterns.md` | Home, Flights, Location, Style, Airlines by role, Fleet (list, frame page, Battery, Versions, System), Editor, Users, Audit, Account, Prepare a frame, Reset a frame, frame label, sign-in, 404, retired frames, Components, splash |
| `references/console.md` | the administrator Console from 960px: scope, the rules that never bend, which component for which job, `--console-*` tokens, type scale, components, touch, contrast and focus |
| `references/motion.md` | motion tokens and budget test, page opening, view transitions, tab strip, splash, reduced motion |
| `references/accessibility.md` | 44px, focus, headings, icon-only names, contrast modules, HTTP 405 and CSRF, 360px |
| `references/i18n-bilingual.md` | EN/FR rules, the shared page words, tests |
| `sources/README.md` | the old sketches are history, not the design |

## The shape of the app today

- **Home** is a column of blocks: title block, flight card, pills, statistics card, recent-flights strip.
- **Fleet** opens on the list of frames; a frame page is an overview of three tiles, then Settings and Access, and last Diagnostics
  (a group of rows); Battery and Versions are their own pages; System is a full page of compact tiles.
- **Airlines** is a read-only collection of what a frame has seen for a user; for an administrator
  the Editor is fleet-wide, with names and artwork shared by every frame.
- **Users** is one card of rows on a phone and a table on a wide screen; invitations go through
  the identity provider and show their link once.
- **Account** lists frames, each with one settings gear to that frame's Frame settings page (name, who has access and adding or removing them in place, updates, what it reports, leaving or removing the frame), and an About group (Credits only); the sign-in card and the 404
  page share the same quiet voice.
- A retired or waiting frame is reachable from the Fleet list only, and says what to do next.

## Known gaps and design debt

- **Pending validation:** owner iPhone checks (More-panel dim in Safari versus the installed web
  app, the Location map in iPhone standalone, the yellow tile on a real panel).
- **Planned change:** a Photo frame's Photos pages are still to come; until then its navigation is Home alone
  (`navigation.md`) and its Home the empty card (`page-patterns.md`), both to update when they land.
- **CSS debt:** legacy bare `button { height: 30px }` and accent submit base; raw buttons outside `.btn` on a few pages
  (`airlines_page.py`, `co_managers_card.py`, `pair_frame_page.py`, `update_page.py`); names `.runway-card`
  (Style look picker) and `.mobile-nav__link` (More Account row) reused; tokens repeated in four blocks of
  `style.css`; `style-place.css` copies the light palette for ink over the light map; mixed breakpoints
  (`959px` vs `959.98px`, `699px` vs `699.98px`); `layout.data_table(prose=, desc_columns=)` and its CSS are unused.
- **Colour debt:** the toast `pending` tone is the one orange left; the accent-vs-status separation floors were made for terracotta.
- **Strings and code:** dead id `nav.frame_tools`; `CONSOLE_NAV_ENTRIES` still lists Health, Device, Releases
  (filtered at render, their old addresses redirect); `ui/nav.py` comments still mention the hamburger.
- **To delete in a later release:** the frozen per-frame airline name files and per-frame artwork
  directories kept for rollback after names and artwork became fleet-wide.
- **Open decisions:** the desktop sidebar has no theme or language control (they live on Account); "at most six blurred
  elements" is no longer test-enforced; no web-app manifest (iOS Home Screen mode is detected by `navigator.standalone`).
