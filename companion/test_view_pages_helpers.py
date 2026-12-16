# SPDX-License-Identifier: AGPL-3.0-only
"""Shared seeding/render helpers for the `companion/test_view_pages*.py`
test family. Not a test module itself — `__test__ = False` keeps pytest
from ever collecting it directly.

Tests get a real `companion/app.py` server (when they need one at all)
from `companion/conftest.py`'s `app_server` / `module_app_server_factory`
fixtures.
"""
import os
import re

from server import history_db
from server.plane import render as panel_render

__test__ = False


def seed_runway_events(state_dir, events):
    """`events`: an iterable of kwarg dicts for
    `server.history_db.record_runway_event()`."""
    with history_db.open_db(state_dir) as conn:
        for fields in events:
            history_db.record_runway_event(conn, **fields)


def seed_shown_runway_events(state_dir, events):
    """`seed_runway_events()` for flights the frame drew: each event stores
    the name of an archived render written ten seconds before it (see
    `flight_card_gallery_name`), as Home lists only those flights."""
    events = [dict(fields, gallery_name=flight_card_gallery_name(fields["ts"]))
              for fields in events]
    seed_runway_events(state_dir, events)
    seed_gallery(state_dir, [fields["gallery_name"] for fields in events])


# A Flights fixture covering every phone-card variant: a resolved airline
# with artwork, one with no artwork file, an unresolved airline, an
# arrival, and a long operator name with no route, over two Paris days.
# (callsign, airline, origin, destination, state, ts)
FLIGHT_CARD_FLIGHTS = (
    ("TVF72YL", "Transavia France", "ORY", "KEF", "departing", "2026-09-03T20:55:00+00:00"),
    ("SMR42", "Totally Unknown Air", "ORY", "TFS", "departing", "2026-09-03T20:31:00+00:00"),
    ("OBS412", None, "ORY", "OPO", "departing", "2026-09-03T19:48:00+00:00"),
    ("AFR6152", "Air France", "NCE", "ORY", "arriving", "2026-09-02T21:12:00+00:00"),
    ("XYZ9", "Some Very Long Charter Operator Name Limited", None, None, "departing",
     "2026-09-02T20:00:00+00:00"),
)


def flight_card_gallery_name(ts):
    """The archived render of the flight stamped `ts`: ten seconds earlier,
    inside the page's match window, as the poll cycle that records a flight
    archives the render showing it."""
    from datetime import datetime, timedelta
    stamp = datetime.fromisoformat(ts) - timedelta(seconds=10)
    return stamp.isoformat().replace(":", "-") + ".png"


def seed_flight_card_variety(state_dir, with_gallery=True):
    """Seed `FLIGHT_CARD_FLIGHTS` and, when `with_gallery`, one archived
    render per flight (see `flight_card_gallery_name`), so every flight can
    open its own picture."""
    seed_runway_events(state_dir, [
        {"ts": ts, "hex": "4b%04x" % index, "callsign": callsign, "airline": airline,
         "origin": origin, "destination": destination, "confirmed_state": state}
        for index, (callsign, airline, origin, destination, state, ts)
        in enumerate(FLIGHT_CARD_FLIGHTS)
    ])
    if with_gallery:
        from PIL import Image
        gallery = os.path.join(str(state_dir), "gallery")
        os.makedirs(gallery, exist_ok=True)
        for flight in FLIGHT_CARD_FLIGHTS:
            Image.new("RGB", (60, 80), "white").save(
                os.path.join(gallery, flight_card_gallery_name(flight[5])), format="PNG")


# The repeated pass Home folds away: FLIGHT_CARD_FLIGHTS' first flight
# stored a second time 30 s earlier (same hex, callsign, route and
# direction), as the poll loop does when the corroboration flag changes.
HOME_DUPLICATE_TS = "2026-09-03T20:54:30+00:00"


