# Phase 79: Flat Console (Sidebar Layout) - Context

**Gathered:** 2026-12-06
**Status:** Ready for planning

<domain>
## Phase Boundary

From 960px up, the administrator Console (Fleet, Users, Editor, Activity, System and the Fleet frame pages) becomes flatter and denser: thin sidebar, smaller type, flat rows and key-value sections instead of tiles and cards, compact controls. The personal space (Home, Flights, Airlines, Style, Location, Account) and the whole phone layout (bottom tab bar, More sheet, phone page layouts) do not change at all.

</domain>

<decisions>
## Implementation Decisions

### Direction (owner, locked)
- **D-01:** Direction "A. Sidebar"; the top-bar variant is not built. Mockups: the owner's design canvas (Main, Dark, flat.css).
- **D-02:** Sidebar about 176px, text 13px, items 28px, no frosted glass, no floating panel. Current item = plain tint + semi-bold. Small two-segment space switch "My frames | Console" on top; Account and Sign out at the bottom; page names unchanged.
- **D-03:** Type scale in the Console: page title 18px, section headings 13px semi-bold, body 13px, secondary and captions 12px.
- **D-04:** No cards or tiles in the Console. Frame page State, Settings and Access become sections of rows (label, value, optional link) with hairlines. Lists are flat rows of about 34px; wide tables use 32px rows and a plain header, no card, no tinted header.
- **D-05:** No shadow, no blur, radius at most 6px, controls 28px high on desktop.
- **D-06:** Colours from the mockup's flat.css, mapped onto existing tokens wherever one fits. Light: sidebar #F1F3F6 on white. Dark: sidebar #12151D on #161A24. Same hairline, tint, text and ok/warn/error tokens as the mockup.
- **D-07:** Fleet list at 1200px and up keeps its list-beside-pane structure with a 320px list column.

### Scope and safety (owner, locked)
- **D-08:** Every new rule is scoped to the Console, never to a shared selector alone. Proof that personal pages and phone are unchanged: served CSS comparison and the existing browser tests.
- **D-09:** Compact sizes apply only inside the Console, on desktop (`pointer: fine`, from 960px). Under `(any-pointer: coarse)` or `(pointer: coarse)` the compact visual is drawn but a 44px hit area is kept.
- **D-10:** No deploy and no deploy workflow trigger; the owner deploys by hand. A styling-only change leaves the frame's poll responses untouched.

### Claude's discretion (proposed, checked at plan time)
- **D-11:** The Console scope is a modifier class on the existing shell element (`dashboard-shell--console`, next to the existing `--bare` modifier), set by `page_shell()` when the active page belongs to the Console space (`companion/ui/nav.py` already knows the two spaces). No body class is added, so the phone body attributes and tab bar markup stay byte-identical. Console-only rules sit in a new Console stylesheet block (or file) under that class and inside `@media (min-width: 960px)`.
- **D-12:** Tokens: Console-scoped custom properties declared on `.dashboard-shell--console`, each mapped to an existing token where one fits; a token that is new or changed also goes into `companion/testdata/design_system_tokens.json`.
- **D-13:** Six small draft PRs, one concern each, in the owner's order: (1) Console tokens and type scale; (2) sidebar and shell; (3) Fleet frame rows and key-value sections; (4) tables (Users, Editor, Activity); (5) System and remaining Console pages; (6) skill references, drift manifest, Components catalogue. Research may reorder.
- **D-14:** Files owned by other phases are not touched: `companion/console/prepare*.py`, `flash.py` and the frame-preparation static files (Phase 74), and the update-policy UI (Phase 73). Where a Console page they edit needs flat styling, the style goes in CSS only and any conflict is flagged, not overwritten.

