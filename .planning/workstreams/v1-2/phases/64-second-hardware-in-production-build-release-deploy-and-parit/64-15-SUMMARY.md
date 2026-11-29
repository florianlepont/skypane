---
phase: 64-second-hardware-in-production-build-release-deploy-and-parit
plan: 15
status: partial-awaiting-owner
subsystem: owner-validation
tags: [owner-validation, walk-through, companion, en-fr, hw2]
requirements: [HW2-04]
key-files:
  created:
    - .planning/workstreams/v1-2/phases/64-second-hardware-in-production-build-release-deploy-and-parit/64-WALKTHROUGH.md
---

# Phase 64 Plan 15: Owner EN/FR walk-through of a second-type frame (partial) Summary

This summary is written on 2026-11-29 from the repository records only, after the fact. The owner walked through the second-type frame on the deployed companion in English and in French, as administrator and as a non-administrator invited user, in reports of 2026-11-15 and 2026-11-16 recorded in `64-WALKTHROUGH.md`. The record is not complete: some cells are `open`, some rows rest on owner decisions and not on observation, and the hold marks were never seen on a real frame. The frontmatter status is `partial-awaiting-owner`, the partial value defined by `64-12-SUMMARY.md`. It is not a complete status.

Sources: `64-15-PLAN.md`, `64-WALKTHROUGH.md`, `64-OWNER-VALIDATION.md`, `64-VERIFICATION.md` (criteria 6 and 9, open points 4 to 7 and 9), `64-VALIDATION.md` (rows 64-15-*, manual-only table), and the history of the walk-through record (#436 2d86ad03, 2026-11-15; #449 9dd8eeba and #452 e81b8606, 2026-11-16; closure pointer #677, 2026-11-29).

## Per-task result

| Task | Kind | Result | Who and when | Evidence and its nature |
|------|------|--------|--------------|-------------------------|
| 1. Walk-through checklist | auto | Done | Agent, 2026-11-15 (#436) | `64-WALKTHROUGH.md` has 14 rows (the 11 actions pair, assign, layout, display on/off, quiet hours, detection, health, battery, schedule update, retire, re-activate, plus theme and frame previews, landscape hold marks, sign-in and console percentages) and the four columns A EN, A FR, U EN, U FR, with expected-result text. It states that battery percentages are provisional: Phase 58 closed without a valid discharge sample and the profile is copied from the live frame. The plan's 9 criterion-9 actions plus the preview and hold-mark rows are covered. |
| 2. Owner walk-through on the real frame | checkpoint:human-verify | Done in part. Owner reports, not one "approved" reply with the table | Owner, sessions of 2026-11-15 and 2026-11-16 | See the sections below. The walk-through was done by the owner in French and in English in those two sessions: French as administrator on 2026-11-15; English as administrator on 2026-11-15 and 2026-11-16; invited user (a non-admin owner of the frame) in French on 2026-11-15 and in English on 2026-11-16. |
| 3. Record results and gap items | auto | Done | Agent, 2026-11-15 and 2026-11-16 (#436, #449, #452) | Results are copied from the owner's reports; failures became Gaps 1 to 4 and Remarks 4 to 6 at the bottom of `64-WALKTHROUGH.md`, and were fixed in separate PRs, not in this plan (#430, #434, #439, #440, #441, #445, #450, #451). The plan asks for a count of pass, fail and open: the record has no count line, and none is added here. |

## Task 2: what the owner reported, in the record's own terms

Administrator, French (2026-11-15): pair, assign, layout, display off (the off screen shows on the panel), quiet hours, detection ("détection: fait"), health and battery ("santé et batterie: fait"), retire (the panel shows the retired image, "l'écran affiche bien le retrait"), re-activate and re-pair from the phone. Pairing again after re-activation was reported on 2026-11-16 in French ("c'est bon ! j'ai appairé"), with the retired image, the new code and the right owner confirmed. The desktop row menu of a retired frame was clipped (Gap 1, fail, 2026-11-15), fixed in PR #434; the owner re-checked on desktop on 2026-11-16 ("J'ai testé sur mon ordi et c'est bon").

Administrator, English: 2026-11-15 "j'ai testé tous les autres points et c'était ok" after the English pass of layout, quiet hours, health and battery, update, general look; the details were not stated. 2026-11-16: detection saved and the new line shows; display off showed "Display off" and, switched back on, the panel redrew an aircraft picture ("Image avion"), which closed the redraw point; assign "C'est bon tout fonctionne !".

Invited user (non-admin owner of the frame): French 2026-11-15 "j'ai tout vérifié, tout est bon" for layout, display on/off, quiet hours, detection, health, battery; English 2026-11-16 "Tout est ok" for the same list. The details were not stated in either report.

Update (row 9): fw-v1.2.1 installed on 2026-11-15 on the 7.3 inch frame (see `64-14-SUMMARY.md`); the frame page shows the right firmware version.

## Where this rests on owner decisions, not observation

- Row 9, A FR (update in French): owner decision of 2026-11-16 to validate on the real fw-v1.2.1 install (English, 2026-11-15) and the Phase 57/58 tests; no new install with a French UI.
- Rows 10 and 11, A EN (retire and re-activate in English): owner decision of 2026-11-16, not redone in English, "validated on the same logic as the French pass"; the record says "This is not an English observation."
- Row 2, A EN (assign, English): owner report "C'est bon tout fonctionne !" with a screenshot of the Reassign sheet of the 13.3 inch frame; the owner did not explicitly say it was done on the 7.3 inch frame.
- Row 13 (landscape hold marks): validated by the owner on 2026-11-16 on rendered images (the repo's own code for the EE04, 800x480), NOT on a real frame; the marks appear only on a low battery or an ADS-B source fault, so a real-frame check was waived by the owner as not practical. Gap 4 (fail: marks over the last body line in the default giant layout) was found by rendering on 2026-11-15 and fixed by PR #440 and PR #441. Not covered: the thin caption's legibility on dark dithered screens, to judge on a real frame if one ever shows it. Plan truth "looked at by the owner on the real panel" is therefore NOT met for the marks.

## Cells still `open` or not reported separately

- Row 12 (theme and frame previews, landscape chip crop): English administrator pass on 2026-11-16 after PR #439 (language not stated); A FR, U EN and U FR are `open`; "other columns not reported separately". The chip crop was closed by the owner on 2026-11-16 ("the other landscape modifications are ok").
- Row 14 (sign-in and console percentages): pass on 2026-11-16 ("tout est bon"; language not stated); A FR, U EN and U FR are `open`. The values stay provisional (`64-VERIFICATION.md` criterion 7, closed by owner decision 2026-11-29).
- Row 1 (pair), A EN: "pass (language not stated)".
- The French-specific checks (strings, accents, clipped text) have no separate record beyond the owner's "pass"/"tout est bon" reports; the details were not stated.
- What the invited role correctly may not do (threat T-64-47): not itemised in the record.

## Records elsewhere

- `64-VERIFICATION.md` criterion 9 is VALIDATED (2026-11-16), partly by owner decision for rows 2, 9, 10, 11; criterion 6 is VALIDATED (2026-11-16) with hold marks on rendered images only. Open points 4, 5, 7 and 9 repeat the caveats above.
- Post-walkthrough UX changes from the owner's reviews, merged 2026-11-16: #445, #450 (Account tab for non-admin users, validated by the owner on 2026-11-21 on their phone as a non-administrator, "c'est bon"), #451. Remarks 4 to 6 and the retired-frame listing are inputs for SEED-019, not Phase 64 failures.

## Deviations from plan

None recorded by an agent. The companion was not edited by this plan; fixes went through separate PRs.

## Self-Check: PASSED
