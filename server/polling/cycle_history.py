# SPDX-License-Identifier: AGPL-3.0-only
"""What one poll cycle records into `history.db` and the gallery: the
runway-event transition check, the accessory writes that each run in their
own savepoint, the one history transaction of a cycle, and the PNG gallery
of rendered panels. Nothing here runs a cycle step or reads a clock; the
cycle steps in `server/poll_cycle.py` call these functions with everything
they need.
"""
from __future__ import annotations

from typing import Any

# A JSON object read from or written to poll_state.json or a provider response.
_Record = dict[str, Any]


def _should_record_event(
    flight: object, confirmed_state: str | None, poll_state: _Record,
) -> bool:
    """True only on a real transition - hex, confirmed state, or
    corroboration differs from what `poll_state["last_recorded_*"]` last
    saw - never on an unchanged repeat detection (writing a row every
    30s cycle would produce ~a million rows/year for no new information).
    """
    last_hex = poll_state.get("last_recorded_hex")
    last_confirmed = poll_state.get("last_recorded_confirmed_state")
    last_corroborated = poll_state.get("last_recorded_corroborated")
    hex_ = flight.get("hex") if isinstance(flight, dict) else None
    corroborated = flight.get("corroborated") if isinstance(flight, dict) else None
    return hex_ != last_hex or confirmed_state != last_confirmed or corroborated != last_corroborated
