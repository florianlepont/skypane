# SPDX-FileCopyrightText: 2026 YODE PTE LTD
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
# Modified from FlightPortrait (github.com/flightportrait/frame) for
# SkyPane; the changes are listed in stub-server/VENDOR.md. Full licence
# text: firmware/LICENSE.
"""Per-device configuration readers and the sleep-interval policy of the
device server (stub-server/byos_server.py).

Every reader is best-effort and never raises: a missing, unreadable or
malformed device_config.json degrades to the documented default. The
sleep_s composition order is load-bearing: base_sleep_s() feeds
display_off_sleep_s(), which feeds battery_critical_sleep_s(), which feeds
quiet_hours_sleep_s(). byos_server.py re-exports every name defined here.
"""
import json
import os
import time
from datetime import datetime, timezone

from server import check_interval, device_dirs, device_policy, state_store


# Quiet-hours HH:MM shape gate, the quiet-hours timezone, the
# wake_interval_s bounds, the off-state check-in cadence and the
# battery-critical parked cadence/recovery threshold: bindings to
# server/device_policy.py's shared objects, kept under these historical
# names since the handlers below, fleet_cli.py and the tests still
# resolve them here.
_HHMM_RE = device_policy.HHMM_RE
QUIET_HOURS_TZ = device_policy.QUIET_HOURS_TZ
WAKE_INTERVAL_MIN_S = device_policy.WAKE_INTERVAL_MIN_S
WAKE_INTERVAL_MAX_S = device_policy.WAKE_INTERVAL_MAX_S
DISPLAY_OFF_SLEEP_S = device_policy.DISPLAY_OFF_SLEEP_S
BATTERY_CRITICAL_SLEEP_S = device_policy.BATTERY_CRITICAL_SLEEP_S
BATTERY_CRITICAL_RECOVER_MV = device_policy.BATTERY_CRITICAL_RECOVER_MV


def device_config_path(state_dir):
    return os.path.join(state_dir, device_dirs.CONFIG_FILENAME)


def read_led_enabled(state_dir):
    """Best-effort read of the shared device_config.json's led_enabled
    field. Never raises; any failure (missing/unreadable/malformed
    file, non-dict document, non-bool value) degrades to enabled,
    matching the firmware's own fail-open contract in
    firmware/main/api_client.c.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return True
    if not isinstance(data, dict):
        return True
    value = data.get("led_enabled")
    if isinstance(value, bool):
        return value
    return True


def read_display_enabled(state_dir):
    """Best-effort read of the shared device_config.json's
    display_enabled field. Never raises; any failure degrades to
    enabled (True), matching server/device_config.py's
    normalise_display_enabled() - a broken config can never pin a
    healthy device to the off-state cadence, or darken a frame whose
    config merely failed to load.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return True
    if not isinstance(data, dict):
        return True
    value = data.get("display_enabled")
    if isinstance(value, bool):
        return value
    return True


# Best-effort, read-only read of poll_state.json's battery_critical_active
# latch (server/device_policy.py's apply_battery_critical_hysteresis(),
# called from server/poll_cycle.py's load_cycle_context(), is the
# sole writer); fail-open to False on any read failure - a wrong False
# costs a few extra wakes, never a missed BATTERY EMPTY render, which
# remains poll_cycle's own responsibility. The one shared reader server/
# state_store.py and this file both use.
read_battery_critical = state_store.read_battery_critical


def read_wake_interval_s(state_dir, default):
    """Best-effort read of the shared device_config.json's
    wake_interval_s field. Never raises; any failure - including a
    bool value (isinstance(True, int) is True in Python, so a bare int
    test would let a JSON `true` become a deep-sleep duration) or one
    outside [WAKE_INTERVAL_MIN_S, WAKE_INTERVAL_MAX_S] - degrades to
    `default`, the caller's `--sleep` CLI value.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return default
    if not isinstance(data, dict):
        return default
    value = data.get("wake_interval_s")
    if (isinstance(value, int) and not isinstance(value, bool)
            and WAKE_INTERVAL_MIN_S <= value <= WAKE_INTERVAL_MAX_S):
        return value
    return default


def base_sleep_s(state_dir, default, battery_mv, now=None):
    """The sleep_s before the display-off, battery-critical and quiet-hours
    overrides: the check-interval experiment's check_interval_s while it is
    active, else the saved wake_interval_s (falling back to `default`)
    exactly as read_wake_interval_s() gives it. `battery_mv` is this poll's
    reading; when absent the last saved one is used, and an unknown reading
    leaves the experiment off. Never raises.
    """
    if now is None:
        now = time.time()
    try:
        mv = battery_mv
        if mv is None:
            mv = state_store.load_battery_state(state_dir)
        active = check_interval.active_check_interval_s(
            state_dir, read_wake_interval_s(state_dir, None), mv, now)
    except Exception:
        active = None
    if active is not None:
        return active
    return read_wake_interval_s(state_dir, default)


# --- Quiet-hours sleep_s extension --------------------------------------
#
# The shared arithmetic core: seconds remaining until the daily
# [start_hm, end_hm) Europe/Paris window's end, or None when `now_utc`
# falls outside it. server/device_policy.py's own docstring has the full
# DST-safety notes (fold=0 accepted, not engineered around).
seconds_until_quiet_hours_end = device_policy.seconds_until_quiet_hours_end


def read_quiet_hours(state_dir):
    """Best-effort read of the shared device_config.json's quiet-hours
    fields, then device_policy.quiet_hours_window()'s shared fallback
    rule. Never raises; a missing/unreadable/malformed device_config.json
    or a non-dict document degrades to `None` (quiet hours not in
    effect), so a corrupted config can never take down the always-on
    /device/v1/display service.

    An invalid stored bound (wrong shape, wrong type, or missing) no
    longer disables quiet hours here: it falls back to the default
    23:00-07:00 window instead, independently per bound - the same rule
    server/poll_cycle.py's hold decision uses, so a corrupted or
    hand-edited quiet-hours time now extends the device's sleep rather
    than silently letting it poll through the night.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return device_policy.quiet_hours_window(data)


