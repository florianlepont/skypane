# Phase 79: Flat Console (Sidebar Layout) - Research

**Researched:** 2026-12-06
**Domain:** Scoped CSS restyle of a server-rendered stdlib web app (Python string templates, hand-written CSS, no build step)
**Confidence:** HIGH for scope hook, selector inventory, guards and test design (all read in this session); MEDIUM for French fit at 176px and coarse-pointer emulation (measured or reasoned, not run in a browser)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Direction "A. Sidebar"; the top-bar variant is not built. Mockups: the owner's design canvas (Main, Dark, flat.css).
- **D-02:** Sidebar about 176px, text 13px, items 28px, no frosted glass, no floating panel. Current item = plain tint + semi-bold. Small two-segment space switch "My frames | Console" on top; Account and Sign out at the bottom; page names unchanged.
- **D-03:** Type scale in the Console: page title 18px, section headings 13px semi-bold, body 13px, secondary and captions 12px.
- **D-04:** No cards or tiles in the Console. Frame page State, Settings and Access become sections of rows (label, value, optional link) with hairlines. Lists are flat rows of about 34px; wide tables use 32px rows and a plain header, no card, no tinted header.
- **D-05:** No shadow, no blur, radius at most 6px, controls 28px high on desktop.
- **D-06:** Colours from the mockup's flat.css, mapped onto existing tokens wherever one fits. Light: sidebar #F1F3F6 on white. Dark: sidebar #12151D on #161A24. Same hairline, tint, text and ok/warn/error tokens as the mockup.
- **D-07:** Fleet list at 1200px and up keeps its list-beside-pane structure with a 320px list column.
- **D-08:** Every new rule is scoped to the Console, never to a shared selector alone. Proof that personal pages and phone are unchanged: served CSS comparison and the existing browser tests.
- **D-09:** Compact sizes apply only inside the Console, on desktop (`pointer: fine`, from 960px). Under `(any-pointer: coarse)` or `(pointer: coarse)` the compact visual is drawn but a 44px hit area is kept.
- **D-10:** No deploy and no deploy workflow trigger; the owner deploys by hand. A styling-only change leaves the frame's poll responses untouched.

### Claude's Discretion (proposed, checked at plan time)
- **D-11:** The Console scope is a modifier class on the existing shell element (`dashboard-shell--console`, next to `--bare`), set by `page_shell()` when the active page belongs to the Console space. No body class. Console-only rules sit in a new Console stylesheet block (or file) under that class and inside `@media (min-width: 960px)`.
- **D-12:** Tokens: Console-scoped custom properties declared on `.dashboard-shell--console`, each mapped to an existing token where one fits; a token that is new or changed also goes into `companion/testdata/design_system_tokens.json`.
- **D-13:** Six small draft PRs, one concern each, in the owner's order: (1) Console tokens and type scale; (2) sidebar and shell; (3) Fleet frame rows and key-value sections; (4) tables (Users, Editor, Activity); (5) System and remaining Console pages; (6) skill references, drift manifest, Components catalogue. Research may reorder.
- **D-14:** Files owned by other phases are not touched: `companion/console/prepare*.py`, `flash.py` and the frame-preparation static files (Phase 74), and the update-policy UI (Phase 73). Where a Console page they edit needs flat styling, the style goes in CSS only and any conflict is flagged, not overwritten.

### Deferred Ideas (OUT OF SCOPE)
- Top-bar variant, Phone and Topbar boards (not wanted).
- Any change to the personal space or the phone layout.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CON-01 | Console tokens and type scale from 960px, scoped; personal and phone serve the same CSS | Scope hook (Q1), token remap strategy, new `style-console.css` linked on Console routes only, scope-proof tests (Q3) |
| CON-02 | 176px sidebar, 28px items, space switch, Account and Sign out at bottom, one Primary navigation landmark | Sidebar rule inventory (Q2), CSS-only layout path, French fit numbers (Q5), landmark tests (Q7) |
| CON-03 | Fleet frame page and lists/tables use hairline rows and key-value sections; Fleet list 320px from 1200px | Selector inventory for tiles/blocks/tables with file and line ranges (Q2), 960-1199 and 1200 pitfalls (Q6) |
| CON-04 | 44px hit area on touch/coarse, contrast 4.5:1 both themes, skill refs, drift manifest, catalogue match | Hit-area pattern, contrast numbers, manifest design (Q4), validation map (Q7) |
</phase_requirements>

## Summary

The Console space is already identified in code: `current_space(active)` in `companion/ui/nav.py` returns `CONSOLE_SPACE` for the slugs of Fleet, Users, Editor (`airlines/manage`), Activity, the System entry, plus the folded `device` and `update` slugs, and it already drives which sidebar and tab bar render. `page_shell()` renders `<div class="dashboard-shell{shell_modifier}">`, and the only modifier today is `--bare`. Adding `--console` is a one-expression change via a small helper (page_shell is at 78 of 80 allowed code lines, so the logic must live in a helper). Personal pages, phone pages of the personal space, plain users and error pages (empty `active`) never get the class, so the personal HTML stays byte-identical.

The strongest guarantee that personal pages and the phone serve "the same CSS rules" is structural: put every new rule in ONE new sheet, `companion/static/style-console.css`, link it only from Console routes (appended last in link order), and edit no existing sheet. Then no personal route links it and no personal DOM carries the scope class, so no new rule can match. Every rule in the new sheet starts with `.dashboard-shell--console` (or the three sanctioned theme and background prefixes) and every non-custom-property declaration sits in `@media (min-width: 960px)` or wider; a parser-based test enforces both.

Highest-leverage technique: re-declare existing design tokens (`--font-body-size`, `--radius-card`, `--shadow-glass`, `--glass-*`, `--color-secondary`, `--color-border`, ...) on `.dashboard-shell--console` inside the 960px media block. Shared components (`.group`, `.row__*`, `.btn`, `.section-label`, `h1`) read those tokens, so they flatten without per-selector overrides; structural rules (sidebar, tiles to rows, tables, 1200px split) are then a small set of targeted overrides. Four colours of the mockup have no existing token (page, line, tint, sidebar-dark) and become new `--console-*` tokens plus a `console` section in the drift manifest. Key risks: the glass `@supports` block sets `backdrop-filter` on `.dashboard-sidebar`/`.group`, three hard-coded `240px` offsets (dirty bar, toast region, fleet dirty bar) must be re-offset for 176px, French "Mes cadres" does not fit a 77px segment with a check glyph, many existing 1280px browser tests assert the old 44px/glass/22px-radius Console shape and must be re-pointed, and `input` base `min-height: 44px` plus iOS focus-zoom below 16px.

**Primary recommendation:** Add `dashboard-shell--console` through a `_shell_modifier(active, bare)` helper in `companion/ui/shell.py`, create `companion/static/style-console.css` (registered last in `AREA_STYLE_NAMES` and in the `_EXACT` family of every Console route), declare Console tokens by remapping existing tokens on the scope inside `@media (min-width: 960px)`, and ship six PRs each with its own tests, reference edits and manifest additions.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Deciding a page is Console | API / Backend (`ui/nav.py` `current_space`, `ui/shell.py`) | - | Space follows the page slug and the server-side principal, never the request; client cannot choose it |
| Console look (tokens, sidebar, rows) | CDN / Static (`style-console.css`) | Browser (media queries, `any-pointer`) | Pure CSS; no markup change needed for PR 1-2 |
| 960px/1200px layout switch | Browser (media queries) | - | Existing `min-width: 960px` and `1200px` breakpoints |
| 44px hit area on touch | Browser (`@media (any-pointer: coarse)` pseudo-elements) | - | Capability of the device, not the server |
| Dark/light token plumbing | CDN / Static | API (`data-ui-theme` rendered on `<html>`) | `ui_theme_from_cookie` sets the attribute; CSS keys off it |
| Proof of no personal change | Test suite (in-process render + served-CSS parse) | Browser tests | Behaviour over source text (G11 guard) |

## Standard Stack

No external package is installed or added. Everything is stdlib Python, hand-written CSS and the existing test stack (pytest, pytest-playwright, `companion_markup.css_rules`). [VERIFIED: CLAUDE.md "Technology Stack": "stdlib + Pillow + requests only"; "no build step" in `companion/static/style.css` header]

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| (none new) | - | - | Phase is CSS plus a three-line Python change |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New `style-console.css` | Append Console block to `style-admin.css` | `style-admin.css` is linked by `/account` and `/pair-frame`, `/frame-settings`, `/credits` (personal pages): edits there change personal served CSS and fail the "same CSS" criterion; also `/airlines/manage` does not link it |
| New `style-console.css` | Grow `style-c-console.css` | Linked by `/display` and `/account` (families admin, display, place); same objection |
| Token remap on the scope | Per-selector overrides everywhere | Remap reuses the shared components and shrinks the sheet; per-selector overrides need many (0,2,x) rules |

