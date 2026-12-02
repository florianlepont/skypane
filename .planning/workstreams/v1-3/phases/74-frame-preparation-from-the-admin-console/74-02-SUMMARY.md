---
phase: 74-frame-preparation-from-the-admin-console
plan: 02
subsystem: firmware-registry
tags: [frame-set, partition-table, manifest, registry]
requires: []
provides:
  - server.firmware.frame_set (import_frame_set, manifest, file_path, available_releases, parse_partition_table, load_sets)
  - test-support/skypane_frame_set.py builders
  - real fw-v1.2.2 partition table fixture
affects: [server/firmware, pyproject.toml mypy list]
tech-stack:
  added: []
  patterns: [own JSON document beside the registry, content-addressed store, exact-hash allow-list lookup]
key-files:
  created:
    - server/firmware/frame_set.py
    - server/firmware/test_frame_set.py
    - test-support/skypane_frame_set.py
    - server/fixtures/frame_set/partition-table-fw-v1.2.2.bin
    - server/fixtures/frame_set/README.md
  modified:
    - pyproject.toml
requirements: [TOOL-01, TOOL-08]
status: complete
commits: 2
plan_head_before: 4eb0d3669c6db787d8224f093e227908a92b488f
plan_head_after: 2db07d56b4bc8ff48cb8af407cadc445168cd6f4
actuals:
  tokens: 11200   # chars/4 over the changed text files (the binary fixture excluded)
  tasks: 2
  commits: 2
---

# Phase 74 Plan 02: Frame-set core Summary

The registry can now hold, describe and serve the three boot files of a release per hardware type, with the offsets of nvs, otadata, secret and factory read from the real published partition table; nothing else (registry documents, images, routes, deploy) changed.

## Commits (branch phase-74-02-frame-set-core, not pushed)

- 3d64e3f9 test: add the published partition table and builders for frame-set tests
- 2db07d56 feat: store and describe the boot files of a release per hardware type

## Task 1: fixture and builders

- Downloaded `partition-table-fw-v1.2.2.bin` with `gh release download fw-v1.2.2` into an empty scratch directory and copied it unchanged: 3072 bytes, SHA-256 `2757bae8f837c4c458b32babf7c5191a3b7f71c8be0c7d6a1fbb9b5eecb70828` (the same value is in the fixture README and equals the committed file).
- Re-verified independently (entries decoded with a throwaway script): nvs 0x9000/0x6000, otadata 0xf000/0x2000, phy_init 0x11000/0x1000, nvs_keys 0x12000/0x1000, secret 0x13000/0x3000, factory 0x20000/0x250000, ota_0 0x270000/0x250000, ota_1 0x4c0000/0x250000; the MD5 entry (0xEBEB) matches the MD5 of the eight entries before it; the rest to 0xC00 is 0xFF. This agrees with the previous attempt.
- `test-support/skypane_frame_set.py`: `bootloader_bytes`, `ota_data_bytes`, `real_partition_table`, `corrupt_table` (ten variants: flipped entry byte, flipped MD5 byte, no MD5 entry, trailing garbage, truncated, extended, and the table without secret, nvs, otadata or factory with the MD5 recomputed so only the missing partition is wrong), `write_tag_dir`.

## Task 2: `server/firmware/frame_set.py`

- Storage: `firmware/frame-sets.json` (`{"schema": 1, "sets": {type: {tag: entry}}}`, written only here, under `registry.registry_lock`, through `atomic_io.atomic_write`) and `firmware/frame-set/<sha256>.bin` (content-addressed, shared between types, a damaged stored file is repaired by the next import). A document that exists but cannot be parsed stops a write instead of being replaced.
- `import_frame_set(state_dir, type, tag, source_dir, now=None)`: names built from the validated tag only, size-capped reads that refuse symlinks; table must be 3072 bytes, entries parsed, MD5 entry verified, nothing after it but 0xFF, required partitions present with the expected type/subtype, sector aligned, outside the boot area, non-overlapping, and inside the flash size read from the bootloader header. Bootloader: 0xE9 magic, chip id 9 (esp32s3), known flash-size nibble, at most 0x8000 bytes. ota_data: exactly the otadata partition size and all 0xFF. Returns "added" or "exists"; a different set for a registered (type, tag) is refused. All errors are `FrameSetError` with fixed text; nothing is stored when anything is refused.
- `manifest(state_dir, type, tag)`: `hardware_type`, `release`, `files` (list of `name`/`offset`/`size`/`sha256` in the order bootloader 0x0, partition_table 0x8000, ota_data at the parsed otadata offset, app at the parsed factory offset), `regions` (secret and nvs), `chip` (`family`, `flash_mb`). None for an unknown release, bench release, missing or oversized app image, missing stored file, type without a set, unavailable or simulated type, or a malformed tag.
- `file_path(state_dir, name)`: only a bare lower-case 64-hex name that belongs to a registered set of an available type, or to the app image of a non-bench release of such a set; otherwise None (upper case, 63 characters, trailing newline, `.bin`, path separators, `..`, query text, non-strings, unregistered hashes, bench apps, apps of releases without a set).
- `available_releases(state_dir)`: `{type: [{version, released_at, size, sha256}]}` for every available non-simulated type (a type with nothing to flash maps to an empty list), newest build first, only releases with an app image, a frame set and a complete store; the second type appears only with `SKYPANE_ENABLE_SECOND_HARDWARE=1`.
- Added to `[tool.mypy] files` in `pyproject.toml`.

