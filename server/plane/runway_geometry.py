# SPDX-License-Identifier: AGPL-3.0-only
"""Runway geometry over a geofence document: the runway ids and the
per-runway blocks the document carries, the runway centreline derived from
its two published thresholds, the corridor and pavement gate numbers, the
along- and cross-track position of a point and the deviation of a track
from the runway axis. Pure functions of the document and their arguments;
the one file read is `load_geofence()`.
"""
import json
import math
import os

DEFAULT_GEOFENCE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),  # server/
    "..", "adsb-test", "runway3.json",
)
DEFAULT_GEOFENCE = os.path.normpath(DEFAULT_GEOFENCE)

# Metres per degree of latitude. Longitude degrees are scaled by
# cos(latitude) at the runway's own latitude - accurate to well under a
# metre over a geofence a few km across.
_M_PER_DEG_LAT = 111320.0

# Value of a geofence document's "detection_mode" that selects the aircraft
# around a point instead of those on a runway.
POSITION_MODE = "position"

# Fallbacks used only when a geofence file carries no `corridor` block, so
# an older or hand-written geofence still gets the gate rather than
# silently reverting to bbox-only behaviour.
DEFAULT_CORRIDOR_HALF_WIDTH_M = 500.0
DEFAULT_CORRIDOR_EXTENSION_M = 2500.0
DEFAULT_AXIS_TOLERANCE_DEG = 30.0
# The on-ground pavement gate's half-width. Runway 3's own published
# paved half-width is 22.6m, the one committed on-ground fixture measures
# 31.1m cross-track, and off-runway ground traffic starts around 150m -
# so 75m sits inside a measured empty band.
DEFAULT_GROUND_HALF_WIDTH_M = 75.0

# The runway id used by every generalised function's default parameter,
# so pre-multi-runway callers (poll_loop.py, the CLI, existing tests) get
# exactly the same behaviour when they pass no runway_id at all.
DEFAULT_RUNWAY_ID = "3"


def load_geofence(path=None):
    with open(path or DEFAULT_GEOFENCE, "r") as f:
        return json.load(f)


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


def runway_block(geofence, runway_id=DEFAULT_RUNWAY_ID):
    """The `{"runway": ..., "corridor": ...}` block for `runway_id`.

    Returns `geofence["runways"][runway_id]` when the new-shape `runways`
    key is a dict and `runway_id` names one of its entries; otherwise
    falls back to a synthetic block built from the legacy flat
    `runway`/`corridor` keys.

    This fallback is security-relevant: an unrecognised or malformed
    `runway_id` must land on the default runway's geometry, never raise,
    and never widen a gate.
    """
    runways = geofence.get("runways")
    if isinstance(runways, dict) and isinstance(runways.get(runway_id), dict):
        return runways[runway_id]
    return {
        "runway": geofence.get("runway"),
        "corridor": geofence.get("corridor"),
    }


