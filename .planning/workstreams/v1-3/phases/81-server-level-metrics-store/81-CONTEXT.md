# Phase 81 context: server-level metrics store

Owner request of 2026-12-10: the Console System view (`/fleet?view=system`) shows blocks that describe the service (sources agreement, identification, route directories, unresolved prefixes, backup) but reads most of them from the selected frame's own database (`ctx.state_dir`). An offline or never-checked-in frame therefore empties blocks that are not about that frame.

## Verified findings (code at `main` bdf43ba3)

- Per frame cycle (`server/poll_cycle.py` `record()` -> `server/polling/cycle_history.py` `_record_history()`), in `devices/<id>/history.db`: `route_lookups` (one row per request to a directory; 14 days), `poll_cycles` (trace), `runway_events` (`route_source`, `route_directory`, `corroborated`; one row per transition, not per cycle), `meta` keys `last_pipeline_run`, `last_detection`, `source_fault`. `poll_state.json` holds `unresolved_prefixes` (written by `note_unresolved_prefix`, `poll_cycle.py` around line 1150).
- The System view reads, from `ctx.state_dir`: `resolution_stats` (`companion/health_sections.py`, 30 days of `runway_events.route_source`), `corroboration_counts` (30 days of `runway_events.corroborated`, via `health_signals._read_health_inputs`), `route_sources_card.read` (`route_directory_stats` 24 h of `route_lookups`, `route_directory_counts` 7 days of `runway_events.route_directory`), `unresolved_rows(state_dir)` and `load_manual_resolutions(state_dir)` (`companion/pages/health_page.py` `_platform_parts`). Only the heartbeat (`health_signals.fleet_heartbeat`, `platform_state`) already spans every frame, by reading each frame's `meta`.
- `manual_resolutions.json` is one file at the state root for every frame (`companion/manual_resolutions.py`).
- A fleet run (`server/polling/fleet_cycle.py` `run_fleet`) serves frames one after the other in one process, each through `poll_cycle.run_once` under that frame's own `poll.lock`; a second process (the companion's non-blocking "poll now", an overlapping timer firing) can run another frame's cycle at the same time. The only root-level shared file written by the poll today is `adsbdb_shared_cache.json` (`server/plane/shared_route_cache.py`: leaf `flock`, never held across network I/O, any fault falls through).
- Backup (`deploy/backup/skypane_backup.py`): `SNAPSHOT_DBS = ("history.db", "fleet.db")`, an allow-list with a drift line for any root entry not listed; `adsbdb_shared_cache.json*` is a known exclusion.
- `health.no_detection_yet` ("No detection yet", `companion/pages/health_page.py` `PIPELINE_STATE_TEXT["off"]`, French in `companion/i18n_fr/health.py`) is reached only through `_pipeline_never_ran`: no pipeline-run meta and no detection meta. The pipeline-run meta is written every cycle, so it means the poll has never run.
- PR 906 is merged; no open PR touches `health_page.py` except what the other sessions open.

## Design (recommended; the plans follow it)

- File: `<state root>/metrics.db`, SQLite WAL, `PRAGMA user_version`-stamped schema, `busy_timeout` of at most 1 s. SQLite replaces the `flock` precedent because every write is one short additive statement; WAL plus the busy timeout is the lock. No lock is held across network I/O (the write happens after the cycle's own history write, with nothing else in flight).
- Tables: `route_requests(hour, directory, outcome, n)`, `identifications(hour, route_source, route_directory, corroborated, n)`, `directory_state(directory, last_ts, last_outcome, last_answer_ts)`, `unresolved_prefixes(prefix, count, first_seen, last_seen, example_callsign)`, `meta(key, value)` (schema stamp, back-fill marker). Counters are hourly buckets updated by `ON CONFLICT DO UPDATE SET n = n + excluded.n`; the `directory_state` and registry rows move only forward in time (`WHERE excluded.ts >= ...`). Two overlapping writers can therefore neither lose nor double an update. No frame id, MAC or position is stored.
- Retention: buckets older than 35 days are deleted by the write path at most once per day (a meta timestamp gates it); no roll-up, since the size depends on hours and keys, not traffic. The registry keeps `UNRESOLVED_PREFIX_MAX_ENTRIES`.
- Failure isolation: one function `metrics_store.record_cycle(root, ...)` that catches `(sqlite3.Error, OSError)`, logs one line and returns; it is called after `_record_history` and never raises. A corrupt file is left in place and logged (no auto-delete of data); the read side shows the existing "unavailable" state.
- Read side: a `companion/metrics_read.py`-style helper returns the same dict shapes `resolution_stats`, `route_sources_card.read`, `corroboration_counts` and `unresolved_rows` return today, so the cards and tiles (Console markup) do not change.
- Heartbeat: unchanged unless the owner asks otherwise (it is fleet-wide already).

## Owner decisions open

1. Old data: back-fill once from every frame (recommended) or start from zero.
2. Heartbeat: keep `fleet_heartbeat` (recommended) or move its three meta keys into the store.
3. Unresolved prefixes: one merged registry in the store, each frame keeping its own for the poll (recommended). Sub-question for 81-01: the poll stops noting a prefix once it is resolved or named; the store must honour `clear_resolved_unresolved_prefix` and manual resolutions the same way.

## Guard rails (every plan)

ruff, mypy (add the new modules to the `pyproject.toml` list), `scripts/check_function_size.py check --max 80 server stub-server companion deploy scripts test-support`, `scripts/check_comment_history.py check`, SPDX headers, 96% coverage floor, English comments without plan or phase IDs, EN and FR strings, no Console CSS or templates, no Phase 74 files, no secrets, MACs or hostnames in the public repo, draft PRs whose description starts with a short note, no merge, no deploy. Plans 81-01 and 81-03 start after 80-03 has merged (shared files: `poll_cycle.py`, `history_db.py`, `health_signals.py`).
