# Phase 71: Battery History Retention and Fleet Read-Out - Context

**Gathered:** 2026-11-29
**Status:** Ready for planning

<domain>
## Phase Boundary

Server only. Bound the `device_health` table of every frame (the live frame's `history.db` at the state root included), archive a frame's history before it is wiped by re-activate or remove, give an administrator a fleet-wide battery read-out beyond the 100,000-row cap, and record the clean cut-off date of the live frame's history (rows before the PR #691 fix mixed two frames). Not in this phase: export tokens scoped to frames or hardware types (TOK-01, v2); any change to a displayed battery curve. Requirements: BAT-01, BAT-02, BAT-03.

</domain>

<decisions>
## Implementation Decisions

### Retention and roll-up
- **D-01:** Raw `device_health` rows are kept 90 days, then rolled up. 90 days covers one full discharge and the whole Phase 47.1 baseline window with margin.
- **D-02:** The hourly roll-up keeps, per frame and hour: min, max, mean and last `battery_mv`, the row count, and the firmware version. A mean alone is rejected because it erases the per-wake voltage sag the battery method relies on. Roll-ups are kept indefinitely (tiny) and are idempotent (keyed by frame and hour) so a retry never double counts.
- **D-03:** Roll up first, delete only rows covered by a roll-up, in small batches; no hour of readings may disappear.

### Prune job and space reclaim
- **D-04:** A separate nightly job, in small batches, never inside the 30 s poll cycle or the display request path. It must cover the live frame at the state root and every `devices/<id>/history.db`.
- **D-05:** Space is reclaimed with `auto_vacuum=INCREMENTAL` and `PRAGMA incremental_vacuum(N)` per night, plus a WAL checkpoint after a prune; never a full `VACUUM` in the request path. Existing files need a one-time conversion; the planner decides how (research to confirm). — **Reversibility:** costly — changing auto_vacuum on a populated file needs a VACUUM.
- **D-06:** Phase 71 and Phase 72 both add `history.db` schema steps; their migrations are ordered one after the other (`history.db` uses the idempotent/keep policy of `server/sqlite_migrations.py`).

### Archive before wipe
- **D-07:** The archive is a consistent copy of the frame's `history.db` (`VACUUM INTO`), compressed.
- **D-08:** It is stored in a directory covered by the nightly backup (`deploy/backup/skypane_backup.py` allow-list; add the directory if needed).
- **D-09:** If the archive fails, the re-activate or remove is refused with a clear message; nothing is wiped. A successful archive writes an audit-log entry. This holds for the live frame's layout and for `devices/<id>/` (`companion/console_lifecycle.py`, `server/fleet_ops.py` retire/reactivate, `stub-server/fleet_cli.py`).

### Fleet read-out and cut-off date
- **D-10:** The read-out is a protected export route (next to `companion/export_api.py`) that streams rows with no 100,000 cap and filters by frame, hardware type or date range; each row is returned exactly once. The admin console lists frames with their hardware type and links to it.
- **D-11:** The clean cut-off date of the live frame is stored in `fleet.db` after the owner approves it from the `server/repair_live_battery_history.py` report, with an audit-log entry. It is the default start of the live frame's read-out. Nothing is deleted before it.

- **D-12:** The live frame's roll-up and prune wait until the owner has recorded the clean cut-off date (D-11). Other frames are rolled up and pruned from the first night. Rolling up contaminated rows would freeze another frame's readings into hourly aggregates irreversibly.
- **D-13:** The hourly roll-up also keeps the per-wake `X-Wake-Stats` energy columns (mean and max per hour), so Phases 75 and 78 keep their energy history beyond 90 days.
- **D-14:** Archive-before-wipe also covers reassign (it wipes history on every handover) and `devices remove` (archive without wipe, for every layout). The fleet read-out is a session-authenticated admin route (no bearer twin unless Phase 78 needs one). A guard keeps raw retention at least as long as the 90-day battery chart window and the Phase 47.1 baseline window.

- **D-15:** The owner chose the clean cut-off instant for the live frame: 2026-11-29T12:08:00+00:00, the end of the first production deploy that contains the PR #691 fix (workflow run 46260624273, commit 904a9989; PR #691 merged at 11:35 UTC). The repair report run on the VPS on 2026-11-29 found 0 matching rows; the second frame (`d_3d94b8f5`) has its own history from 2026-11-18T08:58:44+00:00, so rows from 2026-11-18 to the cut-off are a possible grey zone. The owner still records the value with `--record-clean-since` after deploy (human checkpoint); it is stored as an ISO 8601 UTC instant, not a date. **Superseded on 2026-12-07:** the tool refused 2026-11-29T12:08:00Z because four live rows of `d_3d94b8f5` matched its own history between 2026-12-01T16:55:13+00:00 and 2026-12-01T20:47:56+00:00. The owner recorded 2026-12-02T00:00:00Z instead (see `hardware/BATTERY-MODEL.md`).

### Claude's Discretion
- Exact batch size, nightly time (after the 03:15 UTC backup is a reasonable default), archive file naming and retention of archives, streaming vs cursor paging mechanism, roll-up table and column names, how existing files are converted to incremental vacuum.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Planning
- `.planning/workstreams/v1-3/ROADMAP.md` — Phase 71 goal, success criteria, must-not-break list
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — BAT-01, BAT-02, BAT-03
- `.planning/workstreams/v1-3/research/PITFALLS.md` — Pitfalls 17 (retention, vacuum, lifecycle) and 18 (contaminated live history)
- `.planning/workstreams/v1-3/research/SUMMARY.md` — open decision 13 (retention), 18 (cut-off date)
- `.planning/workstreams/v1-3/STATE.md` — Phase 47.1 gate: production deploy waits for the baseline window

### Code and architecture
- `ARCHITECTURE.md` — persistent-state map, `history.db` schema policy, backup coverage
- `server/history_db.py` — `device_health`, `prune_poll_cycles`, `export_device_health` (100,000-row cap)
- `server/sqlite_migrations.py` — migration policy
- `server/repair_live_battery_history.py` — the report that yields the cut-off date
- `companion/export_api.py` — existing export routes
- `companion/console_lifecycle.py`, `server/fleet_ops.py`, `stub-server/fleet_cli.py` — retire and re-activate paths
- `deploy/backup/skypane_backup.py` — nightly backup allow-list
- `stub-server/test_phase47_freeze.py` — must stay green

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `prune_poll_cycles` / `prune_route_lookups` in `server/history_db.py`: existing 14-day pruning pattern.
- Backup API snapshots in `deploy/backup/skypane_backup.py` for WAL-safe copies.
- Audit-log writer in `fleet.db` used by the console lifecycle actions.

### Established Patterns
- `history.db` schema steps are idempotent `CREATE TABLE IF NOT EXISTS` / guarded `ALTER`, safe to run in parallel.
- Exports open `history.db` read-only (`mode=ro`).

### Integration Points
- Live frame history is at the state root, others under `devices/<id>/`; any loop over `devices/*` skips the live frame unless handled explicitly.
- A new systemd oneshot and timer would join the existing units (`deploy/README.md`).

</code_context>

<specifics>
## Specific Ideas

The owner wants the discussion and explanations in plain French; the cut-off date is chosen by the owner after reading the repair report.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 71-Battery History Retention and Fleet Read-Out*
*Context gathered: 2026-11-29*
