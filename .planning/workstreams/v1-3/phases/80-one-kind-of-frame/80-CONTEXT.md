# Phase 80 context: one kind of frame

Owner decisions (2026-12-09): the historical live frame is treated exactly like every other frame ("identical at 100%"); dead elements are removed; reassigning ANY frame keeps its data (option A: settings, history and gallery kept, no wipe, no restart; co-managers lose access).

## Findings

- The live frame is the one `devices` row with `state_path = "."`; its files sit in the state root next to the fleet-shared files.
- Per-frame files in the root (move): `device_config.json`, `poll_state.json`, `battery_state.json`, `history.db` (+ `-wal`, `-shm`), `calendar_rules.json`, `calendar_url.secret`, `colour_rules.json`, `gallery/`, `panel.bin`. Fleet-shared files stay (`manual_resolutions.json`, `airline_*.json`, `illustration_*`, `firmware/`, `fleet.db`, `history-archive/`, `request_ledger.*`, `poll.lock`, `fleet_status.json`, previews, `pairing/`).
- The display response already tells the frame its image URL, so moving the live frame to the per-frame image route needs no firmware change.
- The previous release already treats any `devices/<id>` row as an ordinary frame, so after the data move it serves the migrated layout (code rollback stays safe; only a `fleet.db` schema change would lock it out, and this phase adds none).

## Order across a deploy

1. PR 80-01 ships the move step, run by `activate.sh` after the backup and the fleet migration and before the swap, inside a short service quiet window. Until the step has run, nothing else changes.
2. PR 80-02 (reassign keeps data) is independent and safe on both layouts.
3. PR 80-03 deletes the legacy layout. Merge it only after 80-01 has been deployed and the step has reported "done" on production.

## Rollback

Per run: the step journals into `live_frame_migration.json` and never deletes: copies are verified, then the originals are renamed into `retired-legacy/live-frame-<UTC>/`. `--revert` puts them back and sets the row back to `.` (valid only before new data was written under `devices/<id>`; otherwise restore the pre-deploy backup archive).
