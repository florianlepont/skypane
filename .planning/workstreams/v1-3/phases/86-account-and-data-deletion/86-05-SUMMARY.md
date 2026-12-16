---
phase: 86-account-and-data-deletion
plan: 05
status: complete
requirements: [DEL-02]
---

# 86-05 Summary: delete a person from the Console

- Users page Delete user confirmation in the Console "table" form: title, the person's address as subtitle, close cross, the effects box (warnings: account, name and e-mail erased; each owned frame by name moves to Retired with settings and history erased; saved places when there are any; tick: the audit log keeps a trace without the address), then "Delete user" and "Cancel". The effects box helper moved to `companion/ui/modal.effects_html` (Fleet options use it too; catalogued on the Components page).
- `companion/console/users.handle_delete` runs `account_deletion.delete_account(..., VIA_CONSOLE)` then deletes the Auth0 identity (`companion/identity_delete.py`, shared with the personal app). The "still owns a frame" refusal and its flash are gone; self and last-administrator refusals stay (audited denied, target = user id). Toast: "{email} was deleted." plus "Their frame is in Retired, emptied." (one frame) or "Their frames are in Retired, emptied.".
- Tests: `companion/test_console_users_delete.py` (table rows, owner deleted and frame retired, audit without address, places deleted), browser test updated (English, French, owner case). Render baseline refreshed.
- Captures: project files `suppression-compte/captures-86-05/`.