**Installation:** none.

## Package Legitimacy Audit

No external packages are installed in this phase. **Packages removed due to [SLOP] verdict:** none. **Packages flagged [SUS]:** none.

## Q1. Which pages are the Console, and how `page_shell()` knows

**Rule in code.** `current_space(active)` [VERIFIED: companion/ui/nav.py:129-144]:
```
    if is_user_principal():
        return None
    if active in _CONSOLE_SLUGS:
        return CONSOLE_SPACE
    ...
    if (active != ACCOUNT_NAV_SLUG and is_admin_principal()
            and not _personal_routes(_PERSONAL_PAGES)):
        return CONSOLE_SPACE
    return PERSONAL_SPACE
```
with `_FLEET_FOLDED_SLUGS = frozenset(("device", "update"))` and `_CONSOLE_SLUGS = _FLEET_FOLDED_SLUGS | frozenset(nav_slug(path) for _key, path, _label in console_routes.CONSOLE_NAV_ENTRIES)` [VERIFIED: companion/ui/nav.py:113-116]. `CONSOLE_NAV_ENTRIES` is fleet `/fleet`, users `/users`, editor `AIRLINE_EDITOR_ROUTE` (`/airlines/manage`), audit `/audit`, releases `/update`, system `/fleet?view=system` [VERIFIED: companion/console/routes.py:67-74, ui/base.py:111].

**Hook.** Today: `"shell_modifier": " dashboard-shell--bare" if bare else "",` [VERIFIED: companion/ui/shell.py:642]. `current_space`, `CONSOLE_SPACE` are already imported there (nav import block, shell.py:77-99). `page_shell` is 78 of 80 allowed code lines (`scripts/check_function_size.py report companion`), so add a helper and keep the dict entry a single call:
```python
def _shell_modifier(active, bare):
    """The shell element's modifier class: bare pages carry none of the navigation,
    Console pages carry the scope the Console stylesheet is written under."""
    if bare:
        return " dashboard-shell--bare"
    if active and current_space(active) == CONSOLE_SPACE:
        return " dashboard-shell--console"
    return ""
```
`active` truthy is required: `extra_styles` links area sheets only `if active` [VERIFIED: shell.py:632 `page_styles.area_hrefs(prefs.current_request_path()) if active else ()`], so an empty-active error page that the "admin with no frame" rule turns into Console space would carry the class without the sheet.

**Console pages (class set).** For an administrator: `/fleet` (list, frame page, `view=battery`, `view=versions`, `view=system`, Settings/Access/Diagnostics blocks), `/fleet/prepare`, `/fleet/prepare/label/<id>`, `/console/versions` (these three call `_console_page(FLEET_ROUTE, ...)` so `active` is `fleet`) [VERIFIED: console/prepare.py:217-218, console/prepare_label.py:48-49, release_policy.py:212/366 with `card.FLEET_ROUTE = "/fleet"` pages/release_policy_card.py:43], `/users`, `/audit`, `/airlines/manage` (editor, `console_page=True`), `/update` (active `update`), `/device`.
**Not Console** (personal chrome, no class): `/components` (active `components`, so the personal sidebar renders; Open Question 2), `/account`, `/pair-frame`, `/frame-settings`, `/frame-data`, `/credits` (bare), `/update-settings` (OWNER_DEVICE page, software_actions.py:114), every personal page, every plain-user page (`current_space` returns None), login and `login_shell` pages.

**Reused builders shared with personal pages.** [VERIFIED: grep this session]
- `co_managers_card.access_rows_html` is used by Fleet Access (`compact=True`, console/fleet_view.py:185-188) and by personal `pages/frame_settings_page.py` and `account_page.py`.
- `update_settings_page.mode_group_html` ("Install automatically") renders on Fleet Versions (fleet_view.py:297) and on personal `/update-settings`.
- `config_page.render(...)` renders the Style page (personal, `SCOPE_DISPLAY`) and the Fleet Settings block (`SCOPE_DEVICE, embedded=True`, fleet_view.py:219-220).
- `ui.groups.group/row/section_label`, `ui.components.page_header`, `.btn`, dialogs, `.switch` are shared by everything.
- Console-only builders: `health_rows.card_html`, `diag_card`, `fleet_tiles` (also rendered on the Components page), `users_page`, `audit_page`, `release_policy_card`.

**What this means for scoping.** Selecting by ancestor `.dashboard-shell--console` is safe for shared markup: the same builder output inside a personal page has no such ancestor, so a Console rule on `.group`, `.row__label`, `.modal__field > input` or `.btn` cannot match there. Never restyle the shared selector itself, and never edit the shared builders' markup for this phase unless unavoidable (a markup change alters personal HTML and breaks `test_personal_space_parity.py`). Dialogs are descendants of `<main>` so Console rules reach them; toast regions are outside the shell and are reached only by a sibling selector (`.dashboard-shell--console ~ .toast-region--live`). The phone tab bar precedes the shell in the DOM and is out of reach by design.

**The class applies at all widths** (the HTML is the same at 360px), so on a Console phone page the document gains one class and nothing else; every rule is inside `min-width: 960px`, so computed styles below 960px do not change.

## Architecture Patterns

### System Architecture Diagram
```
request (admin, /fleet?frame=..)
   |
   v
route handler --> h._console_page(route, ...) --> layout.page_shell(active="fleet", ...)
                                                     |
              +--------------------------------------+------------------------+
              v                                      v                        v
   page_styles.area_hrefs(path)           _shell_modifier(active, bare)   sidebar_nav / space_switch
   core + comps + areas + "console"       current_space(active)==CONSOLE   (markup unchanged)
              |                                      |
              v                                      v
   <link style.css> ... <link style-console.css>   <div class="dashboard-shell dashboard-shell--console">
                                                     |
   browser: @media (min-width:960px) .dashboard-shell--console { token remap, grid 176px }
                 |-- .dashboard-shell--console .dashboard-sidebar  (flat column, no blur)
                 |-- .dashboard-shell--console .group / .row / .section-label  (via remapped tokens)
                 |-- .dashboard-shell--console .fleet-tile ... (tiles -> rows)
                 |-- .dashboard-shell--console .users-table / .airlines-table / .audit-* (32px rows)
                 '-- @media (any-pointer: coarse) ::after 44px hit areas
   personal page: no scope class, no console sheet link  =>  nothing can match
```

### Recommended Project Structure
```
companion/
  ui/shell.py                       # _shell_modifier helper (one expression change in page_shell)
  page_styles.py                    # "console" appended to Console routes' families
  static_files.py                   # AREA_STYLE_NAMES += ("console",)  (last)
  static/style-console.css          # ALL new rules, nothing else edited
  testdata/design_system_tokens.json# new "console" section
  test_console_scope.py             # in-process render: modifier present/absent
  test_console_stylesheet.py        # parsed rules: scope prefix + media + custom-property rules
  browser/test_browser_console_flat.py  # computed styles at 1280, light/dark, EN/FR, coarse
test-support/companion_app_server.py# duplicate of AREA_STYLE_NAMES list (_AREA_STYLE_ROUTES)
```

