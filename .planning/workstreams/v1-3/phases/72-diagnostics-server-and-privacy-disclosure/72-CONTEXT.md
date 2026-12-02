# Phase 72: Diagnostics Server and Privacy Disclosure - Context

**Gathered:** 2026-12-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Server and companion only. The server accepts and stores a new bounded `X-Diag` request header, the admin console shows a per-frame diagnostics card, owners and co-managers see a plain-language state (EN/FR), and a disclosure page plus a `COMPLIANCE.md` section say what a frame reports and who sees it. No firmware change (Phase 75 sends the header). Requirements: DIAG-01, DIAG-03, DIAG-04.
</domain>

<decisions>
## Implementation Decisions

- **D-01 X-Diag content and bound (owner, 2026-12-02).** Counters and codes only: format version, crash stage and reset reason with reset count, free-heap low-water marks (internal and PSRAM), Wi-Fi disconnect reason code and channel, a ring of the last 4 failed wakes (step token plus backoff count), panel fault counters. Never an SSID, BSSID, AP hash, IP, location, password or free text. Hard cap 256 bytes. Any rule violation drops the whole header, which is counted; `X-Wake-Stats` v=1 is parsed independently and unchanged. Own constant pair server/firmware plus a compiled agreement test, like the wake-stats one.
- **D-02 Retention (owner).** Diagnostic rows (events and DIAG columns) are kept 90 days, then deleted automatically.
- **D-03 Disclosure page (owner).** Behind sign-in (not public). Consequence: it is reachable only by an invited user; the label and wizard must link to it after sign-in, and the page is bilingual (companion `i18n_fr/`).
- **D-04 Legal reading (owner).** Claude drafts the `COMPLIANCE.md` section and the page, stating plainly that it is not legal advice; the owner reviews it (CNIL/GDPR) before the first frame leaves home. This is a hand-over gate, not a code blocker.
- **D-05 Access log (owner, 2026-12-02).** The Caddy device access log must stop recording `X-Diag` and `X-Wake-Stats`: add a Caddyfile header filter. It ships with the post-gate deploy, never before; the page and `COMPLIANCE.md` describe the filtered state.
- **D-06 History archives (owner).** Archives kept on frame removal are disclosed as-is (they may hold diagnostic values); no scrubbing.
- **D-07 Defaults taken on the planner's recommendation (owner informed, not objected):** closed token vocabularies in `X-Diag` (Phase 75 extends the server list before firmware uses a new token); `X-Diag` is added to the measured-fields freeze file in Phase 75, not now; readers hide data older than 90 days even if the nightly prune timer is not yet enabled.
- **Fixed by the roadmap:** `X-Diag` separate from `X-Wake-Stats`; DIAG columns in their own tuple, not in `WAKE_COLUMNS`; events in a new `device_events` table, additive and idempotent; non-admins see only plain-language state, no raw value; the history.db migration is ordered after Phase 71's; no deploy before the Phase 47.1 gate.

### Claude's discretion
Module names (`server/diag_report.py`, `companion/diag_view.py`), DIAG column names, the plain-language wording, the "not reported by this firmware" display, the diff on `stub-server/byos_server.py` (kept minimal for Phase 73).
</decisions>

<canonical_refs>
## Canonical References

- `.planning/workstreams/v1-3/ROADMAP.md` (Phase 72, owner decisions, Phase 47.1 coordination)
- `.planning/workstreams/v1-3/REQUIREMENTS.md` (DIAG-01..05)
- `.planning/workstreams/v1-3/research/{SUMMARY,FEATURES,ARCHITECTURE,PITFALLS}.md` (pitfalls 13, 15, 28)
- `.planning/seeds/SEED-017-remote-diagnostic-telemetry.md`
- `COMPLIANCE.md`, `ARCHITECTURE.md`
- `server/wake_stats.py`, `server/test_wake_stats_firmware_agreement.py`, `server/history_db.py`, `stub-server/byos_server.py` (`_record_device_health`), `companion/health_signals.py`, `stub-server/test_phase47_freeze.py`
</canonical_refs>

<deferred>
## Deferred Ideas

- On-request log upload (LOG-01, v2); firmware formatter and measurement (Phases 75); crash program-counter capture and BSSID hash (rejected for v1.3).
</deferred>