### Owner review of the realistic mockups (2026-12-06, locked)
The owner reviewed an interactive set of mockups of every Console view (light and dark, 1280px and 960px) and gave these changes. They override anything earlier that conflicts.
- **D-15:** Sub-headings must stand out: Fleet list group labels and section headings are 11px, bold, uppercase with slight letter-spacing, in the main text colour; list groups get a hairline above.
- **D-16:** Icons: every key-value row label gets a 14px thin-stroke decorative icon (aria-hidden; the label stays the accessible name).
- **D-17:** Fleet and its frame page are one navigation entry. Below 1200px the list and the selected frame are two screens, and the frame screen has a "Fleet" back link at the top (also on a pending frame and on System). From 1200px the list sits beside the frame and there is no back link.
- **D-18:** A frame waiting to be paired is a step-by-step wizard (one step on screen with Back and Continue, a progress bar of the steps). Step content is indicative and follows the getting-started wizard of Phase 77 and the Wi-Fi setup of Phase 76; this phase only styles it, it adds no step logic.
- **D-19:** System is a compact list, one row per real block (Server, Data sources, Identification, Route directories, Answered by, Off-box backup), with the state in words; a click on a row toggles its detail open (native details/summary, keyboard accessible). The first view of a block with a warning is open by default.
- **D-20:** Editor shows illustrations: a thumbnail (about 44x26px, tinted) before each airline and each aircraft type, and a dashed slot with a plus for a missing illustration.
- **D-21:** The Releases view in the mockups is only an approximation; the real surfaces are each frame's Versions page and the release policy card (Phase 73, in progress). Phase 79 styles them flat after Phase 73 lands, in the last plans, and does not change their content.
- **D-22 (owner answer, 2026-12-06, settles D-09 and the research open question 1):** on a touch laptop or tablet from 960px, the Console draws the same flat compact visual as with a mouse, and keeps an invisible 44px hit area under `(any-pointer: coarse)` or `(pointer: coarse)`. Fields stay compact (no 44px field height) and sidebar items are not spaced further apart. The phone layout is untouched.
- **D-23:** The inherited, dimmed picture on Editor type rows is not removed (no unrequested visual change). Action rows (Add co-manager, Reassign, Retire, Pair, Re-activate) get no icon.
- **D-24:** The pending-frame screen uses the wizard layout (progress bar of steps plus the one current step) with no Back or Continue and no step logic, which belongs to Phases 76 and 77. The full interactive sample lives on the Console components page (D-30). The step names are fixed by D-29.

### Owner decisions after plan 1 (2026-12-07, locked)
- **D-25 (replaces the two-segment space switch of D-02):** the Console sidebar has NO space switch. A quiet link row "← My frames" (French "← Mes cadres") sits at the BOTTOM of the sidebar, in the bottom group with Account and Sign out, directly above Account (order: My frames link, Account, Sign out). It goes to the personal Home. It is a normal sidebar item: 28px high, hairline style, 13px text, an invisible 44px hit area under a coarse pointer, the arrow is a decorative icon (aria-hidden) and the text is the accessible name. Both strings live in `companion/i18n_fr`. The personal sidebar and the phone More panel keep their existing space switch row unchanged. This supersedes OD-2 (switch cue and glyph).
- **D-26:** under a coarse pointer only, Console text fields (input, select) use 16px text so iPad Safari does not zoom on focus; their drawn height stays 28px with the existing invisible 44px hit-area recipe. Fine pointers keep the compact 13px.
- **OD-3 (validated by the owner):** `--console-line-strong` stays #79818F (light) and #737B8E (dark).

