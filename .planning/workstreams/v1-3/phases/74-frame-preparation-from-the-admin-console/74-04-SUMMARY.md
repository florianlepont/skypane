---
phase: 74-frame-preparation-from-the-admin-console
plan: 04
status: complete
provides:
  - import and validation of a release's boot files per hardware type and tag
  - the check that both boards share the boot files
---

# Phase 74 Plan 04: Frame-set import complete Summary

A release's bootloader, partition table and OTA data are imported as a frame set per hardware type and tag, validated before anything is stored, and a CI job checks that both boards share the boot files. Evidence: `test_bad_boot_files_are_refused` and `test_tampered_table_is_refused_and_nothing_is_stored` in `server/firmware/test_frame_set.py`, and `test_import_bench_refuses_another_signing_key_unless_explicitly_allowed` in `server/firmware/test_firmware_cli.py`.

This record was written on 2026-12-11, when the phase was closed: the plan was executed and merged in #762, and no completion record was written at the time. What it delivered is described from the merged code and from the evidence in `74-VERIFICATION.md`.