def seed_home_tile_variety(state_dir):
    """`FLIGHT_CARD_FLIGHTS` with one archived render each (Home lists only
    the flights the frame drew) plus the duplicate of its first flight at
    `HOME_DUPLICATE_TS`."""
    seed_flight_card_variety(state_dir)
    callsign, airline, origin, destination, state, _ = FLIGHT_CARD_FLIGHTS[0]
    seed_runway_events(state_dir, [{
        "ts": HOME_DUPLICATE_TS, "hex": "4b%04x" % 0, "callsign": callsign,
        "airline": airline, "origin": origin, "destination": destination,
        "confirmed_state": state, "corroborated": None}])


def history_ctx(state_dir, now=None, gallery_entries=None, history_query=None,
                history_more=None):
    """The `ctx` dict `companion.pages.history_page.render()` expects,
    mirroring `companion/app.py`'s own ctx keys exactly. `history_query`
    is the raw `{q, kind, sort}` mapping, `history_more` the raw `?more=`."""
    return {
        "state_dir": str(state_dir),
        "now": now or history_db.utc_now_iso(),
        "gallery_entries": gallery_entries or [],
        "history_query": history_query,
        "history_more": history_more,
    }


def row_block(rendered, tag, group_index):
    """The `<tag ... data-filter-group="<group_index>">` element from a
    rendered Flights/History page, as a `companion_markup.Node` — the
    desktop `<tr>` when `tag="tr"`, the mobile `<li>` when `tag="li"` —
    or `None` if no such element exists. Structural (parsed DOM), never a
    hand-rolled regex over the rendered string.
    """
    from companion_markup import parse_html

    doc = parse_html(rendered)
    matches = doc.select('%s[data-filter-group="%d"]' % (tag, group_index))
    return matches[0] if matches else None


def detail_row_block(rendered, index):
    """The inner markup slice of the sibling detail `<tr>` for row
    `index` (a raw string, not a `Node`) — several checks need a plain
    substring/`in` test over the row's own markup (e.g. "this value
    appears in the detail row and NOT in the summary row"), which a
    parsed `Node` has no equivalent for. `None` if no such row exists.
    """
    match = re.search(
        r'<tr class="flight-detail-row" id="flight-detail-%d"[^>]*>(.*?)</tr>' % index,
        rendered, re.S)
    return match.group(1) if match else None


def table_markup(rendered):
    """The `<table>...</table>` slice of a rendered Flights page, or
    `None`. Several checks are about the TABLE specifically and would
    false-positive against the mobile card list rendered beside it.
    """
    match = re.search(r"<table[^>]*>.*?</table>", rendered, re.S)
    return match.group(0) if match else None


def seed_gallery(state_dir, names):
    """Writes a real, tiny PNG for each of `names` into `state_dir`'s
    `gallery/` subdirectory (mirrors the legacy harness's own
    `_seed_gallery()`/`_write_gallery_png()` pair)."""
    from PIL import Image

    gallery_dir = os.path.join(str(state_dir), "gallery")
    os.makedirs(gallery_dir, exist_ok=True)
    for name in names:
        Image.new("RGB", (4, 4), color=(200, 200, 200)).save(
            os.path.join(gallery_dir, name), format="PNG")


def seed_unresolved_prefixes(state_dir, registry):
    """The one sanctioned write path for a real `poll_state.json`'s
    `unresolved_prefixes` dict, never a hand-written JSON literal —
    mirrors `companion/test_status_pages.py`'s own helper of the same
    name."""
    import server.state_store as state_store

    state_store.save_poll_state(str(state_dir), {"unresolved_prefixes": registry})


def write_panel_file(state_dir):
    """A real, production-produced panel.bin — the same bytes
    `server.poll_cycle.write_panel_atomic()` would write."""
    os.makedirs(str(state_dir), exist_ok=True)
    packed = panel_render.render_panel(None, "empty")
    with open(os.path.join(str(state_dir), "panel.bin"), "wb") as fh:
        fh.write(packed)


def strip_js_line_and_block_comments(js):
    """Strips `//` line comments and `/* */` block comments from `js`
    WITHOUT touching string/template literals — unlike
    `companion_markup.strip_js_comments_and_strings()`, which a check
    asserting on the literal content of a string (e.g. `image.src =
    ""`) cannot use, since that would also erase the empty-string
    literal the check is looking for. Operates on served JS text
    (fetched over HTTP), never a file opened from disk.
    """
    without_block = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", without_block)
