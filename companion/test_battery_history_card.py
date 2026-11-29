# SPDX-License-Identifier: AGPL-3.0-only
"""The System view's Battery history topic, served by the real app: the tile
and its block, the frame list with hardware types, the download links, the
recorded clean cut-off, French, escaping and who may see it."""
import datetime
import html
import re
from urllib.parse import parse_qs, urlsplit

import pytest

import fleet_console_support as fx
from companion import auth, prefs
from companion.pages import battery_history_card, health_page
from server import fleet_db, hardware, history_db

PATH = "/fleet?view=system"
ROUTE = "/fleet/export/battery-history"
CUT_OFF = datetime.datetime(2026, 11, 29, 12, 8, 30, tzinfo=datetime.timezone.utc)
HOSTILE_NAME = "<script>alert(1)</script>"
SIM_TYPE = "sim-ee02-clone"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def _seed(server, cut_off=None, hostile=False):
    seed = fx.seed_fleet(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.add_device(
            conn, "aa:bb:cc:00:00:09", fx.SECRET_HASH, SIM_TYPE, seed.owner_id,
            name=HOSTILE_NAME if hostile else "Hallway", state_path="auto",
            environ={hardware.SIM_ENV_VAR: "1"})
        if cut_off is not None:
            fleet_db.meta_set(
                conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE,
                fleet_db.format_clean_since(cut_off))
    finally:
        conn.close()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with history_db.open_db(server.state_dir) as hist:
        history_db.record_device_health(hist, now, battery_mv=4000)
    return seed


def _page(server, lang="en", cookie=None):
    cookie = cookie or fx.admin_cookie(server.state_dir)
    status, _h, body = fx.get(
        server, cookie + "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang), PATH)
    assert status == 200
    return body if isinstance(body, str) else body.decode("utf-8")


def _tile(page):
    return re.search(
        r'<a class="fleet-tile"[^>]*href="#system-topic-battery-history".*?</a>',
        page, re.S).group(0)


def _text(markup):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup))).strip()


def _block(page):
    return re.search(
        r'<div class="sys-card" data-state="off" id="system-card-battery-history">(.*?)</div></li>',
        page, re.S).group(1)


def _links(block):
    return re.findall(r'<a class="text-link" href="([^"]+)" aria-label="([^"]*)">([^<]*)</a>', block)


def test_the_tile_sits_between_answered_by_and_backup_and_jumps_to_its_block(
        app_server_in_process):
    server = app_server_in_process
    _seed(server)
    page = _page(server)
    labels = re.findall(r'<span class="fleet-tile__label"[^>]*>(.*?)</span>', page, re.S)
    labels = [_text(label) for label in labels]
    assert labels.index("Battery history") == labels.index("Answered by") + 1
    assert 'id="system-topic-battery-history"' in page
    assert 'data-state="off"' in _tile(page)
    # The state is a word, not a colour alone.
    assert "visually-hidden" in _tile(page)


def test_the_tile_counts_the_frames_and_the_block_lists_each_with_its_hardware(
        app_server_in_process):
    server = app_server_in_process
    seed = _seed(server)
    page = _page(server)
    # Live, Kitchen, Hallway and the retired Attic whose data is kept.
    assert "4 frames" in _text(_tile(page))
    block = _block(page)
    for name in ("Orly frame", "Kitchen", "Hallway", "Attic"):
        assert name in _text(block)
    assert seed.live_id in block and seed.owned_id in block
    assert hardware.REGISTRY[SIM_TYPE].label in _text(block)
    assert hardware.REGISTRY[hardware.LEGACY_KEY].label in _text(block)
    assert "Retired" in _text(block)


def test_the_links_download_a_frame_a_type_and_the_whole_fleet(app_server_in_process):
    server = app_server_in_process
    seed = _seed(server)
    links = _links(_block(_page(server)))
    targets = [urlsplit(href) for href, _name, _text_ in links]
    assert all(t.path == ROUTE for t in targets)
    queries = [parse_qs(t.query) for t in targets]
    assert {"frame": [seed.live_id]} in queries
    assert {"frame": [seed.owned_id]} in queries
    assert {"type": [SIM_TYPE]} in queries
    assert {"type": [hardware.LEGACY_KEY]} in queries
    assert queries.count({}) == 1, "one link for the whole fleet, with no parameter"
    assert {text for _h, _n, text in links} == {"Download"}
    # A link's accessible name says what it downloads and starts with its visible text.
    assert all(name.startswith("Download") and len(name) > len("Download")
               for _h, name, _t in links)


def test_the_tile_says_when_the_live_frame_is_clean_from_an_instant_to_the_minute(
        app_server_in_process):
    server = app_server_in_process
    _seed(server, cut_off=CUT_OFF)
    page = _page(server)
    assert "Live frame clean from 2026-11-29 12:08 UTC" in _text(_tile(page))
    assert "Live frame clean from 2026-11-29 12:08 UTC" in _text(_block(page))


