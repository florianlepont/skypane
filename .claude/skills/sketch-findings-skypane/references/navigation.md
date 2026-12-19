# Navigation

Code: `companion/ui/nav.py` (bars, More panel, sidebar, Console link), `ui/base.py` (routes,
labels), `ui/shell.py` (shell, sidebar footer, foreign-frame marker), `console/routes.py`
(Console entries), `static/motion.js` (sliding pill, active-tab tap), `static/modal.js` (More
panel behaviour), `companion/i18n_fr/nav.py` (French). Below 960px the bottom tab bar is the
navigation; from 960px the sidebar is (a glass panel in the personal space, a flat column in the
Console: see "Console sidebar"). Exactly one is in the accessibility tree (CSS hides
the other), both named "Primary navigation".

There is no hamburger, no gear toggle, no `.nav-status` strip and no space cell in the
bar. The earlier hamburger design lives only in `sources/002-mobile-hamburger-nav.html`
(superseded). `nav-dropdown.js` is a 15-line file that only adds the `js` class.

## One page order

The personal pages are one table (`_PERSONAL_PAGES` in `ui/nav.py`) read by both the sidebar
and the bar, so the two can never disagree: **Home, Flights, Airlines, Style, Location**, then
Account. A frame that shows photos (profile Photo, or Both with `display_mode` photo) keeps **Home** alone, then
Account: one filter in `nav._personal_routes`, so the sidebar (Home, the Console link for an administrator, Account)
and the bar (Home + Account for a user, Home + More for an administrator) agree in both languages. Its hidden pages
and their writes are closed on the server for every person (`companion/photo_gate.py`: Flights, Airlines, Manage
airlines, Location, Style and its views answer a 303 to that frame's Home; their POSTs write nothing), and its
getting-started wizard goes name → frame name → ready. A Plane or Both-on-plane frame keeps the full order. The
Console pages are likewise one list: **Fleet, Users, Editor, Activity, System**, then
Account. A test pins that the bar labels equal the sidebar labels in the same order, in both
languages, for an administrator and an owner.

## Phone: one floating tab bar for everyone

An opaque pill (`--glass-solid`, no blur), `position: fixed`, `left/right: max(8px, safe)`,
`bottom: 6px + safe-bottom`, 68px high (`--tab-bar-h`), `--radius-pill`, z-index 20. On a tablet
the bar and its More sheet are capped at `--tab-bar-max` (460px) and centred; the cap is
deliberate and unchanged. Its edge shadow sits on a `.tab-bar::before` layer behind the cells so
the More sheet inside never inherits it. `view-transition-name: skypane-tab-bar` carries the bar
across a page change as one image. The cells are `flex: 1 1 auto; min-width: 44px` (unequal
widths, fit measured at 360 and 320px), 56px high, icon over an 11px sentence-case label (no
uppercase). The active cell is an inner pill; one `.tab-bar__slider` moved by `motion.js`
(view-transition-name `skypane-tab-slider`) slides under the current or pressed cell. A tab press
navigates with no script too: the bar is plain links plus one native `<details>`.

Tapping the tab you are already on scrolls the page to the top (smooth, instant under reduced
motion) without loading the page again; on a sub-page of that tab the link still navigates.

| Space | Cells (left to right) |
|-------|-----------------------|
| Personal (administrator and user alike) | Home, Flights, Airlines, Style, Location, More |
| Console (administrator only) | Fleet (carries the severity dot), Users, Editor, System, More (Account, Audit, back to My frames) |

A plain user's bar has no More: the sheet would hold only Account, so the last cell is Account itself
(an administrator's bar ends with More). A page that belongs to no cell (Components, error pages) marks More as current, so the
pill is on every page. A bar with no cells (a frame's not-found page) renders More alone. Credits, signed in, has no bar at all.
`<body class="has-tab-bar">` reserves the page clearance; `#tab-bar-end` makes the first paint wait
for the whole bar.

## More panel (`<details class="tab-bar__more">`)

Native `<details>`, so it works with scripts blocked. Content, top to bottom:
1. Grab handle: a drawn 44x5 pill, decorative (`aria-hidden`). Keyboard close is Escape and the
   More cell; screen-reader close is the More summary.
2. Account row (`.mobile-nav__link.tab-bar__account`): avatar circle with the e-mail's initial,
   "Account" over the signed-in e-mail, chevron.
3. Console pages that live only in More (Audit, Feedback). The Feedback row carries the unread count before its
   chevron, and while a message is unread the More cell itself carries the accent Unread dot (decorative) and a
   visually-hidden ", N unread" / ", N non lus" at the end of its name. The bar keeps its five cells.
4. Administrators only: the space card (`link_card_html`): in the personal space "Console"
   (subtitle "Fleet, users, audit"); inside the Console the same slot is the "My frames" card
   leading back.
5. Sign out (soft-error button, POST form with CSRF). The sheet holds no Theme or Language
   control: they live on the Account page, one row away.

On the Account page the panel holds the links only (that page already carries Language, Theme and
Sign out).
While open: the page behind is dimmed and blurred by a fixed scrim
(`body:has(.tab-bar__more[open])::after`, on every page, including the Location map), the bar is
raised above the scrim, `modal.js` rewrites the `theme-color` tags to the dimmed ground, and the
Home loops stand still. Whether the dim also reads in Safari (versus the installed web app) is an
owner device check. Tests: `test_browser_more_sheet.py`, `test_browser_more_scrim_cover.py`,
`test_browser_tab_bar_tablet_cap.py`.

## Desktop sidebar (from 960px), outside the Console

A floating glass panel (16px margin, `view-transition-name: skypane-sidebar`), full names, 44px
links, current item a solid graphite (ivory in Dark) pill.
- Personal: Home, Flights, Airlines, Style, Location, then an Account group.
- Console: eyebrow "Admin" over Fleet, Users, Feedback; then Editor, Activity, Release policy, System; then Account.
  Feedback (`icon-message`, "Feedback" / "Retours") comes right after Users and ends in a plain unread numeral
  (`aria-hidden`, with a visually-hidden ", N unread"); nothing shows at zero
  ([Sidebar unread count](console.md#sidebar-unread-count)).
- Administrators also get one **Console** link (`console_link_html`) above the sidebar navigation as
  its own landmark (`nav.console-link`, named "Console navigation"): a plain 44px sidebar row with a shield glyph that
  goes to the Console home (`/fleet`), never marked current, set off from the list by a hairline. The way back is the
  Console sidebar's "My frames" entry (see below). The old two-segment My frames | Console switch is gone.
- Footer: Sign out only. Language and Theme live on the Account page; the desktop sidebar has
  no theme or language control.
Health, Device and Releases have no navigation entry: their pages mark Fleet as current
(`_FLEET_FOLDED_SLUGS`), and their old addresses redirect (see `page-patterns.md`). The Console
components page (`/components/console`, reached from the System view) is a Console page with its own
slug, folded into System (`_SYSTEM_FOLDED_SLUGS`): the System entry is the one marked current there,
never Fleet.
`nav.frame_tools` ("Frame tools") is a dead string.

## Console sidebar (from 960px)

Every Console page (the shell carries `dashboard-shell--console`) draws a flat column instead of the glass panel. The
markup is the personal sidebar's (`sidebar-nav`, `nav-group`, `sidebar-link`, the footer) except for the points below.
How it is drawn (width, colours, items, the group label, touch, the docked bar and the toast offsets) is in
[Sidebar item](console.md#sidebar-item) and [Touch](console.md#touch).
- **No Console link.** The bottom group holds, in order, a "My frames" link ("Mes cadres" in French; a decorative
  chevron and the text as the accessible name; it goes to the personal Home and is never current), then Account. Sign
  out is the last item, in the footer. The link is always shown on a Console page. The personal sidebar keeps its Console link and the phone
  More sheet its row ([My frames link](console.md#my-frames-link)).
- One landmark named "Primary navigation" is exposed (the Console sidebar renders no second `nav`). Every label fits
  at 960 and 1280px in both languages.
- Tests: `test_browser_console_sidebar.py`, `test_console_sidebar_link.py`.

## Foreign-frame marker and "Back to Fleet"

When an administrator opens a personal page of a frame they neither own nor co-manage, a strong
marker sits at the top of the page (`ui.components.frame_notice_markup`, shown by
`ui.shell.frame_notice_html`): see `components.md`. Its "‹ Fleet" link returns to **the frame being
viewed** in Fleet (`/fleet?frame=<id>`), not to the first frame; a `frame` named in the request is
ignored and with no frame in scope it is plain `/fleet`.

## Page names (EN / FR)

One name per page, the same in the title, the document title, the sidebar and the tab bar (no
shorter bar word except the two Console ones noted).

| Page | Name | Tab bar |
|------|------|---------|
| Home | Home / Accueil | same |
| Flights | Flights / Vols | same |
| Airlines | Airlines / Airlines | same |
| Style | Style / Style | same |
| Location | Location / Lieu | same |
| More | More / Plus | |
| Account | Account / Compte | (More) |
| Console: Fleet | Fleet / Flotte | same |
| Console: Users | Users / Utilisateurs | Users / Équipe |
| Console: Airline editor | Airline editor / Éditeur de compagnies | Editor / Éditeur |
| Console: Audit | Activity / Activité | (More) |
| Console: System | System / Système | same |
| Space switch and the More sheet's way back | My frames / Mes cadres | |
| Console sidebar's way back (bottom group) | My frames / Mes cadres | |

Concept words: frame / cadre, look / allure ("special look" is "allure spéciale"), airline /
compagnie (the French page and tab stay "Airlines" so the label fits the six-tab bar). Style is never called "Personalisation".
A new page picks its name and, only if it must fit the bar, a short word. French strings:
`i18n_fr/nav.py`, `i18n_fr/admin_shell.py`, `i18n_fr/account.py`.

## Rules

- A change to a bar cell, a label or the More panel updates this file and `page-patterns.md` in
  the same PR.
- Every nav entry carries `aria-current="page"` when current; the More `<summary>` is current on
  pages no cell owns.
- Router stability: `console.routes.CONSOLE_NAV_ENTRIES` still lists Health, Device and Releases
  for routing; the renderer filters them out of the bars.
- Opening a page from the Console More sheet leaves the bar where a direct load puts it and the
  scroll at the top (tested at 390px, both languages).
- A change to the Console sidebar updates the "Console sidebar" section in the same PR.
- Tests: `test_nav_personal_console.py`, `test_nav_spaces.py`, `test_browser_nav_spaces.py`,
  `test_browser_tab_bar_roles.py`, `test_browser_nav_alignment.py`,
  `test_browser_navigation_assist.py`.
- The personal bar depends on the frame's profile (see "One page order"): a photo frame lists Home alone until
  its Photos pages exist. Tests: `test_photo_frame_nav.py`, `test_browser_photo_frame_nav.py`,
  `test_photo_frame_access.py`.
