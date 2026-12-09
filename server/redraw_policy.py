# SPDX-License-Identifier: AGPL-3.0-only
"""Rules of the saved redraw period.

A frame keeps waking at its wake interval (how often it checks). A redraw
period makes the poll cycle keep the same flight picture until that period has
passed since the last flight-path change; the frame's hash-skip then leaves the
panel alone at every check in between. A frame with no saved period uses the
default one (15 minutes): there is no "off".

Pure and stdlib only: it decides, the poll cycle acts. Quiet hours, display
off, battery-critical and the hold and status screens never consult it.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

# A period shorter than this is not a lever worth offering.
REDRAW_INTERVAL_MIN_S = 300
# Twelve hours: beyond that a frame would show a plane from another half-day.
REDRAW_INTERVAL_MAX_S = 12 * 3600
# The values the setting accepts: 15 min, 30 min, 1 h, 2 h, 3 h, 6 h, 12 h.
# The absence of the key means the default below, not "off".
REDRAW_INTERVAL_CHOICES_S: tuple[int, ...] = (900, 1800, 3600, 7200, 10800, 21600, 43200)

# The period of a frame with nothing saved (and the one a reset restores).
DEFAULT_REDRAW_INTERVAL_S = 900

# poll_state.json key holding the signature of the render inputs at the last
# flight-path panel change; present only while a period is active.
SETTINGS_SIGNATURE_KEY = "redraw_settings_signature"

# device_config keys whose value changes what the flight picture looks like.
# Quiet hours, display on/off, update settings, the LED and the wake interval
# are not drawn here: the first two are hold screens with their own triggers.
RENDER_INPUT_KEYS: tuple[str, ...] = (
    "theme", "theme_arriving", "calendar_theme_id", "tracked_runway",
    "timezone", "detection", "layout",
)


def normalise_period_s(value: object) -> int | None:
    """`value` when it is one of the offered periods, else None. A bool, a
    float, a string or any other type is not a period (`True == 1` and
    `900.0 == 900` would otherwise slip through).
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value in REDRAW_INTERVAL_CHOICES_S:
        return value
    return None


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def effective_period_s(saved_period_s: object) -> int:
    """The period in force for a saved value: a listed period, else the default."""
    period = normalise_period_s(saved_period_s)
    return DEFAULT_REDRAW_INTERVAL_S if period is None else period


def active_period_s(saved_period_s: object, check_interval_s: object) -> int | None:
    """The period in force for a frame, or None when the frame behaves as
    without a period: the frame's check interval unknown, or a period not
    longer than the check interval (the picture can change at every check
    anyway). A missing saved period is the default one.
    """
    period = effective_period_s(saved_period_s)
    if not _is_positive_int(check_interval_s):
        return None
    if not isinstance(check_interval_s, int) or period <= check_interval_s:
        return None
    return period


def render_inputs(device_cfg: Mapping[str, Any], extras: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The values that decide how the flight picture is drawn: the render
    keys of a device configuration plus any `extras` (for example the owner's
    display rules), as plain data.
    """
    inputs: dict[str, Any] = {key: device_cfg.get(key) for key in RENDER_INPUT_KEYS}
    if extras:
        inputs["extras"] = dict(extras)
    return inputs


def settings_signature(device_cfg: Mapping[str, Any], extras: Mapping[str, Any] | None = None) -> str:
    """A stable hash of the render inputs: equal inputs give an equal
    signature whatever the key order, and a drawn setting that changes gives
    a different one.
    """
    text = json.dumps(render_inputs(device_cfg, extras), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def settings_changed(stored_signature: object, current_signature: str) -> bool:
    """Whether the render inputs differ from the ones at the last redraw. A
    missing or foreign stored value counts as changed: one extra redraw is
    the safe direction, a settings change never waits for the period.
    """
    return not (isinstance(stored_signature, str) and stored_signature == current_signature)


def _seen_at(entry: Mapping[str, Any], key: str) -> float | None:
    value = entry.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def pending_age_s(entry: Mapping[str, Any], now: float, period_active: bool) -> float:
    """How old a queued detection is, for the staleness bound. Normally from
    its first sighting. While a period holds the picture, a plane that is
    still being detected is the freshest one however long it has been queued,
    so it ages from its last sighting: the period ending must not discard the
    aircraft that is overhead right now.
    """
    first = _seen_at(entry, "first_seen")
    last = _seen_at(entry, "last_seen")
    if period_active and last is not None:
        return now - last
    return now - (first if first is not None else now)
