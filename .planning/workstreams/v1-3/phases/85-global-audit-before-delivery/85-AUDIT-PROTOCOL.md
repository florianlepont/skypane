# Phase 85 Audit Protocol

Working rules for every plan of Phase 85. Each plan reads this document first.
It reuses the method of `.planning/workstreams/v1-2/phases/66-security-audit/66-AUDIT-PROTOCOL.md`
and the decisions D-01..D-18 of `85-CONTEXT.md`.

## Register layout (D-14)

- The working register lives in five section files, one per area group, so the
  three wave-1 audit plans never edit the same file:
  - `sections/security.md` (plan 85-01, area `security`, ids `SEC-nn`)
  - `sections/ux-ui.md` (plan 85-02, areas `ux` and `ui`, ids `UX-nn`, `UI-nn`)
  - `sections/code.md` (plan 85-03, area `code`, ids `CODE-nn`)
  - `sections/docs.md` (plan 85-03, area `docs`, ids `DOC-nn`)
  - `sections/firmware.md` (plan 85-03, area `firmware`, ids `FW-nn`)
- `85-AUDIT.md` is compiled from the section files by plan 85-04 and compiled
  again by plan 85-08 at closure. No plan edits `85-AUDIT.md` by hand outside
  those two compile steps; a fix plan only edits the rows of its own section file.
- The orchestrator mirrors `85-AUDIT.md` to the owner's Claude Doc after each
  compile. The Doc follows the same rule as the repository for unfixed
  high/critical items (placeholder only).

### Row format

Every section file has one table with exactly these columns:

| ID | Area | Severity | Evidence | Outcome | PR |
|----|------|----------|----------|---------|----|

- **Area**: one of `ux`, `ui`, `security`, `code`, `docs`, `firmware`.
- **Severity**: `critical`, `high`, `medium`, `low`, or `held` (placeholder, see below).
- **Evidence**: file and line, route and state, or a screenshot file name under
  the project-files folder `audit-85/` (never a screenshot committed to the
  repository: the owner's pages carry his e-mail and frame names).
- **Outcome**: exactly one of
  - `to fix` (found, not fixed yet),
  - `fixed` (PR column filled with `#NNN`),
  - `kept: owner decision YYYY-MM-DD: <reason>`,
  - `v1.4: owner decision YYYY-MM-DD` or `v1.5: owner decision YYYY-MM-DD`
    (firmware medium/low rows go to `v1.5: D-08` without a new decision).
- **PR**: `#NNN` once a PR exists, `-` otherwise.

## Severity scale

- **Critical**: an unauthenticated party can take over the platform, its data or
  its frames; or a tester cannot get from the box to a first plane at all; or
  data is lost.
- **High**: a party without the right role can read or change another person's
  data, or defeat an integrity or signing control; or a step of the tester's
  journey is broken or shows wrong information without a way round; or a CI
  gate is red on main.
- **Medium**: a security weakness that needs extra conditions; a visible defect
  with a way round; a document that would mislead an operator or a tester.
- **Low**: polish, hardening gap, tidiness, naming, a comment or a doc slip.

## Unfixed high and critical findings (D-09, D-11)

- "Held" covers every high or critical **security** weakness, whatever area or
  plan finds it (security review, UX/UI walk, code reading, docs, firmware).
  A high or critical defect that is not a security weakness (a broken journey
  step, a red gate on main, a wake path that leaves the panel powered) is a
  normal row in its own area with outcome `to fix`.
- Never written in the repository: no file, commit message, PR title or body,
  comment, SUMMARY or planning document carries the finding, its location or
  its area differential.
- The detail goes to `$HOME/.skypane-audit-held/85-held-findings.md` (folder
  mode 700, outside the repository tree, never committed, never referenced by
  path from a repository file) and to the finding plan's return message, which
  the orchestrator relays to the owner in chat, in short French, with file and
  line only. Each entry starts with `found by 85-0N` and, until it has a
  register ID, `SEC id: pending`.
- Every held item is recorded in the register in ONE place only, whatever area
  it was found in: one placeholder row in `sections/security.md`:
  `| SEC-nn | security | held | reported to the owner in chat | to fix | - |`
  No held row, and no hint of one, is written in `ux-ui.md`, `code.md`,
  `docs.md` or `firmware.md`.
  - Plan 85-01 writes its own placeholders directly.
  - Plans 85-02 and 85-03 run in parallel with 85-01 and never edit
    `sections/security.md`: they write only the held-file entry
    (`SEC id: pending`) and list it in their return message.
  - Plan 85-04 Task 1 (wave 2) appends one placeholder row to
    `sections/security.md` per `SEC id: pending` entry, numbering after the
    last SEC- ID, and writes the assigned ID back into the held-file entry.
- Plan 85-05 fixes every held item on neutral PRs, server or firmware alike
  (a firmware held item ships through the owner's signed release in 85-05
  Task 2). Plan 85-07 handles only non-security high/critical firmware rows.
- After the fix is deployed (or released, for firmware), the placeholder is
  replaced by a normal SEC- row (category, location, recommendation, no
  working exploit recipe); it stays in `sections/security.md`.
- A secret, token, key or personal data found anywhere: owner gets file and
  line only; the value is never repeated or committed.

## Method limits (D-12)

- Read code and configuration; run local tests; the pytest-socket guard stays on.
- No request to the production host beyond the owner's normal use of his own
  account in the UX/UI walk (D-04): no scan, no fuzzing, no login attempt, no probe.
- No production deploy is approved from a session; the environment approval of
  `deploy.yml` is the owner's (D-16 covers merging and dispatching only once
  the owner confirmed it for Phase 85 in plan 85-04).

