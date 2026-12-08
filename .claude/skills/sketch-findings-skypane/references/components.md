# Components

The companion's shared interface components. **Rule: new UI uses a catalogue component, or
extends it and its entry on the admin Components page (`/components`,
`companion/pages/components_page.py`).** Never add a second class that does a catalogue
component's job, and never style a bare `<button>`.

Guards: `companion/test_components_page.py` fails when a public helper of the component
modules is neither rendered on that page nor named in its `EXEMPT` table with a reason;
`companion/browser/test_browser_components_page.py` checks every family's geometry and contrast at
360 and 1280px, light and dark, English and French. The page renders each family through
the helper the pages call, in the states that matter (default, selected, disabled, error, long
text, empty, open/closed). It also shows `.page-section` (plain, ok, warn, error), the fleet tiles (`.fleet-tile`: by
status, linking with the Details mark, wide, and `compact` as on the System page) and the
`.dot--off` and `.dot--hollow` dots, each dot beside its word. Only the result dialog (named in
`EXEMPT`) is absent; read it from the page that makes one. The samples wrap: the docked save
bar's message wraps in the catalogue (in a page it is one line with an ellipsis), and a switch
placed straight in a row keeps its width. `companion/browser/test_browser_components_fit.py` checks
both, English and French, at 360 and 1280px. It is linked from the System page footer
(`console/fleet_view.py`). To add a component or state: add the helper, add a family or
state to `CATALOGUE` with French strings in `companion/i18n_fr/components.py`, run the
browser test. Tokens: `tokens-and-theming.md`.

## One contract per family

