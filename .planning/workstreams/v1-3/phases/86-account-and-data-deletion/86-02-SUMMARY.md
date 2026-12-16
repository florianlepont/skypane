---
phase: 86-account-and-data-deletion
plan: 02
status: complete
requirements: [DEL-01, DEL-02, DEL-03, DEL-05]
---

# 86-02 Summary: one account deletion

- `server/account_deletion.py`: `preview()` (owned and co-managed frames by name, number of places, for the confirmations) and `delete_account(conn, root, user_id, actor, via, busy_guard=None)`.
- In one fleet transaction: each owned frame is parked as a retired pending row (as Unpair, audited `device.retire` with `via: account_delete, emptied: true`) and its directory renamed aside; places the person created are deleted and frames pointing at them lose the place; `delete_user_guarded` removes sessions, co-manager rows and the user row (self and last-administrator refusals kept); the audit log is redacted and one `user.delete` row lists the frames. After COMMIT the directories and the frames' history archives are deleted; any failure renames every directory back.
- A self deletion must come from the person (`via=self`); the Console route refuses the administrator's own account. A busy poll on any of the frames refuses the whole deletion.
- `fleet_ops` wipe helpers made public (`guarded`, `move_aside`, `restore_aside`, `discard_aside`, `transaction_keeping_directory`, `require_canonical_path`) instead of copied; `history_archive.archives_of()` lists a frame's archives.
- `UserOwnsFrame` stays as a guard in `delete_user_guarded`; the Console stops reaching it in 86-05.
- Tests: `server/test_account_deletion.py` (11: preview, self and Console paths, audit without address or IP, refusals, injected failure and busy frame leave database and files unchanged, an emptied retired frame can be reactivated).
