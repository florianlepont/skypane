---
phase: 86-account-and-data-deletion
plan: 06
status: partial
requirements: [DEL-04, DEL-05]
---

# 86-06 Summary: privacy text, docs, deploy and verification

Done (tasks 1 and 2):
- `/frame-data` gains a line, English and French, on how to delete one's account ("Account, then Delete my account"), what is erased at once and that the server's backups follow within 14 days (`BACKUP_COPIES_KEPT`). The contact address for other requests (access, objection) stays: deletion is self-service but the other rights still go by e-mail. Served-HTML test in `companion/test_frame_data_page.py`.
- `COMPLIANCE.md`: Retention row for a deleted account, "Who sees what" names the self-service changes and deletion, owner's answers record the Retired-and-wiped decision, and an unticked "Before the first frame leaves home" item waits for the live check.
- `ARCHITECTURE.md`: "Account changes and deletion" paragraph (step-up, password ticket, address change, deletion transaction, Auth0 identity, the four Management scopes).
- `deploy/README.md`: the Management application needs `update:users` too.

Open (task 3, owner-gated): deploy; the owner adds `delete:users` and `update:users`, sets the tenant name shown at sign-in and an external e-mail provider; live password and address change; live deletion on a test account from Account and from the Console; `86-VERIFICATION.md`; closure edits.
