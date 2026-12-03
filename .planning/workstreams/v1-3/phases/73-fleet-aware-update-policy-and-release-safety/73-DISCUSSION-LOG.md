# Phase 73: Fleet-Aware Update Policy and Release Safety - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-03
**Phase:** 73-fleet-aware-update-policy-and-release-safety
**Areas discussed:** settings storage, postpone ceiling, automatic install timing, breaker threshold

---

## Settings storage

| Option | Description | Selected |
|--------|-------------|----------|
| device_config.json | No schema migration; previous release still runs | ✓ |
| fleet.db columns | Simpler fleet queries; schema step blocks rollback | |

**User's choice:** device_config.json. The owner first leaned to fleet.db for scalability; after the rollback cost was explained, kept device_config.json.

## Postpone ceiling

| Option | Description | Selected |
|--------|-------------|----------|
| 30 days | Recommended | ✓ |
| 14 days | | |
| 90 days | | |

## Automatic install timing

| Option | Description | Selected |
|--------|-------------|----------|
| Next allowed wake | Simple | ✓ |
| When no plane shown | | |
| Night only | | |

## Breaker threshold

| Option | Description | Selected |
|--------|-------------|----------|
| 2 different frames | Small fleet | ✓ |
| 2 frames and 25 % | | |
| 1 frame | | |

## Claude's Discretion

Low-battery margin, early-failure window, data layout, UI layout.

## Deferred Ideas

fleet.db move for a large fleet.
