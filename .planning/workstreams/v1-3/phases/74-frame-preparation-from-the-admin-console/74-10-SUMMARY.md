---
phase: 74-frame-preparation-from-the-admin-console
plan: 10
subsystem: companion-console
tags: [label, qr, print, public-origin, admin-only, bilingual]
requires: [74-05, 74-09]
provides:
  - companion.oidc.public_origin(environ=None): the configured public origin or None, never read from a request
  - companion.pages.prepare_label_page (label_html, render_body, unavailable_html, address_text)
  - companion.console.prepare_label (GET /fleet/prepare/label/<label id>, ADMIN_ONLY)
  - the label print layout in companion/static/style-c-console.css (62 mm by 29 mm, one constant set)
affects: [companion/console/routes.py, companion/test_access_matrix.py, companion/test_route_table.py, companion/testdata/render_baseline.json, sketch-findings-skypane skill]
tech-stack:
  added: []
  patterns: [route constants duplicated across an import cycle and pinned by a test, print block scoped with :has() so no other page prints differently, named @page]
key-files:
  created:
    - companion/console/prepare_label.py
    - companion/pages/prepare_label_page.py
    - companion/i18n_fr/admin_prepare_label.py
    - companion/test_prepare_label.py
    - companion/browser/test_browser_frame_prep_label.py
    - test-support/matrix_rows_label.py
  modified:
    - companion/oidc.py
    - companion/console/routes.py
    - companion/static/style-c-console.css
    - companion/test_access_matrix.py
    - companion/test_route_table.py
    - companion/testdata/render_baseline.json
    - test-support/companion_render_snapshot.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
requirements: [TOOL-05]
status: complete
commits: 2
plan_head_before: 1ee53b490ac702bf093bb367f7aa2d49ac544e30
plan_head_after: be172b6746c9167bae40a72ab1f86a6dc302606b
actuals:
  tokens: 21000   # chars/4 over the realized diff, excluding the regenerated baseline
  tasks: 3
  commits: 2
---

# Phase 74 Plan 10: Frame identity label Summary

A prepared frame now has a printable identity label: an administrator opens `/fleet/prepare/label/<label id>` and gets a 62 mm by 29 mm label with the random label id, the hardware type's name, a QR code to the Add a frame page and, as the owner asked on 2026-12-03, the short printed address of the frame-data page (`host/frame-data`, no scheme) under the QR. It carries no secret, hash, MAC, pairing code, frame name or owner, and the QR and the address come from configuration, never from the request.

## Commits (branch phase-74-10-label, not pushed)

| Task | Commit | What |
|------|--------|------|
| 1 and 2 | a33e8fba | `oidc.public_origin`, the label page and route, English and French text, access-matrix and route-table rows, unauthenticated render baseline entry, HTTP and content tests |
| 3 | be172b67 | print layout and screen preview in the console stylesheet, browser tests, skill update, render baseline stylesheet version, language-cookie fix in the label tests |

Tasks 1 and 2 share one test file and one route, so they are one commit (as in 74-05).

## What was built

- **`oidc.public_origin(environ=None)`**: the origin from `SKYPANE_COMPANION_PUBLIC_URL`, else https over `SKYPANE_COMPANION_HOST`, under the same checks `_public_url` applies (https only; plain http on loopback only behind the existing test flag); None on any problem. It reads no request and no other function changed.
- **Label markup** (`prepare_label_page.py`): QR (`label_qr.qr_svg(<origin>/pair-frame)`, wrapped as `role="img"` with an English/French name), SkyPane name, type name, "Scan to add this frame", the printed address line, the label id in mono. Every dynamic value is escaped; the QR text appears nowhere in the markup (no pairing URL, no scheme).
- **Route** (`console/prepare_label.py`): one `GET`, `PrefixSuffix("/fleet/prepare/label/", "")`, `ADMIN_ONLY`, lower-case canonical UUID check before any database read, `prepared_record` lookup, unknown id gives the shared 404 page, no configured origin gives 503 with a plain notice and no label. Pages carry the standard `Cache-Control: no-store`.
- **Print layout** (`style-c-console.css`): `--label-width/--label-height/--label-margin/--label-qr` on `.prepare-label` are the single constant set; `@page prepare-label` repeats the size because `@page` cannot read variables, and a browser test compares the printed PDF page with the variables. The print block is scoped with `:has(.prepare-label-sheet)` so no other console page prints differently. Chrome is removed (`display: none`), not hidden, so the document is one page. The label is black on white in every theme through two label-local colour variables (the stylesheet-structure guard forbids colour literals outside custom-property definitions).
- **Wording**: six `admin_prepare_label.*` messages with French; the hint says to use the browser's print command and offers no script, form or download.
- **Skill**: `references/page-patterns.md` gains a "Frame label" section and the "as of" line moved to 2026-12-03. No token changed (the colour variables are label-local), so the drift manifest is unchanged.

