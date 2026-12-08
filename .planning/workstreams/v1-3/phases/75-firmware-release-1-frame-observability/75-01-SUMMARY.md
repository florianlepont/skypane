---
phase: 75-firmware-release-1-frame-observability
plan: 01
status: complete
requirements: [DIAG-02]
---

# 75-01 Summary: firmware X-Diag formatter

- `firmware/main/diag_format.c/.h`: the pure X-Diag formatter, the Phase 72 reference formatter moved into the firmware tree with its behaviour unchanged. Snapshot type is `fp_diag_t` (the plan said `fp_diag_snapshot_t`; the reference's name was kept so the agreement driver did not change). The vocabularies are `extern const` arrays defined in the `.c` (with `FP_DIAG_STEP_COUNT` 15 and `FP_DIAG_STAGE_COUNT` 17) instead of `static const` in the header, so a file that includes the header without using both tables does not trip `-Wunused-const-variable` under `-Werror`. A NULL output or snapshot returns 0 with an empty string; a ring length above 8 is capped.
- `firmware/tests/test_diag_format.c`: grammar order, omission, clamps, ring of 8 sends newest 4, overlong ring length, out-of-vocabulary tokens (a network-name-like and an address-like string) never written, small buffer keeps whole keys only, NULL input, worst case under 256 bytes.
- `server/test_diag_firmware_agreement.py` now compiles `firmware/main/diag_format.c` with `-Werror` and reads the cap and vocabulary literals from the firmware files; every assertion is unchanged (8 passed).

Gates run: host firmware suites (29, all passed after fetching full history for the panel-diff check), the agreement and diag tests, `companion/test_suite_guards.py`, ruff, function size, comment history, SPDX headers.