### Owner decisions after plan 2 (2026-12-08, locked)
- **D-27 (D-25 final, D-26 shipped):** the Console sidebar has no space switch; a "← My frames" link (French "Mes cadres") sits at the bottom, above Account, always shown. This shipped in plan 79-02, as did the 16px field text under a coarse pointer (D-26).
- **D-28 (validated plan-time choices):** OD-3 `--console-line-strong` #79818F light and #737B8E dark; OD-5 the 11px bold uppercase group label, the group being named "Admin"; OD-6 from 960 to 1199px the frame chips are hidden and the frame screens carry a "← Fleet" back link; OD-8 the System rows keep the app's current names; OD-9 the Editor thumbnail is 44x26px with a dashed slot when a picture is missing; OD-10 the release surfaces are styled flat by CSS only with their content unchanged (Phase 73 is closed and on main, so the precondition of plan 79-07 is met); OD-13 only existing sprite symbols are used for row icons, no new icon; OD-14 the printed frame label is unchanged.
- **D-29 (OD-15 resolved, supersedes the three indicative steps):** the pending screen's wizard layout shows four steps named "Prepare", "Flash", "Pair" and "Online" (French "Préparer", "Flasher", "Associer", "En ligne") with a count such as "Step 2 of 4" (French "Étape 2 sur 4"). It is presentational only: no step logic and no change to any Phase 74 file. Where the Flash step has no usable state in the existing data, it is rendered without progress, and the pull request says so.
- **D-30 (OD-11 revised, supersedes the sample wrapper in the existing catalogue page):** the Components catalogue becomes two separate pages. The existing `/components` page (companion catalogue) stays unchanged. A new admin-only page "Console components" has its own route, is rendered entirely with the Console look, and is linked from the Fleet System view next to the existing Components link, not from the sidebar. The interactive wizard sample of D-24 lives on this new page. Plan 79-06 is amended.
- **D-31:** a new plan 79-08 "Console design system reference", executed after 79-06 and 79-07, adds one dedicated skill reference (`references/console.md`) covering tokens, type scale, components, touch rules, contrast and usage, linked to `design_system_tokens.json` and the Console components page. It is outlined now and planned in detail later.
- **D-32 (owner answers to the plan-time questions of 79-08):** OD-16 the other references are cut down to pointers: the system-wide Console rules are written once in `references/console.md`, the Console fragments of tokens-and-theming, accessibility, navigation and components shrink to a heading and a pointer, the per-page Console paragraphs of page-patterns keep what only their page has and only replace the restated touch rule. OD-17 the reference uses order B, rules first: Scope and breakpoints, Rules that never bend, Which component for which job, Tokens, Type scale, Components, Touch, Contrast and focus, Where it is checked. The Editor thumbnail uses `object-fit: cover`; the reference says cover and the stale "contain" text of components.md is corrected.

### Process constraints (from the repository)
- Tests first for behaviour; browser tests assert served CSS or a real browser, never source text. Keep ruff, mypy, the 80-line function gate, the coverage floor, `check_comment_history` and SPDX gates green. No history IDs in comments.
- Every PR that changes companion CSS, navigation, a component or a page layout updates the matching `sketch-findings-skypane` reference and its "as of" line in the same PR.
- Bilingual: any new string goes in `companion/i18n_fr/`; English and French must fit the 176px sidebar.
- Accessibility: contrast 4.5:1, visible focus, one landmark named Primary navigation, icon-only controls named.

</decisions>

<canonical_refs>
## Canonical References

- `.claude/CLAUDE.md`, `ARCHITECTURE.md`
- `.claude/skills/sketch-findings-skypane/references/` (tokens-and-theming, navigation, components, page-patterns, accessibility, i18n-bilingual, motion)
- `companion/ui/nav.py`, `companion/ui/shell.py`, `companion/console/routes.py`
- `companion/static/style.css`, `companion/static/style-admin.css`
- `companion/testdata/design_system_tokens.json`, `companion/test_browser_design_system_drift.py`
- Owner mockups: design canvas files `project/Main.dc.html`, `project/Dark.dc.html`, `project/flat.css`
</canonical_refs>

<code_context>
## Existing Code Insights

- `PAGE_SHELL_TEMPLATE` (`companion/ui/shell.py`) renders `<div class="dashboard-shell{shell_modifier}">`; the only modifier today is `--bare`. This is the natural Console scope hook.
- The two spaces (personal, Console) and the admin switch already exist in `companion/ui/nav.py` (`CONSOLE_SPACE`, `_console_sidebar_parts`, `_console_entries`).
- `style-admin.css` already holds Console blocks (`.fleet-blocks`, `.fleet-cards`, glass groups); `style.css` is the shared 8400-line stylesheet. The 960px sidebar and 1200px fleet list breakpoints already exist.
- Research item: find which selectors the Console and the personal pages share, so Console overrides never leak.

</code_context>

## Scale as shipped (owner feedback rounds 1 and 2, accepted 2026-12-14)

The scale grew after the owner's reviews (`79-09-FEEDBACK-1.md`, `79-10-FEEDBACK-2.md`) and later polish: page title 19px, body 14px, captions 13px, controls 30px, sidebar 196px with 34px items, rows 36px, table rows 34px, Fleet list column 360px, hairlines between sections replaced by room and zebra rows. D-02, D-03, D-05 and D-07 above record the starting numbers; the manifest, `references/console.md` and the tests carry the shipped ones.


<deferred>
## Deferred Ideas

- Top-bar variant, Phone and Topbar boards (not wanted).
- Any change to the personal space or the phone layout.
</deferred>
