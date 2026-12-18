---
phase: 85-global-audit-before-delivery
plan: 05
subsystem: security
tags: [audit, security, auth0, ci, deploy]

requires:
  - phase: 85-global-audit-before-delivery
    provides: "triaged security rows (85-04)"
provides:
  - "SEC-05 fixed (#1165): the getting-started address step proves control of the mailbox with a 6-digit code e-mailed by Auth0 Passwordless before the password step"
  - "SEC-02, SEC-03, SEC-04 fixed (#1166): recent sign-in for account deletion, fork guard on every runner job, ops endpoint hardening and residual risk in SECURITY.md"
  - "Deploy run 50279940933 (main b93639a), success"
affects: [85-06, 85-08]

tech-stack:
  added: []
  patterns:
    - "A held item is fixed under a neutral PR title and described in the repository only after its deploy"

key-files:
  created:
    - companion/welcome_code.py
    - companion/test_welcome_code.py
  modified:
    - .planning/workstreams/v1-3/phases/85-global-audit-before-delivery/sections/security.md

key-decisions:
  - "SEC-01 (data at rest on the frame, low) goes to v1.5 with the firmware work (D-08)"
  - "SEC-05 row rewritten public-safe (category, location, fix, no recipe) only after the deploy"

patterns-established: []

requirements-completed: [AUD-03, AUD-01]

duration: about a day
completed: 2026-12-18
---

# Phase 85 Plan 05: Security fixes Summary

**The one high security item (SEC-05) and the three medium ones (SEC-02..04) are fixed, tested and live in production since 2026-12-18 11:01 UTC; the owner configured Auth0 and re-ran the whole wizard live.**

## Performance

- **Completed:** 2026-12-18
- **Tasks:** all (held fix, medium fixes, deploy and owner check)

## Accomplishments

- SEC-05 (high, held until deployed): #1165 (`b95ff9a`), "Wizard: confirm
  the address with a code sent by e-mail". The address step now asks for a
  6-digit code that Auth0 Passwordless e-mails to the invited address before
  the password step; tests in `companion/test_welcome_code.py`.
- SEC-02, SEC-03, SEC-04: #1166 (`21f4609`), "Security hardening: recent
  sign-in for deletion, fork guard on every runner job, ops journal".
- Deployed: main `b93639a`, deploy run 50279940933, success,
  2026-12-18 11:01 UTC (owner approved the production environment).
- The owner configured the Auth0 Passwordless connection and re-tested the
  whole wizard live at 12:40 Paris time: it works.
- sections/security.md: the SEC-05 placeholder replaced by a public-safe row
  after the deploy; SEC-01 set to `v1.5: D-08`.

## Deviations from Plan

- No security row was handed to 85-06 as a visible change.
