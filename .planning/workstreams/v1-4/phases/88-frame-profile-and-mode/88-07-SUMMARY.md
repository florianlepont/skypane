---
phase: 88-frame-profile-and-mode
plan: 07
subsystem: companion
tags: [home, photo-frame, i18n, css, browser-tests]

requires:
  - phase: 88-01
    provides: device_scope.photo_mode, frame_profile_support.set_frame_profile
provides:
  - companion/pages/home_photo_card.py — card_html(ctx), the usual flight card drawn empty (variant B2)
  - Home photo branch (no flight/statistics/strip reads or blocks, no place pill, battery pill kept)
  - home_pills.pills_html leaves the place pill out when place_href is None
  - quiet_hours_dialog_body_html(detection_href=None) — "Time zone: {zone}." with no link
  - .photo-empty / .photo-empty__mat / .photo-empty__text / .photo-empty__icon styles
affects: [88-10, 91]

tech-stack:
  added: []
  patterns:
    - "Photo Home reuses the flight card's section/heading id so freshness.js swaps it in place"

key-files:
  created:
    - companion/pages/home_photo_card.py
    - companion/test_photo_frame_home.py
    - companion/browser/test_browser_photo_frame_home.py
  modified:
    - companion/pages/home_page.py
    - companion/pages/home_pills.py
    - companion/settings/quiet_hours.py
    - companion/i18n_fr/home.py
    - companion/static/style-home.css
    - companion/testdata/render_baseline.json
    - companion/test_i18n.py

key-decisions:
  - "A photo frame reads only history_db.latest_device_health (battery); flight, statistics and strip rows are never read"
  - "render() split into _plane_middle_html / _photo_middle_html / _pills_html so the plane branch emits the same bytes"
  - "No `animation: none` on the empty slot: the motion-budget test forbids it, and the slot has no animation to cancel (the shimmer is a background-image, removed)"

requirements-completed: [PROF-02, PROF-04]

duration: ~50min
completed: 2026-12-19
---

# Phase 88 Plan 07: Photo frame Home (variant B2) Summary

**A Photo frame's Home is the usual flight card drawn empty — framed mat with "This frame will show your photos", a "Photos" pill and "Uploading photos is coming soon." — with nothing plane-only and no link to a hidden page; Plane and Both frames keep today's Home byte for byte.**

## Accomplishments
- `home_photo_card.card_html(ctx)`: `section.home-flight.home-flight--portrait|landscape[aria-labelledby="home-flight"]` with visually-hidden `h2#home-flight` ("Photos"), picture slot `figure.preview-frame > div.preview-frame__image.photo-empty[role=img][aria-label="No photo yet"]` (+ `data-frame-shape="landscape"` on the 7.3 in frame) holding the mat, icon-picture 24px and the text; meta with `.home-flight__badge` (icon-picture + "Photos") and `.home-flight__details`.
- `home_page.render`: `photo_mode(current_device())` once; photo frames read only the battery reading, render the empty card and the pills without the place pill; no ring, statistics card or strip. Quiet hours dialog passes `detection_href=None` for a photo frame.
- Messages `home.photo_empty_text`, `home.photo_empty_label`, `home.photo_pill`, `home.photo_coming_soon`, `home.quiet_hours_zone_sentence_photo` with French « Ce cadre affichera vos photos », « Aucune photo pour l’instant », « Photos », « L’envoi de photos arrive bientôt. », « Fuseau : {zone}. ».
- Styles per UI-SPEC amendment B (tokens only, no new custom property): `--glass-solid` box, shimmer removed, 10% padding; mat 5% text tint, 10% hairline, radius 2px; icon 30% ink; text 12px at 70% ink.
- Screenshots at 390 light and 1440 dark checked against the B2 mockups.

## Task Commits
1. **Task 1: Home photo branch, empty card, pills, quiet-hours sentence** — `bae791b`
2. **Task 2: Empty-card styles and browser checks** — `5c45e51`

## Verification run
- `companion/test_photo_frame_home.py` (18: owner + co-manager, EN/FR, landscape shape, no flight blocks, no hidden link in hrefs/form actions, battery pill kept, quiet sentence with/without link, none/plane/both identical, Both set to photo shows the card) + `test_home_*.py` + `test_render_baseline.py` + `test_i18n.py` + `test_photo_frame_*.py`: 456 passed
- `SKYPANE_REQUIRE_BROWSER=1` `browser/test_browser_photo_frame_home.py` (10: tall/wide × 390/1440 × light/dark aspect, no horizontal scroll, 4.5:1 on mat text, details line and badge; reduced motion; one freshness refresh swaps the card with no console error) + `test_browser_design_system_drift.py` + `test_companion_app_0*.py`: 311 passed, 2 skipped (root-euid only)
- Home browser files (signature, header landscape, card cadence, title, recent tiles): passed
- `ruff check .`, `python3 -m mypy` (353 files), function-size gate, comment-history guard: clean
- Render baseline regenerated with `test-support/companion_render_snapshot.py --write`; the only change in every entry is the `style-home.css?v=` token (checked by script).

## Deviations from Plan
- **[Rule 3 - Blocking] `companion/test_i18n.py`**: `home.photo_pill` added to `_UNCHANGED_IN_FRENCH` ("Photos" is the French word too).
- **Quiet sentence wording in tests**: the zone is shown by its label ("Metropolitan France (Paris)" / « Métropole (Paris) »), not "Europe/Paris" as the plan's example; the sentence shape is as planned.
- **`animation: none` dropped** from the empty slot (motion-budget test forbids it); the browser test still asserts the computed `animation-name` is `none` and no animation runs under reduced motion.
- **Refresh test**: an unchanged Home answers 304 to freshness.js, so the test records a battery reading first (the page changes) and marks the live card; the swap removes the mark.
- The equality test normalises CSRF values, nonces, ISO timestamps and 13-digit epoch-millisecond attributes (one flaked on a second boundary before that).

## Issues Encountered
None outstanding.
