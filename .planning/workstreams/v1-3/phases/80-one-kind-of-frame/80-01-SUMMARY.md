---
phase: 80-one-kind-of-frame
plan: 01
subsystem: deploy-data-move
requires: []
provides:
  - the former live frame's state moved from the state root into `devices/<id>/` by an idempotent, backed-up deploy step, with a documented rollback
key-files:
  - deploy/activate.sh
  - server/device_dirs.py
---

# Plan 80-01 summary: the data move

Delivered in #875 (merged, deployed). The move ran in production on 2026-12-09 at 20:24Z and finished with status `done` for the one live frame.

The old serving code kept writing to the state root for about two hours after the move (20:24 to 22:09Z); those rows are not in the frame's own history. The step and its record file were removed by 80-03 once nothing read them.
