#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Single source of truth for every user-settable SkyPane device setting -
the theme id, tracked-runway id, and related settings, picked on the
companion web page and consumed on the device's next scheduled poll.

Separate file (`device_config.json`) from `poll_state.json`: a second
writer touching poll_state.json would race server/poll_loop.py's own
read-modify-write cycle every 30s.

Leaf module: stdlib plus `server.atomic_io`, `server.device_dirs`,
`server.device_policy`, `server.redraw_policy`, `server.themes` and `server.update_settings` only; must never import `server.plane.detect`,
`server.plane.render`, or `server.poll_loop`.

Theme registry and its presentation accessors live in `server.themes`;
quiet-hours window arithmetic and its wake/sleep constants live in
`server.device_policy`. This module re-exports both so every existing
caller and test keeps working unchanged. Adding a theme: append one
entry to `server.themes.THEMES`; every accessor derives from it, no
other call-site change needed.

Print-free by design - never log or print the config file's contents.
"""
import json
import os
import re
import threading
import zoneinfo
from functools import lru_cache
from typing import Any

from server import atomic_io, device_dirs, device_policy, redraw_policy, screen_layouts, update_settings
from server.device_policy import (  # noqa: F401
    BATTERY_CRITICAL_SLEEP_S,
    DEFAULT_QUIET_HOURS_END,
    DEFAULT_QUIET_HOURS_START,
    DISPLAY_OFF_SLEEP_S,
    QUIET_HOURS_TZ,
    WAKE_INTERVAL_MAX_S,
    WAKE_INTERVAL_MIN_S,
    normalise_quiet_hours_time,
    quiet_hours_status,
    seconds_until_quiet_hours_end,
)
from server.themes import (  # noqa: F401
    DEFAULT_THEME_ID,
    THEME_IDS,
    THEMES,
    theme_background_index,
    theme_band_dithered,
    theme_band_index,
    theme_band_ink_index,
    theme_dithered,
    theme_ink_index,
    theme_is_band,
    theme_weight,
)

# Anchored with `\Z`, not `$` (device_policy.HHMM_RE's own gate) - rebound
# here under this module's historical name so every existing caller keeps
# working unchanged.
_HHMM_RE = device_policy.HHMM_RE

DEFAULT_RUNWAY_ID = "3"
DEFAULT_LED_ENABLED = True  # Matches the LED's current hardcoded always-on behaviour, so nothing changes until a user opts out.
DEFAULT_QUIET_HOURS_ENABLED = False  # An explicit boolean independent of the stored times - never "empty fields mean off" - so nothing changes for any existing installation until a user opts in.
# The zone the quiet-hours window is evaluated in when a device has none of
# its own. A device on this zone never stores the key, so its file bytes
# stay what they were before the setting existed.
DEFAULT_TIMEZONE = "Europe/Paris"
DEFAULT_DISPLAY_ENABLED = True  # An explicit boolean following the
# DEFAULT_LED_ENABLED/DEFAULT_QUIET_HOURS_ENABLED precedent, never an
# absence-means-off convention, so nothing changes for an installation
# already in service until someone opts in.

# No DEFAULT_WAKE_INTERVAL_S: wake_interval_s's unset state is `None`
# (the real fallback is the deployed SKYPANE_SLEEP_S, not knowable here).

# Sentinel distinguishing "clear theme_arriving back to None" from
# `None`'s own "not supplied, carry forward" meaning - mirrors
# companion/pages/health_page.py's `_DB_UNAVAILABLE` idiom. Compared by
# identity, never equality.
CLEAR_THEME_ARRIVING = object()

# Same idiom for the detection setting: `None` carries the stored value
# forward, this sentinel removes the key, an object sets it.
CLEAR_DETECTION = object()

# Same idiom for the accepted update version: `None` carries the stored
# value forward, this sentinel removes the key, a release tag sets it.
CLEAR_UPDATE_ACCEPTED = object()

# Same idiom for the redraw period: `None` carries the stored value forward,
# this sentinel removes the key (the period is off), a listed value sets it.
CLEAR_REDRAW_INTERVAL = object()

# Same idiom for the wake interval: `None` carries the stored value forward,
# this sentinel stores "unset" (the deployed default applies).
CLEAR_WAKE_INTERVAL = object()

_ICAO_RE = re.compile(r"[A-Z]{2}[A-Z0-9]{2}\Z", re.ASCII)
_DESIGNATOR_PAIR_RE = re.compile(r"\d{2}[LRC]?/\d{2}[LRC]?\Z", re.ASCII)

# --- Runway registry -----------------------------------------------------
#
# Keys must match server/data/runway3.json's key set (checked in
# test_poll_loop.py) and the filename stem
# companion/static/RUNWAY-IMAGES.md's `runway-{id}.png` contract keys off
# of - never rename them. `tag_text`/`empty_heading` render onto the
# physical panel and stay unchanged; only `label` (the web picker's
# value) is plain English with the ADP runway number and heading-pair in
# parentheses.
RUNWAYS = {
    "3": {
        "label": "Runway 3 (07/25)",
        "tag_text": "ORY · RWY 3",
        "empty_heading": "Watching Runway 3",
    },
    "06-24": {
        "label": "Runway 4 (06/24)",
        "tag_text": "ORY · RWY 06/24",
        "empty_heading": "Watching Runway 06/24",
    },
    "02-20": {
        "label": "Runway 2 (02/20)",
        "tag_text": "ORY · RWY 02/20",
        "empty_heading": "Watching Runway 02/20",
    },
}

RUNWAY_IDS = tuple(RUNWAYS)

DEVICE_CONFIG_FILENAME = device_dirs.CONFIG_FILENAME

# Lock file name for the cross-process guard around save_device_config()'s
# load-merge-write; joined with state_dir, never a fixed absolute path.
DEVICE_CONFIG_LOCK_FILENAME = "device_config.lock"
# Bounded wait for a second writer (companion HTTP thread, or a future
# second process) already holding the lock - long enough to cover a slow
# disk, short enough that a stuck lock surfaces as the companion's own
# existing failed-save error path rather than hanging the request.
DEVICE_CONFIG_LOCK_TIMEOUT_S = 10.0

# Same-process fast path: guards the in-memory load-merge-write sequence
# against two threads of this process interleaving, cheaper than always
# going through the flock syscall for the common single-process case.
# atomic_io's documented lock order places this ahead of any file lock.
_SAVE_LOCK = threading.Lock()


def device_config_path(state_dir: str) -> str:
    return os.path.join(state_dir, DEVICE_CONFIG_FILENAME)


def normalise_theme_id(value: Any) -> str:
    """`value` unchanged if it's a string member of `THEMES`, else
    `DEFAULT_THEME_ID`. Never raises.
    """
    if isinstance(value, str) and value in THEMES:
        return value
    return DEFAULT_THEME_ID


def normalise_theme_arriving(value: Any) -> str | None:
    """`value` unchanged if it's a string member of `THEMES`, else None -
    never raises. Unlike `normalise_theme_id()`, degrades to `None`
    (meaning "no override, same as `theme`"), not to a documented
    default - there's no sensible default arrivals theme to fall back to.
    """
    if isinstance(value, str) and value in THEMES:
        return value
    return None


def normalise_calendar_theme_id(value: Any) -> str | None:
    """`value` unchanged if it's a string member of `THEMES`, else None -
    never raises. `None` means "no calendar theme chosen"; degrading to
    `DEFAULT_THEME_ID` instead would look like a calendar match happened
    when it didn't. No `CLEAR_THEME_ARRIVING`-style sentinel needed: the
    empty string is itself a genuine, storable "clear" value at the write
    path, distinct from `None`'s "not supplied".
    """
    if isinstance(value, str) and value in THEMES:
        return value
    return None


def normalise_runway_id(value: Any) -> str:
    """Same contract as normalise_theme_id(), against RUNWAYS/DEFAULT_RUNWAY_ID."""
    if isinstance(value, str) and value in RUNWAYS:
        return value
    return DEFAULT_RUNWAY_ID




def normalise_led_enabled(value: Any) -> bool:
    """`value` unchanged if `isinstance(value, bool)`, else
    `DEFAULT_LED_ENABLED`. Never raises; an int like 0/1 is not a bool
    and degrades to the default, intentionally.
    """
    if isinstance(value, bool):
        return value
    return DEFAULT_LED_ENABLED


def normalise_quiet_hours_enabled(value: Any) -> bool:
    """Same bool-or-default contract as normalise_led_enabled(), against
    `DEFAULT_QUIET_HOURS_ENABLED`.
    """
    if isinstance(value, bool):
        return value
    return DEFAULT_QUIET_HOURS_ENABLED


def normalise_display_enabled(value: Any) -> bool:
    """Same bool-or-default contract as normalise_led_enabled(), against
    `DEFAULT_DISPLAY_ENABLED`. Because the default is True, every
    degradation path (missing/unreadable/malformed config) leaves the
    display ON - a corrupted config can never be why a frame goes dark.
    """
    if isinstance(value, bool):
        return value
    return DEFAULT_DISPLAY_ENABLED


def normalise_wake_interval_s(value: Any) -> int | None:
    """`value` unchanged if it's a positive int (not bool) within
    [WAKE_INTERVAL_MIN_S, WAKE_INTERVAL_MAX_S], else None - meaning
    "never explicitly set", not "degraded to a default" (there is none).
    `isinstance(True, int)` is True in Python, so the bool exclusion is
    load-bearing, not defensive noise.
    """
    if isinstance(value, int) and not isinstance(value, bool) and WAKE_INTERVAL_MIN_S <= value <= WAKE_INTERVAL_MAX_S:
        return value
    return None


@lru_cache(maxsize=1)
def _known_timezones() -> frozenset[str]:
    """The IANA zone names this host knows, read once. Membership here is
    checked before any `ZoneInfo` is built, so a path-like string never
    reaches the filesystem.
    """
    return frozenset(zoneinfo.available_timezones())


def normalise_timezone(value: Any) -> str:
    """`value` unchanged if it is a known IANA zone name, else
    `DEFAULT_TIMEZONE`. Never raises.
    """
    if isinstance(value, str) and value in _known_timezones():
        return value
    return DEFAULT_TIMEZONE


def normalise_detection(value: Any) -> dict[str, Any] | None:
    """A fresh dict holding exactly the known keys of a well-shaped
    detection value, else None. Shape only: whether the airport or runway
    exists is the catalogue's question, answered outside this leaf module.
    Never raises; unknown keys and wrongly typed values are dropped.
    """
    if not isinstance(value, dict):
        return None
    mode = value.get("mode")
    if mode == "runway":
        airport = value.get("airport")
        runway = value.get("runway")
        if (
            isinstance(airport, str) and _ICAO_RE.match(airport)
            and isinstance(runway, str) and _DESIGNATOR_PAIR_RE.match(runway)
        ):
            return {"mode": "runway", "airport": airport, "runway": runway}
        return None
    if mode == "position":
        radius = value.get("radius_km")
        if isinstance(radius, int) and not isinstance(radius, bool):
            return {"mode": "position", "radius_km": radius}
    return None


def normalise_redraw_interval_s(value: Any) -> int | None:
    """`value` when it is one of the offered redraw periods, else None,
    which means "off" (the key was never set), not a degraded default.
    """
    return redraw_policy.normalise_period_s(value)


# What a Both frame draws: the same two words as server.frame_profile's
# MODE_PLANE / MODE_PHOTO and its DISPLAY_MODE_KEY. Kept here rather than
# imported so this leaf module does not pull in fleet.db.
DISPLAY_MODE_KEY = "display_mode"
DISPLAY_MODE_PLANE = "plane"
DISPLAY_MODE_PHOTO = "photo"


def normalise_display_mode(value: Any) -> str:
    """The display mode `value` names: "photo" only for exactly "photo",
    "plane" for anything else, absence included.
    The value only matters for a frame whose administrator-set profile is
    both (see server.frame_profile.effective_mode)."""
    return DISPLAY_MODE_PHOTO if value == DISPLAY_MODE_PHOTO else DISPLAY_MODE_PLANE


def load_device_config(state_dir: str) -> dict[str, Any]:
    """Read device_config.json; a missing/unreadable/malformed/non-dict
    file falls back to an empty dict, never raises. Always returns all
    eighteen keys with valid values via the normalise_*() functions above,
    so a hostile or stale value on disk never reaches a caller.
    `theme_arriving`, `calendar_theme_id` are read with
    `.get()` so an older file missing them resolves to their documented
    default. `wake_interval_s`, `theme_arriving`, `calendar_theme_id` are
    the three keys whose valid value set includes `None`; `detection`
    (a shape-checked object or `None`) is a fourth, and
    `update_accepted_version` (a release tag or `None`) a fifth.
    `redraw_interval_s` (an offered period or `None`) is a sixth.
    `update_mode` is "auto" when the key is absent and "ask" for any
    stored value other than "auto": an unrecognised value never installs
    anything without the owner's accept. `display_mode` is "plane" unless
    the file holds exactly "photo"; the file carries the key only at
    "photo", so it is absent at its default.

    The loader returns only the registry's own keys, so a key an older
    file still carries (one a removed feature left behind) never reaches
    a caller, and `save_device_config()` rewrites the file from that
    dict, which drops it on the next save.
    """
    try:
        with open(device_config_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        "theme": normalise_theme_id(data.get("theme")),
        "theme_arriving": normalise_theme_arriving(data.get("theme_arriving")),
        "calendar_theme_id": normalise_calendar_theme_id(data.get("calendar_theme_id")),
        "tracked_runway": normalise_runway_id(data.get("tracked_runway")),
        "led_enabled": normalise_led_enabled(data.get("led_enabled")),
        "quiet_hours_enabled": normalise_quiet_hours_enabled(data.get("quiet_hours_enabled")),
        "quiet_hours_start": normalise_quiet_hours_time(data.get("quiet_hours_start"), DEFAULT_QUIET_HOURS_START),
        "quiet_hours_end": normalise_quiet_hours_time(data.get("quiet_hours_end"), DEFAULT_QUIET_HOURS_END),
        "wake_interval_s": normalise_wake_interval_s(data.get("wake_interval_s")),
        "display_enabled": normalise_display_enabled(data.get("display_enabled")),
        "timezone": normalise_timezone(data.get("timezone")),
        "detection": normalise_detection(data.get("detection")),
        "layout": screen_layouts.normalise_layout_id(data.get("layout")),
        "update_mode": update_settings.normalise_update_mode(data.get("update_mode")),
        "update_accepted_version": update_settings.normalise_accepted_version(data.get("update_accepted_version")),
        "redraw_interval_s": normalise_redraw_interval_s(data.get("redraw_interval_s")),
        "redraw_debug_until_s": redraw_policy.normalise_deadline_s(data.get("redraw_debug_until_s")),
        DISPLAY_MODE_KEY: normalise_display_mode(data.get(DISPLAY_MODE_KEY)),
    }


def _validate_detection(detection: object) -> None:
    """`detection`'s own validation: `None` and `CLEAR_DETECTION` pass;
    anything else must already be a well-shaped detection object.
    """
    if detection is None or detection is CLEAR_DETECTION:
        return
    if normalise_detection(detection) is None:
        raise ValueError("invalid detection value %r" % (detection,))


def _validate_update_settings(update_mode: object, update_accepted_version: object) -> None:
    """The update settings' own validation: `None` means not supplied; the
    mode must be one of `update_settings.UPDATE_MODES`; the accepted
    version must be a well-formed release tag or `CLEAR_UPDATE_ACCEPTED`.
    """
    if update_mode is not None and not (isinstance(update_mode, str) and update_mode in update_settings.UPDATE_MODES):
        raise ValueError("update_mode must be one of %r, got %r" % (update_settings.UPDATE_MODES, update_mode))
    if update_accepted_version is None or update_accepted_version is CLEAR_UPDATE_ACCEPTED:
        return
    if update_settings.normalise_accepted_version(update_accepted_version) is None:
        raise ValueError("update_accepted_version must be a release tag such as 'fw-v1.2.0', got %r" % (update_accepted_version,))


def _validate_layout(layout: object) -> None:
    """`layout`'s own validation: `None` means not supplied; anything else
    must be a known layout id.
    """
    if layout is None:
        return
    if not isinstance(layout, str) or layout not in screen_layouts.LAYOUT_IDS:
        raise ValueError("unknown layout id (expected one of %r)" % (screen_layouts.LAYOUT_IDS,))


def _validate_timezone(timezone: object) -> None:
    """`timezone`'s own validation: `None` means not supplied; anything
    else must be a string naming a known IANA zone. Fails closed when the
    host has no time zone database at all.
    """
    if timezone is None:
        return
    known = _known_timezones()
    if not known:
        raise ValueError("no time zone database available to validate timezone %r" % (timezone,))
    if not isinstance(timezone, str) or timezone not in known:
        raise ValueError("unknown timezone %r (expected an IANA zone name such as %r)" % (timezone, DEFAULT_TIMEZONE))


def _validate_theme_fields(theme: Any, theme_arriving: Any, calendar_theme_id: Any) -> None:
    """`theme`/`theme_arriving`/`calendar_theme_id`'s own validation,
    extracted from `save_device_config()` verbatim - same messages, same
    order. See `save_device_config()`'s docstring for the three-state
    `theme_arriving` contract this depends on.
    """
    if theme is not None and theme not in THEMES:
        raise ValueError("unknown theme id %r (expected one of %r)" % (theme, THEME_IDS))
    if theme_arriving is not None and theme_arriving is not CLEAR_THEME_ARRIVING and theme_arriving not in THEMES:
        raise ValueError("unknown theme_arriving id %r (expected None, CLEAR_THEME_ARRIVING, or one of %r)" % (theme_arriving, THEME_IDS))
    # The empty string is a third valid write-time value (carry-forward
    # None, set to a real id, or clear via "") - the Frame colours card's
    # "Same as departures" chip submits it, and this gate must accept it.
    if calendar_theme_id is not None and calendar_theme_id not in ("",) + THEME_IDS:
        raise ValueError("unknown calendar_theme_id %r (expected None, the empty string, or one of %r)" % (calendar_theme_id, THEME_IDS))


def _validate_runway_and_flags(tracked_runway: Any, led_enabled: Any, display_enabled: Any) -> None:
    """`tracked_runway`/`led_enabled`/`display_enabled`'s own
    validation, extracted from `save_device_config()` verbatim.
    """
    if tracked_runway is not None and tracked_runway not in RUNWAYS:
        raise ValueError("unknown tracked_runway id %r (expected one of %r)" % (tracked_runway, RUNWAY_IDS))
    if led_enabled is not None and not isinstance(led_enabled, bool):
        raise ValueError("led_enabled must be a bool, got %r" % (led_enabled,))
    if display_enabled is not None and not isinstance(display_enabled, bool):
        raise ValueError("display_enabled must be a bool, got %r" % (display_enabled,))


def _validate_quiet_hours(quiet_hours_enabled: Any, quiet_hours_start: Any, quiet_hours_end: Any) -> None:
    """`quiet_hours_enabled`/`quiet_hours_start`/`quiet_hours_end`'s own
    validation, extracted from `save_device_config()` verbatim.
    """
    if quiet_hours_enabled is not None and not isinstance(quiet_hours_enabled, bool):
        raise ValueError("quiet_hours_enabled must be a bool, got %r" % (quiet_hours_enabled,))
    if quiet_hours_start is not None and not (isinstance(quiet_hours_start, str) and _HHMM_RE.match(quiet_hours_start)):
        raise ValueError("quiet_hours_start must be a 24-hour zero-padded HH:MM string, got %r" % (quiet_hours_start,))
    if quiet_hours_end is not None and not (isinstance(quiet_hours_end, str) and _HHMM_RE.match(quiet_hours_end)):
        raise ValueError("quiet_hours_end must be a 24-hour zero-padded HH:MM string, got %r" % (quiet_hours_end,))


def _validate_wake_interval(wake_interval_s: Any) -> None:
    """`wake_interval_s`'s own validation, extracted from
    `save_device_config()` verbatim.
    """
    if wake_interval_s is not None and wake_interval_s is not CLEAR_WAKE_INTERVAL and not (
        isinstance(wake_interval_s, int)
        and not isinstance(wake_interval_s, bool)
        and WAKE_INTERVAL_MIN_S <= wake_interval_s <= WAKE_INTERVAL_MAX_S
    ):
        raise ValueError(
            "wake_interval_s must be an int in [%d, %d], got %r"
            % (WAKE_INTERVAL_MIN_S, WAKE_INTERVAL_MAX_S, wake_interval_s)
        )


def _validate_redraw_interval(redraw_interval_s: Any, redraw_debug_until_s: Any = None) -> None:
    """`redraw_interval_s`'s own validation: `None` and
    `CLEAR_REDRAW_INTERVAL` pass; anything else must be one of the offered
    periods (floor and cap included), or the save is refused.
    """
    if redraw_interval_s is None or redraw_interval_s is CLEAR_REDRAW_INTERVAL:
        return
    if normalise_redraw_interval_s(redraw_interval_s) is None:
        raise ValueError(
            "redraw_interval_s must be one of %s seconds, got %r"
            % (", ".join(str(v) for v in redraw_policy.ALL_REDRAW_INTERVAL_CHOICES_S), redraw_interval_s)
        )
    if redraw_policy.is_debug_period(redraw_interval_s) and (
        redraw_policy.normalise_deadline_s(redraw_debug_until_s) is None
    ):
        raise ValueError("a debug redraw period needs a deadline, got %r" % (redraw_debug_until_s,))


def _merged_update_keys(current: dict[str, Any], update_mode: Any, update_accepted_version: Any) -> dict[str, Any]:
    """The update keys `save_device_config()` writes: `update_mode` only
    as "ask" (automatic is the absence of the key) and
    `update_accepted_version` only when one is stored, so a frame whose
    owner never touched either keeps its file bytes. `None` carries the
    stored value forward; `CLEAR_UPDATE_ACCEPTED` removes the version.
    """
    keys: dict[str, Any] = {}
    mode = update_mode if update_mode is not None else current["update_mode"]
    if mode == update_settings.UPDATE_MODE_ASK:
        keys["update_mode"] = mode
    if update_accepted_version is CLEAR_UPDATE_ACCEPTED:
        accepted = None
    elif update_accepted_version is not None:
        accepted = update_accepted_version
    else:
        accepted = current["update_accepted_version"]
    if accepted is not None:
        keys["update_accepted_version"] = accepted
    return keys


def _merged_wake_interval(current: dict[str, Any], wake_interval_s: Any) -> Any:
    if wake_interval_s is CLEAR_WAKE_INTERVAL:
        return None
    return wake_interval_s if wake_interval_s is not None else current["wake_interval_s"]


def _merged_config(
    current: dict[str, Any], theme: Any = None, theme_arriving: Any = None,
    calendar_theme_id: Any = None, tracked_runway: Any = None,
    led_enabled: Any = None, quiet_hours_enabled: Any = None, quiet_hours_start: Any = None,
    quiet_hours_end: Any = None, wake_interval_s: Any = None, display_enabled: Any = None,
    timezone: Any = None, detection: Any = None,
    layout: Any = None, update_mode: Any = None, update_accepted_version: Any = None,
    redraw_interval_s: Any = None, redraw_debug_until_s: Any = None,
) -> dict[str, Any]:
    """The dict `save_device_config()` writes (ten keys, plus `timezone`
    only when it differs from `DEFAULT_TIMEZONE` and `detection` only
    when set, `layout` only when it differs from the default, and the
    update keys and `redraw_interval_s` only when an owner set them, and
    `display_mode` only when the stored one is "photo"): every supplied
    (non-`None`) field wins, everything else carries `current`'s value
    forward. `theme_arriving`'s three-state contract (sentinel clears,
    non-None sets, None carries forward) is unchanged from before the
    split.
    """
    if theme_arriving is CLEAR_THEME_ARRIVING:
        new_theme_arriving = None
    elif theme_arriving is not None:
        new_theme_arriving = theme_arriving
    else:
        new_theme_arriving = current["theme_arriving"]
    new_timezone = timezone if timezone is not None else current["timezone"]
    merged = {
        "theme": theme if theme is not None else current["theme"],
        "theme_arriving": new_theme_arriving,
        "calendar_theme_id": calendar_theme_id if calendar_theme_id is not None else current["calendar_theme_id"],
        "tracked_runway": tracked_runway if tracked_runway is not None else current["tracked_runway"],
        "led_enabled": led_enabled if led_enabled is not None else current["led_enabled"],
        "quiet_hours_enabled": quiet_hours_enabled if quiet_hours_enabled is not None else current["quiet_hours_enabled"],
        "quiet_hours_start": quiet_hours_start if quiet_hours_start is not None else current["quiet_hours_start"],
        "quiet_hours_end": quiet_hours_end if quiet_hours_end is not None else current["quiet_hours_end"],
        "wake_interval_s": _merged_wake_interval(current, wake_interval_s),
        "display_enabled": display_enabled if display_enabled is not None else current["display_enabled"],
    }
    if new_timezone != DEFAULT_TIMEZONE:
        merged["timezone"] = new_timezone
    if detection is CLEAR_DETECTION:
        new_detection = None
    elif detection is not None:
        new_detection = normalise_detection(detection)
    else:
        new_detection = current["detection"]
    if new_detection is not None:
        merged["detection"] = new_detection
    new_layout = layout if layout is not None else current["layout"]
    if new_layout != screen_layouts.DEFAULT_LAYOUT_ID:
        merged["layout"] = new_layout
    merged.update(_merged_update_keys(current, update_mode, update_accepted_version))
    if redraw_interval_s is CLEAR_REDRAW_INTERVAL:
        new_redraw = None
    elif redraw_interval_s is not None:
        new_redraw = redraw_interval_s
    else:
        new_redraw = current["redraw_interval_s"]
    if new_redraw is not None:
        merged["redraw_interval_s"] = new_redraw
    new_deadline = _merged_debug_deadline(current, redraw_interval_s, redraw_debug_until_s)
    if new_redraw is not None and new_deadline is not None and redraw_policy.is_debug_period(new_redraw):
        merged["redraw_debug_until_s"] = new_deadline
    # No save sets the display mode; a stored "photo" is carried forward and
    # the default is left out, so no existing file gains a key.
    if current[DISPLAY_MODE_KEY] == DISPLAY_MODE_PHOTO:
        merged[DISPLAY_MODE_KEY] = DISPLAY_MODE_PHOTO
    return merged


def _merged_debug_deadline(current: dict[str, Any], redraw_interval_s: Any, supplied: Any) -> Any:
    """The debug deadline a save writes: the supplied one with a debug
    period, none with any other period or a clear, the stored one when the
    period is not touched. A normal choice therefore clears the deadline."""
    if redraw_interval_s is None:
        return current["redraw_debug_until_s"]
    if redraw_policy.is_debug_period(redraw_interval_s):
        return supplied
    return None


def save_device_config(
    state_dir: str, theme: Any = None, theme_arriving: Any = None, tracked_runway: Any = None,
    led_enabled: Any = None, quiet_hours_enabled: Any = None, quiet_hours_start: Any = None,
    quiet_hours_end: Any = None, wake_interval_s: Any = None, display_enabled: Any = None,
    calendar_theme_id: Any = None, timezone: Any = None,
    detection: Any = None, layout: Any = None,
    update_mode: Any = None, update_accepted_version: Any = None,
    redraw_interval_s: Any = None, redraw_debug_until_s: Any = None,
) -> None:
    """Validate and persist any subset of the device settings; `None`
    means "not supplied, carry the current on-disk value forward" for
    every field. An invalid non-None value raises `ValueError` naming the
    rejected value and the registry/bounds, before anything is written -
    a rejected write leaves any pre-existing file byte-identical. Each
    field's own gate lives in one of the `_validate_*()` helpers above,
    run in the same order they used to appear inline here.

    `timezone` is the IANA zone the quiet-hours window is evaluated in;
    it is stored only when it differs from `DEFAULT_TIMEZONE`, so saving
    the default removes the key and an unrelated save never adds one.

    `detection` is the airport-runway or position-radius selection
    object; like `timezone` it is written only when set, so a device that
    never chose one keeps its file bytes. Three states: `None` carries
    forward, `CLEAR_DETECTION` removes the key, an object sets it.

    `layout` is the screen layout id; like `timezone` it is written only
    when it differs from `screen_layouts.DEFAULT_LAYOUT_ID`, so a device
    that never chose one keeps its file bytes.

    `update_mode` is "auto" or "ask"; "auto" removes the key, so a frame
    on the default keeps its file bytes. `update_accepted_version` is the
    release tag an owner accepted: `None` carries forward,
    `CLEAR_UPDATE_ACCEPTED` removes the key, a tag sets it.

    `redraw_interval_s` is the period for which the flight picture is held,
    one of `redraw_policy.REDRAW_INTERVAL_CHOICES_S`; like `timezone` it is
    written only when set: `None` carries forward, `CLEAR_REDRAW_INTERVAL`
    removes the key, so a frame that never chose one keeps its file bytes.
    A debug period (`redraw_policy.DEBUG_REDRAW_INTERVAL_CHOICES_S`) must come
    with `redraw_debug_until_s`, the epoch second after which it is no longer
    honoured; choosing any other period or clearing it removes the deadline.

    `wake_interval_s` accepts `CLEAR_WAKE_INTERVAL` to store it as unset.

    `theme_arriving` has a three-state contract instead of two: `None`
    carries forward, `CLEAR_THEME_ARRIVING` (an identity-compared
    sentinel) clears the override to `None`, any other value must be a
    THEMES member. `calendar_theme_id` needs no sentinel - the empty
    string is itself a genuine "clear" value, distinct from `None`.

    The whole load-merge-write sequence runs under a module
    `threading.Lock` (same-process fast path) and then
    `atomic_io.exclusive_lock(<state_dir>/device_config.lock)`
    (cross-process), so two writers - two companion threads, or a second
    process - can never each read the same stale `current` and silently
    drop one another's field. A busy lock raises `atomic_io.LockBusy`, a
    `TimeoutError`/`OSError` subclass, which propagates exactly like the
    plain `OSError` a failed write already raised here, so an existing
    `except OSError` caller needs no change. Writes through
    `atomic_io.atomic_write`, which itself uses a unique per-call temp
    name and leaves no leftover file on failure.
    """
    _validate_theme_fields(theme, theme_arriving, calendar_theme_id)
    _validate_runway_and_flags(tracked_runway, led_enabled, display_enabled)
    _validate_quiet_hours(quiet_hours_enabled, quiet_hours_start, quiet_hours_end)
    _validate_wake_interval(wake_interval_s)
    _validate_timezone(timezone)
    _validate_detection(detection)
    _validate_layout(layout)
    _validate_update_settings(update_mode, update_accepted_version)
    _validate_redraw_interval(redraw_interval_s, redraw_debug_until_s)

    os.makedirs(state_dir, exist_ok=True)
    with _SAVE_LOCK:
        with atomic_io.exclusive_lock(
            os.path.join(state_dir, DEVICE_CONFIG_LOCK_FILENAME),
            DEVICE_CONFIG_LOCK_TIMEOUT_S,
        ):
            current = load_device_config(state_dir)
            new_config = _merged_config(
                current, theme=theme, theme_arriving=theme_arriving,
                calendar_theme_id=calendar_theme_id, tracked_runway=tracked_runway,
                led_enabled=led_enabled, quiet_hours_enabled=quiet_hours_enabled,
                quiet_hours_start=quiet_hours_start, quiet_hours_end=quiet_hours_end,
                wake_interval_s=wake_interval_s, display_enabled=display_enabled,
                timezone=timezone, detection=detection, layout=layout,
                update_mode=update_mode, update_accepted_version=update_accepted_version,
                redraw_interval_s=redraw_interval_s, redraw_debug_until_s=redraw_debug_until_s,
            )
            atomic_io.atomic_write(device_config_path(state_dir), json.dumps(new_config, indent=1))


def runway_tag_text(runway_id: str) -> str:
    return RUNWAYS[runway_id]["tag_text"]


def runway_empty_heading(runway_id: str) -> str:
    return RUNWAYS[runway_id]["empty_heading"]
