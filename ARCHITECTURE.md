# Architecture

This document describes the system that actually shipped: the ADS-B to frame
data flow, the firmware state machine, the server render pipeline, the fleet
platform around it (companion, fleet database, pairing, OTA), the production
deployment topology and the persistent-state map. It is grounded in the files
that implement each piece, so every claim below can be checked against real
code.

`.planning/research/ARCHITECTURE.md` is a different document: generic
domain research written 2026-08-04, before any of this existed. It is
retained as a record of the thinking that preceded the build, not as a
description of the built system — this file supersedes it for that
purpose.

## End-to-end data flow

```
 Public ADS-B aggregators                   adsbdb.com
 (adsb.fi + adsb.lol by default;            (callsign -> airline/route,
  airplanes.live only as an explicit         hit+miss cache)
  opt-in)
        │ HTTPS, one query per zone               │ HTTPS, cache-first
        ▼                                         ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  server/poll_loop.py  (systemd oneshot, every 30 s)            │
 │    -> server/polling/fleet_cycle.py run_fleet(): devices from  │
 │       fleet.db, grouped by exact polling zone; each zone is    │
 │       fetched once (polling/zone_fetch.py) under the shared    │
 │       request ledger (polling/request_budget.py)               │
 │    -> per device, server/poll_cycle.py run_once():             │
 │         detect     server/plane/detect.py, server/detection.py │
 │         direction  server/plane/runway_config.py               │
 │         enrich     server/plane/enrich.py                      │
 │         render     server/plane/render/ (classic poster,       │
 │                    giant-lettering layouts, landscape card)    │
 │         pack       server/panel_format.py                      │
 │  writes, per device directory (devices/<id>/): panel.bin       │
 │  (atomic, only when the image changed), poll_state.json,       │
 │  history.db                                                    │
 └───────────────────────────┬──────────────────────────────────┘
                              │ read on every device request
                              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  stub-server/byos_server.py  (device-facing protocol)          │
 │    POST /device/v1/setup    -> issues a bearer token           │
 │    GET  /device/v1/display  -> image_hash, sleep_s, optional   │
 │                                firmware offer                  │
 │    GET  /img/<sha>.bin      -> the panel bytes (other frames:  │
 │                                /img/<device id>/<sha>.bin)     │
 │    POST /device/v1/log      -> device telemetry/errors         │
 │  loopback only; Caddy is the only process that reaches it      │
 └───────────────────────────┬──────────────────────────────────┘
                              │ HTTPS, device-initiated only
                              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  DEVICE (ESP32-S3, battery)                                    │
 │    wake (timer) -> Wi-Fi join -> ensure bearer token           │
 │    -> GET /device/v1/display -> optional OTA offer             │
 │    -> hash matches NVS?                                        │
 │       yes: skip the download, sleep                            │
 │       no:  download + SHA-256 verify -> Wi-Fi off ->           │
 │            full-refresh blit -> persist hash                   │
 │    -> deep sleep (sleep_s from the server, or a backoff        │
 │       interval on failure)                                     │
 └──────────────────────────────────────────────────────────────┘

 Alongside the device path, on the same host:
   companion/app.py        invited users configure frames (fleet.db,
                           device_config.json, registries); it never
                           runs a poll cycle and never serves a device
   deploy/backup/skypane_backup.py   nightly snapshot of the state root
   Caddy                   TLS for both public hostnames
```

## Device firmware

The firmware is a single wake → poll → display → deep-sleep cycle,
orchestrated by `firmware/main/state_machine.c`'s `fp_poll_once()` and
driven by `firmware/main/app_main.c` (which owns the sleep-duration decision
through `fp_sleep_decide()` in `firmware/main/sleep_decision.c` and the final
`esp_deep_sleep_start()` call on every branch). It is built with ESP-IDF
5.3.1 and derives from the flightportrait frame firmware; every deviation
from upstream is listed in `firmware/VENDOR.md`. Two panel drivers exist: the
13.3" panel (`firmware/main/epd13in3e.c`, 960,000-byte image) and the 7.3"
panel (`firmware/main/epd7in3e.c`, 192,000-byte image), selected at compile
time by `firmware/main/panel_driver.h`.

**What happens on each wake, in order:**

1. `app_main.c` brings up NVS, classifies the wake reason, arms the
   whole-wake budget (`firmware/main/wake_deadline.c`) and the task watchdog,
   and reads the battery before Wi-Fi starts. A previous wake that ended in a
   panic, watchdog reset or brownout goes straight to a failure sleep without
   starting the radio (step `reset`). One call follows the battery read:
   `fp_selftest_run_if_first_start()` (`firmware/main/selftest.c`), the
   first-start self-test. Its first statement compares the boot counter with 1
   and returns, so a normal wake, including one of a frame updated over the
   air, pays one integer compare and does no flash read, ADC read, radio use or
   panel call for it (`firmware/tests/check_selftest_normal_wake.sh` fails the
   build if that ever stops being true). Only on boot 1, with the request key
   `selftest_req` present in the `secret` partition (written there by the
   frame preparation, read-only for the firmware) and the done key
   `selftest_done` absent from the default `nvs` partition, does it run: a
   series of battery readings before the radio starts, one Wi-Fi scan that
   counts networks and reads no name, and one display check. The display check
   is the same on both boards, with two outcomes (ok or failed): it makes
   contact with the panel without drawing and reads the busy line. On the 7.3"
   board the driver's init waits on the busy line itself; on the 13.3" board
   the init writes its register sequence over a write-only bus and never waits
   on the busy line, so a probe added to that driver (power on, wait, power off,
   wait; called from the self-test only) is what shows the panel answered. The
   run is recorded in `selftest_done`, then a fixed block of lines is printed
   on the USB console every two seconds for about twelve seconds, and the wake
   carries on. The frame only prints; it never listens on the port. A power
   loss during the run leaves the boot counter past 1 and no result, so the
   page offers to run it again. A frame without the request key prints nothing
   and behaves as before. The constants of each board (battery range, spread
   limit, sample count, display timeout) live in
   `firmware/main/selftest_format.c`; the 13.3" ones are unmeasured defaults,
   covered by host tests only.
2. Connect Wi-Fi (`firmware/main/wifi.c`), 15-second timeout. Failure here is
   logged as `poll fail step=wifi` and the whole cycle counts as a failure.
   The join order comes from `fp_net_plan()` (`firmware/main/creds.h`): a
   network just typed on the setup page (the candidate) is tried alone, with
   the whole budget, on the wake that tests it; otherwise the last network a
   check-in proved (known-good), then the network of the `secret` partition.
   A candidate becomes known-good only once the server answered 200 on the
   wake that joined it, and is erased after any failure on that wake, so a
   wrong password typed on a working frame never loses its working network.
3. If no bearer token is held yet (`fp_api_has_token()`), call
   `POST /device/v1/setup` with the per-device enrolment secret read from the
   dedicated `secret` NVS partition (`firmware/main/enrol_secret.c`). This
   happens once per device lifetime (or once per NVS erase), not on every
   wake. The provisioned Wi-Fi network and the server base URL come from the
   same partition; the image carries no credential.
4. `GET /device/v1/display` (`firmware/main/api_client.c`). The response
   carries the current `image_hash`, the `sleep_s` the device should sleep for
   next (the server, not the device, decides the wake cadence), the LED
   preference, an optional `firmware` offer and, once, `"wifi_setup": true`
   when someone asked the frame to open its setup page and its firmware can
   (`server/firmware/versions.py` `CAPABILITIES`), and for a firmware that
   draws them, a `panel` object with the language and visible window of the
   setup screens the frame draws by itself, and whether a refused network
   is still unacknowledged (the setup screen is then the red one) (kept in NVS by
   `firmware/main/setup_prefs.c`). The request carries the
   battery reading, the previous wake's timing record (`X-Wake-Stats`), the
   hardware type, and any pending OTA outcome (`X-Ota-Result`). A second,
   separate health header, `X-Diag`, is meant to carry counters and codes only:
   the format version, the crash step and restart reason with a restart count,
   the lowest free internal and external memory, the last Wi-Fi disconnect
   reason and channel, a ring of the last four failed wakes (step name and
   back-off count) and the panel fault counters. No network name, address,
   location, password or free text is part of the grammar. It is capped at
   256 bytes, and any rule violation drops the whole header; the drop is
   counted and the response is unchanged. It is parsed independently of
   `X-Wake-Stats`, and no firmware sends it yet.
5. **OTA branch** (`firmware/main/ota.c`, `firmware/main/ota_policy.c`),
   before the hash check so an offer lands even on a wake where the picture is
   unchanged: `fp_ota_decide()` skips a same-version offer and refuses on low
   battery or a version below the floor (neither is a failure). On a start the
   device draws the on-device UPDATING screen, downloads the signed image,
   reboots into it as a trial, and confirms it as the last step of the first
   healthy wake (`fp_ota_confirm_if_pending()`); a trial that crashes is
   rolled back by the bootloader and reported on the next poll. A failed
   attempt records its result token and the same wake carries on with the
   normal image path.
6. **Image-hash short-circuit:** if the returned `image_hash` matches the hash
   already stored in NVS, the device skips the download entirely and logs
   `poll ok sleep_s=<n> hash_skip=1`. This keeps a wake cheap on every cycle
   where nothing changed on screen.
7. On a hash mismatch, the device downloads the image, verifying its SHA-256
   and its length before the buffer is handed back. Wi-Fi is deliberately
   turned off (`fp_wifi_stop()`) before the blit starts, since the blit is the
   longest part of the wake. The body is then parsed as either a raw image or
   the framed image container (`firmware/main/image_container.c`, format in
   `server/image_container.py`, CRC-32 checked); a parse failure latches the
   `imgfmt_bad` flag so later requests ask for the raw image only, and leaves
   the last picture on the glass.
