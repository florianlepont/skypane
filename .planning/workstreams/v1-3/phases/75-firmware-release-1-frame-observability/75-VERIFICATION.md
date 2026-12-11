---
phase: 75-firmware-release-1-frame-observability
verified: 2026-12-11T21:00:00Z
status: passed
score: 2/4 success criteria met as written, 2/4 met with owner-accepted deviations
requirements: [DIAG-02, DIAG-05]
overrides_applied: 2
overrides:
  - criterion: 3
    decision: "Energy bound closed by the owner without measurement (2026-12-11): the release also carries the energy bundle"
  - criterion: 4
    decision: "Release carries the energy bundle besides observability; soak shortened to a few hours (owner, 2026-12-11)"
behavior_unverified: 1
behavior_unverified_items:
  - truth: "A frame whose update fails keeps its previous firmware, and a frame takes a promoted release through the recommended pointer on its own"
    why_human: "Both frames installed fw-v1.2.3 by an administrator schedule before the promotion and no update failed; the first frame that is behind when a release is recommended will show it"
covered_files:
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-01-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-01-SUMMARY.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-02-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-02-SUMMARY.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-03-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-03-SUMMARY.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-04-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-04-SUMMARY.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-05-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-05-SUMMARY.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-06-PLAN.md
  - .planning/workstreams/v1-3/phases/75-firmware-release-1-frame-observability/75-06-SUMMARY.md
  - hardware/BRINGUP-LOG.md
  - hardware/logs/xdiag-bench-ee04-2026-12-11.txt
  - firmware/main/diag_format.c
  - firmware/main/diag_ring.c
  - firmware/main/diag_state.c
  - server/diag_report.py
  - hardware/wakeclaim.py
---

# Phase 75 verification

| # | Success criterion | Verdict | Evidence |
|---|-------------------|---------|----------|
| 1 | Diagnostics of each frame show crash cause, heap minima, Wi-Fi reason and channel, failed-wake ring, panel faults; panic, watchdog and brownout appear with the right cause on a bench frame | Met | 75-05 bench, all seven checks passed (`hardware/BRINGUP-LOG.md`, "Frame observability bench (2026-12-11)"); production `device_health` rows of both frames carry the `diag_*` columns on `fw-v1.2.3` (75-06-SUMMARY). Brownout simulated in a bench build (owner's choice, no lab supply) |
| 2 | No header of either type carries SSID, BSSID, password or location | Met | EE04: eight captured values in `hardware/logs/xdiag-bench-ee04-2026-12-11.txt`, all parsed by the server, no `diag_dropped`. EE02: the live frame's production rows hold only the grammar's numeric and stage fields; the server parser drops any value outside that grammar, so nothing else can be stored |
| 3 | Energy cost measured before and after (48 h each side) and within the agreed bound | Deviation accepted by the owner | Not measured: the release also carries the energy bundle, so the comparison could not isolate `X-Diag`. The owner closed it without measurement on 2026-12-11. The tool (`wakeclaim.py bound`, 75-04) is ready |
| 4 | Release carries only observability; EE04 first, then live frame, then promotion; frames keep cadence, network, image and `X-Wake-Stats`; a failed update keeps the previous firmware | Met except "only observability" | Order kept (EE04 13:15 UTC, live frame 13:44 UTC, promotion ~20:45 UTC after a pause drill). Both frames healthy on the release. The release also carries the energy bundle. No update failed, so keeping the previous firmware was not exercised; it is covered by the earlier OTA validation and the policy tests |

DIAG-02: complete. DIAG-05: closed by the owner's decision, not measured.