### Pattern 1: Token remap on the scope
**What:** inside `@media (min-width: 960px)`, declare on `.dashboard-shell--console` the existing tokens with Console values, so every shared rule that reads them changes inside the scope only.
**Remap candidates** (values from D-02..D-06; each existing token's current value from tokens-and-theming.md and style.css:106-140):

| Existing token | Now | Console | Note |
|---|---|---|---|
| `--font-page-title-size` | clamp 30-34px; 40-44px from 960 (style.css:114, 7080) | 18px | h1 and `.page-title`, `.fleet-list__title` etc. read it (style-admin.css:3020); also set `--tracking-title: -0.01em` |
| `--font-body-size` | 16px | 13px | inputs and buttons use it too, see Pitfall 8 |
| `--font-label-size` | 15px | 13px | `.btn`, `.sidebar-link`, `.row__detail` |
| `--font-caption-size` | 13px | 12px | captions and hints; `.section-label` reads it (style.css:7623) so give `.section-label` `font-size: var(--font-body-size)` for the 13px/600 heading |
| `--font-heading-size`, `--font-card-title-size` | 22px, 17px | 13px | section headings |
| `--radius-control`, `--radius-card`, `--radius-chip`, `--radius-sheet` | 14, 22, 9, 28 | 6, 6, 4, 6 | do NOT remap `--radius-pill`: switches and dots use it |
| `--shadow-glass`, `--shadow-control`, `--shadow-card*` | layered | `none` | `box-shadow: var(--shadow-glass)` accepts `none` |
| `--glass-bg`, `--glass-solid`, `--color-dominant` | translucent / card | `var(--console-page)` | flat fill |
| `--glass-border`, `--glass-hairline`, `--color-border` | | `var(--console-line)` | hairlines |
| `--color-secondary` | #E9EEF5 / #1C222D | `var(--console-tint)` | tables header, switch track, hover |
| `--glass-highlight` | white .9 | `transparent` | |

New tokens (no existing equivalent; computed from the owner mockup values):
`--console-page` #FFFFFF / #161A24, `--console-sidebar` #F1F3F6 / #12151D, `--console-line` #E3E7ED / #262C3B, `--console-tint` #EAEEF3 / #202636. Existing matches: light sidebar equals `--color-canvas` (#F1F3F6); dark sidebar equals `--sky-top` (#12151D); dark page equals `--color-canvas` (#161A24); text, accent, ok, warn, err are identical to existing tokens [VERIFIED: design_system_tokens.json colors.light/dark]. Mockup line, tint differ from `--color-border` (#DAE1EB / #2A3040) and `--color-secondary` (#E9EEF5 / #1C222D), so they cannot reuse them without a visible change.

**Theme plumbing.** The existing theme model is `:root` (light) + `@media (prefers-color-scheme: dark) { :root {...} }` (style.css:324) + explicit `html[data-ui-theme="light"]` (382) and `html[data-ui-theme="dark"]` (436) [VERIFIED]. Mirror it on the scope with three blocks, each declaring only `--console-*`:
```css
.dashboard-shell--console { --console-page: #FFFFFF; ... }                       /* light + default */
@media (prefers-color-scheme: dark) {
  html:not([data-ui-theme="light"]) .dashboard-shell--console { --console-page: #161A24; ... } }
html[data-ui-theme="dark"] .dashboard-shell--console { --console-page: #161A24; ... }
```
(The explicit Light block needs nothing extra: the default already is Light, and `html:not([data-ui-theme="light"])` keeps explicit Light out of the media block.) The three blocks are custom-property-only, may sit outside the 960px media block, and satisfy "colour literal only in `--` declarations" [VERIFIED: test_stylesheet_structure.py `test_no_colour_literal_outside_the_token_definitions`].

### Pattern 2: 44px hit area under a coarse pointer
Existing pattern [VERIFIED: style.css:2631-2655]:
```css
.copy-btn { width: 22px; height: 22px; padding: 0; position: relative; ... }
/* The invisible 44x44 hit area: 22 (visual box) + 11 on each side. */
.copy-btn::before { content: ""; position: absolute; inset: -11px; }
```
and for taller targets "an `::after` reaching past the box (never padding plus negative margin) so the ring stays tight" [CITED: .claude/skills/sketch-findings-skypane/references/components.md "Rules that hold across families"]. No `any-pointer` or `pointer: coarse` query exists anywhere in `companion/static/*.css` today [VERIFIED: grep this session, no output], so this is new. Console form:
```css
@media (min-width: 960px) and (any-pointer: coarse) {
  .dashboard-shell--console .btn,
  .dashboard-shell--console .sidebar-link { position: relative; }
  .dashboard-shell--console .btn::after { content: ""; position: absolute; inset: -8px 0; }   /* 28 + 16 = 44 */
}
```
Stacked, touching rows (sidebar items, 34px list rows, 32px table rows) cannot each grow an overlapping 44px `::after`: the neighbour hit areas overlap and the later DOM box wins. For those, under `(any-pointer: coarse)` restore the 44px pitch (`min-height: 44px` on the row, visual flat) and keep the pseudo-element pattern for stand-alone controls (28px buttons, inputs, icon buttons) that have a gap of 16px or more or sit alone in a row. Test with `elementFromPoint` (Q7).

### Anti-Patterns to Avoid
- **Editing an existing sheet** (even one Console rule in `style-admin.css`): that sheet is linked by personal pages (`/account`, `/pair-frame`, `/frame-settings`, `/credits`), so personal served CSS changes.
- **A body class** (`body.is-console`): changes body attributes on all pages and phone markup; decided against in D-11.
- **Remapping `--radius-pill` or `--space-*`**: switches, dots and layout would change shape.
- **A second declaration of the same selector in one at-rule context**: `test_no_selector_is_declared_in_two_rules_of_one_context` is run over the concatenation of ALL sheets [VERIFIED: companion_app_server.py:342-348], so `.dashboard-shell--console` may appear once per context.
- **Colour literals outside `--` declarations**, and **comments in the sheet are stripped when served** (test_static_cache.py:123) so comments are free but must not carry history IDs.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Console membership | A new path list | `ui.nav.current_space(active)` | One source; already drives sidebar and bar |
| Parsing CSS in tests | Regex over served text | `companion_markup.css_rules`, `custom_properties`, `declarations_for` | G11 in `test_suite_guards.py` rejects regex/substring over served CSS |
| Contrast math | New formula | `test-support/skypane_contrast_check.contrast_ratio` | Same module the drift and contrast tests use |
| Hit-area pseudo-element | New pattern | `.copy-btn::before` / `.control-hit-area` recipe (style.css:2631-2655, 1157-1175) | Tested, ring stays tight |
| Space switch / sidebar markup | New templates | Existing `space_switch_html`, `_console_sidebar_parts` | Landmark and `aria-current` tests already pin them |
| Per-theme token files | A second manifest | `companion/testdata/design_system_tokens.json` | Drift test reads one file |

**Key insight:** the cheapest correct Console is a token remap plus a few structural rules, not a parallel set of components.

## Q2. Existing selectors and where they live

All paths under `companion/static/`. "Shared" = a personal page links the same sheet or uses the same markup.

| Surface | Selectors | File:lines | Shared with personal? |
|---|---|---|---|
| Shell grid (240px column) | `.dashboard-shell`, `.dashboard-shell--bare`, `.dashboard-main` | style.css:3965-3978, 4050 ff (inside `@media (min-width: 960px)` 3965) | yes (every page) |
| Sidebar panel | `.dashboard-sidebar` base `display:none` (616-619); 960 block floating panel: 16px margin, `--radius-pill`, `--shadow-glass`, sticky (3981-3995) | style.css | yes |
| Sidebar glass | `.dashboard-sidebar` inside the one glass `@supports ((-webkit-backdrop-filter...` block (7488-7575): fill, border, shadow, `backdrop-filter: blur(var(--glass-blur)) saturate(...)`; `@media (max-width:959.98px){ .group { backdrop-filter: none } }` 7575 | style.css | yes |
| Sidebar links | `.sidebar-nav` 1527, `.sidebar-link` 1533 (min-height 44px, `--font-label-size`), `--active` 1551 (accent fill), hover 1560-1583, `.nav-group` 4549, `.nav-group__label` 4558, `.sidebar-footer` 3996 (960 block), `.sidebar-footer .logout-form button` 1458 (min-height 44px) | style.css | yes |
| Space switch | `.space-switch` 1025, `__segment` 1035, `.dashboard-sidebar .space-switch*` 1068-1085 (padding 2px, 13px, space glyph hidden, check 14px), `--current` 1091 | style.css (glass variant 7520) | yes |
| Dirty bar offsets | `.dirty-bar` left `calc(240px + ...)` 4059-4066 (960 block); fleet variant style-admin.css:3292 (1200 block) | style.css, style-admin.css | yes / Fleet |
| Toast region offset | `left: calc(240px + var(--space-md) + var(--space-xl))` | style.css:1980-1984 | yes |
| Groups and rows | `.group-block` 7618, `.section-label` 7623, `.group` 7663, `.group > .row` (min 54px) 7674, `.row__main` 7688, `.row__label/detail/value` 7746-7776 | style.css (inside glass block for fill) | yes (all lists) |
| Page header / h1 | `h1,h2,h3` 884, `.page-title` 894, `.page-header` 926 | style.css | yes |
| Buttons, inputs | `.btn` 5245 (min-height 44px), base `button` 2483 (30px), `input, select` 2461 (min-height 44px, `--font-body-size`) | style.css | yes |
| Fleet list (960-1199: one pane at a time, chips `.fleet-switch`) | `.fleet-split` 2961, `.fleet-list__*` 3001-3045, `.fleet-frame-row` 3049, `.fleet-switch` 3109, `.fleet-chip` 3126 | style-admin.css | Console only (also hit by `/fleet` list for admin only) |
| Fleet 1200+ list beside pane | `@media (min-width: 1200px)` 3227: `.dashboard-shell:has(.fleet-split)` gap, `.fleet-split { --fleet-list-width: 350px; grid ... }` 3244-3246, list panel with `--radius-pill` + `--shadow-glass` 3250-3265, `.fleet-split__main` padding 3273 ff, `.dirty-bar` 3292 | style-admin.css | Console only |
| Frame header, anchors | `.fleet-head*` 3156-3204, `.fleet-icon-button` 3210, `.fleet-anchors` (display:none; shown `max-width: 959.98px`, 3749-3753+) | style-admin.css | Console only; anchors already hidden from 960px |
| Frame page blocks | `.fleet-blocks` 13, `.fleet-group__item` 31, `.fleet-block--diag .row__value` 48, `@media (min-width: 960px)` 1807 (`.fleet-frame`, `gap`) | style-admin.css | Console only |
| State tiles | `.fleet-tiles` 3347, `.fleet-tile` 3362 + `data-state` edge colours 3380-3388, `__head/__label/__value/__meta/__more/__spark` 3392-3469, `--rows` 3483, `--wide` 3495-3506 | style-admin.css | Console only (markup also on Components page) |
| Settings tiles | `.fleet-tile--control` 3543, `.fleet-stepper` 3559, `.fleet-presets` 3602, `.fleet-tile--switch` 3641 | style-admin.css | Console only (SCOPE_DEVICE) |
| System tiles | `.fleet-tiles--system` 3648-3709 (3 columns from 960), `.system-topics` 2546, `.system-topic` 3714 | style-admin.css | Console only |
| Users | `.users-table` 1935 ff; card-of-rows below `79.49rem` (1964, 2082), real table from `@media (min-width: 79.5rem)` 2210; row, cell, menu, role chip 1979-2280; glass fill in style.css:7504-7507 (`.users-table, .users-row, .audit-cards`) | style-admin.css, style.css | Console only |
| Editor | `.airlines-table` 362-424 (table from `70rem`), `.airlines-label` 400, `.airlines-missing` 1112; glass at style.css:7567 (`@media (min-width: 70rem)`) | style-airlines.css | Console only (admin editor; personal `/airlines` uses the same sheet) |
| Audit / Activity | `.audit-event*` 175-316, `.audit-head` 271, `.audit-pager` 1489 | style-admin.css, style-c-console.css:54 | Console only |
| Lists, filters | `.data-table` 13, `.filter-bar*`, `.filter-chip`, `.row-menu*` 218, `.filter-count` 587 | style-c-lists.css | yes (Flights, Airlines use them) |
| Releases / update | `.update-cta` 362, `.update-card` 456, `.update-versions` 755, `.update-confirm` 941, `.release-policy*` 596-602, `.rollout-bar` 641 | style-admin.css:340-960 | Console; Phase 73 owned |
| Prepare a frame | `.pair-card/.pair-steps` 1551-1657, `.prepare-*` 1694-1774 | style-admin.css | Console; Phase 74 owned |

**Inside `@media (min-width: 960px)` today:** shell grid, sidebar panel, `.site-header`, `.dashboard-main` padding, `.dirty-bar` (style.css:3965 block); `.fleet-frame`/blocks (admin 1807); `.fleet-tiles--system` columns (admin 3704); `.entity-row__dot` (c-lists 458); the `1200px` block admin 3227; `min-width: 1000px` two-column blocks admin 86; `79.5rem` and `70rem` table switches. Console overrides must use equal or wider media conditions and higher specificity.

## Q3. Proving personal pages and phone are unchanged

**What already exists.**
- `test_page_styles.py`: pins the exact sheet list per route (`/` -> home; `/flights` -> c-lists, flights; `/airlines/manage` -> c-lists, airlines; `/account`, `/users` -> c-console, c-lists, admin; `/fleet` -> c-console, c-lists, display, admin); unknown/`/components` links `AREA_STYLE_NAMES`.
- `test_personal_space_parity.py`: an administrator's personal page equals a user's after normalisation (`PERSONAL_PAGES = ("/", "/flights", "/detection", "/display", "/airlines")`). It would catch a modifier leaking into personal pages for an admin.
- `test_stylesheet_structure.py`: one declaration site per (selector, at-rules) over ALL sheets; no colour literal outside `--`.
- `test_stylesheet_load_order.py`: a modifier selector must not load before its equal-specificity base. The regex `(\.[\w-]+?)--[\w-]+` treats `.dashboard-shell--console X` as modifier of `.dashboard-shell X`; harmless unless such a base exists in a LATER sheet, and `console` is last. [VERIFIED: file read]
- `browser/test_browser_design_system_drift.py`: tokens at `<body>` on `/` and `/components` (no scope class there, so unaffected).

**New tests (write first).**
1. `companion/test_console_scope.py` (in-process, pattern of `test_nav_spaces.py`: `prefs.set_request_principal("admin","admin")`, `device_scope.set_request_scope(FRAME,[FRAME])`, then `layout.page_shell(title="T", active=..., body="")`):
   - for each Console slug (`fleet`, `users`, `audit`, `airlines/manage`, `update`, `device`) the shell element is exactly `<div class="dashboard-shell dashboard-shell--console">`;
   - for each personal slug (`home`, `flights`, `airlines`, `display`, `detection`, `account`) as admin AND as `("user","user")` principal the element is exactly `<div class="dashboard-shell">` (byte-stable with the old output);
   - `bare=True` gives exactly `dashboard-shell--bare`; `active=""` (error page) gives no modifier even for an admin without frames.
2. `companion/test_console_stylesheet.py` (served CSS via `served_stylesheet`, parsed with `css_rules`, rules taken from the Console sheet only):
   - every selector matches `^(?:html(?:\[data-ui-theme="dark"\]|:not\(\[data-ui-theme="light"\]\))? |html:has\()?\.dashboard-shell--console(?![\w-])`; the only non-prefixed form allowed is `html:has(.dashboard-shell--console)` for the page background;
   - every rule with a non-`--` declaration has first at-rule `@media (min-width: N...)` with N >= 960 (or a nested supports inside it); custom-property-only rules are exempt;
   - the count of rules in the Console sheet outside these forms is zero (the failure message lists them).
3. Extend `test_page_styles.py`: `/fleet`, `/users`, `/audit`, `/update`, `/console/versions`, `/airlines/manage` end with `console`; `/`, `/flights`, `/airlines`, `/detection`, `/display*`, `/account`, `/pair-frame`, `/frame-settings`, `/update-settings`, `/credits` do not contain it.
4. Browser: for one personal page and one phone viewport page (390px) per theme, `getComputedStyle` of sidebar-less shell and a sample of rules equal before/after is impractical without a baseline; instead rely on 1-3 (no link, no class, no match) plus the existing Playwright suites staying green unchanged for personal pages.
5. PR checklist command (one-off, in each PR description): `git diff --stat origin/main -- companion/static ':!companion/static/style-console.css'` shows no stylesheet other than the new one. A byte-for-byte served-CSS comparison for the sheets personal pages link is then trivial: they are untouched files. For belt and braces run once: `curl -s localhost:PORT/static/style.css | shasum -a 256` on base and PR (the served URL embeds a 12-hex hash of the served bytes, `/static/style.css?v=<hash>`, so a link-href equality on personal pages is an equivalent check) [VERIFIED: test_static_cache.py:123-130].

## Q4. Design-system constraints to respect

- **44px target.** Today every control is 44px ("the sidebar keeps no compact variant") [CITED: references/accessibility.md]. Console deliberately becomes 28px visual; the contract moves to "hit area stays 44px on touch" (SC 4). Pattern: Pattern 2 above. Base rules that force 44px and must be out-specified in the scope: `.btn` min-height 44 (style.css:5245), `input, select` min-height/min-width 44 (2461), `.sidebar-link` 44 (1533), `.sidebar-footer .logout-form button` 44 (1458), `.group .row .row__main` min-height 54 (7688), `.group > .row` 54 (7674), `.fleet-back` 44 (admin 3719). A Console override at (0,2,x) wins regardless of sheet order.
- **Manifest `targets`.** `{"min_px": 44, "min_viewport_width": 360, "selectors": [".btn", ".tab-bar a", ".tab-bar summary"], "named_icon_selectors": [".btn--icon"]}` [VERIFIED: design_system_tokens.json "targets"]. The drift test samples these on `/` and `/components` at 360px (phone), asserts every visible match is at least 44px high and icon selectors have an accessible name. It never loads a Console page at desktop, so it stays green; it also proves nothing about the Console. Add a Console probe (below), not a change to `targets`.
- **Manifest format.** Sections `colors.{light,dark}`, `lengths`, `responsive_lengths`, `times`, `easings`, `raw.{light,dark,any}`, `contrast.{floor,pairs}`, `targets`. Tokens are resolved at a probe appended to `document.body` through `var(--token)`, so a token declared on `.dashboard-shell--console` is invisible to the existing checks. A new token needs: (a) a `console` section keyed like `colors` (light/dark) and `lengths`, (b) a new browser test that opens a Console route (`/fleet`) at 1280px, appends the probe INSIDE `.dashboard-shell--console`, resolves each `console` token in light, dark and Auto-dark (`color_scheme="dark"`), (c) a negative test mirroring `test_a_changed_manifest_value_is_reported`, (d) the skill's tokens-and-theming.md table and "as of" line in the same PR.
- **Contrast** (`test-support/skypane_contrast_check.contrast_ratio`, floor 4.5, `WCAG_AA_UI_COMPONENT = 3.0`). Computed this session for the mockup values [VERIFIED: ran contrast_ratio on the owner tokens]:

| Surface | Text | Secondary (text 70%) | Accent | ok | warn | err |
|---|---|---|---|---|---|---|
| Light page #FFF | 17.57 | 6.48 | 15.52 | 3.30 | 3.19 | 6.29 |
| Light sidebar #F1F3F6 | 15.80 | 6.20 | 13.96 | 2.96 | 2.87 | 5.65 |
| Light tint #EAEEF3 | 15.08 | 6.03 | 13.32 | 2.83 | 2.73 | 5.39 |
| Dark page #161A24 | 15.65 | 8.18 | 15.16 | 9.98 | 10.42 | 6.46 |
| Dark sidebar #12151D | 16.42 | 8.41 | 15.90 | 10.47 | 10.93 | 6.78 |
| Dark tint #202636 | 13.57 | 7.41 | 13.15 | 8.66 | 9.04 | 5.61 |

  All text, secondary-ink and error pairs clear 4.5:1. Light ok and warn do not (2.7 to 3.3): keep them as dots with a word in ink, as today (`STATUS_WARN_ON_CARD_PAIRS`, the `--color-status-ok-text` precedent). Hairline `--console-line` against any surface is 1.07-1.31:1: fine for decorative row separators, NOT enough as the only boundary of a 28px input or button (WCAG 1.4.11 wants 3:1): keep the existing control edge (`--seg-edge` is 20% text) or accept the existing exception explicitly in accessibility.md. Add `companion/test_console_contrast.py` reading the `--console-*` tokens from the served sheet with `custom_properties(css, ".dashboard-shell--console")` (light) and `at_rules=("@media (prefers-color-scheme: dark)",)` plus the `html[data-ui-theme="dark"]` selector.
- **Size, load order, structure.** `style-console.css` must be registered last: `static_files.AREA_STYLE_NAMES` [VERIFIED: static_files.py:34-36: `COMPONENT_STYLE_NAMES = ("c-console", "c-lists")`, `AREA_STYLE_NAMES = COMPONENT_STYLE_NAMES + ("home", "flights", "airlines", "place", "display", "admin")`], the duplicate list in `test-support/companion_app_server.py:40-44` (`_AREA_STYLE_ROUTES`), `page_styles._EXACT` (page_styles.py:20-37) and nothing else (the route table and cache headers derive from `AREA_STYLE_ROUTES`, static_files.py:181). File ceiling is 1500 lines: `test_structure_guards.py` lists `style.css`, `style-admin.css`, `style-display.css`, `style-airlines.css`, `style-place.css` in `TRACKED_FILE_EXCEPTIONS`; if the Console sheet exceeds 1500 lines it needs an entry with a reason. Expect roughly 600-1100 lines. No `?v=` handling to add: hashing is generic.

## Q5. French text width at 176px and 13px

Measured with `NSAttributedString` on macOS system font (SF), widths in px; other platforms (Segoe UI, Roboto) vary by about 5%. [VERIFIED: measured this session; platform-dependent, so re-check in the browser test]

| String (FR / EN) | 13px regular | 13px semibold |
|---|---|---|
| Utilisateurs (nav.users) | 68.4 | 72.4 |
| Flotte / Activité / Système / Compte | 34.7 / 45.4 / 52.2 / 47.8 | - |
| Éditeur (nav.airlines_short, used in sidebar for the editor) | 43.0 | - |
| Se déconnecter (common.sign_out) | 95.7 | 99.3 |
| Mes cadres (switch) | - | 72.5 (12px: 67.6) |
| Console (switch) | - | 51.2 (12px: 47.8) |
| My frames (EN switch) | - | 66.4 |

Layout: 176px sidebar, 8px side padding gives 160px inner. Nav item: 8px padding, 16px icon, 8px gap leaves about 120px for text, so every nav label fits (largest "Utilisateurs" 72px; "Éditeur de compagnies" 139px is not used: the sidebar uses the short word, nav.py:184 `_CONSOLE_BAR_LABELS.get(key, label) if key == "editor"`). "Se déconnecter" (99px) with icon fits one line (about 131px of 160). [VERIFIED: nav.py:168-186, i18n_fr/nav.py:41, admin_shell.py:11-14, common.py:60]

**The one that does not fit: the space switch.** Two segments in 160px with a 2px gap give about 77px each. "Mes cadres" semibold 13px = 72.5px plus 8px padding already overflows; the current segment also carries a 14px check glyph. Existing code hides the space glyph and keeps the check (style.css:1083-1085). At 12px, no check: 67.6 + 4 = 71.6px fits; at 12px with a 10px check: 83.6px does not. Options for the plan (decide in PR 2):
1. 12px label and drop the check glyph in the Console sidebar; the current segment is cued by the filled segment plus semibold plus `aria-current` (changes the documented "check glyph" non-colour cue in navigation.md; needs a note there). Recommended.
2. Keep the check and let the label ellipsise: "Mes cadr..." is a naming defect; reject.
3. Widen the sidebar to 184-192px: contradicts D-02 ("about 176px"); only if the owner agrees.
Add the fit check to `browser/test_browser_french_fit.py` for the Console sidebar at 960 and 1280px: every `.sidebar-link` and `.space-switch__segment > span` has `scrollWidth <= clientWidth`.

## Q6. Pitfalls and the six-PR split

### Common Pitfalls

### Pitfall 1: Glass and blur on the sidebar and groups
**What goes wrong:** `.dashboard-sidebar`, `.group`, `.login-card` etc. get `backdrop-filter: blur(var(--glass-blur)) saturate(...)` from the single `@supports` block (style.css:7488-7575); remapped tokens alone still leave a backdrop layer (`blur(0)` with `saturate(100%)` is still a filter).
**How to avoid:** explicit `-webkit-backdrop-filter: none; backdrop-filter: none;` on `.dashboard-shell--console .dashboard-sidebar`, `.group`, `.users-table`, `.users-row`, `.audit-cards`, `.page-section`, `.space-switch`, `.frame-menu__*` not needed. `.fleet-list .group` already sets none (admin 3335). Assert in the browser test: no element inside the shell has a non-`none` computed `backdropFilter`.
**Warning signs:** `test_cards_tables_and_empty_states_are_glass_on_the_radius_scale` (overhaul sweep) fails on Console paths (expects radius 22px and alpha < 1).

### Pitfall 2: The 960-1199px range
Below 1200px the Fleet page shows the list OR one frame (`data-fleet-mode`, `.fleet-split__list` hidden when not `list`, admin 2971-2972), with the `.fleet-switch` chips and `.fleet-list__heading--narrow` visible (3323-3331 only change at 1200). Console flat rules for `.fleet-list__head`, `.fleet-chip`, `.fleet-switch`, `.fleet-frame-row` must hold in this single-pane range, tested at 1000px, not only 1280px. The Users page switches card-of-rows to a table at `79.5rem` (1272px); the sidebar being 64px narrower means the table fits earlier, but changing that threshold needs a Console rule in a matching media query: leave it, style both forms flat (34px rows below, 32px table rows above). Editor table switches at `70rem`.

### Pitfall 3: The 1200px list-beside-pane rule
`--fleet-list-width: 350px` (admin 3244) must become 320px (D-07): override the custom property on `.dashboard-shell--console .fleet-split` inside `@media (min-width: 1200px)`. The list is currently a floating panel (margin, `--radius-pill`, shadow, admin 3250-3258): make it a flat column with a right hairline. `.dashboard-shell:has(.fleet-split)` column-gap and `.dashboard-main:has(> .fleet-split)` padding 0 (3229-3236) must be re-stated for the 176px column.

### Pitfall 4: Hard-coded 240px offsets
Four literals encode the 240px sidebar: `style.css:3968` (grid column), `4060` and `4065` (`.dirty-bar`), `1983` (toast regions), `style-admin.css:3292` (fleet dirty bar). Console overrides: grid `calc(176px + 0px) minmax(0,1fr)`, `.dashboard-shell--console .dirty-bar` left/width recomputed, `.dashboard-shell--console ~ .toast-region--flash/--live` left, and fleet variant with `--fleet-list-width` 320px. Introduce `--console-sidebar-w: 176px` and use it in all four so a width change is one edit. `style-place.css:1382,1398` also use 240px but belong to the personal Location page.

### Pitfall 5: Sticky anchors and hidden elements
`.fleet-anchors` is `display: none` outside `@media (max-width: 959.98px)` (admin 3749 ff), so nothing to hide; do not add Console rules for it. `fleet-anchors.js` still runs: harmless. Note the sticky sidebar relies on `.dashboard-shell { align-items: start }` (style.css:3965 comment); keep it when switching to a full-height flat column (`position: sticky; top: 0; height: 100dvh; margin: 0; border-radius: 0; border-right`).

### Pitfall 6: Dark-mode plumbing
Three blocks needed (Pattern 1). Explicit Light inside an OS-dark browser must not pick the media block: `html:not([data-ui-theme="light"])`. Page background is painted on `<html>` by the sky gradient (style.css:768-777); to get a flat #FFF/#161A24 page use `html:has(.dashboard-shell--console) { background: var(--console-page) }` inside the 960 block (this is the one sanctioned non-prefixed selector). The `theme-color` meta stays the sky colour (`--sky-top`), a small mismatch in browser chrome: owner device check, not a blocker.

### Pitfall 7: Existing browser tests assert the old Console shape
Candidates that read Console pages at 1280px and assert 44px sidebar controls, 22px radii, glass alpha, or the floating sidebar: `browser/test_browser_overhaul_sweep.py` (`test_the_desktop_sidebar_controls_have_44px_hit_areas` on `/fleet`, `test_cards_tables_and_empty_states_are_glass_on_the_radius_scale` over `PAGES` including `/fleet`, `/users`, `/audit`, `/update`, `/airlines/manage`, `test_controls_keep_44px_at_every_point_of_the_entrance`, `test_every_page_follows_the_shared_rules`), and files that touch `sidebar-link`/`dashboard-sidebar`/`space-switch`: `test_browser_nav_spaces.py`, `test_browser_space_switch.py`, `test_browser_nav_alignment.py`, `test_browser_segment_centring.py`, `test_browser_console.py`, `test_browser_console_fleet_view.py`, `test_browser_airline_editor.py`, `test_browser_audit4_fixes.py`, `test_browser_brand_logo.py`, `test_browser_surfaces.py`, `test_browser_foundations.py`, `test_browser_update.py`, `test_browser_page_opening.py`. [VERIFIED: grep -l this session; whether each fails is unknown until run] Rule for the plan: the PR that changes a surface re-points the matching assertion to the Console value for Console paths and keeps the old value for personal paths; run the listed files at the end of every PR.

### Pitfall 8: Compact type on touch devices
Remapping `--font-body-size` to 13px makes inputs 13px. iPad Safari zooms the page when a focused input is under 16px [ASSUMED: known iOS behaviour, not checked here]. Gate compact INPUT/SELECT font size behind `(pointer: fine)` (keep 16px under `(pointer: coarse)`), or accept and test on device. The base `input, select` rule also forces `min-height/min-width: 44px` (style.css:2461), so the 28px control must override both.

### Pitfall 9: Equal-specificity ties across sheets
Console overrides at (0,2,0) beat base (0,1,0) rules wherever they sit; the sheet loads last so equal-specificity ties also go to it. Watch rules that already carry (0,2,0)+: `.btn.btn--primary` (5267), `.group .row .row__main` (7688), `.dashboard-sidebar .space-switch__segment` (1072), `.sidebar-link:not(.sidebar-link--active):hover` (1560). Use `.dashboard-shell--console .dashboard-sidebar .space-switch__segment` (0,3,0) for those.

### Pitfall 10: Hand-offs with Phase 73 and 74
Phase 73 (update policy UI) and Phase 74 (frame preparation) are mostly merged (git log: PRs #792-#794). Remaining plans touch these files, which Phase 79 must not edit: `companion/console/prepare.py`, `companion/console/prepare_label.py`, `companion/console/routes.py`, `companion/console/reset.py` (74-17), `companion/pages/prepare_page.py`, `companion/pages/reset_page.py`, `companion/pages/fleet_page.py` (74-17), `companion/i18n_fr/admin_prepare.py`, `admin_reset.py`, `companion/static/frame-prep/*.js`, `companion/static/frame-prep-boot.js`, `companion/static/vendor/esptool-js/*`, `companion/static_files.py` (74-03 and 74-17 add routes), `companion/flash.py`; and for Phase 73: `companion/release_policy.py`, `companion/pages/release_policy_card.py`, `companion/pages/update_page.py`, `companion/pages/update_settings_page.py`, `companion/software_actions.py`, `companion/firmware_frames.py`, `companion/i18n_fr/release_policy.py`, `companion/browser/test_browser_release_policy.py`, `test-support/matrix_rows_release_policy.py`. One unavoidable overlap: PR 1 edits `companion/static_files.py` (one tuple); rebase onto Phase 74 right before opening that PR. Phase 79 touches `style-console.css` and never `style-admin.css` where `.update-*`, `.rollout-*` (340-960) and `.prepare-*` (1694-1774) live.

### Six-PR split (reordered: references ride with their CSS)
CONTEXT D-13 puts "skill references, drift manifest, Components catalogue" last, but the repository rule is that a PR changing companion CSS updates the matching reference and "as of" line in the same PR [CITED: SKILL.md "Keeping it current"]. Recommended order:

| PR | Concern | Files touched | Tests first |
|---|---|---|---|
| 1 | Scope hook, new sheet, tokens, type scale | `ui/shell.py` (helper), `static_files.py`, `test-support/companion_app_server.py`, `page_styles.py`, new `static/style-console.css` (token blocks + type/radius/shadow/glass remap + `html:has` page background), `testdata/design_system_tokens.json` (`console` section), `references/tokens-and-theming.md`, SKILL.md "as of" | `test_console_scope.py`, `test_console_stylesheet.py`, `test_page_styles.py` rows, `test_console_contrast.py`, drift test Console probe + negative case |
| 2 | Sidebar and shell (176px, 28px items, tint current, flat switch, Account and Sign out bottom, offsets) | `style-console.css`; markup unchanged (Account group pushed down with `.nav-group:last-child { margin-top: auto }`, footer border removed); `references/navigation.md`, `accessibility.md` | browser: sidebar width 176, item 28, no blur, one Primary navigation landmark, `aria-current`, switch fits EN/FR, 1000/1280px, light/dark; re-point overhaul-sweep sidebar test |
| 3 | Fleet frame page rows and key-value sections, 320px list | `style-console.css`; `references/page-patterns.md` (Fleet), `components.md` (Tiles row); markup change in `pages/fleet_tiles.py` only if the tile cannot be flattened by grid (Components page shares it: update its test) | browser: no `.fleet-tile` box/shadow, rows hairline, list column 320px at 1280, single pane at 1000px, dirty bar offset |
| 4 | Users, Editor, Activity tables and filter chips | `style-console.css`; `page-patterns.md` (Users, Editor, Audit), `components.md` (Lists and tables) | browser: 32px rows, 28px header, no card, no tinted header, both Users forms (card-of-rows and table) and Editor at 70rem |
| 5 | System, Releases, Prepare, label, Battery, Versions, dialogs, toasts offset | `style-console.css` (no edit of 73/74 files) | browser sweep of the remaining Console routes; coarse-pointer hit-area sweep |
| 6 | Components catalogue and final doc pass | `pages/components_page.py`, `i18n_fr/components.py`, `test_components_page.py`, `browser/test_browser_components_page.py`, `test_browser_components_fit.py`, `references/components.md` | catalogue renders a Console sample wrapper `<div class="dashboard-shell--console">`; checked at 1280px only (rules are inert below 960px) |

PR 1 deliberately changes Console typography site-wide before the sidebar changes; PRs are drafts and nothing deploys (D-10), so the intermediate look is acceptable.

## Code Examples

### Console sheet skeleton (illustrative; values from D-02..D-06)
```css
/* Console scope: the class page_shell() puts on the shell element of Console pages. */
.dashboard-shell--console { --console-sidebar-w: 176px; --console-page: #FFFFFF; --console-sidebar: #F1F3F6; --console-line: #E3E7ED; --console-tint: #EAEEF3; }
@media (prefers-color-scheme: dark) {
  html:not([data-ui-theme="light"]) .dashboard-shell--console { --console-page: #161A24; --console-sidebar: #12151D; --console-line: #262C3B; --console-tint: #202636; }
}
html[data-ui-theme="dark"] .dashboard-shell--console { --console-page: #161A24; --console-sidebar: #12151D; --console-line: #262C3B; --console-tint: #202636; }

@media (min-width: 960px) {
  .dashboard-shell--console {
    --font-page-title-size: 18px; --font-body-size: 13px; --font-label-size: 13px; --font-caption-size: 12px;
    --radius-control: 6px; --radius-card: 6px; --shadow-glass: none;
    --glass-bg: var(--console-page); --glass-solid: var(--console-page); --glass-border: var(--console-line);
    --glass-hairline: var(--console-line); --color-border: var(--console-line); --color-secondary: var(--console-tint);
    grid-template-columns: var(--console-sidebar-w) minmax(0, 1fr); column-gap: 0;
  }
  .dashboard-shell--console .dashboard-sidebar {
    margin: 0; min-height: 100dvh; padding: var(--space-sm); border: 0; border-right: 1px solid var(--console-line);
    border-radius: 0; background: var(--console-sidebar); box-shadow: none;
    -webkit-backdrop-filter: none; backdrop-filter: none; top: 0;
  }
  .dashboard-shell--console .sidebar-link { min-height: 28px; font-size: 13px; border-radius: 6px; }
  .dashboard-shell--console .sidebar-link--active { background: var(--console-tint); color: var(--color-text); font-weight: var(--weight-semibold); }
}
@media (min-width: 960px) and (any-pointer: coarse) {
  .dashboard-shell--console .sidebar-link { min-height: 44px; }
}
```

### Parser-based scope test core (pattern of `test_stylesheet_structure.py`)
```python
# SPDX-License-Identifier: AGPL-3.0-only
import re
import pytest
from companion_app_server import get
from companion_markup import css_rules

_SCOPE = re.compile(
    r'^(?:html(?:\[data-ui-theme="dark"\]|:not\(\[data-ui-theme="light"\]\)) )?'
    r'\.dashboard-shell--console(?![\w-])|^html:has\(\.dashboard-shell--console\)$')
_MIN_WIDTH = re.compile(r"min-width:\s*(\d+)px")

def _console_rules(server):
    status, _headers, body = get(server, "/static/style-console.css")
    assert status == 200
    return css_rules(body.decode("utf-8"))

def test_every_console_rule_is_scoped_and_desktop_only(_module_server):
    unscoped, wrong_media = [], []
    for rule in _console_rules(_module_server):
        for selector in rule.selectors:
            if not _SCOPE.match(selector):
                unscoped.append(selector)
        has_layout = any(not prop.startswith("--") for prop, _v in rule.declarations)
        if has_layout:
            media = rule.at_rules[0] if rule.at_rules else ""
            found = _MIN_WIDTH.search(media)
            if not found or int(found.group(1)) < 960:
                wrong_media.append((rule.selectors, rule.at_rules))
    assert not unscoped, unscoped
    assert not wrong_media, wrong_media
```
(The `html:has(...)` form must be checked as a whole selector; `css_rules` returns one selector per list entry, whitespace-normalised [VERIFIED: companion_markup.py:493-500].)

### Browser coarse-pointer check (spike first)
```python
context = new_context(viewport=VIEWPORT_DESKTOP, has_touch=True)
page = context.new_page()
assert page.evaluate("() => matchMedia('(any-pointer: coarse)').matches")  # verify before relying on it
```
If Playwright's `has_touch` does not flip `any-pointer: coarse` at desktop width [ASSUMED], fall back to a parsed-CSS assertion that every compact-size declaration has a sibling coarse rule restoring the 44px pitch or hit area, plus a manual device check.

## Common Pitfalls (continued)

### Pitfall 11: `console` link order and the unknown-route fallback
`/fleet/prepare`, `/fleet/prepare/label/*`, `/device`, `/components` and unknown paths are not in `_EXACT`, so `areas_for` returns `AREA_STYLE_NAMES` [VERIFIED: page_styles.py:67-72]. With `console` appended to `AREA_STYLE_NAMES`, those pages get it automatically; `/components` and a 404 for a plain user link it too but carry no scope class, so it is inert. Error pages with empty `active` link no area sheet and (with the `active` guard) carry no class.

### Pitfall 12: Frozen-line function gate
`page_shell` is 78/80 code lines. Any inline logic there fails `scripts/check_function_size.py check --max 80`. Use the helper.

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| Floating glass sidebar with 240px, 44px items | Flat 176px column, 28px items | Frees 64px for content; Users table fits earlier |
| Tiles/cards in Console | Hairline rows and key-value sections | Fewer surfaces, no nested glass |
| One 44px rule everywhere | 28px visual + 44px hit area under `any-pointer: coarse` | New rule class; must be tested with a touch context |

## Runtime State Inventory

Not a rename/migration phase: omitted (no stored data, service config, OS registration, secrets or build artifacts carry a changed name; the new class and sheet are new names only).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | iPad Safari zooms focused inputs under 16px | Pitfall 8 | Only affects whether input font stays 16px under coarse; mitigation is cheap either way |
| A2 | Playwright `has_touch=True` makes `(any-pointer: coarse)` match at a desktop viewport | Code Examples | If not, coarse behaviour needs a different test route (CDP or parsed CSS) |
| A3 | Other platform fonts are within about 5% of the SF widths measured | Q5 | Fit margin of the nav labels is large; only the space switch is tight and is tested in the browser |
| A4 | Apply compact visuals from 960px for every pointer, gating only input font size by pointer | Pattern 2, D-09 | CONTEXT D-09 can also be read as "compact only for `pointer: fine`"; see Open Question 1 |
| A5 | Light `ok`/`warn` coloured text must not be used as body text in Console | Q4 | If the mockup colours status words, contrast fails in Light |

## Open Questions (RESOLVED)

1. **D-09 reading: do touch tablets at 960px+ get the compact visual?**
   - Known: D-09 says compact "only on desktop (pointer: fine, from 960px)" and, in the next sentence, "under coarse the compact visual is drawn but a 44px hit area is kept". SC4 says "touch-capable laptop or tablet above 960px".
   - RESOLVED by the owner (D-22): from 960px every pointer gets the same flat compact visual. Under `(any-pointer: coarse)` or `(pointer: coarse)` only an invisible 44px hit area is added (a pseudo-element on buttons, links and summaries; a transparent border with a negative margin on fields, which cannot draw a pseudo-element). Fields keep their compact height and text size, and sidebar items and rows are not spaced further apart. The phone layout is untouched. Plans 79-01 to 79-05 carry it.
2. **Components page chrome.**
   - RESOLVED at plan time (plan 79-06, flagged as OD-11): the page stays in the personal space; the Console variants are shown in a nested `<div class="console-sample dashboard-shell--console">` wrapper and checked at 1280px. D-24 adds the full interactive wizard sample (progress bar, one step, Back and Continue) to this family.
3. **Space-switch cue (Q5 option 1).**
   - RESOLVED at plan time (plan 79-02, flagged as OD-2): the current segment is tint + semi-bold + `aria-current`; the check glyph stays only if English and French both fit at 960 and 1280px, otherwise 12px labels and no glyph, with a note in navigation.md and accessibility.md.
4. **Light-theme input edges.**
   - RESOLVED at plan time (plan 79-01, flagged as OD-3, owner sign-off required before that PR merges): Console inputs, selects and search fields use a new `--console-line-strong` edge (`#79818F` light, `#737B8E` dark, at least 3:1 against page, sidebar and tint); the mockup hairline stays for row separators. Shown in the 79-01 screenshots.
5. **Sheet over 1500 lines.**
   - RESOLVED at plan time (OD-4): no `TRACKED_FILE_EXCEPTIONS` entry; a PR that would pass 1500 lines moves its own block into `style-console-<concern>.css`, registered right after `console`.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| python3 | scripts that need no venv (`check_function_size.py`, `check_comment_history.py`) | yes | 3.14.7 | none needed |
| server/.venv (pytest, ruff, mypy, playwright) | all tests, lint, type check | no (not created in this worktree) | - | `python3 -m venv server/.venv && server/.venv/bin/pip install --require-hashes -r server/requirements-dev.txt` |
| Playwright Chromium headless shell | browser tests | no | - | `server/.venv/bin/python -m playwright install --only-shell chromium` (CI step ci.yml:395) |
| swiftc / NSFont | text width measurement (done) | yes | - | measure in the browser test instead |

Missing with fallback: the venv and Chromium (create them before executing PR 1). Missing with no fallback: none. The checks run in this session without a venv: function-size gate (2046 functions scanned, none over 80) and comment-history guard (exit 0). Tests, ruff and mypy were NOT run (no venv).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-xdist + pytest-cov; pytest-playwright for `@pytest.mark.browser` |
| Config file | `pyproject.toml` (`[tool.pytest.ini_options]`, `testpaths`, `[tool.coverage.report] fail_under = 96`) |
| Quick run command | `server/.venv/bin/python -m pytest companion/test_console_scope.py companion/test_console_stylesheet.py companion/test_page_styles.py companion/test_nav_spaces.py companion/test_space_switch.py companion/test_personal_space_parity.py companion/test_stylesheet_structure.py companion/test_stylesheet_load_order.py -q` |
| Browser quick run | `server/.venv/bin/python -m pytest companion/browser/test_browser_console_flat.py companion/browser/test_browser_design_system_drift.py -q` |
| Full suite command | `./scripts/run-all-tests.sh` (`SKYPANE_REQUIRE_BROWSER=1`; `SKYPANE_COVERAGE=off` is what pull requests use) |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CON-01 | Console class only on Console pages, none on personal/user/bare/error | unit (in-process) | `pytest companion/test_console_scope.py -q` | Wave 0 |
| CON-01 | Every Console rule scoped and inside min-width >= 960 | unit (parsed CSS) | `pytest companion/test_console_stylesheet.py -q` | Wave 0 |
| CON-01 | Personal routes do not link `console`; Console routes do, last | unit | `pytest companion/test_page_styles.py -q` | extend |
| CON-01 | Type scale 18/13/12, 28px controls, radius <= 6, no shadow/blur (computed, 1280, light/dark) | browser | `pytest companion/browser/test_browser_console_flat.py -k tokens -q` | Wave 0 |
| CON-01 | `console` manifest tokens equal served values, light/dark/auto-dark, negative case | browser | `pytest companion/browser/test_browser_design_system_drift.py -q` | extend |
| CON-02 | Sidebar 176px, items 28px, tint current + semibold, one `Primary navigation`, `aria-current`, Account and Sign out last | browser | `pytest companion/browser/test_browser_console_flat.py -k sidebar -q` | Wave 0 |
| CON-02 | Space switch and labels fit in EN and FR at 960/1280px | browser | `pytest companion/browser/test_browser_french_fit.py companion/browser/test_browser_console_flat.py -k fit -q` | extend |
| CON-02 | Nav content/spaces unchanged | unit | `pytest companion/test_nav_spaces.py companion/test_space_switch.py companion/test_nav_personal_console.py -q` | exists |
| CON-03 | Frame page State/Settings/Access as hairline rows, no tile box; list 320px from 1200, single pane at 1000 | browser | `pytest companion/browser/test_browser_console_flat.py -k fleet -q` | Wave 0 |
| CON-03 | Users/Editor/Activity 32px rows, plain header, no card; both Users layouts | browser | `pytest companion/browser/test_browser_console_flat.py -k tables -q` | Wave 0 |
| CON-04 | 44px hit area under coarse pointer (`elementFromPoint` around each control) | browser (touch context) | `pytest companion/browser/test_browser_console_flat.py -k coarse -q` | Wave 0 |
| CON-04 | Contrast of Console tokens, both themes, >= 4.5:1 text/secondary | unit | `pytest companion/test_console_contrast.py -q` | Wave 0 |
| CON-04 | References, manifest, catalogue match | review + `pytest companion/test_components_page.py companion/browser/test_browser_components_page.py -q` | exists, extend in PR 6 |
| all | Personal pages unchanged | unit | `pytest companion/test_personal_space_parity.py -q` | exists |

### Gates (exact commands, from `.github/workflows/ci.yml:147-163`)
```
server/.venv/bin/ruff check .
server/.venv/bin/python scripts/check_comment_history.py check
server/.venv/bin/python scripts/check_spdx_headers.py check
server/.venv/bin/mypy
server/.venv/bin/python scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts adsb-test hardware test-support firmware
./scripts/run-all-tests.sh
```
Coverage: `[tool.coverage.report] fail_under = 96`, enforced on the combined data of main and manual runs only (pull requests run without tracing, ci.yml:515-531); locally `./scripts/run-all-tests.sh` with no extra arguments enforces it. The Python change is one helper, fully covered by `test_console_scope.py`. `companion/ui/shell.py`, `page_styles.py` and `static_files.py` are not in the mypy file list (checked `pyproject.toml`), so mypy matters only if a new module is added there. New test files are placed in shards automatically (`scripts/ci_shards.py`: a file with "browser" in its name or the marker is in the browser group).

### Sampling Rate
- **Per task commit:** the Quick run command above.
- **Per wave merge:** Quick + Browser quick + the Pitfall 7 file list.
- **Phase gate:** `./scripts/run-all-tests.sh` green and all gates above before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `companion/test_console_scope.py`, `companion/test_console_stylesheet.py`, `companion/test_console_contrast.py`
- [ ] `companion/browser/test_browser_console_flat.py` (computed styles at 1000 and 1280px, light/dark, EN/FR, a coarse-pointer context)
- [ ] Spike: does `new_context(has_touch=True)` flip `(any-pointer: coarse)`? (A2)
- [ ] Create `server/.venv` and install Chromium

## Security Domain

`security_enforcement` is true (ASVS level 1, block on high) [VERIFIED: .planning/config.json:46-48].

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | unchanged |
| V3 Session Management | no | unchanged |
| V4 Access Control | yes (indirectly) | The class is derived server-side from `current_space(active)` (role plus page slug), never from the request; plain users get none. It is presentation only: access stays default-deny in `routes.py` |
| V5 Input Validation | no new input | no new form, query or cookie is read |
| V6 Cryptography | no | none |
| V14 Configuration | yes | No inline style or script added; CSS is a static file under the existing `public, no-cache` + hashed-URL serving |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Information disclosure via a Console-only class on a user page | Information disclosure | `current_space` returns None for user principals; tested in `test_console_scope.py` |
| Class injected from request data | Tampering | Modifier is a fixed literal chosen by server code |
| Styling hides the destructive/confirm action or its text | Spoofing | Keep `.btn--danger` semantics, visible focus ring, accessible names (tested by the sweep) |

## Sources

### Primary (HIGH confidence, files read this session)
- `companion/ui/nav.py` (lines 40-420), `companion/ui/shell.py` (237-267, 300-420, 500-667), `companion/console/routes.py`, `companion/page_styles.py`, `companion/static_files.py` (20-130, 170-190), `companion/console/fleet_view.py` (120-417), `companion/pages/fleet_tiles.py`
- `companion/static/style.css` (token blocks, sidebar, groups, glass block, 960 block), `style-admin.css` (selector inventory and 1200 block), `style-c-console.css`, `style-c-lists.css`, `style-airlines.css` (inventory)
- `companion/testdata/design_system_tokens.json`, `companion/browser/test_browser_design_system_drift.py`, `companion/test_stylesheet_structure.py`, `test_stylesheet_load_order.py`, `test_page_styles.py`, `test_personal_space_parity.py`, `test_nav_spaces.py`, `test_space_switch.py`, `test_structure_guards.py`, `test_static_cache.py`
- `test-support/skypane_contrast_check.py`, `test-support/companion_app_server.py`, `test-support/companion_markup.py`
- `.github/workflows/ci.yml`, `pyproject.toml`, `scripts/check_function_size.py`, `scripts/ci_shards.py`
- `.claude/skills/sketch-findings-skypane/` SKILL.md and all seven references; `.claude/CLAUDE.md`; `ARCHITECTURE.md` (no stylesheet mention found)
- `.planning/workstreams/v1-3/` ROADMAP Phase 79 block, REQUIREMENTS CON-01..04, Phase 73/74 plan frontmatter

### Secondary (MEDIUM confidence)
- Local measurements: `NSAttributedString` text widths (SF), contrast ratios computed with `skypane_contrast_check.contrast_ratio`; `check_function_size.py` and `check_comment_history.py` executed.

### Tertiary (LOW confidence)
- iOS input zoom and Playwright touch emulation behaviour (A1, A2): not verified here.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, nothing new is installed
- Architecture (scope hook, sheet registration, selector inventory): HIGH, read from source
- Pitfalls: HIGH for code-derived (240px literals, glass block, page_shell size, test list); MEDIUM for coarse-pointer and French fit (not run in a browser)

**Research date:** 2026-12-06
**Valid until:** 2026-12-20 (the Phase 73/74 tail edits `static_files.py`, `fleet_page.py` and the Console routes; re-check line numbers after they merge)
