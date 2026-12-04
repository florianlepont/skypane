# stub-server — Vendor Provenance

## `byos_server.py`

- **Upstream repository:** https://github.com/flightportrait/frame
- **Pinned commit:** `ce3335fc5e566bcc6ccd29966ec39bf5c5318f12`
- **Upstream path:** `examples/byos_server.py`
- **Licence:** Apache-2.0. Original copyright/SPDX headers preserved verbatim
  at the top of the file:
  ```
  # SPDX-FileCopyrightText: 2026 YODE PTE LTD
  # SPDX-License-Identifier: Apache-2.0
  ```
  Full licence text: https://github.com/flightportrait/frame/blob/ce3335fc5e566bcc6ccd29966ec39bf5c5318f12/LICENSE

### Local modifications

The file was copied byte-for-byte from the pinned commit first, then exactly
one local change was made — everything else (endpoint behaviour, argument
names, response shapes, telemetry printing) is untouched:

1. **Added a `--state-dir` flag.** Upstream hardcodes the persisted-token
   state file (`byos_state.json`) next to the script
   (`os.path.dirname(os.path.abspath(__file__))`). This repository adds a
   `--state-dir` CLI flag (default: unchanged — the script's own directory)
   so `stub-server/test_poll_cycle.py` can point the state file at its own
   temporary directory. This isolates the harness's issued tokens from the
   `byos_state.json` the long-running instance used by the hardware bring-up
   runs depend on, so a test run never rewrites state
   a real device is relying on.

   Concretely: `STATE_PATH` (a module-level constant upstream) became a
   `state_path(state_dir)` function, and `load_state()` / `save_state()`
   gained a `state_dir` parameter threaded through from `args.state_dir`.
   The docstring was extended to mention the new flag and to note this
   modification; no endpoint, response field, status code, or telemetry
   print statement was touched.

2. **Added an `--image-url-scheme` flag.** Upstream hardcodes the scheme
   of the `image_url` field returned by `GET /device/v1/display` to the
   literal `"http://"`, built from the request's `Host` header. The
   production deployment of this project runs this script behind Caddy, which terminates
   TLS in front of it (`docs/PROTOCOL.md`'s deployment guidance and
   the pre-build research both flag that an unconditional `http://` here means
   the frame's metadata poll travels over TLS but its 960,000-byte panel
   download — and the telemetry headers riding on that request — travel
   in plaintext, a silent downgrade). This repository adds an
   `--image-url-scheme` CLI flag, `choices=["http", "https"]`, that
   selects the scheme used to build `image_url` in that response.

   The default is **`http`**, unchanged from upstream's effective
   behaviour, deliberately — not `https` — because early
   bring-up still drives a real device against this script
   running locally, unproxied, on the LAN, and an unconditional `https`
   default would break that flow the moment hardware exists. The production
   systemd unit (`deploy/skypane-byos.service`) passes
   `--image-url-scheme https` explicitly for the Caddy-fronted
   production deployment, closing the downgrade gap where it actually
   matters.

   Concretely: the `do_GET` `/device/v1/display` branch builds
   `image_url` from `self.args.image_url_scheme` instead of the
   hardcoded `"http://"` string literal. No other endpoint, response
   field, status code, or telemetry print statement was touched — the
   host portion of `image_url`, the `/img/*.bin` digest path, and every
   other field in the response are byte-identical to before this change
   for any given scheme.

3. **Added `X-Battery-Mv` validation/persistence.**
   Upstream's `log_telemetry()` already echoes the `X-Battery-Mv` header to
   stdout, but never validates or persists it — nothing downstream ever
   read a real battery reading. This repository adds `parse_battery_mv()`
   (strict ASCII-digit-only, 1–5 chars, `BATTERY_MV_MIN..BATTERY_MV_MAX`
   = `1..10000` inclusive — the `"0"` PROTOCOL.md unknown sentinel and
   every other malformed/hostile value return `None` and are silently
   ignored, never persisted, never fatal) and `save_battery_state()`
   (atomic tmp-write-then-`os.replace()`, mirroring `save_state()`'s own
   pattern) writing a new file, `<state_dir>/battery_state.json`
   (`{"battery_mv": int, "received_at": float}`). The persistence hook
   sits in the `do_GET` `/device/v1/display` branch, immediately after
   `log_telemetry()` and therefore strictly after the pre-existing
   `bearer_ok()` gate, so an unauthenticated poll can never write it.
   This file is written **only** by this script — `server/poll_loop.py`
   reads it and never writes it (single-writer discipline, avoiding a
   lost-update race between the two independently-scheduled processes).
   No existing endpoint, response field, status code, or telemetry print
   statement was touched by this change.

4. **Added a read-only `led_enabled` lookup against the shared
   `device_config.json` document.** Upstream has no concept of
   a per-device bring-up-LED setting at all; this repository's own
   earlier state hardcoded the `GET /device/v1/display` response's
   `led_enabled` field to the literal `True`, with a comment documenting
   that there was no store, endpoint, or web control behind it.
   A later change closed that gap on the companion side — `companion/app.py`'s
   Config page now writes a genuine, user-settable `led_enabled` value via
   `server/device_config.py`'s `save_device_config()` — and this change is
   this vendored file's read half of that same feature.

   Concretely: this repository adds `device_config_path(state_dir)` (mirrors
   `state_path()`/`battery_state_path()`) and `read_led_enabled(state_dir)`
   (a best-effort, never-raising read: a missing file, an unreadable file,
   a malformed document, a non-dict document, or a present-but-non-bool
   `led_enabled` value all degrade to `True`, matching the firmware's own
   fail-open contract in `firmware/main/api_client.c`). The `do_GET`
   `/device/v1/display` branch is the single call site — it now assigns
   `read_led_enabled(self.args.state_dir)` to the response dict's
   `led_enabled` key instead of the hardcoded literal. The shared channel
   is the same `--state-dir` this file already accepts (local modification
   1) — both processes must be pointed at the same directory for a saved
   value to be observed, exactly like `battery_state.json`'s existing
   producer/consumer relationship with `server/poll_loop.py`.

   A deliberate decision **not** made here: this file does not import
   `server.device_config` (the project's own module that defines the JSON
   key's shape and default) to read or validate that key. The read logic
   above is a small, self-contained, independent reimplementation of just
   the `led_enabled` half of `server.device_config.normalise_led_enabled()`.
   This keeps the module docstring's stdlib-only claim true and avoids
   coupling a deliberately-frozen vendored file to actively-changing
   project internals — the same reasoning that already kept local
   modifications 1-3 free of any project-package import.

   No other endpoint, response field, status code, or telemetry print
   statement was touched by this change.

5. **Added a quiet-hours-aware `sleep_s` extension.**
   Upstream's `GET /device/v1/display` response always returns the raw
   `--sleep` CLI value as `sleep_s`. This repository now computes that
   field via `quiet_hours_sleep_s(self.args.sleep, self.args.state_dir)`:
   a poll landing inside an enabled quiet-hours window gets an extended
   `sleep_s` that spans past the window's local end time, so the device
   deep-sleeps through the whole window instead of waking, connecting,
   and polling during it - this is the entire battery win, and requires
   zero firmware change because `sleep_s` is already a fully
   server-controlled, per-response value the firmware consumes as-is.
   Outside a window, or on any config failure, `sleep_s` is exactly the
   unchanged base `--sleep` value.

   Concretely: this repository adds `read_quiet_hours(state_dir)`
   (mirrors `read_led_enabled()`'s shape and never-raises contract - a
   read-only, fail-open lookup of the same shared `device_config.json`
   `read_led_enabled()` already reads; every failure mode - missing or
   unreadable file, malformed JSON, a non-dict document,
   `quiet_hours_enabled` not literally `True`, or either time string
   failing the `_HHMM_RE` shape gate - degrades to `None`, i.e. the
   pre-existing unmodified `sleep_s` behaviour) and
   `quiet_hours_sleep_s(base_sleep_s, state_dir, now=None)` (returns
   `base_sleep_s` unchanged when no window is active, otherwise
   `max(base_sleep_s, remaining)` - never shorter than the base value,
   as decided when the extension was designed).

   `seconds_until_quiet_hours_end()` - the window-end arithmetic
   `quiet_hours_sleep_s()` calls - was originally a deliberate
   byte-for-byte DUPLICATE of `server/device_config.py`'s function of
   the same name (landed earlier), kept duplicated rather than
   imported because this file had no `sys.path` bootstrap to make a
   `server.*` import resolve at all. **Local modification 11
   retired that duplicate**: this file now binds `seconds_until_quiet_hours_end`
   directly to `server/device_policy.py`'s function of the same name, and
   the byte-for-byte drift guard in `stub-server/test_poll_cycle.py`
   became an identity check (`byos_module.seconds_until_quiet_hours_end
   is device_policy.seconds_until_quiet_hours_end`) instead of a
   plain-text comparison. `re`, `datetime`, and `zoneinfo` (added to this
   file's import block for this change) are all Python standard library
   - `zoneinfo` since 3.9 - so the "Stdlib only" contract (now "stdlib
   only, plus the two shared stdlib-only modules" - see local
   modification 11) stays intact.

   `quiet_hours_sleep_s()` runs inside the `do_GET` `/device/v1/display`
   branch, after the pre-existing `bearer_ok()` gate, so no new
   unauthenticated surface is added. No other endpoint, response field,
   status code, or telemetry print statement was touched by this change.

6. **Added a read-only `wake_interval_s` lookup against the shared
   `device_config.json` document.** Upstream has no
   concept of a per-device configurable wake interval at all; this
   repository previously fed the fixed `--sleep` CLI value directly
   into `quiet_hours_sleep_s()` as its `base_sleep_s` argument. A later change
   closes that gap on the companion side — `companion/pages/config_page.py`'s
   Settings page now writes a genuine, user-settable `wake_interval_s`
   value via `server/device_config.py`'s `save_device_config()` — and this
   change is this vendored file's read half of that same feature.

   Concretely: this repository adds `WAKE_INTERVAL_MIN_S = 60` /
   `WAKE_INTERVAL_MAX_S = 3600` (originally independently redefined
   duplicates of `server/device_config.py`'s constants of the same
   names, matching how `_HHMM_RE`/`QUIET_HOURS_TZ` were already
   duplicated; local modification 11 later rebound both to
   `server/device_policy.py`'s own constants) and
   `read_wake_interval_s(state_dir, default)` (mirrors
   `read_led_enabled()`'s shape and never-raises contract: a missing file,
   an unreadable file, malformed JSON, a non-dict document, an absent
   key, a wrong-typed value including a bool, or a value outside the
   inclusive `[60, 3600]` range all degrade to the caller-supplied
   `default`, the `--sleep` CLI value). The `do_GET` `/device/v1/display`
   branch is the single call site — it now passes
   `read_wake_interval_s(self.args.state_dir, self.args.sleep)` as
   `quiet_hours_sleep_s()`'s `base_sleep_s` argument instead of
   `self.args.sleep` directly. `quiet_hours_sleep_s()`'s own signature and
   body are completely unchanged, and the delivered value is not
   re-clamped to `[60, 3600]` after quiet hours extends it — the bounds
   gate only the stored config field, never the value actually sent to
   the device.

   A deliberate decision **not** made here, for the same reasons already
   given for local modification 4 (`led_enabled`): this file does not
   import `server.device_config` to read or validate the field — the
   read logic above is a small, self-contained, independent
   reimplementation of just the `wake_interval_s` half of
   `server.device_config.normalise_wake_interval_s()`.

   No other endpoint, response field, status code, or telemetry print
   statement was touched by this change.

7. **Added a display-off `sleep_s` pin composed inside the quiet-hours
   extension.** Previously,
   `sleep_s` was always derived from the configured (or default) wake interval,
   extended by quiet hours when a window was active — there was no concept of a
   manually-toggled "display off" state at all. The companion Settings page now
   writes a genuine, user-settable `display_enabled` value via
   `server/device_config.py`'s `save_device_config()`, and this change is this
   vendored file's read-and-compose half of that same feature: while
   `display_enabled` is `False`, the device's check-in cadence is pinned to a
   fixed 300 seconds regardless of the configured wake interval, so it never
   renders a new panel while off but keeps checking in often enough to notice
   promptly when the toggle flips back on.

   Concretely: this repository adds `DISPLAY_OFF_SLEEP_S = 300` (originally
   independently redefined, matching how `WAKE_INTERVAL_MIN_S`/`MAX_S` were
   already duplicated — origin: `server/device_config.py`'s constant of the same
   name; local modification 11 later rebound it to `server/device_policy.py`'s
   own constant), `read_display_enabled(state_dir)` (mirrors `read_led_enabled()`'s
   shape and never-raises contract: a missing file, an unreadable file,
   malformed JSON, a non-dict document, or a present-but-non-bool
   `display_enabled` value all degrade to `True`), and
   `display_off_sleep_s(base_sleep_s, state_dir)` (returns `DISPLAY_OFF_SLEEP_S`
   when `read_display_enabled()` is `False`, otherwise `base_sleep_s`
   unchanged — a flat replacement, not a `max()`/`min()` against the base, by
   design). The `do_GET` `/device/v1/display` branch is the single call site —
   the response's `sleep_s` expression becomes
   `quiet_hours_sleep_s(display_off_sleep_s(read_wake_interval_s(...), state_dir), state_dir)`.

   **The nesting order is explicit and load-bearing, not a style choice.**
   `display_off_sleep_s()` must sit *inside* `quiet_hours_sleep_s()` — feeding
   it as `quiet_hours_sleep_s()`'s `base_sleep_s` argument — never the other
   way round. Composed this way, the 300s off-state pin becomes the base that
   `quiet_hours_sleep_s()`'s existing, completely unmodified
   `max(base_sleep_s, remaining)` operates on, producing
   `max(300, quiet_hours_remaining)`: the longer of the two always wins, so an
   active quiet-hours window is never shortened by the display toggle (the
   sleep axis), with zero change to the quiet-hours function itself. Inverted —
   `display_off_sleep_s()` wrapping `quiet_hours_sleep_s()` — an active
   quiet-hours window's remaining time would be overwritten by a flat 300s and
   the device would wake all night with the display off, defeating quiet
   hours' entire purpose. `stub-server/test_poll_cycle.py` pins both the
   overlap behaviour and, via an executed negative control that temporarily
   inverts the nesting and confirms the harness fails, the specific correctness
   of this order.

   A deliberate decision **not** made here, for the same reasons already given
   for local modifications 4 and 6 (`led_enabled`/`wake_interval_s`): this file
   does not import `server.device_config` to read or validate the field — the
   read logic above is a small, self-contained, independent reimplementation
   of just the `display_enabled` half of
   `server.device_config.normalise_display_enabled()`.

   No other endpoint, response field, status code, or telemetry print
   statement was touched by this change.

8. **Added a BATTERY EMPTY `sleep_s` pin composed between the display-off pin
   and the quiet-hours extension** (the
   battery-empty screen shown before the pack dies). Before it,
   nothing here knew about `server/poll_loop.py`'s own new BATTERY EMPTY hold
   (its own `apply_battery_critical_hysteresis()`, latched into
   `poll_state.json`'s `battery_critical_active` key once the reported pack
   voltage crosses 3300 mV): a parked frame would still be told to check in at
   whatever cadence `wake_interval_s`/quiet-hours/display-off already produced
   — anywhere from 60 seconds up — even though `poll_loop.py` skips detection
   entirely while parked and serves the identical byte-stable panel every
   time. This change is this vendored file's read-and-compose half of that
   feature: while parked, the device's check-in cadence is pinned to a fixed
   3600 seconds, so a parked frame stops polling every few minutes for an
   image that cannot change until it is recharged.

   Concretely: this repository adds `BATTERY_CRITICAL_SLEEP_S = 3600`
   (originally independently redefined, mirroring
   `server/device_config.py`'s constant of the same name and value) and
   `BATTERY_CRITICAL_RECOVER_MV = 3700` (originally independently
   redefined, mirroring `server/poll_loop.py`'s constant of the same name and
   value; local modification 11 later rebound both to
   `server/device_policy.py`'s own constants); `read_battery_critical(state_dir)`
   (mirrors `read_display_enabled()`'s
   shape and never-raises contract: a missing file, an unreadable file,
   malformed JSON, a non-dict document, or a present value that is anything
   other than the literal boolean `True` all degrade to `False` — originally
   proven to match `server.wake.read_battery_critical()`'s own behaviour
   field-by-field across the identical fixture set without importing that
   module; local modification 11 later rebound this function directly to
   `server/state_store.py`'s own `read_battery_critical()`, which the test
   still checks for behaviour parity against `server.wake`'s copy since that
   one has not yet been switched over); and `battery_critical_sleep_s(base_sleep_s, state_dir,
   fresh_battery_mv)` (returns `BATTERY_CRITICAL_SLEEP_S` while parked, unless
   `fresh_battery_mv` — this same request's own already-parsed `X-Battery-Mv`
   reading, possibly `None` — is already at or above
   `BATTERY_CRITICAL_RECOVER_MV`, in which case `base_sleep_s` wins instead;
   not parked, `base_sleep_s` unchanged). The `do_GET` `/device/v1/display`
   branch is the single call site — the response's `sleep_s` expression
   becomes
   `quiet_hours_sleep_s(battery_critical_sleep_s(display_off_sleep_s(read_wake_interval_s(...), state_dir), state_dir, battery_mv), state_dir)`,
   reusing the `battery_mv` this same handler already parses from the request
   header before building the response.

   **Recovery anticipation, not a plain latch read, is the reason
   `fresh_battery_mv` exists as a third argument at all.** `poll_loop.py`
   clears its persisted latch up to 30 seconds *after* the recovering
   check-in that answers it — the very request `battery_critical_sleep_s()`
   is composing a response for. A plain `read_battery_critical(state_dir)`
   read at that instant would still see the stale `True` this same request is
   about to make obsolete, and would hand the recovering device another 3600
   seconds of sleep: one false "frame has not checked in" push, and a resume
   delay of up to two hours. `battery_critical_sleep_s()` only avoids handing
   out that one stale long sleep; `poll_loop.py`'s own latch remains the
   single source of truth for the *state* (whether BATTERY EMPTY is actually
   on the glass).

   **The nesting order is explicit and load-bearing, extending local
   modification 7's own documented contract.** `battery_critical_sleep_s()`
   sits *inside* `quiet_hours_sleep_s()` but *outside* `display_off_sleep_s()`
   — never any other order. Composed this way, the 3600s pin (or
   `base_sleep_s`, on recovery) becomes the base
   `quiet_hours_sleep_s()`'s existing, completely unmodified
   `max(base_sleep_s, remaining)` operates on: an active quiet-hours window
   longer than 3600 seconds can still extend the sleep, while a parked frame
   is never handed less than the parked cadence by either of the other two
   pins. `stub-server/test_poll_cycle.py` proves the composed chain live over
   HTTP, plus the parity checks named above.

   At the time, this file did not import `server.wake` or `server.poll_loop`
   to read or validate the latch — the read logic above was a small,
   self-contained, independent reimplementation of just the read half of
   `server.wake.read_battery_critical()`. **Local modification 11**
   replaced that reimplementation with a direct binding to
   `server/state_store.py`'s own `read_battery_critical()`, the one shared
   reader `server/poll_loop.py`'s writer and this file's own poll now agree
   on; `server.wake`/`server.poll_loop` themselves remain off-limits to this
   file.

   No other endpoint, response field, status code, or telemetry print
   statement was touched by this change.

9. **Replaced the shared `--secret` enrolment check with a per-device
   registry.** Upstream's `POST /device/v1/setup` accepts any MAC and
   grants a token when `provision_secret` equals the one operator-wide
   `--secret` value (or unconditionally, if `--secret` is unset) — every
   device that ever learned that one value could re-enrol (and hijack)
   any other device's identity, including one that had just erased its
   token after a rejected poll. This repository replaces that check with
   a registry, `devices.json` in `--state-dir`, mapping each MAC to the
   SHA-256 hex digest of that device's own secret — never the secret
   itself. `POST /device/v1/setup` now issues a token only when the MAC
   is registered and the presented `provision_secret` hashes to the
   value on file (`hmac.compare_digest`, never `==`); an unregistered
   MAC or a wrong secret is refused (403/401) and any existing token for
   that MAC is left untouched. A missing or corrupt `devices.json` fails
   CLOSED — it refuses every enrolment rather than falling back to open.

   Concretely: this repository adds `registry_path(state_dir)`,
   `normalize_mac(value)`, `load_registry(state_dir)`,
   `save_registry(state_dir, registry)`,
   `register_device(state_dir, mac, secret_sha256, replace=False)`, and
   `secret_matches(registry, mac, presented)`, and rewrites the
   `/device/v1/setup` branch of `do_POST` to call them. `--secret` is
   still accepted on the command line — so a systemd unit still passing
   it during a migration window does not crash-loop this process — but
   it no longer does anything; a startup warning says so when a
   non-empty value is passed. `stub-server/devices_cli.py`, a new
   stdlib CLI in this same directory, is the operator tool that manages
   the registry (`add`/`remove`/`list`/`revoke-token`), sharing these
   same functions so the on-disk format never drifts between the CLI
   and the server. No other endpoint, response field, status code, or
   telemetry print statement was touched by this change.

10. **Added a `--bind` flag.** Upstream hardcodes
    `ThreadingHTTPServer(("0.0.0.0", port), ...)`. This repository adds
    `--bind` (default `0.0.0.0`, so the LAN stub flow is unchanged) and
    passes `(args.bind, args.port)` to the server; the startup line now
    names the bind address. Production passes `--bind 127.0.0.1` because
    Caddy on loopback is byos's only client (`deploy/skypane-byos.service`).
    Nothing else changed.

11. **Adopted the shared `server/device_policy.py` and `server/state_store.py`
    modules for quiet hours, the battery-critical rule, and the wake/sleep
    constants** (a shared-policy refactor). This retires local modifications 5, 6
    and 8's "duplicate rather than import" framing: this file now inserts
    the repo root onto `sys.path` (`os.path.dirname(os.path.dirname(os.path.abspath(__file__)))`,
    the same shape `server/poll_loop.py` and `server/state_store.py` use)
    and binds `_HHMM_RE`, `QUIET_HOURS_TZ`, `WAKE_INTERVAL_MIN_S`/`MAX_S`,
    `DISPLAY_OFF_SLEEP_S`, `BATTERY_CRITICAL_SLEEP_S`,
    `BATTERY_CRITICAL_RECOVER_MV`, `seconds_until_quiet_hours_end`, and
    `read_battery_critical` directly to the objects those two stdlib-only
    modules define, instead of maintaining independent, hand-mirrored
    copies. The vendor boundary this document tracks is updated, not
    dropped: this file may import exactly `server.device_policy` and
    `server.state_store` (both stdlib-only, so the module docstring's
    "Stdlib only" claim stays true in substance) and nothing else from the
    project — `server.poll_loop`, `server.wake`, `server.device_config`,
    `server.plane.render`, etc. remain off-limits. The former
    byte-for-byte source-text drift guards in `stub-server/test_poll_cycle.py`
    became identity checks (e.g.
    `byos_module.seconds_until_quiet_hours_end is device_policy.seconds_until_quiet_hours_end`),
    a strictly stronger guarantee than text equality, plus a value check
    against `server/device_config.py`'s own current attribute for the
    constants that module still keeps a separate copy of.

    **One behaviour changed, deliberately, at the developer's explicit
    direction.** With quiet hours enabled and an invalid stored
    start or end time, this file previously treated quiet hours as
    disabled (local modification 5's own fail-open contract) and kept
    serving fresh data on the normal cadence. It now falls back to the
    default 23:00–07:00 window instead and extends the device's sleep
    through it, matching `server/device_policy.py`'s `quiet_hours_window()`
    and the server's own poll-cycle hold decision — the two sides no
    longer disagree on this edge case; a hand-edited or corrupted
    quiet-hours time now costs one held night's worth of polling instead
    of silently letting the device poll through it. The old "disabled"
    outcome is retargeted, not dropped:
    `stub-server/test_poll_cycle.py`'s
    `test_read_quiet_hours_invalid_time_falls_back_to_default_window` pins
    the new merged behaviour (mirroring
    `server/test_device_policy.py::test_quiet_hours_invalid_stored_time_falls_back_to_default_window`),
    retiring the two invalid-time cases the old
    `test_read_quiet_hours_fail_open_never_raises` pinned to `None`.

12. **Added the OTA offer, the device report it is derived from, and a
    strict content-addressed `/fw/<sha256>.bin` release-image route**
    (the OTA milestone, promoted from a backlog seed). Upstream, and
    this repository's own state before this change, hardcode `GET
    /device/v1/display`'s `firmware` field to the literal `null` — no
    server anywhere in this project has ever offered the device a
    firmware update. This change is byos's device-facing half of that
    feature: the operator's scheduled release, gated by `server/firmware/
    registry.py`'s single decision function, so a device
    polling with an out-of-date `X-Fw-Version` learns about it, and its
    reported install/rollback/failure outcomes are recorded for the
    companion's Update page and the poll loop's own reconciliation step
    to read later.

    Concretely: this repository adds a fourth import,
    `server.firmware.registry` (also stdlib-only, so the module
    docstring's "stdlib only, plus the shared modules" claim stays true
    in substance), and:

    - `parse_fw_version_header()` / `parse_ota_result_header()` —
      anchored-regex parsers for `X-Fw-Version` and `X-Ota-Result`
      (`"<result token>;<version>"`, the token one of `firmware_registry.
      RESULT_TOKENS`, the whole header capped at 64 bytes). Anything
      unanchored, over the cap, or naming an unrecognised token is
      ignored, never recorded, never fatal.
    - `read_battery_low_active()` — a fail-open, read-only read of the
      shared `poll_state.json`'s `battery_low_active` latch (`server/
      poll_cycle.py`'s `update_battery_low()` is the sole writer),
      mirroring `read_battery_critical()`'s own shape but for the
      lower, non-parking battery-low threshold the offer gate needs.
    - `_resolve_device_id()` — which MAC (or `"default"`) the presented
      bearer token belongs to, by the same `hmac.compare_digest` sweep
      `bearer_ok()` already does; only ever called after that gate has
      already confirmed the token is valid.
    - `_write_device_report()` / `_record_device_report_and_offer()` —
      the one writer of a new file, `<state-dir>/firmware/
      device_report.json` (byos-owned; `server/firmware/registry.py`
      only ever reads it), guarded by a module-level `threading.Lock`
      against this process's own other request-handling threads. Each
      authenticated `GET /device/v1/display` records the device's
      `fw_version`/`reported_at` and a `"result"` event for a validated
      `X-Ota-Result`, computes the offer from `firmware_registry.
      compute_offer()` against the now-current entry, and — when an
      offer results — appends an `"offered"` event for it *before* the
      response is sent, so a schedule the device has just been offered
      is no longer cancellable from that instant. A write failure (a
      full or read-only state dir) degrades to no offer, never a 500;
      the panel poll the response also carries has already succeeded by
      that point and must still be answered.
    - The `do_GET` `/device/v1/display` branch's `"firmware": None`
      literal becomes the value this call returns. The offer
      deliberately never passes through `quiet_hours_sleep_s()` or
      `display_off_sleep_s()` above it — the operator's scheduled
      update reaches the frame at its next wake whatever the
      display/quiet-hours mode, unlike `sleep_s` (the recommended
      release is held by quiet hours; see item 13).
    - `log_telemetry()`'s allow-listed header loop gains `X-Ota-Result`
      alongside the four it already echoes to stdout.
    - `_serve_firmware_image()` and its `GET /fw/<sha256>.bin` route,
      added next to `/img/*.bin`: the path is matched against a strict
      `^/fw/([0-9a-f]{64})\.bin$` regex (a query string, an uppercase
      digest, a wrong-length hex run, or any other path segment falls
      through to the existing generic 404), the sha must both be a
      release registered in `registry.json` and a regular file on disk
      within `firmware_registry.MAX_IMAGE_BYTES`, and the body is
      streamed in fixed 64 KiB chunks (`_FW_STREAM_CHUNK_BYTES`) rather
      than read into memory in one call. No authentication, matching
      `/img/`'s own existing rule: release images are signed and carry
      no credential, so they are not secret.

    No other endpoint, response field, status code, or telemetry print
    statement was touched by this change.

13. **The offer is decided by `server.firmware.offer_policy.decide_offer`.**
    `_record_device_report_and_offer()` builds an `OfferInputs` (the
    frame's report entry, this request's `X-Battery-Mv` reading, the
    device profile's recover level, the battery-low latch and whether the
    frame's saved quiet-hours window is active) instead of calling
    `compute_offer()` directly. The source is either the operator's
    schedule, with the rules and gates of item 12, or the recommended
    release of the frame's hardware type; the recommended path is held
    by quiet hours and by a battery reading below the recover level (an
    absent reading included), and only ever offers a newer build. The
    response keys and the `firmware` object are unchanged.

    The frame's own update settings are read once per poll, before any
    lock is taken: the display path loads the frame's `device_config.json`
    through `server.device_config` and passes it to
    `server.update_settings.offer_settings()` (both stdlib-only shared
    modules), which yields the frame's update mode, the version its
    owner accepted and whether its quiet-hours window is active now.
    These replace the local quiet-hours helper that read the window
    through `byos_sleep`. An unreadable or malformed file reads as
    automatic, and an update mode this release does not recognise reads as
    "ask me".

**Everything else is verbatim**, including: `GET /device/v1/display`,
`POST /device/v1/log`, `GET /img/*`, the `--image`/`--port`/`--sleep`
flags, the bearer-token issuance and check logic once a setup request
has passed the registry gate, the
`X-Fw-Version`/`X-Boot-Reason`/`X-Rssi`/`X-Battery-Mv` telemetry stdout
print (`log_telemetry()` — this is the measurement channel the bring-up
measurements depend on and was not reformatted, suppressed, or removed), and the
960,000-byte panel-size check.

### Disagreements with PROTOCOL.md

None found. The vendored server's field shapes (`image_hash` as
`"sha256:" + hex`, `sleep_s`, `reset`, `firmware: null`, the 422/401 status
codes on `/setup`, the 401 gate on `/display` and `/log`) match
`docs/PROTOCOL.md` §2 at the pinned commit exactly — verified directly by
`stub-server/test_poll_cycle.py`, which asserts every field rule in that
section and passes 15/15 against this file unmodified in behaviour.

## `byos_sleep.py`

- **Upstream repository:** https://github.com/flightportrait/frame
- **Pinned commit:** `ce3335fc5e566bcc6ccd29966ec39bf5c5318f12`
- **Upstream path:** `examples/byos_server.py`
- **Licence:** Apache-2.0. The same SPDX header block as `byos_server.py`
  sits at the top of the file. Full licence text:
  https://github.com/flightportrait/frame/blob/ce3335fc5e566bcc6ccd29966ec39bf5c5318f12/LICENSE

Holds the per-device configuration readers (`device_config_path`, the LED,
display-enabled, wake-interval, quiet-hours and timezone readers), the
sleep-interval policy (`base_sleep_s`, `display_off_sleep_s`,
`battery_critical_sleep_s`, `quiet_hours_sleep_s`) and the bindings to
`server/device_policy.py`'s shared constants. This code is part of the derived
device server: it was moved verbatim out of `byos_server.py`, which re-exports
every name it defines, and the local modifications listed under
`byos_server.py` above cover it.

## `byos_identity.py`

- **Upstream repository:** https://github.com/flightportrait/frame
- **Pinned commit:** `ce3335fc5e566bcc6ccd29966ec39bf5c5318f12`
- **Upstream path:** `examples/byos_server.py`
- **Licence:** Apache-2.0. The same SPDX header block as `byos_server.py`
  sits at the top of the file. Full licence text:
  https://github.com/flightportrait/frame/blob/ce3335fc5e566bcc6ccd29966ec39bf5c5318f12/LICENSE

Holds the token-to-device match, the hardware-type resolution from `fleet.db`,
the `X-Hw-Type` claim check and the per-request device context
(`DeviceContext`, `PendingContext`, `_device_context`), with the fleet-status
note they report through. This code is part of the derived device server: it
was moved verbatim out of `byos_server.py`, which re-exports every name it
defines, and the local modifications listed under `byos_server.py` above cover
it.

## `make_test_panel.py`

Original to this repository — **not vendored**. Implements the
`docs/PROTOCOL.md` §1 panel byte format (960,000 bytes, 1600×600-byte rows,
2 px/byte with the left pixel in the high nibble, the six legal Spectra 6
nibble codes) as a deterministic generator with no upstream analog.

## `test_poll_cycle.py`

Original to this repository — **not vendored**. A host-side end-to-end
contract harness asserting the full device-protocol contract described in
`docs/PROTOCOL.md` §§1, 2, 3 and 5 at the pinned commit above. No upstream
equivalent exists (flightportrait/frame's own contract test is a closed-source
reference simulator, per `docs/PROTOCOL.md`'s own text).

## Re-pinning

A future re-pin of `byos_server.py` to a newer upstream commit is a
deliberate, reviewable act: diff the new upstream file against the version
recorded here (the code now in `byos_sleep.py` and `byos_identity.py` was
part of `byos_server.py` when it was pinned, so diff it against those two
files too), re-apply all **twelve** local modifications (`--state-dir`,
`--image-url-scheme`, the `X-Battery-Mv` validation/persistence,
the LED read, the quiet-hours `sleep_s` extension, the wake-interval
read, the display-off `sleep_s` pin, the BATTERY EMPTY `sleep_s` pin,
the per-device enrolment registry, `--bind`, the repo-root
`sys.path` bootstrap onto `server.device_policy`/`server.state_store`,
and the OTA offer/device report/`/fw/` route), update the pinned commit
hash above, and re-run `stub-server/test_poll_cycle.py`,
`stub-server/test_devices_registry.py` and `stub-server/test_ota_offer.py`
to confirm the contract — including both scheme checks, the shared
device-policy identity checks, the display-off composition-order
coverage, the BATTERY EMPTY composition-order and parity coverage,
every registry rule, and the OTA offer/device-report/`/fw/` behaviour —
still holds.
