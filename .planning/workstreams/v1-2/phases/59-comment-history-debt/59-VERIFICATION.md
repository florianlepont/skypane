---
phase: 59-comment-history-debt
verified: 2026-11-29T00:00:00Z
status: passed
score: 2/2 criteria met
verdict: complete in code, docs and CI
re_verification: false
open_points_owner_action:
  - "Prose history that no pattern can find without false positives (Task N labels, bare review codes, lowercase phase or plan N, the firmware/main/battery.c comment) is reworded where it was met but is not enforced by the guard"
---

# Phase 59: Comment-History Debt - Verification Report

**Phase goal:** The comment-history guard passes without a growing baseline, and no v1.2 phase has added violations.
**Verified:** 2026-11-29 against `main` at `3914b55` (merge of #690). Evidence: the measured counts below, the pull requests #682 to #690, `scripts/check_comment_history.py` and its tests.

## What the phase found

The guard already exited 0 on `main` at `9da1c67` with no baseline and no allow-listed debt. The real debt was what it could not see. Measured with the tightened guard on `9da1c67`:

| Where | Hits |
|---|---|
| Code, tests, scripts, config (comments and docstrings) | 54 |
| Markdown outside `.planning/` and `.claude/` (not scanned before) | 589 |
| Total | 643 |

The owner decided on 2026-11-29 to tighten the guard for code and for Markdown, with no allowlist, and to keep pointers into `.planning/`.

## Per-criterion result

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | `check_comment_history.py check` passes in CI, or its baseline is strictly smaller than before v1.2 | MET | The check exits 0 on `main` with the tightened patterns and the Markdown scan, with no baseline and no exception list: 643 hits before, 0 after. The old guard also exits 0 |
| 2 | The check output measured before Phase 48 is recorded, and no v1.2 phase raised it | MET | The old guard exited 0 at the start of v1.2 and still exits 0. The residue it could not see is measured above (643) and is now zero, so v1.2 left no violation that the guard accepts |

## What changed

- **Rewording (#682 to #689):** plan, task, decision, threat, finding, quick-task and requirement IDs in comments, docstrings and Markdown were replaced by what the code does or why. One concern per pull request: companion tests and JS, companion status and view tests, server tests, server sources and config, top-level docs, hardware logs, hardware docs, asset and vendor docs.
- **Guard (#690), merged last so `main` never went red:** letter-suffixed decision IDs, dotted UI-SPEC IDs, extended threat IDs, `A-`, `S-` and `UF-` finding IDs and standalone plan IDs are flagged. Markdown is scanned, with fenced code blocks skipped. The standalone plan pattern is narrowed by look-arounds (times, dates, ranges with a unit or after pages and lines, arithmetic, the two Orly runway designators), never by an allowlist. In documents, a pointer into `.planning/` and a vendor part number are accepted by the owner's decision. Tests cover every new pattern, the Markdown extraction and an end-to-end Markdown `check`.

## No behaviour change

- Each code pull request passed `check_comment_history.py same-code` against its base: code tokens identical, only comments and docstrings differ. Two assert-message strings that still name an element ID were left unchanged on purpose, because a string is not a comment.
- No test was skipped or deleted and no CI gate or floor was lowered. The guard tests gained cases for every new pattern and for the Markdown scan.
- Documentation rewording was checked by a token comparison of every changed file against its base: no URL, hash, licence name, date or measurement was removed, only IDs and phase numbers.
- `firmware/` was not touched except the Markdown file `firmware/SIGNING.md`. No firmware source or image changed, and the live frame is unaffected.
- No deploy was made by this phase.

## Judgement calls to review

- In `hardware/PHASE34-HARDWARE-SESSION.md` the requirement and decision IDs of the scenario table became short topic phrases; their wording was inferred from the requirement list and the scenario text.
- A few sentences in the asset and vendor docs are vaguer than before because the original sentence carried only an ID.

## Requirement
DEBT-01 met.

## What is written down, not done
- Prose history with no regular shape ("Task N" labels, bare review codes such as X5, lowercase "phase N" and "plan N", planning-document names, "Polish fix N") was reworded where it appeared next to a flagged ID, but the guard does not enforce it, to avoid false positives.
- `firmware/main/battery.c` carries one such prose reference ("Task 3's"). It was left alone because the work never edits firmware sources; it needs its own owner decision.
