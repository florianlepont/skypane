---
phase: 86-account-and-data-deletion
status: passed
verified: 2026-12-17T10:00:00Z
score: 7/7 success criteria hold; live check by the owner on production on 2026-12-17
behavior_unverified: 0
gaps: []
deferred:
  - "External e-mail provider at Auth0 (built-in provider is rate limited and meant for testing)"
  - "journald and Caddy log retention (out of scope, see COMPLIANCE.md)"
human_verification: []
---

# Phase 86: Account and Data Verification Report

**Phase Goal:** A person can erase their SkyPane account and personal data without asking anyone, change their password and e-mail address, and the administrator can delete any account, owners included.
**Verified:** 2026-12-17
**Status:** passed. Live check on production by the owner on 2026-12-17 (main 4cd5926), read back in the audit log and the user table.

## Plans

| Plan | Status | Delivered in |
|------|--------|--------------|
| 86-01 audit redaction, schema 7 | complete | PR 1124 |
| 86-02 one account deletion | complete | PR 1125 |
| 86-03 Auth0 delete_user | complete | PR 1126 |
| 86-04 Account "Delete my account" | complete | PR 1127 |
| 86-05 Console delete, table form | complete | PR 1129 |
| 86-06 privacy text, docs, deploy | complete | PR 1135, deploys of 17 Dec |
| 86-07 password change | complete | PR 1132 |
| 86-08 address change | complete | PR 1133 (in 1132) |

Fixes from the live test: PR 1139 (CSP `form-action` blocked the 303 to Auth0), PR 1141 (password sheet padlock), PR 1140 ("Add a frame" greyed), PR 1142 (Auth0 user of an invitee deleted before first sign-in), PR 1144 (names copied to Auth0).

## Success criteria

1. **Self-deletion.** Holds. `companion/test_account_delete.py`, browser captures `suppression-compte/captures-86-04/`. Production: user #2 deleted from Account on 17 Dec (`user.delete`, via self, outcome ok).
2. **Console deletion, owners included.** Holds. `companion/test_console_users_delete.py`; production: users #3, #4, #5 deleted from the Console on 17 Dec.
3. **What is erased.** Holds. `server/test_account_deletion.py` (frames retired and emptied, co-managed frames keep data, places, sessions); audit rows on production read `deleted user #N` with no address; no `user.identity_delete` failure; the owner saw the users gone from Auth0. The never-signed-in invitee case is covered by PR 1142 (`companion/test_identity_delete.py`).
4. **Privacy text.** Holds. `/frame-data` deletion line EN/FR (`companion/test_frame_data_page.py`), COMPLIANCE retention row and ticked item.
5. **All or nothing.** Holds. Injected-failure tests in `server/test_account_deletion.py`.
6. **Password change.** Holds. `companion/test_account_password.py`, browser test reaching `/authorize?prompt=login`; owner changed a password live on 17 Dec (`user.password_change` ok).
7. **Address change.** Holds. `companion/test_account_address.py`; owner changed an address live twice on 17 Dec (`user.address_change` ok).
