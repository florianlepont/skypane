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

<deferred>
## Deferred Ideas

- Top-bar variant, Phone and Topbar boards (not wanted).
- Any change to the personal space or the phone layout.
</deferred>
