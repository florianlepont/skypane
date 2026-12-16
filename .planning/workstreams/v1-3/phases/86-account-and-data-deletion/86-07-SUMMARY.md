---
phase: 86-account-and-data-deletion
plan: 07
status: complete
requirements: [ACC-01]
---

# 86-07 Summary: change my password

- Step-up sign-in, `companion/step_up.py` (shared with 86-08): `start` records in the pre-login attempt the bound user id, a registered purpose and its payload, and sends the browser to Auth0 with `prompt=login` and the address prefilled. The callback hands such an attempt to `finish`, which runs the purpose's action only for the same person with an `auth_time` after the attempt began (30 s leeway); otherwise it audits `user.step_up` denied (`other_person` / `not_fresh`) and lands on Account with the purpose's failure toast. The new session cookie is set either way, through the usual interstitial.
- `companion/oidc.py`: `Claims.auth_time`; `Attempt` gains `bound_user_id`, `purpose`, `payload`.
- `companion/auth0_management.password_ticket(environ, iss, sub, result_url)`: same tenant and subject checks as `delete_user`, 10-minute ticket by Auth0 user id.
- `companion/account_password.py`: POST `/account/password` (signed in, CSRF) starts the step-up; the action creates the ticket and sends the browser to it (audit `user.password_change`, no link, no subject); public GET `/account/password/done` hands over to `/account?flash=password_changed` ("Password changed").
- Account: "Password · Change ›" row (only when Auth0 is set up and the account is linked) and the approved sheet.
- Fake Auth0: `auth_time` in tokens, `last_authorize`.
- Tests: `companion/test_account_password.py` (9), `companion/browser/test_browser_account_password.py`; route lists and render baseline updated. Captures: project files `compte-auth0/captures-86-07/`.
