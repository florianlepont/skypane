---
id: SEED-019
status: dormant
planted: 2026-11-15
planted_during: "v1.2, Phase 65 discuss: the owner moved all battery discharge work out of Phase 65 into a dedicated phase."
trigger_when: "Milestone v1.5, moved by the owner on 2026-12-16 (was v1.3, Phase 78) so the analysis can use field battery data from the delivered frames' telemetry; surface it at /gsd-new-milestone."
target_milestone: v1.5
scope: medium
requirement: BAT-01 (moved from Phase 65)
---

# SEED-019: Battery discharge and curve validation (both frames)

## Why This Matters

The percentage shown on the frame and in the companion rests on a curve calibrated once on the old 3000 mAh pack of the live frame. Nothing measured shows that the curve, the low-battery threshold and the battery tests are right for the two packs now in use. The owner wants full discharges, in a dedicated phase, not mixed with the runway 3 tracking check.

## Scope

- Full discharge of the live frame's new pack (Soldered 333290, 10000 mAh, connected 2026-11-11). The owner decides whether it may go below the 3300 mV BATTERY EMPTY park.
- Full discharge of the second frame (EE04, 7.3 inch). The owner runs the measurements: log, capacity, shutdown time. Sheet and capture method: `hardware/SECOND-HARDWARE-BATTERY.md`.
- Review of what the battery tests prove and do not prove: `hardware/BATTERY-MODEL.md`, SEED-006, the Phase 56 profiles, the Phase 47.1 wake-energy work.
- Check the voltage-to-percentage curve and the low-battery threshold of each battery against its measured discharge. Unmeasured values stay provisional, with the gap listed.
- The companion shows the same percentage as the frame's profile for each type.

## Known facts

- Old pack, run one: discharged to 2946 mV (the 0 % knot). Run two stopped at the 3300 mV park (6 % on the curve).
- The top segment (4000 to 4112 mV) is not calibrated against a discharge; 100 % means a reading on the charger.
- A resting pack reads about 4.03 to 4.06 V. Whether the ADC reads about 100 mV low or the charger stops below 4.2 V is open; only a multimeter reading across the pack connector settles it.
- Capacities are vendor ratings, never measured.
- Recorded telemetry: `GET /api/export/battery-history` (2026-11-01 to 11-15 held 2 865 readings, 3886 to 4180 mV, packs not told apart).

## Handover from Phase 64, 2026-11-29

Phase 64 criterion 7 was closed by owner decision on 2026-11-29. The battery refinement method is now fleet telemetry: the `battery_mv` that delivered frames send at every wake, stored per device in `device_health`, instead of more manual bench tests. Phase 64 hands over, not measured and not claimed: battery sense levels 2 and 3 (about 3.9 V and 3.7 V; only one level, 4.12 V multimeter against 4098 mV, was taken on 2026-11-18), the EE04 discharge profile, the sleep and refresh currents, and `FP_MIN_REFRESH_SPACING_S`. The wake-energy side stays with the Phase 47.1 energy model. A multimeter comparison on a reference frame remains possible later.

## Fleet telemetry readiness: findings and the three steps, 2026-11-29

Owner decision of 2026-11-29: "Oui, ajoute les trois étapes à la SEED-019". The battery refinement method of this seed is telemetry from delivered frames (`battery_mv` at every wake, stored per device in `device_health`), not bench tests. Source: a read-only code analysis of origin/main on 2026-11-29. It is an analysis, not a test on a running fleet; anything not confirmed is marked UNVERIFIED. The estimates below are not measurements.

Findings:

