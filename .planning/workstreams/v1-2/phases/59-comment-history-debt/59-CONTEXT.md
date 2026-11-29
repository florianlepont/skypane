# Phase 59: Comment-History Debt - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

`scripts/check_comment_history.py check` already exits 0 on main with no baseline and no allowlisted debt
(measured 2026-11-29 at `9da1c67`). The remaining debt is what the guard does not see:
~165 hits in ~60 code/test/JS/CSS/shell files (bare plan IDs such as `39-13`, `D-14c`, dotted UI-SPEC IDs,
extended threat IDs, `A-`/`S-`/`UF-` finding IDs) and ~350 lines of history IDs in tracked `.md` files outside `.planning/`.
This phase rewords those comments and docs, then tightens the guard so they cannot return.
Comments and docs only: no behaviour change.
</domain>

<decisions>
## Implementation Decisions

- **D-01 (owner, 2026-11-29):** Tighten the guard for code AND for tracked `.md` files outside `.planning/` and `.claude/`.
- **D-02:** No allowlist and no baseline. A false positive is fixed by narrowing a pattern, never by exempting a real reference.
- **D-03:** Rewording PRs come first (guard still passes with the old patterns); the guard-tightening PR is last, so main is never red.
- **D-04:** One concern per draft PR, comments/docs only. Each PR proves it with `check_comment_history.py same-code` against its base.
- **D-05:** `firmware/` is never edited (live-frame images). The one `firmware/main/battery.c` hit ("Task 3's") is recorded for an owner decision, not fixed.
- **D-06:** Prose history that no regex can enforce without false positives (Task N labels, bare review codes, lowercase phase/plan N) is reworded where found but not added to the guard.
- **D-07:** Golden hashes, freeze tests, full suite unchanged; no test skipped or deleted; no CI gate or floor lowered. Merge main into the branch often (Phase 67.1 runs in parallel); never rewrite history.
- **D-08:** Public repo: no secrets or unfixed vulnerability details in reworded text. Artefacts in English.
- Final PR (docs only): `59-VERIFICATION.md`, ROADMAP, REQUIREMENTS (DEBT-01), STATE via GSD tools.

## Deferred Ideas
- `firmware/main/battery.c` "Task 3's" comment: owner decision needed.
</decisions>

<canonical_refs>
- `.planning/todos/pending/comment-history-guard-residue.md` (pattern list, constraints; old plans via `git show 3e45e90a`)
- `scripts/check_comment_history.py`, `test-support/test_check_comment_history.py`
- `.planning/workstreams/v1-2/phases/67-project-and-code-optimisation/67-VERIFICATION.md`
</canonical_refs>
