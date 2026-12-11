---
phase: 75-firmware-release-1-frame-observability
plan: 05
status: complete
requirements: [DIAG-02]
---

# 75-05 Summary: owner bench session

Run on 2026-12-11 with the owner at the bench, EE04 against a bench server on the owner's Mac. All seven checks of `75-BENCH-CHECKLIST.md` passed; results and deviations are in `hardware/BRINGUP-LOG.md` ("Frame observability bench (2026-12-11)"), header values in `hardware/logs/xdiag-bench-ee04-2026-12-11.txt`.

- Panic, task watchdog, interrupt watchdog and simulated brownout each arrived on the first check-in of the healthy build as `cs=wifi` with `rr` 4, 6, 5 and 9, the restart count rising, the ring holding the `reset` entries, and a `crash` row stored per fault.
- The report clears after delivery: the next check-in carries `cs=none` and no `fw=`; heap minima appear from the first deep-sleep wake on.
- Wi-Fi outage: `wr=201` (no access point found), `ch=11`, `fw=wifi:1`, then `wr=0` and no ring.
- Eight captured header values hold only the grammar's keys and numeric or step values, all parse with the server parser, nothing dropped.

Deviations: one failed Wi-Fi wake instead of two or three (back-off), brownout simulated rather than a real supply sag (owner's choice), EE02 header capture left to the live frame's first check-ins after the release (75-06). Side findings: the server de-duplicates identical events per day; the bench server's `--sleep` is overridden by the frame's `wake_interval_s` (runbook corrected); the version label is cut to 31 characters.

Checklist boxes: results recorded by the assistant from the session evidence, boxes left for the owner to tick.
