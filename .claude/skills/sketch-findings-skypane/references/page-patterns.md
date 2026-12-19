# Page patterns

What each page is made of today. Components are in `components.md`, navigation in
`navigation.md`. Page code is under `companion/pages/`, area CSS in `companion/static/style-*.css`.
Every page: one `h1`, sections as `section-label` + group (or a `.page-section` card for free
content), complete and correct with scripts blocked, 360px without horizontal scroll, EN and FR.
Every device-scoped personal page (not the Fleet console) carries the frame button
(`frame_menu.py`): a 44px glass pill with the frame name and its status dot, top right of the
app bar on a phone and of the content area on desktop. It opens a native `<details>` popover with
one row per frame (name, last seen, owner line when it is not the viewer's, a check on the frame in
view) and an "Add a frame" row.

## Home (`pages/home_page.py`, `home_state.py`, `home_flight_card.py`, `home_pills.py`, `style-home.css`)

One column of blocks, built for three states: online, sleeping (quiet hours or screen off) and
offline (no contact).
- **Title block** (`home_state.py`): the `h1` is the frame name (32px phone, 44px from 700px) with
  no rename control (renaming lives in the frame's Frame settings page and the Fleet header; `pages/home_title.py`); under it the status dot and its word, then the next update
  sentence ("Next update in 12 min", or "Last contact 3h ago" for a frame that lost contact) ending
  with the cadence "i" button inside the sentence (held with the last word, so it never wraps under the text). The dot halo pulses and stops under reduced
  motion, at rest after a minute idle and while a dialog is open.
- **Flight card** (`home_flight_card.py`): the newest archived picture beside a direction badge,
  callsign, airline, route and type ("ORY → TLS · A320") and a live "Detected 4m ago". A thin ring
  outside the picture fills with the elapsed share of the frame cycle and flashes green once at
  100% (drawn by the server, repainted by `relative-time.js`; shown only for an online frame). A
  landscape frame stacks the picture over the text on a phone. A frame with no picture keeps the
  empty-picture box.
- **Pills** (`home_pills.py`): Screen (a whole-pill switch), Quiet hours (a link pill, 44px tall at
  every width, opening the quiet-hours dialog), the place (leading to Location) and the battery
  (a link pill with the hedged charging pill and a word for a low level, opening the battery panel).
- **Info panels** (`home_info_panels.py`, `.modal--info`): a bottom sheet on a phone, a centred
  dialog from 700px. Each leads with an illustration on a 200px rounded tint (inline SVG; it moves
  only under `prefers-reduced-motion: no-preference`), then the title, one or two sentences and one
  primary button. Screen off (opened by `quick-switch.js` after a confirmed switch-off, or by the
  `display_off` flash without script): the picture fading out and the dark cadence block (clock
  hand, "every", "15 min" large, `.info-rhythm` on the accent colour). Quiet hours on (opened by the
  `quiet_on` / `quiet_window_saved` flash): a night sky with the sleeping frame and the back of the
  casing, a ring moving over its keys. Battery: the gauge filling to the level, the "Estimated
  battery life" row, and the cadence block plus one sentence when low or very low. A panel opened
  by a flash replaces that flash's toast.
- **Statistics card**: a Day / Week pair of native radios with both panels in the markup. Day: the
  total split into departures and arrivals, a timeline of the hours (departures above the axis,
  arrivals below) and the busy hours; Week: seven bars scaled to the tallest with today marked;
  facts such as "1 new airline" (singular and none handled). No flight at all is the card at zero.
- **Recent flights strip**: a scroll-snap row of 3:4 tiles (picture, caption such as "Arrival · 12
  min"), 5:3 for a landscape frame; a heading row with a 44px link to Flights; empty state when
  none. A new flight slides in; the strip is a region the 45-second refresh swaps.
- A notice or attention row sits above the blocks (amber/red frame: figures, a tip, a mailto to the
  first active administrator; `home_notice.py`). The Detection and Frame groups, the battery dial
  and the old hero are gone.
- A plain-language note (`home_diag_note.py`, `diag_plain.py`) takes the same place when the frame had
  trouble in the last three days and shows no notification: a docked information toast (the
  `.home-notice` look, an info icon, no link, no button, no alarm tone) with one fixed sentence and
  one fixed tip, in four states (restarted, power, Wi-Fi, screen). It names no code, figure or step
  and no administrator, and never appears beside the amber or red notification or the administrator
  attention row. Owners and co-managers see only this; the raw values stay in the Fleet console.
- Home's facts area shows one thing at a time, in this priority: the notice (amber/red), then the administrator
  attention row, then the plain-language diagnostic note, then the feedback invitation
  (`components.md`, [Tester feedback](components.md#tester-feedback-home)). The feedback pill sits among the pills
  whatever the facts area shows; the sheet and the thank-you are siblings outside the swapped regions.
- Quiet-hours dialog (`settings/quiet_hours.py`): a banded switch row on top (script only: a
  semibold "Use quiet hours" label, a caption line for the state - "The screen rests during the hours
  you choose." / "The screen stays on day and night." - and the app's `.switch`, a `role="switch"`
  button that drives the hidden `quiet-window-enabled` checkbox, which stays the posted field and, with
  scripts blocked, the visible control with the cards hidden); under it the intro and the block
  `.quiet-body` holding preset cards Night and Day, the "Or choose your hours" block, Start and
  End time tiles. With the switch off `.quiet-body` carries `data-quiet-off`, is dimmed to 40%,
  takes no pointer and is `inert` (set by `dirty-state.js`, so it leaves the tab order): no card is
  selected, the stored times are kept and still posted, and switching on restores the matching
  card. A dialog opened with quiet hours off shows the switch off; saving it off says quiet hours
  are off and the Home pill reads "Quiet hours · Off". On a screen up to 700px high the rows tighten
  so everything still fits without scrolling. A 24-hour dial driven by `value-controls.js`. The dial arc is server-drawn
  (correct without script); only the two handles are script-gated; handle hit area `inset: -12px`
  (about 45px measured, set above 44 on purpose because the handle lands on fractional pixels). Its
  note links to Location ("Location" / "Lieu") with a 44px tap area. It is a sheet with a field,
  so it lifts above the keyboard.
- Live: `freshness.js` refreshes regions in the background; `relative-time.js` ticks ages;
  `motion.js` counts numbers up once. The ambient loops rest when the page is idle
  (`html[data-ambient="rest"]`).

**Home of a Photo frame** (`pages/home_photo_card.py`, `style-home.css`; a frame whose profile is Photo, or Both with
`display_mode` photo, `device_scope.photo_mode`). The usual flight card drawn empty: the same
`section.home-flight.home-flight--portrait` (`--landscape` and `data-frame-shape="landscape"` for the 7.3 in frame)
with a visually hidden "Photos" `h2#home-flight`. The picture slot keeps the frame's orientation and holds
`.preview-frame__image.photo-empty` (`role="img"`, "No photo yet" / « Aucune photo pour l’instant »): a `--glass-solid`
box with no shimmer and 10% padding around a mat (`.photo-empty__mat`: a 5% text tint, a 10% hairline, a 2px radius)
with a 24px `icon-picture` at 30% ink and `.photo-empty__text` "This frame will show your photos" / « Ce cadre affichera
vos photos » (12px, 70% ink). The meta column carries the flight-type pill (`.home-flight__badge`) with `icon-picture`
and "Photos", then the muted `.home-flight__details` line "Uploading photos is coming soon." / « L’envoi de photos
arrive bientôt. ». No cycle ring, no countdown, no place pill, no statistics card, no recent-flights strip; the Screen,
Quiet hours, Feedback and Battery pills stay. The quiet-hours dialog's zone sentence has no Location link ("Time zone:
{zone}." / « Fuseau : {zone}. »). No animation runs on the empty slot. A Plane or Both-on-plane frame's Home is
unchanged.

## Flights (`pages/history_page.py`, `style-flights.css`)

- Under the title the shared filter controls (`ui.filter.controls_html`): search, sort and an info
  button on row 1, All / Departures / Arrivals chips with their counts on row 2 (they scroll on a
  phone), then the count line ("34 of 148 flights"). Search, sort, chips and "Load more" run on
  the server (`?q`, `?kind`, `?sort`); the chip counts follow the search.
- Phone: one glass group per Paris calendar day (section label "Today", "Yesterday", "3 Sep"); a
  row is a 56x36 thumbnail (a 44px-tall picture control), the airline over one route line (an
  arrow-over-runway icon for the direction, two airport codes, a chevron), and the time (bold) over
  its age. No "departing / arriving" wording is drawn: the direction is an `aria-hidden` icon plus a
  visually hidden word. A row with no route shows only the direction.
- Desktop (from 960px): a glass table led by the thumbnail (72x46, the row's picture control),
  columns Flight (airline over call sign), Route, Aircraft ("Avion"), When; the header row is kept
  for screen readers and not drawn; day separator rows. The aircraft type appears only here.
- Thumbnail rule: a render counts only if archived at most 90s before and 10s after the
  detection (`GALLERY_MATCH_BEFORE_S`, `GALLERY_MATCH_AFTER_S`); the flight stores the archived
  render's name; otherwise the airline illustration; otherwise the plane icon.
- The picture opens the opaque lightbox dialog. Pull to refresh on a phone's list
  (`motion.js`); the page opens with the standard opening, at most the first three days enter.

## Location (`pages/place_page.py`, `style-place.css`, `place-*.js`)

- The map fills the page (vendored Leaflet 1.9.4 in `companion/static/vendor/`, OpenStreetMap
  tiles, Nominatim search). One search field floats at the top (an airport code or name picks an
  airport, anything else is geocoded). One panel carries the rest: a bottom sheet on a phone
  (compact, capped height), a card at the left of the map from 960px.
- The map is dark in Dark and in Auto-dark (see `tokens-and-theming.md`), so the runway line
  reads; Light keeps the plain tiles.
- Mode switch "What the frame follows": **By position** (default for a frame with no setting; French
  "Par position") and Airport. Airport mode shows the runway choice (runway cards whose pills are
  catalogue pills); By position shows the pin readout and detection radius.
- Round 44px icon buttons, named by `aria-label` and tooltip: locate ("Use my position") and
  "Show all of France" (a globe, opaque with a visible edge). After locating, no visible text
  reports the position: the pin moves and a visually hidden `role="status"` line says it; errors
  keep a visible message. An "i" opens the map credits. Tap the map to place.
- Save and Cancel are the shared Save bar (page mode, `reveal_on_change`), docked on desktop and
  inline in the sheet on a phone. No-script floor: the details block with plain coordinate fields
  and one native POST (`action=save_place`); choosing an airport is a GET (`?airport=`, `?q=`).
- iPhone only (`navigator.standalone` exists): the map runs under the status bar and the
  bottom toolbar (`--place-lead` / `--place-tail` 80px, scroll lock, no added frost); the app
  bar chrome is forced to the light palette over light tiles; the More panel's scrim covers the
  map lead and tail. Details: `style-place.css`. Test: `test_browser_place_pins.py`. The
  foreign-frame marker spans the page above the floating app bar here.

## Style (`pages/personalisation_cards.py`, `settings/*`, `style-display.css`)

- Four tabs (`data-tabs="display"`): Departures, Arrivals, Special looks, Calendar. Each tab
  has its own route and document title; the calendar look and the add/edit special look and
  calendar-connect screens are sub-pages with their own title and a page-mode Save bar.
- The look picker is a Layout row, then a two-column grid of look cards (`.look-pick__grid`; each
  `.runway-card` is a preview picture and a name, radios with a check), with the background and band
  choices and a preview. It is taller than one phone screen (about 1230px at 360) and the page
  scrolls above the tab bar. The light-yellow tile has a 3px darker edge
  (`--color-yellow-tile-edge`) so its shape shows; no other tile has one.
- Previews are content-addressed: one URL per picture, `private`, `immutable`, cached for a year, so
  switching a tab fetches no unchanged preview and a stale or missing address never pins an image.
  The address carries a stamp of the artwork a scene draws, so a replaced picture changes it, and
  previews draw uploaded illustrations.
- A tab or link press with an unsaved change asks first in the question dialog ("Leave without
  saving?": two equal answers and a cross; see `components.md`), on the bottom bar, the desktop
  sidebar, a link in the open More sheet and the browser's own back. Without script the tabs are
  plain links. Wake interval slider and wake settings live in `settings/wake_interval.py`. The
  wake interval and the image refresh are two settings, so two tiles, one under the other: the
  "How often the frame connects to the server" tile (`wake_interval_group()`: stepper, shortcuts, range
  sentence; the setting is stored as `wake_interval_s`) and the Image
  refresh tile (`image_refresh_group()`, `settings/redraw_period.py`). Both are `fleet-tile
  fleet-tile--wide fleet-tile--control` and each is its own dirty section, so they look alike on a
  phone, a tablet and in the Console. The Image refresh tile has the picture icon, the heading
  (the `label` of its list), a caption of what it does (a picture is kept this long before it is
  redrawn; the frame still connects to the server as often as set above), a "-" / "+" stepper over the named choices
  (15 min to 12 h, 15 min by default, and for an administrator only the debug choices 2 min and 5 min before 15 min: `fleet-stepper fleet-stepper--choice` with the wake stepper's own buttons and
  field classes, a read-only spinbutton field, "-" disabled at the first choice and "+" at 12 h; `value-controls.js` steps the native
  list under it, which posts and is the whole control without script) and one caption-size sentence of the cost (a new plane appears at
  most one period later, a settings change at most one wake interval later). It adds only the field width and the
  script gate of the stepper, inherits the tile rules and the access rule of the wake interval group, and
  has no value line (the list shows the choice). A debug choice turns the field's edge to the warning
  colour (`--color-status-warn`, `data-debug` on the stepper) and shows a "Debug mode" row under the
  Image refresh row (`debug_mode_group()`, `fleet-tile--debug`, administrators only): a flat Console row with
  the warning icon, the key, a sentence (an image every # min drains the battery; back to 15 min
  automatically on the deadline, in the display zone) and a secondary "Back to 15 min" button that
  posts `redraw_back_to_default`. The server draws the row hidden for a normal choice and
  `value-controls.js` shows it and repaints the number as the stepper moves. The server refuses a
  debug period from anyone else and stores it with a deadline 24 h later; after it the effective
  period is 15 min again.

## Airlines (`pages/airline_collection_page.py`, `airline_types_fragment.py`, `style-airlines.css`)

Read-only, and different by role.
- **A user** sees the airlines the frame they opened has seen, nothing else (one frame at a time,
  never another frame's sightings); the purpose line reads "Airlines your frame has seen". No dimmed
  "not yet seen" cards, no progress bar, no All / Spotted / Not yet seen chips; a frame with no
  sighting shows only the empty state. A fleet-wide name or picture shows on an airline the frame
  saw. Unidentified prefixes are never shown to a user, with no resolve form or route.
- **An administrator** on the personal page sees the same per-frame collection; the fleet-wide
  view is the Editor (below).
- A grid of glass cards (artwork on a neutral plate, name) with a **filled rarity pill** on every
  card (tinted by `--rarity-tint`, a word as well as a colour), and the shared filter controls (the
  same module and placement as Flights): a filter field, a sort icon menu (Most seen, Rarest,
  Latest, A to Z; Rarest is the default) and the rarity legend behind the info button on row 1;
  All / With artwork / No artwork / Seen this month chips with counts on row 2 (script-driven, so
  hidden without a script), then the count line ("21 of 36 airlines") and the next-badge goal line.
- Detail sheet: three facts as hairline rows under the picture and the rarity pill, the round
  opaque cross at the top as the only Close (the foot strip is hidden), no inner scroll on a phone
  or desktop; aircraft types load lazily as a fragment. A newly seen airline's card plays an unlock
  flip once (`motion.js`, tracked in `localStorage`; no animation if storage fails) and carries a
  "New" pill in its corner.

## Editor (`pages/airlines_page.py`, `airline_table.py`, `airline_rows.py`, `airline_missing.py`)

Administrator only, **fleet-wide**: the airlines seen by any frame, one registry of names and one
directory of artwork for the whole fleet (a name or picture given on one frame shows on every
frame). Console label "Airline editor", bar label "Editor".
- Order: the unidentified prefixes (first, compact), then the Airlines table. A filter bar with a search field and five wrapping chips with counts: All,
  Unidentified, To illustrate, Seen, Not seen yet.
- **Unidentified prefix:** one compact row on a phone and desktop: the prefix, an example callsign,
  the count and last seen, and one **Name it** button (a sheet on a phone, a centred card on
  desktop) that posts to the resolve route. There is no Ignore. When the suggestion service is on, a
  cached suggestion shows as a Suggestion tag with the proposed name in bold, an Edit link and a
  round 44px check (a real form), never blocking the Name it flow; a pending prefix says "Looking
  for a name".
- **Airlines table:** every airline with artwork and every airline still to illustrate (there is no separate
  section). An airline that needs pictures carries a "N to illustrate" badge beside its name, N being the aircraft
  families seen without a picture of their own (or 1 for an airline with no sighting and no artwork); one with no
  sighting has one icon-only "Choose type" button (tooltip "Add artwork", aria-label "Add an illustration for
  <airline>, type to choose") that opens the add dialog asking the type first. The "To illustrate" chip keeps those rows
  and counts them; "All" adds the unidentified prefixes and the airlines of the table. A seen family without a picture is
  an add button on its type row, opening the dialog with the family in its chip. The airline's name is plain text with its
  default type's picture; Rename (a dialog), Reset to the original name and Delete my name are in
  the "..." menu (even padding, 44px items, Escape closes). The chevron opens one row per aircraft
  type, loaded lazily and quickly, with no overlap on the next row; a type row is labelled with its aircraft family name (interface font, 16px/600, no "(famille)"; focusable, the codes seen are a mono 14px tooltip on hover and keyboard focus beside the name, past the star, 320px wide at most; in a card they are a 13px secondary line, two lines then an ellipsis, a tap on the name expands it), the default type is a text-free star with an accessible name and its own tooltip, and it has one upload entry, an icon-only 44px outlined button (a picture with a plus for Add artwork, a picture with a pencil for Change artwork; aria-label names the airline and the family, tooltip on hover and keyboard focus, to the left of the button in the table; in a card it sits right of the thumbnail block with the menu under it) and a
  menu with Set as default type and Delete the artwork (only for an uploaded picture). A refused
  name or picture reopens its dialog on that row.
- Artwork has no "Revert to default" and no separate Customise: one upload entry per type.

**Console from 960px:** the table is flat (no card, no corners, no rule under a row) and its rows are 34px
under a plain header with one hairline. Each airline row leads, after the expand control, with a decorative 44x26 thumbnail on the
tint (the default type's picture, or a dashed empty frame); the thumbnail carries `data-console-only` and the name
stays the row's label. A type row keeps its own 44x26 picture, or, without one, the dimmed inherited picture of the
airline; a type that can take a picture shows a dashed 44x26 add slot with the picture button inside it. The
70rem switch is unchanged: below 70rem the rows are flat card-form rows, from 70rem the rows are grid lines of the
same tracks with the table's own tags and roles kept. A "To illustrate" badge stays on the name's line (a long name is cut). Row menus, chips and the search field use the compact 28px sizes.

## Fleet (administrator: `console/fleet_view.py`, `fleet_page.py`, `pages/fleet_*.py`, `style-admin.css`)

- **List** (`/fleet`): the page opens on the list of frames, never on the first frame; from 1200px the pane beside
  the list is a neutral "Select a frame" state (icon, short heading, one muted line, no frame data, no
  selected row) until a row is chosen, and the list's title is the only `h1`. One name per page: the list's title reads Fleet / Flotte, the same as the navigation entry and the page title. A list
  panel with the title, a primary "Prepare a frame" button (an administrator's list has no "Add a frame" and no reset link: the factory reset is a row of each frame's Frame section), a search field from 8 frames, groups Live / Waiting to be
  paired / Retired with counts, and a System row; each row is one link (status dot, name, state and
  owner, last seen, chevron; the name and the detail line are one line each and end in an ellipsis
  rather than wrap or clip the row, as does the System tiles' meta line; the selected row is `aria-current` and is scrolled into view in its
  own column). From 1200px the list is a left column beside the frame; on a phone a bounded chip
  switch ("All frames (N)", the frame in view first, at most 8 live frames) replaces it. A pending
  or retired frame is reachable only from the list and has its own page (see below); an unknown
  `?frame=` shows the list with a not-found note. Scales to 30 frames.
- **Frame page** (`/fleet?frame=<id>`): a header with the `h1` name, the state line and two 44px
  icon buttons (personal view, Rename); then an **Identity** section (Frame ID, MAC address, Label ID: three
  rows, name left, value right in 12px mono; the value is a button that copies it, "Not printed yet" when the frame has
  no label; no anchor of its own) and a State section of **three tiles** (a two-column grid:
  Last contact and Battery side by side, the wide Software tile spanning both columns under them, its text and
  chevron side by side once the tile is 440px wide) and the
  Settings, Access and Diagnostics sections stacked in one column (on a phone too, with no anchor strip; a
  section named by `tab=settings` or `tab=access` is brought to the top of a phone's screen, `tab=diagnostics`
  is not a focus):
  - **Last contact** tile (Dernier contact): a verdict and two lines, "Last check-in <age>" and "Next wake <clock>"; a
    plain block, not a link, no Details mark. A frame that never checked in says so once and still
    has its tiles.
  - **Battery** tile: percentage and millivolts, a verdict and a sparkline of the 90-day series;
    links to the Battery page. A low level turns the tile to a warning in words.
  - **Software** tile (Logiciel): the running version in mono and the update headline; links to Versions.
  The tiles' state is spelled out, never colour alone.
- **Diagnostics block** (`pages/diag_card.py`, `diag_view.py`; administrators only, the last section, after
  Access, so Settings stays where a phone reaches it first): one `fleet-block` group (`#fleet-section-diagnostics`, the fourth phone anchor) of plain
  value rows with no control and no script. Its one CSS rule (`.fleet-block--diag .row__value` in
  `style-admin.css`) lets a value wrap, up to 55% of the row, instead of ending in an ellipsis, so a long
  French value or a long code name is never cut. A frame that reported shows Last report
  (relative time), Last restart ("Normal start" or "Crash at step <step>", then the reset reason with
  its code once, "name (code N)", or "code N" when the code is not in the table, and the restart
  count), Lowest free memory (Internal KB, External MB; French Ko and Mo with a no-break space and a
  decimal comma), Wi-Fi connection (the last disconnect reason and its code, or "No disconnect
  recorded", with the channel), Recent failed wakes (the count, then up to four "step, backoff N"
  newest first) and Screen ("No faults" or the two counters). Every other state is one "Diagnostics"
  row: "Not reported by this firmware" (the frame never sent the header, with "This frame does not
  send diagnostics yet."), "N reports refused" with the age of the last, or "Not available right
  now". Nothing older than 90 days is read. A plain user never reaches it: the Fleet frame page is an
  administrator route and the builder returns nothing for a user principal.
- **Battery page** (`?frame=<id>&view=battery`, administrators only): a Back link to the frame and
  the one `h1` "Battery". The card has a 270 degree gauge with the percentage as the hero and a tick
  at 20%, a status pill with the verdict ("Level looks normal", "Level is low"), the voltage once,
  one "Last reading" line, a Percentage / Voltage segmented switch (two 44px radios, arrow keys),
  a chart (90-day daily averages, y-range fitted to the data, end marker, the low-battery line only
  when the data comes near it, otherwise a caption) and the readings table shown open under it
  with a "Readings (N)" heading (Time, Voltage, Level; the latest row tagged), never behind a
  toggle. The page takes the whole page column: from 720px of card width the gauge and the facts
  (pill, voltage, last reading) share one header row, from 960px the chart is 360px tall (about
  190px on a phone). Too few readings shows a dashed note and keeps the gauge. This page replaced the Health
  view; the old Health addresses are gone and answer the ordinary not-found page. The user's own Home battery pill is separate.
  Under the card, a 44px text link "Download the battery history" (`.fleet-system-footer`) downloads
  that frame's history as NDJSON (also when the frame never checked in). From 960px the Console draws the page as
  one summary line (level, voltage, status tag, reading time at the right) over a 180px chart, with no frame, no ring and no
  tinted band, and the download is a 30px secondary button at the end of the page header.
- **Versions page** (`?frame=<id>&view=versions`): the Update panel. One card per state (up to
  date, update available, scheduled, installing, failed) with an icon headline, the version in
  mono, the release age, the release note cut at two lines and one action on the right (full width
  under the text on a phone); a rollback notice is a bordered warning card above it. Under it a
  "Versions" label and one card of flat rows (status dot, mono version, a Newest or Running
  catalogue pill, date and age, notes behind one native disclosure, a quiet underlined Roll back).
  Install and Roll back ask once in the shared dialog (a card from 700px, a bottom sheet below,
  built by `update-question.js`); without script the form posts without `confirm` and the server
  answers with one confirmation card (the question, what will happen, Cancel beside Install). The
  standalone `/update` page redirects to the frame's Versions page when it can. The page describes
  that frame, never the frame of its type that reported last: the card and the Running row use its own
  version, and a "This frame" group (`frame_facts_html`) sits between the card and the list with the
  installed version in mono, the last installation (Installed, Failed or Rolled back with the version
  tried; a failure says the frame stays on its version) and, once it used any, the attempts as `n/3`.
  A frame with nothing to report gets no group. An administrator ends on a "For all frames" group with
  one row, Fleet release policy, linking to `/console/versions`.
- **Release policy card** (`/console/versions`, `pages/release_policy_card.py`, `release_policy.py`,
  administrator only, reached from the link at the foot of a frame's Versions page, which opens it on
  that frame's type): the fleet-wide page where an administrator decides which release the frames
  install on their own. Everything is built from the shared helpers (`ui.groups`, `ui.components`, the
  `.update-cta` card, `.theme-form`), 44px controls and tokens only.
  - **Type selector:** the page shows one hardware type's block at a time. With several types a
    segmented strip of plain links (`ui.segmented.segmented_links_html`, `.release-type-nav`, 44px
    segments, one per type, the shown one `aria-current="page"`) sits under the page title (the page is
    top-level: no back link); with one type
    there is no strip and no type heading. The choice is the address (`?type=<hardware type>`), so it is
    linkable, works with scripts blocked and survives the redirect after every POST (a refused request
    returns to the posted type too). No `type`, or one the page does not know, shows the first type that
    has a frame, else the first type; the unknown value is never rendered. A segment is the type's name
    alone (no status dot): its block tells its state. Promotion, critical,
    pause, breaker and retries stay strictly per type.
  - **Rollout card** on top (`.update-cta--rollout`), titled "Rollout in progress", "Rollout paused",
    "Rollout stopped" or "Rollout complete", with the `n/N` frames up to date, a segmented bar
    (`.rollout-bar`: up to date, in error, waiting) and three count pills. The bar stripes and the card
    breathes only while the rollout is in progress and only under `prefers-reduced-motion: no-preference`;
    reduced motion shows it still. The bar carries a text alternative with the three counts.
  - **Chips:** the frame's Versions page and the page header show Promoted (info), Paused (warn) and
    Critical (warn) next to the release, never a colour alone.
  - **One click, no dialog:** Pause and Stop promotion post straight away (the wording says they can be
    undone); the result is a toast in the console flash cookie. **One confirmation card** (the question,
    one sentence of what happens, the count of frames that install on their own against those that ask
    first, Cancel beside the action) for Promote, Resume and Mark as critical. The critical switch lives in
    the promote card, and says it still never installs on a low battery or in quiet hours. Resume after the
    breaker tripped says in one sentence that it clears the failures and every frame's attempts.
  - **Promote card** (nothing promoted, `.promote`): one card with no inner padding, in bands separated
    by the list hairline. The newest release leads (a "Newest" pill, its version at 28px mono, "Released
    <date> · <age>", the frames that run it and its owner note as a read-only quote). In the Console the
    hero is hidden and the same facts are key and value rows (a Console-only block, shown at every width);
    the Version row carries a chevron and the native `<select name="version">` of every release that can
    be promoted lies invisibly over the whole row (newest selected, "<version> · Newest"); it works with
    scripts blocked, and `promote-label.js` names the chosen release in the row and the button. The critical release
    is a settings row (warning-tinted bolt badge, title, one-line `.text-hint`, the app's switch at the
    right, the whole 64px row is the label). The one primary button ends the card: "Promote <version>" for
    the newest, naming the exact checked version when `promote-label.js` runs ("Promote <version>", from the
    button's `data-promote-template`); with scripts blocked a `:has()` rule reads "Promote the selected
    version" once another radio is checked.
  - **Breaker sentence:** a tripped release is a warning card "Paused automatically" saying how many
    different owners had a frame fail within how many hours of the promotion; the policy rows show the window and
    the `owners failed/needed` count.
  - **Owner note:** one read-only block, prefilled from the release tag or commit message (any language),
    with a help line that it cannot be edited here. No hardware-type chooser: promotion applies to the
    section's type. No postponement control anywhere.
  - **Frames in error** (last group of a section, only when a frame used its 3 attempts on a release it
    does not run yet): one row per such frame, its name linking to that frame's Versions page, the
    version it runs and `3/3 attempts` under it, and a 44px Retry on the right (named "Retry <frame>"
    for a screen reader). There is no table of every frame: a healthy or waiting frame is not listed.
    Retry this frame posts the companion frame id, the version and the type (never an address), gives
    that frame its attempts back on that release and on no other frame, writes the Activity row
    "Frame retried" and answers with a toast; it works with scripts blocked.

**Console from 960px, Versions of a frame:** a "State" section of one row ("Software", what the frame runs or the update on offer with its action, when it was installed), the "Updates" row with the Install automatically switch (its off description is one sentence), the version list as zebra lines with 20px pills and a 30px secondary action at the right; the "This frame" and "For all frames" sections are not drawn (the policy has its sidebar entry).

**Console from 960px:** the frame's Versions page, the fleet release policy page and Releases are flat with
their markup, text and actions unchanged. A card (`.update-cta`, the version list, the confirmation card, the promote
panel) is a section between two hairlines with no fill, shadow or corner; the rollout card keeps its 2px outline in the
colour of its state. The "This frame", "Updates" and "For all frames" groups and the policy rows are hairline
key-value rows of 34px, the section headings use the 11px bold uppercase voice, and the sections are spaced by one
gap. A version is one 34px line (status dot, mono version, its chips, date and age, the notes toggle, the quiet
Install or Revert at the right). Every button is 28px and the Releases type chooser and the policy page's type strip are 28px tracks (the promote version keeps its 28px mono size); the rollout bar keeps every segment colour and the three counts in words, with
Pause, Stop promotion, the Critical and Paused chips and every button colour exactly as the pages draw them. Touch: see [console.md](console.md#touch).
- **Profile row** (`pages/frame_profile_row.py`, `static/profile-choice.js`; first row of a live frame's Settings section,
  and the only row of a pending frame's own Settings section, after its State; a retired frame and the Fleet list show
  none): `icon-eye`, "Profile" / « Profil » and "What the frame shows" / « Ce que le cadre affiche », then its own form
  (`form.profile-choice-form`, posting to `/fleet/frames/<d_ or p_ id>/profile`) holding `.profile-choice`, a
  `role="radiogroup"` of three tiles `.profile-choice__option`: Photo (`icon-picture`), Plane / Avion (`icon-plane`) and
  Both / Les deux (both icons in `.profile-choice__icons`), with the muted `.profile-choice__hint` "early testers" /
  « premiers testeurs » under Both. Each tile is a native radio (`.profile-choice__input`) laid invisibly over the whole
  tile, so arrow keys move as native radios do; a frame with no stored profile shows Plane. Idle tiles use the segmented
  control's `--seg-edge` / `--glass-solid` / `--radius-control`; the checked tile `--seg-selected-bg/fg`,
  `--shadow-control`, `--weight-semibold`. Choosing another tile puts the stored one back at once and opens that
  target's compact confirmation (the Tools-dialog shape, not red, a cross, "Change “<name>” to <profile>?", an effects
  box, Cancel and "Change profile" focused); the tile moves only after the change is saved ("Profile changed" toast,
  one Activity line). The dialogs follow the page's sections. Without script a `<noscript>` "Change" / « Modifier »
  submit posts the checked radio.
- **Settings and Access:** Settings are edited inline and saved through the Save bar. Access is one
  compact section: the owner with Reassign, the co-managers and one Add control (no helper
  sentences; the long wording lives in the confirmation dialogs). The personal side's access list
  (the Access group on Frame settings) is a separate surface.
- **Change Wi-Fi** (`pages/wifi_change_card.py`): on Frame settings a "Wi-Fi" group after the Frame
  group with one icon row (`icon-radio`, chevron) that posts; once asked, a status row ("Change
  requested", the next check-in time, a "Pending" pill) and a centred "Cancel the request" row. A
  firmware that cannot open its setup page shows the row with its reason and no action. In the
  Console it is the last row of the Settings section (a list of its own under the settings form, which it cannot sit in): its name, its sentence in the description column and a secondary button with no dialog, on the zebra tint the next row would have.
- **Tools section** (named Frame before; `pages/fleet_options.py`, after Access, one group of rows, every frame): key,
  one short description and a secondary button per row (30px in the Console, 76px wide at least,
  text centred; the danger variant is outlined red), sorted from the harmless to the severe: Calibrate
  the screen (one row for the frame's screen window and its calibration screen: "Calibrate…", or "Recalibrate…" once the
  frame has margins; its sentence says not calibrated, calibrated with the four counts, or where the rulers stand; the
  one dialog always holds the Prepare a frame calibration view, the frame schematic, the four fields and the photo block
  from `pages/frame_calibration.view_html`, under a status line with a secondary "Show the rulers" or "Finish" and over
  a primary Save, with Back to the type's window as a row of its own), Label (Print…), Reset settings ("Reset…", puts the wake interval, the image refresh and the LED back to
  their defaults; a primary confirm), Unpair ("Unpair…", parks the frame as a retired row that keeps its data and
  can be re-activated from its Retired page; a red confirm), Delete history ("Delete…", erases the flights seen,
  the battery and the collection for good, no archive copy; a red confirm), Factory reset ("Factory reset…", a
  warning dialog whose red button "Continue with the USB cable" is a link to `/fleet/reset#type=…&address=…`). Each dialog but the
  calibration one is the compact Reassign pattern: the title is the question, no sentence, a bordered effects box (a
  warning mark for what is lost, a tick for what is kept), 30px right-aligned buttons, the safe
  button first in focus when the confirm is red. Every row is a link to its dialog (a hash), so
  the page works without script.
- **Retired and waiting frames:** a retired frame's page shows only its action: "Re-activate" with
  a sentence that the frame shows its pairing code at its next wake (up to 24 hours) unless Reset is
  pressed, and a header "Retired · Belonged to <owner>"; a pending frame shows "Pair frame". The
  frame itself shows "This frame was removed from SkyPane. Press Reset to set it up again." on every
  hardware type. A refused pairing code on the Add a frame page is one tinted alert (icon, bold
  sentence, validity line), and the page tells a frame that shows no code to press Reset.
- **Pair the frame** (Console, `/fleet/pair/<pending-id>`, `pair_console_page.py`): one group of two rows (Hardware type, read only; Owner, a 240px select trailing the row with the helper sentence under its label) then Cancel (secondary) and Pair (primary) as shared 30px Console buttons, right-aligned under the group, 560px wide at most. No pairing code. The Owner select lists active users with the signed-in administrator first as "Me (email)". The pending frame's card on the Fleet page links here.
- **Add a frame** (`/pair-frame`, `pair_frame_page.py`; an administrator who opens it is redirected to `/fleet`, every other user keeps it): one card holding an ordered list of two steps
  (`.pair-steps` > `.pair-step`), each with a 17px semibold title that carries its number as text:
  "Step 1: name it" (a Frame name field, optional, 40 characters, help line "Optional. You can change
  it later.") and "Step 2: enter its pairing code" (the identifier-treatment code field, then the
  administrator-only Owner field), one Add frame button and a Cancel link (44px). A blank name is
  fine; an invalid one shows the rename error beside its field. The typed name comes back into its
  input after a refusal (view fields on the direct answers, the `sp_pair_code` cookie on the redirect)
  and is applied after the claim by the rename rules.
- **System** (`/fleet?view=system`): a full-width page with the standard header (`h1` "System" and
  its purpose line, "The server behind every frame. Visible to administrators."), no frames list, no
  chips, no Add button. A warnings banner (a card with pills and the sentence), then **compact
  tiles** (2 columns on a phone, 3 from 960px, 44px, the chevron at the end of the label row):
  Server, Data sources, Identification, Route directories, Answered by, Off-box backup (left out
  with its block when no backup marker is configured). Each tile is a link to its block below on
  the same page; then one glass group per topic. The two route topics show each directory (VRS
  standing data, adsbdb) as its own card: role in the small line, name in bold, "Reachable" / "Not
  reachable" / "No request yet" at the right, last answer and lookups of the last 24 hours; and
  "Answered by" with the share of flights each directory answered over 7 days. The page footer
  links to `/components`.

**Console from 960px:** the Fleet page is flat. List rows are one 36px line with no rule between rows (a status dot, the name, the state
and owner, the last-seen word; an Online frame does not spell out "Online", its dot says it and the word stays in the
accessibility tree; the name is semi-bold only on the selected row, which carries the plain tint);
group labels use the sub-heading voice (13px bold uppercase in the text colour) with a hairline above each group;
from 1200px the list is a flat 360px column beside the frame (a hairline on its right edge, no radius, shadow or
blur) and the docked unsaved-changes bar starts after it. From 960 to 1199px the list and a frame are two
screens, and a frame screen (live, pending or retired) opens with a "Fleet" back link (`.console-back`, 30px)
that replaces the phone's frame chips; the link is not shown from 1200px or on a phone. A frame's State and
Settings are rows, not tiles: a 14px decorative icon and the label, the value (the state in words, with a small
dot that is never the only cue) and its muted line, an optional Details link and, on the two Settings rows,
the controls under the value. Access and Diagnostics are plain hairline-separated rows between two hairlines,
no card, no fill; every person row and every Diagnostics row leads with a 14px icon (an existing symbol, listed
under [Key-value row](console.md#key-value-row)); action rows (Add a co-manager, Reassign, Retire, Pair frame, Re-activate) carry no icon.
A pending frame's screen opens on its one action, Pair frame with "Ready to pair" as its line, then follows a live
frame's order: the title, Identity (Console only: Pairing ID, MAC address, Label ID), State (Hardware by its short
name, Software and Battery from the preparation record when the frame was prepared from the console, First contact
with an 8px amber dot and Waiting / Enrolled, green once Seen) and Tools (the live frame's rows that apply: Label,
with its Print… button, when the frame has a label, and Factory reset; no settings or history to reset). A pending
frame's State is followed by a Settings section holding the Profile row alone. The Prepare a frame finished panel shows the
same Battery and First contact rows. There is no step bar and no step count. Touch: see [console.md](console.md#touch).

**Console from 960px:** System is a compact list of expandable rows in place of the tiles and the topic groups
(`.system-list`, `pages/system_list.py`, one native `details` row per tile, in the tiles' order, with the app's
own names: Server, Data sources, Identification, Route directories, Answered by, Off-box backup). A closed row is
one 34px line under a hairline: a 14px decorative icon, the block's name, its state in words (with a small status
dot that is never the only cue) and its headline, with a chevron that turns when the row opens; the summary's
accessible name is those words. A click, Enter or Space opens the detail, which is the block's own card drawn as
plain rows (its head is left out when the summary already says it, the facts are 32px hairline rows). A block
whose state is warn or error is open on first view, the others are closed. The source-fault notice and the
warnings banner stay above the list. A phone keeps the tiles and the topic groups exactly as before: the list is
Console-only markup that is hidden everywhere else, and the cards in its bodies carry no `id`, so the page keeps
one element per id (`system_cards.without_card_id`). Below 1200px the page opens with the "Fleet" back link
(`.console-back`); from 1200px it has none. The Battery page's back link ("Back to <frame>", `.fleet-back`, also
on Versions) is a 28px link, its card is flat, the Percentage and Voltage switch is one 28px track and its
Last-reading and status chips use the 4px chip radius. Touch: see [console.md](console.md#touch).

## Users (`pages/users_page.py`, `style-admin.css`)

- Header: the title and a 44px dark "+" button beside it on a phone (its label "Invite a user" is
  its accessible name; a wide screen shows the label and hides the icon).
- Below 79.5rem one card of rows, each person one row with a divider: avatar, the address on one
  line with an ellipsis at every width ("(you)" after your own), then a status dot with "Role ·
  frames" (and "· Invited" or "· Archived" last), and the "..." menu; no pill and no switch. The role is changed from the person's menu ("Make administrator" / "Remove
  rights", never for yourself or the last active administrator), which opens the role confirmation.
  From 79.5rem a glass table: the role is a bordered select with a chevron (still a real native
  `<select>` with a no-script Save), the frames and last sign-in cells show.
- The **invite sheet** is a short compact dialog (labelled address field, one Administrator
  checkbox, Cancel and Invite) that stays above the keyboard. Its address field is a text field asking for the e-mail
  keyboard (no browser address suggestions); from 960px it also carries a helper line saying the link is shown once. The result is an "Invitation ready"
  dialog with the Auth0 password-change link shown once (Copy writes a message with the link and
  the address to open; Done removes it and a reload never posts again); a failure keeps the local
  invite and offers Try again. Re-inviting someone who has not signed in renews the link for 24
  hours. The role and delete confirmations have even margins and one sentence.
- Archive the account (and Reactivate) is an item of the "..." menu, posting the disable and enable
  routes; every menu item carries an icon. The wide table keeps the status pill in the user cell.

**Console from 960px:** the list is flat, with no card, shadow or radius. Below 79.5rem each person is one 36px
row with no rule under it (a 24px avatar, the address, the status dot with "Role · frames" and the "..." menu);
from 79.5rem it is a table of 34px rows under a plain header (no fill, no card). Pills are 4px-radius, every
Console switch is a 32x18 track, the menu trigger is 30px and the menu items are 30px with the danger entry kept. Touch: see [console.md](console.md#touch).

## Audit (`pages/audit_page.py`, `style-c-lists.css`)

One glass list. The category filter is a single line on a phone that scrolls sideways (the
current category filled and opened into view, the right edge faded); from 700px it is the full-width
track. An opened event shows its details in a tinted panel, label left (a 6rem column, 80% text
ink) and value right.

**Console from 960px:** Activity is a list of flat 36px rows with no rule under them and no card (the event, then the relative
time, then the actor), the head labels and the pager are 30px controls with a strong edge, the category chips and
the search field are 30px, and the details of an opened event keep the tinted panel. Group labels, where a page has
them, use the sub-heading voice (13px bold uppercase). Touch: see [console.md](console.md#touch).

## Account (`pages/account_page.py`)

Groups: My frames (one row per frame: the drawn portrait frame, name, owner line, an Owner or
Co-manager pill, a status dot with a name and the last-seen word, never a battery percentage and
never the hardware type; the row itself opens the frame's Home and shows no chevron; one 44px
settings gear (`icon-settings`) at the row's right, named by `aria-label` "Frame settings: <frame>",
links to that frame's Frame settings page, the same on a frame the person owns and one shared with
them; the last row "Add a frame"), Identity (Email,
Role; a co-manager sees "Co-manager of N frames"), Preferences (Language and Theme segmented
controls), **About** (a Credits row alone, for users and administrators alike; "What your frame reports" is
linked from Frame settings only) and Sign out as a group of
its own. The page carries no dialog and no per-frame version: renaming, access, leaving and updates
live on Frame settings. A plain user's tab bar ends with
this page as its last cell (Account, not More: the More sheet would hold only Account); an
administrator reaches it through More.

The page ends with one quiet **build line** (`companion/build_info.py`): "SkyPane build 3f9c1ab"
and under it "Tap to copy for support" / "Touchez pour copier (support)", both 13px in secondary
ink (text at 70%), no uppercase, no mid-dot, a button at least 44px high with no card around it.
The id is the first 7 hex characters of the release directory name (the real path of the code, so
the `current` symlink is followed), else `SKYPANE_BUILD` (7 to 40 hex characters, a manual
override no deploy file sets), else `dev`. A tap copies the whole line with its own small script
(`account-build.js`, listed in the personal space's preload list; `copy-button.js` stays a Console
file); the copied word replaces the hint line in place, in the same ink.

## Frame settings (`pages/frame_settings_page.py`, `frame_settings.py`, route `/frame-settings`)

The one page that groups what a person can change about a frame, device-scoped
(`/devices/<id>/frame-settings`) for the owner, a co-manager and an administrator. It is reached
only from the settings gear on the frame's row on Account and has no Home element. The retired
`/devices/<id>/update-settings` address redirects to it; the two update POST routes
(`/update-settings/mode`, `/update-settings/accept`) keep their addresses and return here. It opens
with the chevron "Back to Account" link (the Credits way-back markup), the title "Frame settings"
("Réglages du cadre") and the purpose line "Everything you can change about <name>." In order: a
docked error toast when the last installation failed or rolled back ("The last update did not
complete" and "Your frame stays on <version> and keeps working."); the `.update-cta` card when
something concerns the owner; a **Frame** group; an **Access** group; an **Updates** group;
**Your frame's data**; and, outside every card after a larger gap and a hairline, the danger zone
for "Leave this frame" (a co-manager) or "Remove this frame" (the owner or an administrator).

- **Frame** group: **Name** (the frame's name as the value, opens Rename; owner or administrator,
  else a plain value row).
- **Access** group (owner or administrator only; a co-manager sees none of it): no dialog in the group itself (each Remove opens its confirmation, which sits after the last group). The items
  are rows of one group: the owner (initials avatar and an Owner pill), each co-manager (avatar,
  You / Disabled pills and a Remove link as the trailing control, a 44px target, opening that person's confirmation dialog), and the
  add control as the last row (the picker of invited people for an administrator, the typed address
  with its one-line hint for an owner, with an outline Add button). With nobody added the empty
  state and the add control are ONE row: "Co-managers" with the muted line "None yet. An invited
  person can also manage this frame." on the left, the picker or typed address (its label as the
  placeholder) and Add on the right, stacked under the text on a narrow card. Avatar,
  address and pills stay on one line; only a long address ellipsises. Each form is an inline POST
  to the existing co-manager routes with the CSRF token and returns here (`?flash=` toast), so it
  works with scripts blocked.
- **Danger zone** (`.frame-danger`, no card): a 48px gap and a hairline above it, then a red title
  (the card-title size in the display face), the muted line "It will no longer be linked to your account." and an
  outline red `.btn--danger` link. **Leave this frame** for a co-manager who is not the owner,
  **Remove this frame** for the owner or an administrator. Each button opens its confirmation
  dialog; "Stay on this frame" and "Keep this frame" return to this page.
- The dialogs (Rename, Leave, Remove this frame) sit after the last group. Their forms return to
  this page (`return_to` is the frame's own settings address, nothing else but Fleet is accepted).
- **Updates** group: one **Installed version** row (the version in mono on the right, or "Not
  reported yet", beside the outcome pill Succeeded / Failed / Rolled back; the pill sits under the
  version on a phone; the detail reads "Last install on <date>", or "The update to <version> did
  not complete on <date>." for a failure, and is absent for a frame that never installed) and
  **Install automatically**, the shared
  `.switch` as its trailing control inside a plain POST form (`.quick-action__form`, no
  `data-quick-switch`, so it works with scripts blocked) that posts the opposite mode. On is the
  default and its caption reads "Installs the recommended version at the next allowed wake."; off
  ("ask me") keeps the promoted release offered here until it is installed or automatic updates are
  switched back on. A stored mode that is not recognised reads
  as off. There is **no postponement, no "Later" and no date**.
- **Your frame's data**: one title-only row (chevron, no subtitle) to `/frame-data`, the only place
  that links to it (Account's About group holds Credits alone; the page itself and its route stay).
- **Hints.** Every helper sentence of the page is a hint: the purpose line ("Everything you can
  change about <name>."), the card's sentence on when it installs, and the detail line of the Frame,
  Updates and data rows (their groups carry `group-block--hints`). A hint is the caption size
  (`--font-caption-size`, 13px) in the secondary ink (text at 70%, AA on both themes), set by the
  `.text-hint` class (`page_header(..., purpose_hint=True)` for the purpose line). Labels, values
  and card text keep their own sizes.

The card (`.update-cta.update-card`), one at a time, is the plain card surface (the same border and
shadow as a group, no strip, band or tinted border): a 44px circle badge tinted with the accent
(graphite in Light, ivory in Dark; the warning colour for an important update) holding a 22px icon,
beside the 17px title with the version under it as a mono pill (`info` tone, the warning pill for an
important update), then the notes, a hint and the action. The only colour is that badge and pill.
The **owner card has no headline**: the administrator's summary (`summary_en`/`summary_fr`) belongs
to the admin promote and rollout cards only. The content is the release's own `notes` list
(`frame_update_for` returns them as plain strings) behind one **closed** `<details class="update-notes">`
bar titled "What's new" / "Nouveautés" for any number of notes (even one): a bordered 44px summary row
with a chevron that turns when open, no note text in view until it is opened, and it opens with scripts
blocked. Opened, it lists every note as a 15px bulleted list in the muted ink-grey markers, with
spacing between items and a blank line inside a note starting a new paragraph. Every note is
escaped and wraps (`overflow-wrap: anywhere`). The states: **Update available** (ask-me frame: "Once you install it, your
frame updates at its next wake, outside quiet hours and with enough battery." and one primary
**Install** form that posts the version, full width on a phone), **Update on its way** (automatic,
or accepted: "Your frame will install it at the next wake, outside quiet hours and with enough
battery", or "... when quiet hours end" while quiet hours hold it; an accepted one, with automatic
updates off, carries one secondary full-width **Cancel** form that posts the version and brings the
**Update available** card back, while an automatic frame has no button) and **Important
update** (critical: amber badge and pill, "It installs without your approval at the next wake,
outside quiet hours and with enough battery", overrides the mode, no button, never cancellable). There
is no "Later". The card keeps a
24px margin under it, so the first group label after it sits one group gap below, like every label
on Account (a browser test measures the label's left edge and the space above and under it against
Account's). Nothing shows while no release
is promoted or the frame already runs it. Every fact comes from `firmware_frames.frame_update_for`,
so the page carries no hardware address, token, attempt count, breaker or other frame's version
(`test_update_settings_leakage.py`). The administrator's frame Versions view carries the **Updates**
switch alone (`mode_group_html`) below its "This frame" facts, its switch returning to that view.
`style-admin.css` styles it (`page_styles` lists the route): `.update-card`, `.update-notes` and
`.group-block--hints`; `.text-hint` is a shared rule in `style.css`.

## What your frame reports (`pages/frame_data_page.py`, route `/frame-data`)

A signed-in page, the same for every role and with or without a frame; an anonymous visitor goes to
sign-in. It is static (it reads no state; only the language changes it), in the shell with Account
active, and opens with a chevron "Back to Account" link above the title (the Credits way-back
markup), the page title and one purpose line. Five grouped-row groups follow: **Sent at every
wake** and **Health report (frames with newer software)** (one row per item: the name as the label,
then the purpose and, below it, how long it is kept in a tinted box `.frame-data-kept` (6% of the text colour, radius 10, 80% ink), both in the detail; no chevron),
**Never sent** (label-only rows, then one row saying anything else is refused), **Who can see it**
and **Copies and logs** (a label and a detail sentence each), then one glass panel with the quiet
footer sentence ("not legal advice"). Labels stay short because a row label clips after two lines;
long wording goes in the detail, which wraps. The item table (`REPORTED_ITEMS`) names the stored
columns each item covers, so a test fails when a column has no item; the retention figures and the
backup count come from the code's constants. No administrator concept appears: the person who runs
SkyPane is named as such. French: "cadre", "la personne qui gère SkyPane", U+2019, U+00A0 before
`:` `;` `?` `!`. Reached from the "Your frame's data" row on a frame's Frame settings page (Account links to Credits only).

Icons are decorative and come from the shared set only (`ui/base.py` `ICON_IDS`; no new art). Each
group label carries a 16px glyph in the label's own ink (`group(label_icon=)`, `.section-label--icon`:
Sent at every wake `icon-upload`, Health report `icon-nav-health`, Never sent `icon-shield`, Who can
see it `icon-eye`, Copies and logs `icon-server`), and every row carries the standard 32px accent
chip (`row(icon=)`; battery `icon-battery`, signal and Wi-Fi `icon-radio`, version `icon-nav-update`,
update result `icon-check`, start reason `icon-power`, step timings `icon-bolt`, wake result
`icon-nav-history`, frame kind `icon-device`, time `icon-calendar`, restart `icon-refresh`, memory
`icon-server`, failed wakes `icon-warning`, screen `icon-picture`, refused `icon-close`, never-sent
rows `icon-radio` `icon-server` `icon-key` `icon-globe` `icon-pin` `icon-pencil`, who sees
`icon-person` `icon-nav-home` `icon-shield`, copies `icon-cloud-upload` `icon-undo` `icon-globe`
`icon-server`). The reused glyph closest in meaning stands where the set has none (no clock, memory
or Wi-Fi glyph). Every icon is `aria-hidden` and adds no word; the chip takes about 40px of the row,
so the page's groups carry `frame-data-group`, which lets a row label wrap in full instead of
clipping after two lines (a label such as "Vous et les personnes avec qui vous partagez le cadre"
needs three lines at 320px).

## Prepare a frame (`pages/prepare_page.py`, route `/fleet/prepare`, `style-admin.css`)

An administrator-only console page, reached from the primary "Prepare a frame" button in the Fleet list's
header (`.fleet-prepare-button`, the filled accent button the Add a frame button used to be; an administrator's
list header no longer carries "Add a frame", which stays on Account and in the frame menu, and a person who
is not an administrator never sees the Fleet list). One card (the `pair-card` of Add a frame) holds three
numbered steps and a fourth, the self-test (see "Self-test step" below), in an `ol.pair-steps`, and ONE step is shown at a time. Each step is a `li.prepare-step` with a
`data-prepare-step` name (type, port, check, selftest) and a `data-step-state`:
- `current`: open, carries `aria-current="step"`, its round 28px badge is filled with the accent and shows
  the step number, and its title and body are shown;
- `done`: collapsed to one line (`p.prepare-step__done`) next to a green check badge, the step's name in
  semibold then " · " and what was done in secondary ink: "Setup · 13.3 in frame (EE02), version 1.2.2"
  (a short name per type, `data-short`, falling back to the hardware label; the version without its
  `fw-v`), "Connection · plugged in over USB", and once the frame is registered "Installation · version
  1.2.2 written and verified" (all three steps stay collapsed above the finished panel);
- `later`: not shown (`display: none`).
Step 1 "Setup" (FR "Configuration") holds a one-sentence help, the type picker, the release picker (with a
"Recommended" pill beside its label when the shown release is the registry's recommended one, from the
policy data and never invented), on Prepare only the required native Profile select (`select#prepare-profile`,
label "Profile" / « Profil », after Release: a first `value=""` option "Choose…" / « Choisir… » selected and disabled,
then Photo, Plane / Avion and "Both – early testers only" / « Les deux – premiers testeurs uniquement »; nothing is
chosen for the administrator) and a full-width primary "Continue" button, disabled until a profile is chosen. The
collapsed line names it ("Setup · 13.3 in frame (EE02), Plane, version 1.2.2"), Back keeps it, "Prepare the next
frame" returns it to Choose… and reopens step 1, and a commit refused for a missing profile shows "Not prepared" with
"Choose the frame's profile, then try again.". Factory reset has no Profile field and keeps the stored profile. Step 2 "Connection" (FR "Branchement") holds
the plug-in instructions and a full-width primary "Connect the frame" button (it opens the browser's port
chooser). Step 3 "Installation" (the Reset page calls it "Reset") holds a `dl.prepare-facts` of three rows (Chip, Type, Address; the
address is a read-only `output`, never an input), no typed field (the page has none; there is no battery pack
note), the refusal or failure alert, and the actions row: "Prepare this frame",
plus, hidden until a frame fails or is refused, a secondary "Try again" (the only way back: there is no
Start over; it clears the chip, the typed address and the terminal and asks for the port again, and the next write makes a new secret). Steps 2 and 3 also carry a quiet ghost "Back" button (`#prepare-back-type`, `#prepare-back-port`): step 2 back to step 1 to change the type or the release, step 3 back to step 2 (the port is released and the frame is read again). The type picker lists each hardware type with the battery pack recorded
for it ("name - 10,000 mAh battery pack") in the option text alone: no sentence sits under the picker to
explain it (a hint saying each type records its pack was removed, on the Reset page too). Hidden regions the script fills: the status line (read aloud, drawn
only while it is not redundant), the "Details for support" disclosure (the technical terminal, shown only
after a failure at step 3) and the finished panel. A missing or invalid device address shows the `pair-alert`
error box at the top of the card, keeps every control disabled and does not load the script. With scripts
blocked a `noscript` notice in error ink says the flow needs JavaScript and lists the three steps (title and
what each asks) as text; the first step is drawn, disabled. Nothing sits below the card: the page has no list
of prepared frames and no empty-state sentence (the list was removed); a frame's label is reached only from the
finished panel's "Print the label" link. The picker and the steps are functions (`picker_html`, `type_step_html`, `facts_html`,
`check_actions_html`) the Reset page reuses. The page alone is sent with
`Permissions-Policy: geolocation=(), serial=(self)`.

The script moves the steps from the page state: step 1 until Continue is pressed (and while the release
loads, or cannot), step 2 until the chip is read, step 3 once the chip's address and the server's verdict
are in. A failure or refusal at step 3 titles its alert "Not prepared" (bold, then the explanation) and shows
Try again; the badge of the step turns to the error tint. A write, verification or registration
that fails shows the same alert. A browser with no Web Serial gets a bold "This browser cannot reach a USB
port." title and the explanation sentence under it, every control disabled and nothing written. The finished
panel is headed "Frame ready" with a check badge, then a `dl.prepare-facts` of two rows: Battery (the
recorded pack, hidden when there is none, as on the Reset page) and First contact (an 8px amber dot and
"Waiting", then Enrolled, Seen with the firmware version, Paired, the dot green once seen or paired) that the
script polls every five seconds for about ten minutes, then, 16px below, an actions row: a primary "Print the label" link (opens the label page in a new tab) and a secondary
"Prepare the next frame" button, which returns to step 1 with the profile back at Choose… for the next
frame on the same cable (the hardware type and release stay chosen; the address, alert, status, terminal and
finished panel are cleared). A secondary "Open in Fleet" link follows them (also on the Reset a frame page): the script points it at
the frame's own Fleet page (`/fleet?frame=<id>`, from the commit answer's `frame_id`), so the page is never a dead end. A frame with no stored wake interval reads out the deployed cadence with the Default tag ("30 s" when it is under a minute) instead of a dash.

**Progress of a write.** From the first byte written to the registration, step 3 shows only the progress block
(`#prepare-progress-block`, in the Prepare and Reset steps alike) and the rest of the step gives way to it: a stage
line (a dot, the stage in words such as "Writing: application", the share written on the right), one native
`progress` bar, a sentence under it (keep the tab in front and the cable plugged in; why a region is written again;
what verifying, registering and restarting do) and the stage list, an `ol` with one `li` per stage (the connection, the
six written regions with their sizes, the verification, the registration, the restart) carrying `data-stage` and
`data-stage-state` (`done`, `current`, `failed`, `later`) with a dot and a word. The bar rises with the bytes written over every
region (the application image is nearly all of them), never moves back, and stays full through the verification, the
registration and the restart. The stage line is for the eye; the status line (`aria-live`, then visually hidden) says
each stage once and names the bar, on a stage change only, never once per block written. The block shows these states
in order: idle (hidden), erase, write, write again (a region whose digest differed; the bar does not move back),
verify, register, restart, and failed.

The failed state keeps the block on screen: the bar stops where it was (not reset, not completed) and turns to the
error colour, the progress block carries `data-failed`, and the stage that failed is marked on the stage line and in the
list (`data-stage-state="failed"`) with the error icon and the word "Failed" in place of its dot, so the failure never
rests on colour alone; the stages before it stay done and the ones after it stay waiting. A write that fails names the
region that was being written, a digest that stays wrong marks the verification (bar full) and a frame written but
refused at registration marks the registration (bar full). The alert under the list names the region by its short
technical name (`app`, `bootloader`, `partition_table`) and keeps its Not prepared / Not reset title. The error text
keeps at least 4.5:1 against the card or the Console row in both themes. The block stays until a new run starts (Try
again, Back, a new type or release), which hides it and clears the bar, the stage line, the list and the marks. Below
960px the list is plain rows and the stage line wraps; frame preparation is desktop only, so widths under 960px are only
kept free of horizontal overflow.

**Self-test step** (`prepare_page.selftest_step_html()`, the fourth `li.prepare-step`, `data-prepare-step="selftest"`, built once for the
Prepare and the Factory reset pages). After the frame is written and registered, the frame prints a self-test when it restarts and
this step shows it. It sits in the step list above the finished panel, so a failed result is never under a "Frame ready" panel; the
panel appears when the step ends, is skipped or is confirmed. The markup is inert: the step starts `later` with no state
attribute, and a script shows it (`data-step-state`, `aria-current`) and sets `data-selftest-state` on it:
`waiting`, `running`, `passed`, `failed`, `not_reported`, `lost` or `skipped`. Each of the three check rows (Wi-Fi, Battery, Display,
`div.prepare-check[data-check]` in a `dl.prepare-checks`) carries `data-verdict` (`pending`, `ok`, `failed`, `confirmed` or `unknown`), a name with a
line of detail under it (the network count and strongest signal, never a name; the voltage; the display's word and, when it failed,
its reason) and, at the right, an icon and a word. Colour is never the only carrier: pending is a clock, ok a check, failed a cross,
unknown an info circle, and every one has its word. The battery verdict reads "voltage plausible", never "detected" or "connected";
the display has two outcomes, "Answers" and "Does not answer" (plus a reason), the same for every board, and no string names a board.
What each state shows (the script unhides these; the style chooses every look from the two attributes):
- `waiting` / `running`: status line with a clock in the accent colour, a sentence under it (waiting only), the rows (pending or
  already reported), Skip.
- `passed`: status line with a green check, three ok rows, Done (primary).
- `failed`: status line and rows with the failed ones in the error colour and a cross, the alert (`role="alert"`, the error
  tint), Run the self-test again (primary), Continue anyway and Skip (Skip is drawn quiet). A failed self-test is blocking; the frame
  stays registered. Continue anyway asks for each failed check by name: the sentence "Confirm each failed check to continue.", a
  "Confirm: Battery" button in the place under each failed row (`dd[data-confirm-slot]`; once pressed the place empties and the row's
  own status becomes `confirmed`: the word "Confirmed" with a check in the success colour, replacing "Failed"), and Continue (disabled until every failed check is confirmed) with Back. A check that passed asks for nothing.
- `not_reported` (nothing came back): a grey note with an info icon, no rows, no verdict, never an alert and never the error colour.
  It is a status, not an alert: the sentence is true whatever the cause (the frame may have restarted, may not be fully connected,
  or its release may not report a self-test) and says the frame was prepared (or reset) all the same. Run the self-test again
  (primary) and Done (drawn as a secondary button). It is different from a failed check, which names a check that did not pass.
- `lost` (the frame went quiet): the same note with an amber edge and a warning icon, the rows reported so far and the others
  "No result" (unknown: a muted info icon and word, never the success colour), Run the self-test again and Skip.
- `skipped`: the step collapses to one line ("Self-test skipped"). A collapsed step that is not a pass (skipped, no result, lost, or
  a failure that was confirmed) keeps its number in a neutral badge and shows no check; only `passed` collapses to the green check.
The ink of every word reads at 4.5:1 or better and every icon at 3:1 in both themes (the warning icon is mixed toward the text colour
so it holds 3:1 on its amber tint). The Console look from 960px draws the rows as 36px key-value rows on the zebra tint; below it the
rows are plain with hairlines and every button is 44px high. Frame preparation is desktop only, so the widths 320, 390 and 1440px
were checked only to keep the step free of horizontal scroll with long French words wrapping. The Reset page carries the same step; only
the two sentences that say what was just done (no result received, the wrong frame on the cable) say "reset" instead of "prepared".

**Console from 960px:** Prepare a frame is plain steps without the card: no border, fill, shadow or radius, a hairline above
each step, and its markup, ids, order and script are untouched. The step titles use the sub-heading voice (13px
bold uppercase in the text colour); the numbered badge keeps its 28px circle. Buttons, the technical-details summary and the pickers are 30px; the read-only address line is
a 30px box. A touch pointer draws the same boxes and adds only an invisible 44px hit area and 16px field
text. These rules live in the Console sheet only, so the page for a phone is as before.

## Factory reset (`pages/reset_page.py`, route `/fleet/reset`, `style-admin.css`)

An administrator-only console page for giving an already prepared or registered frame a new secret. It is
reached from the Factory reset row of a frame's Tools section (its red "Continue with the USB cable"
button carries the frame's type and address in the URL fragment, so the frame is chosen and the typed-address
confirmation stays) and from the "Reset this frame..." link in the
Prepare page's refusal alert (shown only for a waiting frame, or a registered frame of the chosen type). It
reuses the Prepare page's card, steps, picker, alert, status line, technical details and finished panel (the
same ids, the same script, `data-intent="reset"` on the mount); it also shows one step at a time, with the same badges and the same Continue and Connect the frame buttons; only step 3 differs: "Check, type the
address and reset" holds the Chip / Type / Address rows (the address read from the chip), the frame to reset (when the link
carried an address, a read-only `output`), a quiet grey `reset-notice` card, not a red alarm (title "It starts over from
scratch", three dotted lines: a new secret, settings forgotten with the network, leaves its owner's account and is paired
again from a phone), the one text field (the chip's address typed back to confirm, empty, no autofill hints, off until a
chip is read; its help line gives way to a green "This address matches the frame." check line when it matches) and
one primary "Reset this frame" button that stays disabled until the typed text equals the chip's address (case, spaces,
colons and hyphens ignored). The red tone stays for the refusal ("Not reset"). Step 2 says to unplug the frames in service
first. The type, release and expected address travel in the link's URL fragment, are read once and removed
from the address bar; a chip whose address differs is refused before the server is asked. A failure or refusal is titled "Not reset" and offers Try again only. The finished panel
says "Frame reset" (it carries no sentence about the network: the notice above the button already says the frame leaves its owner's account); the pack row stays hidden. The finished panel of Prepare a frame carries no network sentence either, only the First contact line. The page
is sent with the same `Permissions-Policy: geolocation=(), serial=(self)` as Prepare a frame.

## Frame label (`pages/prepare_label_page.py`, route `/fleet/prepare/label/<label id>`, `style-c-console.css`)

An administrator-only console page the person prints and sticks on a prepared frame. On screen: the
title "Frame label", one purpose line, one hint sentence (use the browser's print command; no secret and
no pairing code is on it; the frame's MAC address is) and the label at its real size on a sheet. No script, no form, no download.
The label is a 62 mm by 29 mm box with a 2 mm margin (`--label-width`, `--label-height`,
`--label-margin`, `--label-qr` on `.prepare-label`, the one place the size is set; the `@page
prepare-label` size repeats it because `@page` cannot read a variable and a browser test compares the
printed page with the variables). Left: the QR (19 mm, to the Add a frame page). Right: the SkyPane name,
the hardware type's name, a short "Scan to add this frame" line and the frame's MAC address (upper-case, colons, mono
5.5 pt). A 0.2 mm dashed black frame at the label's edge is the line to cut along (it prints; it is part of the 62 mm by 29 mm box). Under the QR: the short printed
address of the frame-data page (the public origin without its scheme plus `/frame-data`, 6 pt, one line,
sized for hosts of about 35 characters), then the random label id in mono 5.5 pt. It is black on white in
every theme (that is what is printed), type sizes in pt. In print only the label stays (navigation, header,
page header, hint and toasts are removed, not hidden, so the document is one page). No public origin
configured: a plain notice, status 503, no label. French uses "cadre" and "Scannez pour ajouter ce cadre".

**Console from 960px:** the label page is flat on screen: the hint and the label sit on the page colour with no card, shadow or
radius above 6px; the label itself stays black on white. Every rule of the Console sheet is a screen rule, so the
printed label (size, margin, QR, type sizes, only the label on the page) is unchanged; a browser test compares the
computed styles of the printed page with the Console sheets on and off.

## Sign-in, Credits and error pages

- `login_shell` (`ui/shell.py`) is a separate minimal document with no nav: a glass card whose mark
  sits at the start of the heading line, one Sign in button, then **one small muted centred
  first-visit line** (caption size, secondary ink, plain card only), then Credits. A real error
  state, sign-in cancelled returns 303. A page restored after the session ended shows the translated
  "session expired" toast (`session-guard.js`) and redirects to `/login?next=...&expired=1`. A refused
  pairing code is kept 2 minutes in the `sp_pair_code` cookie for one showing (`pair_code_cookie.py`).
- Credits (`credits_page.py`): reachable from Account's About group and from sign-in; signed in, the page
  is drawn with no navigation at all (`page_shell(bare=True)`: no sidebar, tab bar, Console link or frame
  button) and a chevron "Back to Account" link above the title; anonymous, "Back to sign in" at the bottom.
- **404:** an "empty frame" drawn inline (an SVG in the page ink, decorative, 260px at most) over one
  muted caption ("Nothing hangs on this wall.") on a panel, the same for every caller; status stays
  404 and the back link goes to the frame home, Account or sign-in as the caller needs. 403 and 500
  keep one line and a one-row glass `.error-actions` group.

## Wizard code page (`pages/welcome_code_page.py`, route `/welcome/code`, `style.css`)

- Step 4 of the getting-started wizard, after "Your email", in the same `wizard_shell` document:
  title "Your code", one muted line "Sent to <address>.", then one `.wizard-card`.
- The card: a decorative envelope (inline SVG, 112 by 72, a fixed light-sky body, a grey flap line
  and a graphite pill of six white dots; the same colours in Light and Dark), the "6-digit code"
  field (`.wizard-code__input`: centred, 22px, letter-spaced digits, error border when
  `aria-invalid`), the primary Continue, then one row of two quiet ink-coloured underlined actions,
  "Send the code again" (a form button drawn as a link) and "Use another address" (a link), each a
  44px target, and the card's usual help footer.
- The error sits under the field in `.field-error`; the typed code is never echoed back.

## Components page (`/components`, administrator)

The living catalogue (`pages/components_page.py`): one section per family in every state,
guarded by tests (see `components.md`). Includes the page-name table, the motion index, the
foreign-frame marker, the scrolling chip row and the short dialog.
It does not render `.page-section`, the fleet tiles (`.fleet-tile`, regular and `compact`), the
`.dot--off` and `.dot--hollow` dots or the result dialog; those are read from the stylesheet and the
pages that use them (`components.md`).

The Console family has its own page, `/components/console` (`pages/components_console.py`), a Console
page in the real Console look with every Console variant; [console.md](console.md#components) lists its samples.

## Opening splash

"Cadre" splash (`splash-boot.js` decides before first paint, `splash.js` plays): once per
browser session, hard cap about 3.2s, real preload progress, no splash without scripts or
session storage, reduced-motion fallback. Navigation inside the session never replays it.
