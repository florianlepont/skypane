---
phase: 86-account-and-data-deletion
plan: 06
status: complete
requirements: [DEL-04, DEL-05]
---

# 86-06 Summary: privacy text, docs, deploy and verification

Done (tasks 1 and 2):
- `/frame-data` gains a line, English and French, on how to delete one's account ("Account, then Delete my account"), what is erased at once and that the server's backups follow within 14 days (`BACKUP_COPIES_KEPT`). The contact address for other requests (access, objection) stays: deletion is self-service but the other rights still go by e-mail. Served-HTML test in `companion/test_frame_data_page.py`.
- `COMPLIANCE.md`: Retention row for a deleted account, "Who sees what" names the self-service changes and deletion, owner's answers record the Retired-and-wiped decision, and an unticked "Before the first frame leaves home" item waits for the live check.
- `ARCHITECTURE.md`: "Account changes and deletion" paragraph (step-up, password ticket, address change, deletion transaction, Auth0 identity, the four Management scopes).
- `deploy/README.md`: the Management application needs `update:users` too.

Done (task 3, 2026-12-17):
- The owner added `delete:users`, `update:users` and later `read:users` to the Management application and renamed the tenant shown at sign-in; the server's token scopes were read back after the deploy.
- Deployed main f31777e (07:31 Paris), then 4cd5926 (10:04 Paris) with the fixes found by the live test: the Account form's CSP `form-action` now allows the Auth0 origin (PR 1139; Continue did nothing before), the password sheet padlock (PR 1141), "Add a frame" greyed for non-admins (PR 1140).
- Live test by the owner on 17 Dec: name, password and address change work; deletions from the Console (users #4, #5, #3) and from Account (user #2) succeeded, audit rows redacted, no `user.identity_delete` failure.
- Found live: an invited account deleted before its first sign-in left its Auth0 user behind (SkyPane stores the Auth0 id at first sign-in). Fixed in PR 1142 (lookup by address on the SkyPane connection, `read:users`). The owner also asked that saved names reach the Auth0 profile: PR 1144.
- Still open, not blocking: an external e-mail provider at Auth0 (the built-in one is for testing).
