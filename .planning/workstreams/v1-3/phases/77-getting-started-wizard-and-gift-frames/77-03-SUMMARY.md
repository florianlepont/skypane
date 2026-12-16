---
phase: 77-getting-started-wizard-and-gift-frames
plan: 03
tags: [wizard, sign-in]
key-files:
  - companion/pages/welcome_email_page.py
  - companion/pages/wizard_shell.py
  - companion/welcome_email.py
  - companion/oidc.py
status: complete
pull_request: 1088
commits: 1077af6
completed: 2026-12-15
---

# 77-03 Summary: email page and claim at sign-in

Landed in PR #1088 (1077af6), 15 Dec 2026.

- Email page at `/welcome/address` (a guard forbids "mail" in route names), step 4 of 8, in the wizard shell (`companion/pages/wizard_shell.py`). No account is created: the address is looked up among active invited users; an unknown one gets "Cette adresse n'a pas d'invitation…".
- A known address goes to Auth0 with `login_hint`; the claim happens at `GET /welcome/claim` after sign-in, in one transaction (owner set, hash deleted, audited). Two people racing: one owner, the other sees the neutral page.
- The page must not send `Referrer-Policy: no-referrer` (Chrome then posts `Origin: null`, refused).
- Open: the `/frame-data` link under the card is reachable signed-in only.
