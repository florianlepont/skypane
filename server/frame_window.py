# SPDX-License-Identifier: AGPL-3.0-only
"""The part of a panel one frame's mat leaves visible, from four margins.

A frame stores how many pixels its own mat hides on each side. This module is
pure (no database, no I/O): it validates a set of margins against a hardware
type, turns (type, margins) into the profile that is actually drawn, and
reads and writes the compact stored form.
"""
from __future__ import annotations

import dataclasses
import json
from typing import NamedTuple

from server import hardware


class Margins(NamedTuple):
    """Hidden pixels on each side of the panel."""

    left: int
    top: int
    right: int
    bottom: int


MAX_MARGIN = 200

REASON_RANGE = "range"
REASON_WINDOW_TOO_SMALL = "window_too_small"
REASON_OUTSIDE_PANEL = "outside_panel"
REASON_NOT_LANDSCAPE = "not_landscape"

FIELD_WINDOW = "window"

_STORED_KEYS = ("l", "t", "r", "b")


def takes_window(profile: hardware.HardwareProfile) -> bool:
    """True when the type's screens can be drawn inside a window.

    Only the landscape family can: the portrait renderer refuses a window.
    """
    return profile.layout_family == hardware.LAYOUT_LANDSCAPE


def window_of(profile: hardware.HardwareProfile, margins: Margins) -> hardware.VisibleWindow:
    """The window the margins leave on `profile`'s panel (no checks)."""
    return hardware.VisibleWindow(
        x=margins.left,
        y=margins.top,
        width=profile.width - margins.left - margins.right,
        height=profile.height - margins.top - margins.bottom,
    )


def default_margins(profile: hardware.HardwareProfile) -> Margins | None:
    """The margins that reproduce the type's own window, or None for a type
    that draws on the whole panel."""
    window = profile.visible_window
    if window is None:
        return None
    return Margins(
        left=window.x,
        top=window.y,
        right=profile.width - window.x - window.width,
        bottom=profile.height - window.y - window.height,
    )


def _is_plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _range_problems(margins: Margins) -> list[tuple[str, str]]:
    problems: list[tuple[str, str]] = []
    for name, value in zip(Margins._fields, margins):
        if not _is_plain_int(value) or not 0 <= value <= MAX_MARGIN:
            problems.append((name, REASON_RANGE))
    return problems


def validate(
    profile: hardware.HardwareProfile, margins: Margins
) -> list[tuple[str, str]]:
    """The refusals for `margins` on `profile`, as (field, reason code) pairs.

    Empty when the margins are valid. Each margin is an integer from 0 to
    MAX_MARGIN; the window keeps at least half of the panel's width and of its
    height and lies inside the panel; the type must draw in a window at all.
    All four margins at 0 is valid: the window is the whole panel.
    """
    if not takes_window(profile):
        return [(FIELD_WINDOW, REASON_NOT_LANDSCAPE)]
    problems = _range_problems(margins)
    if problems:
        return problems
    window = window_of(profile, margins)
    candidate = dataclasses.replace(profile, visible_window=window)
    if hardware.window_problems(candidate):
        return [(FIELD_WINDOW, REASON_OUTSIDE_PANEL)]
    if window.width * 2 < profile.width or window.height * 2 < profile.height:
        return [(FIELD_WINDOW, REASON_WINDOW_TOO_SMALL)]
    return []


def resolve_profile(
    profile: hardware.HardwareProfile, margins: Margins | None
) -> hardware.HardwareProfile:
    """The profile to draw a frame with.

    The type's own profile object comes back unchanged when the frame has no
    margins, when the type takes no window, or when the margins fail
    validation; otherwise a copy of it with the frame's window. Never raises.
    """
    if margins is None:
        return profile
    try:
        checked = Margins(*margins)
        if validate(profile, checked):
            return profile
        return dataclasses.replace(profile, visible_window=window_of(profile, checked))
    except (TypeError, ValueError):
        return profile


def dump_margins(margins: Margins) -> str:
    """The stored text of validated margins: a compact JSON object."""
    return json.dumps(
        dict(zip(_STORED_KEYS, margins)), separators=(",", ":"), sort_keys=True)


def parse_stored(text: object) -> Margins | None:
    """The margins a stored text holds, or None for anything but the exact
    stored shape (an object with four integer keys, each 0 to MAX_MARGIN)."""
    if not isinstance(text, str):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or set(data) != set(_STORED_KEYS):
        return None
    values = [data[key] for key in _STORED_KEYS]
    margins = Margins(*values)
    if _range_problems(margins):
        return None
    return margins