- **Capture is ready.** Every wake sends `X-Rssi`, `X-Battery-Mv`, `X-Fw-Version`, `X-Boot-Reason` and `X-Wake-Stats` (current wake plus the previous wake's timings). The server validates strictly, and a write failure never breaks a poll (`firmware/main/api_client.c`, `firmware/main/wake_telemetry.c`, `stub-server/byos_server.py`, `server/wake_stats.py`). A wake that never reaches the server loses its own battery, rssi and boot reason. Its timings reach the server in the next wake only if that one succeeds (single RTC slot in `firmware/main/wake_record.c`).
- **Storage.** One `history.db` per device under `devices/<id>/` (WAL, busy_timeout 5000 ms). Non-live frames are written by the request handler (`_record_device_health`). The live 13.3 inch frame's rows come from tailing Caddy's JSON access log in the poll cycle (`server/polling/poll_cycle.py`, `server/history_db.py`). The log rolls at about 10 MiB, which is lossy at fleet request rates. OPEN QUESTION, UNVERIFIED: the tailer filters on the URI only and its header allow-list has no device id, so other frames' lines could be ingested into the live frame's database. To verify against the Caddy configuration.
- **Retention.** None for `device_health`; only `poll_cycles` and `route_lookups` are pruned, at 14 days. Estimated growth is about 190 bytes per row: about 105k rows and 20 MB per device per year at 12 wakes per hour, about 526k rows and 100 MB at 60 wakes per hour (the minimum interval is 60 s). That is about 20 to 100 GB per year for 1000 frames.
- **Backup.** Daily timer; every `devices/<id>/history.db` is included, in one full tar.gz per day, newest 14 kept. No incremental. Caddy access logs are not archived. A directory orphaned by `devices remove` is still archived.
- **Lifecycle.** Retire keeps the history and the export still reads it. Re-activate wipes it. `devices remove` removes only the `fleet.db` row and leaves the directory; the export then answers 404.
- **Read-out.** `GET /api/export/battery-history?since=...&device=<id>` (`companion/export_api.py`): one device per request, one global bearer token (`SKYPANE_EXPORT_TOKEN`), a 100,000 rows cap (about 70 days at 60 wakes per hour), the whole body in memory, no listing of devices, no aggregate, no hardware-type column. Any frame is readable with the one token.
- **Per type.** The battery profiles per hardware type in `server/hardware.py` are all provisional; the EE04 one is copied from the EE02 and labelled not a measurement. Without a reference the telemetry cannot tell whether the voltage reading is right (ADC offset and divider differ per unit; only one multimeter comparison exists: 4.12 V against 4098 mV on one EE04 on 2026-11-18). The telemetry carries no cell identity, capacity, age or temperature.
- **Privacy and consent.** Telemetry is collected from every frame at every poll, with no opt-in or opt-out in code. Owners and co-managers see it on companion pages, the admin console shows the fleet, and the export token reads any frame. `COMPLIANCE.md` has no section on device telemetry and no companion page says what a frame reports. Facts only, no legal reading.
- **Wire contract.** `PROTOCOL.md` is cited in code comments (`firmware/main/api_client.c`, `stub-server/byos_server.py`) but does not exist in the repository. The wire contract lives only in code.

The three steps, in this order:

1. **Retention policy for `device_health`**: raw rows for N days, then hourly or daily downsampling that keeps the wake columns needed for battery work; and a defined behaviour of `devices remove` and re-activate towards the history (archive or export before a wipe). Why: the table grows without bound and two lifecycle actions destroy or orphan the very data the method relies on.
2. **Fleet read-out**: a listing of device ids with hardware type, a hardware-type column or filter, a paged or streamed response beyond the 100k-row cap, and a token scoped to the frames its holder may see; check the Caddy-tailer attribution question at the same time. Why: the current export cannot read a fleet, and one token reads every frame.
3. **A reference step per hardware type before refining any curve**: a few multimeter or fuel-gauge points per type and a recorded cell identity; then document in `COMPLIANCE.md` and the companion what each frame reports and who can read it. Why: telemetry cannot validate a voltage reading that has no reference, and the frames report data nobody has told their owners about.

None of this blocks Phase 64 (closed by owner decision). The sequencing against Phase 66 (security audit) and Phase 67 (cleanup) is for the owner to decide; no milestone or phase is assigned here. The seed stays at v1.3.

## Must not break

Golden hashes of the legacy render, `stub-server/test_phase47_freeze.py`, and the live frame's battery display until a corrected curve is agreed with the owner. Do not edit Phase 47, 47.1 or 58 files.

## Breadcrumbs

`hardware/BATTERY-MODEL.md`, `hardware/SECOND-HARDWARE-BATTERY.md`, `server/hardware.py`, `server/device_policy.py`, `companion/battery.py`, `hardware/PACK-ACCEPTANCE.md`.

SEED-007 (a second discharge run at another wake interval, to separate per-wake energy from standing leakage) was deleted by the owner on 2026-11-18 because this seed covers it; the wake-energy side stays with Phase 47.1 and 47.2.
