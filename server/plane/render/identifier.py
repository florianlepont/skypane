# SPDX-License-Identifier: AGPL-3.0-only
"""The flight identifier a frame shows in its flight-number slot.

One rule for every layout and both panel sizes, in this order:

1. the IATA flight number from the route lookup (`route["callsign_iata"]`);
2. else the aircraft registration the ADS-B feed reported (e.g. F-HNCO);
3. else the ICAO callsign the ADS-B feed reported (e.g. AFR12AB).

`None` when none of the three is usable. Pure: reads dicts that are already
in memory, never makes a network call.
"""
from typing import Optional


def _clean(value: object) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _field(record: object, key: str) -> Optional[str]:
    if not isinstance(record, dict):
        return None
    try:
        return _clean(record.get(key))
    except Exception:
        return None


def flight_identifier(flight: object, route: object) -> Optional[str]:
    """The text for the flight-number slot, or `None` when nothing is known."""
    return (_field(route, "callsign_iata")
            or _field(flight, "registration")
            or _field(flight, "callsign"))
