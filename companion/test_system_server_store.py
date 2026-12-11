# SPDX-License-Identifier: AGPL-3.0-only
"""The Console System view describes the server: its identification,
sources, route-directory and unresolved-prefix blocks read the server-level
store at the state root, whatever frame is selected and whatever state that
frame's own files are in."""
import os
from datetime import timedelta

import pytest

import companion.test_status_pages_helpers as shp
import metrics_seed
from companion import prefs
from companion.pages import health_page
from companion_markup import parse_html
from server import history_db, metrics_store

# One instant for the seeds and every render, so two renders never differ by an age of a second.
NOW = shp.now()

CARDS = (
    "identification", "sources", "route-directory-vrs", "route-directory-adsbdb", "route-answers")


def _seed_store(root):
    now = NOW
    metrics_seed.seed_events(root, [
        {"ts": shp.iso(now), "route_source": "fresh_hit", "route_directory": "vrs", "corroborated": True},
        {"ts": shp.iso(now), "route_source": "miss", "route_directory": None, "corroborated": False},
        {"ts": shp.iso(now), "route_source": "cache_hit", "route_directory": "adsbdb", "corroborated": True},
    ])
    metrics_seed.seed_lookups(root, shp.iso(now), [("vrs", "found"), ("adsbdb", "failed")])
    metrics_seed.seed_unresolved(root, {"ZZZ": {
        "count": 4, "first_seen": shp.iso(now), "last_seen": shp.iso(now), "example_callsign": "ZZZ12"}})


def _frame(root, name, device_health=True):
    frame = os.path.join(root, "devices", name)
    os.makedirs(frame)
    if device_health:
        shp.seed_device_health(frame, [(shp.iso(NOW), 4000)])
    return frame


def _system(root, frame):
    ctx = {"state_dir": frame, "root_state_dir": root, "now": shp.iso(NOW)}
    return health_page.system_html(ctx)


def _cards(rendered):
    page = parse_html(rendered)
    found = {}
    for key in CARDS:
        try:
            node = page.select_one("#system-card-" + key)
        except LookupError:
            node = None
        found[key] = None if node is None else (node.attrs.get("data-state"), node.text())
    return found


def test_two_frames_show_the_same_server_blocks(tmp_path):
    root = str(tmp_path)
    _seed_store(root)
    first, second = _frame(root, "d_0000000a"), _frame(root, "d_0000000b")
    shp.seed_runway_events(first, [{"ts": shp.iso(NOW), "hex": "abc123", "route_source": "miss"}])
    assert _cards(_system(root, first)) == _cards(_system(root, second))
    assert _cards(_system(root, second))["identification"][1].count("Nothing to resolve") == 0


def test_a_frame_that_never_checked_in_shows_the_server_blocks(tmp_path):
    root = str(tmp_path)
    _seed_store(root)
    healthy = _frame(root, "d_0000000a")
    silent = _frame(root, "d_0000000b", device_health=False)
    assert _cards(_system(root, silent)) == _cards(_system(root, healthy))
    assert _cards(_system(root, silent))["identification"][0] is not None


def test_a_frame_whose_database_cannot_be_read_does_not_empty_the_blocks(tmp_path):
    root = str(tmp_path)
    _seed_store(root)
    healthy = _frame(root, "d_0000000a")
    broken = _frame(root, "d_0000000b", device_health=False)
    with open(history_db.history_db_path(broken), "wb") as fh:
        fh.write(b"not a database" * 50)
    assert _cards(_system(root, broken)) == _cards(_system(root, healthy))


def test_a_store_that_cannot_be_read_shows_each_block_unavailable(tmp_path):
    root = str(tmp_path)
    _seed_store(root)
    frame = _frame(root, "d_0000000a")
    with open(metrics_store.metrics_db_path(root), "wb") as fh:
        fh.write(b"not a database" * 50)
    cards = _cards(_system(root, frame))
    for key in ("identification", "route-answers"):
        assert cards[key][0] == "off" and "Unavailable" in cards[key][1], key


def test_before_the_first_poll_write_the_blocks_are_empty_not_unavailable(tmp_path):
    root = str(tmp_path)
    frame = _frame(root, "d_0000000a")
    cards = _cards(_system(root, frame))
    assert not os.path.exists(metrics_store.metrics_db_path(root))
    for key in CARDS:
        assert cards[key] is not None and "Unavailable" not in cards[key][1], key


def test_the_server_blocks_read_in_french_too(tmp_path):
    root = str(tmp_path)
    _seed_store(root)
    frame = _frame(root, "d_0000000a")
    try:
        prefs.set_request_prefs(lang="fr")
        rendered = _system(root, frame)
    finally:
        prefs.set_request_prefs(lang="en")
    assert "Identification" in rendered and "À nommer" not in rendered
    assert "Nothing to resolve" not in rendered


@pytest.mark.parametrize("named", [True, False])
def test_a_prefix_the_owner_named_leaves_the_table_at_once(tmp_path, named):
    root = str(tmp_path)
    _seed_store(root)
    frame = _frame(root, "d_0000000a")
    if named:
        shp.seed_manual_resolutions(root, [("ZZZ", "Zed Air")])
    identification = _cards(_system(root, frame))["identification"][1]
    assert ("Nothing to resolve" in identification) is named


def test_the_poll_heartbeat_comes_from_the_store_for_any_selected_frame(tmp_path):
    root = str(tmp_path)
    first, second = _frame(root, "d_0000000a"), _frame(root, "d_0000000b")
    metrics_seed.seed_heartbeat(root, second, run=shp.iso(NOW), detection=shp.iso(NOW))
    assert _cards(_system(root, first)) == _cards(_system(root, second))
    assert "Has not run for a long time" not in _system(root, first)


def test_a_stale_heartbeat_is_a_server_error_whichever_frame_is_selected(tmp_path):
    root = str(tmp_path)
    first = _frame(root, "d_0000000a")
    long_ago = shp.iso(NOW - timedelta(days=3))
    metrics_seed.seed_heartbeat(root, first, run=long_ago, detection=long_ago)
    assert "Has not run for a long time" in _system(root, first)


def test_a_store_that_cannot_be_read_does_not_claim_the_poll_stopped(tmp_path):
    root = str(tmp_path)
    frame = _frame(root, "d_0000000a")
    with open(metrics_store.metrics_db_path(root), "wb") as fh:
        fh.write(b"not a database" * 50)
    assert "Has not run for a long time" not in _system(root, frame)
