# Phase 71: Battery History Retention and Fleet Read-Out - Research

**Researched:** 2026-11-29
**Domain:** SQLite retention, roll-up, space reclaim and archive on stdlib Python 3.14; a nightly systemd oneshot; an admin-only streamed export; one owner-approved date stored in `fleet.db`
**Confidence:** HIGH (every design claim below that matters was run against the real `server.history_db` schema in a scratch directory this session; the items that could not be measured are in the Assumptions Log)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Retention and roll-up**
- **D-01:** Raw `device_health` rows are kept 90 days, then rolled up. 90 days covers one full discharge and the whole Phase 47.1 baseline window with margin.
- **D-02:** The hourly roll-up keeps, per frame and hour: min, max, mean and last `battery_mv`, the row count, and the firmware version. A mean alone is rejected because it erases the per-wake voltage sag the battery method relies on. Roll-ups are kept indefinitely (tiny) and are idempotent (keyed by frame and hour) so a retry never double counts.
- **D-03:** Roll up first, delete only rows covered by a roll-up, in small batches; no hour of readings may disappear.

**Prune job and space reclaim**
- **D-04:** A separate nightly job, in small batches, never inside the 30 s poll cycle or the display request path. It must cover the live frame at the state root and every `devices/<id>/history.db`.
- **D-05:** Space is reclaimed with `auto_vacuum=INCREMENTAL` and `PRAGMA incremental_vacuum(N)` per night, plus a WAL checkpoint after a prune; never a full `VACUUM` in the request path. Existing files need a one-time conversion; the planner decides how (research to confirm). — **Reversibility:** costly — changing auto_vacuum on a populated file needs a VACUUM.
- **D-06:** Phase 71 and Phase 72 both add `history.db` schema steps; their migrations are ordered one after the other (`history.db` uses the idempotent/keep policy of `server/sqlite_migrations.py`).

**Archive before wipe**
- **D-07:** The archive is a consistent copy of the frame's `history.db` (`VACUUM INTO`), compressed.
- **D-08:** It is stored in a directory covered by the nightly backup (`deploy/backup/skypane_backup.py` allow-list; add the directory if needed).
- **D-09:** If the archive fails, the re-activate or remove is refused with a clear message; nothing is wiped. A successful archive writes an audit-log entry. This holds for the live frame's layout and for `devices/<id>/` (`companion/console_lifecycle.py`, `server/fleet_ops.py` retire/reactivate, `stub-server/fleet_cli.py`).

**Fleet read-out and cut-off date**
- **D-10:** The read-out is a protected export route (next to `companion/export_api.py`) that streams rows with no 100,000 cap and filters by frame, hardware type or date range; each row is returned exactly once. The admin console lists frames with their hardware type and links to it.
- **D-11:** The clean cut-off date of the live frame is stored in `fleet.db` after the owner approves it from the `server/repair_live_battery_history.py` report, with an audit-log entry. It is the default start of the live frame's read-out. Nothing is deleted before it.

### Claude's Discretion
Exact batch size, nightly time (after the 03:15 UTC backup is a reasonable default), archive file naming and retention of archives, streaming vs cursor paging mechanism, roll-up table and column names, how existing files are converted to incremental vacuum.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope. (Phase boundary: export tokens scoped to frames or hardware types (TOK-01, v2) and any change to a displayed battery curve are not in this phase.)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| BAT-01 | `device_health` has a retention policy (hourly roll-up kept, raw rows kept for a set window), history is archived before a frame is removed or re-activated, and the live frame's history is included. | Roll-up table and batch algorithm (measured: 265k rows rolled up and deleted in 0.43 s, invariant held), `auto_vacuum` conversion and incremental reclaim (measured), nightly oneshot design, `VACUUM INTO` + gzip archive (measured), the three data-destroying call sites in `fleet_ops`, backup allow-list entry. |
| BAT-02 | An administrator can list frames with their hardware type and read battery history through a filtered, paged or streamed export beyond the 100,000-row cap. | Single-snapshot streaming reader (verified to be unaffected by a concurrent prune), row shapes, filters, route/access options, where hardware type and `state_path` live in `fleet.db`. |
| BAT-03 | The clean cut-off date of the live frame's battery history (before the PR #691 contamination fix) is recorded. | `fleet.db` `meta` table already exists (no schema step, previous release stays able to open the file), `--record-clean-since` on the repair tool, audit entry, and the prune gate that keeps pre-cut-off live rows raw. |
</phase_requirements>

## Project Constraints (from ./.claude/CLAUDE.md)