| Family | Canonical helper | Class and states | Use it when |
|--------|------------------|------------------|-------------|
| Button | `ui.components.button_html`, `icon_button_html`, `icon_link_html` | `.btn` (44px min height, 15px/600, radius 14px) + `--primary` (the page's one main action, graphite/ivory), `--secondary` (every other action, glass), `--ghost` (quiet text action), `--danger` (destructive), `--icon` (44px square); disabled via `disabled` / `aria-disabled` | any action |
| Title with icon action | `ui.components.title_action_html`, `pages/home_title.title_html` | `.title-action`: the page `<h1>` with one quiet icon link; generic title 28px (48px from 700px, 24px below 380px; Home overrides to 32px / 44px); hit area 44px centred on the first line; a long title wraps inside its box | the title names the thing and one quick action belongs to it (Account and Fleet rename links; Home shows the name alone) |
| Switch | `switch_button_html`, `quick_switch_html` + `quick_switch_state_html` (posted switch), `form_switch_html` | `.switch` (`aria-checked`), 52x32 track, 24px knob, on = accent, off = `--color-switch-off`; the button is the 44px target; a native checkbox in `.settings-checkbox` is drawn as the same switch | a two-state setting |
| Segmented control | `ui.segmented.segmented_radios_html`, `segmented_buttons_html`, `segmented_links_html`; chips `ui.filter.filter_bar_html`, `chip_links_html` | one glass track with `--seg-edge`; selected = solid `--seg-selected-bg` pill; 44px segments; label then count on one line; links `.personalisation-nav`, chips `.filter-chip`. `chips_scroll=True` makes the chips separate pills on one line that scrolls sideways on a phone (right edge fades, the current pill opens into view) and wraps from 960px | choosing one of 2-6 options; a longer set of kinds (Editor, Audit) |
| Text field | `ui.components.text_field_html`, `ui.modal.field_error_html` | `.modal__field` label + full-width 44px input + help; error adds `aria-invalid` | any labelled input |
| Search, menus | `ui.filter.controls_html` (with `server_search_html` / `named_search_html`, `sort_menu_html`, `info_menu_html`, `chips_row_html`, `count_line_html`), `search_field_html`, `ui.entity_list.row_menu_html` | the one filter module of Flights and Airlines, a GET form: row 1 is the search field (the remaining width), the sort and the info button, all 44px; row 2 the scrolling chip row with counts; the count line under the form is ONE element, written by `ui.filter.count_line_html(text, template, attrs)` on both pages: a `<p class="filter-count" data-filter-count role="status">` (Airlines passes the template the script rewrites, Flights passes ` data-flights-view` in `attrs`, a trusted literal, so its live swap keeps finding it). `.entity-count` stays the plain row-count caption of entity lists (`ui.entity_list.count_line_html`) and `.filter-bar__count` stays inside `filter_bar_html` for other lists. Sort is a 44px round icon button opening a `<details class="row-menu">` of radio rows; info opens `.filter-info__panel`. Apply is the no-script send | filtering and sorting a list; row actions |
| Groups and rows | `ui.groups.group`, `group_panel`, `row`, `section_label`, `chip_html` | `h2.section-label` (13px; `label_icon` adds a decorative 16px glyph before the text, `.section-label--icon`) over one glass `ul.group` of rows (min 54px, hairline between rows, 32px icon chip, label, detail, value, chevron, trailing control); `group_panel` holds free content; a group never contains a group | every list of settings, facts, entities |
| Cards | `ui.components.stat_tile`, `status_row`, `section_intro_html`; `.page-section` | glass free-content card; `.stat-tile` survives on the Components page only | free content that cannot be rows |
| Tiles | `pages/fleet_tiles.py` (`.fleet-tile`) | equal tiles in a grid, 44px or more, a label row, a headline, one meta line, a "Details" chevron when the tile is a link; the state is spelled out in a visually hidden word, never colour alone; a warning or error tile takes a coloured edge. Frame page: three tiles in a row, 2x2 grid never. System page: `compact` tiles, 2 columns on a phone and 3 from 960px, the chevron at the end of the label row and a one-line muted line with a plain-text `title` | a frame's or the platform's state at a glance, each tile leading to the page that holds the whole story |
| Lists and tables | `ui.entity_list.entity_list_html`, `entity_row_html`, `count_line_html`; `ui.components.data_table` | glass table wrapper (header 12px/600, not uppercase, rows min 56px); the Users and Editor tables sit inside their rounded card: header row tinted with `--color-secondary`, corners follow the card radius (Users clips with `overflow: hidden` and releases the clip while a row menu is open, so the menu is never cut; the Editor cuts the corner cells instead), no rule under the last row; cards or groups below 70rem where the page says so; empty table renders the empty state | entities, tabular data |
| Pills, dots | `ui.components.pill_html(text, tone, extra_class, dot_class, attrs)`, `status_dot`, `battery_charging_pill_html` | neutral pill, tones `ok` / `info` / `warn` (`PILL_TONES`); an optional page hook class and a leading status dot; ok / warn / error / off dots plus `.dot--hollow`, always with a text label. Never hand-build a `banner__pill` | a status or count beside a title |
| Toasts, banners | `toast_html`, `toast_link_action_html`, `toast_post_action_html`, `anomaly_banner`, `frame_notice_markup` | five tones; `.toast--docked` for a persistent state; see Toast and Foreign-frame marker below | an outcome or a standing condition |
| Empty states | `empty_state` (plain, compact), `ui.filter.filter_empty_html` | compact inside a flush card keeps 16px inner padding; search with no match keeps counts at the whole history's | a list with nothing to show |
| Dialogs, sheets | `ui.modal.dialog_html` (with `variant`), `result_dialog_html`, `sections_dialog_html`, `choice_dialog_html`, `trigger_html`; `modal.js` | see Dialogs below | a focused task or a question |
| Save bar | `ui.save_bar.save_bar_html`, `leave_dialog_html` | see Save bar below | unsaved changes |
| Link card | `ui.components.link_card_html` | a card row with glyph, title, subtitle (the More panel's space card): an accent outline and a 12% accent tint over `--glass-solid` (18% on hover), min height 60px, so it reads as a prominent link, not a plain glass row | a prominent link to another area |
| Page header | `ui.components.page_header` | title, optional purpose, action | every page |

## Toast

`ui.components.toast_html`, `companion/flash.py` (`FLASH_TONES`), `static/toast.js`.
- Inverse slab; 28px tone disc with glyph; bold title and muted detail split at ` — `;
  optional action (a real POST form such as Undo, or a link) and a 44px dismiss. Tone is
  never colour alone (glyph + hidden spoken prefix). Role `status` for success / info /
  pending, `alert` for warning / error.
- Auto-hide only success / info (`--motion-toast-dwell` 6s) and pending
  (`--motion-toast-dwell-long` 12s, `data-toast-autohide="long"`); the timer pauses on hover,
  focus and a hidden document. Warning and error never auto-hide.
- Placement: floating regions `.toast-region--flash` and `.toast-region--live` (z-index 40)
  under `@media (scripting: enabled)`: top centre on desktop, above the tab bar and above
  the Save bar on a phone. A floating toast is dismissed by a sideways swipe past 80px or a
  flick (`is-swiping`, `is-returning`, `is-leaving`). Without script a flash is an in-flow banner
  whose dismiss link reloads without `?flash=`.
- Persistent states (health anomaly, update rollback, Home attention) use `.toast--docked`:
  glass, in flow, no dismiss, no timer.
- Live failures (quick switch, expired session) are cloned from a `<template>` into the live
  region (`session-guard.js`, `ui/shell.py`). The Users Active switch answers with an
  `X-Quick-Switch-Result` header and a toast.

## Console variants (from 960px)

Components that look different inside the Console (`dashboard-shell--console`, `style-console.css`);
the base entry above stays the contract everywhere else. Each later Console plan adds its entry.

- **Toasts:** flat (no shadow, 6px radius via `--console-radius`, no blur) and offset from the
  176px sidebar column (`left: var(--console-sidebar-w)`), not from the personal sidebar. The
  toast regions sit outside the shell, so their rules are written under
  `html:has(.dashboard-shell.dashboard-shell--console)`. A personal page keeps the floating toast.
- **Key-value rows:** a row's label may lead with `.console-row-icon`, a 14px decorative icon built by
  `ui.console_only.row_icon_html` from an existing sprite symbol (never a new one), `aria-hidden` so the label
  stays the accessible name. Person rows use `icon-person`; Diagnostics rows use the closest symbol (Last report
  `icon-nav-history`, Last restart `icon-refresh`, Memory `icon-server`, Wi-Fi `icon-radio`, Failed wakes
  `icon-warning`, Screen `icon-device`, the single Diagnostics row `icon-info`). An action row (Add a co-manager,
  Reassign, Retire, Pair frame, Re-activate) never gets one.
- **Tiles as rows:** the Fleet State and Settings tiles become one hairline row each (icon and label, value
  and muted line, Details link); the tone dot is decorative and the value's words carry the state. The System
  view's tiles are unchanged here.
- **Back link:** `.console-back`, built by `ui.console_only.back_link_html`: a 28px "Fleet" link with a 16px
  chevron at the top of a frame screen, displayed only from 960 to 1199px under the Console scope; elsewhere its
  `hidden` attribute keeps it out of layout and out of the accessibility tree. Between those widths it replaces
  the phone's `.fleet-switch` chips.
- **Wizard:** the progress (`.console-wizard__progress`, built by `ui.console_only.wizard_progress_html`) is a
  count in words ("Step 3 of 4"), then one bar and label per step; steps before the current one carry
  `data-step="done"`, the current one `aria-current="step"` (semi-bold, text colour), and the bars of done and
  current steps are drawn in the accent colour, the others in `--console-line`. The words are the cue that does
  not rely on colour. A full wizard step adds `.console-wizard__panel` (the step's heading and one line of content
  between two hairlines) and `.console-wizard__actions` (right-aligned, Back as a secondary and Continue or
  Finish as a primary button, 28px, each with the invisible 44px hit area under a touch pointer). The pending
  Fleet screen uses the progress alone, with no actions. The interactive four-state sample lives on the Console
  components page; its Back, Continue and Finish are in-page links and the sample has no step logic, which comes
  with the screens that own the steps.
- **Console components page:** `/components/console` (`pages/components_console.py`, administrator only, linked
  from the System view next to the Components link, not in the navigation) shows each Console variant above in
  the real Console look: a sidebar item (current and not), key-value rows with their icon and an action row
  without one, list rows, a 32px table, details rows (closed and open), the back link (made visible for the
  sample), the Editor thumbnail, dashed empty frame, dimmed inherited picture and dashed add slot, a flat toast
  and the four wizard states. It is separate from the companion catalogue (`/components`), which keeps the shared
  look. The page is itself a Console page, so a sample carries no scope class; `.console-sample` only spaces it.
  A new Console variant adds a sample there, in English and French, and the sweep
  (`companion/browser/test_browser_console_sweep.py`) covers the page like every other Console route.
- **Console-only elements:** every element that exists only on the Console desktop carries `data-console-only`
  and `hidden`; the Console sheet shows it with a `display` rule under its scope (an author `display` beats the
  user-agent `[hidden]` rule), so a phone and a personal page render as if it were absent, and the phone
  instrument (`test-support/console_phone_snapshot.py`) leaves these subtrees out of its walk.
- **Stacks of controls:** the Fleet list body, the list head, the frame's sections and the step panel are
  isolated stacks: everything that is not a control passes a tap through, controls take it, and each control's
  invisible 44px extension sits under its neighbours' drawn boxes.
- **Lists and tables:** no card, no corners and no fill. A list row is 34px (`--console-row-h`), a table row is 32px
  (`--console-table-row-h`) with a hairline under it, and a table header is plain (no tint). The Users list and the
  Editor table use these; a row's tint is only for a selected or opened row.
- **Filter bar and chips:** the search field and the chips are 28px; the search field carries the stronger
  `--console-line-strong` edge, a chip is a 28px label with a 22px box, and the scrolling chip strip keeps its
  strong edge.
- **Row menu:** a 28px trigger, a flat panel (no shadow or blur) with 28px items and the danger entry kept.
- **Editor thumbnail and dashed slot:** a 44x26 picture on the tint (`object-fit: contain`) before an airline's
  name, and a dashed 44x26 slot where a type can take a picture; a type row without its own picture keeps the
  dimmed inherited picture. The airline's lead thumbnail is Console-only markup and decorative.
- **Details list:** `.system-list` (`pages/system_list.py`), native `details` and `summary` with no script. A row
  is one 34px `summary` (`--console-row-h`) under a hairline: a 14px decorative icon (`aria-hidden`), the name
  (semi-bold), the state in words with a 6px status dot, the headline, and a chevron (`::before`) that turns when the
  row opens, so the accessible name is the words. A click, Enter or Space toggles it and the focus ring is the
  global one. A block that needs attention (warn or error) is `open` on first view. The body is the existing card
  drawn as plain rows, without the card's `id` (`system_cards.without_card_id`) so the page keeps unique ids; a
  topic with several cards drops each card's id. The list is Console-only markup (`data-console-only hidden`)
  shown only by the Console sheet from 960px, where it replaces the tiles and the topic groups; a phone keeps those.
  A row with no card is a summary-only `div` with no marker. A touch pointer adds the 44px extension (`::after`,
  z-index -1) in an isolated stack, the drawn row staying 34px.
- **Segmented switch, Battery:** the Percentage and Voltage switch is a 28px track (2px padding) of 24px choices
  with a 4px radius and a 44px extension under a touch pointer, like the theme switch.
- **Plain steps:** Prepare a frame's card loses its border, fill, shadow and radius and the steps are separated by
  a hairline; step titles use the sub-heading voice. The markup and the script are untouched.
- **Release surfaces:** a frame's Versions page, the fleet release policy page (rollout bar, policy rows, promote
  panel, paused releases, frames in error) and Releases use the existing classes and no new markup. Cards
  (`.update-cta`, `.update-hist__list`, `.update-confirm`, `.promote .group--panel`) are sections between two hairlines
  with no fill, shadow or corner, except the rollout card, which keeps its 2px outline in the colour of its state; a version is one 34px row with its chips and a quiet text action; the policy
  groups share the key-value row rules of the frame page. Buttons, the Releases type chooser and the policy
  page's type strip are 28px, and the promote version keeps its large mono size. The rollout segments, the chips, the dots and the button colours are the base ones, so a
  state is still read from its words and its colour, never the colour alone. An isolated stack gives the controls
  their invisible 44px hit area under a coarse pointer.
- **Touch rule for rows:** the same drawing for every pointer. Under a coarse pointer a row's controls get an
  invisible 44px hit area (`::after` with `inset: calc((100% - var(--console-hit)) / 2) ...`) in an isolated
  stack: non-controls pass a tap through, controls take it, and each extension sits under its neighbours' drawn
  boxes. Fields keep the transparent-border recipe with 16px text.

## Foreign-frame marker

`ui.components.frame_notice_markup(email, href)`, shown by `ui.shell.frame_notice_html` only to an
administrator on a personal page of a frame they neither own nor co-manage. One strong slab,
not a toast: graphite in Light and ivory in Dark, a 3px amber edge, an eye glyph, 16px text
("You are viewing **owner@example.org**'s frame", the address in bold, wrapping whole and never
ellipsised) and an inverse 44px "Back to Fleet" button with a back chevron, centred. It bleeds to
the page padding and is sticky under the status bar. On desktop its button stays clear of the
floating frame button (which turns opaque over the slab); on the full-bleed Location page it spans
the width itself and starts below the floating app bar. The owner address is escaped; a user or
co-manager never receives it. Test: `test_browser_admin_personal_scope.py`.

## Dialogs and sheets

`ui.modal.dialog_html` renders a `<dialog class="modal">` opened by `modal.js` from a trigger.
- Opaque surface over a dimmed page, not glass. On a phone a bottom sheet with 28px top
  radius and a grabber; the dialog container draws no focus ring (its controls do).
- **Keyboard lift:** every open `dialog.modal` follows the on-screen keyboard. `modal.js` reads
  `visualViewport` and sets `--keyboard-inset` on the dialog (only past 80px, so browser chrome is
  not mistaken for a keyboard); the phone sheet rule anchors to it
  (`inset: auto 0 var(--keyboard-inset, 0px)` and a matching `max-height`) and the focused field
  is scrolled into view. Every sheet with a field gets it: invite a user, add a frame, reassign a
  frame, add a co-manager (Fleet), quiet hours, rename an airline. A new sheet with a
  field inherits it; a rule that sets its own `max-height` must keep the inset.
- **Compact variant** (`dialog_html(variant="compact" | "compact-top")`): for short questions. The
  title alone in the head (no close cross, no subtitle), 14px between every block, the two buttons
  in one row with the dismiss first, a 44px grabber on a phone. "compact-top" sits in the upper
  part of a wide screen. The modifier is on that dialog only; every other dialog keeps its own
  spacing. Used by the Users invite (address field, one Administrator checkbox, Cancel and Invite)
  and the role and delete confirmations (even margins, one sentence, no subtitle).
- **Confirmation dialogs** (Retire, Re-activate, Reassign, Leave this frame, Remove this frame,
  Delete user): the title is the one question, the body is one sentence, and any further detail sits
  behind `ui.modal.more_html` (a closed native `<details class="modal__more">` whose summary "More
  detail" / "Plus de détails" is a 44px row with a chevron that turns when it opens; no motion).
  The confirm button names the action (Retire, Delete user, ...) in the danger style, the safe
  button keeps the default focus, and there are exactly two actions. There is no typed-name
  confirmation and none is added. The destructive step of removing a person from a frame's access
  is not a dialog: Remove is a plain inline action on the person's row, and only Remove this frame
  and Leave this frame use these confirmations.
- **Result dialog** (`result_dialog_html`): an open outcome dialog the server renders after a post
  (the Users invitation: a one-time link with Copy and Done, or a failure with Try again). `once`
  makes `modal.js` remove it when closed and `data-modal-return` puts the list address back, so a
  reload never posts again. The response is never cached and sends no referrer.
- **Question dialog** (`choice_dialog_html`): see below.
- There is no access sheet any more: the personal side's access list is an inline group on Frame
  settings (see `page-patterns.md`). The Fleet page keeps its own Access section and its Add dialog.
- `choice_dialog_html`: a question as the title, one sentence, a primary and a secondary answer
  of equal width and 48px height (one row from 700px, stacked below) and a close cross at the top
  right whose accessible name is the "stay" wording. The cross takes the first focus so Enter never
  confirms; Escape closes it like the cross. It has no opener link (a script opens it) and the
  bar behind it is hidden while it is open.
- A dialog closed by pointer or touch returns focus without the keyboard ring; closed by
  keyboard it keeps it.
- The Flights picture dialog is one opaque card (picture, caption, secondary Close),
  never a bare image with floating controls.

## Save bar and unsaved changes

One producer, `ui.save_bar.save_bar_html`: a floating bar (message, Cancel, Save), one CSS
block `.dirty-bar`, one script `static/dirty-state.js`. Every page with something to save
uses it (settings, Fleet settings, Location, the Style form pages).
- Tracked mode (`form_id` of a `data-dirty-form` form): rendered with `data-dirty-wait`;
  with script the stylesheet keeps it out of the first paint and `dirty-state.js` shows it
  when a field differs; without script it is a plain, always visible Save
  (`data-static-save-fallback`). Cancel is a native `type="reset"`; focus returns to the
  last changed control. Message: "Unsaved changes", or "Unsaved changes:" plus the changed
  areas when several differ.
- Page mode (`cancel_href`): Cancel is a link back, the message is the page title; always
  shown, or `reveal_on_change`, or `shown` for a redraw with a refused value.
- `inline=True`: on a phone the two buttons of the card that holds the bar (the Location sheet);
  the message is read aloud only.
- Leave guard: `page_shell` renders `leave_dialog_html()` (`LEAVE_DIALOG_ID = "unsaved-changes"`)
  once on any page with a bar: "Leave without saving?", "Your changes are not saved yet.", two
  equal answers "Save and leave" (primary) and "Leave without saving", and a cross named "Stay
  here" (French: "Quitter sans enregistrer ?", "Enregistrer et quitter", "Quitter sans
  enregistrer"). Any in-app link, including the bottom tab bar, opens it while something is
  unsaved. "Save and leave" lands on a destination listed in `return_routes`, otherwise it saves
  and stays. Style also asks before leaving a sub-tab with an unsaved layout.

## App bar, frame menu

- Phone app bar: transparent over the sky (no fill, no border, no blur), padded by `--safe-top`
  (+ `--app-bar-drop` in an iPhone Home Screen app), brand left, frame button right.
  Desktop collapses `.site-header` to the frame button.
- Frame menu (`companion/frame_menu.py`, native `details.frame-menu`): personal pages only. A glass
  button naming the frame in view (top bar on a phone, top right of the content on desktop)
  opening a popover (300px wide, rows 52px) with one row per frame and an "Add a frame" row. Rows
  are plain links; `modal.js` adds Escape, outside tap and focus return. The Console has no frame
  menu: its frames are chosen in the Fleet list. Test: `companion/browser/test_browser_frame_menu.py`.

## Rules that hold across families

- Motion is opacity and translate only on at most a screenful of blocks (see `motion.md`).
- Selected is a solid pill, >= 3:1 against its track; the track always shows an edge in both
  themes. Chip rows never scroll sideways with a cut-off label (link chips wrap, short rows
  shrink their labels).
- Every control is a 44px target; a field inside `.modal__field` runs the full card width.
- A destructive action is `.btn--danger`; the one main action `.btn--primary`; the rest
  `.btn--secondary`.
- A one-line list row centres its status dot on the title; a row with a second line keeps the
  dot on the title's line.
- Colours come from tokens; the `--seg-*` tokens are the only place the segmented look changes.
- Icon-only controls (rename pencil, leave door, personal view, copy, the round
  check on a suggestion, Show all of France) are 44px targets with an `aria-label` that names the
  action and the thing ("Frame settings: Kitchen") plus a tooltip; their drawn glyph may be smaller.
- A destructive action never sits beside a primary action without a gap; a pair of answers has
  equal widths.
- Focus ring: the global 2px ring at 2px offset around the element's own box. A tap target
  taller than its text uses an `::after` reaching past the box (never padding plus negative
  margin) so the ring stays tight. An icon-only button (the `.copy-btn`, 22px box) draws its
  44px hit area with `::before`.
- Location search results end in one status row (`.place-results__status`: spinner while the
  geocoder has not answered, then "No place found" or a failure line). On a phone the
  nearest-airport offer is one 44px button over the map, not a card in the sheet.

## Legacy still in the code (do not copy)

A bare `button { height: 30px }` and `button[type="submit"]` accent fill remain as a base
that `.btn` overrides. Some pages still render raw buttons (`airlines_page.py`,
`co_managers_card.py`, `pair_frame_page.py`, `update_page.py`) and
legacy class names (`.runway-card` for the Style look picker, `.mobile-nav__link` for the
More Account row). New code uses `.btn` and the helpers above.
