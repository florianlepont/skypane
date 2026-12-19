---
phase: 88-frame-profile-and-mode
plan: 01
subsystem: database
tags: [fleet-db, meta, audit, device-config, companion, i18n]

requires: []
provides:
  - server/frame_profile.py — frame_profile:<mac> meta row, plane default, audited set_profile, unaudited write_profile, effective_mode, may_choose_mode
  - device_config display_mode — read (plane unless exactly "photo"), carried forward by every save, written only at "photo", no writer, not a render input
  - companion Device.frame_profile (trailing field, default plane) and device_scope.photo_mode(device)
  - companion/frame_profile_text.py + companion/i18n_fr/frame_profile.py — shared bilingual profile words
  - test-support/frame_profile_support.py — set_frame_profile / clear_frame_profile for tests
affects: [88-02, 88-03, 88-04, 88-05, 88-06, 88-07, 88-09, 88-10, 91]

tech-stack:
  added: []
  patterns:
    - "Per-frame admin setting as a MAC-keyed fleet.db meta row, fail-safe normaliser, audited change in one transaction (copy of frame_calibration)"
    - "device_config key read+carried forward but omitted at its default, with no save parameter"

key-files:
  created:
    - server/frame_profile.py
    - server/test_frame_profile.py
    - server/test_device_config_display_mode.py
    - companion/frame_profile_text.py
    - companion/i18n_fr/frame_profile.py
    - companion/test_device_scope_frame_profile.py
    - test-support/frame_profile_support.py
  modified:
    - server/device_config.py
    - server/test_import_boundaries.py
    - server/test_redraw_policy.py
    - server/test_config_history.py
    - server/test_retired_notifications.py
    - server/test_update_settings.py
    - companion/device_scope.py
    - companion/test_device_scope.py
    - companion/test_config_page_02.py
    - companion/test_i18n.py
    - pyproject.toml

key-decisions:
  - "device_config defines its own DISPLAY_MODE_* constants instead of importing server.frame_profile: the import would pull fleet_db, hardware and migrations into a leaf module"
  - "set_profile to the value the frame already reads as (including plane with no row) writes neither row nor audit"
  - "frame_profile.name_photo / option_photo / audit_change added to the i18n 'unchanged in French' allowlist (Photo and '%s → %s' are identical in French)"

requirements-completed: [PROF-01, PROF-02, PROF-04]

duration: ~45min
completed: 2026-12-19
---

# Phase 88 Plan 01: Frame profile foundation Summary

**MAC-keyed `frame_profile:<mac>` store with plane fail-safe and audited change, a read-only `display_mode` in device_config, and `Device.frame_profile` + `photo_mode()` in the companion — no visible behaviour change for any existing frame**

## Performance

- **Tasks:** 3 of 3
- **Files:** 7 created, 11 modified

## Accomplishments
- `server/frame_profile.py` (stdlib + `server.fleet_db` only, in the mypy list right after `frame_calibration.py`): constants, `normalise_profile`, `profile_of`, `fleet_profiles` (one query, bad MAC/value left out), `write_profile` (caller's transaction, no audit), `set_profile` (one `frame.profile` audit row with `{old, new}`, target `device`/`pending`, no-op when unchanged), `effective_mode`, `may_choose_mode`. Import-boundary test proves it loads nothing beyond what `server.fleet_db` loads.
- `load_device_config` returns an eighteenth key `display_mode`; `_merged_config` carries a stored `"photo"` forward and otherwise writes no key; `save_device_config` has no `display_mode` parameter; `RENDER_INPUT_KEYS` unchanged and pinned by test, signatures of stored configs unchanged.
- `companion.device_scope`: `Device` gains trailing `frame_profile` (default `"plane"`); `_fleet_rows` returns `(rows, margins, profiles)` on one read-only connection; a failing profile read yields `{}` (all plane) and keeps rows; `photo_mode(device)` reads device_config only for a Both frame.
- Shared wording (12 ids, `frame_profile.*`) in English and French; `name()` / `option_text()` helpers.

## Task Commits
1. **Task 1: frame_profile module + tests + env** — `255524c`
2. **Task 2: device_config display_mode** — `d89de78`
3. **Task 3: companion Device.frame_profile, photo_mode, wording, test helper** — `4853db8`

## Test environment (reuse in later plans; not committed)
```bash
pip install --require-hashes -r server/requirements-dev.txt
# Playwright 1.66 expects chromium revision 1259; /opt/pw-browsers has 1243
mkdir -p /tmp/pw-browsers && cd /tmp/pw-browsers
ln -sfn /opt/pw-browsers/chromium-1243 chromium-1259
ln -sfn /opt/pw-browsers/chromium_headless_shell-1243 chromium_headless_shell-1259
ln -sfn /opt/pw-browsers/ffmpeg-1011 ffmpeg-1011
export PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers
SKYPANE_REQUIRE_BROWSER=1 python3 -m pytest -q companion/browser/test_browser_frame_prep_tracer.py -x   # 12 passed
```

## Verification run
- `server/test_frame_profile.py` + `server/test_import_boundaries.py`: 361 passed
- Task 2 verify set (display_mode, redraw_policy, golden renders, measured-fields freeze): passed, no fixture regenerated; every test file referencing `load_device_config` (72 files, browser tests included): 2420 passed
- `companion/test_device_scope_frame_profile.py`, `test_i18n.py`, `test_device_scope*.py`, suite guards and Device-constructing tests: passed
- `ruff check .`, `python3 -m mypy` (353 files), `check_function_size.py check --max 80 …`, `check_comment_history.py check`: clean

## Deviations from Plan
- **[Rule 3 - Blocking] Existing key-count tests updated:** `test_retired_notifications.py` (17→18), `test_update_settings.py` (17→18), the full-dict expectations in `test_config_history.py` and `companion/test_config_page_02.py` (+`"display_mode": "plane"`), and `companion/test_device_scope.py`'s `Device._fields` pin (+`frame_profile`).
- **[Rule 3 - Blocking] i18n allowlist:** three ids whose French equals the English added to `_UNCHANGED_IN_FRENCH`.
- **device_config local constants** rather than importing `server.frame_profile` (plan allowed this for a cycle; chosen to keep device_config a leaf module). Same words; `normalise_display_mode` added as planned.
- The plan's "settings_signature(load) == settings_signature(raw fixture)" check was written against a real saved file (the file's `BASE_CFG` is not a valid stored config — its theme/calendar values normalise differently), plus a check that a loaded config's signature equals its signature without `display_mode`.

## Issues Encountered
None outstanding.

## Next Phase Readiness
Plans 02-07, 09, 10 can import `server.frame_profile`, read `Device.frame_profile` / `device_scope.photo_mode`, use `frame_profile_text`, and seed with `frame_profile_support.set_frame_profile(root, "d_…"|"p_…", profile)`.
