# SPDX-License-Identifier: AGPL-3.0-only
"""The unrecognised-ICAO-prefix recorder: which three-letter callsign
prefixes no table could name, how often each was seen, and the bounded
registry that keeps them. Observability only: it never changes what the
renderer sees.
"""
from datetime import datetime, timezone

from server.plane.airline_prefixes import _AIRLINE_PREFIX_SHAPE_RE, airline_from_callsign, normalise_callsign

# --- Unrecognized-ICAO-prefix recorder --------------------------------------
#
# `resolve_route()`'s `"miss"` outcome means neither adsbdb, the static
# table, nor the manual registry resolved a shape-valid callsign's
# prefix. This section is observability only: it does not change
# `resolve_route()`'s contract or anything the renderer sees.
#
# `count` increments once per poll cycle the prefix is seen, not once
# per distinct flight — an aircraft held on the runway across ten cycles
# reads as ten. This must never be presented as a flight count.
#
# The remediation for a prefix that shows up here is to live-verify it
# against adsbdb and add a row to `_ICAO_AIRLINE_PREFIXES`. Never guess
# an airline name from the three letters alone.

# Bounds the registry's entry count so a spoofed or buggy callsign field
# cannot grow poll_state.json without limit — sized like the 300-entry
# enrichment_cache this file already tolerates.
UNRESOLVED_PREFIX_MAX_ENTRIES = 200

# Bounds the stored example callsign's length. Real ICAO callsigns are at
# most eight characters, but the shape regexes above impose no length
# limit, and ADS-B callsign fields are unauthenticated and spoofable.
UNRESOLVED_EXAMPLE_MAX_LEN = 16


def note_unresolved_prefix(callsign, registry, now=None, manual_registry=None):
    """Record `callsign`'s 3-letter ICAO prefix in `registry` as an
    unrecognized carrier, or return `None` without recording anything.

    Records only when `callsign` passes `_AIRLINE_PREFIX_SHAPE_RE` AND
    `airline_from_callsign(callsign, manual_registry)` returns `None` —
    both derived from that single call, so this function can never drift
    from `airline_from_callsign()`'s resolve/`None` verdict as either
    backing table grows. `clear_resolved_unresolved_prefix()` (this
    function's structural inverse) is gated on the identical call, with
    the identical `manual_registry`, so the two can never disagree.

    `registry` is a plain, JSON-serialisable dict
    (`poll_state.json`'s `unresolved_prefixes` key) mapping a prefix to
    `{"count", "first_seen", "last_seen", "example_callsign"}`. A first
    sighting sets `count=1` and both timestamps to `now`; a later
    sighting increments `count`, updates `last_seen`/`example_callsign`,
    and leaves `first_seen` untouched.

    `now` defaults to a UTC ISO-8601 string computed inside the
    function, but stays injectable. `manual_registry` is the registry the
    caller loaded once this cycle via
    `manual_resolutions.load_manual_resolutions(state_dir)`; `None` means
    the empty registry. `example_callsign` is truncated to
    `UNRESOLVED_EXAMPLE_MAX_LEN`. A pre-existing entry that is not a
    well-shaped dict is rebuilt fresh rather than trusted. Never raises.
    """
    if not isinstance(registry, dict):
        return None
    normalised = normalise_callsign(callsign)
    if normalised is None:
        return None
    if not _AIRLINE_PREFIX_SHAPE_RE.match(normalised):
        return None
    if airline_from_callsign(callsign, manual_registry) is not None:
        return None

    prefix = normalised[:3]
    if now is None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    example = normalised[:UNRESOLVED_EXAMPLE_MAX_LEN]

    entry = registry.get(prefix)
    if not isinstance(entry, dict) or not isinstance(entry.get("count"), int):
        registry[prefix] = {
            "count": 1,
            "first_seen": now,
            "last_seen": now,
            "example_callsign": example,
        }
    else:
        entry["count"] = entry["count"] + 1
        entry["last_seen"] = now
        entry["example_callsign"] = example

    return prefix


def clear_resolved_unresolved_prefix(callsign, registry, manual_registry=None):
    """Remove `callsign`'s 3-letter ICAO prefix from `registry` if
    present AND now resolves, returning the removed prefix; otherwise
    `None`, leaving `registry` untouched. Never raises.

    `note_unresolved_prefix()` already stops recording a prefix once it
    resolves, but nothing removed an entry that predates the resolution
    — without this function a resolved prefix would keep showing up in
    the gap report as a phantom, permanently stale entry. Written as that
    function's structural inverse, with the identical gate order (and the
    same `manual_registry`), so the two can never drift apart.

    The resolution test is `airline_from_callsign(callsign,
    manual_registry)` — a hit in either table — deliberately never a
    `resolve_route()` source value: the source describes only this
    cycle's specific adsbdb outcome (adsbdb wins by construction there),
    not whether the prefix as a whole is now resolvable. `manual_registry`
    is the registry the caller loaded once this cycle via
    `manual_resolutions.load_manual_resolutions(state_dir)`; `None` means
    the empty registry.

    Must run, in the caller (`server/poll_loop.py`'s `run_once()`),
    before `trim_unresolved_prefixes()` and the `unresolved_prefixes`
    write-back, so a newly-resolved prefix is removed the same cycle it
    stops mattering. Calling this twice for the same callsign is safe —
    the second call finds the prefix already absent.
    """
    if not isinstance(registry, dict):
        return None
    normalised = normalise_callsign(callsign)
    if normalised is None:
        return None
    if not _AIRLINE_PREFIX_SHAPE_RE.match(normalised):
        return None
    prefix = normalised[:3]
    if prefix not in registry:
        return None
    if airline_from_callsign(callsign, manual_registry) is None:
        return None
    del registry[prefix]
    return prefix


def _unresolved_prefix_sort_key(item):
    """Sort key used by `trim_unresolved_prefixes()` to find the weakest
    (most evictable) entry: lowest `count` first, then oldest `last_seen`,
    then lexicographically smallest prefix. A malformed entry (not a dict,
    or a non-string/missing `last_seen`) sorts as the weakest possible
    candidate rather than raising.
    """
    prefix, entry = item
    if not isinstance(entry, dict):
        return (-1, "", prefix)
    count = entry.get("count")
    if not isinstance(count, int):
        count = -1
    last_seen = entry.get("last_seen")
    if not isinstance(last_seen, str):
        last_seen = ""
    return (count, last_seen, prefix)


def trim_unresolved_prefixes(registry, max_entries=UNRESOLVED_PREFIX_MAX_ENTRIES):
    """Bound `registry` to at most `max_entries` by evicting the weakest
    entry — lowest `count`, then oldest `last_seen`, then
    lexicographically smallest prefix — one at a time.

    Deliberately not insertion-order eviction: the oldest entry here is
    the longest-standing coverage gap, the most valuable row in this
    registry, and a recurring prefix must outrank one-off arrivals.
    Insertion-order eviction would let a burst of spoofed or one-off
    prefixes push out the finding this registry exists to surface.
    Tolerates malformed entries. Does nothing for a non-dict `registry`.
    """
    if not isinstance(registry, dict):
        return
    while len(registry) > max_entries:
        weakest_prefix, _weakest_entry = min(registry.items(), key=_unresolved_prefix_sort_key)
        registry.pop(weakest_prefix, None)
