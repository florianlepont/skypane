# SPDX-License-Identifier: AGPL-3.0-only
"""Runway geometry over a geofence document: the runway ids and the
per-runway blocks the document carries, the runway centreline derived from
its two published thresholds, the corridor and pavement gate numbers, the
along- and cross-track position of a point and the deviation of a track
from the runway axis. Pure functions of the document and their arguments;
the one file read is `load_geofence()`.
"""

# Value of a geofence document's "detection_mode" that selects the aircraft
# around a point instead of those on a runway.
POSITION_MODE = "position"

# The runway id used by every generalised function's default parameter,
# so pre-multi-runway callers (poll_loop.py, the CLI, existing tests) get
# exactly the same behaviour when they pass no runway_id at all.
DEFAULT_RUNWAY_ID = "3"


def runway_ids(geofence):
    """The set of runway ids selectable via `--runway` / `runway_id=...`,
    read from the geofence file's own `runways` keys. Never raises: an
    older or hand-written geofence carrying no `runways` key (or an empty
    one) degrades to the single default id, `DEFAULT_RUNWAY_ID`.
    """
    runways = geofence.get("runways")
    if isinstance(runways, dict) and len(runways) > 0:
        return tuple(runways.keys())
    return (DEFAULT_RUNWAY_ID,)


def _effective_runway_id(geofence, runway_id):
    """The runway id `runway_block()` actually resolves `runway_id` to:
    `runway_id` itself when it names a real entry in `geofence["runways"]`,
    else `DEFAULT_RUNWAY_ID`. Shared by `runway_block()` and
    `select_aircraft_for_runway()`, which needs to report which runway a
    selection was actually gated on rather than the (possibly
    unrecognised) id it was asked for.
    """
    if geofence.get("detection_mode") == POSITION_MODE:
        return runway_id
    runways = geofence.get("runways")
    if isinstance(runways, dict) and isinstance(runways.get(runway_id), dict):
        return runway_id
    return DEFAULT_RUNWAY_ID