## Tests added

- `companion/test_prepare_label.py` (44): `public_origin` (configured, precedence, host-derived, 7 unusable shapes, loopback flag, process environment); label content (id, type, one svg, no secret/hash/MAC/csrf/script/form/link, escaping of every value, accessible QR name); QR target equals the encoder's matrix for `<origin>/pair-frame`, and the label never prints the URL or a scheme; the printed address (origin without scheme plus `/frame-data`, equals `frame_data_page.FRAME_DATA_ROUTE`, printed once, not a second QR, present in English and French); every label string has French and the text follows the language; HTTP route content (200, no-store, id, type, QR, address), no MAC of any frame in any case or separator, no 64-hex string in the label, no pairing code after one was issued to the pending row, no admin or owner email in the label, read-only (pending rows and audit count unchanged), forged `Host`, `X-Forwarded-Host`, `Forwarded` do not change the QR, the QR follows the configuration when it changes, 503 without a public origin, eight malformed/upper-case/unknown ids give the shared 404 and never reach the lookup, anonymous goes to sign-in, user and owner get 404, POST refused, a label whose frame record is gone is 404.
- `companion/browser/test_browser_frame_prep_label.py` (16 cases): works with scripts blocked; fits a 360 px phone; black on white in Light and Dark on screen; print emulation (English and French) hides the sidebar, header, tab bar, page header, hint and toasts, box is 62 mm by 29 mm within 1 px, the CSS variables are `62mm/29mm/2mm`, white background, black text; QR is 19 mm and each module at least 0.4 mm; every line (QR, name, type, scan line, printed address, id) lies inside the 2 mm margin and none is clipped, for each real hardware type, a short host and a 34-character host, in English and French; `page.pdf()` gives exactly one page whose MediaBox is 62 mm by 29 mm.
- Matrix: `test-support/matrix_rows_label.py` row `GET /fleet/prepare/label/{}` admin-only, merged in the three places; the route-table sample and the render-snapshot request list gained the route.

## Guards proven non-vacuous (mutate, watch fail, restore)

HTTP and content: QR host from `X-Forwarded-Host`/`Host`, route made signed-in, canonical-UUID check removed (this one survived at first because `prepared_record` also validates; the test that the lookup is never reached was added, then killed), type name unescaped, printed address dropped, QR encoding another text, extra 64-hex string on the label, 404 replaced by another status, QR pointing at the frame-data URL: all killed. Browser/CSS: site header left visible, label children left visible in print, label height 30 mm, `@page` height 40 mm, address font 9 pt, label text colour grey, paper colour grey, QR 12 mm, print margin and outline: all killed (two first attempts at the colour mutation hit a rule that was overridden; re-aimed, killed).

## Gate results (run in this checkout, macOS)

