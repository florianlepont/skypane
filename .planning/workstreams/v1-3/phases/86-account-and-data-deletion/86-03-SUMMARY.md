---
phase: 86-account-and-data-deletion
plan: 03
status: complete
requirements: [DEL-03]
---

# 86-03 Summary: delete the Auth0 identity

- `companion/auth0_management.delete_user(environ, iss, sub)`: client-credentials token, then `DELETE /api/v2/users/<percent-encoded sub>` with the same hardened transport settings as the POST calls (`requests_delete`). 204/200 and 404 are success; an account that never signed in needs no call; an issuer that is not the configured tenant (Auth0 domain or custom domain) and a malformed subject are refused before any call; 403 → `permission_denied`, 429 → `rate_limited`, other → `delete_failed`. Never raises; no secret, token or subject in a result or a log.
- Required scope `delete:users` documented in the module and in `deploy/README.md` (with where to tick it and what happens without it); the README test checks it.
- `test-support/fake_auth0.py`: DELETE `/api/v2/users/<id>` with the `delete:users` scope check and `mgmt_delete_status` / `mgmt_delete_body` knobs.
- Tests: `companion/test_auth0_management_delete.py` (14).
- Owner step (86-06): add `delete:users` to the Machine to Machine application.
