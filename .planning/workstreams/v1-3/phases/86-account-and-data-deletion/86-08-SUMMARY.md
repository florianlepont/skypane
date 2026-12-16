---
phase: 86-account-and-data-deletion
plan: 08
status: complete
requirements: [ACC-02]
---

# 86-08 Summary: change my e-mail address

- `companion/auth0_management.change_email(environ, iss, sub, new_email)`: `PATCH /api/v2/users/<id>` with `email`, `email_verified: false`, `verify_email: true` and the connection (scope `update:users`); same tenant and subject checks as `delete_user`; 409 = `exists`, 403 = `permission_denied`. The DELETE transport and the new PATCH transport share one hardened request helper.
- `server/fleet_db.set_user_email`: stores the normalised address (UNIQUE, so another account's address raises).
- `companion/account_address.py`: POST `/account/address` (signed in, CSRF) checks the typed address (shape, at most 254 characters, not already the person's, not another account's) and reopens the sheet with `?address_error=invalid|same|taken` (the typed address never goes in a page address); a good address starts the step-up with it as the attempt's server-side payload. After the fresh sign-in the action checks it again, changes it at Auth0, then stores it on the account and audits `user.address_change` in one transaction (no address in the row). Auth0 saying the address belongs to another of its users reopens the sheet with "taken"; any other failure lands on Account with "Your address could not be changed". Sign-in matches (iss, sub), so the person keeps signing in to the same account with the new address.
- Account: the Email row opens the approved "Change your email address" sheet when Auth0 is set up and the account is linked (otherwise it stays a plain value row); toast "Address changed — confirm it with the link sent to <address>", the address read from the signed-in account at render time.
- Fake Auth0: `PATCH /api/v2/users/<id>` (needs `update:users`; 409 for an address another user has; `mgmt_patch_status` knob).
- Tests: `companion/test_auth0_management_email.py` (16), `companion/test_account_address.py` (16), `companion/browser/test_browser_account_address.py` (3 viewports); route lists and render baseline updated. Captures: project files `compte-auth0/captures-86-08/`.
- Owner step (86-06): grant `update:users` to the Management application. The old address is not warned (no mailer of our own).
