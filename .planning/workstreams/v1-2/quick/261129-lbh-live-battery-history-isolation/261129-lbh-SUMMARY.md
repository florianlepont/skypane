---
quick_id: 261129-lbh
status: complete
date: 2026-11-29
---

# Summary 261129-lbh

Done as planned. Tailer removed (`tail_caddy_battery_log`,
`read_caddy_battery_log`, `apply_caddy_battery_log`, `META_CADDY_LOG_OFFSET`,
`--caddy-log`); no other consumer of the Caddy log existed. The Caddy access
log itself stays as an operator record. Repair tool:
`server/repair_live_battery_history.py` (dry run unless `--apply`), steps in
`deploy/README.md`. Production rows are not touched by the release.
