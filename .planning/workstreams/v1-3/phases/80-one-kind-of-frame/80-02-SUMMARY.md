---
phase: 80-one-kind-of-frame
plan: 02
subsystem: reassign
requires: []
provides:
  - reassigning any frame keeps its settings, history and gallery and removes its co-managers; the Console Reassign dialog has one variant
key-files:
  - server/fleet_ops.py
  - companion/pages/fleet_dialogs.py
---

# Plan 80-02 summary: reassign keeps data

Delivered in #877 (merged, deployed). The location-privacy rule it touched is recorded in its pull request.
