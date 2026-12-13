# Phase 82: Flat Console on Phone - Context

**Gathered:** 2026-12-13 (owner decisions in chat, plus one pass over the Console sheets)
**Status:** Ready for planning

<domain>
Below 960px the administrator Console pages (Fleet, a frame and its pages, Users, Activity, Editor, System, Battery, Prepare a frame, Factory reset, Release policy) take the flat look of the desktop Console. The reference is the phone mockup the owner reviewed (ten views). Personal pages, a plain user's pages and the desktop Console are unchanged.
</domain>

<decisions>
- D-01 (owner): a frame's sections are stacked on the phone as on the desktop; the State, Settings, Access and Diagnostics tabs are not drawn on a Console phone page.
- D-02 (owner): rows are 44px tall on the phone, so the row is the hit area; no 36px row with an invisible 44px zone.
- D-03 (owner): the Console components page describes the phone rules (skill reference and drift manifest) and shows no 390px sample.
- D-04 (owner): the current floating pill navigation (Fleet, Users, Editor, System, More) and its More sheet are kept; only its surface follows the flat page colour.
- D-05 (design): the phone look is one new sheet, `companion/static/style-console-phone.css`, linked after the other Console sheets on Console pages only (`companion/page_styles.py`) and gated by `@media screen and (max-width: 959.98px)`. The two existing Console sheets keep their `min-width: 960px` gates untouched, so the desktop Console and every personal page are unchanged by construction. The tokens are the ones already declared on the Console scope (they are not width-gated).
- D-06 (design): the markup is unchanged wherever the desktop already has the structure; Console-only markup (`console_only.wrap_html`, `hidden` below 960px today) that a phone needs is un-hidden by a phone rule, not re-rendered.
- D-07 (design): below 960px the existing guard "a Console page computes the same with and without its sheet" is the guard of the old design. It is replaced, not deleted, by a guard that the personal pages and the Console from 960px up compute as before, and by phone assertions per page.
- D-08 (design): the 44px hit-area rule (`position: relative` + `::after`, `isolation: isolate`) is satisfied by 44px rows and 44px controls on the phone; any smaller trigger keeps the coarse-pointer `::after` recipe.
</decisions>

<settled>
- D-09 (owner, 2026-12-13): the frame pager stays a scrolling row on the phone, drawn as text tabs like the Editor's (the current frame underlined); no behaviour change.
- D-10 (owner, 2026-12-13): a System block opens below its row on the phone, as on the desktop; no separate page.
- D-11 (owner, 2026-12-13): plan 82-01 starts now, on its own branch; each later PR merges main and regenerates the render baseline when another PR lands first.
</settled>

<canonical_refs>
- Mockup: owner-reviewed phone mockup (ten views), regenerated from `.planning/` if needed; real desktop captures from `test-support/console_screenshots.py`.
- `.claude/skills/sketch-findings-skypane/references/console.md`, `page-patterns.md`, the drift manifest section `console` (`test-support/console_manifest.py`).
- `companion/static/style-console.css`, `style-console-lists.css`, `companion/page_styles.py`, `companion/test_page_styles.py`.
- `companion/browser/test_browser_console_tokens.py` (below-960 guard), `test_browser_overhaul_sweep.py` (44px rule), `test-support/console_phone_snapshot.py`, `computed_style_snapshot.py`.
</canonical_refs>
