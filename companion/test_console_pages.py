# SPDX-License-Identifier: AGPL-3.0-only
"""The System view's list of expandable rows (Console desktop only) and the pages around it:
one native `<details>` per System tile, open when its state is warn or error, with the body of
the matching topic card; no id occurs twice on the page; the topic cards are byte for byte
what they were; and the administrator has no page at `/device`."""
import datetime
import re

import pytest

import companion.prefs as prefs
import companion_app_server
import companion_markup
from companion import auth
from companion.pages import health_page, system_cards, system_list
from server import history_db
from skypane_default_frame import frame_dir

# Built by the card helper before the list existed: the markup of a topic card must not move.
BACKUP_CARD = (
    '<div class="sys-card" data-state="ok" id="system-card-backup"><div class="sys-card__head">'
    '<span class="sys-card__icon"><svg class="icon" width="20" height="20" aria-hidden="true" '
    'focusable="false"><use href="#icon-cloud-upload"></use></svg><span class="visually-hidden">'
    'Healthy</span></span><span class="sys-card__who"><span class="sys-card__label">Label</span>'
    '<b class="sys-card__verdict">Verdict</b></span></div></div>')
ANSWERS_CARD = (
    '<div class="sys-card" data-state="off" id="system-card-route-answers"><div class="sys-card__head">'
    '<span class="sys-card__icon"><svg class="icon" width="20" height="20" aria-hidden="true" '
    'focusable="false"><use href="#icon-plane"></use></svg><span class="visually-hidden">Neutral'
    '</span></span><span class="sys-card__who"><span class="sys-card__label">Answered by</span>'
    '<b class="sys-card__verdict">VRS 4 · adsbdb 1</b><span class="sys-card__sub">Last 7 days: '
    '5 flights</span></span></div><div class="route-bar" role="img" aria-label="VRS 4 · adsbdb 1">'
    '<span class="route-bar__seg route-bar__seg--first" style="--seg: 4"></span>'
    '<span class="route-bar__seg" style="--seg: 1"></span></div></div>')
CARD_IDS_OF_THE_SYSTEM_VIEW = (
    "system-card-flight-data", "system-card-sources", "system-card-identification",
    "system-card-route-directory-vrs", "system-card-route-directory-adsbdb",
    "system-card-route-answers")


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def _tile(key, state, label="Block", value="Headline"):
    return health_page.SystemTile(key, state, "icon-server", label, value, "")


def _card(key, text="body"):
    return '<div class="sys-card" id="system-card-%s">%s</div>' % (key, text)


# --- the card id helper ---------------------------------------------------------------------


def test_a_topic_card_is_byte_identical_to_the_one_built_before_the_list():
    assert system_cards._card(
        "backup", "ok", "icon-cloud-upload", "Label", "Verdict") == BACKUP_CARD
    from companion.pages import route_sources_card
    assert route_sources_card._answers_card({"vrs": 4, "adsbdb": 1}) == ANSWERS_CARD


def test_without_card_id_removes_the_one_id_and_nothing_else():
    assert system_cards.without_card_id("backup", BACKUP_CARD) == BACKUP_CARD.replace(
        ' id="system-card-backup"', "")
    assert system_cards.CARD_ID_FORMAT % "backup" == ' id="system-card-backup"'


def test_without_card_id_raises_when_the_id_is_missing_or_repeated():
    with pytest.raises(ValueError):
        system_cards.without_card_id("sources", BACKUP_CARD)
    with pytest.raises(ValueError):
        system_cards.without_card_id("backup", BACKUP_CARD + BACKUP_CARD)


def test_strip_card_ids_removes_every_card_id_of_a_topic_with_several_cards():
    topic = _card("route-directory-vrs") + _card("route-directory-adsbdb")
    stripped = system_cards.strip_card_ids(topic)
    assert "id=" not in stripped and stripped.count('<div class="sys-card">') == 2
    with pytest.raises(ValueError):
        system_cards.strip_card_ids('<div class="sys-card">no id</div>')


# --- the list -------------------------------------------------------------------------------


def _rows(markup):
    return companion_markup.parse_html(markup).select(".system-list__row")


def test_the_list_has_one_details_row_per_tile_in_order_and_opens_warnings():
    tiles = (_tile("a", "ok", "Server"), _tile("b", "warn", "Sources"),
             _tile("c", "error", "Backup"), _tile("d", "off", "Neutral block"))
    cards = [(key, key, _card(key)) for key in "abcd"]
    markup = system_list.list_html(tiles, cards)
    rows = _rows(markup)
    assert [r.select_one(".system-list__name").text() for r in rows] == [
        "Server", "Sources", "Backup", "Neutral block"]
    assert [r.tag for r in rows] == ["details"] * 4
    assert ["open" in r.attrs for r in rows] == [False, True, True, False]
    assert [r.attrs["data-state"] for r in rows] == ["ok", "warn", "error", "off"]


def test_a_summary_names_the_block_its_state_in_words_and_its_headline():
    markup = system_list.list_html(
        (_tile("a", "warn", "Sources", "Disagreements"),), [("a", "Sources", _card("a"))])
    summary = _rows(markup)[0].select_one("summary")
    assert summary.select_one(".system-list__name").text() == "Sources"
    assert summary.select_one(".system-list__state").text() == "Needs attention"
    assert summary.select_one(".system-list__value").text() == "Disagreements"
    icon = summary.select_one(".system-list__icon")
    assert icon.attrs["aria-hidden"] == "true" and 'width="14"' in markup


