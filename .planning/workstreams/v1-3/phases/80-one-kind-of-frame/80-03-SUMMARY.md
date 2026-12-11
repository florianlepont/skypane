---
phase: 80-one-kind-of-frame
plan: 03
subsystem: contract
requires: [80-01]
provides:
  - no `state_path` of `.`, no live device context, no `is_live`, no live-macs record, no legacy render or poll path, and no live-frame wording in code, strings, tests or documents; each removed test is replaced by a test of the uniform behaviour
  - the empty-fleet rules: a server on an empty folder serves no frame, `poll_loop` with no frame exits 0 with a message
key-files:
  - server/device_dirs.py
  - server/fleet_db.py
  - companion/device_scope.py
  - deploy/activate.sh
---

# Plan 80-03 summary: the contract

Delivered in small pull requests, all merged and deployed: #880, #884, #886, #888, #893, #897, #903, #906, #910, #920 (companion), #922 (base server paths), #921 (documents). Follow-ups: #923 removes the Overdue Home status (a frame is "No contact" at twice its wake interval, before the late-wake threshold, so it could never show), #924 makes the metrics back-fill read only `devices/` frames, #925 raises the companion server's connection backlog (a burst of preview requests was reset under load; it made several browser tests flaky), #926 fixes the System view store test's clock.

Left on purpose: the `DEFAULT '.'` of `devices.state_path` (first schema migration, nothing writes it) and the legacy registry import in `fleet_migrate`, which now registers an ordinary frame. Files of the old frame left at the production state root were set aside by the owner; nothing reads them.
