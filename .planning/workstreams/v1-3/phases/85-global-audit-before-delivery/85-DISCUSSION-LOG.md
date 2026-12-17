# Phase 85: Global Audit Before Delivery - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-17
**Phase:** 85-global-audit-before-delivery
**Areas discussed:** Timing against the 25 December delivery, how the UX/UI walk is run, firmware depth

---

## Timing against the 25 December delivery

| Option | Description | Selected |
|--------|-------------|----------|
| Now, in two steps | Full audit now; critical, high and tester-visible fixes before the 25th, code tidiness after | (recommended) |
| Everything before the 25th | Audit and every fix before delivery, code tidiness included | ✓ |
| Everything after the 25th | Nothing changes before delivery; audit starts once frames are delivered | |

**User's choice:** Everything before the 25th.
**Notes:** Planning orders the work so the delivery is never at risk (security and tester journey first, tidiness last).

---

## How the UX/UI walk is run

| Option | Description | Selected |
|--------|-------------|----------|
| Mac browser + iPhone | Claude walks the deployed site in the built-in browser of Florian's Mac (his account), phone and desktop widths, FR/EN, light/dark; Florian confirms key points on his iPhone | ✓ |
| Local copy only | Everything on a local copy with test data; not the deployed site | |
| Florian on iPhone, Claude on desktop | Florian walks the tester journey on his iPhone and sends screenshots | |

**User's choice:** Mac browser + iPhone.
**Notes:** Steps that create a new account or frame are walked on a local copy so the live fleet stays clean.

---

## Firmware depth

| Option | Description | Selected |
|--------|-------------|----------|
| Code reading only | A fix ships in a new release only if high or critical; the rest goes to v1.5 | ✓ |
| Code reading + EE04 bench | Plus a bench session on Florian's Mac | |

**User's choice:** Code reading only.

---

## Claude's Discretion

- Audit order within areas, severity wording, plan/wave split, test design.
- Model: this thread (Claude Opus 5.5).
- No phase-wide UI-SPEC: visible fixes go through mockups per batch.
- Carried from Phase 66 without asking: findings handling in a public repository, no probing of production.

## Deferred Ideas

- Outside penetration test before a commercial launch.
- EE04 bench re-check of the firmware.