def test_the_row_body_is_the_topic_card_without_its_id():
    card = _card("a", "<b>detail</b>")
    row = _rows(system_list.list_html((_tile("a", "ok"),), [("a", "A", card)]))[0]
    body = row.select_one(".system-list__body")
    assert "detail" in body.text()
    assert body.select("[id]") == [] and body.select(".sys-card") != []


def test_the_wrapper_is_console_only_and_hidden():
    markup = system_list.list_html((_tile("a", "ok"),), [("a", "A", _card("a"))])
    assert markup.startswith('<div class="system-list reveal" data-console-only hidden>')


def test_an_empty_tile_list_renders_nothing():
    assert system_list.list_html((), [("a", "A", _card("a"))]) == ""


def test_a_tile_with_no_matching_card_is_a_summary_only_row_with_no_body():
    markup = system_list.list_html((_tile("lonely", "ok", "Alone"),), [])
    row = _rows(markup)[0]
    assert row.tag == "div" and row.select(".system-list__body") == []
    assert row.select_one(".system-list__name").text() == "Alone"
    assert "<details" not in markup and "<summary" not in markup


def test_the_text_of_a_row_is_escaped():
    markup = system_list.list_html(
        (_tile("a", "ok", "<i>x</i>", "<b>y</b>"),), [("a", "A", _card("a"))])
    assert "<i>x</i>" not in markup and "&lt;i&gt;x&lt;/i&gt;" in markup
    assert "&lt;b&gt;y&lt;/b&gt;" in markup


def test_the_state_word_is_in_french_in_a_french_page():
    prefs.set_request_prefs(lang="fr")
    row = _rows(system_list.list_html(
        (_tile("a", "ok"),), [("a", "A", _card("a"))]))[0]
    assert row.select_one(".system-list__state").text() == "Normal"


# --- the served System view -----------------------------------------------------------------


def _ago(**delta):
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(**delta)).isoformat(timespec="seconds")


def _seed_system(state_dir):
    """A frame that checked in, one route directory that failed (a warning tile) and answers."""
    state_dir = frame_dir(state_dir)
    with history_db.open_db(state_dir) as conn:
        history_db.record_device_health(conn, _ago(minutes=2), battery_mv=4000)
        history_db.record_route_lookups(conn, _ago(hours=3), [("vrs", "found")] * 5)
        history_db.record_route_lookups(conn, _ago(hours=2), [("adsbdb", "failed")])
        history_db.record_runway_event(
            conn, ts=_ago(hours=1), callsign="AFR1000", route_directory="vrs")


@pytest.fixture(scope="module")
def system_server(module_app_server_factory):
    return module_app_server_factory(seed=_seed_system)


def _get(server, path, lang="en"):
    cookie = "%s; %s=%s" % (companion_app_server.login(server), auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, body = companion_app_server.get(server, path, cookie=cookie)
    return status, body.decode("utf-8")


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_system_page_has_no_duplicate_id_and_keeps_every_card_id_once(system_server, lang):
    status, html = _get(system_server, "/fleet?view=system", lang)
    assert status == 200
    ids = re.findall(r'\sid="([^"]+)"', html)
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    assert not repeated, repeated
    for card_id in CARD_IDS_OF_THE_SYSTEM_VIEW:
        assert ids.count(card_id) == 1, card_id


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_system_page_lists_one_row_per_tile_with_warnings_open(system_server, lang):
    _status, html = _get(system_server, "/fleet?view=system", lang)
    root = companion_markup.parse_html(html)
    tiles = root.select(".fleet-tiles--system .fleet-tile")
    rows = root.select(".system-list__row")
    assert len(rows) == len(tiles) >= 5
    for tile, row in zip(tiles, rows):
        assert tile.attrs["data-state"] == row.attrs["data-state"]
        assert ("open" in row.attrs) == (tile.attrs["data-state"] in ("warn", "error"))
    assert any("open" in row.attrs for row in rows)
    assert not all("open" in row.attrs for row in rows)
    wrapper = root.select_one(".system-list")
    assert "hidden" in wrapper.attrs and "data-console-only" in wrapper.attrs
    # The tiles and the topic groups stay in the page for a phone.
    assert root.select_one(".system-topics") is not None


def test_a_device_page_does_not_exist_so_the_console_has_none_to_style(system_server):
    """A failure here reads: a /device page exists and needs its own Console styling."""
    assert _get(system_server, "/device") == _get(system_server, "/no-such-page")
    assert _get(system_server, "/device")[0] == 404


@pytest.mark.parametrize("lang, name", [("en", "Fleet"), ("fr", "Flotte")])
def test_the_system_page_opens_with_one_hidden_back_link_to_the_fleet_list(
        system_server, lang, name):
    _status, html = _get(system_server, "/fleet?view=system", lang)
    links = companion_markup.parse_html(html).select("a.console-back")
    assert len(links) == 1
    link = links[0]
    assert link.attrs["href"] == "/fleet" and "hidden" in link.attrs
    assert "data-console-only" in link.attrs and link.text().strip() == name
    assert html.index('class="console-back"') < html.index("fleet-blocks--system")
