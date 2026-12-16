---
phase: 83-faster-frame-check-ins
plan: 05
status: complete
requirements: [CHK-05]
completed: 2026-12-16
---

# 83-05 Summary: failure backoff capped at 1 hour

## Done

- Host tests first: `firmware/tests/test_backoff.c` now expects 300, 600,
  1200, 2400, then 3600 s for every further failure, with no overflow at
  `n = 255`; it failed on the old 6 h cap, then passed.
- `firmware/main/backoff.c`: `BACKOFF_MAX_S = 3600`, cap reached at `n >= 4`.
- `firmware/tests/test_sleep_decision.c` follows the new ceiling (the
  composed sleep plan reuses the same curve).
- Docs: `ARCHITECTURE.md` backoff paragraph, `firmware/backoff.h`,
  `firmware/VENDOR.md` (auth/enrol back-off range).
- `sh firmware/tests/run_host_tests.sh`: 44 suites, all pass. Both board
  builds run in CI (`firmware.yml`) on the PR.

## Left (owner-gated)

- Task 3, release: fw-v1.2.9 carries this change and the Phase 77
  first-setup pages (PR 1098, merged). Tag, sign and publish from the
  owner's Mac, then a deploy run to import it, then offer to the EE04 first.
  Waits for the owner's go.

## Closure (2026-12-16)

The owner closed Phase 83 on 2026-12-16. The code is on main; the release
itself is not a Phase 83 step any more: the cap reaches the frames with the
next firmware release, fw-v1.2.9, together with the Phase 77 frame pages.