## Local environment

Every command `server/.venv/bin/...` in these plans needs the repository's own
virtualenv, which a fresh checkout does not have. Create it once per checkout
or worktree exactly as CONTRIBUTING.md and `ci.yml` do (idempotent). Where the
host has no Python 3.14 (the cloud container ships 3.13), use uv instead:
`uv python install 3.14 && uv venv --python 3.14 server/.venv && uv pip install --python server/.venv/bin/python --require-hashes -r server/requirements-dev.txt`.

```
test -x server/.venv/bin/python || { python3.14 -m venv server/.venv 2>/dev/null || python3 -m venv server/.venv; server/.venv/bin/pip install --require-hashes -r server/requirements-dev.txt; }
server/.venv/bin/python -c 'import sys; assert sys.version_info[:2] == (3, 14), sys.version'
```

The interpreter must be Python 3.14 (production and CI). If no 3.14 is
available, stop and report it; CI stays the source of truth for gate results.
Browser tests need `server/.venv/bin/python -m playwright install --only-shell chromium`;
without it they skip locally, and `ci.yml` (which sets
`SKYPANE_REQUIRE_BROWSER=1`) is the check that counts.

## Deploy and verification (D-16)

- Every merged PR that changes deployed code (companion, server, stub-server,
  deploy) is deployed: the orchestrator dispatches `deploy.yml`, the owner
  approves the reviewer-gated `production` environment (never from a
  session), and the run is checked with
  `gh run view <id> --json conclusion --jq .conclusion` = `success`.
- Docs-only and CI-only PRs need no deploy.
- Plan 85-08 checks, before the closing note, that the last successful deploy
  contains every merged fix PR of the phase.

## Fix rules (D-02, D-13, D-15)

- Order: security, then the tester journey (UX), then UI, docs, code tidiness last.
- Every fixed row has a test: served HTML/CSS/JS or a browser, never source
  text or `.planning/` (`companion/test_suite_guards.py`). Firmware fixes have a
  host test under `firmware/tests/` or a check in `firmware.yml`. Documentation
  rows: a claim tied to a code value gets a consistency test in
  `deploy/tests/test_docs.py`; a claim also shown on a served page (for example
  COMPLIANCE.md wording on `/frame-data` or the credits page) gets a served-page
  check; a prose-only doc fix (wording, a missing description) carries no test
  only if the owner accepted that exemption in the 85-04 triage (recorded in
  85-AUDIT.md "Triage"); otherwise it needs one of the two checks above.
- Any visible change is shown to the owner as mockup images (phone 390 px and
  desktop 1440 px, light and dark when colours change) before code, one board
  per batch; pure text and spacing fixes share one board.
- Fixes land in grouped PRs by area; a PR body lists the register IDs it closes.
- Before touching a file, `gh pr list --state open --json number,title,headRefName,files`
  is checked; a file in an open PR (Phase 77 is still open) waits for that PR
  or is changed on top of it after merge.
- Comments follow `scripts/check_comment_history.py`: no phase, plan, ticket or
  register IDs in code comments.
