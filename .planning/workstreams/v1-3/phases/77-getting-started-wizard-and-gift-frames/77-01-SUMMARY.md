---
phase: 77-getting-started-wizard-and-gift-frames
plan: 01
tags: [fleet-db, frame-prep, account]
key-files:
  - companion/static/frame-prep/nvs-image.js
  - server/fleet_db_migrations.py
  - server/fleet_ops.py
  - companion/account_name.py
  - companion/pages/account_name_page.py
status: complete
pull_request: 1082, 1084
commits: 3db9329, ee72fc3
completed: 2026-12-15
---

# 77-01 Summary: claim token at preparation, names on accounts

Landed in PRs #1082 (3db9329) and #1084 (ee72fc3), 15 Dec 2026.

- Preparation writes a 26-character base32 claim token as NVS key `claim` after `enrol_secret` and `api_base`; only its SHA-256 leaves the browser, stored as `pending_devices.claim_sha256` (fleet.db schema 6, migration tested).
- Golden NVS vectors regenerated with `esp-idf-nvs-partition-gen==0.1.5` (matches IDF 5.3.1); a firmware without `claim` still boots.
- `users.first_name` / `last_name` added; the Account page gains a Name row and a "Votre nom" dialog (mockup approved 15 Dec 12:01). Existing users have them empty.
- The token never reaches a log, audit row, label or page (leak scanner extended).
