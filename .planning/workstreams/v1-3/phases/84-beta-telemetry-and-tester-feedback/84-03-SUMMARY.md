---
phase: 84-beta-telemetry-and-tester-feedback
plan: 03
subsystem: console-fleet
tags: [attention, fleet-list, thresholds, i18n, phone-css]

requires: [84-02]
provides:
  - "companion/frame_attention.py: MISSED_THRESHOLD, BATTERY_LOW_BELOW, DROP_POINTS_PER_DAY, RECENT_S, reason codes + PRIORITY, Reason(code, n, severity), missed_in_a_row, battery_drop_points_per_day, update_failed, reasons_for"
  - "FleetRow.attention (tuple of Reason, default ())"
  - "fleet_frames_list: reason_text, attention_line, Needs attention / À surveiller group first"
  - "pairing._signals / _Signals: frame_signals' inputs kept whole (cfg, last check-in) for reuse"
affects: [84-04, 84-08]

tech-stack:
  added: []
  patterns:
    - "Attention reasons are closed codes + ints; wording lives in the list module"
    - "history.db opened read-only; any sqlite3.Error/OSError -> no reasons (not flagged)"

key-files:
  created:
    - companion/frame_attention.py
    - companion/test_frame_attention.py
    - companion/test_console_fleet_attention.py
  modified:
    - companion/console/pairing.py
    - companion/pages/fleet_page.py
    - companion/pages/fleet_frames_list.py
    - companion/i18n_fr/admin_fleet.py
    - companion/static/style-console-phone.css
    - companion/browser/test_browser_console_fleet.py
    - companion/browser/test_browser_console_feedback.py
    - pyproject.toml

key-decisions:
  - "The attention dot is red/amber by the first reason's severity, but its accessible word stays the frame's status word, so a frame reads the same word on Home and Fleet (existing parity tests); the reason is the visible caption"
  - "Running version for the failed-update check = fw_version of the latest check-in in history.db (FleetRow has no firmware for live frames)"
  - "Battery slope uses battery.fraction (float) so 5.0 vs 5.1 points/day is exact; rounded to 3 decimals against curve noise"
  - "' · +N' is a plain format, not a message (identical in EN and FR; the i18n test forbids identical catalogue values)"
  - "Crash/failed-wake 24 h edge filtered on parsed instants after a one-day fetch margin (same pattern as frame_health)"

requirements-completed: [TEL-01]

duration: 75min
completed: 2026-12-17
---

# Phase 84 Plan 03: Fleet "Needs attention" group Summary

**A markup-free `frame_attention.reasons_for` ranks each live frame's problems (failed update, crash, failed wake, missed check-ins, low battery, battery drop), and the Console Fleet list now opens with a "Needs attention · N" / "À surveiller · N" group showing one reason line per frame.**

## Accomplishments
- Thresholds fixed in code: 2 missed in a row (from `wake.next_wake_status`), battery `< 20 %`, drop `> 5.0` points/day over the 3 newest complete Paris days (today's bucket only with ≥ 3 readings), ≥ 1 crash or failed wake in the last 24 h, failed update until a strictly newer version runs (malformed version → reason stays).
- `_device_rows` fills `FleetRow.attention` for live frames with a first check-in, reusing the config and check-in `frame_signals` already loaded (`_signals`); pending, retired and never-seen frames are never flagged.
- List: attention group first (sorted by `sort_rows`), Live/Pending/Retired offsets shifted so the zebra runs on; caption `data-status="attention"` with the reason (and a `title` with the full line); search text carries status word and reason; owner not appended.
- Phone CSS (< 960px): `.fleet-frame-row--attention .row__text` becomes a column, so the reason sits on its own line; desktop keeps name and reason on one line (browser test at 390px and 1000px).

## Task Commits
1. **Task 1: attention reasons and thresholds** - `49dfcaf` (feat)
2. **Task 2: Needs attention group in the Fleet list** - `823b52e` (feat)

## Deviations from Plan

**1. [Rule 1] Dot accessible word kept as the status word.** The plan's error/warn colour is applied, but the dot's label is the frame status word: three `test_co_managers_page` parity tests (Home vs Fleet word) would otherwise break and the "one frame, one word" invariant of `frame_status` would be lost.

**2. [Rule 3] Running version read from history.db** instead of a FleetRow field (live rows carry no firmware). `reasons_for` keeps an optional `running_version` argument.

**3. Existing browser tests updated for the new group** (intended behaviour change): `test_browser_console_fleet` (the fixture frame reports a crash → 4 groups) and `test_browser_console_feedback` (the long-silent fixture frame now shows "40118 missed check-ins" in the attention group: group count 4, caption check reads the reason, and the one-line test lets an attention reason end in an ellipsis in the narrow desktop list column, the full text being the caption's `title`).

**4. [Rule 2] `companion/frame_attention.py` added to the mypy module list.**

## Verification
- `companion/test_frame_attention.py` (23) and `companion/test_console_fleet_attention.py` (9): pass.
- Console/Fleet browser and unit tests (`test_browser_console*.py`, `test_browser_fleet*.py`, co-managers, contrast, French fit, `test_console_*.py`, i18n, health fleet status): 1857 passed; one load flake (`test_console_resolves_only_colours_and_motion_the_app_already_uses`) passed on rerun.
- `test_suite_guards.py`, design-system drift: pass. `ruff`, `mypy` (104 files), comment-history and function-size (none over 80) gates: clean.
- The full companion suite was not run end to end (about 90 min here); only the Fleet/Console-related subset above.

## Follow-up for later plans
- A long-silent frame shows a large count ("40118 missed check-ins"); if that reads badly in the field, cap or reword it when the thresholds are tuned.

## Self-Check: PASSED