def runway_axis(geofence, runway_id=DEFAULT_RUNWAY_ID):
    """Derive the selected runway's centreline from its two published
    threshold coordinates.

    Returns a dict with the origin, the unit vector between thresholds in
    local metres, the centreline length, and the true bearing; or `None`
    when the resolved runway block carries no usable threshold pair, in
    which case the corridor/alignment gates are skipped and only the bbox
    applies.

    Reads the new two-element `thresholds` array first, falling back to
    the legacy `threshold_07`/`threshold_25` keys. An unrecognised
    `runway_id` resolves, via `runway_block()`, to the default runway's
    geometry rather than `None` or an exception.

    The bearing is TRUE, not magnetic: thresholds come from OurAirports'
    lat/lon columns, matching what ADS-B's own `track` field is measured
    against.
    """
    block = runway_block(geofence, runway_id=runway_id)
    runway = block.get("runway") if isinstance(block, dict) else None
    if not isinstance(runway, dict):
        return None
    thresholds = runway.get("thresholds")
    if isinstance(thresholds, list) and len(thresholds) == 2:
        start, end = thresholds[0], thresholds[1]
    else:
        start = runway.get("threshold_07")
        end = runway.get("threshold_25")
    if not isinstance(start, dict) or not isinstance(end, dict):
        return None
    try:
        lat0, lon0 = float(start["lat"]), float(start["lon"])
        lat1, lon1 = float(end["lat"]), float(end["lon"])
    except (KeyError, TypeError, ValueError):
        return None

    lon_scale = _M_PER_DEG_LAT * math.cos(math.radians((lat0 + lat1) / 2.0))
    dx = (lon1 - lon0) * lon_scale
    dy = (lat1 - lat0) * _M_PER_DEG_LAT
    length_m = math.hypot(dx, dy)
    if length_m <= 0:
        return None
    return {
        "lat0": lat0,
        "lon0": lon0,
        "lon_scale": lon_scale,
        "ux": dx / length_m,
        "uy": dy / length_m,
        "length_m": length_m,
        "bearing_deg": (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0,
    }


def corridor_params(geofence, runway_id=DEFAULT_RUNWAY_ID):
    """The corridor gate's four numbers for the selected runway, from
    `runway_block(geofence, runway_id)['corridor']` when present, else the
    module defaults. Non-numeric or non-positive entries fall back rather
    than raising - a malformed config must not be able to silently widen
    the gate to infinity.

    Returns `(half_width_m, extension_m, axis_tolerance_deg,
    ground_half_width_m)`. The first three describe the AIRBORNE
    corridor; the fourth is the on-ground pavement gate, used as both the
    lateral half-width and the along-track margin beyond each threshold.

    A per-runway `runways` block that omits `ground_half_width_m` falls
    through to the same `DEFAULT_GROUND_HALF_WIDTH_M` the legacy
    top-level block carries, so the pavement gate holds for every runway
    id by default; a per-runway block may override it once that runway's
    own pavement width is measured.
    """
    resolved = runway_block(geofence, runway_id=runway_id)
    block = resolved.get("corridor") if isinstance(resolved, dict) else None
    if not isinstance(block, dict):
        block = {}

    def _positive(key, default):
        value = block.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return default
        return float(value) if value > 0 else default

    return (
        _positive("half_width_m", DEFAULT_CORRIDOR_HALF_WIDTH_M),
        _positive("extension_m", DEFAULT_CORRIDOR_EXTENSION_M),
        _positive("axis_tolerance_deg", DEFAULT_AXIS_TOLERANCE_DEG),
        _positive("ground_half_width_m", DEFAULT_GROUND_HALF_WIDTH_M),
    )


def along_cross_track_m(lat, lon, geofence, axis=None, runway_id=DEFAULT_RUNWAY_ID):
    """Position relative to the selected runway's centreline, in metres.

    Returns (along_m, cross_m): along_m is distance from the first
    threshold measured along the first -> second threshold direction
    (negative = short of the first threshold, greater than the runway
    length = beyond the second); cross_m is the perpendicular offset,
    positive to the left of that direction. Returns (None, None) when the
    geofence has no usable runway axis for `runway_id`.
    """
    axis = axis or runway_axis(geofence, runway_id=runway_id)
    if axis is None:
        return (None, None)
    dx = (lon - axis["lon0"]) * axis["lon_scale"]
    dy = (lat - axis["lat0"]) * _M_PER_DEG_LAT
    along = dx * axis["ux"] + dy * axis["uy"]
    cross = -dx * axis["uy"] + dy * axis["ux"]
    return (along, cross)


def track_axis_deviation_deg(track, geofence, axis=None, runway_id=DEFAULT_RUNWAY_ID):
    """How far a true track over ground is from the selected runway's
    axis, in degrees, 0-90.

    Every runway is used in both directions (e.g. a landing on 25 vs. a
    departure on 07), so a track is compared against the centreline
    bearing AND its reciprocal, and the smaller deviation wins.

    Returns `None` when `track` is missing/non-numeric (`bool` rejected
    explicitly, since it is an `int` subclass) or when the geofence has
    no usable runway axis. `None` here does not mean "misaligned" - see
    `filter_in_geofence()`.
    """
    axis = axis or runway_axis(geofence, runway_id=runway_id)
    if axis is None:
        return None
    if isinstance(track, bool) or not isinstance(track, (int, float)):
        return None
    forward = abs((track - axis["bearing_deg"] + 180.0) % 360.0 - 180.0)
    reverse = abs((track - axis["bearing_deg"] - 180.0 + 180.0) % 360.0 - 180.0)
    return min(forward, reverse)
