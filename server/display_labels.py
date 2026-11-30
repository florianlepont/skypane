# SPDX-License-Identifier: AGPL-3.0-only
"""Image tag and empty-screen heading text for a runway display id.

A display id is one of: a catalogue runway id of `device_config.RUNWAYS`, an
airport and runway designator ("LFPG:08L/26R"), a position id
("position:<km>") or the no-location id. The render style module and the
detection module both need this text; it lives here so that the device-facing
process, which draws the pairing screens, does not load the detection or the
ADS-B provider code to get it.

Pure: no clock, no network, no file access.
"""

from __future__ import annotations

from server import airports, device_config

# Runway the helpers fall back to for an id they cannot resolve.
_FALLBACK_ID = "3"

POSITION_ID_PREFIX = "position:"
NO_LOCATION_DISPLAY_ID = "position:none"
NO_LOCATION_TAG_TEXT = "SET A LOCATION"
NO_LOCATION_HEADING = "Set a location"


def _position_km(display_id: str) -> int | None:
    if not display_id.startswith(POSITION_ID_PREFIX):
        return None
    text = display_id[len(POSITION_ID_PREFIX):]
    return int(text) if text.isdigit() else None


def _split_display_id(display_id: str) -> tuple[airports.Airport, airports.Runway] | None:
    icao, sep, designator = display_id.partition(":")
    if not sep:
        return None
    airport = airports.find_airport(icao)
    runway = airports.find_runway(icao, designator)
    if airport is None or runway is None:
        return None
    return airport, runway


def tag_text(display_id: str) -> str:
    """Image tag for a runway display id; unknown ids use the default runway."""
    if display_id == NO_LOCATION_DISPLAY_ID:
        return NO_LOCATION_TAG_TEXT
    if display_id in device_config.RUNWAYS:
        return str(device_config.RUNWAYS[display_id]["tag_text"])
    km = _position_km(display_id)
    if km is not None:
        return "NEARBY · %d KM" % km
    found = _split_display_id(display_id)
    if found is None:
        return str(device_config.RUNWAYS[_FALLBACK_ID]["tag_text"])
    airport, runway = found
    return "%s · %s" % (airport.iata or airport.icao, runway.designator)


def empty_heading(display_id: str) -> str:
    """Heading of the empty screen for a runway display id."""
    if display_id == NO_LOCATION_DISPLAY_ID:
        return NO_LOCATION_HEADING
    if display_id in device_config.RUNWAYS:
        return str(device_config.RUNWAYS[display_id]["empty_heading"])
    km = _position_km(display_id)
    if km is not None:
        return "Watching Within %d km" % km
    found = _split_display_id(display_id)
    if found is None:
        return str(device_config.RUNWAYS[_FALLBACK_ID]["empty_heading"])
    return "Watching Runway %s" % found[1].designator
