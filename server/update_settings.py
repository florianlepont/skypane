# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's own update settings: how it takes a promoted release and which
version its owner accepted.

The settings live in the frame's `device_config.json`; `server.device_config`
imports this module to normalise them on load and to validate them on save,
so this module is a leaf and must never import `server.device_config`.
It owns the value rules only: the mode vocabulary, the accepted-version
shape and the read-only view the device server consults on each poll.

The mode is stored only as "ask". Automatic is the absence of the key, so a
frame that never had an owner act on it keeps the exact bytes of its file.
Every normaliser is total: it never raises, whatever a file holds.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from server import device_policy
from server.firmware import versions

UPDATE_MODE_AUTO = "auto"
UPDATE_MODE_ASK = "ask"
UPDATE_MODES = (UPDATE_MODE_AUTO, UPDATE_MODE_ASK)


def normalise_update_mode(value: object) -> str:
    """"auto" for an absent value or "auto", "ask" for "ask". Any other
    value reads as "ask": a value this release does not understand must
    never install anything without the owner's accept.
    """
    if value is None or value == UPDATE_MODE_AUTO:
        return UPDATE_MODE_AUTO
    return UPDATE_MODE_ASK


def normalise_accepted_version(value: object) -> str | None:
    """`value` when it is a release tag the firmware could report (the
    release pattern, at most the firmware version field's length), else
    None. Shape only: whether that release exists is the registry's
    question.
    """
    if (
        isinstance(value, str)
        and len(value) <= versions.VERSION_MAX_LEN
        and versions.VERSION_RE.match(value)
    ):
        return value
    return None


@dataclass(frozen=True)
class OfferSettings:
    """What the offer decision needs to know about one frame."""

    mode: str
    accepted_version: str | None
    in_quiet_hours: bool


def offer_settings(cfg: Mapping[str, Any], now_epoch: float) -> OfferSettings:
    """The offer-relevant view of a frame's config. Normalises every value
    itself, so it accepts a loaded config as well as a raw parsed file.
    `in_quiet_hours` uses the frame's own quiet-hours window and zone; a
    hostile clock value reads as not in quiet hours.
    """
    remaining, _end = device_policy.quiet_hours_status(dict(cfg), now_epoch)
    return OfferSettings(
        mode=normalise_update_mode(cfg.get("update_mode")),
        accepted_version=normalise_accepted_version(cfg.get("update_accepted_version")),
        in_quiet_hours=remaining is not None,
    )