def test_the_tile_says_when_no_cut_off_is_recorded(app_server_in_process):
    server = app_server_in_process
    _seed(server)
    assert "Live frame: no clean cut-off yet" in _text(_tile(_page(server)))


def test_one_frame_reads_as_one_frame_not_one_frames():
    data = battery_history_card.BatteryHistory(
        [battery_history_card.history_export.ExportFrame(
            "d_aaaaaaaaaaaaaaaa", hardware.LEGACY_KEY, "/x", False,
            "Label", "Solo", False)], None)
    (tile,) = battery_history_card.tiles(data)
    assert tile.value == "1 frame"


def test_french_gives_every_new_text_in_french(app_server_in_process):
    server = app_server_in_process
    _seed(server, cut_off=CUT_OFF)
    page = _page(server, "fr")
    tile = _text(_tile(page))
    assert "Historique de batterie" in tile
    assert "4 cadres" in tile
    assert "Cadre actif propre depuis le 2026-11-29 12:08 UTC" in tile
    block = _block(page)
    text = _text(block)
    for fragment in ("Télécharger", "Toute la flotte", "Tous les cadres", "Retiré"):
        assert fragment in text
    for english in ("Download", "Whole fleet", "All ", "Retired", "Unnamed frame"):
        assert english not in text
    assert all(name.startswith("Télécharger") for _h, name, _t in _links(block))


def test_french_says_so_when_no_cut_off_is_recorded(app_server_in_process):
    server = app_server_in_process
    _seed(server)
    # `_text` folds the no-break space before the colon into a plain one.
    assert "Cadre actif : pas encore d’instant de coupure" in _text(
        _tile(_page(server, "fr")))


def test_a_frame_name_is_escaped_and_no_mac_email_or_token_appears(app_server_in_process):
    server = app_server_in_process
    _seed(server, hostile=True)
    block = _block(_page(server))
    assert HOSTILE_NAME not in block and "&lt;script&gt;" in block
    for secret in ("aa:bb:cc:00", fx.OWNER_EMAIL, fx.ADMIN_EMAIL, fx.SECRET_HASH, "@example.test"):
        assert secret not in block


def test_a_plain_user_gets_no_battery_history_block_or_link(app_server_in_process):
    server = app_server_in_process
    _seed(server)
    status, _h, body = fx.get(server, fx.user_cookie(server.state_dir), PATH)
    assert status == 404, "the Fleet console is not served to a plain user"
    page = body if isinstance(body, str) else body.decode("utf-8")
    assert "battery-history" not in page and ROUTE not in page


def test_unreadable_fleet_data_is_said_in_the_tile_and_the_block():
    unavailable = health_page._DB_UNAVAILABLE
    (tile,) = battery_history_card.tiles(unavailable)
    assert tile.state == "off" and tile.value == "Unavailable"
    ((key, label, card),) = battery_history_card.topics(unavailable)
    assert key == "battery-history" and label == "Battery history"
    assert "Unavailable" in card and ROUTE not in card


def test_no_state_root_gives_no_tile_and_no_block():
    assert battery_history_card.read("") is None
    assert battery_history_card.tiles(None) == ()
    assert battery_history_card.topics(None) == ()


def _battery_page(server, cookie, frame_id, lang="en"):
    status, _h, body = fx.get(
        server, cookie + "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang),
        "/fleet?frame=%s&view=battery" % frame_id)
    return status, (body if isinstance(body, str) else body.decode("utf-8"))


@pytest.mark.parametrize("lang, text", [
    ("en", "Download the battery history"),
    ("fr", "Télécharger l’historique de batterie")])
def test_a_frames_battery_page_links_to_that_frames_download(app_server_in_process, lang, text):
    server = app_server_in_process
    seed = _seed(server)
    status, page = _battery_page(server, fx.admin_cookie(server.state_dir), seed.live_id, lang)
    assert status == 200
    links = re.findall(r'<a class="text-link" href="([^"]*battery-history[^"]*)">([^<]*)</a>', page)
    assert links == [("%s?frame=%s" % (ROUTE, seed.live_id), text)]


def test_the_battery_page_link_is_there_for_a_frame_that_never_checked_in(app_server_in_process):
    server = app_server_in_process
    seed = _seed(server)
    status, page = _battery_page(server, fx.admin_cookie(server.state_dir), seed.owned_id)
    assert status == 200
    assert "%s?frame=%s" % (ROUTE, seed.owned_id) in page


def test_a_plain_user_is_not_served_the_battery_page_or_its_link(app_server_in_process):
    server = app_server_in_process
    seed = _seed(server)
    cookie = fx.user_cookie(server.state_dir, fx.OWNER_EMAIL)
    status, page = _battery_page(server, cookie, seed.owned_id)
    # The Fleet console is not served to a plain user at all.
    assert status == 404
    assert ROUTE not in page