- Plan verify: `companion/test_prepare_label.py`, `companion/browser/test_browser_frame_prep_label.py`, `companion/test_access_matrix.py`, `stub-server/test_measured_fields_freeze.py`, `stub-server/test_pairing_freeze.py`, `companion/test_console_wording_sweep.py`, `companion/test_contrast_check.py`, `companion/browser/test_browser_design_system_drift.py`: pass (final combined run 2872 passed including `test_suite_guards.py`, `test_route_table.py`, `test_render_baseline.py`, `test_stylesheet_structure.py`).
- `ruff check .`, `mypy` (85 files), `check_function_size.py check --max 80 ...` (4333 functions, none over 80), `check_comment_history.py check`, `check_spdx_headers.py check`: clean.
- Whole `companion test-support stub-server` run before the CSS colour fix: 13,893 passed, 39 failed, 3 skipped. Two were mine and are fixed (`test_stylesheet_structure` colour literals, `test_render_baseline` stylesheet version hash; the baseline diff is only `?v=` hashes, verified by normalising them). The other 37 are in files this plan does not touch (type-scale display face, theme-preview and golden output, app-server process-group fixture, French phone layouts, artwork drop zone...). I ran those ten files on a detached checkout of the base commit `1ee53b49` and on this branch: the same families fail on both (35 vs 34), the few ids that differ are load-dependent French phone-layout browser tests which pass when run serially here (43 passed). The failures are pre-existing, macOS and load related, not from this plan.

## Not run

- `./scripts/run-all-tests.sh` (coverage floor; the macOS-only failures make a local run not meaningful) and the CI-only checks.
- A scan of a printed label (no printer here): one person must scan one printed label at the bench; the QR content is pinned by tests, not decoded.
- No deploy, no firmware, no live frame touched.

## Deviations from Plan

**1. [Rule 3 - blocking] `FRAME_DATA_ROUTE` is duplicated in the label page.** Importing `frame_data_page` from the label page creates an import cycle (the page imports the layout, which imports the console route table, which imports this route). The label page declares `FRAME_DATA_ROUTE = "/frame-data"` and a test pins it equal to `frame_data_page.FRAME_DATA_ROUTE`, the way `pairing.PAIR_FRAME_PATH` is handled. `companion/frame_data.py`, `frame_data_page.py` and their text and tests are untouched.

**2. [Rule 3 - blocking] Files outside the plan's list.** `companion/test_route_table.py` (its sample map has a key error for any new templated route), `test-support/companion_render_snapshot.py` and `companion/testdata/render_baseline.json` (the unauthenticated render baseline names every route, as 74-07 did for its status route; the baseline also records stylesheet version hashes, so the CSS change regenerates it), and the skill files (required by the project rule). `.claude/skills/...` is the in-repo copy.

**3. [Rule 1 - own bug] Language cookie name.** My first route test sent `sp_lang`; the real cookie is `sp_ui_lang`, so the French assertions were vacuous. Fixed in the second commit and the test now asserts the French text appears only for French.

**4. [Decision, owner may amend] Print scoping.** The print rules are scoped with `:has(.prepare-label-sheet)` and use a named `@page`, because the console stylesheet is linked on every console page and a bare `@page` would resize the printing of all of them. Colours are label-local custom properties because the stylesheet guard rejects colour literals elsewhere.

**5. [Decision] Address capacity.** The printed address is one non-wrapping 6 pt line. It was measured to fit hosts up to about 35 characters (about 46 characters with `/frame-data`) with margin on the macOS font, and the browser test pins a 34-character host; a longer host would run past the label edge rather than wrap. The production host is well inside this. A wrapping or shrinking rule can be added if a longer host is ever used.

**6. Label on screen is shown at real size** (234 px wide), not enlarged, to keep one size for the screen and the print box; the QR is the full 19 mm in both.

## Known Stubs

None.

## Threat Flags

None: one admin-only read-only route, no new file or network access. T-74-39 (forged host) and T-74-40 (secret on the label) are covered by the tests above; T-74-42 by the escaping and the pre-lookup id check.

## Self-Check: PASSED

Files present (`companion/console/prepare_label.py`, `companion/pages/prepare_label_page.py`, `companion/i18n_fr/admin_prepare_label.py`, `companion/test_prepare_label.py`, `companion/browser/test_browser_frame_prep_label.py`, `test-support/matrix_rows_label.py`) and both commits (a33e8fba, be172b67) are ancestors of HEAD.