def read_timezone(state_dir):
    """The IANA zone saved in device_config.json for the quiet-hours
    window, or the default zone. Never raises; a missing, unreadable or
    non-dict document degrades to the default.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return device_policy.timezone_for(None)
    if not isinstance(data, dict):
        return device_policy.timezone_for(None)
    return device_policy.timezone_for(data)


def display_off_sleep_s(base_sleep_s, state_dir):
    """Return the sleep_s to feed into quiet_hours_sleep_s() as its base:
    exactly DISPLAY_OFF_SLEEP_S (900) when the display is off, otherwise
    `base_sleep_s` unchanged - a flat replacement, not a max()/min(),
    since the pin must both shorten a long configured interval and
    lengthen a short one while off.

    Composition order is load-bearing: this result must be passed as
    quiet_hours_sleep_s()'s own base, never the reverse - inverted, an
    active quiet-hours window would be overwritten by the flat 900 s and
    the device would wake all night with the display off.
    """
    if read_display_enabled(state_dir) is False:
        return DISPLAY_OFF_SLEEP_S
    return base_sleep_s


def battery_critical_sleep_s(
        base_sleep_s, state_dir, fresh_battery_mv,
        recover_mv=BATTERY_CRITICAL_RECOVER_MV):
    """Return the sleep_s to feed into quiet_hours_sleep_s() as its base:
    exactly BATTERY_CRITICAL_SLEEP_S (3600) while poll_cycle.py's
    battery-empty hold is active, unless `fresh_battery_mv` (this
    request's own X-Battery-Mv) already signals recovery at or above
    `recover_mv` (the device profile's value; the legacy constant by
    default), in which case `base_sleep_s` wins.

    poll_cycle.py clears its latch up to 30s after the recovering
    check-in this request represents, so a plain latch read would still
    see the stale True; `fresh_battery_mv` anticipates that recovery
    instead, without writing anything itself.

    Composition order is load-bearing, extending display_off_sleep_s()'s
    contract: nested INSIDE quiet_hours_sleep_s() but OUTSIDE
    display_off_sleep_s().

    The pin rule itself is device_policy.battery_critical_pin_applies():
    the one canonical latched/fresh-reading truth table this file and
    the poll cycle both apply.
    """
    if device_policy.battery_critical_pin_applies(
            read_battery_critical(state_dir), fresh_battery_mv,
            recover_mv=recover_mv):
        return BATTERY_CRITICAL_SLEEP_S
    return base_sleep_s


def quiet_hours_sleep_s(base_sleep_s, state_dir, now=None):
    """Return the sleep_s for GET /device/v1/display: `base_sleep_s`
    unchanged unless a poll lands inside an enabled quiet-hours window,
    in which case it's extended to span the window's remaining local
    end time - the sole mechanism that pauses the device.

    `now` defaults to `datetime.now(timezone.utc)`; an injectable seam
    for deterministic DST/boundary tests.

    `max(base_sleep_s, remaining)` is load-bearing: quiet hours must
    never make the device sleep for LESS time than it otherwise would.
    """
    window = read_quiet_hours(state_dir)
    if window is None:
        return base_sleep_s
    start_hm, end_hm = window
    if now is None:
        now = datetime.now(timezone.utc)
    remaining = seconds_until_quiet_hours_end(
        now, start_hm, end_hm, read_timezone(state_dir))
    if remaining is None:
        return base_sleep_s
    return max(base_sleep_s, remaining)
