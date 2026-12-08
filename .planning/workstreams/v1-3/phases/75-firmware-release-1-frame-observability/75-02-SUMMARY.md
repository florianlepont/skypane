---
phase: 75-firmware-release-1-frame-observability
plan: 02
status: complete
requirements: [DIAG-02]
---

# 75-02 Summary: breadcrumb, ring and reset counter

- `firmware/main/diag_ring.c/.h` (pure, host-tested in `tests/test_diag_ring.c`): the failed-wake ring (8 entries of step index + 16-bit backoff, newest last, oldest dropped when full, unknown step refused, backoff clamped) and its 30-byte NVS blob (version byte, count, entries, CRC-32); a wrong length, version, count, CRC or step index decodes to an empty ring, erased flash included. Also the stage breadcrumb record (magic, stage index, checksum): random RTC contents and a torn write read as `none`.
- `firmware/main/diag_state.c/.h` (ESP-IDF glue): `RTC_NOINIT_ATTR` breadcrumb with `fp_diag_boot`, `fp_diag_previous_stage`, `fp_diag_stage_set`; `fp_diag_reset_count_update` (NVS u32, written only when `fp_reset_is_abnormal`); `fp_diag_ring_load`, `fp_diag_ring_record_failure` (one write), `fp_diag_ring_clear_stored` (one erase, only when non-empty). Nothing calls them yet: plan 75-03 wires them.
- `firmware/main/nvs_schema.h`: two new keys in the `skypane` namespace, `diag_rst_n` and `diag_ring`; no existing key changed. `firmware/VENDOR.md` lists the four new files.
- Deviation: the plan named `firmware/tests/check_nvs_golden.sh` for the new keys. That script checks the `secret` partition image the companion builds, not the default namespace, so it was not touched; nothing else holds a list of default-namespace keys.

Builds: `firmware/build.sh` for EE02 (1,376,256 bytes) and `SKYPANE_BOARD=second` for EE04 (1,114,112 bytes) both succeed, under the OTA slot gate of 2,182,348 bytes; `check_shared_boot_files.sh` OK on the two builds. No firmware behaviour changes in this plan.
