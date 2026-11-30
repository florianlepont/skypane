# Phase 71: Battery History Retention and Fleet Read-Out - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-11-29
**Phase:** 71-battery-history-retention-and-fleet-read-out
**Areas discussed:** Raw retention and roll-up, Prune job and space reclaim, Archive before wipe, Fleet read-out and cut-off date

---

## Raw retention and roll-up

| Option | Description | Selected |
|--------|-------------|----------|
| 90 days | Covers a full discharge and the 47.1 window | ✓ |
| 30 days | Lighter, may miss a full discharge | |
| 1 year | Keep detail long, heavier files | |

| Option | Description | Selected |
|--------|-------------|----------|
| Min, max, mean, last, count | Keeps the voltage sag | ✓ |
| Mean only | Simpler, loses sag | |
| You decide | | |

**User's choice:** 90 days; min/max/mean/last/count roll-up.

---

## Prune job and space reclaim

| Option | Description | Selected |
|--------|-------------|----------|
| Separate nightly job | Small batches, outside poll cycle | ✓ |
| Inside the 30 s cycle | Reuses poll_cycles pruning | |
| Right after nightly backup | Always a copy before delete | |

| Option | Description | Selected |
|--------|-------------|----------|
| Incremental vacuum | Gives space back gradually | ✓ |
| Occasional full vacuum | Locks the file | |
| No reclaim | File never shrinks | |

**User's choice:** separate nightly job; incremental vacuum.

---

## Archive before wipe

| Option | Description | Selected |
|--------|-------------|----------|
| Full file copy (compressed) | Reopenable as is | ✓ |
| JSON lines export | Portable, heavier | |

| Option | Description | Selected |
|--------|-------------|----------|
| Backed-up folder, refuse if archive fails | Safe | ✓ |
| Backed-up folder, continue anyway | Risk of loss | |

**User's choice:** full compressed copy; refuse the action when it fails.

---

## Fleet read-out and cut-off date

| Option | Description | Selected |
|--------|-------------|----------|
| Export route, linked from console | Streamed, filtered | ✓ |
| Console page only | | |
| Command line only | | |

| Option | Description | Selected |
|--------|-------------|----------|
| Stored in fleet.db with owner approval | Audited, default start | ✓ |
| Frame config file | Less traceable | |

**User's choice:** export route linked from the console; cut-off date in `fleet.db`.
**Notes:** The user asked what the repair script is; explained it compares the live history with other frames' histories and reports rows belonging to another frame (dry run by default, `--apply` deletes).

---

## Claude's Discretion

Batch size, nightly time, archive naming and retention, streaming mechanism, table names, existing-file conversion.

## Deferred Ideas

None.