## Verification (all run with real arguments, from the worktree)

- `pytest server/firmware/test_frame_set.py`: 45 passed. The plan's `-k "real_table or tampered_table or manifest_shape or file_path_allow_list or available_releases"` selection passes with well over five tests.
- `pytest server/firmware stub-server/test_measured_fields_freeze.py stub-server/test_pairing_freeze.py`: 350 passed.
- `ruff check .`, `mypy` (75 source files), `scripts/check_function_size.py check --max 80` over the plan's directory list (4114 functions, none over 80), `scripts/check_comment_history.py check`, `scripts/check_spdx_headers.py check`: all exit 0.
- Non-vacuity: four mutations of the module (skip the MD5 comparison, lower-case the lookup name, serve bench apps, accept simulated types) each made at least one test fail; the module was restored byte-for-byte afterwards.
- `./scripts/run-all-tests.sh` (coverage included): coverage gate reached (96.44 percent against the 96.0 floor). Result 18095 passed, 217 failed, 38 errors, none in a file this plan touched. See below.

## Full-suite failures (not caused by this plan)

No failing or erroring test file overlaps the five new files or `pyproject.toml`'s one-line mypy entry. By file: `server/test_golden_giant_render.py` (84), `server/test_golden_render.py`, the mask and pairing image tests, `companion/test_display_looks.py`, `companion/test_theme_preview_profile.py` (macOS font rendering, as the instructions anticipated); `deploy/tests/test_activate.py` (63), `test_mac_pull.py`, `test_install_backup_key.py`, `test_backup.py` (deploy scripts on macOS); about 45 `companion/browser/*` tests (local Chromium rendering). The 38 errors (`companion/test_static_cache.py`, `test_place_map_assets.py`, `test_route_removed_locations.py`, `test_status_pages_02.py`) passed when those files were re-run on their own (load-related fixture setup under the full parallel run); `companion/test_app_server_fixture.py` has two failures that read `/proc`, which does not exist on macOS. I did not re-run any of these on origin/main (no other worktree was created); the evidence they are not regressions is that they share no file with this change.

## Deviations from Plan

None in behaviour. Small additions inside the plan's intent, listed for the reviewer:

- [Rule 2 - hardening] The importer already refuses a different set for a registered (type, tag), validates the bootloader header and the ota_data image, refuses symlinked sources and caps reads. The plan said a later import plan adds the bootloader and ota_data validation and immutability; they are here because the manifest needs the chip family and flash size from the bootloader and because storing unvalidated boot files would weaken the threat mitigation. The interfaces are as planned, so the later plan only adds the deploy hook and CLI.
- The release note about the manifest `files` shape (a list with a `name` field rather than a mapping) is a choice the plan left open; the later route and page plans consume it as such.
- `available_releases` keeps a type with no flashable release as an empty list instead of omitting it, so a picker can say "no release yet".

## Known Stubs

None.

## Threat Flags

None. The new surface is storage and a lookup function; no route, endpoint or schema was added. T-74-05 (path traversal), T-74-06 (hostile table) and T-74-07 (registry rewrite losing the set) are covered by the allow-list, tampered-table and registry-rewrite tests.

## Not run / limits

- No push, PR, merge, deploy or workflow; no serial port or hardware touched.
- The `.planning` workstream files (STATE.md, ROADMAP.md, REQUIREMENTS.md) were not updated: this branch is cut from main without the planning tree (the planning copy lives on branch phase-74-docs), and the caller asked for the SUMMARY outside the repository.

## Self-Check: PASSED

Files found: server/firmware/frame_set.py, server/firmware/test_frame_set.py, test-support/skypane_frame_set.py, server/fixtures/frame_set/partition-table-fw-v1.2.2.bin, server/fixtures/frame_set/README.md. Commits 3d64e3f9 and 2db07d56 are on the branch; `git rev-list --count` from the recorded base is 2; `git status` is clean.
