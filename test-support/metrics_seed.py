# SPDX-License-Identifier: AGPL-3.0-only
"""Seed the server-level metrics store (`metrics.db`) the way the poll fills
it, for tests of what the Console System view reads from it."""
import server.metrics_store as metrics_store


def seed_events(root, events):
    """`events`: kwarg dicts shaped like `history_db.record_runway_event()`'s;
    only `ts`, `route_source`, `route_directory` and `corroborated` count."""
    for fields in events:
        metrics_store.record_cycle(root, fields["ts"], identification={
            "route_source": fields.get("route_source"),
            "route_directory": fields.get("route_directory"),
            "corroborated": fields.get("corroborated")})


def seed_lookups(root, ts, lookups):
    """`lookups`: `(directory, outcome)` pairs requested at `ts`."""
    metrics_store.record_cycle(root, ts, lookups=list(lookups))


def seed_unresolved(root, registry):
    """`registry`: `{prefix: {"count", "first_seen", "last_seen",
    "example_callsign"}}`, the shape of a frame's poll state."""
    conn = metrics_store.connect(root)
    try:
        for prefix, entry in registry.items():
            conn.execute(
                "INSERT OR REPLACE INTO unresolved_prefixes "
                "(prefix, count, first_seen, last_seen, example_callsign) VALUES (?, ?, ?, ?, ?)",
                (prefix, entry["count"], entry["first_seen"], entry["last_seen"],
                 entry.get("example_callsign", "")))
    finally:
        conn.close()


def seed_heartbeat(root, frame_dir, run=None, detection=None, source_fault=None):
    """A frame's heartbeat as the poll writes it: its newest cycle at `run`,
    its newest detection at `detection`, and whether its latest cycle saw
    every position source fail. Each argument left None writes nothing."""
    key = metrics_store.frame_key(frame_dir)
    if detection is not None:
        metrics_store.record_cycle(root, detection, frame=key, detected=True)
    if run is not None:
        metrics_store.record_cycle(root, run, frame=key, source_fault=bool(source_fault))
    elif source_fault is not None:
        raise ValueError("a source fault needs the run it was seen in")
