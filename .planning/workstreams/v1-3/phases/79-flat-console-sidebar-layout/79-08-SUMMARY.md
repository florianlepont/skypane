---
phase: 79-flat-console-sidebar-layout
plan: 08
subsystem: skill-docs
tags: [console, design-system, skill-reference, drift-manifest, documentation]
requires: [79-01, 79-02, 79-03, 79-04, 79-05, 79-06, 79-07]
provides:
  - references/console.md, the one description of the Console design system as built (nine sections in the owner's order B)
  - companion/test_console_reference.py, which parses the markdown and keeps the reference equal to the manifest, the served Console components page and the repository
  - the five other references cut down to pointers, SKILL.md index row, Core rules pointer and a new as-of line
affects: []
tech-stack:
  added: []
  patterns:
    - "Every comparison of the reference test is a function of the document text, so a negative test hands it a damaged copy and checks the damage is named"
key-files:
  created:
    - .claude/skills/sketch-findings-skypane/references/console.md
    - companion/test_console_reference.py
  modified:
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/tokens-and-theming.md
    - .claude/skills/sketch-findings-skypane/references/accessibility.md
    - .claude/skills/sketch-findings-skypane/references/navigation.md
    - .claude/skills/sketch-findings-skypane/references/components.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
    - companion/testdata/design_system_tokens.json
decisions:
  - "OD-16 (owner): the other references are cut down to pointers; the rule is written once in console.md, page facts stay in page-patterns.md"
  - "OD-17 (owner): section order B, rules first"
  - "The Editor thumbnail is object-fit cover (owner): console.md says cover and the stale contain text of components.md is gone"
  - "Reset a frame is listed as a Console page in the reference (it shares the Prepare card and is flat under the scope); the old fragments did not list it"
metrics:
  duration: one session
  completed: 2026-12-09
status: complete
commits: 3
plan_head_before: 2689124d5909dec5b05be36530007db247b741d8
plan_head_after: cc61ee0a
actuals:
  tokens: 15000
  tasks: 3
  commits: 3
requirements: [CON-04]
---

# Phase 79 Plan 08: Console design system reference Summary

`.claude/skills/sketch-findings-skypane/references/console.md` is now the single place that describes the Console design system as built: scope and breakpoints, the rules that never bend, which component for which job, the `--console-*` tokens, the type scale, the components, the touch rules, contrast and focus, and where each is checked. Its colour, length and contrast tables, every link, repository path, component class and sample anchor, and the absence of identifiers and addresses are checked by `companion/test_console_reference.py`. Only documentation, one test and one manifest note changed: no stylesheet, markup, string, Phase 73 or Phase 74 file.

## Owner answers (recorded in the phase context before Task 1)

- OD-16: cut the other references down to pointers (the recommended form).
- OD-17: order B, rules first: Scope and breakpoints, Rules that never bend, Which component for which job, Tokens, Type scale, Components, Touch, Contrast and focus, Where it is checked.
- The Editor thumbnail uses `object-fit: cover`.

## Tasks

1. Tracer: `console.md` with scope, the two token tables and the checks; SKILL.md index row; the manifest `console` note names the third check. Commit `af7b6fd8`.
2. The rest of the reference (rules, component table, type scale, components, touch, contrast, checks), the link, path, class, anchor, family, contrast and hygiene tests with their negative tests, and the SKILL.md Core rules pointer, sheet list, drift note, "keeping it current" and as-of line. Commit `20fd2e9e`.
3. The four references with a Console fragment and page-patterns cut down to pointers, plus a test that each of the five links `console.md`. Commit `cc61ee0a`.

## Fate table

Every Console fragment that was removed, and where it lives now. "Stays" means the sentence is still in its page paragraph.

### tokens-and-theming.md, section "Console (from 960px)"

| Removed | Now in console.md |
|---|---|
| intro (which pages, personal untouched) | opening paragraph, Scope and breakpoints |
| Scope (shell element, no body class, components page is a Console page) | Scope and breakpoints, Which pages |
| Sheet (linked last, every selector under the scope, painting in a 960px screen query, tests) | Scope and breakpoints, Two sheets and Floor; Where it is checked |
| Colours table and the 3:1 note | Tokens, Colours; Contrast and focus |
| Lengths list | Tokens, Lengths |
| Manifest paragraph | Where it is checked, The manifest |
| Sidebar and offsets | Components, Sidebar item; Lengths (`--console-sidebar-w`) |
| Remaps on the scope | Tokens, Remapped on the scope; Type scale |
| No blur, no shadow | Rules that never bend |
| Sub-heading voice | Type scale |
| Controls drawn 28px | Rules that never bend; Components (Other Console controls and patterns) |

### accessibility.md

| Removed | Now in console.md |
|---|---|
| Console bullet under Targets (same drawing, 44px extension, field recipe, 16px text, forced colours, helper) | Touch (Recipes, How it is proved) |
| Stacked controls bullet | Touch, Recipes (Stacks) |
| Console space switch bullet (shortened to one sentence that stays) | Components, My frames link |
| Console surfaces contrast bullet | Contrast and focus |

### navigation.md, section "Console sidebar (from 960px)"

| Removed | Now in console.md |
|---|---|
| 176px width, colours, hairline | Components, Sidebar item; Tokens |
| Items 28px, current tint, hover | Sidebar item |
| Group label "Admin" and the hairline between groups | Sidebar item |
| Touch (same items, 44px extension, wrappers let taps through) | Touch, Recipes |
| Docked bar and toast offsets | Tokens, Lengths; Components, Toast; Other Console controls and patterns |
| stays: no space switch and the bottom group order, one Primary navigation landmark, the tests | (stays in navigation.md) |

### components.md, section "Console variants (from 960px)"

| Removed | Now in console.md |
|---|---|
| Toasts | Components, Toast |
| Key-value rows, Tiles as rows | Key-value row |
| Back link | Back link |
| Wizard | Wizard progress, Wizard step |
| Console components page | Components table; Where it is checked |
| Console-only elements | Scope and breakpoints |
| Stacks of controls, Touch rule for rows | Touch, Recipes |
| Lists and tables | List row, Table |
| Filter bar and chips, Row menu | Other Console controls and patterns |
| Editor thumbnail and dashed slot (`contain`, now `cover`) | Editor thumbnail, Dashed slot |
| Details list | Details row |
| Segmented switch (Battery), Plain steps, Release surfaces | Other Console controls and patterns |

### page-patterns.md

Only the restated touch sentence of the Versions and release policy, Fleet, System, Users and Activity (Audit) Console paragraphs was replaced by "Touch: see console.md". Every other sentence stays (they are page facts). Two pointers were updated so they do not dangle: the Fleet paragraph's "listed in components.md" (the icon list now lives under Key-value row) and the Components page section's sentence that components.md lists the samples. The Editor paragraph has no touch sentence and stays whole. The Prepare a frame, Reset a frame and Frame label sections are byte-identical to origin/main.

### SKILL.md as-of line

Removed clauses and where they live: "the flat Console is complete: sidebar, rows, tables, the System list, the release surfaces, the wizard style and the catalogue" (console.md as a whole); the Console components page, manifest console section and closing sweep clause (Where it is checked); System as a compact list, Battery back link and 28px switch, Prepare a frame plain steps, the frame label on screen (Details row, Back link, Other Console controls and patterns); Users, Editor and Activity flat lists (List row, Table, Editor thumbnail, Other Console controls and patterns); the Console Fleet page clause (List row, Key-value row, Wizard progress, Back link); the Console sidebar clause (Sidebar item, My frames link, Touch); the Console scope, stylesheet, tokens, type scale and compact controls clause (Scope and breakpoints, Tokens, Type scale, Rules that never bend); "personal pages and every layout below 960px are unchanged" (opening paragraph). The Home Quiet-hours, Wake interval, Prepare and Reset, update card, Frame settings access and Account clauses and every later clause keep their words and order.

## Deviations from Plan

### Disagreements between the old fragments and the sheets (the sheet wins)

1. **Editor thumbnail fit.** components.md said `object-fit: contain`; `companion/static/style-console-lists.css` sets `cover` on the 44x26 lead picture and on a type row's picture, so a thumbnail fills its frame and is cropped. console.md says cover (owner confirmed).
2. **The strong edge.** The tokens fragment said `--console-line-strong` is the edge of an input, select or search field; the sheets also use it for chips, the pager buttons and the dashed slot. console.md lists all of them.
3. **The tint.** The tokens fragment said the tint is also the switch track; the sheets do not use it there (the Active switch keeps its shared track colour and only its size changes). console.md lists the uses the sheets have: the current item, a selected row, hover, the Editor picture box, an opened detail panel.
4. **Second sheet.** The skill's sheet list and as-of line named only `style-console.css`; `style-console-lists.css` is linked after it on the Editor, Users and Activity pages. SKILL.md, tokens-and-theming.md and console.md now name both.
5. **Reset a frame** is a Console page (it shares the Prepare card) but the old Console page list did not name it.
6. **My frames link** has no sample family on the Console components page; its class is drawn on every Console page by the sidebar, so the table lists the class and `none` as the sample.

No other deviation: the plan was executed as written. The plan file itself was carried over from the 79-07 branch as an uncommitted edit and committed first; the owner answers were added to the phase context as a new decision (D-32) before any task.

### State and roadmap handling

- `roadmap update-plan-progress` set the plan count to 8/8 and ticked the plan line; the stale "outline only" words of that line were removed by hand because the tool does not touch the text.
- `state advance-plan` was not applied: the workstream's STATE.md position still points at Phase 74 (plan 14 of 17), and the verb refuses it as unreadable for this phase; advancing it would have moved Phase 74's pointer. The other STATE writes (metric, decision, session) and the CON-04 requirement tick were applied. `state record-metric` also recounted the frontmatter totals (phases 9 to 10, plans 56 to 62, completed 52 to 57); that recount is the tool's, not a hand edit.

### Auto-fixed Issues

None.

## Pull requests checked

- Start of the plan: open Phase 74 PR #870 had merged into origin/main (`2f409368`); the Prepare, Reset and Frame label sections of page-patterns.md are untouched, and the page-patterns edits do not overlap its hunks.
- Task 2 precondition: the only open pull request touching the skill folder was this one (#871).
- Task 3: `git fetch` and merge of origin/main reported already up to date.

## Guard results

- Reference test run: `companion/test_console_reference.py`, `companion/test_console_stylesheet.py`, `companion/test_components_console_page.py` and `companion/test_suite_guards.py` pass together (no skips), the new test carries a negative test for each check: a changed, removed and extra colour row, a changed, removed and extra length row, an absent table, a broken file link and fragment, a missing path and a bare file name, an unknown class and sample id, a family without an entry, a changed contrast value, and ten forbidden-text shapes (decision, owner-question, phase, requirement, threat, plan-artefact and plan-number identifiers, a web address, a MAC address and an e-mail address).
- Identifier guard over SKILL.md and every reference (`check_comment_history` pattern set, document mode): 0 hits.
- ruff, mypy, the 80-line function gate, `check_comment_history` and the SPDX gate are green.
- Documentation-only gate, only-one-manifest-line gate, Phase 73 and Phase 74 files untouched, `.github/workflows` untouched: all pass.

## Known Stubs

None.

## Threat Flags

None. No endpoint, auth path, file access or schema change.

## Not run

The full suite with coverage and the browser group were not run locally (no the server virtualenv in this worktree); CI runs them.

## Self-Check: PASSED

- `.claude/skills/sketch-findings-skypane/references/console.md`, `companion/test_console_reference.py` and this file exist.
- Commits `af7b6fd8`, `20fd2e9e` and `cc61ee0a` are on the branch.