8. `fp_panel_draw()` performs the full-refresh blit. Two outcomes are
   deliberately *not* treated as failures: `ESP_ERR_INVALID_STATE` (a blit is
   already running) and `ESP_ERR_TIMEOUT` (the panel's minimum refresh spacing
   outlasts this wake's awake budget) both return `FP_POLL_OK_DEFERRED`. The
   failure counter stays untouched, and because the image hash is
   deliberately left unrecorded on a deferred draw, the next wake fetches and
   draws the same picture instead of a healthy panel being punished with
   backoff. A short spacing wait is taken inside the wake
   (`firmware/main/panel_guard.c`); the spacing itself is
   `CONFIG_FP_MIN_REFRESH_SPACING_S` (default 60 s).
9. On a genuine successful blit, the new image hash is persisted to NVS
   **only after** the blit succeeds, so a blit that never happened can never
   cause a later wake to wrongly skip.

**Backoff on failure** (`firmware/main/backoff.c`): each consecutive failure
increments `FP_NVS_BACKOFF_N`; the next sleep interval is
`min(300 * 2^n, 3600)` seconds, a 5-minute base doubling on every failure,
saturating at a 1-hour ceiling once `n >= 4` (5, 10, 20, 40, then 60 minutes). A success or a deferred draw
resets the counter to 0, so the device recovers to its normal (server-supplied)
cadence immediately once polling succeeds again. A `sleep_s` of 0 from the
server is treated as a failure, because a zero-second timer wake would
hot-loop the radio.

**What persists in NVS across a full power loss**
(`firmware/main/nvs_schema.h`, split across two partitions). On the default
`nvs` partition, in the `skypane` namespace: the bearer token
(`FP_NVS_DEVICE_TOKEN`), the last successfully blitted image hash
(`FP_NVS_IMAGE_HASH`, which can also hold a sentinel after an on-device
screen was drawn), the consecutive-failure counter (`FP_NVS_BACKOFF_N`), a boot
counter (`FP_NVS_BOOT_COUNT`), the OTA trial marker and pending OTA result
(`FP_NVS_OTA_TRY`, `FP_NVS_OTA_RESULT`), and the `imgfmt_bad` flag. On its own
dedicated `secret` partition (read-only from the application's side, written
once over USB by `firmware/provision.sh`): the per-device enrolment secret,
the Wi-Fi SSID and password, the API base URL and four optional static-IP
keys. The firmware never writes the `secret` partition; the networks typed on
the setup page live in the default `nvs` partition instead
(`firmware/main/wifi_overlay.c`, the only writer: one candidate and one
known-good network, each SSID and password in one blob so a power cut cannot
pair a new name with an old password), next to the setup gate's counters
(`FP_NVS_SETUP_AUTO`, written only when they change). Nothing about a "view"
is stored because the firmware has no view concept.

**Setup wake** (`firmware/main/wifi_setup.c`). The frame opens its own
Wi-Fi setup page in three cases: a key (A, B or C) held 5 seconds, a
`"wifi_setup": true` field in a display answer (the site's "Change Wi-Fi"
request), or the setup gate after repeated failed joins (`setup_gate.h`: a
10-minute window after 3 failed joins, at most one automatic window a day
and three in all). It draws a QR code and a per-session WPA2 passphrase with
the radio off, then runs a SoftAP `SkyPane-XXXX` with a captive page; the
phone types the network there and it is staged as the candidate. The network
and its password never reach the server, and no log line carries them. A
window that ends with nothing saved leaves the hold screen "Maintenez A, B
ou C pendant 5 secondes" instead of a stale QR code.

**The observable interface — the Log Line Contract** (`firmware/VENDOR.md`),
five fixed line shapes emitted with ESP log tag `skypane`, deliberately
frozen so hardware-verification tooling can grep a serial capture for an
exact shape:

| When | Line shape |
|---|---|
| Every wake | `wake reason=<rtc\|power-on\|button\|other> boot_count=<n>` |
| Successful poll | `poll ok sleep_s=<n> hash_skip=<0\|1>` |
| Failed poll | `poll fail step=<wifi\|http\|status\|json\|download\|verify\|blit\|auth\|enrol\|secret\|config\|reset\|deadline\|nvs\|ota> backoff_n=<n> sleep_s=<n>` |
| Successful blit | `blit ok bytes=<n> sha256_ok=1` (`960000` on the 13.3" panel) |
| Immediately before sleeping | `sleep enter sleep_s=<n>` |

No credential value — not the bearer token, not the Wi-Fi password, not
the setup secret — is ever a legal part of this contract. `firmware/VENDOR.md`
explains each `step` token, and `firmware/tests/check_log_contract.sh` proves
every token the code can produce is listed there. Further diagnostic lines
(wake timing, reset reason) sit outside the frozen five.

**Measured constraint:** a full panel refresh takes **~31.5 seconds**
(measured twice on the 13.3" panel, `hardware/BRINGUP-LOG.md`), well inside
the panel driver's 60-second busy-wait timeout but a real, visible cost —
any decision about how often it's worth refreshing has to budget for the
panel being visibly mid-redraw for roughly half a minute afterward.

## Server render pipeline

`server/poll_loop.py` is the single entrypoint, invoked as a systemd-timer
oneshot every 30 seconds (comfortably inside both aggregators' 1 req/s limit, which
`server/polling/request_budget.py` enforces). It
parses `argparse` arguments and hands the whole fleet to
`server/polling/fleet_cycle.py`'s `run_fleet()`, which lists the devices in
`fleet.db` (an empty fleet is a run with nothing to do), drops devices that
cannot be rendered here or have not checked in for seven days, and groups
the rest by exact polling zone. Held devices (battery critical, display
off, quiet hours) join no zone and cost no request, and neither does a frame
whose effective mode is photo (its `frame_profile:<mac>` is Photo, or Both with
`display_mode` set to photo in its `device_config.json`): it is held before any
other check, and its `run_once(photo=True)` writes no panel and no gallery
archive, keeps the image the frame already has, and only records the battery
latch and the pipeline heartbeat. Each zone is fetched
once through `server/polling/zone_fetch.py`: adsb.fi then adsb.lol, one after the
other, every request spending a slot from the shared
`server/polling/request_budget.py` ledger (`request_ledger.json` in the state
root: 1.1 s global spacing, a 60 s pause per failing provider, and each
zone's last-served time, all behind a `flock`). Zones are served oldest
first; no new zone or device starts
after 25 seconds, and the devices not reached keep their current image.
Each device then runs `server/poll_cycle.py`'s `run_once()` on its zone's
shared result, in its own try/except, so one failing zone or device never
stops the others. The poll process is the only consumer of the ADS-B
budget: the companion has no route that runs a cycle. Overlapping poll
processes cannot run a cycle concurrently, because `run_once()` opens
`state/poll.lock` (`poll_cycle.poll_cycle_lock()`, an `fcntl.flock`) for
the duration of the cycle and waits up to a bounded timeout for it. The
companion's calendar-connect sync takes the per-device in-process lock
(`device_scope.poll_lock_for`, a `threading.Lock`) without blocking; that
serialises it with other companion threads but not with the poll process,
which holds only `poll.lock`. The sync's rules-file steps each run under
the cross-process `calendar_rules.lock` and the feed fetch holds no lock,
so an overlap with a cycle costs at most a second fetch of the same feed.
The cycle itself has no in-process
memory of its own between
invocations — all cross-cycle state lives in `state/poll_state.json`,
owned by `server/state_store.py` (path, load, serialise, save,
persist-if-changed) and written with the same
tmp-write-then-`os.replace()` atomic pattern used throughout this
project.

**Module map.** Entry points and the cycle:

- `server/poll_loop.py`: the systemd-timer entrypoint (`argparse`/`main()`
  only).
- `server/polling/fleet_cycle.py`: `run_fleet()`, the per-zone fan-out described
  above. `server/polling/fleet_zones.py` holds the pure zone identity, capacity
  ordering and device activity rules (no I/O, no clock).
- `server/polling/zone_fetch.py` and `server/polling/http_fetch.py`: one zone's provider
  queries, and the bounded outbound HTTP they go through (total wall-clock
  deadline, byte cap, pinned public address).
- `server/polling/request_budget.py`: the shared ADS-B request ledger.
- `server/poll_cycle.py`: the cycle itself. `load_cycle_context` /
  `decide_hold` / `run_hold_cycle` or `detect_flight` / `load_display_slots` /
  `update_battery_low` / `advance_display_queue` / `render_and_publish` /
  `record` / `persist` / `log_cycle`, each a named step over one
  `CycleContext` dataclass, with one shared `publish_canvas()` for every
  render-pack-write-gallery copy.
- `server/polling/cycle_history.py`: what one cycle records into `history.db`
  and the gallery: the event-transition check, `_record_history()` (one
  transaction, accessory writes each in their own savepoint) and the PNG
  gallery (`_save_to_gallery()`, `_prune_gallery()`). `server/poll_cycle.py`
  re-exports every name, so `poll_cycle.<name>` stays the same object.
- `server/state_store.py`: `poll_state.json`'s sole owner.
  `server/atomic_io.py`: atomic writes and `fcntl.flock` locks.
- `server/device_policy.py`: stdlib-only battery hysteresis, the discharge
  curve and quiet-hours arithmetic, shared unchanged by `server/`,
  `stub-server/byos_server.py` and `companion/battery.py`/`wake.py`.
- `server/wake.py` and `server/wake_stats.py`: the effective wake interval,
  derived staleness thresholds, and the strict parser of the device's
  `X-Wake-Stats` header. `server/check_interval.py`: the opt-in
  check-interval experiment.
- `server/diag_report.py`: the `X-Diag` field table, the 256-byte cap and the
  strict parser (a closed allow-list of keys and of step and stage names; one
  violation returns nothing, and the parser never raises).
  `server/history_diag.py`: the `history.db` diagnostics schema step, the
  writers (columns on the wake's `device_health` row, `device_events` rows,
  the dropped-header counter), the readers every page uses, which take a
  horizon so nothing older than the retention shows, and the 90-day retention
  constant. `server/diag_codes.py`: the names of ESP-IDF 5.3.1 restart and
  Wi-Fi disconnect reasons and the three classes the plain-language state
  needs. `server/test_diag_firmware_agreement.py` compiles a C formatter
  and compares its cap, ring size and token vocabularies with the parser, as
  the wake-statistics pair does.

Detection and rendering:

- `server/detection.py`: turns a device's stored runway or position
  configuration into a polling zone plus a geofence document.
  `server/display_labels.py` holds the image tag and empty-screen heading
  text for a display id, so the renderers need not import the detection module.
  `server/airports.py` is the read-only France runway catalogue
  (`server/data/airports_fr.json`).
- `server/plane/detect.py`, `server/plane/runway_config.py`,
  `server/plane/enrich.py`, `server/plane/route_sanity.py`,
  `server/plane/shared_route_cache.py`: detection, direction, enrichment.
  `server/plane/airline_prefixes.py` holds the static ICAO prefix to
  airline-name tables and the callsign-to-airline lookup, and
  `server/plane/unresolved_prefixes.py` the unrecognised-prefix recorder;
  `enrich.py` re-exports both. `server/plane/runway_geometry.py` holds the
  runway geometry (runway ids and blocks, axis, corridor numbers, along- and
  cross-track position, axis deviation); `detect.py` keeps provider polling,
  candidate selection and the command line, and re-exports the geometry.
- `server/plane/render/`: the renderers. `layout.py` is the dispatcher
  (`build_canvas`), with `style`, `text`, `glyphs`, `hold_screens` and `cli`
  beside it and `canvas_helpers.py` holding the illustration and palette-guard
  helpers every renderer shares (`layout` re-exports them); `landscape.py`, `landscape_card.py`, `landscape_common.py` and
  `landscape_hold.py` for the landscape family; `giant/` for the
  giant-lettering family (`lettering`, `aircraft`, `field`, `fonts`,
  `compose`, `compose_c`, `compose_landscape`, `geometry_landscape`,
  `status`, `split`, `icons`, `palette_check`). It is still importable as
  `server.plane.render`.
- `server/screen_layouts.py` (the layout ids and the default),
  `server/pairing/pairings.py` (the field/lettering pairings and the theme mapping),
  `server/themes.py` (theme registry), `server/visible_window.py` (drawing
  inside the part of a panel a mat leaves visible), `server/panel_format.py`
  and `server/image_container.py` (wire formats), `server/plane/dither.py`,
  `server/plane/illustrations.py`.
- `server/plane/calendar_rules/`: RFC 5545 parsing, registry and
  theme matching (`ics`/`registry`/`match`), importable as
  `server.plane.calendar_rules`; `server/net/safe_fetch.py` is the one
  SSRF-safety gate its feed fetch calls.
- `server/plane/colour_rules.py`, `server/plane/manual_resolutions.py`,
  `server/plane/name_overrides.py`, `server/plane/airline_default_types.py`:
  the per-airline registries, read from the fleet root for every frame.
  `server/plane/fleet_registries.py` only lists the frame directories
  (`frame_state_dirs`); `fleet_default_types.py` and `fleet_set_defaults.py`
  are the two one-time default-type steps `server/fleet_migrate.py` runs at
  deploy time.
- `server/photo/`: the photo render, not yet wired to any frame.
  `ingest.py` turns an upload into a metadata-free JPEG at panel size
  (format allow-list, pixel cap before decode, EXIF orientation, sRGB);
  `render.py` fits, pre-processes (`tone.py`) and dithers (`palette.py`) a
  photo for one panel type and orientation, with the look approved on the
  glass per type (`tone.natural_params`, recorded in
  `hardware/PHOTO-PALETTE.md`). It shares only `panel_format`, `hardware`
  and `visible_window` with the plane path and never imports
  `server/plane/`, which `server/photo/test_isolation.py` checks; the plane
  palette is read, never changed. `trial*.py` are the owner-run tools of
  the on-glass trial (charts, ink measurement, contact sheets).

Fleet data:

- `server/fleet_db.py`: the `fleet.db` connections and data API;
  `server/fleet_db_migrations.py`: its schema steps, report details and step
  table (every name is re-exported by `server/fleet_db.py`);
  `server/fleet_migrate.py`: the deploy-time, expand-only import of the
  retired legacy identity files into `fleet.db` (kept as a tool);
  `server/retire_legacy_state.py`: the owner-run command that moves the
  retired legacy files aside; `server/fleet_ops.py`: register, claim, retire, reassign; `server/frame_options.py`: reset a frame's settings and delete its history (no archive copy);
  `server/fleet_sessions.py`: sessions and invite-only identity linking.
  The companion reaches `fleet.db` only through functions of `server/fleet_db.py`,
  `server/fleet_ops.py` and `server/fleet_sessions.py`: no companion module runs
  SQL against the `users`, `devices` or `pending_devices` tables, so a schema
  step is checked against those three modules.
- `server/device_dirs.py`: the only code that turns a stored `state_path`
  into a directory. `server/device_config.py`: per-frame configuration.
- `server/history_db.py`: `history.db`. `server/history_home_stats.py`: the
  Home page's read-only aggregates over one frame's `history.db` (today's
  timeline, the seven daily totals, the airline highlights) and the two row
  helpers they share with the store; `server/history_db.py` re-exports every
  name. `server/sqlite_migrations.py`: the
  one schema-step mechanism both databases use, and its read-only `report`
  command.
- Battery history retention: `server/history_maintenance.py` (the nightly
  job: rolls raw `device_health` rows older than 90 days into
  `device_health_hourly`, converts a file once to incremental auto-vacuum,
  returns freed pages, checkpoints the log, and clears diagnostic data older
  than 90 days; `--dry-run` reports only),
  `server/history_archive.py` (a gzip of a consistent copy of a frame's
  `history.db` under `history-archive/`, written before a frame's history is
  wiped or orphaned) and `server/history_export.py` (the administrator
  read-out, streaming hourly and raw rows as NDJSON).
- `server/hardware.py`: hardware profiles. `server/firmware/` (`registry.py`,
  `offer.py`, `offer_policy.py`, `frame_update.py`, `versions.py`, `image.py`,
  `cli.py`): OTA; `offer.py` holds the reconcile and view functions,
  `registry.py` the storage and the wrappers, `versions.py` the version and
  result-token vocabulary, `offer_policy.py` the pure offer decision (every
  gate in one ordered rule set) and `frame_update.py` one frame's update facts
  built from that same decision. `server/update_settings.py` reads a frame's
  update mode and accepted version from its `device_config.json`, fail-open.
- `server/pairing/` (`pairings.py`, `code.py`, `image.py`): the pairing flow
  and the field/lettering pairings.
- `server/polling/` (`fleet_cycle.py`, `fleet_zones.py`, `zone_fetch.py`,
  `http_fetch.py`, `request_budget.py`): the polling support described above.

**Retired flat names.** The three groups above moved out of the flat
`server/` directory, and the old flat module names are gone: the modules are
imported and run only as `server.firmware.*`, `server.polling.*` and
`server.pairing.*`.
`server/poll_loop.py`, `server/poll_cycle.py`, `server/fleet_db.py`,
`server/history_db.py` and `server/device_config.py` stay in place.

Other processes: `stub-server/byos_server.py` (device protocol; its
sleep-interval policy and device configuration readers are in
`stub-server/byos_sleep.py`, its device identity, hardware-type resolution
and token-to-device context in `stub-server/byos_identity.py`),
`stub-server/fleet_cli.py` (the operator CLI),
`companion/app.py` (configuration web app; its single route table is
`companion/routes.py`, its pages are in `companion/pages/` (the resolve
and lightbox forms that the Airlines page and the Health page's resolve
dialog share are in `companion/pages/resolve_forms.py`, and the Flights list
markup in `companion/pages/flights_list.py`) and its form
handlers in `companion/settings/`; the request handler's response
mechanics are in `companion/response_helpers.py` and its static file and
image serving in `companion/static_serving.py`, both mixins of its
`Handler`), and `deploy/backup/skypane_backup.py`.

The release policy has two companion surfaces, and neither shows a device
address. `companion/firmware_frames.py` is the one place that maps a companion
frame to its report key; it hands pages plain facts (`frame_update_for` for one
frame, `type_rows_for` for the administrator's rows of a type, and
`reset_frame_attempts`). The administrator's surface is
`companion/release_policy.py` (the fleet Versions page and its promote, cancel,
pause, resume, critical and retry actions) with
`companion/pages/release_policy_card.py` (the rollout card, the policy rows,
the paused releases and the Frames in error block). The owner's surface is the
per-frame Frame settings page, `companion/frame_settings.py` with
`companion/pages/frame_settings_page.py`, which groups the frame's name, who
can manage it, its updates, a link to the frame data page and the danger rows;
its Updates group is `companion/pages/update_settings_page.py`, and the
actions behind it (switch Install automatically, Install, cancel an accepted
update) are `companion/software_actions.py`. Home carries no update element.

The companion shows the diagnostic data three ways. The Diagnostics block, the
last section of a frame's Fleet page and visible to administrators only
(`companion/diag_view.py` reads it, `companion/pages/diag_card.py` builds the
rows): last report, last restart, lowest free memory, last Wi-Fi disconnect,
recent failed wakes and panel counters, or a sentence saying the frame has not
reported or that its headers were refused. The Home note
(`companion/diag_plain.py`, `companion/pages/home_diag_note.py`) is one calm
sentence and one tip for the household when the frame restarted unexpectedly,
lost power, had trouble joining Wi-Fi or reported a screen fault in the last
three days; it is chosen from fixed texts, so no value from the data can reach
it. The public `/frame-data` page (`companion/frame_data.py`,
`companion/pages/frame_data_page.py`) is a static page, open to anyone (signed in
with the navigation, otherwise bare), that lists what a frame reports, why, how long it is kept, who sees it
and which copies and logs also hold it; `COMPLIANCE.md` is its written record.

**Detection.** `server/plane/detect.py` queries a geofenced bounding box
around the watched runway (runway 3 at Orly for the original frame; see
"Fleet platform" for the other detection modes) against both default
sources, `adsb.fi` then `adsb.lol` (the second added 2026-08-27), and
cross-validates them rather than
returning on the first hit. **Corroboration is on each source's whole
candidate set, not on its final pick** (2026-08-28): the poll intersects
the sets of aircraft each source independently judged to be on the runway,
and selects one from that common set. A source that answered but saw nothing
on the runway is not a dissenting vote; only sources that saw traffic are
intersected. When at least one aircraft is common,
the returned selection is corroborated and carries `adsb.fi`'s own record —
ordering decides which source's record survives, since the first-queried
provider is the one selected from. When only one source answers (the other
unreachable, blocked, or gated behind a future feeder-contributed API key),
that source's selection is still returned, flagged uncorroborated rather
than suppressed — this is why an outage at either default source does not
blank the display. Only when **no aircraft at all is common to every
source that saw traffic** does the poll return nothing for that cycle, which the
pipeline already treats as the between-flights hold rather than an error.

Comparing sets rather than picks matters because the two feeds are
independent feeder networks that routinely hold overlapping-but-unequal
views: one has received an aircraft the other has not yet. Comparing only
the winners turned that into a fabricated disagreement and discarded the
cycle, freezing the panel while real traffic passed — and it did so all the
more often because the selection's tie-break used to be `seen_pos`, a
per-provider staleness value, which let two sources rank one identical
reality differently. The safety property is unchanged in both directions:
the displayed aircraft was always, and is still, one that every answering
source independently saw on runway 3. What narrowed is only the
suppression trigger. A source carrying a phantom the other lacks now yields
the corroborated real aircraft instead of a blank panel, because the
uncorroborated record is excluded from selection rather than merely losing
a comparison. What this still cannot detect is both sources being wrong the
same way — a shared phantom is in the intersection and is displayed as
corroborated.
`airplaneslive` remains in the code only as an explicit `--provider`
opt-in for a feeder operator, sponsor, or licensee, never queried
automatically. The bounding box is only a coarse pre-filter — it contains
most of Orly's two *other* runways — so a record becomes a candidate only
once it also passes a geometric gate derived from runway 3's own published
threshold coordinates: laterally inside a runway-aligned corridor, and
pointing along the runway's axis. An aircraft reporting itself **on the
ground** is held to a tighter version of that corridor, runway 3's actual
pavement, because every on-ground record scores effective altitude 0 below
and would otherwise let a taxiing aircraft outrank real runway-3 traffic
indefinitely. Among whatever survives that gate in the same poll,
`select_aircraft_for_runway()` picks exactly one by a deterministic total
order: lowest effective altitude first (an on-ground aircraft has
effective altitude 0), then lexicographically smallest ICAO hex as the
tie-break. Both terms are properties of the *aircraft*, which is what keeps
the display from flickering between two simultaneous aircraft and makes the
pick identical no matter which source answered. The rule used to tie-break
on the freshest position report first; that field (`seen_pos`) is a
property of the *feeder network* rather than of the aircraft, so it changed
the answer depending on who was asked and when — see the detection
paragraph above. It is still carried on the selection for diagnostics, just
no longer used to order anything.

**Departing vs. arriving.** `server/plane/runway_config.py` infers the
runway's current configuration directly from the selected aircraft's
vertical rate, not from an external schedule or NOTAM feed:
`>= +200 ft/min` is climbing (departing), `<= -200 ft/min` is descending
(arriving), and anything strictly between those thresholds — or a
missing/non-numeric reading — **holds the last confirmed state** rather
than re-inferring from one ambiguous sample. A first-ever detection whose
reading falls inside that deadband renders the Empty state rather than
guessing a colour.

**Enrichment.** `server/plane/enrich.py` resolves the selected aircraft's
callsign to an airline and route via `adsbdb.com`, through a persistent,
callsign-keyed cache stored in `poll_state.json` that records **both hits
and misses** — a callsign already seen, resolved or not, is never
re-queried. The fallback is not a rare edge case: `adsbdb` resolves only
about 52.6% of this airport's real traffic mix (strong on legacy/full-
service carriers, weak on low-cost carriers that rotate callsigns per
tail) — this measurement stands unchanged and the miss path remains a
first-class, designed render state, not an error path bolted on
afterward.

What an adsbdb miss now means changed, however: a miss no longer implies
the panel has to give up on the airline's identity. `enrich.resolve_route()`
layers a second, independent source above the miss — the callsign's ICAO
3-letter prefix (e.g. `TVF` = Transavia France) resolved against a static,
in-repo table, with no additional network call and no additional cache
entry. The result is a three-outcome table: a full adsbdb hit renders the
route as before; an adsbdb miss whose prefix resolves renders the airline
name (and the airline's own illustration) with the destination honestly
left unknown (the bare callsign, no `to`/`from` clause); only when
*neither* source resolves anything does the panel fall all the way to the
**"Route unavailable" caption**, which is correspondingly rarer than the
52.6% figure alone would suggest, though still a first-class, designed
state rather than an error path.

That third outcome — neither adsbdb nor the prefix table resolving
anything — now leaves a durable trace: the
callsign's 3-letter ICAO prefix is accumulated into `poll_state.json`
alongside the enrichment cache, under an `unresolved_prefixes` key carrying
an occurrence count, a first-seen and last-seen timestamp, and a recent
example callsign, with the same-cycle `unknown_prefix` log field acting as
the immediate, per-cycle view of the same fact. A persisted record exists
because journald's retention is time-bounded and rotates while the
question it answers — which carriers serving this airport this project
still cannot name — is a slow one, measured in weeks; the concrete
motivation is that the alternative is the manual cross-reference against
the official Paris Aéroport airline list that produced this session's five
prior additions. Three honest caveats apply: the count is poll cycles
rather than distinct flights, so one aircraft held on the runway inflates
it; the record is bounded in entry count and evicts the least-recurring
entry first, precisely so a spoofed or malformed callsign field cannot
displace a genuine finding; and only shape-valid callsigns whose prefix is
absent from the static table are ever recorded, so a covered airline can
never appear there. The remediation for a recorded prefix is to
live-verify it against adsbdb and add a row to the static table under that
table's own sourcing discipline — never to infer an airline name from the
three letters.

**Display pacing.** Detecting an aircraft and *showing* it are no longer the
same event (2026-08-28). The server re-renders every 30 seconds, but the
frame's own floor between two drawn images is roughly **90 seconds** — the
firmware's 60-second inter-refresh guard, re-armed after every blit, plus the
measured ~31.5s full refresh above. Advancing the "current" slot on every
distinct detection therefore overwrote `panel.bin` two or three times per
device redraw, and any aircraft whose turn fell entirely between two redraws
was never fetched, never drawn, and left no trace anywhere — the server's own
logs looked perfectly healthy throughout.

So `poll_cycle.py`'s `advance_display_queue` step keeps a small
**bounded-age FIFO queue** of distinct
selections in `poll_state.json` (`pending_flights`, each entry stamped with
the time it was *first* detected, plus a `last_advance_at` timestamp). The
"current" slot advances no more often than `MIN_ADVANCE_INTERVAL_S` (90s,
derived from the two firmware numbers above), and when it does it promotes
the **oldest still-fresh** entry rather than whatever was detected most
recently — so aircraft reach the glass in the order they actually flew.
Draining runs on every cycle including empty ones, since a burst followed by
a quiet sky is the common shape.

Two bounds keep this from becoming a backlog, which is the failure mode an
unbounded "never drop a flight" queue would have had: an entry more than
`MAX_STALENESS_S` (**150s**) old when its turn arrives is **discarded rather
than displayed**, and the queue is capped at `MAX_PENDING_FLIGHTS` (5 — the
most distinct aircraft that can legitimately be enqueued inside one 150s
window at a 30s poll cadence), evicting oldest-first. This is a **mitigation,
not a cure**: a burst severe enough to overflow both bounds still loses
flights, deliberately, because showing a two-minute-old departure as if it
were current would defeat the point of a real-time board. Those losses are at
least no longer silent — the poll line's `dropped=` field names every hex the
queue discarded, alongside `shown=` (what is actually on the panel, which on
a paced cycle differs from `hex=`, this cycle's detection) and `pending=`.

Because the pipeline is a systemd oneshot with no in-process memory, every
pacing and staleness decision is arithmetic over timestamps persisted in
`poll_state.json`; the clock itself is a module-level seam (`now_s()`) so the
harness can drive cadence deterministically instead of sleeping.

**Composition.** `server/plane/render/layout.py`'s `build_canvas()` is the
dispatcher. Each device carries a hardware profile (`server/hardware.py`) and
a stored screen layout id (`server/screen_layouts.py`); an unknown id
normalises to `DEFAULT_LAYOUT_ID`, currently the centred giant-lettering
layout `b`. Three renderer families sit behind the dispatcher:

- **Giant lettering** (`server/plane/render/giant/`): the layout ids `a`,
  `b`, `c` and `a_diagonal`. Oversized destination lettering set in Anton,
  with the aircraft placed over it, drawn in one of five colour pairings
  (`server/pairing/pairings.py`, mapped from the stored theme id at read time so no
  stored configuration is rewritten). Portrait and landscape canvases have
  their own compositors; a canvas size with none draws the classic picture.
  The hold states under a giant layout draw the calm status screens of
  `server/plane/render/giant/status.py`, which ignore the theme.
- **Landscape card** (`server/plane/render/landscape.py`): the native
  landscape family for a landscape hardware profile when the layout is not a
  giant one (including `classic`); a flight card at the profile's own size.
- **Classic poster** (layout id `classic` on a portrait profile, and the
  unchanged legacy path for a frame with no profile): the original
  two-flight poster. The current
  detection (large, upper-center) and the immediately-preceding one from
  `poll_state.json`'s two-deep history (smaller, lower-right) share one
  canvas. Since the pacing change above, "preceding" means the aircraft that
  previously occupied the current slot, which is not always the previous
  *detection*. Each card uses its own per-airline illustration
  (`server/plane/illustrations.py`, keyed off the resolved airline name,
  falling back to a generic silhouette), rendered full-color and
  Floyd-Steinberg-dithered to the panel's exact 6-color palette
  (`server/plane/dither.py`). The background is a flat single-color fill per
  state (blue for departing, green for arriving). Every text role uses PT
  Serif Regular.

A profile with a `visible_window` (the 7.3" frame behind a mat) draws the
whole screen at the window's size and pastes it into the panel-sized canvas,
so nothing is drawn behind the mat.

What a frame shows is an administrator's choice, stored in `fleet.db`'s
`meta` table under `frame_profile:<mac>` as the plain word `photo`, `plane` or
`both` (`server/frame_profile.py`). The Console's Prepare commit writes it in
the commit transaction, named in the `frame.prepare` audit row's detail; the
Profile row of a frame's Console page changes it with one `frame.profile` audit
row (old and new value). Absent, or any other value, reads as plane in every
reader. It is named by the MAC, so claim, Reset and retirement keep it, and a
change of profile keeps the frame's configuration and history as they are.
A Both frame's `display_mode` key in `device_config.json` says which of the two
it draws; nothing writes that key yet.

A frame can carry its own window: four margins (the pixels its own mat hides
at the left, top, right and bottom), stored in `fleet.db`'s `meta` table under
`frame_window:<mac>` and so kept across claim, Reset and retirement.
`server/frame_window.py` resolves them over the type's profile; the poll reads
every frame's margins with one query per cycle and draws each frame with the
resolved profile, so the active screen and the four hold screens follow the
window with no code of their own. A frame without margins keeps the type's
window, and the portrait type never takes one.

The calibration screen (`server/calibration_screen.py`) is how the margins are
read: rulers with a tick every 5 pixels on the four edges and four checker
marks, drawn over the whole panel and never through a window. Asking for it is
a temporary state of a frame, stored in `fleet.db`'s `meta` table under
`frame_calibration_until:<mac>`, never a change of its configuration. While
the record is active the poll writes the screen to a registered frame's
`panel.bin` with no gallery archive, no runway event and no flight data, and a
repeated cycle writes nothing; a hold (display off, quiet hours, empty
battery) keeps priority over it, and a frame of a type that takes no window
never gets it. When the record ends, the next cycle repaints the frame's
normal screen once.

The device server (`stub-server/byos_calibration.py`) plays its part on both
paths. While a frame's record is
active it caps the frame's sleep at 60 seconds on the base interval only, so
the frame comes back within a minute both to show the screen and to leave it,
and display off, battery empty and quiet hours keep their own sleep. A pending
frame (just prepared or reset, not yet claimed) has no poll, so the device
server serves it the calibration screen itself; a retired frame and a type
that takes no window never get it. The 30 minutes start at the frame's
first fetch of the screen: for a pending frame when the device server serves
it, for a registered frame when the panel it serves is the calibration screen,
so a display call made before the poll drew it does not start them. The pairing and
retired screens follow the frame's window and are cached under a name that
carries it; a pending frame whose margins change while its pairing code is
live is issued a new code drawn in the new window (the code itself is never
kept, so the old picture cannot be redrawn), and a frame without margins is
served the same cached file as before.

**Encoding.** `server/panel_format.py` is the single source of truth for
the wire format both `server/plane/render/` and the device agree on: a
1200×1600 canvas packed to exactly 960,000 bytes, two 4-bit pixels per
byte, six legal palette codes. `poll_cycle.py`'s `publish_canvas()`
writes the packed result to `state/panel.bin` only if its SHA-256 differs
from what's already being served, so `byos_server.py` never serves a
half-written file and the device's own image-hash short-circuit (above)
actually has something stable to compare against.

**Serving.** `stub-server/byos_server.py` derives from
`flightportrait/frame`'s protocol server and implements the device-facing
protocol in production, not just for local dev bring-up: `POST
/device/v1/setup` (issues a bearer token), `GET /device/v1/display`
(returns the current `image_hash`/`sleep_s`, computed by re-hashing the
device's `panel.bin` on every request, plus the optional firmware offer and
the LED preference), `GET /img/<sha>.bin` (`/img/<device id>/<sha>.bin`, the frame's
panel bytes), and `POST /device/v1/log`
(device telemetry/error reports). Each request is resolved to a device
through its MAC and bearer token against `fleet.db` (see "Device
authentication" below); a registered but unclaimed (pending) or retired frame
is served its pairing or retired screen from `<state>/pairing/<pending id>/`.
The server reads the panel files the poll process writes and never calls an
upstream API itself, so a device poll's response time is decoupled from
aggregator or `adsbdb` latency entirely. What it writes is listed under "Who
writes what" below: the published copies in `img/`, `battery_state.json`, the
pairing panels, `firmware/device_report.json`, one `device_health` row per
display request and a few `fleet.db` columns. It shares device
policy with the poll cycle through `server/device_policy.py` (quiet hours,
the battery-critical rule, the sleep/wake constants) and
`server/state_store.py` (the `poll_state.json` latch reader), both
stdlib-only; it reaches them through
the release's repo root on `sys.path` (`/opt/skypane/current`, root-owned,
read-only under `ProtectSystem=strict`). An invalid stored quiet-hours time
falls back to the same default 23:00-07:00 window on both sides.

What the device server loads is wider than those two modules. The pairing
screens are drawn with `server/plane/render/`, so Pillow is a real dependency
of the device server, and the render package imports enrichment, which loads
`requests` through the bounded HTTP fetch module (loaded, never called: the
device server makes no upstream request). The detection module and the
ADS-B provider code (`server/detection.py`, `server/plane/detect.py`) are not
loaded: the image tag and empty-screen heading text come from
`server/display_labels.py`, which `server/detection.py` re-exports, and
`server/test_import_boundaries.py` loads the device server in a fresh
interpreter and checks that neither module is in `sys.modules`.

**Hold screens and the `sleep_s` composition.** Three deliberate "resting
on purpose" screens can each replace the live board, in priority order:
BATTERY EMPTY, then DISPLAY OFF (the companion's manual toggle), then
QUIET HOURS (the companion's scheduled window). All three are drawn by
`server/plane/render/hold_screens.py`'s shared dimmed composition (a
dithered dark field, one glyph, a tracked label, a short rule, two body
sentences) so they read as one family; `poll_cycle.py`'s `run_hold_cycle()`
renders each once on entry (and, uniquely for BATTERY EMPTY, again on the
boundary crossing into or out of it from another hold) and is otherwise a
no-op — an e-ink refresh costs energy and time the device is asleep for
regardless.

BATTERY EMPTY is latched from the device's own `X-Battery-Mv` header:
`server/device_policy.py`'s `apply_battery_critical_hysteresis()` (called
from `poll_cycle.py`'s `load_cycle_context()`) enters the hold at 3300 mV
and clears it only at 3700 mV or above (a 400 mV re-arm buffer, wider
than the separate 3500/3600 mV low-battery *badge* hysteresis, which is
unaffected), persisting the decision as `poll_state.json`'s
`battery_critical_active` key — `server/state_store.py` is that file's
single writer. While parked, detection is skipped entirely (there is
nothing new to check for until the pack is recharged), and
`stub-server/byos_server.py` (through `stub-server/byos_sleep.py`) reads the
same latch through
`server/state_store.py`'s `read_battery_critical()` — the one shared,
fail-open reader both processes now call — to pin `sleep_s` to a fixed
3600 seconds — composed as
`quiet_hours_sleep_s(battery_critical_sleep_s(display_off_sleep_s(base,
...), ..., fresh_battery_mv), ...)`, so a longer active quiet-hours
window can still extend the sleep beyond an hour, and a display-off pin
never outlasts the flatter-pack pin. `battery_critical_sleep_s()`
additionally anticipates recovery *within the same request that reports
it*: if that request's own `X-Battery-Mv` is already at or above 3700 mV,
it hands back the normal base value immediately rather than the stale
3600 seconds `poll_cycle.py`'s own latch clear (up to 30 seconds later)
would otherwise still imply.

The same latch feeds a monitoring mirror so a parked frame's slower
check-ins are never mistaken for silence: `server/wake.py`'s
`effective_wake_interval_s()`/`next_wake_status()` accept a
`battery_critical` flag that pins their own answer to the 3600-second
cadence ahead of every other consideration, and every caller that decides
whether the frame has "gone quiet" — the companion's Frame
strip/flash text (`companion/layout.py`, `companion/app.py`) — reads it
from the same persisted latch before computing its own staleness
threshold.

**NO CONNECTION — the fourth hold screen, drawn by the device, not the
server.** The three hold screens
above share one property that breaks down exactly when it matters most:
they are all server-rendered, so they need a successful poll to ever
reach the panel. If the device cannot reach the server at all, the
server can never bake an alert into anything. NO CONNECTION is the one
hold screen the firmware draws entirely on its own, with zero server
round-trip: `firmware/main/app_main.c`'s `fail_and_sleep()` calls
`fp_fault_screen_should_draw()` (`firmware/main/fault_screen.h`) after
its 2nd consecutive failure of an allow-listed comm/data step (`wifi`,
`http`, `status`, `json`, `secret`, `config`, `download`, `verify` — never
`blit`/`reset`/`deadline`, which would risk looping or overrunning the wake
budget, nor `auth`/`enrol`, which a server answer rather than a lost
connection causes), and, if it returns true, renders and blits the screen:
white ink from a pre-baked mask (`firmware/main/fault_screen_mask.h`) on a
solid red field, the colour of every screen that asks the owner to act
(`fp_hold_screen_render_solid`, `firmware/main/hold_screen.c`; the UPDATING
screen keeps the on-device integer Floyd-Steinberg dither of the dark field). It is drawn once per outage — a
sentinel reusing `FP_NVS_IMAGE_HASH` (deliberately never shaped like a
real `sha256:<hex>` server hash) suppresses every subsequent failing
wake's redraw and guarantees the first healthy poll after recovery
always re-downloads and blits the real server picture, since its hash
can never match the sentinel. The artwork the mask is cut from is the
`no_connection` status screen of `build_status()` in
`server/plane/render/giant/status.py`: `firmware/tools/gen_fault_screen.py`
renders it flat (no dither), extracts its ink mask, and generates the
committed header. The same generator cuts the UPDATING screen's mask
(`firmware/main/updating_screen_mask.h`, `--screen updating`) from the
`updating` status screen, and both screens can be cut at the second
panel's size. A pytest drift test per screen
(`server/test_fault_screen_mask.py`, `server/test_updating_screen_mask.py`)
proves each committed header matches the generator's output.

## Fleet platform

The project grew from one frame at one runway into a small invited fleet.
This section names the pieces that make that work and the module that owns
each. The access and at-rest review of these pieces is the security audit
(`66-AUDIT.md`); nothing here restates or extends its security conclusions.

**Frames, locations and detection modes.** Every frame is a row in
`fleet.db` (`server/fleet_db.py`) with an owner, a hardware type and a
`state_path` (`devices/<id>`).
A frame detects in one of two modes (`server/detection.py`): runway mode,
for any runway in the France catalogue (`server/airports.py`), or position
mode, which polls the area around a rounded location (about 1 km). The three
legacy Orly runway ids keep a frozen bounding box taken from
`server/data/runway3.json`, so their decisions never change.

**Sign-in, roles and access.** The companion signs people in with Auth0
(`companion/oidc.py`: PKCE, the authorize and logout URLs, ID-token claim
validation; the flow itself is `companion/sign_in.py`). Sign-in is
invite-only: `server/fleet_sessions.py` never creates a user, it links a
login to a `users` row an administrator already created. A session cookie
carries an opaque token whose SHA-256 alone is stored in `fleet.db`; a session
is absolute for 30 days and idle for 7, and its role is read fresh from
`users` on every request. Roles are `admin` and `user`
(`server/fleet_db.py`). Access is default-deny and decided by pure functions
in `companion/access.py`: an administrator reaches any frame, a user the
frames they own or co-manage (`companion/co_managers.py`), and owner-only
actions exclude co-managers. Every route is declared once, with its access
class, in `companion/routes.py`. Invitations create the Auth0 database user
through the Management API client in `companion/auth0_management.py`. The
console writes an audit row for administrative actions
(`companion/audit.py`, table `audit_log`). The log is append-only (schema triggers), with one exception since schema 7: when an account is deleted, `fleet_db.redact_user_in_audit()` replaces the person's address with `deleted user #<id>` wherever a row carries it (actor label, target id, detail) and clears the source IP of the rows they acted on; the trigger refuses any other update. The administrator read-out of
battery history, `GET /fleet/export/battery-history` (`companion/console/export.py`),
streams every frame's hourly and raw rows as NDJSON, filtered by frame,
hardware type and UTC range, and audits each accepted read. A frame's Battery
page links to its own download; a fleet-wide or per-type read is made by URL.

**Account changes and deletion.** A person changes their password or e-mail
address from Account after a step-up sign-in (`companion/step_up.py`: a forced
Auth0 sign-in bound to the same user, checked by `auth_time`, carrying the
action's payload in the server-side attempt). The password goes through an
Auth0 password-change ticket (`companion/account_password.py`); the address
is changed at Auth0 (`PATCH /api/v2/users`, Auth0 mails a confirmation link)
and then in `users.email` (`companion/account_address.py`). Sign-in matches
the stored (issuer, subject), so neither change breaks it. Deleting an
account, from Account (`companion/account_delete.py`) or the Console Users
page (`companion/console/users.py`), runs `server/account_deletion.py` in one
fleet transaction: owned frames are retired with their directory and history
archives wiped, the person's places, sessions, co-manager rows, feedback messages,
invitation dismissals and user row go, and the audit log is redacted; then `companion/identity_delete.py` deletes
the Auth0 user (`delete:users`), found by address on the SkyPane database
connection (`read:users`) when the account never signed in. From Account the
deletion runs at once only when the session's sign-in is under ten minutes
old; otherwise it goes through the same step-up sign-in first and runs once
the same person has typed their password again. A saved first and
last name is copied onto the Auth0 profile (`companion/account_name.py`,
`update:users`). The Management scopes the companion needs are
`create:users`, `create:user_tickets`, `delete:users`, `update:users` and
`read:users`.

**Tester feedback and health views.** An owner or co-manager sends a free-text
message from Home through two device-scoped POSTs with the anti-forgery token,
`/devices/<id>/feedback` and `/devices/<id>/feedback/dismiss`
(`companion/tester_feedback.py`, Home markup in `companion/pages/home_feedback.py`).
The server attaches a snapshot built from a fixed key list
(`companion/feedback_snapshot.py`: `battery_percent`, `last_checkin_at`,
`firmware_version`, `crashes_24h`, `failed_wakes_24h`, `update_failed`) and
stores it with the message in `fleet.db` (`server/feedback.py`). Administrators
read the messages in the Console at `/console/feedback` and
`/console/feedback/<id>` (`companion/console/retours.py`,
`companion/pages/retours_page.py`), with Done, Unread and Reopen POSTs. One read
model, `companion/frame_health.py` (`summarize`), counts check-ins, crashes,
failed wakes, Wi-Fi failures, update results and redraws over a period; it feeds
the Diagnostic section's period counts, the feedback snapshot and the health
CSV, and its `FIELD_USE` table records for every stored telemetry column the
view or export that reads it, or why it is left out.
`companion/frame_attention.py` ranks the reasons that put a live frame in the
Fleet list's "Needs attention" group. Two audited CSV downloads,
`GET /fleet/export/health.csv` (one row per frame per Paris day,
`companion/health_csv.py`) and `GET /console/export/feedback.csv` (every kept
message with the sender's name and e-mail), live in
`companion/console/csv_export.py`.

**Hardware profiles.** `server/hardware.py` is a committed registry of
hardware types: resolution, palette, layout family (portrait or landscape),
battery profile with recorded provenance, firmware target and, for a framed
panel, the visible window. The shipped real types are the 13.3" EE02 and the
7.3" EE04 (800x480, landscape); simulated types exist for development, and a
real type can stay gated behind `SKYPANE_ENABLE_SECOND_HARDWARE`. The server
assigns a frame its type; the `X-Hw-Type` a device sends is only a claim that
can withdraw an OTA offer, never select a type (`claim_contradicts()` in
`stub-server/byos_identity.py`).

**Pairing.** A registered frame nobody has claimed shows a pairing code on its
panel (`server/pairing/image.py`). A signed-in person types the code on the
Add a frame page (`companion/user_pairing.py`); the claim is one
`BEGIN IMMEDIATE` transaction in `server/fleet_ops.py` that deletes the
pending row, creates the device, provisions its directory and writes the
audit row. Codes are stored only as salted hashes (`server/pairing/code.py`),
and wrong, expired and used codes give the same refusal. In-memory
failure-count lockouts bound guessing (`companion/throttle.py`). A
retired frame shows a CADRE RETIRÉ screen. Registration by MAC or enrolment
secret stays under the administrator-only Fleet routes
(`companion/console/pairing.py`), and the browser-driven Prepare a frame flow
below registers a new pending frame the same way.

**Getting-started wizard and gift frames.** A frame prepared from the
console (below) can be handed to a tester who has never used SkyPane: the
frame and its first sign-in bring them from the box to their own picture.
- *Claim token.* The Prepare a frame page makes a single-use claim token in
  the browser and writes it into the frame's `secret` partition with the
  enrolment secret; the server keeps only its SHA-256, in
  `pending_devices.claim_sha256` (`fleet.db` step 6). The token is never
  stored, logged or shown by the server.
- *On the frame.* Until it has a network, the frame serves its own setup
  pages on its access point (`firmware/main/wifi_setup.c`,
  `firmware/main/wizard_portal.c`): a welcome page, the Wi-Fi choice and its
  password, then a trial join. Once joined, the Continue link opens
  `/welcome?t=<token>` on the companion; that link is the only place the
  token appears. A pending frame prepared this way that reaches the device
  server shows "scan this new code" instead of the pairing screen: a QR code
  to `/c/<code>`, where the code is its ordinary pairing code
  (`stub-server/byos_wizard.py`).
- *Claim.* `companion/welcome.py` checks the token (or the code) against
  pending frames only, with the same refusal for every failure and the same
  throttling as pairing codes, and keeps a valid token in a short-lived
  cookie. The person types their e-mail address (`companion/welcome_email.py`):
  an invited account that has never signed in gets a one-time code by
  e-mail and then chooses its password (see `deploy/README.md`, "E-mail
  codes on the getting-started pages"); an account that has signed in
  before goes to the normal sign-in. The first invited account that signs
  in this way becomes the owner (`claim_by_token` and `claim_resume_code` in
  `server/fleet_ops.py`, the same transaction as a pairing claim), and the
  hash is cleared with the pending row.
- *Wizard.* The claim opens the wizard (`wizard.json` in the frame's
  directory, `server/wizard_state.py`). Its signed-in pages under `/start`
  (`companion/wizard/`) ask for the person's name, the frame's name, its
  place, its style and its colour; only the owner sees them, and only until
  the wizard ends. Meanwhile the frame shows "continue on your phone" with the step it
  is at, then its own picture once the choices are done, and it checks in
  every 15 s (see "Fast check-ins" below).

**OTA.** `server/firmware/registry.py` is the one definition of what has
been published, what is scheduled for each hardware type, which release the
administrator recommends and what the last attempts reported (`registry.json`
in the state root's `firmware/` directory, one document per type, images
content-addressed as `<sha256>.bin`). The device server decides each offer
with `decide_offer()` in `server/firmware/offer_policy.py`, a pure function
over the type document, the frame's report entry and its update settings;
`compute_offer()` (in `server/firmware/offer.py`, with `reconcile()` and
`update_view()`, and re-exported by the registry module) stays the rule set of
the administrator's schedule. The poll process reconciles device reports, the
companion's Update page schedules and cancels, the Versions page promotes and
brakes, and the deploy step imports published releases
(`server/firmware/cli.py`). `server/firmware/image.py` parses and validates ESP
application images; the RSA signature is checked by the device at boot, and
the committed public key is `firmware/signing/skypane-signing-pubkey.pem` (key
handling in `firmware/SIGNING.md`).

An offer has one of two sources. The administrator's schedule is an explicit
install, may downgrade (a revert), and is not subject to quiet hours or
display-off, but it is held by the server's battery gate: a frame whose own
request reports a known reading below 3700 mV is not offered it until a later
poll reads at least 3700 mV (an unknown reading, absent or zero, does not hold
it, so a frame that cannot read its battery is not stranded). The recommended release of a hardware
type is the automatic source: it is offered only to a frame running an older
build, and only while the frame is awake outside its quiet hours with a battery reading of
at least 3700 mV on that very request (an unknown reading is refused). No type
has a recommended release until an administrator promotes one, so a fresh
deploy offers no frame anything automatic. A frame set to Install
automatically follows the recommended release; a frame set to ask first
(its owner's choice, and the reading of any unrecognised stored value) is
offered it only after its owner pressed Install for exactly that version, which
the owner can cancel before the frame installs. There is no postponement: with
automatic installs off, the release simply stays offered on Frame settings. A
critical release lifts only the ask-first wait; it never overrides quiet hours,
the battery gate, a pause, the attempt limit or the upgrade-only rule.

A release can be paused for its type, even after frames received it; a paused
release is offered to nobody through either source. Failures are accounted per
frame and release: a frame stops after three counted failures on one release,
and one frame's failures never stop another frame or fail the type. When
frames of two different owners of one type report an early failure or a
rollback on the same release within 72 hours of its promotion or schedule, the
release pauses itself (the breaker); an administrator resumes it, which clears
that evidence. The owner is the one `fleet.db` holds for the frame (read by the
poll process, never taken from the device report; co-managers are not owners),
and a frame `fleet.db` does not know counts as an owner of its own. With a
single owner the breaker cannot trip; each of that owner's frames still stops
after its own three attempts. The evidence rows of the `policy` object gain an
optional `owner` user id (expand-only: rows without one still load and count
per frame until `fleet.db` names their owner). The first frame to install a
release does not withdraw the offer for
the other frames of the type.

**Frame preparation from the console.** An administrator turns a blank board
into a pending frame from the browser, with no command line, on the Prepare a
frame page (`/fleet/prepare`, owned by `companion/console/prepare.py`; the
primary button of Fleet's header). The page shows one numbered step at a time
and drives the whole flow from `companion/static/frame-prep/` (`app.js` is
the state machine; `plan.js`, `flasher.js`, `nvs-image.js`, `api-base.js`,
`progress.js` and `signing-key.js` hold the pure parts and the flasher
wrapper):

1. Choose a hardware type and a release. Only a real (not simulated) type that
   is available here, and a published release that has both its app image and
   its frame set (below), is offered; the recommended release is marked.
2. Plug the board in, press its Reset button and choose its USB port. The page
   connects over Web Serial through the vendored esptool-js
   (`companion/static/vendor/esptool-js/`, with its provenance in `VENDOR.md`),
   having fetched the manifest and the four files of the release and checked
   each size and SHA-256, and the signature block of the app image against the
   committed release key. It reads the chip family, the flash size and the
   chip's hardware address. Nothing is written in this step, and a board that
   is not an ESP32-S3 or has another flash size than the type's is refused
   before the server is asked.
3. The server's verdict on that address is shown and "Prepare this frame"
   writes the board: the three boot files, the app image, an erase of the main
   `nvs` region and the `secret` partition image. The page checks each region
   with the chip's own MD5 over the written range (`md5.js` computes the same
   digest over the bytes it sent; no flash byte is read back over the link),
   a region that differs is written again at most twice, and only then is the
   frame committed. While it writes, the page shows one bar over the bytes
   written (`progress.js` weighs each region by its raw length and never moves
   back) and names the stage in progress, from the events `flasher.js` emits
   (counts and a region name, never a written byte). Every way out, success or
   failure, resets the chip, closes the port and drops the secret.

No address is typed back for a new frame, and no network is written: the
image holds the enrolment secret, the device address (`api_base`) and, for a
frame prepared or reset by the flow, the self-test request (`selftest_req`,
the constant `1`), in this order, in the `skypane` namespace the firmware reads
at boot (`nvs-image.js` takes no other input beyond the request flag). A
release that does not know the last key ignores it, and
`firmware/tests/check_selftest_key.sh` keeps the page and the firmware on the
same key name and value. The enrolment secret, 32 random bytes shown as 64 hex
characters, is made in the page and exists only there and on the chip: it is
in function scope, never in the DOM, storage, an address or a log line. The
server receives the SHA-256 of its hex text (`secret_sha256`) and stores that,
exactly as for a frame registered by `firmware/provision.sh`. The device
address is `SKYPANE_DEVICE_BASE_URL`, read by the companion when the page is
served and released only in the verdict answer; it is never rendered in
markup, and an unset or invalid value shows an error and keeps the flow off.

The routes, all administrator-only in the default-deny table
(`companion/routes.py` collects `ROUTES` of each module through
`companion/console/routes.py`), with CSRF on the POSTs:

| Route | Module | What it does |
|-------|--------|--------------|
| `GET /fleet/prepare` | `prepare.py` | The page, and the newest prepared frames below it, each with a link to its label. |
| `GET /fleet/prepare/manifest?type=&release=` | `prepare.py` | The release's four files (offset, size, SHA-256), the `nvs` and `secret` regions, the chip family and flash size; 404 for anything that cannot be flashed. |
| `GET /fleet/prepare/files/<sha256>.bin` | `prepare.py` | The bytes of one registered frame-set file or release image, looked up by its bare hash (`frame_set.file_path`); no path is built from request text. |
| `POST /fleet/prepare/check` | `prepare.py` | The verdict on the chip's address, whether a reset applies, and the device address. Writes nothing. |
| `POST /fleet/prepare/commit` | `prepare.py` | Registers the frame as pending from the chip's address, the type, the release and `secret_sha256`; answers the label id and the type's standard battery capacity. |
| `GET /fleet/prepare/status/<label-id>` | `prepare.py` | A prepared frame's first-contact state. |
| `POST /fleet/prepare/selftest` | `prepare.py` | Records one `frame.selftest` audit line when the administrator leaves the self-test step after a result: the label id and one word per check (`ok`, `failed` or `confirmed`) and nothing from the frame (no network name, count, signal, voltage, secret or pairing code). A run with no result records nothing. Both flow pages post to it; it has a refusal throttle of its own. |
| `GET /fleet/prepare/calibration/<label-id>`, `POST /fleet/prepare/calibration` | `prepare_calibration.py` | The calibration step reads and drives a frame's calibration by its label id: the GET answers whether the frame takes a window, its counts and its type's, and whether the calibration screen is off, asked for or showing and until when; the POST starts or finishes the screen or saves the four counts (which also ends the screen). Administrator only, CSRF on the POST, a closed field list, every refusal a fixed code, a refusal throttle of its own; no answer carries the frame's address, secret or pending id, and a save writes one `frame.calibration` audit line with the old and new counts. |
| `GET /fleet/prepare/label/<label-id>` | `prepare_label.py` | The printable identity label. |
| `GET /fleet/pair/<pending-id>` | `lifecycle.py` | The page where an administrator picks the owner of a pending frame; it posts to `POST /fleet/pair/<pending-id>`. |
| `POST /fleet/frames/<id>/calibration-save`, `POST /fleet/frames/<id>/calibration-clear` | `calibration.py` | Save or clear the four hidden-pixel counts of a frame that takes a window, from the Screen window dialog on its page: administrator only, with CSRF, a closed list of fields, and each save or clear writes one `frame.calibration` audit line with the old and new margins in the same transaction (a refused save writes nothing and shows the dialog again). |
| `POST /fleet/frames/<id>/calibration-start`, `POST /fleet/frames/<id>/calibration-finish` | `calibration.py` | Ask for the calibration screen on a frame that takes a window, or end it: administrator only, with CSRF, no field but the token, no audit line. A start is refused, storing nothing, for a frame the poll holds (display off, quiet hours, empty battery: `poll_cycle.peek_hold`) and for the portrait type; the Frame section's row says not shown, asked for, or on the frame with the time left. |
| `GET /fleet/reset` | `reset.py` | The Reset a frame page (a quiet link under Fleet's primary button), driven by the same script. |
| `POST /fleet/reset/check`, `POST /fleet/reset/commit` | `reset.py` | The reset verdict and the reset commit, with throttles of their own. |

Each POST reads a fixed list of field names and refuses any other name before
a value is looked at, so a secret, a network value or a replace flag cannot
reach the operation, the audit log or an answer. Refused attempts (a refusing
verdict, 400, 404 and 409) are counted per session and overall, and a locked
caller is answered 429 before the database is opened, so probing cannot grow
the audit table. Answers are fixed strings; no request field or exception text
is formatted into one.

The decision is `server/fleet_ops.py` (`prepare_verdict`, `prepare_commit`),
made before any write and again inside the commit's `BEGIN IMMEDIATE`
transaction, and it fails closed: a database that cannot be read answers 503
and authorises nothing. A chip's address gives one verdict:

| Verdict | Prepare | Reset a frame |
|---------|---------|---------------|
| `new` (unknown address, preparable type) | registers a pending frame | refused: nothing to reset |
| `pending` | an alert with a link to Reset | resets it |
| `registered` | an alert with a link to Reset | resets it when its stored type is the chosen one, else refused |
| `retired` | refused | refused |

A reset is the only replace: `prepare_commit(replace=True)` is called from
`reset.py` alone, and the page asks the administrator to type the chip's
address back before anything is written (the Prepare alert's link carries the
type, release and address in the URL fragment, which is never sent to the
server). A reset of a pending frame replaces its row (new secret hash, token
and pairing code). A reset of a registered frame also detaches it: the
`devices` row is deleted, which takes the frame off its owner's account,
removes its co-managers (each audited, naming the reset) and revokes its
token; a new pending row with the new secret hash takes its place, and the
frame's data directory stays on disk untouched, so a later pairing makes a new
device with a new directory. The frame keeps only its label id. The
`frame.reset` audit row names the detached device, the previous owner's user
id, the number of co-managers removed and the new pending id, and never a
secret, a hash, a name or a location; a refused attempt writes a `denied` row
with the reason word only. Repeating a commit with the same address, secret
hash, type and release returns the stored result and writes nothing.

A frame prepared or reset this way carries no network. Until a later release
lets its owner give it one from a phone it stops at the configuration step.
The first-contact state is read from state the device server already writes:
`waiting` (no contact), `enrolled` (the chip's secret matched and it has a
token), `seen` (a poll has arrived, with its firmware version) from the pending
row, `paired` once the claim left a `devices` row, and for a frame that was
reset and paired again, the first check-in after the reset read from the
frame's own state directory.

The label identifies the frame: a random label id (`frame_label:<uuid>` in
`meta` points back to the frame), the type's name and a QR code to the Add a
frame page, built from the configured public origin and never from a request's
host. It holds no secret, hash, hardware address, pairing code, name or owner.
`server/label_qr.py` draws the QR from the vendored encoder
`server/vendor/qrcodegen.py` (provenance in `server/vendor/VENDOR.md`); the
page uses no script and prints at 62 mm by 29 mm through the browser's own
print command.

**Frame sets.** The boot files a console-prepared frame needs (the
bootloader, the partition table and the initial `ota_data` image) are shared
by every hardware type of a release and published beside the app images. The
registry holds app images only and rebuilds its records on every rewrite, so
`server/firmware/frame_set.py` keeps them in a document of its own,
`firmware/frame-sets.json` (one entry per type and tag), with the files
content-addressed as `firmware/frame-set/<sha256>.bin`. The deploy's
`import-dir` writes them, after checking the bootloader header, the
partition table (its MD5 entry, alignment and the `nvs`, `otadata`, `secret`
and `factory` partitions) and the `ota_data` image, with no signing key; the
flash offsets are read from the published table, never constants of the
caller. A set is immutable per type and tag, and an older importer ignores
the files. The console reads it only.

Tests stand in for hardware with `test-support/fake_esp32s3.js`, a model of
the chip's loader behind a Web Serial port that the real esptool-js runs
against unmodified. Only the wire is simulated; timing, USB re-enumeration and
silicon behaviour are not, except that a test can arm one console script
(`playConsole`) which, after the chip's next restart into its application,
plays timed text, a re-enumeration gap during which the port cannot be opened,
a device that leaves and returns (as a new port object when asked) and a board
that prints without end. `flasher.js` has a console reader (`listen`) for what
a restarted frame prints: it reopens the port the session used, retrying while
the board comes back, releases DTR and RTS, and hands decoded text to one
callback with a fixed byte budget; it never writes that text to the log, the
page, storage or a request, and `stop()`, a new connection, `finish()` and
leaving the page each close the port.

Nothing in the repository deploys this. The flows, the routes and the
setting reach the VPS only through the manual production deploy, and when that
happens is the owner's decision.

**Wake interval.** Each frame has its own saved `wake_interval_s`
(`server/device_config.py`, edited by `companion/settings/wake_interval.py`),
and the device server turns it into the `sleep_s` of every display response.
The order of composition is: the saved interval (or the check-interval
experiment), the 60 s calibration cap, display off (900 s), the fast check-ins
below, battery empty (3600 s), then quiet hours; it is documented at the call
site, `_composed_sleep_s()` in `stub-server/byos_server.py`. Battery empty and
quiet hours come after the fast check-ins so they keep their own sleep.
`server/wake.py` derives the thresholds the companion uses to decide that a
frame has gone quiet.

**Fast check-ins.** Two windows shorten `sleep_s` to 15 s for 10 minutes
(`server/device_policy.py`: `FAST_CHECKIN_SLEEP_S`, `FAST_CHECKIN_WINDOW_S`):
- the getting-started wizard's (`server/wizard_fast.py`, `fast_window.json` in
  the pairing directory, restarted when a wizard step is chosen);
- the reactive window (`server/fast_checkins.py`, `fast_checkins.json` in the
  frame's directory: `armed_at` and `from`). The companion arms it
  (`companion/fast_arming.py`, called in `companion/device_dispatch.py` after
  the access gate) on a visit to a frame page (Home, Display and its
  sub-pages, Location, settings, Frame settings, Update settings) or an action
  on the frame, by the owner, a co-manager or an administrator. A page's own
  background refresh (`X-Requested-With: freshness`) never arms, so a tab left
  open does not keep the frame awake; a prefetched page does, since the tap
  is then served from the cache. The window starts at the frame's first
  check-in after the arming (`from`), a new arming restarts it, and an arming
  not followed by a check-in within 15 minutes (`FAST_CHECKIN_ARM_TTL_S`)
  lapses. The reactive window is skipped while poll_cycle's battery-low latch
  is set, so a low battery keeps its normal cadence.

While a frame's window is armed or open, its pages carry `data-fast-until`
(epoch ms, `fast_checkins.fast_until()`) and `companion/static/freshness.js`
refreshes them every 10 s instead of 30 s.

| State | Check-in every | Notes |
|-------|----------------|-------|
| Normal | saved interval (5 min by default) | |
| Reactive window | 15 s for 10 min | at most about 40 wakes, ~20 mAh |
| Wizard window | 3 s for 10 min | at most about 200 short wakes, ends at the first picture |
| Display off | 15 min | the reactive window still applies |
| Battery low | saved interval | no reactive window |
| Battery empty | 1 h | |
| Quiet hours | sleeps through the window | a key on the back wakes it |
| Failed poll (firmware) | 5, 10, 20, 40 min, then 1 h | `firmware/main/backoff.c` |

At about 0.49 mAh per wake (`hardware/BATTERY-MODEL.md`), one reactive window
costs at most about what three hours at the normal cadence cost. Home tells the owner
about the slower states with info panels (`companion/pages/home_info_panels.py`):
screen off, quiet hours on, and the battery panel behind the battery pill.

**Request budget.** The fleet sends at most one ADS-B request per second in
total, whatever the provider, zone or process: `server/polling/request_budget.py`
keeps the spacing, the per-provider pause and the per-zone last-served times
in `request_ledger.json` behind a `flock`, and the lock is a leaf lock.

**Backup.** `deploy/backup/skypane_backup.py` snapshots the state root nightly;
the coverage and its gaps are listed under "Backup coverage" below, and the
off-box pull is described in `deploy/README.md`.

## Deployment topology

Production runs on a single always-on VPS (Ubuntu, provisioned once by
`deploy/provision.sh`, updated by `deploy/deploy.sh` and `deploy/activate.sh`;
see `deploy/README.md` for the full runbook). The host is referred to here
only as `<public-host>` for the device protocol and `<companion-host>` for the
configuration interface, never by a real address.

**Nine systemd units** run the system (`deploy/*.service`, `deploy/*.timer`):

- **`skypane-byos.service`** runs `stub-server/byos_server.py` as a dedicated
  `skypane` user, `Restart=always`. It binds to `127.0.0.1` (`--bind`), its
  unit carries `IPAddressDeny=any` + `IPAddressAllow=localhost`, and `ufw deny
  8642/tcp` plus ufw's default-deny-incoming policy block any direct external
  connection. Caddy is the only process that can reach it.
- **`skypane-poll.service` / `skypane-poll.timer`**: a `Type=oneshot` unit
  invoking `server/poll_loop.py --once`, fired by the timer 30 seconds after
  boot and then every 30 seconds.
- **`skypane-companion.service`** runs `companion/app.py`, the configuration
  web interface, as its own process on its own loopback port, behind its own
  Caddy hostname (`<companion-host>`, its own Let's Encrypt certificate). It
  makes its own outbound calls (calendar feeds, Auth0), so it
  does not carry the device server's address allow-list. It never touches
  `stub-server/byos_server.py` and has no route that runs a poll cycle.
- **`skypane-backup.service` / `skypane-backup.timer`**: a nightly oneshot
  (03:15 UTC plus a random delay of up to ten minutes) running `deploy/backup/skypane_backup.py`.
- **`skypane-ops.service`** runs `deploy/ops/skypane_ops.py`, the owner
  command endpoint: one shell command per authenticated HTTPS request on
  `/api/ops/*` of the companion hostname, run as `ubuntu`. It is unsandboxed
  on purpose, because it stands in for an SSH login, and inert until the
  owner creates `/etc/skypane/ops-token` and enables it (deploy/README.md).
- **`skypane-history-maintenance.service` / `skypane-history-maintenance.timer`**:
  a nightly oneshot (04:00 UTC, after the backup) running
  `server/history_maintenance.py`, with no network and write access to the
  state root only. After the per-frame files it prunes `fleet.db`'s
  `feedback` rows older than 365 days (`feedback.prune`, printed as
  `feedback pruned=N`; a failure counts toward the exit code). `activate.sh` installs and smoke-tests it on every deploy
  but never enables it: the owner enables the timer once, after a dry run
  (`deploy/README.md`, "History maintenance").

**Caddy** terminates TLS (automatic Let's Encrypt) for both hostnames and
reverse-proxies each to its loopback port. The host's `/etc/caddy/Caddyfile`
is shared with other sites and is never written by SkyPane; SkyPane owns one
site file, `/etc/caddy/sites/skypane.caddy`, rendered by `activate.sh`
(`deploy/render_caddyfile.sh`, `deploy/Caddyfile`). Caddy's JSON access log on
the device-protocol site block is an operator record only: no SkyPane process
reads it. It still records each request's connecting address, but its format
filter deletes the `X-Diag` and `X-Wake-Stats` request headers, so the
telemetry headers stay out of it once a release containing that filter is
deployed (the filter reaches the host with a deploy, not before). The log is
rolled by size.

**Who writes what.** Four processes write `fleet.db`. The companion writes
users, roles, sessions, audit rows, co-managers, pairing and frame lifecycle,
including the enrolment-secret hash of a frame it registers. The device
server writes the bearer tokens of registered and pending frames, a pending
frame's pairing-code hash with its audit row, and a pending frame's last-seen,
battery and firmware fields; it never writes an enrolment secret.
`stub-server/fleet_cli.py` writes frames, tokens and enrolment secrets from the
command line, and the deploy step `server/fleet_migrate.py` creates and
migrates the file. The companion also writes the per-frame `device_config.json`,
the fleet registries and the uploaded artwork, and reads the state the poll
process writes; it writes no `history.db` rows. (`companion/airline_fleet_world.py`
is not a production writer: it is the shared world of the role-split Airlines
tests, imported only by tests. The release archive includes the file and
nothing in production imports it.) The poll process writes `panel.bin`,
`poll_state.json`, `history.db`, the gallery, the `calendar_rules.json` registry
and the device-report reconciliation of `firmware/registry.json`. The device
server writes the panel copies it serves under `img/`, the pairing panels
under `pairing/`, `battery_state.json` (the single latest `X-Battery-Mv`,
overwritten every poll), one `device_health` row per display request into the
requesting frame's own `history.db` (the battery *history*, with the
diagnostic columns, `device_events` rows and the dropped-header counter of a
valid or refused `X-Diag`), and
`firmware/device_report.json` in the state root. The full table, with readers
and backup coverage, is under "Persistent state" below.

**Device authentication** is per device, not a single shared secret.
`stub-server/byos_server.py` gates `/device/v1/setup` against the per-device
enrolment secret hash stored in `fleet.db` (`effective_registry`); a device
presents its MAC and its own secret (held read-only on its dedicated `secret`
NVS partition, provisioned once over USB by `firmware/provision.sh`) and, on a
match, receives a bearer token, sent as `Authorization: Bearer <token>` on
every subsequent `/display` and `/log` call. A wrong or unregistered secret
leaves any existing token untouched, so one compromised device's secret cannot
be used to hijack another's enrolment. The device server reads the secret
hashes and tokens from `fleet.db` only: when `fleet.db` is absent, not yet
migrated, unreadable or newer than the code, it refuses every setup request
(403) and every display or log request (401) rather than falling back to
anything (see "Duplicated or overlapping data" below). The device
never accepts inbound connections at any point: it is poll-only, with no
listening socket of its own.

**Shipping code is a manual, gated step.** `.github/workflows/deploy.yml` is
started by hand only (`workflow_dispatch`) on `main`, bound to the
`production` environment so a required reviewer gates the run and the deploy
secrets stay in that environment. A merge to `main` never deploys. The job
refuses to run unless the confirmation matches the tip of `main` and a green
CI run exists for the commit. Then:

1. `deploy/deploy.sh <ssh-target>` streams `git archive` of the committed
   tree (`server`, `stub-server`, `companion`, `deploy`,
   `server/data/runway3.json`, the firmware public key; never `server/state/`,
   a virtualenv, the env file, a test module, a `conftest.py`, a `tests/`
   directory or the test-only `server/fixtures/` and `companion/testdata/`)
   over ssh into
   `/opt/skypane/releases/.incoming-<sha>`, and optionally the published
   firmware releases beside it.
2. `deploy/activate.sh <sha>` runs on the VPS as root. It stages the release,
   reinstalls Python dependencies if their hash changed, byte-compiles and
   smoke-tests the release's own scripts, imports firmware, renders and
   validates the Caddy site file, and stages the units and the backup gate
   beside their destinations. Only then does it take a state backup and run
   the fleet database migration (`server/fleet_migrate.py`) as a dry run and
   then for real. The previous release refuses a migrated `fleet.db`, so
   every step that can still abort without touching it comes first: a
   failure up to and including the migration aborts with the old release
   still serving an untouched (or, for a failed migration, unchanged)
   `fleet.db`. After the migration only the move of the staged files into
   place, `daemon-reload`, `enable`, the atomic swap of the `current` link
   (`ln -sfn` into a temporary link, then `mv -T`) and the restarts remain.
   It then restarts the services, reloads Caddy only if the site file
   changed, and probes `skypane-byos.service`, `skypane-companion.service`,
   `skypane-poll.timer` and `caddy.service` (not the backup timer, and not
   the result of the last poll run), the loopback and HTTPS answers of both
   surfaces and the device server's own read of `fleet.db`.
3. **Rollback is built in.** A failed probe swaps `current` back to the
   previous release the same way, restarts, and exits non-zero so the CI job
   goes red while the previous release keeps serving. Old releases are pruned
   (the last five are kept). Re-running `activate.sh` for the SHA that is
   already current does not re-extract or swap the release and installs no
   units, but repeats every other step (dependency check, byte-compile,
   smoke test, firmware import, Caddy validation, backup, migration dry run
   and the idempotent migration) before it restarts and probes.
   The swap-back restores code, not data: once the migration has raised
   `fleet.db` to the current schema (8), a release built for an older schema
   refuses it (see "The current schema and the previous release" under
   "Persistent state").

State (`/opt/skypane/state`) lives on the VPS's local disk and is not part of
a release; the code of a release is fully reproducible from this repository,
the state from the nightly backup.

## Persistent state

Everything the system remembers lives under one state root on the VPS
(`<state-root>`, `/opt/skypane/state` in production, `server/state/` in a
checkout). The root is the **fleet root** (files shared by every frame); every frame has
its own directory, `devices/<id>/`, where
`<id>` is `d_` plus eight lowercase hex digits (`server/device_dirs.py`,
the only code that turns a stored `state_path` into a directory). The
section was checked against the code; the access and at-rest review of
these stores is the security audit (`66-AUDIT.md`) and is not repeated here.

### Stores and owners

| Store | Where | Writers | Readers | Backed up | Notes |
|-------|-------|---------|---------|-----------|-------|
| `fleet.db` (SQLite, WAL, mode 0600, `user_version` 8) | root | companion (users, roles, sessions, audit, co-managers, pairing, frames, the enrolment-secret hash of a frame it registers); device server (device and pending bearer tokens, the pairing-code hash with its audit row, a pending frame's last-seen, battery and firmware fields; no enrolment secret); `stub-server/fleet_cli.py`; `server/fleet_migrate.py` (deploy step) | companion; device server (every request, the only identity source); poll process (`server/polling/fleet_cycle.py`) | yes: online copy through the sqlite3 backup API, then an integrity check | tables `users`, `locations`, `devices`, `meta`, `sessions`, `pending_devices`, `audit_log`, `device_co_managers`, and since schema 8 `feedback` (tester messages with the allow-listed frame snapshot, status unread/read/done; written by the companion's Home POST, read by the Console Feedback pages and CSV, deleted with the sender's account and pruned after 365 days by the nightly maintenance job, `server/feedback.py`) and `feedback_prompts` (one row per person and frame that dismissed the feedback invitation or sent a message) |
| `history.db` (SQLite, WAL, `user_version` 4) | `devices/<id>/` | poll process (runway events, poll cycles, meta; the route request counters of older releases are dropped by schema step 4 and live in `metrics.db`); device server (`device_health` battery readings, one row per display request, in the requesting frame's own file, with the diagnostic columns of a valid `X-Diag`; `device_events` rows for a crash, each failed wake and, from the `X-Ota-Result` header, one `update_ok` or `update_failed` row per version per UTC day; the `diag_dropped` meta counter of refused headers); the nightly maintenance job (`device_health_hourly` rows; deletes the raw rows it rolled up; clears the diagnostic columns and deletes `device_events` rows of every kind, update events included, older than 90 days) | companion (Health, History, Home, export, the administrator battery read-out); poll process | yes, the root file and every per-frame file | tables `runway_events`, `device_health`, `device_health_hourly`, `device_events`, `meta`, `wake_epochs`, `poll_cycles` |
| `metrics.db` (SQLite, WAL, mode 0600, `user_version` 2) | root | poll process, once per frame cycle after that frame's own history write (`server/metrics_store.py`: hourly counters of route-directory requests, of identification outcomes with source agreement, the last request and last answer per directory, the unresolved-prefix registry, and the poll heartbeat (per hashed frame: newest cycle, newest detection, whether the latest cycle saw every position source fail); additive upserts, so overlapping cycles lose nothing; a fault is logged and skipped, never failing a cycle); the same module's one-time carry-over of each frame's older rows (`server/metrics_backfill.py`, run at the start of a fleet run, a done marker per hashed frame id); no frame id, position or address is stored | Console System view (server-wide blocks) | yes: online copy through the sqlite3 backup API; a restore without it restarts the store empty, and the carry-over refills it from the frames' own databases | tables `route_requests`, `identifications`, `directory_state`, `unresolved_prefixes`, `heartbeat`, `meta`; counter buckets older than 35 days are deleted at most once a day |
| `history-archive/` | root | `server/history_archive.py`, called by `server/fleet_ops.py` (re-activate) and `stub-server/fleet_cli.py` (`devices remove`) | nobody (kept for recovery) | yes | `<id>-<UTC time>-<reason>-<suffix>.sqlite.gz`, a gzip of a consistent copy of the frame's `history.db`; written before the history is wiped or orphaned (the action is refused when it cannot be written) and kept indefinitely |
| `fast_checkins.json` | `devices/<id>/` | companion (arms the reactive window on a visit or an action, `server/fast_checkins.py`) | device server (starts or restarts the window at the next check-in and shortens `sleep_s`); companion (`data-fast-until`) | no: short-lived, a known exclusion of the per-frame backup, so a restore starts without it and the nightly run does not report it | `armed_at` and `from` epoch seconds only; atomic writes, mode 0640; an unreadable file means no window |
| `wifi_setup_request.json` | `devices/<id>/` | companion (the "Change Wi-Fi" request and its cancel, `server/wifi_setup_request.py`) | device server (removes it when it hands `"wifi_setup": true` to a capable firmware) | no: short-lived, a known exclusion of the per-frame backup, so a restore starts without it and the nightly run does not report it | when and by whom the request was made; no network detail |
| `wifi_setup_handed.json` | `devices/<id>/` | device server (when it hands the request over, `server/wifi_setup_request.py`) | companion (shows that it waits for the frame to come back on a network; a new request removes it) | no: short-lived, a known exclusion of the per-frame backup, so a restore starts without it and the nightly run does not report it | when the request was handed to the frame; no network detail |
| `wifi_setup_result.json` | `devices/<id>/` | device server (from the frame's X-Diag report, `server/wifi_setup_result.py`) | device server (the band on the next picture, `server/result_band.py`); companion and Console (the Wi-Fi row; an acknowledgement removes it) | no: short-lived, a known exclusion of the per-frame backup, so a restore starts without it and the nightly run does not report it | how the last setup ended, when, the Wi-Fi reason code and the language; no network name or password |
| `update_result.json` | `devices/<id>/` | device server (from the frame's X-Ota-Result header, `server/update_result.py`) | device server (a green or red band on one picture within a day, `server/result_band.py`) | no: short-lived, a known exclusion of the per-frame backup, so a restore starts without it and the nightly run does not report it | whether the last installation ended done or failed, its version and when |
| `wizard.json` | `devices/<id>/` | `server/fleet_ops.py` (opens the wizard when a frame is claimed from its welcome link or resume code); companion (the wizard's saved steps, the last page opened, the end, `companion/wizard/`); device server (the first picture served, `stub-server/byos_wizard.py`) | companion (whether the owner sees the wizard and where it resumes); device server (the "continue on your phone" screen and its step bar) | yes, per frame | `started_at`, `finished_at`, the steps chosen, the last step opened, when the choices were done and the first picture served, when fast check-ins started (`server/wizard_state.py`); mode 0600; a frame claimed any other way never has the file |
| `device_config.json`, `poll_state.json`, `battery_state.json` | `devices/<id>/` | companion (config, including the two update keys from the owner's Frame settings actions); poll process (poll state); device server (latest battery reading) | all three processes | yes, per frame | atomic writes (`server/atomic_io.py`); the config has its own lock; the battery file's name, path and readers live in `server/state_store.py`; `update_mode` (stored only as `ask`) and `update_accepted_version` are omitted while at their default, read fail-open by `server/update_settings.py` (an unrecognised mode reads as ask first), and dropped, fail-safe, when a previous release rewrites the file; `redraw_interval_s` (one of the offered periods from `server/redraw_policy.py`) is likewise omitted while off, and while a period is active `poll_state.json` also carries the last redraw time and a signature of the render inputs; `display_mode` is omitted at its default `plane` (any value other than `photo` reads as plane), carried forward by every save, read only (no page or command writes it yet) and not a render input |
| Fleet registries: `manual_resolutions.json`, `airline_name_overrides.json`, `airline_default_types.json`, `airline_suggestions.json`, `airline_default_types_set.json`, `airline_default_types_cleared.json`, `colour_rules.json`, `calendar_rules.json` with `calendar_url.secret` | fleet root (colour and calendar rules also per frame) | companion; poll process (`calendar_rules.json`, rewritten each cycle through `refresh_calendar_registry`) | poll process, companion | yes | read from the fleet root for every frame; the per-frame copies of the first three are no longer read or backed up, and `server/retire_legacy_state.py` moves any that remain into `retired-legacy/` |
| Migration markers: `airline_default_types_migration.json`, `airline_default_types_set_migration.json`; older markers `airline_registry_migration.json`, `illustration_migration.json` | root | `server/plane/fleet_default_types.py` and `fleet_set_defaults.py` (run by `server/fleet_migrate.py`); nothing writes the two older markers any more | the same two modules; `server/retire_legacy_state.py` reads the two older markers | yes | idempotency markers: restore them together with the data they guard; the two older ones only matter while a per-frame copy still exists |
| `devices.json`, `byos_state.json` (retired) | root, until quarantined | nothing: the release neither reads nor writes them | `server/fleet_migrate.py` (one-time import) and `server/retire_legacy_state.py` only | yes while present | retired identity files; the owner-run `python3 -m server.retire_legacy_state` moves them into `retired-legacy/<UTC date>/`, see "Duplicated or overlapping data" |
| `retired-legacy/<UTC date>/` | root | `server/retire_legacy_state.py --apply` (rename only, never deletes) | nobody (kept for recovery) | yes | the quarantine directory: the retired identity files at its top and any per-frame copies under `devices/<id>/` |
| `firmware/` (`registry.json`, `device_report.json`, images) | root | `server/firmware/cli.py`; companion Update page (schedule and cancel of a release in `registry.json`); companion Versions page (the registry's `policy` object: recommended release, pauses, critical flag, retry of one frame's attempts); poll process (reconcile of the device reports into `registry.json`, including each frame's attempts, last result and the breaker's evidence); device server (`device_report.json` only) | device server; companion Update, Versions and Frame settings pages; poll process | yes, the directory (lock files excluded) | `registry.lock` serialises registry writers; the `policy` object is expand-only and omitted from the file while empty, and holds at most 64 releases per map and 512 frame rows per release; its frame rows are keyed by the device's report key (the breaker's evidence rows also hold the frame owner's user id), so it is private state and no page echoes the key; a previous release ignores the object and drops it on its next registry write |
| `firmware/frame-sets.json`, `firmware/frame-set/<sha256>.bin` | root | `server/firmware/frame_set.py`, called by `server/firmware/cli.py` (`import-dir`, the deploy step), under the registry lock | companion (Prepare a frame: manifest, file download, releases offered) | yes (inside the `firmware/` directory) | the boot files of a release, shared by every type, as one immutable set per type and tag; files are content-addressed, so one shared by two types is stored once; a missing or malformed document reads as no sets, and an older importer ignores the files |
| `meta` keys `frame_prep:<mac>` and `frame_label:<uuid>` | `fleet.db` | companion (Prepare and Reset commits, in the commit transaction, through `server/fleet_ops.py`) | companion (label, first-contact status, the verdict) | yes (inside `fleet.db`) | `frame_prep:<mac>` is a JSON record: label id, hardware type, release, the type's standard battery capacity, when and by whom it was prepared and, after a reset, when and by whom; `frame_label:<uuid>` points a printed label back to the frame; they hold no secret and no secret hash, which stays in the pending or device row; no schema step: only `meta` rows are added |
| `meta` key `frame_profile:<mac>` | `fleet.db` | companion (Prepare commit through `server/fleet_ops.py`, in the commit transaction, audited as `frame.prepare`; the Console frame page's Profile action, audited as `frame.profile`) | poll process (photo frames are held), companion (navigation, Home, closed plane-only pages, the Profile tiles, the calibration guard) | yes (inside `fleet.db`) | the plain word `photo`, `plane` or `both`; absent or any other value reads as `plane`; named by the MAC, so claim, Reset and retirement keep it; deleting the row returns the frame to Plane in any release; no schema step |
| `illustration_overrides/`, `illustration_conflicts/`, `gallery/` | root (gallery also per frame) | companion (overrides); poll process (gallery) | poll process, companion | yes (root) | read and written at the fleet root for every frame; a per-frame override directory is no longer read or backed up, and is moved into `retired-legacy/` by `server/retire_legacy_state.py`; no code writes `illustration_conflicts/` any more, it is archived while it exists |
| Regenerable or short-lived: `panel.bin`, `fleet_status.json`, `request_ledger.json`, `adsbdb_shared_cache.json*`, `check_interval_experiment.json`, `pairing/`, `img/`, `theme_previews/`, `frame_previews/`, `*.lock`, `caddy-access*.log*` | root and per frame | various | various | no, by design | rebuilt by the next poll, or expire within hours |

### Migrations

One shared module, `server/sqlite_migrations.py`, runs the schema steps of
both databases. A step is a numbered function; each database passes its own
ordered steps and picks one of two policies. The difference between the two
is deliberate and is the policy, not separate code.

- **`fleet.db`** (`server/fleet_db.py`) uses the policy `immediate`/`refuse`.
  Each step runs in one `BEGIN IMMEDIATE` transaction together with its
  `PRAGMA user_version` bump, and a step already applied by a concurrent
  opener is skipped after the version is re-read. A file whose version is
  newer than the code is refused and never written (`FleetDbTooNew`). The
  refusal is what protects the data once a release has raised the version:
  since schema 5 the previous release stops with "newer than supported" on
  the current file (see "Duplicated or overlapping data"). Foreign keys
  are enabled per connection and the file is created mode 0600. Migration
  runs as an explicit deploy step (`server/fleet_migrate.py`) and again on
  `connect()`.
- **`history.db`** (`server/history_db.py`) uses the policy
  `idempotent`/`keep`. The steps are `CREATE TABLE IF NOT EXISTS`
  statements plus guarded `ALTER TABLE ... ADD COLUMN` steps that tolerate a
  "duplicate column name" race. All of them run on every first open of a file
  identity in a process (so a file stamped current that lost a table is
  repaired), and `user_version` is only ever raised. A newer file is kept,
  not refused. The reason is concurrency: the poll oneshot, the companion and
  the device server (on the display request that records a frame's
  `device_health` row) can each open a fresh or older file at the same moment,
  so the upgrade has to be safe to run in parallel. Step 2 creates `device_health_hourly`
  (one row per UTC hour of a frame's rolled-up readings). Step 3 adds nine
  nullable diagnostic columns to `device_health` and creates `device_events`
  with a unique index that keeps one row per distinct event per UTC day; it
  only adds, so the previous release still runs on a migrated file (its
  insert leaves the new columns empty). Step 4 drops the route request
  counters of older releases, which live in `metrics.db` now. A new file is
  created with incremental
  auto-vacuum, so deleted raw rows can be handed back to the disk; an older
  file is converted once by the nightly job.

The 5000 ms busy timeout (`BUSY_TIMEOUT_MS`), the WAL pragma and the
`user_version` read are shared too. The unification changed no schema, no
version number, no file mode and no access rule. The schema steps since then
are ordinary steps of this mechanism: step 5 of `fleet.db`
(`sessions-user-principal-only`, `server/fleet_db_migrations.py`) rebuilds `sessions`
so that `principal` can only be `'user'` and `user_id` is `NOT NULL`, and
deletes any `legacy-admin` rows (all expired; the count is printed). Step 6
(`claim-token-and-names`) adds the nullable `pending_devices.claim_sha256`
column of the getting-started claim and the `users.first_name` and
`users.last_name` columns; step 7 (`audit-redaction-of-deleted-users`)
replaces the `audit_log` update trigger so that deleting an account may
replace the person's address with the redaction label and nothing else;
step 8 (`feedback-and-prompts`) creates the `feedback` and
`feedback_prompts` tables. `fleet.db` is at `user_version` 8 and
`history.db` at `user_version` 4.

The module also has a read-only command, `python3 -m server.sqlite_migrations
report --state-dir <state-root>`. It prints one line per database
(`fleet.db`, the root `history.db`, every `devices/<id>/history.db`) with the
status (`ok`, `pending`, `newer`, `absent` or `unreadable`), the current and
target version and the pending steps, and writes nothing. Exit status 0 means
nothing is pending (an `absent` file and a `newer` file also exit 0), 3 that a
step is pending, 2 that a file could not be read; the worst code wins, so an
unreadable file beats a pending step. The retirement runbook in `deploy/README.md` runs it before and after the
deploy; on a schema 4 file it lists step 5 and the number of `legacy-admin`
rows it would delete.

### Duplicated or overlapping data

The owner approved the retirement of the rollback-era copies on 2026-11-28
(`.planning/workstreams/v1-2/phases/67-project-and-code-optimisation/67-RETIREMENT-GATE.md`,
items G1, G2, G3, G5 and G6; G4 `wake_epochs` was decided KEEP). Code
for each approved item is on main; no production data is changed by a
release itself, and deploys stay manual. The one consequence that matters:
**the previous release cannot run on the current state.** A release built
for an older schema refuses the current `fleet.db` (schema 8) as newer than
it supports, and a release from before schema 5 still reads files the
current release no longer keeps in step. Recovery is the nightly backup
(see `deploy/README.md`, "Schema v5 and rollback" and the schema sections
after it).

1. **Legacy identity mirror: retired.** The enrolment-secret hash and the
   device token live in `fleet.db` only (`devices`, `pending_devices`). The
   device server (`effective_registry`, `effective_tokens` in
   `stub-server/byos_server.py`) neither reads nor writes `devices.json` and
   `byos_state.json`, has no fallback to them, and fails closed when
   `fleet.db` cannot answer. The `devices_cli` tool is deleted;
   `stub-server/fleet_cli.py` writes `fleet.db` only (`devices
   register-pending`, `devices replace-secret`, `devices revoke-token`).
   `server/fleet_migrate.py` keeps its expand-only import of the two files
   as a tool. The files themselves are not deleted: the owner-run
   `python3 -m server.retire_legacy_state --state-dir <state-root> [--apply]`
   moves them into `retired-legacy/<UTC date>/` (see below).
2. **Per-frame registry and artwork copies: retired.** The runtime has only
   ever resolved the registries and the artwork through
   `device_dirs.fleet_root_for`. The merge code that folded
   `devices/<id>/manual_resolutions.json`, `airline_name_overrides.json`,
   `airline_default_types.json` and `devices/<id>/illustration_overrides/`
   into the fleet root (the `fleet_artwork` module and the merge half of
   `server/plane/fleet_registries.py`) is removed, and the backup no longer
   lists the per-frame names. A copy that still exists is reported by the
   backup as drift until `server/retire_legacy_state.py` moves it into
   `retired-legacy/<UTC date>/devices/<id>/`.
3. **`history.db.meta` key `last_poll_trigger`: retired.** Nothing wrote it;
   `META_LAST_POLL_TRIGGER` and its entry in the status-key filter are
   removed from `server/history_db.py`, and a stored row would simply be
   ignored. `META_PROVIDER_LAST_CALL_PREFIX` stays (the status export reads
   it). The live record of ADS-B request spacing is `request_ledger.json`
   (`server/polling/request_budget.py`).
4. **`wake_epochs`: kept, by the owner's decision (G4).** Written by the poll
   cycle, read only by `history_db` itself for de-duplication. It accrues
   data that no screen uses yet; a test pins that no companion file reads
   it. Revisit only if the link between battery life and wake interval is
   dropped.
5. **`legacy-admin` principal: retired by schema 5.** `fleet.db` step 5
   rebuilds `sessions` so that `principal` allows only `'user'`, and removes
   `PRINCIPAL_LEGACY_ADMIN` from the code. The shared-password sign-in no
   longer exists, so any such row was an expired session.
6. **Location helpers with no production caller: removed.**
   `delete_location_if_unused`, `count_locations_owned` and
   `location_usage_counts` are gone from `server/fleet_db.py`.
7. **Same-named constants** (leftover, unchanged). File-name constants are
   defined more than once (`CONFIG_FILENAME` in `server/device_dirs.py` and
   `DEVICE_CONFIG_FILENAME` in `server/device_config.py`). The MAC pattern
   is defined once, as `MAC_RE` with the full-match check `is_mac` in
   `server/fleet_db.py`; `server/fleet_ops.py`, `server/fleet_migrate.py`,
   `companion/console/pairing.py` and `stub-server/byos_server.py` use it,
   the sites that accept either letter case lowercasing first, and none
   accepts a trailing newline. The backup script duplicates the device-id
   pattern on purpose, so it runs without the `server` package.
   `battery_state.json` is named once, in `server/state_store.py`, which also
   owns its path and both readers (the reading in millivolts and its
   `received_at` instant); the device server writes it and the poll process
   and the companion read it through that module. The device server writes
   through `server/atomic_io.py` and creates `firmware/` through
   `ensure_firmware_dir` of the firmware registry, not with copies of its own.

**The quarantine directory.** `python3 -m server.retire_legacy_state
--state-dir <state-root>` (run from a release directory, like
`server/fleet_migrate.py`) is a dry run: it names the legacy files and
per-frame copies it finds, with counts and sizes and never a value, and
changes nothing. With `--apply` it renames them into
`<state-root>/retired-legacy/<UTC date>/` (per-frame copies under
`devices/<id>/` inside it). It never deletes and never overwrites; it
refuses (exit 2) unless `fleet.db` is migrated and holds every device the
legacy files register, and, for per-frame copies, unless the matching
older marker file exists in the state root. Running it again with nothing
left prints `nothing to do`. The directory is in the nightly backup.

### The current schema and the previous release

`fleet.db` at the current `user_version` (8) cannot be opened by a release
built for an older schema: it refuses the file with `FleetDbTooNew` ("newer
than supported") and never writes it. Every step since 5 has this effect on
the release before it, and a release from before schema 5 also expects the
legacy files and per-frame copies the current release no longer maintains.
So once a schema step has run, putting the previous release back is not a
supported rollback: the way back is to restore the backup taken before the
deploy (a file at the previous schema) together with the previous release,
and lose what was written since. `deploy/activate.sh` takes that backup and runs
the migration before the swap, after the Caddy validation and the staging of
the units, so that only the move of the staged files, `daemon-reload`,
`enable`, the swap and the restarts can still fail behind it; its automatic
swap-back after a failed probe restores the previous code only and does not
restore the data. Frame preparation adds only `meta` rows to `fleet.db` (the
`frame_prep:`, `frame_label:` and `frame_profile:` keys) and no schema step, so the previous
release still opens the file and ignores those rows.

### Backup coverage

`deploy/backup/skypane_backup.py` writes one checksummed archive per night.
Its lists are an allow-list: an entry that is neither included nor in
`KNOWN_EXCLUDED` is reported as drift on stdout rather than carried silently.

- **Covered:** `fleet.db` and every `history.db` (online copy plus
  integrity check); every JSON file in `INCLUDE_FILES` and
  `DEVICE_INCLUDE_FILES`; `firmware/`, `gallery/`, `illustration_overrides/`,
  `illustration_conflicts/`; the migration markers; `retired-legacy/` (the
  quarantine directory). `devices.json` and `byos_state.json` stay in the
  list while they exist. The per-device lists no longer name the three
  per-frame registry files or `illustration_overrides/`: a copy still
  present in a `devices/<id>/` directory is reported as drift until it is
  quarantined, and then archived under `retired-legacy/`. `history-archive/`
  (the archives written before a frame's history is wiped) is included and
  kept indefinitely.
- **Excluded by design:** the environment file, the firmware signing key and
  the Caddy configuration and certificates are not under the state root and
  are never archived; regenerable or short-lived state (last row of the
  table above) is skipped because the next poll rebuilds it or it expires.
- **Noted gaps.** `check_interval_experiment.json` is not
  archived; it expires within 72 hours and is re-created with
  `python3 -m server.check_interval set`. The short-lived per-frame files
  `fast_checkins.json`, `wifi_setup_request.json`,
  `wifi_setup_handed.json`, `wifi_setup_result.json` and
  `update_result.json` are in `KNOWN_EXCLUDED`: a restore starts without
  them (no fast window, no pending Wi-Fi change, no result band). A test
  checks that every state file name a server module declares is archived
  or a known exclusion.

### Connections and locking

- `fleet_db.connect` opens a connection per call with a 5000 ms busy
  timeout, WAL and foreign keys on. Writes use the `transaction()` helper
  (`BEGIN IMMEDIATE`), so a check-then-write never runs without the write
  lock. The device server opens `connect_readonly` per request, which never
  creates or migrates the file.
- `history_db.connection_scope` shares one connection per thread inside the
  scope and opens per call outside it. Read paths open the file with
  `mode=ro` and `query_only`. Schema setup runs once per process per file
  identity.
- File locks use `fcntl.flock` through `atomic_io.exclusive_lock`:
  `poll.lock` (per frame directory), `calendar_rules.lock`,
  `device_config.lock`, `request_ledger.lock`, the route-cache lock and
  `registry.lock` (firmware). Documented order: in-process
  `threading.Lock`, then `poll.lock`, then `calendar_rules.lock`. The
  in-process lock is not shared with the poll process: the retire,
  reactivate path takes it and then `poll.lock`, while the
  calendar-connect sync takes it and then only `calendar_rules.lock`, never
  `poll.lock`;
  `device_config.lock` is never taken while another is held. No deadlock
  was found by reading the code and nothing needs to change.

## Deliberate constraints

These are choices, not omissions:

- **Battery-only power, no wall power, no solar** (`.planning/PROJECT.md`).
  The user wants real battery-life data from the actual hardware
  combination before considering solar, and wall power was excluded
  specifically to force realistic power-budget decisions early in the
  build rather than defer them.
- **Poll-only device, no inbound pushes.** The device never accepts a
  connection; every interaction it has with the server is a request it
  initiates. This is a deliberate security posture (no open port on a
  battery-powered device sitting on a home network) inherited from the
  flightportrait reference design, not an accidental limitation. Changes made
  in the companion therefore reach a frame at its next wake.
- **One view.** The firmware and the server have no notion of "which view":
  the RER (Orly-Ville) view and the physical button that would switch views
  were dropped from the project on 2026-10-28
  (`.planning/PROJECT.md`, "Out of Scope"). Nothing in
  the firmware or server branches on a view.
- **No render-age stamp on the panel.** The device shows whatever the server
  last rendered, with no indication of how old that render is. This is an
  explicit tradeoff to keep the picture clean. As of 2026-11-27 two things
  soften it without adding a stamp: when no ADS-B source answers, the
  renderer draws an "ADS-B source unavailable" badge
  (`draw_source_fault_badge()` in `server/plane/render/glyphs.py`), and a
  frame that stops checking in is reported by the companion's health views
  (`server/wake.py`, `companion/health_signals.py`). The auto-refresh of
  `companion/static/freshness.js` is about the companion page staying current,
  not about the panel.
- **The server never sees an enrolment secret made in the console.** A frame
  prepared from the browser gets its secret in the page, writes it to the
  chip and sends the server only its SHA-256. The consequence is that the
  server cannot show, resend or recover a secret: a frame whose secret is
  lost is reset (a new secret) rather than repaired, and a reset also takes
  the frame off its owner's account.
