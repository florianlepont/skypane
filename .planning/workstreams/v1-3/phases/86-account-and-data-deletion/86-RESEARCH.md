# Phase 86: Account and Data Deletion - Research

**Read:** main 6cf9b04 (2026-12-16)

## 1. What already exists

- `fleet_db.delete_user_guarded()` (Console "Delete user"): refuses self,
  last active admin, and `UserOwnsFrame`; deletes sessions and co-manager
  rows (one audit row per frame); sets places the person owned to
  `owner_user_id = NULL` (they stay, visible to admins); deletes the row.
  Called by `companion/console/users.py handle_delete()` with
  `audit_by_email=True`; the success toast says "The audit log keeps their
  address" (to be changed, D-07).
- `fleet_ops.retire_frame()` (Dissocier): `fleet_db.park_retired()` moves the
  device row to a `pending_devices` row with status `retired`, keeping MAC,
  secret hash, token, type and `previous_state_path`, `previous_name`,
  `previous_owner_user_id`. The directory is kept. `reactivate_frame()` later
  archives `history.db` (`history_archive`, reason `reactivate`) and wipes the
  directory with the move-aside / delete-after-commit pattern
  (`_move_aside`, `_discard_aside`, `_restore_aside`), so it already copes
  with a missing directory (`archive_history` returns None without
  `history.db`).
- `pending_devices.previous_owner_user_id` has no foreign key: it may keep a
  deleted id; the Fleet shows retired frames by MAC.
- `history-archive/` holds `<device_id>-<stamp>-<reason>-<hex>.sqlite.gz`
  files; the device id prefix finds a frame's archives.
- `audit_log` is append-only by two triggers (`audit_log_no_update`,
  `audit_log_no_delete`, schema v3). Actor labels are e-mails for signed-in
  actors; some details carry e-mails (`user.invite`, `user.delete`,
  co-manager additions). Redaction (D-07) needs a schema step: replace the
  update trigger by one that aborts unless only `actor_label` and `detail`
  change and the new label is the fixed redaction form. Schema is v6
  (`fleet_db_migrations.MIGRATIONS`), so this is v7, expand-only in spirit
  (no row is touched by the migration itself).
- `companion/auth0_management.py` creates users and password tickets only;
  scopes `create:users`, `create:user_tickets`. Deleting needs
  `delete:users` (DELETE `/api/v2/users/{id}`), the id being the stored
  `users.sub` (with `iss` naming the tenant). The owner adds the scope in the
  Auth0 dashboard (`deploy/README.md` section on the management app).
  Every function returns a result and never raises: keep that.
- Account page: `companion/pages/account_page.py` (sign-out group
  `account-sign-out-group`, hidden on desktop where the sidebar has it),
  dialogs with `ui_modal.dialog_html(... variant="compact")` as in the Name
  sheet. The refused-link page (`/welcome?t=`) is the login-card look reused
  for the done page.
- Console effects box: `fleet_options._effects_html()` / `_effect()`
  (`modal__effects`, `icon-warning` / `icon-check`), used by Dissocier.
- `/frame-data` is public since PR 1122; the contact line is
  `frame_data_page.CONTACT_ADDRESS` with `frame_data.contact`.

## 2. Where the data of one person lives

| Data | Where | Phase 86 |
|------|-------|----------|
| e-mail, names, role, iss/sub | `fleet.db users` | row deleted |
| sessions | `fleet.db sessions` | deleted |
| co-management | `device_co_managers` | deleted, audited |
| places created | `locations.owner_user_id` | deleted (devices pointing to them get NULL) |
| owned frames: config, history, diagnostics, wizard, images | `devices/<id>/` | frame retired, directory wiped |
| older history copies | `history-archive/<id>-*` | deleted for each wiped frame |
| audit trail | `audit_log` | address redacted, one deletion row |
| sign-in identity | Auth0 tenant | deleted (best effort, audited) |
| nightly backups | backup dir, 14 kept | age out (stated) |
| journald, Caddy logs | system | out of scope (log retention fix) |

## 3. Risks

- Order: the directory must be moved aside inside the transaction and
  deleted after COMMIT, as `reactivate_frame` does, so a failure leaves both
  the database and the files intact. The poll loop's lock (`busy_guard`) is
  held per frame while its directory moves.
- The deleted person's session is gone after COMMIT: the handler must answer
  the done page itself (not redirect to a signed-in page) and clear the cookie.
- A co-manager deleting their account must never touch the frame itself.
