---
phase: 74-frame-preparation-from-the-admin-console
plan: 03
status: complete
provides:
  - the Prepare a frame page, the release files, the verdict and the commit routes
  - a new frame flashed from the page and registered only after the verified write
---

# Phase 74 Plan 03: Tracer: one new frame prepared from the console Summary

One new frame is flashed over USB from the browser, provisioned and registered after the verified write. The three failure paths register nothing: a refused chip, a bad read-back and a lost cable during the write. Evidence: `test_new_frame_is_flashed_then_registered_with_the_hash_of_the_secret_on_the_chip`, `test_bad_readback_registers_nothing` and `test_a_lost_cable_during_the_write_registers_nothing` in `companion/browser/test_browser_frame_prep_tracer.py`.

This record was written on 2026-12-11, when the phase was closed: the plan was executed and merged in #764, and no completion record was written at the time. What it delivered is described from the merged code and from the evidence in `74-VERIFICATION.md`.
