# SPDX-License-Identifier: AGPL-3.0-only
"""Shared fixture-seeding and formatting helpers for the `companion/
test_status_pages*.py` test family: `server/history_db.py` writers, a
`server/state_store.py` seeding wrapper, a manual_resolutions.py seeding
wrapper, and rendered-markup helpers several parts of the family reuse.
Not a test module itself — `__test__ = False` keeps pytest from
collecting it directly.
"""
import re
from datetime import datetime, timedelta, timezone

import metrics_seed
import server.poll_cycle as poll_cycle
from server import history_db
from server.plane import manual_resolutions
import server.state_store as state_store
from companion_app_server import served_stylesheet
from companion_markup import css_rules, parse_html

__test__ = False


def iso(dt):
    return dt.isoformat(timespec="seconds")


def now():
    return datetime.now(timezone.utc)


def ago(seconds):
    return iso(now() - timedelta(seconds=seconds))


def ctx(state_dir, now_value=None):
    return {"state_dir": state_dir, "now": now_value or iso(now())}


def seed_device_health(state_dir, readings):
    """`readings`: an iterable of (ts, battery_mv) pairs."""
    with history_db.open_db(state_dir) as conn:
        for ts, battery_mv in readings:
            history_db.record_device_health(conn, ts, battery_mv=battery_mv)


def seed_meta(state_dir, **kv):
    with history_db.open_db(state_dir) as conn:
        for key, value in kv.items():
            history_db.set_meta(conn, key, value)
    seed_heartbeat(state_dir, kv)


def seed_heartbeat(state_dir, meta):
    """The frame meta keys the poll also writes into the server-level store
    (what the System view reads): the pipeline run, the detection and the
    source fault."""
    run = meta.get(history_db.META_LAST_PIPELINE_RUN)
    detection = meta.get(history_db.META_LAST_DETECTION)
    fault = meta.get(history_db.META_SOURCE_FAULT)
    if run is None and fault is not None:
        run = iso(now())
    if run is not None or detection is not None:
        metrics_seed.seed_heartbeat(
            poll_cycle._ledger_root_for(state_dir), state_dir, run=run, detection=detection,
            source_fault=None if fault is None else fault == "True")


def seed_runway_events(state_dir, events):
    """`events`: an iterable of kwarg dicts for record_runway_event()."""
    with history_db.open_db(state_dir) as conn:
        for fields in events:
            history_db.record_runway_event(conn, **fields)


def seed_server_events(root, events):
    """`seed_runway_events()`'s events, as the server-level store holds them
    (what the System view reads)."""
    metrics_seed.seed_events(root, events)


def seed_server_unresolved(root, registry):
    """`seed_unresolved_prefixes()`'s registry in the server-level store."""
    metrics_seed.seed_unresolved(root, registry)


def seed_unresolved_prefixes(state_dir, registry):
    state_store.save_poll_state(state_dir, {"unresolved_prefixes": registry})


def seed_manual_resolutions(state_dir, entries):
    """Seed `state_dir`'s manual-resolutions registry through the one
    sanctioned write path, `manual_resolutions.add_entry()` — never by
    writing a JSON literal. `entries` is an iterable of `(prefix,
    airline_name)` pairs, or `(prefix, airline_name, created_at)` triples
    when a fixture needs a pinned timestamp — passed straight through as
    `add_entry()`'s injectable `now`.

    Raises `AssertionError` naming the prefix and the returned code if
    `add_entry()` ever returns anything other than `ADD_OK`, so a fixture
    that would have seeded nothing fails loudly instead of producing a
    vacuously-passing check downstream.
    """
    for entry in entries:
        if len(entry) == 3:
            prefix, airline_name, created_at = entry
        else:
            prefix, airline_name = entry
            created_at = None
        code = manual_resolutions.add_entry(state_dir, prefix, airline_name, now=created_at)
        if code != manual_resolutions.ADD_OK:
            raise AssertionError(
                "seed_manual_resolutions: add_entry(%r, %r) returned %r, expected %r"
                % (prefix, airline_name, code, manual_resolutions.ADD_OK))


_DIV_TOKEN_RE = re.compile(r"<div\b[^>]*>|</div>")


def stat_tile_slices(rendered):
    """Every complete `<div class="stat-tile ...">...</div>` in
    `rendered`, in document order, each sliced on BALANCED div depth (a
    `.stat-tile` body may hold its own nested `<div>` wrappers, so a
    naive "up to the next `</div>`" slice would silently stop at the
    first nested close and read a partial tile).
    """
    slices = []
    for match in re.finditer(r'<div class="stat-tile[ "]', rendered):
        start = match.start()
        depth = 0
        for token in _DIV_TOKEN_RE.finditer(rendered, start):
            depth += 1 if token.group(0) != "</div>" else -1
            if depth == 0:
                slices.append(rendered[start:token.end()])
                break
        else:
            raise AssertionError("unbalanced .stat-tile markup at offset %d" % (start,))
    return slices


def health_row(rendered, row_id):
    """The parsed row element for one Health row (`connection`, `battery`,
    `flight-data`, `sources`, `identification`, `backup`), or raises
    LookupError when the page renders no such row."""
    return parse_html(rendered).select_one("#health-row-%s" % row_id)


def health_row_state(rendered, row_id):
    """The `data-state` of one Health row. A row is always open: it has no
    `<details>` or `<summary>` to carry an open state."""
    row = health_row(rendered, row_id)
    assert not row.select("details"), "a Health row is not collapsible"
    assert not row.select(".health-row__summary summary"), "a Health row head has no toggle"
    return row.attrs["data-state"]


def served_css_rules(server):
    """The rules of the stylesheet `server` (a running `companion/app.py`)
    actually serves — a thin wrapper over `css_rules(served_stylesheet(
    server))` for the later parts of this chain that assert on the
    served stylesheet structurally instead of reading it from disk.
    """
    return css_rules(served_stylesheet(server))


def strip_js_line_and_block_comments(js):
    """`js` with its `//` line comments and `/* */` block comments blanked
    out, leaving every string/template literal untouched — unlike
    `companion_markup.strip_js_comments_and_strings()`, which erases
    string literals too and is therefore unusable for a check that needs
    to find a quoted selector, attribute name or constant value inside a
    served script. Mirrors the legacy harness's own long-standing
    `_js_code_without_comments()` idiom (a check over served JS strips
    comments — never the strings the check is actually looking for —
    because a comment can quote the very token a check counts, while a
    string literal IS the token some checks count).
    """
    out = []
    i, n = 0, len(js)
    in_string = None
    while i < n:
        ch = js[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(js[i + 1])
                i += 2
                continue
            if ch == in_string:
                in_string = None
            i += 1
            continue
        two = js[i:i + 2]
        if two == "/*":
            end = js.find("*/", i + 2)
            end = len(js) if end == -1 else end + 2
            out.append(" ")
            i = end
            continue
        if two == "//":
            end = js.find("\n", i)
            end = len(js) if end == -1 else end
            out.append(" ")
            i = end
            continue
        if ch in ("\"", "'", "`"):
            in_string = ch
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)
