---
phase: 87-photo-rendering-pipeline
plan: 01
subsystem: photo
tags: [pillow, jpeg, exif, icc, ingest, security]

requires: []
provides:
  - "server/photo package marker (imports nothing, must never import server.plane)"
  - "server.photo.ingest.normalise(data: bytes) -> bytes: upright, sRGB, <=1600 px, metadata-free baseline JPEG, in memory"
  - "PhotoRefused(ValueError) with reason codes format / too_many_pixels / undecodable"
  - "Constants OPEN_FORMATS, ACCEPTED_FORMATS, PHOTO_MAX_PIXELS=60_000_000, STORED_LONG_SIDE=1600, STORED_QUALITY=85"
affects: [87-04 pyproject registration, 89 upload route]

tech-stack:
  added: []
  patterns:
    - "Header-only pixel cap checked on im.size before any load(); Pillow globals never touched"
    - "Image.frombytes rebuild before encode so no info-dict metadata reaches save()"
    - "Tests build every image with Pillow inside the test; JPEG marker scan as the metadata proof"

key-files:
  created:
    - server/photo/__init__.py
    - server/photo/ingest.py
    - server/photo/test_ingest.py
  modified: []

key-decisions:
  - "16-bit greyscale PNG (I;16 or I) is always scaled from 0..65535 to 8-bit; PNG produces mode I only from 16-bit data"
  - "ICC conversion applies to RGB, CMYK and L sources; any PyCMSError/OSError/ValueError falls back to convert('RGB')"
  - "Decode failures after a successful open (truncated JPEG) are REASON_UNDECODABLE; open failures are REASON_FORMAT"

patterns-established:
  - "Photo tests live inside server/photo/ like server/pairing/"

requirements-completed: [PHOTO-03]

duration: 25min
completed: 2026-12-19
---

# Phase 87 Plan 01: Photo Ingest Summary

**`server.photo.ingest.normalise()` turns any JPEG/MPO/PNG/WebP upload into an upright, sRGB, at most 1600 px, pixels-only baseline JPEG in memory, refusing other formats, broken files and pictures above 60 MP (checked before decode) with stable reason codes.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-19
- **Tasks:** 2/2
- **Files created:** 3

## Accomplishments

- Ingest follows the researched order: allow-listed open, format check, header pixel cap, JPEG `draft()`, ICC read, `exif_transpose`, `_to_srgb`, LANCZOS thumbnail, `frombytes` rebuild, JPEG q85 optimised with no metadata arguments.
- 33 behaviour tests on synthetic images: all eight EXIF orientations, marker scan (only E0/DB/C0/C4/DD/DA, no Exif/GPS/ICC_PROFILE/MPF/XMP/comment bytes), long-side and aspect, nine accepted inputs (RGB/CMYK JPEG, two-frame MPO, RGBA PNG on white, 16-bit PNG mid-grey kept, P+transparency, still and animated WebP, L PNG with RGB ICC), seven refused inputs (GIF, BMP, TIFF, random, empty, HEIC-like, truncated JPEG), 64 MP PNG refused with `ImageFile.load` never called, no file written (cwd/TMPDIR listing and write-mode `open` guard), `Image.MAX_IMAGE_PIXELS` unchanged, package marker loads only `server` and `server.photo`.

## Measurements

- Synthetic 4032x3024 JPEG with EXIF orientation 6, GPS, Make/Model, ICC, XMP and comment: input 208,845 bytes, stored copy 16,883 bytes at 1200x1600 (a flat synthetic image; a real photo will be far larger, about 300 KB expected per D-01).
- Ingest time for that input on this container: 0.10 s minimum, 0.15 s median over 5 runs (Python 3.13, Pillow 13.0.0).

## Task Commits

1. **Task 1: Ingest behaviour tests (RED)** - `2736a6b` (test)
2. **Task 2: Implement server/photo/ingest.py (GREEN)** - `97e4eac` (feat)

## Verification

- `pytest server/photo -q -x`: 33 passed
- `mypy --strict --follow-imports=silent server/photo/ingest.py`: no issues
- `ruff check server/photo`, `check_function_size.py check --max 80 server`, `check_comment_history.py check`, `check_spdx_headers.py check`: all pass
- Plane goldens, measured-fields freeze and import boundaries (`server/test_golden_render.py server/test_golden_giant_render.py stub-server/test_measured_fields_freeze.py server/test_import_boundaries.py`): 437 passed
- `git diff --stat HEAD -- server/plane server/fixtures/golden server/panel_format.py stub-server/measured_fields_freeze.json`: empty

## Deviations from Plan

- Extra test cases beyond the plan's list (empty input, HEIC-like header, a portrait 1000x3000 long-side case, a `MAX_IMAGE_PIXELS` unchanged check). No behaviour change.
- Test helper `mean_rgb` uses `ImageStat` because `Image.getdata` is deprecated in Pillow 13 (removal in 14); folded into the GREEN commit.
- `server/photo/ingest.py` and the test are not yet in `pyproject.toml`'s mypy list or coverage omit: plan 87-04 Task 2 owns that registration.

## Known Stubs

None.

## Self-Check: PASSED

- server/photo/__init__.py, server/photo/ingest.py, server/photo/test_ingest.py exist
- Commits 2736a6b and 97e4eac exist on claude/project-thread-3iexwt
