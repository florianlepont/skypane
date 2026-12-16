---
phase: 86-account-and-data-deletion
plan: 01
status: complete
requirements: [DEL-03]
---

# 86-01 Summary: audit-log redaction (schema 7)

- `fleet.db` schema 7 (`_migrate_v7`, step `audit-redaction-of-deleted-users`) replaces the `audit_log_no_update` trigger: an UPDATE is refused unless the only changes are the actor label or target id becoming `deleted user #<id>`, the detail gaining that label, or the source IP being cleared. DELETE stays refused. The migration touches no row.
- `fleet_db.redact_user_in_audit(conn, user_id, email)` redacts every row the person acted on or that names their address (case ignored), clears the source IP of their own rows, and returns the count. Idempotent.
- Tests: `server/test_audit_redaction.py` (every non-redaction update refused, DELETE refused, v6 upgrade keeps rows, redaction reaches label, target and detail and nothing else). Schema-version expectations moved from 6 to 7 in the migration, backup and calibration tests.
- `ARCHITECTURE.md`: audit-log paragraph and the state table's `user_version`.
- Core test group green locally (18622 passed); ruff, mypy, function size, comment history pass.