- Python 3.14, stdlib only on the server side (Pillow and requests are the only dependencies); **no new package** is needed or allowed here (hash-locked `server/requirements*.txt`).
- Code, identifiers, comments, docstrings, docs and commit messages in English; the companion UI is bilingual (English strings in code, French in `companion/i18n_fr/`).
- Comments say what and why; **no plan, ticket, decision, review or phase IDs in comments** (`scripts/check_comment_history.py` enforces it). Do not write "D-05" or "Phase 71" in code or comments.
- Function-size gate: max 80 code lines per function over `server`, `stub-server`, `companion`, `deploy`, `scripts` (`scripts/check_function_size.py`).
- Tests assert behaviour (served HTML/CSS/JS, a browser, real argv), never source text or `.planning/` (`companion/test_suite_guards.py`). Deploy tests stub the CLIs `activate.sh` calls, so test the real argv (memory: PR #158).
- ruff, mypy (a module joins the typed list in `pyproject.toml` `[tool.mypy] files`), coverage floor 96 % (`fail_under = 96`), pytest-socket non-loopback guard, systemd units scored by `systemd-analyze security --threshold=20`.
- Must not break: `stub-server/test_phase47_freeze.py`, golden render hashes, the live frame's battery display, the rows Phase 47.1 baselines read. Phase 71's production deploy waits for the Phase 47.1 gate (ROADMAP).
- UI work (the console export link) follows the `sketch-findings-skypane` design system, English plus French, and needs a real-device visual check (memory: computed-style checks alone missed a real mobile bug).
- GSD workflow: edits go through a GSD command; plans must not run non-isolated executors in parallel.

## Summary

All three requirements are achievable with stdlib `sqlite3`, `gzip` and one new systemd oneshot; no dependency is needed. I prototyped the risky parts against the real `server.history_db` schema with a one-year, 60-wakes-per-hour table (525,600 rows, 91.8 MB, 0.76 s to load). Rolling up and deleting 264,960 old rows in 5,000-row transactions took 0.43 s with the invariant `raw rows + sum(hourly row_count) == original row count` intact, a reader that had opened a snapshot before the prune still saw all 525,600 rows, an in-place `auto_vacuum` conversion (`PRAGMA auto_vacuum=INCREMENTAL; VACUUM`) of the 92 MB file took 0.36 s while a concurrent writer lost nothing (longest wait 0.37 s), and `VACUUM INTO` plus gzip produced a 25 MB archive in about 1.2 s without blocking a writer that held the write lock. **The conversion is therefore safe to do in the nightly job itself, no deploy step and no swap are needed.**

Four findings change the plan. (1) On a new file `PRAGMA auto_vacuum=INCREMENTAL` only takes effect if it runs **before** `PRAGMA journal_mode=WAL`; `history_db.connect()` currently runs WAL first, so it needs a fix or every new frame is created non-incremental. (2) `PRAGMA incremental_vacuum(N)` frees only one page unless the cursor is drained with `fetchall()`. (3) Only **reactivate** and **reassign** actually wipe a frame directory today; `devices remove` deletes the `fleet.db` row and leaves the directory orphaned, and the live frame is never wiped, so "archive before wipe" means one archive function called from two wiping paths plus a deliberate decision about `remove` and the live layout. (4) Rolling up the live frame's rows before the owner has run the repair report would bake the other frame's readings into hourly aggregates irreversibly, so the live frame's roll-up should be gated on the recorded cut-off (this is also the literal reading of D-11 "Nothing is deleted before it").

The `fleet.db` `meta` key/value table already exists, so the cut-off date needs no schema step and the previous release can still open the file (`ARCHITECTURE.md` "Schema 5 and the previous release" is not made worse). The `history.db` side is expand-only under the idempotent/keep policy: add a step that creates the hourly table; `device_health` itself gets **no new column**, which keeps `stub-server/test_phase47_freeze.py` and every existing reader unchanged.

**Primary recommendation:** Add `history.db` step 2 (`device_health_hourly`), a new leaf `server/history_maintenance.py` run by a new `skypane-history-maintenance.timer` at 04:00 UTC (convert, roll up and delete in 5,000-row transactions, `incremental_vacuum`, checkpoint, one file at a time, live frame gated on the recorded cut-off), a new leaf `server/history_archive.py` called from `fleet_ops` before every wipe (and the `remove` path), an admin-only streamed NDJSON route built on one snapshot read per frame, and `--record-clean-since` on the repair tool writing a `fleet.db` `meta` key plus an audit row.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Roll-up, prune, space reclaim | Database / Storage (nightly oneshot on the VPS) | — | Needs write access to each `history.db`, must stay out of the 30 s poll and the display path. |
| New-file `auto_vacuum` and the hourly table | Database / Storage (`server/history_db.py` connect and schema step) | — | Every process opens files through `history_db.connect()`; the step is idempotent under the keep policy. |
| Archive before wipe | API / Backend (`server/fleet_ops.py`, new leaf `history_archive.py`) | Database / Storage (`VACUUM INTO`) | Lifecycle operations are server-side and shared by the console and the CLI. |
| Audit entries, cut-off date | API / Backend + Database (`fleet.db` `audit_log`, `meta`) | — | The audit log and `meta` live in `fleet.db`; the companion owns its writes, the CLI is an existing second writer (`CLI_ACTOR`). |
| Fleet read-out stream | API / Backend (companion process, new route) | Database (read-only snapshot reads of each frame's `history.db`) | stdlib `ThreadingHTTPServer`, default-deny route table, one thread per request. |
| Frame list with hardware type and the download link | Frontend server (companion HTML pages) | API / Backend | Server-rendered console pages; the link is a plain GET on an admin-only route. |
| Archive durability | OS / backup (`deploy/backup/skypane_backup.py` allow-list) | — | The nightly tar.gz of the state root is the only backup; the directory has to be in `INCLUDE_DIRS`. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `sqlite3` (stdlib, system SQLite) | local 3.53.4 under CPython 3.14.7 `[VERIFIED: python3 -c "import sqlite3; print(sqlite3.sqlite_version)"]`; production's libsqlite3 is Ubuntu 26.04's `[ASSUMED]` | roll-up, `auto_vacuum`, `incremental_vacuum`, `VACUUM INTO`, WAL checkpoint | the project's only database engine; every feature needed predates 3.27 |
| `gzip` (stdlib) | CPython 3.14 | compress the `VACUUM INTO` copy | restorable with `gunzip` on any machine; measured 86.7 MB to 25.1 MB in 0.98 s on synthetic data |
| `http.server` (stdlib), existing `companion/app.py` handler | — | streamed response | the companion's existing server; no framework to add |
| systemd oneshot + timer | existing pattern (`skypane-backup.*`, `skypane-poll.*`) | the nightly job | same hardening table and tests as the other units |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `compression.zstd` (stdlib, CPython 3.14) | present locally `[VERIFIED: ran zstd.open on the scratch DB: 22.3 MB in 0.15 s]` | smaller, faster archive | **Do not use**: it needs a zstd tool or Python 3.14 to restore; gzip is enough and matches the tar.gz backup. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| In-place `VACUUM` conversion inside the nightly job | `VACUUM INTO` a new file, then swap | A swap loses every row written between the copy and the swap (the device server and poll keep writing) and needs a service stop; in-place `VACUUM` of a 92 MB file held writers for at most 0.37 s. Rejected. |
| Conversion as an `activate.sh` step before the swap | Conversion in the nightly job | The deploy step would run against live writers anyway and would put a `history.db` VACUUM into the deploy path, which has rollback semantics for code, not data. The nightly job needs the same code to repair files restored from backup, so it is the single place. |
| Python grouping in the roll-up | One SQL `GROUP BY strftime(...)` | SQL is shorter but "last reading" needs a window function and unparseable `ts` handling is awkward; Python reuses `history_db.instant_or_none()` (the one parse path in the module). Measured fast enough (0.43 s for 265k rows including deletes). |

**Installation:** none. `[VERIFIED: server/requirements.in unchanged]` is the expectation; nothing is installed.

**Version verification:** no external package is recommended, so no `npm view`, `pip index` or `cargo search` applies.

## Package Legitimacy Audit

No external package is installed or recommended by this phase (stdlib `sqlite3`, `gzip`, `http.server`, `json`, `os`). The audit table is therefore empty.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| (none) | — | — | — | — | — | — |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
                     display request (device)           poll oneshot (30 s)
                              |                                |
                              v                                v
                  stub-server/byos_server.py        server/poll_loop.py
                  _record_device_health()            (poll_cycles, runway_events)
                              \                              /
                               v                            v
        +--------------------------------------------------------------+
        | history.db  (root = live frame, devices/<id>/ = other frames)|
        |   device_health  (raw rows, UNIQUE(ts, battery_mv))          |
        |   device_health_hourly (new, one row per UTC hour)           |
        +--------------------------------------------------------------+
              ^ batch roll-up + delete (one txn per batch)    ^ read-only snapshot
              |                                               |
  04:00 UTC  skypane-history-maintenance.timer          companion (admin session)
              |                                          GET /fleet/export/battery-history
   history_maintenance.py                                  |  frames list from fleet.db
     per file:                                             |  (devices + retired pending rows)
      1 skip symlink / missing                             |  clean-since from fleet.db meta
      2 av != 2 ? convert (PRAGMA + VACUUM)                v
      3 live root: needs cut-off in fleet.db meta      NDJSON stream: hourly rows first,
      4 rollup+delete batches (horizon = min(now,       then raw rows, per frame, then an
        newest ts) - 90 d, whole hours only)            "end" line with the row count
      5 incremental_vacuum(N) loop, 6 wal_checkpoint

  Lifecycle (fleet_ops / console_lifecycle / fleet_cli)
     reactivate, reassign (non-live), remove
          |  guard held (poll lock)  ->  history_archive.archive_history()
          |       VACUUM INTO tmp -> quick_check -> gzip -> fsync -> rename into
          |       <state>/history-archive/   (in backup INCLUDE_DIRS)
          |  standalone audit row "archived"  ->  only then move-aside + COMMIT + delete
          |  archive fails -> ArchiveFailed (an OpsError): nothing wiped, failed audit row

  Owner:  repair_live_battery_history.py (report: per-frame first/last matching ts)
          --record-clean-since <UTC time>  -> fleet.db meta + audit row
```

### Recommended Project Structure
```
server/
├── history_db.py               # connect(): auto_vacuum before WAL; step 2; RAW_RETENTION_DAYS; hourly reader helper
├── history_maintenance.py      # NEW leaf: convert, roll up, reclaim, CLI (--state-dir, --dry-run, --max-seconds)
├── history_archive.py          # NEW leaf: archive_history(), ArchiveFailed
├── history_export.py           # NEW leaf: list_export_frames(), stream_battery_rows(), clean_since()
├── device_dirs.py              # NEW helper: history_state_dirs(root) -> root first, then valid devices/<id>
├── fleet_ops.py                # archive call before the wipe in reactivate_frame and reassign_frame
├── fleet_db.py                 # META_LIVE_BATTERY_CLEAN_SINCE, action constants (no schema step)
└── repair_live_battery_history.py  # report first/last ts, --record-clean-since
companion/
├── console_export.py           # NEW: ADMIN_ONLY GET route, streaming handler (joins console_routes.ROUTES)
├── export_api.py               # optional bearer-token twin sharing history_export
└── pages/ (+ i18n_fr/)         # System view card and the per-frame battery view link
deploy/
├── skypane-history-maintenance.service / .timer
├── activate.sh                 # enable + start the timer, rollback loop, smoke check
└── backup/skypane_backup.py    # INCLUDE_DIRS += "history-archive"
```

### Pattern 1: History step 2 and the hourly table (expand-only, idempotent)
**What:** add `HistoryStep(2, "device-health-hourly", ...)` to `HISTORY_STEPS` with `CREATE TABLE IF NOT EXISTS`. The keep policy runs every step on every first open per process and only raises `user_version`, so a previous release opening the file just sees an unknown table `[VERIFIED: server/sqlite_migrations.py:148-156]`.
**Proposed table (names are discretionary):**
```sql
CREATE TABLE IF NOT EXISTS device_health_hourly (
  hour_start TEXT PRIMARY KEY,      -- UTC hour, stored like device_health.ts: 'YYYY-MM-DDTHH:00:00+00:00'
  row_count INTEGER NOT NULL,       -- every device_health row of the hour (check-ins)
  battery_count INTEGER NOT NULL,   -- rows with a numeric battery_mv
  battery_min_mv INTEGER, battery_max_mv INTEGER,
  battery_sum_mv INTEGER,           -- exact; mean = sum / battery_count (no rounding drift)
  battery_last_mv INTEGER, last_ts TEXT,   -- last numeric reading of the hour by (ts, id)
  fw_version TEXT                   -- last non-null fw_version of the hour
) WITHOUT ROWID
```
The per-frame key of D-02 is implicit: each frame has its own file, so `hour_start` is the whole key. The export adds `frame` and `hardware_type` per line.
**Also required:** `_HISTORY_TABLES` and `_initial_schema_impact` (the read-only report counts missing tables) must know the new table or give the new step its own `impact` function (`creates-table:device_health_hourly`). Raise `HISTORY_SCHEMA_VERSION` to 2.
**Phase 72 ordering (D-06):** whichever phase merges second takes version 3. Add a test that `[s.version for s in HISTORY_STEPS] == list(range(1, len(HISTORY_STEPS) + 1))` and that `HISTORY_SCHEMA_VERSION == target_version(HISTORY_STEPS)`, so a clash or gap fails loudly instead of silently stamping the wrong number.

### Pattern 2: New files are created incremental, existing files converted by the nightly job
**Fresh file (inside `history_db.connect()`):** the code already knows when the file is brand new (`stat_result.st_size == 0`). Run `PRAGMA auto_vacuum=INCREMENTAL` **before** `PRAGMA journal_mode=WAL`.
```python
# measured: order matters on a new file
# av_then_wal -> auto_vacuum 2 (INCREMENTAL), wal_then_av -> auto_vacuum 0
conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
conn.execute("PRAGMA journal_mode=WAL")
```
`[VERIFIED: scratch run exp3, output "av_then_wal av (2,) ('wal',)" and "wal_then_av av (0,) ('wal',)"]`. Two processes racing on a fresh file both run it; the loser's pragma is ignored once the header exists, which is harmless.
**Populated file (nightly job):** if `PRAGMA auto_vacuum` reads 0, run `PRAGMA busy_timeout=30000`, `PRAGMA auto_vacuum=INCREMENTAL`, then `VACUUM`, with `conn.isolation_level = None`. Check free space first (`shutil.disk_usage(state_dir).free >= 2.5 x file size`; the WAL grows to about the database size during the `VACUUM`: measured 87.2 MB WAL for a 86.7 MB file, truncated to 0 by the next checkpoint). `[CITED: sqlite.org/lang_vacuum.html]` confirms that in WAL mode `VACUUM` can still change the `auto_vacuum` property and that up to twice the file size of free space is required.
**Measured:** 92 MB file, `VACUUM` 0.36 s, final `auto_vacuum=2`, `journal_mode` still `wal`, `PRAGMA integrity_check` `ok`; the concurrent writer did 19 inserts, 0 failures, longest wait 0.37 s `[VERIFIED: scratch run exp2/exp4]`. The device server's own insert is best-effort and swallows `sqlite3.Error` (`stub-server/byos_server.py:1026-1044`), so a conversion longer than its 5 s busy timeout would silently drop that wake's row and, worse for the Phase 47.1 measurement, stretch that request; hence keep the conversion in the nightly window, one file at a time, and log its duration.
**Detection gotcha:** after `PRAGMA auto_vacuum=INCREMENTAL` on a populated file the same connection and a new connection both still read 0 until the `VACUUM` has run `[VERIFIED: scratch run exp4 "after set, same conn (0,)", "new conn (0,)"]`, so the check is `read == 0` before the conversion and `read == 2` after, never the pending value.

### Pattern 3: Roll up, then delete, in one transaction per batch
**What:** per file, loop until nothing is left below the horizon or the time budget ends:
1. `BEGIN IMMEDIATE`.
2. `SELECT id, ts, battery_mv, fw_version FROM device_health WHERE ts < :horizon ORDER BY ts, id LIMIT 5000`.
3. Group in Python by UTC hour via `history_db.instant_or_none(ts)`; leave rows whose `ts` does not parse, or whose hour is not strictly before the horizon, in place (they are counted, never deleted). If the batch came back full, drop the newest hour group (it may continue in the next batch).
4. Upsert one `device_health_hourly` row per complete hour; delete exactly the ids that were aggregated; `COMMIT`.
**Horizon:** `floor_to_hour(min(now, newest_raw_ts) - 90 days)`. The `min()` keeps a dormant frame's last 90 days raw (so `recent_device_health()` and `latest_device_health()` keep answering, which `server/polling/fleet_cycle.py:last_check_in_epoch` relies on), and ignores a future-dated garbage row. `[VERIFIED: server/polling/fleet_cycle.py:175-190 reads latest_device_health]`.
**Idempotence and straggler merge:** insert and delete share one transaction, so a crash or an exception leaves neither; a retry re-reads the same rows. A late row for an hour already rolled up (a restore, clock skew) takes the `ON CONFLICT(hour_start) DO UPDATE` branch: add `row_count`, `battery_count`, `battery_sum_mv`, take `MIN`/`MAX`, and replace `battery_last_mv`/`last_ts` only when `excluded.last_ts > last_ts`.
**Measured:** 264,960 rows (184 days) rolled into 4,416 hourly rows and deleted in 0.43 s; `525,600 == 260,640 raw + 264,960 hourly row_count` `[VERIFIED: scratch run exp6]`. Deleting 5,000-row chunks alone took about 4 ms each. A year of hourly rows is 8,760 rows, about 1 MB.
**Between batches:** `time.sleep(0.02)` so the 5 s busy handler of the device server wins the lock promptly; keep `busy_timeout` at 5,000 ms for the batch loop.

### Pattern 4: Reclaim and checkpoint
```python
# measured: without fetchall() the pragma frees ONE page
conn.execute("PRAGMA incremental_vacuum(2000)").fetchall()
conn.commit()
...
busy, _, _ = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()   # busy == 1: try again tomorrow
```
`[VERIFIED: scratch run exp5: "no fetch: freelist (2637,)" vs "fetchall: freelist (2537,)" for N=100]` and `[CITED: sqlite.org/pragma.html#pragma_incremental_vacuum]` (up to N pages removed from the freelist; no effect unless `auto_vacuum=INCREMENTAL`). After the prune of 265k rows a loop of N=2000 steps (about 8 MB each at the 4 KiB page) cleared a 43 MB freelist in about 0.06 s total; the file only shrank on disk after `wal_checkpoint(TRUNCATE)` (86.7 MB to 43.1 MB) `[VERIFIED: exp3]`. `[CITED: sqlite.org/pragma.html#pragma_wal_checkpoint]`: the first result column is 1 when a TRUNCATE checkpoint was blocked by a reader; treat that as "not today", not an error.

### Pattern 5: Archive before wipe
**Where the data actually dies** `[VERIFIED: grep of rmtree/_move_aside/_reset_directory/remove_device over server, companion, stub-server]`:

| Path | What happens | Layout |
|------|--------------|--------|
| `fleet_ops.reactivate_frame` (`server/fleet_ops.py:542-574`) via `console_lifecycle.handle_reactivate` and `fleet_cli devices reactivate` | `_move_aside` renames the old `devices/<id>/`, `_discard_aside` deletes it after COMMIT | non-live only (a live frame cannot be retired, so cannot be reactivated) |
| `fleet_ops.reassign_frame` (`server/fleet_ops.py:440-494`) via `console_lifecycle.handle_reassign` and `fleet_cli devices assign` | `_reset_directory` moves the directory aside and seeds a fresh one: the new owner starts with no history | non-live only; the live frame only changes owner |
| `fleet_db.remove_device` via `fleet_cli devices remove` (`stub-server/fleet_cli.py:305-317`) | deletes the `devices` row only; **the directory stays on disk** (orphaned, still backed up) | any layout, including the live row |
| `fleet_cli _remove_pending` | deletes the pending row and `pairing/<id>`; a retired frame's old directory also stays | n/a |
| `retire_frame` | keeps data by design | n/a |

**Recommendation (the planner should confirm the two extras with the owner, see Open Questions 1 and 2):** one `archive_history(root, state_path, device_id, reason)` called (a) in `reactivate_frame` and (b) in `reassign_frame` for a non-live frame, both after the busy guard is held and **before** the fleet transaction opens, and (c) in the `remove` CLI path for every layout, where it archives without wiping so success criterion 2 ("re-activating or removing") holds literally and the live layout is exercised. The function resolves the directory through `device_dirs.resolve_state_dir(root, state_path)`, which already returns `root` for `"."` and refuses symlinks and escapes.
**Mechanics (all measured):**
1. `VACUUM INTO ?` with the path as a bound parameter, into `<archive dir>/<name>.sqlite.tmp`. The target must not exist `[CITED: sqlite.org/lang_vacuum.html]`; it is a consistent snapshot and, unlike plain `VACUUM`, it ran fine while another connection held `BEGIN IMMEDIATE` on the source (so it never blocks the device server) `[VERIFIED: exp4 "VACUUM INTO ok while writer holds lock"]`. 91.7 MB took 0.17 s. The copy is `journal_mode=delete` and keeps `user_version`.
2. `PRAGMA quick_check` on the copy, then count `device_health` rows for the audit detail.
3. Stream through `gzip.open(..., "wb", compresslevel=6)` into `<final>.gz.tmp`, `fsync`, `os.replace` to the final name; re-read the gzip fully to prove the CRC.
4. Name: `<device_id>-<UTC yyyymmddThhmmssZ>-<reason>.sqlite.gz` where `reason` is one of a fixed set (`reactivate`, `reassign`, `remove`); the id passes `device_dirs.DEVICE_ID_RE` first, so no request text reaches a file name. Partials end in `.tmp`, which `skypane_backup.KNOWN_EXCLUDED` already ignores (`"*.tmp"`), so a crash never ships a half file.
5. Directory `<state>/history-archive/` created `0o750`; add `"history-archive"` to `INCLUDE_DIRS` in `deploy/backup/skypane_backup.py`; add a row to the `ARCHITECTURE.md` persistent-state table. Each archive then rides in every nightly tar.gz (14 kept locally, pulled off-box); gzip data does not recompress, so size is `archives x 14`. Keep archives indefinitely (rare events); say so in the README.
6. A frame with no `history.db` (never checked in) is not an error: skip the file, still write the audit row with `archived: false`.
7. Failure: raise `ArchiveFailed(OpsError)`; nothing has been moved or deleted; the console path audits `FAIL_ARCHIVE` (a new member of `FAILURE_REASONS`, which is a closed enum checked by `record_failure`) and flashes a dedicated message instead of the generic "Action failed" (new `console_flash.register_flash` key with English and French text in `companion/i18n_fr/admin_lifecycle.py`); the CLI prints the message and exits 2 through the existing `except fleet_ops.OpsError` branch.
8. Audit: write the "archived" row in its own short transaction right after the archive succeeds (`_audit_standalone`), not inside the fleet transaction, so an archive that exists is always audited even if the wipe transaction later rolls back. Detail keys: file name, byte size, row count, reason. New action constants (prefix `device.` so the "frames" chip finds them) plus `ACTION_LABELS` entries in `companion/pages/audit_page.py` (English and French); an unlabelled action falls back to "Other action" `[VERIFIED: companion/pages/audit_page.py:77-90,200]`.
**Accepted gap:** for reassign of an active frame the device server can still write a row between the archive and the move-aside (the busy guard holds only poll locks). A retired frame has no writer, so reactivate is exact. State this in the plan's risk notes.

### Pattern 6: Fleet read-out, one snapshot per frame
**Rows (NDJSON, one object per line):** `{"kind":"hourly","frame","hardware_type","ts":hour_start,"row_count","battery_count","battery_min_mv","battery_max_mv","battery_mean_mv","battery_last_mv","fw_version"}` for rolled-up hours (older first), then `{"kind":"raw","frame","hardware_type","ts","battery_mv","fw_version","boot_reason","rssi", ...13 wake columns}`, per frame ordered by `(ts, id)`, frames in id order, and a final `{"kind":"end","rows":N}` line so a client can tell a complete stream from a cut one (the response has no `Content-Length`; `Handler` is HTTP/1.0 style with `Connection: close`, `[VERIFIED: grep shows no protocol_version in companion/app.py]`).
**Exactly once:** open each frame's file read-only (`mode=ro`, `isolation_level=None`, `PRAGMA query_only=ON`, as `history_db._open_read_only` does), run `BEGIN`, then the hourly `SELECT`, then the raw `SELECT`, drain both with `fetchmany(2000)`, `COMMIT`. In WAL mode that is one snapshot, so a prune that commits mid-stream cannot move a reading from the raw part to the hourly part between the two reads. **Verified:** a reader opened before the prune, with 1,000 rows fetched, then the whole prune committed, then the rest fetched, saw exactly 525,600 of 525,600 rows `[VERIFIED: scratch run exp6]`. Do not page with separate transactions per page; that reintroduces the boundary race at the 90-day edge. No cursor is needed for streaming; `(ts, id)` ordering is only for determinism. A slow client cannot hold a snapshot forever: `Handler.timeout` sets the socket timeout (`companion/app.py:379-380`), which also bounds a stalled write; the WAL cannot be recycled past an open snapshot, so keep the request a single-threaded stream with no artificial pauses.
**Two stream segments, no double counting:** a straggler raw row inside an already rolled-up hour is a different reading from the ones aggregated in the hourly row, so emitting both is correct. State the rule in the docs: hourly rows are selected by `hour_start >= since AND hour_start < until`, so a `since` inside an hour excludes that hour's roll-up. Accept `since`/`until` in the existing strict `YYYY-MM-DDTHH:MM:SSZ` form but **do not reuse `parse_since`/`_valid_since`**: they reject anything older than `MAX_AGE = timedelta(days=400)` `[VERIFIED: companion/export_api.py:58,141-150]`, which would make a year of fleet history unreadable.
**Selection:** `frame=d_xxxxxxxx` (checked with `device_dirs.is_valid_device_id`, then looked up in `fleet.db`; reuse the logic of `export_api._registered_state_path`, which already also serves a retired frame whose data is kept), `type=<hardware key>` (validated against `hardware.REGISTRY`, `server/hardware.py:298`), and the time range. Frames come from `fleet_db.list_devices(conn)` (id, `hardware_type`, `state_path`, `name`) plus retired `pending_devices` rows (`previous_device_id`, `previous_state_path`, `hardware_type`); each `state_path` goes through `device_dirs.resolve_state_dir`, never a request value `[VERIFIED: server/fleet_db.py:1165-1174, 1624-1650; companion/export_api.py:179-212]`.
**Live frame default start:** when the live frame is selected and `since` is absent, start at the recorded clean-since date; when the caller gives an earlier `since`, still stream, but mark each live raw row older than the cut-off with `"clean": false` (or send an `X-Clean-Since` header). Never delete or hide those rows (D-11).

### Pattern 7: Where the route lives and who may call it
The existing `/api/export/*` family is authenticated by one bearer token (`SKYPANE_EXPORT_TOKEN`), registered `PUBLIC` in the route table because the handler checks its own token `[VERIFIED: companion/routes.py:152-162]`. A link in an admin page cannot carry a bearer header, so D-10's "the console lists frames and links to it" needs a **session** route. Recommended: one core in `server/history_export.py` and an `ADMIN_ONLY` `GET` route in a new `companion/console_export.py` appended to `console_routes.ROUTES` (default-deny; add a row `("GET", "<path>"): "admin-only"` to `test-support/matrix_rows_lifecycle.py` or a sibling, which `companion/test_access_matrix.py` requires). Optionally expose the same core on a bearer route next to `export_api.py` for curl-based analysis (Phase 78 will read "from the cut-off date, filtered to that frame"); if so it must not return a frame list (Pitfall 24 warns against widening the global token). Decide with the owner (Open Question 3).
**Streaming handler skeleton** (`ExportMixin._send_export` writes a whole body with `Content-Length`; the streaming route needs its own writer): `send_response(200)`, `Content-Type: application/x-ndjson; charset=utf-8`, `Content-Disposition: attachment; filename="battery-history-<scope>.ndjson"`, `Cache-Control: no-store`, `Connection: close`, `self._send_hardening_headers()`, `end_headers()`, then `wfile.write(chunk)` per `fetchmany`. Catch `quiet_server.CLIENT_ABORTS`. Caddy's companion block uses `encode zstd gzip` and `reverse_proxy` `[VERIFIED: deploy/Caddyfile:44-48]`; whether it flushes a chunk-less streamed body promptly is `[ASSUMED]` and does not affect correctness.

### Pattern 8: Cut-off date
**Store:** `fleet_db.meta_set(conn, META_LIVE_BATTERY_CLEAN_SINCE, "2026-...Z")` inside `fleet_db.transaction(conn)` together with `audit_append`. The `meta` table is `CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)` `[VERIFIED: server/fleet_db.py:150-152]` and `meta_get`/`meta_set` already exist (`server/fleet_db.py:520-529`); today's keys are `META_MIGRATED` and `META_BOOTSTRAP_OWNER`. **No schema step**, so `fleet.db` stays at `user_version` 5 and the previous release can still open the file, which a new step would break (`ARCHITECTURE.md` "Schema 5 and the previous release": a newer stamp makes the older code refuse the file). Store the same strict UTC form the export accepts.
**Approve from the report:** extend `server/repair_live_battery_history.py` (run today as `python3 -I server/repair_live_battery_history.py --state-dir ...`, `deploy/README.md` lines 1444 and 1451) so the dry run also prints, per other frame and overall, the first and last `ts` of the matching rows. Add `--record-clean-since <UTC time>`: refuse (exit 2, no write) when the value does not parse, is in the future, or is not later than the latest still-present matching row; otherwise write the meta key and an audit row with `AuditActor(None, "cli", None)` (the CLI actor used in `stub-server/fleet_cli.py:CLI_ACTOR`), target type `device`, target id the live device's id, detail `{"clean_since": ...}`. Open `fleet.db` with `fleet_db.connect(state_dir, create=False)`. The module is in the mypy list already; keep it typed. Document the run in `deploy/README.md` next to the existing repair steps.
**Gate the live prune on it (D-11 "Nothing is deleted before it"):** the nightly job reads the key through `fleet_db.connect_readonly` and, for the root `history.db` only, (a) does nothing when the key is absent or `fleet.db` is unreadable, (b) otherwise sets `horizon = min(horizon, clean_since)` so no live row older than the cut-off is rolled up or deleted. Rationale: matching foreign rows are found by comparing raw `(ts, battery_mv)` pairs with another frame's own history; once those rows are aggregated the repair can never find them. The EE04 began polling on 2026-11-01 and the production deploy waits for the Phase 47.1 gate, so without this gate the first contaminated hours reach the 90-day horizon around 2027-01-30 whatever the owner has done. The cost is a few thousand raw live rows that stay raw. This reading of D-11 is `[ASSUMED]`; see Open Question 4.

### Pattern 9: The nightly oneshot
- New `deploy/skypane-history-maintenance.service` modelled on `skypane-backup.service`: `Type=oneshot`, `User=skypane`, `ExecStart=/opt/skypane/venv/bin/python3 /opt/skypane/current/server/history_maintenance.py --state-dir /opt/skypane/state`, `ReadWritePaths=/opt/skypane/state`, `RestrictAddressFamilies=AF_UNIX`, `PrivateNetwork=true`, every key of `_COMMON_DIRECTIVES` in `deploy/tests/test_units.py:25-52`, a `TimeoutStartSec` (900 s is plenty; the whole prune of a year of 60-per-hour history measured 0.43 s plus about 2 s of grouping), `After=skypane-backup.service`.
- `skypane-history-maintenance.timer`: `OnCalendar=*-*-* 04:00:00 UTC`, `Persistent=true`, `RandomizedDelaySec=10m`, `Unit=...service`, `WantedBy=timers.target`. The backup is `03:15 UTC` plus up to 10 minutes of jitter (`deploy/skypane-backup.timer`), so 04:00 leaves a safe gap; `After=` is belt and braces. The ordering semantics of `After=` against an already-running oneshot are `[ASSUMED]` (systemd.unit documentation not fetched); the 04:00 gap makes it non-load-bearing.
- `deploy/activate.sh`: units are installed by the glob `skypane-*.service` / `skypane-*.timer`, but **enable and start are by explicit name** (`activate.sh:352` `systemctl enable ... skypane-backup.timer`, `:365` `systemctl start skypane-backup.timer`, the probe rollback loop at `:429`). Add the new timer to each, and add `server/history_maintenance.py --help` to the smoke-test chain (`activate.sh:203-213`). A rollback to the previous release reinstalls that release's unit files but leaves the new timer enabled, so it would fail nightly (file not found) until the next deploy; that is noisy but harmless and should be written in the README.
- Tests that must change with the new unit: `deploy/tests/test_units.py` (`_UNITS`, the `AF_UNIX` parametrisation, a timer-shape test like `test_backup_timer_shape`, the offline security score), `deploy/tests/test_activate.py:80` (an assertion for the new timer in the enable line), `deploy/README.md` file table (line 33 area) and a "History maintenance" section.
- Enumeration: add `device_dirs.history_state_dirs(root) -> list[tuple[label, state_dir]]` returning the root first (when `history.db` exists as a regular file), then every `devices/<id>` with a valid id, real directory, real file, no symlink. Three modules already copy this walk (`sqlite_migrations._history_paths`, `repair_live_battery_history._frame_histories`, `skypane_backup._device_ids`); do not refactor them in this phase, but make the new helper the one the job and its tests use. The loop must be filesystem-driven, not `fleet.db`-driven, so an orphaned directory left by `devices remove` stays bounded too. One failing file must not stop the others: catch per file, print one line per file with counts only (no row data), and exit 1 at the end if any failed.
- `--dry-run` (read-only, `mode=ro`): prints per file the `auto_vacuum` state, hours to roll up, rows to delete, freelist pages. Use it before the first production night.

### Anti-Patterns to Avoid
- **A bare `DELETE FROM device_health WHERE ts < ?`**: loses the sag information; roll up first (D-03).
- **A full `VACUUM` anywhere except the one-time conversion in the nightly job**, and never in the display path or the poll cycle.
- **Running the prune in `poll_cycle`** (it already prunes `poll_cycles` and `route_lookups`, see `prune_poll_cycles`, `server/history_db.py:607-647`): that code runs every 30 s on the shared time budget.
- **A `devices/*` glob without the live case**: the live frame's `history.db` is at the state root.
- **Paging the export with one transaction per page**: breaks exactly-once at the roll-up boundary.
- **Reusing `parse_since`** for the fleet route (400-day limit).
- **A new column on `device_health`**: `recent_device_health` returns `SELECT *`, and `stub-server/test_phase47_freeze.py` compares what lands in history. Keep the raw table untouched.
- **Putting the archive inside `devices/<id>/`**: the wipe deletes the directory.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Consistent copy of a live WAL database | `shutil.copy` of the file, `-wal` and `-shm` | `VACUUM INTO ?` (or `Connection.backup`) | a byte copy of a live WAL file tears; `VACUUM INTO` is a snapshot and does not block writers (measured) |
| Reclaiming freed pages | a custom compaction or periodic full `VACUUM` | `auto_vacuum=INCREMENTAL` + `PRAGMA incremental_vacuum(N)` + `wal_checkpoint(TRUNCATE)` | exactly the D-05 mechanism; measured 43 MB freed in 0.06 s |
| UTC hour bucketing | slicing `ts[:13]` | `history_db.instant_or_none()` then `astimezone(timezone.utc)` | the module's single parse path; handles `Z`, offsets and naive values the same way as `check_in_gaps` and `paris_day_or_none` |
| Frame directory resolution | joining a request string to the state root | `device_dirs.resolve_state_dir(root, state_path)` | rejects bad shapes, symlinks and escapes; the only code allowed to turn a `state_path` into a directory |
| Audit trail | a new log file | `fleet_db.audit_append` / `fleet_ops._audit_standalone` | append-only table with triggers, already rendered by the Activity page |
| Compression | a hand-written container | `gzip.open` | restorable anywhere |
| Atomic file publication | write-in-place | write `*.tmp`, `fsync`, `os.replace` (the pattern of `server/atomic_io.py` and `skypane_backup._write_checksum`) | a crash never leaves a half archive that the backup would ship |
| Admin access control | a new auth check in the handler | `route_types.ADMIN_ONLY` in the one route table + the access-matrix row | default-deny is enforced by `companion/test_access_matrix.py` |

**Key insight:** every hard part (consistency, space reclaim, atomic publish, access control, audit) already has a primitive in SQLite or in this repo; the work is wiring them in the right order and proving the invariants (no reading lost, no half archive, no write path blocked longer than a few hundred milliseconds).

## Runtime State Inventory

This is not a rename, but it migrates stored data in place and adds files, so each category is answered explicitly.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | The root `history.db` (live frame) and each `devices/<id>/history.db`: `device_health` raw rows; all files are `auto_vacuum=0` today (a copy of the real schema created by `history_db.connect()` reads 0 `[VERIFIED: exp1 output "auto_vacuum new file: 0"]`). Production file sizes are not known here (the `/tmp/skypane-prod-state` snapshot named in memory does not exist in this session). | Data migration: one-time `VACUUM` conversion per file (nightly job). Code edit: `connect()` sets incremental on new files. |
| Live service config | None outside git: no n8n/Datadog-style external config. `fleet.db` `meta` gets one new key (data, not schema). | Write via `--record-clean-since`; nothing to migrate. |
| OS-registered state | A new systemd unit and timer must be installed, enabled and started by `activate.sh` (explicit names, not the glob). | Edit `activate.sh`, add the unit tests; the first deploy after the Phase 47.1 gate enables it. |
| Secrets and env vars | None added. The unit needs no `EnvironmentFile` (the job takes `--state-dir`). `SKYPANE_EXPORT_TOKEN` is only touched if the optional bearer route is built. | None. |
| Build artifacts / installed packages | None (no package). The smoke check in `activate.sh` runs scripts from the release directory; `compileall` already byte-compiles it. | Add the new script to the smoke check. |

**Nothing found in "Live service config" and "Secrets" beyond the above — verified by reading `deploy/skypane-*.service`, `activate.sh` and the repo for env-var use.**

## Common Pitfalls

### Pitfall 1: `auto_vacuum` set after `journal_mode=WAL` is silently ignored on a new file
**What goes wrong:** every new frame's `history.db` is created non-incremental; the first prune frees pages that never return to the OS.
**Why:** SQLite fixes the mode when the header is first written; `PRAGMA journal_mode=WAL` writes it. `[CITED: sqlite.org/pragma.html#pragma_auto_vacuum]`.
**How to avoid:** set it first in `history_db.connect()` for `st_size == 0`; test that a file made through `connect()` reports 2. **Warning signs:** `PRAGMA auto_vacuum` returns 0 on a recent file.

### Pitfall 2: `incremental_vacuum` that frees one page
**What goes wrong:** the nightly job "runs" the pragma and reclaims nothing.
**How to avoid:** `.fetchall()` on the cursor `[VERIFIED: exp5]`; assert in the test that the freelist drops by close to N.

### Pitfall 3: Rolling up contaminated live rows before the repair
**What goes wrong:** foreign readings become part of hourly min/max/mean and can never be removed (Pitfall 18 of the milestone research).
**How to avoid:** the cut-off gate in Pattern 8; run the repair report and record the cut-off before the first production night, which the deploy runbook must say.

### Pitfall 4: A prune that overruns a lock window
**What goes wrong:** one huge transaction holds the write lock; the device server's 5 s busy timeout expires and the row is dropped silently while the request stretches (it also lengthens the awake time Phase 47.1 measures).
**How to avoid:** 5,000-row transactions, a short sleep between them, conversion only in the nightly window and only one file at a time; assert in a test that a concurrent writer thread never fails and never waits longer than 1 s.

### Pitfall 5: Dormant frame or restored file loses its "latest" row
**What goes wrong:** `recent_device_health`/`latest_device_health` return nothing once every raw row is older than 90 days.
**How to avoid:** horizon `min(now, newest_raw_ts) - 90 d`; test with a frame whose newest row is 200 days old.

### Pitfall 6: A column or ordering change that moves what Phase 47.1 measures
**How to avoid:** no change to `device_health`, the insert SQL, `record_device_health`, or the response of `/device/v1/display`; run `stub-server/test_phase47_freeze.py` in every plan's verification; the new `connect()` pragma is a file property only.

### Pitfall 7: Hourly rows read as raw by an old reader
`daily_battery_averages(conn, since=None)` reads every raw row `[VERIFIED: server/history_db.py:1008-1034]`; after the prune the days older than 90 vanish from an unbounded call. The only production caller passes a 90-day window (`companion/health_signals.py:206-217`, `BATTERY_TREND_WINDOW_DAYS = 90` in `companion/battery_chart.py:53`), so the chart is unchanged, **but only while the raw window is at least the chart window**. Add a test that imports both constants and asserts `RAW_RETENTION_DAYS >= BATTERY_TREND_WINDOW_DAYS`. Recommended small extension: when `since` is `None` or older than the first raw row, `daily_battery_averages` also reads the hourly table and merges `battery_sum_mv`/`battery_count` by Paris day, so the unbounded result equals the pre-prune result exactly (a golden comparison test). `check_in_gaps` has no production caller (`grep` shows only tests and a comment in `server/wake.py:108`); document that gaps are raw-window only. Update the now false statements "history is kept forever, nothing is deleted here" in `companion/health_signals.py:198-203` and the "keep-forever retention" wording in the `server/history_db.py` module docstring (lines 11-17 talk about `runway_events`; check each).

### Pitfall 8: Archive failures that look like success, or success that leaves no audit trail
Write the audit row only after the file is renamed into place and re-read; write it in its own transaction; make the failed path leave the directory untouched (test by pre-creating the archive directory as a file, or making it read-only, and asserting `devices/<id>/` is byte-identical afterwards).

### Pitfall 9: Backup drift or double-archiving
A new top-level `history-archive/` entry not in `INCLUDE_DIRS` is reported as drift and silently left out of the archive (`skypane_backup.py:344-348`). Add it and a test in `deploy/tests/test_backup.py` (restore round trip, no drift line).

### Pitfall 10: Tests pinned to schema version 1
These assertions change with step 2 and again with Phase 72: `server/test_sqlite_migrations.py:349` (`HISTORY_SCHEMA_VERSION == 1`), the report-string asserts at lines 621-622, 664-667, 708, and `deploy/tests/test_backup.py:1042,1050` (`current=1 target=1`). `server/test_config_history.py:1301-1317` is written relative to the constant and keeps working.

## Code Examples

### Existing `device_health` shape (what the roll-up reads)
```python
# Source: server/history_db.py:166-179 (read this session)
"CREATE TABLE IF NOT EXISTS device_health ("
"id INTEGER PRIMARY KEY, "
"ts TEXT NOT NULL, "
"battery_mv INTEGER, "
"fw_version TEXT, "
"boot_reason TEXT, "
"rssi TEXT, "
# A re-tail of an overlapping log range can't double-count:
# inserts use INSERT OR IGNORE against this constraint.
"UNIQUE(ts, battery_mv)"
")"
# plus: CREATE INDEX IF NOT EXISTS idx_device_health_ts ON device_health(ts)
```
Wake columns added by guarded `ALTER TABLE` (`server/wake_stats.py:41-46`): `WAKE_COLUMNS` = `"wake_seq", "boot_ms", "wifi_ms", "wifi_attempts", "prev_seq", "prev_awake_ms", "prev_request_ms", "prev_download_ms", "prev_draw_ms", "prev_spi_ms", "prev_tls_ms", "prev_redraw", "prev_outcome"`. The existing export row order is `ts, battery_mv, fw_version, boot_reason, rssi` then those 13 (`_COLUMNS` in `companion/export_api.py:71`).

### Step registration (the Phase 72 ordering point)
```python
# Source: server/history_db.py:292-296 and 88-92 (read this session) -- today:
HISTORY_SCHEMA_VERSION = 1
HISTORY_STEPS = (
    sqlite_migrations.Step(
        HISTORY_SCHEMA_VERSION, "initial-schema", _create_initial_schema,
        _initial_schema_impact),
)
# Phase 71 adds a second Step(2, "device-health-hourly", _create_device_health_hourly, impact)
# and raises HISTORY_SCHEMA_VERSION to 2.
```

### Roll-up batch (prototype that ran, trimmed)
```python
# Prototype verified in the scratch directory; the real code must stay under 80 lines per function.
conn.execute("BEGIN IMMEDIATE")
try:
    rows = conn.execute(
        "SELECT id, ts, battery_mv, fw_version FROM device_health "
        "WHERE ts < ? ORDER BY ts, id LIMIT ?", (horizon_text, limit)).fetchall()
    groups = group_complete_hours(rows, horizon, batch_full=len(rows) == limit)
    for hour, items in groups.items():
        upsert_hour(conn, hour, items)            # INSERT ... ON CONFLICT(hour_start) DO UPDATE
    delete_ids(conn, [i for items in groups.values() for i, *_ in items])   # 500-id chunks
    conn.execute("COMMIT")
except BaseException:
    conn.execute("ROLLBACK")
    raise
```

### One-time conversion and reclaim
```python
# Source: scratch runs exp2/exp3/exp5; SQLite docs: sqlite.org/pragma.html, lang_vacuum.html
conn.isolation_level = None
conn.execute("PRAGMA busy_timeout=30000")
if conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 0:
    conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
    conn.execute("VACUUM")                 # WAL mode keeps working; needs ~2x free space
conn.execute("PRAGMA busy_timeout=5000")
while freelist_count(conn) and time_left():
    conn.execute("PRAGMA incremental_vacuum(2000)").fetchall()
conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
```

### Archive
```python
# Source: scratch runs exp2/exp4 (VACUUM INTO with a bound filename, gzip stream)
src = sqlite3.connect(history_path, timeout=30)          # not mode=ro: VACUUM INTO needs no write
src.execute("VACUUM INTO ?", (partial_path,))            # target must not exist
...
with open(partial_path, "rb") as plain, gzip.open(gz_tmp, "wb", compresslevel=6) as out:
    shutil.copyfileobj(plain, out, 1 << 20)
os.replace(gz_tmp, final_path)
```
(Open the source with a normal read connection; the existing backup does the same, `deploy/backup/skypane_backup.py:175-195`.)

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| keep-forever `device_health` (hardware/BATTERY-RUN.md "never pruned") | 90 days raw + hourly roll-up | this phase | docs that say "kept forever" (`hardware/BATTERY-RUN.md:93-94`, `companion/health_signals.py:201`) become history; the old doc is a dated record, add a note rather than rewriting it |
| Single-frame export, 100,000 rows, whole body in memory (`companion/export_api.py:57,319-344`) | admin fleet stream, no cap | this phase | the old route and its 413 stay unchanged and keep serving raw rows only |
| `VACUUM INTO` as a CLI curiosity | the archive primitive | n/a | stable since SQLite 3.27 `[ASSUMED]` |

**Deprecated/outdated:** nothing is removed. `compression.zstd` exists in 3.14 but is not used.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Production's libsqlite3 (Ubuntu 26.04) supports `VACUUM INTO` and the pragmas used (anything >= 3.27) | Standard Stack | The archive step fails at runtime; plan a one-line probe (`sqlite3.sqlite_version`) in the unit test and in the job's `--dry-run` |
| A2 | Production `history.db` sizes are small (the 92 MB measured is a one-year worst case at 60 wakes per hour; the live frame's real cadence is lower) and the VPS disk (40 GB, `deploy/README.md`) has more than 2.5x headroom | Pattern 2 | A conversion could take longer than 5 s on the VPS disk or fail on space; mitigated by the disk-free check and by logging duration; run the job's `--dry-run` on the real state first |
| A3 | Legacy rows from the old Caddy tailer are stored as `+00:00` UTC like current rows | Pattern 3 | Hours with other offsets bucket differently from a text compare; the grouping via `instant_or_none` and the "leave unparseable or not-yet-complete rows" rule make this safe, but add a fixture with a `+02:00` row |
| A4 | `After=skypane-backup.service` delays the maintenance start while a backup is running | Pattern 9 | Overlapping IO only; the 04:00 gap makes it non-load-bearing |
| A5 | Caddy flushes a streamed, length-less response promptly | Pattern 7 | A client sees the stream late, never wrong; a Caddy `flush_interval` would be the fix |
| A6 | D-11 "Nothing is deleted before it" means pre-cut-off live rows are neither rolled up nor deleted, and the live frame's roll-up waits for a recorded cut-off | Pattern 8 | If the owner meant only "the cut-off itself deletes nothing", the gate is unnecessary but harmless (rows stay raw); the opposite error (no gate) would bake contamination in |
| A7 | gzip is an acceptable archive format (restorable with `gunzip`) | Pattern 5 | None practical; D-07 only says compressed |
| A8 | The hourly roll-up deliberately drops the 13 per-wake `X-Wake-Stats` columns (awake, wifi, redraw times) after 90 days, because D-02 lists only battery fields and the firmware version | Pattern 1 | Later energy analyses (Phase 75 DIAG-05, Phase 78) can only use the last 90 days of those columns; confirm this is accepted (Open Question 5) |

## Open Questions

1. **Does reassign get an archive too?**
   - What we know: `reassign_frame` wipes a non-live frame's directory (`_reset_directory`), including its history; D-09 names only "re-activate or remove".
   - What's unclear: whether the owner counts reassign as in scope.
   - Recommendation: include it; it is the same helper and the same guard. Without it a history is lost on every handover (and Phase 77 gift frames will reassign).

2. **Does `devices remove` archive without wiping, and is the live layout exercised only there?**
   - What we know: the CLI removes the row and leaves the directory; the live frame is never wiped; D-09 says the archive "holds for the live frame's layout".
   - Recommendation: archive in `cmd_devices_remove` for every layout (before `fleet_db.remove_device`), and unit-test `archive_history(root, ".", ...)` directly. No console route removes a frame today.

3. **Session route only, or also a bearer-token twin?**
   - Recommendation: build the admin-session route (satisfies "list frames... links to it"); add the bearer twin only if the owner's curl-based analysis in Phase 78 needs it, with no frame list on the token route.

4. **Confirm the gate on the live frame's roll-up (A6).** Recommendation: gate on the recorded cut-off.

5. **Confirm the roll-up keeps only battery fields (A8)**, or extend it with a few cheap per-hour aggregates of the wake columns (for example the mean of `prev_awake_ms`) that D-02 does not list.

6. **Exact `--record-clean-since` semantics and the report wording**: planner to fix with the owner (guard "later than the latest present matching row", UTC timestamp form).

7. **Where the console shows the list and link.** The Fleet page rows (`companion/pages/fleet_frames_list.py`) show name, owner and status, and a frame's header shows `hardware · id` (`companion/pages/fleet_page.py:243`); the System view is the platform-wide page. Recommendation: a card on the System view listing frames with their type and a download link each (plus one per type and one for everything), and a link on the frame's battery detail view. Needs the UI contract (`sketch-findings-skypane`) and English plus French strings.

8. **First production night.** Run `history_maintenance.py --dry-run` on the real state before enabling the timer, and record the cut-off before the first live roll-up; the deploy itself waits for the Phase 47.1 gate.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3 | tests, scratch runs | yes | 3.14.7 | — |
| SQLite (via `sqlite3`) | everything | yes | 3.53.4 locally | production version `[ASSUMED]` |
| `gzip`, `shutil`, `http.server` (stdlib) | archive, streaming | yes | stdlib | — |
| systemd / `systemd-analyze` | unit tests (offline security score) | not on this Mac | — | the test skips when `systemd-analyze` is absent (`deploy/tests/test_units.py:230-250`); CI runs it |
| Playwright Chromium | companion browser tests | not probed | — | `SKYPANE_REQUIRE_BROWSER=1` makes CI fail on a missing browser; a UI link needs a real-device check anyway |
| Production state snapshot | real file sizes and VACUUM timing | no (`/tmp/skypane-prod-state` absent) | — | run `--dry-run` on the VPS before enabling; the scale test below stands in |

**Missing dependencies with no fallback:** none.
**Missing dependencies with fallback:** production state copy (use the scale test and the dry run).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9 with pytest-xdist, pytest-cov, pytest-socket (`pyproject.toml` `[tool.pytest.ini_options]`), `minversion = "9.0"` |
| Config file | `pyproject.toml` (`testpaths = ["server", "stub-server", "companion", "test-support", "deploy", "hardware", "scripts"]`) |
| Quick run command | `server/.venv/bin/python3 -m pytest server/test_history_maintenance.py server/test_history_archive.py server/test_history_export.py -x -q --no-cov` |
| Full suite command | `./scripts/run-all-tests.sh` (coverage floor 96 %) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| BAT-01 | Roll-up values per hour: min, max, sum/mean, last by `(ts, id)`, row and battery counts, last non-null `fw_version`; NULL-battery rows counted in `row_count` only | unit | `pytest server/test_history_maintenance.py -k rollup_values` | no, Wave 0 |
| BAT-01 | No hour disappears: `raw_after + sum(row_count) == raw_before` across many batch sizes, including a full batch that cuts an hour | unit | `... -k no_reading_lost` | no, Wave 0 |
| BAT-01 | Idempotent and atomic: exception injected between upsert and delete rolls both back; second full run is a no-op; straggler row in a rolled hour merges (counts add, min/max, last by `ts`) | unit | `... -k idempotent` | no, Wave 0 |
| BAT-01 | Horizon: `min(now, newest_ts) - 90 d`; dormant frame keeps its last 90 days raw; future-dated garbage row ignored; unparseable and `+02:00` fixtures | unit | `... -k horizon` | no, Wave 0 |
| BAT-01 | Live frame included: `history_state_dirs` yields root first then valid `devices/<id>`, skips symlinks and invalid names; the job rolls up the root and two device files | unit | `pytest server/test_device_dirs.py -k history_state_dirs` and `server/test_history_maintenance.py -k live_frame_included` | partly (test_device_dirs.py exists) |
| BAT-01 / BAT-03 | Live root gate: no cut-off recorded or `fleet.db` unreadable -> root untouched; recorded -> only rows at or after it rolled up | unit | `... -k live_gate` | no, Wave 0 |
| BAT-01 | `auto_vacuum`: a file made by `history_db.connect()` reads 2; a populated 0 file converts to 2 with identical rows, `integrity_check` ok, `user_version` and WAL kept; conversion refused cleanly when free space is insufficient (monkeypatch `shutil.disk_usage`) | unit | `... -k auto_vacuum` | no, Wave 0 |
| BAT-01 | `incremental_vacuum` really frees (freelist drops by about N per step; file shrinks after checkpoint) | unit | `... -k reclaim` | no, Wave 0 |
| BAT-01 | Scale (marked `slow`): 525,600-row one-year table, 60 wakes per hour: prune time under a generous bound, file size after reclaim below about 0.6 of before (measured 0.5), row invariant holds, backup (`skypane_backup.backup`) still succeeds and its archive restores | integration | `pytest server/test_history_maintenance_scale.py -m slow` | no, Wave 0 |
| BAT-01 | Concurrency: a writer thread inserting through `history_db.connect()` during conversion and prune loses no row and never waits more than 1 s | integration | `... -k concurrent_writer` | no, Wave 0 |
| BAT-01 | Readers unchanged: `recent_device_health`, `latest_device_health`, `daily_battery_averages(since=90 d)` identical before and after a prune; with the hourly merge `since=None` equals the pre-prune result; `RAW_RETENTION_DAYS >= BATTERY_TREND_WINDOW_DAYS` | unit | `pytest server/test_config_history.py companion/test_battery_chart_window.py` | partly |
| BAT-01 | Phase 47.1 freeze and golden hashes still green | regression | `pytest stub-server/test_phase47_freeze.py server/test_golden_giant_render.py -q --no-cov` | yes |
| BAT-01 | Schema: step 2 creates the table on a v1 file; two processes opening a fresh file at once end identical; contiguous step versions; report lists the pending step | unit | `pytest server/test_sqlite_migrations.py` (update lines 349, 621-622, 664-667, 708 and `deploy/tests/test_backup.py:1042,1050`) | yes (must be edited) |
| BAT-01 | Unit and timer: hardening directives, `AF_UNIX`, timer shape (04:00 UTC, Persistent, jitter), offline security score; `activate.sh` enables and starts the timer and smoke-checks the script (real run of the fake root) | unit | `pytest deploy/tests/test_units.py deploy/tests/test_activate.py` | yes (must be edited) |
| BAT-01 | Backup: `history-archive/` is in the archive, no drift line, restore round trip, `.tmp` partial excluded | unit | `pytest deploy/tests/test_backup.py -k history_archive` | yes (add cases) |
| BAT-01 (SC2) | Archive content: gunzip + `sqlite3` read gives the same `device_health` rows as the source at snapshot time; non-live and live layout (`state_path "."`) both archived; frame without `history.db` is a no-op with an `archived: false` audit | unit | `pytest server/test_history_archive.py` | no, Wave 0 |
| BAT-01 (SC2) | Failure path: archive dir unwritable / `VACUUM INTO` error -> `ArchiveFailed`, directory byte-identical, pending row still retired, failed audit row with the new reason, no "archived" audit row | unit | `pytest server/test_fleet_ops.py -k archive_failure` | yes (add) |
| BAT-01 (SC2) | Ordering: the archive file and its audit row exist before the directory is renamed aside (assert by hooking `_move_aside`) | unit | `... -k archive_before_wipe` | yes (add) |
| BAT-01 (SC2) | Real argv for the CLI: `fleet_cli.py devices reactivate` / `devices assign` / `devices remove` run through a subprocess with real arguments against a seeded state; exit 2 with the message on archive failure | integration | `pytest stub-server/test_fleet_cli.py -k archive` | yes (add; do not stub the CLI) |
| BAT-01 (SC2) | Console: `handle_reactivate` shows the dedicated archive-failed flash, keeps the frame retired; the success path audits; Activity page labels the new actions in both languages | unit | `pytest companion/test_console_lifecycle.py companion/test_console_audit_page.py` | yes (add) |
| BAT-02 | Stream exactly once: > 100,001 rows in one frame (real, no monkeypatched cap), duplicate `ts` values, mix of hourly and raw rows; concatenated output equals the expected multiset; `end` line count equals the rows | integration | `pytest server/test_history_export.py -k exactly_once` | no, Wave 0 |
| BAT-02 | Snapshot guarantee: prune commits between two `fetchmany` calls of the generator, and `raw + sum(row_count)` still equals the total | integration | `... -k snapshot_during_prune` | no, Wave 0 |
| BAT-02 | Filters: frame, hardware type, `since`/`until` (hour-selection rule), retired frame readable, unknown frame -> 404, bad `type` or id -> 400, no request text reaches a path | unit | `pytest companion/test_console_export.py` | no, Wave 0 |
| BAT-02 | Access: route row in the access matrix (admin-only); non-admin and anonymous get the standard refusals; no CSRF needed (GET); no MAC, owner, token or name in any line | unit | `pytest companion/test_access_matrix.py companion/test_console_export.py -k access` | yes (add row) |
| BAT-02 | Page: System view and battery view list frames with hardware type and a working download link; English and French strings; phone width (browser test, plus the real-device check from memory) | browser | `pytest companion/test_browser_fleet_export.py` | no, Wave 0 |
| BAT-02 | Old route unchanged (`/api/export/battery-history`, 413 at the cap, 400 on a bad `since`) | regression | `pytest companion/test_export_battery_history.py companion/test_export_battery_device.py` | yes |
| BAT-03 | `--record-clean-since` via real argv (`python3 -I server/repair_live_battery_history.py ...`): refuses unparseable, future, earlier-than-latest-match values with no write; success writes `meta` key and audit row; second run with the same value is idempotent; `fleet.db` `user_version` stays 5 | integration | `pytest server/test_repair_live_battery_history.py -k clean_since` | yes (add) |
| BAT-03 | Report prints first and last matching `ts` per frame and overall, names ids and counts only (no MAC, secret or token) | unit | `... -k report_dates` | yes (add) |
| BAT-03 | Read-out default start for the live frame is the recorded date; an earlier explicit `since` streams but flags rows before the cut-off | unit | `pytest companion/test_console_export.py -k clean_since` | no, Wave 0 |

### Sampling Rate
- **Per task commit:** the quick command above plus `pytest stub-server/test_phase47_freeze.py -q --no-cov`.
- **Per wave merge:** `./scripts/run-all-tests.sh` (full suite; browser shards on CI).
- **Phase gate:** full suite green, `ruff`, `mypy`, `scripts/check_function_size.py check`, `scripts/check_comment_history.py check`, coverage at or above the 96 % floor, before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `server/test_history_maintenance.py` and `server/test_history_maintenance_scale.py` (roll-up, horizon, conversion, reclaim, concurrency, scale; the scale file uses the `slow` marker and builds the table in `tmp_path` as in the scratch run)
- [ ] `server/test_history_archive.py`
- [ ] `server/test_history_export.py`
- [ ] `companion/test_console_export.py`, `companion/test_browser_fleet_export.py`, a battery-chart-window guard test
- [ ] Shared fixture: a helper that seeds a year of `device_health` rows into a frame directory and a seeded two-frame fleet (reuse `test-support/skypane_two_device_fleet.py` and `test-support/skypane_live_state.py`)
- [ ] Add every new `server/*.py` module that is fully annotated to `[tool.mypy] files`
- [ ] No framework install is needed.
- [ ] New slow test: confirm its weight appears in `scripts/ci_shard_weights.json` or accept the median default (`scripts/ci_shards.py` documents the fallback)

## Security Domain

`security_enforcement` is not set to false in `.planning/config.json`, so this section applies.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | yes (the export) | admin session cookie through the existing sign-in for the console route; `hmac.compare_digest` + the failure throttle for the optional bearer twin (reuse `export_api`) |
| V3 Session Management | inherited | existing sessions; the route is a plain GET so no CSRF token applies |
| V4 Access Control | yes | `route_types.ADMIN_ONLY` default-deny plus a row in the access-matrix test; archives are never served over HTTP |
| V5 Input Validation | yes | frame id by `DEVICE_ID_RE`, hardware type by `hardware.REGISTRY` membership, `since`/`until` by a strict anchored regex and `strptime`; all SQL values bound parameters; `PRAGMA` and table names from fixed tuples only |
| V6 Cryptography | no | nothing signed or encrypted here; archives are not secret-bearing (battery telemetry only) |
| V12 Files | yes | archive names built from a validated id, a UTC timestamp and a fixed reason set; `0o750` directory, `UMask=0027`; write `*.tmp`, `fsync`, `os.replace`; never follow symlinks (`resolve_state_dir`) |

### Known Threat Patterns for stdlib Python + SQLite + systemd

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Path traversal through a frame id or state path | Tampering | `device_dirs.is_valid_device_id`, `resolve_state_dir` (refuses symlinks and escapes); never join request text to a path |
| SQL injection through filter parameters | Tampering | bound parameters only; hardware type and frame id validated before the query |
| Unbounded stream used for denial of service | Denial of service | admin-only, one thread per request, socket timeout, single snapshot; no per-request server buffer |
| Another frame's data exposed to a non-admin | Information disclosure | admin-only route; the line carries frame id and hardware type, never MAC, owner e-mail, name, location, token or secret |
| Archive of a frame leaks to the wrong party | Information disclosure | archives live under the state root, group-readable only by the service user and covered by the existing backup controls; not under `gallery/` or any served path |
| Lost or corrupt archive treated as success | Repudiation / data loss | `quick_check`, gzip re-read, audit row only after publication, failure refuses the wipe |
| Prune blocks the device server or poll | Denial of service | small transactions, 5 s busy timeout kept, conversion in the nightly window, concurrent-writer test |
| Timer job running with excess privilege | Elevation of privilege | the common hardening table, `PrivateNetwork=true`, `RestrictAddressFamilies=AF_UNIX`, `ReadWritePaths=/opt/skypane/state` only, offline score under 20 |
| Audit rows with secrets | Information disclosure | `audit_append` detail holds names, counts and reasons only, truncated to 1,000 characters |

## Sources

### Primary (HIGH confidence)
- Repository files read this session: `server/history_db.py`, `server/sqlite_migrations.py`, `server/device_dirs.py`, `server/fleet_ops.py`, `server/fleet_db.py` (schema, `meta`, audit API), `server/wake_stats.py`, `server/repair_live_battery_history.py`, `companion/export_api.py`, `companion/console_lifecycle.py`, `companion/console_routes.py`, `companion/route_types.py`, `companion/routes.py`, `companion/health_signals.py`, `stub-server/fleet_cli.py`, `stub-server/byos_server.py` (`_record_device_health`), `deploy/backup/skypane_backup.py`, `deploy/activate.sh`, `deploy/skypane-backup.{service,timer}`, `deploy/skypane-poll.{service,timer}`, `deploy/Caddyfile`, `deploy/tests/test_units.py`, `deploy/tests/test_activate.py`, `deploy/tests/test_backup.py`, `ARCHITECTURE.md`, `deploy/README.md`, `pyproject.toml`.
- Scratch experiments run this session in the session scratchpad directory (exp1 to exp6): schema load, in-place conversion with a concurrent writer, `VACUUM INTO`, `auto_vacuum` ordering, `incremental_vacuum`, WAL growth, gzip and zstd, snapshot reader across a prune, rollup invariant.
- sqlite.org `pragma.html` (auto_vacuum, incremental_vacuum, wal_checkpoint) and `lang_vacuum.html` (VACUUM INTO, auto_vacuum change in WAL mode, free space), fetched this session.

### Secondary (MEDIUM confidence)
- `.planning/workstreams/v1-3/research/PITFALLS.md` pitfalls 17, 18, 24; ROADMAP Phase 71 section; the project memory entries (stubbed CLI contracts, real-device UI verification).

### Tertiary (LOW confidence)
- systemd ordering semantics for `After=` against a running oneshot; Caddy flush behaviour for length-less responses; production SQLite version and file sizes (all tagged `[ASSUMED]` above).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - stdlib only, nothing to install.
- Architecture: HIGH - the roll-up, conversion, archive, snapshot-stream and reclaim mechanisms were each exercised on the real schema; the lifecycle call sites and route table were read in full.
- Pitfalls: HIGH for the SQLite behaviours (measured and documented), MEDIUM for deploy ordering and proxy streaming (assumed, low impact).

**Research date:** 2026-11-29
**Valid until:** 2026-12-29 (the code base moves with Phases 72 to 74; recheck `HISTORY_STEPS`, `fleet_ops` and `console_routes.ROUTES` before planning if they changed)
