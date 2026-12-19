# Phase 89: Photo Storage, Upload Endpoint and Privacy - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-19
**Phase:** 89-photo-storage-upload-endpoint-and-privacy
**Areas discussed:** Upload limits, Quota behaviour, Deletion paths, Co-managers, Administrator visibility

Asked one question per decision card, in French.

---

## Upload limits — file size

| Option | Description | Selected |
|--------|-------------|----------|
| 10 Mo | Covers most phones; some very detailed 48 Mpx photos refused | |
| 20 Mo | Covers every recent phone; stored copy still ~300 KB | ✓ |
| 30 Mo | Also camera files; more server memory during upload | |

## Upload limits — server disk floor

| Option | Description | Selected |
|--------|-------------|----------|
| 2 Go libres | Server can almost fill up before refusing | |
| 5 Go libres | ~23 GB left for photos (28 GB free on 18 Dec) | ✓ |
| 10 Go libres | Very cautious; ~18 GB for photos | |

## Upload limits — rate limit

| Option | Description | Selected |
|--------|-------------|----------|
| 60 par heure | Enough to fill a frame once | |
| 150 par heure | Fill and replace 50 photos twice in an hour; stops a loop | ✓ |
| Pas de limite | Nothing stops a script or a loop | |

## Quota behaviour — batch over 50

| Option | Description | Selected |
|--------|-------------|----------|
| Garder 5, refuser 5 | Keep what fits, refuse the rest by name | ✓ |
| Tout refuser | Nothing added; choose 5 and retry | |

## Deletion paths — timing

| Option | Description | Selected |
|--------|-------------|----------|
| Tout de suite | Photos gone at retire/reassign/removal | ✓ |
| Après 7 jours | One-week undo window | |

## Co-managers — leaving

| Option | Description | Selected |
|--------|-------------|----------|
| Restent sur le cadre | Photos belong to the frame; disclosed on /frame-data | ✓ |
| Partent avec lui | Their photos are deleted | |

## Administrator visibility — count

| Option | Description | Selected |
|--------|-------------|----------|
| Oui, le nombre seul | Console shows "12 / 50 photos", nothing else | ✓ |
| Non, rien du tout | Console says nothing about photos | |

## Claude's Discretion

Message wording, batch request shape, rate-limit counter storage, Caddy `/img/` filter, whether the Console count needs a mockup pass.

## Deferred Ideas

None.
