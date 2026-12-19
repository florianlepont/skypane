---
phase: 87-photo-rendering-pipeline
plan: 03
subsystem: ci
tags: [ci, guard, images, exif, privacy]

requires: []
provides:
  - "scripts/check_image_files.py: check / list / add over `git ls-files` (staged files included)"
  - "scripts/data/image_files.json: baseline of the 237 images tracked today, path -> sha256 + provenance"
  - "CI step 'Image file guard (no photographs, baseline only)' after the comment-history guard"
affects: [87-05 trial CLI, 89 photo upload, 91 photo browser tests, 94 repository visibility]

tech-stack:
  added: []
  patterns:
    - "Image files enter the repository only through a reviewed baseline entry with a provenance string"
    - "Camera EXIF (Make, Model, GPSInfo) fails CI even for a baselined file"
    - "Tests generate the images they need; nothing is committed for them"

key-files:
  created:
    - scripts/check_image_files.py
    - scripts/data/image_files.json
    - test-support/test_check_image_files.py
  modified:
    - .github/workflows/ci.yml
    - CONTRIBUTING.md

key-decisions:
  - "`add` refuses an empty provenance and a path that is not a tracked image (exit 2)"
  - "Images Pillow cannot open skip the EXIF check but still need a baseline entry"
  - "Findings print as `<reason>: <path>`, one per line, like the other guards"

patterns-established:
  - "Throwaway git repository guard tests call `main(['--repo', ..., '--baseline', ...])` so the real tree is never touched"

requirements-completed: [FIT-04]

duration: 15min
completed: 2026-12-19
---

# Phase 87 Plan 03: Image-file CI guard Summary

**CI now refuses any tracked image that is not in the reviewed baseline or has changed since review, and any image carrying camera EXIF, so no photograph or artist image can land in the public repository by accident.**

## Performance

- **Duration:** about 15 min
- **Completed:** 2026-12-19
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- `scripts/check_image_files.py` with `check`, `list` and `add`; extensions jpg, jpeg, png, webp, gif, heic, heif, avif, tif, tiff, bmp, mpo in any letter case.
- Findings: `not in baseline`, `content changed`, `stale entry`, `camera EXIF (...)`; exit 0 clean, 1 findings, 2 bad baseline.
- Baseline of all 237 tracked images, each with a provenance note pointing at its VENDOR or README where one exists.
- 21 guard tests over throwaway git repositories, all images generated with Pillow.

## Baseline count per top-level directory

| Directory | Images | Provenance |
|-----------|--------|-----------|
| `.planning/` | 151 | spike renders/screenshots (107), design-brief renders (28), quick-task verification screenshots and previews (16) |
| `server/` | 75 | 70 generated aircraft illustrations + 3 vendored icon rasters (`server/assets/icons/VENDOR.md`), 2 enclosure-CAD renders (`server/assets/setup/VENDOR.md`) |
| `companion/` | 8 | companion static assets |
| `firmware/` | 2 | setup-portal pictures (`firmware/VENDOR.md`) |
| `docs/` | 1 | panel preview used by README.md |
| **Total** | **237** | |

**Camera-EXIF files found:** none. Every tracked image was opened with Pillow before baselining; none has Make, Model or GPSInfo.

## Task Commits

1. **Task 1: Guard tests (RED)** - `6ad4bf6` (test)
2. **Task 2: Guard, baseline, CI step (GREEN)** - `0e384d6` (feat)

## Verification
- `pytest test-support/test_check_image_files.py`: 21 passed
- `scripts/check_image_files.py check`: exit 0 on the repository
- ruff, function-size (max 80), comment-history and SPDX guards: clean
- `deploy/tests` and `scripts/test_ci_path_filter.py`: all pass (after the CONTRIBUTING fix below); `ci_shards.py check --browser-shards 6 --core-shards 2`: ok
- `companion/test_suite_guards.py`: 897 passed

## Deviations from Plan

**1. [Rule 3 - Blocking] CONTRIBUTING.md names the new gate**
- **Found during:** Task 2 verification
- **Issue:** `deploy/tests/test_docs.py::test_contributing_names_every_script_gate_of_the_static_job` requires every script run in CI's static job to be named in CONTRIBUTING.md.
- **Fix:** Added `scripts/check_image_files.py check` to the pre-PR command list and "image-file" to the static-job gate list.
- **Committed in:** `0e384d6`

## Issues Encountered
None.

## Next Phase Readiness
- Plan 87-05's trial CLI must keep the owner's photos outside the repository; the guard now catches them if one is ever staged.
- Phase 91: photo Playwright tests must not upload screenshots or traces (CI `upload-artifact` steps).

## Self-Check: PASSED
