---
phase: 74-frame-preparation-from-the-admin-console
plan: 15
subsystem: documentation
tags: [architecture, operator-readme, frame-preparation, frame-reset]
requires: [74-04, 74-07, 74-09, 74-10, 74-12, 74-13, 74-17]
provides:
  - ARCHITECTURE.md "Frame preparation from the console" and "Frame sets" paragraphs in the fleet platform section, two rows in "Stores and owners", a sentence under "Schema 5 and the previous release" and a deliberate-constraints bullet
  - deploy/README.md "Preparing a frame from the console" and "Resetting a frame" sections, an extended "Per-hardware-type releases" list, and a corrected pairing step 2
affects: [74-16]
tech-stack:
  added: []
  patterns: [documents written from the merged code, not the plan text]
key-files:
  created: []
  modified:
    - ARCHITECTURE.md
    - deploy/README.md
requirements: [TOOL-01, TOOL-02, TOOL-03]
status: complete
commits: 2
plan_head_before: 5d5c836be9d691b0988a6097600b55f33903ca2b
plan_head_after: 71ccf711438d5ac11082d0b59be02294b873655b
actuals:
  tokens: 11500   # chars/4 over every added line of the two documentation commits
  tasks: 2
  commits: 2      # the two documentation commits; this SUMMARY is committed after them
---

# Phase 74 Plan 15: Frame preparation and reset in the architecture and operator documents Summary

The architecture document and the deploy README now describe the shipped Prepare a frame and Reset a frame flows from the merged code: the browser as the only place the enrolment secret exists, the routes and their owners, the verdict table, the live-frame guard, the frame-set storage, the `meta` keys and the two audit actions, and the operator procedure including the `SKYPANE_DEVICE_BASE_URL` setting, the refusals, failure recovery, the label and first contact.

## Commits

| Task | Commit | What |
|------|--------|------|
| 1 | a04c3d2b | ARCHITECTURE.md: the subsystem, state-map rows, schema note, constraint |
| 2 | 71ccf711 | deploy/README.md: release contents, the setting, the procedures, reset, recovery, label |

## Where the code overrode the plan text

- A reset of a registered frame also detaches it from its owner's account and removes its co-managers; it keeps only its label id. The documents say so (device row deleted, token revoked, new pending row with the new secret hash, data directory left on disk, `frame.reset` audit row naming the previous device, owner and co-manager count only), and do not say that owner, name or location are kept.
- The optional battery-pack note is not mentioned. The type's standard battery capacity is, since the page, the commit answer and the record still carry it.
- The Prepare page shows one numbered step at a time with Continue; for an administrator Fleet's primary header button is "Prepare a frame" and "Reset a frame" is a quiet link. The wording was checked against the English message sources and the French files for the Prepare, Reset and Fleet pages.
- The operator section also updates pairing step 2, which said the console had no form for registering a frame; the Prepare page now registers a blank board.

## What did not land

- `scripts/frame_prep_bench.py` (the throwaway local console of the bench plan) does not exist in the tree, so neither document mentions it. `hardware/BRINGUP-LOG.md` has no frame-preparation session either, and the README says plainly that the flow is covered by browser tests against a simulated chip and that no real-hardware session is recorded.

## Gates

- `server/.venv/bin/python3 -m pytest deploy/tests/test_docs.py -q`: 34 passed.
- `server/.venv/bin/python3 scripts/check_comment_history.py check`: exit 0.
- Exposure scan (`scripts/exposure_scan.py tree --format tsv`, rows other than `email-non-noreply`): 39 before and 39 after. The plan quoted 37 against an older base; the count at the branch point is 39 and the documents add no finding.
- No host, address of a frame, secret or identifier of a plan, decision or phase was written to either document; placeholders and example domains only.

## Deviations from Plan

None beyond the points above, where the merged code differs from the plan text and the code was followed.

## Known Stubs

None.

## Threat Flags

None: documentation only.

## Self-Check: PASSED

- `ARCHITECTURE.md` and `deploy/README.md` contain `frame-sets.json`, `frame_label:`, `frame.reset`, `Preparing a frame from the console`, `Resetting a frame` and `SKYPANE_DEVICE_BASE_URL`.
- Every file named in the new text exists in `git ls-files` (checked one by one for the companion modules, the frame-prep scripts, the vendored libraries, `server/firmware/frame_set.py`, `server/label_qr.py`, `firmware/provision.sh`, `firmware/flash-second.sh` and `test-support/fake_esp32s3.js`).
- Commits a04c3d2b and 71ccf711 are ancestors of HEAD.
