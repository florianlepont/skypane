#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour checks for the Flights phone list (below 960 px), read from the page the
companion app serves: one glass group per day with one row per flight (plane chip, callsign
and route, airline and aircraft, age and direction); the picture thumbnail as the row's one
lead control only when a picture exists (the plane chip otherwise), named per flight in English
and French; the unresolved-airline wording; the
day section labels; and no inline style attribute anywhere in the list.
"""
import datetime
import pytest

import companion.test_view_pages_helpers as vp
from companion import auth, layout
from companion.pages import history_page
from companion_app_server import get, http_request, login
from companion_markup import parse_html
from skypane_default_frame import frame_dir

_GALLERY_BY_CALLSIGN = {
    f[0]: vp.flight_card_gallery_name(f[5]) for f in vp.FLIGHT_CARD_FLIGHTS}
_FLIGHTS = vp.FLIGHT_CARD_FLIGHTS


def _seed(state_dir, with_gallery):
    vp.seed_flight_card_variety(frame_dir(state_dir), with_gallery)


@pytest.fixture(scope="module")
def pictured(module_app_server_factory):
    return module_app_server_factory(seed=lambda d: _seed(d, True))


@pytest.fixture(scope="module")
def unpictured(module_app_server_factory):
    return module_app_server_factory(seed=lambda d: _seed(d, False))


def _flights_doc(server, lang="en"):
    cookie = login(server)
    if lang != "en":
        cookie += "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    status, _, body = get(server, "/flights", cookie=cookie)
    assert status == 200
    return parse_html(body.decode("utf-8"))


def _cards(doc):
    return {
        card.select_one(".history-card__callsign").text(): card
        for card in doc.select(".history-cards li.history-card")}


def test_every_flight_is_one_row_with_chip_label_detail_and_value(pictured):
    """each flight renders as one row: one lead element (the picture thumbnail here, as every
    flight has a picture), the callsign and route label, the detail line, the age and direction
    at the right; the rows keep the filter contract (one data-filter-text and data-filter-group
    each)"""
    cards = _cards(_flights_doc(pictured))
    assert sorted(cards) == sorted(f[0] for f in _FLIGHTS)
    for callsign, card in cards.items():
        parts = [child.attrs.get("class") for child in card.select_one(".row__main").children
                 if not isinstance(child, str)]
        assert parts[:3] == [
            "history-card__thumb flight-picture-link", "row__text", "row__value"], callsign
        assert not card.select(".row__chip") and not card.select(".history-card__picture"), callsign
        assert callsign.lower() in card.attrs["data-filter-text"]
        assert card.attrs["data-filter-group"].isdigit()
        assert not card.select('svg use[href="#icon-plane"]'), callsign
        assert not card.select(".history-card__direction"), callsign
        when = card.select_one(".row__value .history-card__when")
        assert when.select_one(".time-value--primary").text()
        assert when.select_one("time[data-relative]") is not None
        assert card.select_one(".row__detail").text()


def test_the_route_line_draws_the_direction_and_speaks_it(pictured):
    """a row with a route shows the direction icon, then origin, a chevron and destination on
    one line; the icon is aria-hidden and the direction is stated as visually hidden text, so
    no visible text says "Departing" or "Arriving" in the row"""
    words = {"departing": "Departing", "arriving": "Arriving"}
    for callsign, card in _cards(_flights_doc(pictured)).items():
        detail = card.select_one(".row__detail")
        assert detail.select_one(".history-card__route"), callsign
        state = card.attrs["data-filter-kind"]
        direction = detail.select_one(".history-card__dir")
        if state:
            assert direction.select_one("svg use").attrs["href"] == (
                "#icon-departure" if state == "departing" else "#icon-arrival"), callsign
            assert direction.select_one(".visually-hidden").text().strip() == words[state]
            assert len(detail.select(".history-card__code")) in (0, 2), callsign
        else:
            assert direction is None, callsign
        assert not detail.select(".history-card__code--home"), callsign
        visible = card.select_one(".row__label").text() + detail.text().replace(
            direction.text() if direction else "", "")
        assert "Departing" not in visible and "Arriving" not in visible, callsign


@pytest.mark.parametrize("lang,prefix", [("en", "View picture of "), ("fr", "Voir l’image de ")])
def test_the_thumbnail_is_the_one_picture_control_named_for_its_flight(pictured, lang, prefix):
    """with a render of its own every row's lead is one real gallery link to that render with the lightbox
    trigger attributes and a per-flight accessible name, drawn as the picture's thumbnail
    alone (no plane icon on it, no separate image button, no plane chip), in English and
    French"""
    for callsign, card in _cards(_flights_doc(pictured, lang)).items():
        links = card.select("a[data-view-panel-src]")
        assert len(links) == 1, callsign
        link = links[0]
        assert link.parent.attrs["class"] == "row__main", callsign
        assert link.attrs["class"] == "history-card__thumb flight-picture-link"
        assert link.attrs["href"] == "/devices/%s/gallery/%s" % (
            pictured.frame_id, _GALLERY_BY_CALLSIGN[callsign])
        assert link.attrs["data-view-panel-src"] == link.attrs["href"]
        assert link.attrs["data-view-panel-caption"]
        assert link.attrs["aria-label"] == prefix + callsign
        assert link.text() == ""
        image = link.select_one("img.history-card__thumb-image")
        assert image.attrs["src"] == link.attrs["href"] and image.attrs["alt"] == ""
        assert not link.select(".history-card__direction") and not link.select("svg")
        assert len(card.select("a")) == 1 and not card.select("button"), callsign


def test_a_flight_with_no_render_leads_with_a_stand_in_and_has_no_control(unpictured):
    """with no archived render there is no picture link on any row and no lightbox shell; each
    row leads with a stand-in (the airline's illustration, else a plane icon) that is neither
    a link nor a button and never a gallery image"""
    doc = _flights_doc(unpictured)
    cards = doc.select("li.history-card")
    assert cards
    assert not doc.select("li.history-card a[data-view-panel-src]")
    assert not doc.select("dialog#panel-lookup-dialog")
    for card in cards:
        stand_in = (card.select(".history-card__thumb--illustration")
                    + card.select(".history-card__thumb--none"))
        assert len(stand_in) == 1
        assert stand_in[0].tag == "span"
        assert not card.select("a") and not card.select("button")
        assert "/gallery/" not in str(card)


def test_a_stand_in_illustration_is_served_as_the_small_variant(unpictured):
    """the 44px stand-in asks for the reduced picture (the `w=` variant the route serves as
    WebP), never the full-size PNG: every such image answers and weighs a fraction of the
    full picture behind the same path"""
    doc = _flights_doc(unpictured)
    sources = [image.attrs["src"] for image in doc.select(
        ".history-card__thumb--illustration img.history-card__thumb-image")]
    assert sources
    cookie = login(unpictured)
    for src in sources:
        path, _, query = src.partition("?")
        assert "w=%d" % history_page.STAND_IN_THUMB_WIDTH in query.split("&"), src
        status, headers, small = get(unpictured, src, cookie=cookie)
        assert status == 200, src
        assert headers.get("Content-Type") == "image/webp", src
        status, _, full = get(unpictured, path, cookie=cookie)
        assert status == 200, path
        assert len(small) * 3 < len(full), (src, len(small), len(full))


@pytest.mark.parametrize("lang,unknown,resolve", [
    ("en", "Airline unknown", "Name this airline"),
    ("fr", "Compagnie inconnue", "Nommer cette compagnie"),
])
def test_an_unresolved_airline_reads_unknown_with_no_resolve_link(pictured, lang, unknown, resolve):
    """an unresolved airline reads the unknown wording as the row's title and offers no link
    to name it, for anyone; a named airline does not carry it"""
    doc = _flights_doc(pictured, lang)
    cards = _cards(doc)
    assert unknown in cards["OBS412"].select_one(".row__label").text()
    assert [a for a in cards["OBS412"].select("a") if "history-card__thumb" not in a.attrs["class"]] == []
    assert not [a for a in doc.select("a") if "resolve=" in a.attrs.get("href", "")]
    assert resolve not in doc.text()
    assert unknown not in cards["TVF72YL"].select_one(".row__label").text()


def test_each_day_is_one_group_labelled_by_its_day(pictured):
    """the list is one glass group per Paris day; each group's section label is its day, and
    the labels carry no filter text, so the filter count never counts them"""
    doc = _flights_doc(pictured)
    groups = doc.select(".history-cards > section.history-day")
    assert [g.select_one("h2.section-label").text() for g in groups] == ["3 Sep", "2 Sep"]
    assert all("data-filter-text" not in g.select_one("h2").attrs for g in groups)
    assert all("data-filter-day-group" in g.attrs for g in groups)
    assert not doc.select(".history-day .group .group")
    assert sum(len(g.select("li.history-card")) for g in groups) == len(_FLIGHTS)


def test_recent_day_labels_read_today_and_yesterday(tmp_path):
    """the two most recent day groups are labelled Today and Yesterday, older ones by date"""
    vp.seed_runway_events(tmp_path, [
        {"ts": "2026-10-03T20:55:00+00:00", "hex": "d1", "callsign": "TODAY1"},
        {"ts": "2026-10-02T20:55:00+00:00", "hex": "d2", "callsign": "YDAY1"},
        {"ts": "2026-09-30T20:55:00+00:00", "hex": "d3", "callsign": "OLDER1"},
    ])
    rendered = history_page.render(vp.history_ctx(tmp_path, now="2026-10-03T21:00:00+00:00"))
    headers = parse_html(rendered).select(".history-cards h2.section-label")
    assert [h.text() for h in headers] == ["Today", "Yesterday", "30 Sep"]


def test_the_card_list_carries_no_inline_style(pictured):
    """the card list is styled from the stylesheet alone: no style attribute on any element"""
    doc = _flights_doc(pictured)
    card_list = doc.select_one(".history-cards")
    assert not card_list.select("[style]")


def _event(ts, callsign="TVF49NS", state="departing", hex_="4b0001", corroborated=True):
    return {"ts": ts, "hex": hex_, "callsign": callsign, "airline": "Transavia France",
            "origin": "ORY", "destination": "BRI", "confirmed_state": state,
            "corroborated": corroborated}


def _doc_for(make_app_server, events, path="/flights"):
    server = make_app_server(seed=lambda d: vp.seed_runway_events(frame_dir(d), events))
    status, _, body = get(server, path, cookie=login(server))
    assert status == 200
    return parse_html(body.decode("utf-8"))


def _chip_labels(doc):
    return [chip.text().strip() for chip in doc.select(".filter-chip")]


def _assert_chip_counts(doc, expected):
    """the chips are the direction labels, each followed by its number of flights"""
    assert _chip_labels(doc) == ["All%d" % expected[0], "Departures%d" % expected[1],
                                 "Arrivals%d" % expected[2]]
    assert len(doc.select(".filter-chip__count")) == 3


def _listed(doc):
    """the number of flights the screen-reader status line announces"""
    return int(doc.select_one("[data-filter-count]").text().split()[0])


@pytest.mark.parametrize("older_ts,older_state,cards", [
    ("2026-09-03T20:54:01+00:00", "departing", 1),
    ("2026-09-03T20:53:30+00:00", "departing", 2),
    ("2026-09-03T20:54:50+00:00", "arriving", 2),
])
def test_a_repeated_pass_inside_a_minute_is_one_flight(
        make_app_server, older_ts, older_state, cards):
    """a same-pass repeat 59 s apart is folded on Flights as on Home; one 90 s apart, or one
    whose direction changed, is a different reading and stays; the desktop table follows"""
    doc = _doc_for(make_app_server, [
        _event("2026-09-03T20:55:00+00:00"),
        _event(older_ts, state=older_state, corroborated=None)])
    assert len(doc.select(".history-cards li.history-card")) == cards
    assert len(doc.select("tr[data-flight-row]")) == cards
    assert _listed(doc) == cards


def test_status_count_and_day_headers_follow_the_folded_list(make_app_server):
    """the status count, the chip counts and the day headers count flights, not stored events: a
    pass stored twice adds nothing to any of them"""
    doc = _doc_for(make_app_server, [
        _event("2026-09-03T20:55:00+00:00"),
        _event("2026-09-03T20:54:30+00:00", corroborated=None),
        _event("2026-09-03T20:40:00+00:00", callsign="AFR6152", state="arriving", hex_="3c0002"),
        _event("2026-09-02T09:00:00+00:00", callsign="SMR42", hex_="4b0003"),
        _event("2026-09-02T08:59:40+00:00", callsign="SMR42", hex_="4b0003", corroborated=None)])
    _assert_chip_counts(doc, (3, 2, 1))
    assert len(doc.select(".history-cards li.history-card")) == 3
    assert len(doc.select(".history-cards h2.section-label")) == 2
    assert len(doc.select("tr.flight-day-row")) == 2
    assert doc.select_one("[data-filter-count]").text().startswith("3 flights since ")


def test_the_count_line_says_since_when_it_counts(make_app_server):
    """the whole history is counted, so the line names the day of its oldest flight (or says
    today) and never reads as the day's count Home shows"""
    doc = _doc_for(make_app_server, [
        _event("2026-09-03T20:55:00+00:00"),
        _event("2026-09-02T09:00:00+00:00", callsign="SMR42", hex_="4b0003")])
    assert doc.select_one("[data-filter-count]").text() == "2 flights since 2 Sep"
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    doc = _doc_for(make_app_server, [_event(now)])
    assert doc.select_one("[data-filter-count]").text() == "1 flight"
    doc = _doc_for(make_app_server, [
        _event(now), _event(now, callsign="SMR42", hex_="4b0003", state="arriving")])
    assert doc.select_one("[data-filter-count]").text() == "2 flights today"


def test_a_pass_straddling_midnight_folds_into_the_newer_day(make_app_server):
    """two events 20 s apart across Paris midnight are one flight listed under the later day,
    with no empty or duplicate day header for the earlier one"""
    doc = _doc_for(make_app_server, [
        _event("2026-09-03T22:00:10+00:00"),
        _event("2026-09-03T21:59:50+00:00", corroborated=None)])
    assert len(doc.select(".history-cards li.history-card")) == 1
    heads = [h.text() for h in doc.select(".history-cards h2.section-label")]
    assert len(heads) == 1 and "4 Sep" in heads[0]


def _fifty_events(count=50, **extra):
    """`count` distinct flights, one every 10 minutes, newest last in the list"""
    return [
        _event("2026-09-%02dT%02d:%02d:00+00:00" % (1 + i // 24, (i % 24) // 6 + 6, (i % 6) * 10),
               callsign="TVF%02d" % i, hex_="4b%04x" % i,
               state="arriving" if i % 5 == 0 else "departing", **extra)
        for i in range(count)]


def test_all_fifty_flights_are_in_the_first_response_with_no_paging_step(make_app_server):
    """50 distinct flights render as 50 cards and 50 table rows in the first response, with no
    Show-more control, and the status count covers all 50"""
    doc = _doc_for(make_app_server, _fifty_events())
    assert len(doc.select(".history-cards li.history-card")) == 50
    assert len(doc.select("tr[data-flight-row]")) == 50
    assert not doc.select(".flights-more")
    assert "show more" not in doc.text().lower()
    assert not [a for a in doc.select("a") if "limit=" in a.attrs.get("href", "")]
    _assert_chip_counts(doc, (50, 40, 10))
    assert doc.select_one("[data-filter-count]").text().startswith("50 flights since ")


def test_a_legacy_limit_query_is_ignored(make_app_server):
    """a hand-typed ?limit= changes nothing: the page is identical to the one without it"""
    server = make_app_server(seed=lambda d: vp.seed_runway_events(frame_dir(d), _fifty_events()))
    cookie = login(server)
    plain = get(server, "/flights", cookie=cookie)
    for query in ("?limit=5", "?limit=30", "?limit=abc", "?limit=-1", "?limit=999999"):
        status, _, body = get(server, "/flights" + query, cookie=cookie)
        assert status == 200, query
        doc = parse_html(body.decode("utf-8"))
        assert len(doc.select(".history-cards li.history-card")) == 50, query
        assert not doc.select(".flights-more"), query
        assert _listed(doc) == 50, query
    assert plain[0] == 200


def test_folded_duplicates_still_reduce_the_full_list(make_app_server):
    """a pass stored twice among the newest 50 events is one flight: 49 cards, 49 in the status line"""
    events = _fifty_events(49)
    events.append(_event("2026-09-01T06:00:20+00:00", callsign="TVF00", hex_="4b0000",
                         state="arriving", corroborated=None))
    doc = _doc_for(make_app_server, events)
    assert len(doc.select(".history-cards li.history-card")) == 49
    assert _listed(doc) == 49


def test_a_folded_repeat_pass_keeps_the_picture_of_its_first_sighting():
    """the newest row of a pass stored twice within the duplicate window takes over the gallery
    name of the older row it folds away when it has none of its own, and keeps its own when it has one"""
    from companion import flight_card
    base = {"hex": "a1", "callsign": "TWICE", "origin": "ORY", "destination": "NCE",
            "confirmed_state": "departing"}
    newest = dict(base, ts="2026-08-27T10:00:30+00:00", gallery_name="")
    oldest = dict(base, ts="2026-08-27T10:00:00+00:00", gallery_name="first.png")
    kept = flight_card.fold_repeated_passes([newest, oldest])
    assert [(row["ts"], row["gallery_name"]) for row in kept] == [
        ("2026-08-27T10:00:30+00:00", "first.png")]
    own = dict(newest, gallery_name="second.png")
    assert flight_card.fold_repeated_passes([own, oldest])[0]["gallery_name"] == "second.png"
    assert newest["gallery_name"] == ""


# The display-preference cookie the page script writes from the screen width
# and the server reads: the two words it may hold. Any other value serves the
# page with both lists, as a first visit does.
_LAYOUT_COOKIE = "sp_flights_layout"
_LAYOUT_VALUES = ("cards", "table")
_LIST_CLASS = {"cards": "history-cards", "table": "data-table-wrap"}


@pytest.fixture(scope="module")
def many(module_app_server_factory):
    return module_app_server_factory(
        seed=lambda d: vp.seed_runway_events(frame_dir(d), _fifty_events(60)))


def _request(server, path, layout_value=None, extra_headers=None):
    cookie = login(server)
    if layout_value is not None:
        cookie += "; %s=%s" % (_LAYOUT_COOKIE, layout_value)
    status, headers, body = http_request(
        server.url(path), cookie=cookie, extra_headers=extra_headers)
    return status, headers, body.decode("utf-8")


def _identity_counts(markup):
    """How many times the page carries each flight's row identity."""
    counts = {}
    for node in parse_html(markup).select("[%s]" % layout.REFRESH_ROW_ID_ATTR):
        identity = node.attrs[layout.REFRESH_ROW_ID_ATTR]
        counts[identity] = counts.get(identity, 0) + 1
    return counts


def _assert_each_served(markup, times, flights):
    counts = _identity_counts(markup)
    assert len(counts) == flights
    for identity, number in counts.items():
        assert number == times, "%s served %d times" % (identity, number)


@pytest.mark.parametrize("layout_value", _LAYOUT_VALUES)
def test_flights_page_serves_each_flight_once(pictured, layout_value):
    """with the display preference cookie set to one presentation, the page carries each
    flight once (its row identity once), in that presentation's list alone"""
    status, _, markup = _request(pictured, "/flights", layout_value)
    assert status == 200
    _assert_each_served(markup, 1, len(_FLIGHTS))
    doc = parse_html(markup)
    for name, list_class in _LIST_CLASS.items():
        assert len(doc.select("." + list_class)) == (1 if name == layout_value else 0), name


@pytest.mark.parametrize("value", [
    None, "", "both", "CARDS", "tableau", "cartes", "x" * 300, "cards,table"])
def test_a_page_without_a_usable_display_preference_serves_both_lists(pictured, value):
    """a first visit, an empty value or any word outside the two allowed ones serves the page
    as before (both lists, each flight twice), and the value is never written into the page"""
    status, _, markup = _request(pictured, "/flights", value)
    assert status == 200
    _assert_each_served(markup, 2, len(_FLIGHTS))
    doc = parse_html(markup)
    assert len(doc.select(".history-cards")) == 1 and len(doc.select(".data-table-wrap")) == 1
    if value:
        assert value not in markup


@pytest.mark.parametrize("layout_value", _LAYOUT_VALUES)
def test_the_load_more_block_follows_the_chosen_presentation(many, layout_value):
    """a long history under one presentation has one Load more link, landing on the anchor
    of the list that is served, and the page after it carries that anchor once"""
    status, _, markup = _request(many, "/flights", layout_value)
    assert status == 200
    doc = parse_html(markup)
    links = doc.select("a[data-flights-more]")
    assert [link.attrs["class"] for link in links] == [
        "history-more__link history-more__link--" + layout_value]
    anchor = links[0].attrs["href"].partition("#")[2]
    assert anchor
    status, _, next_markup = _request(many, "/flights?more=1", layout_value)
    assert status == 200
    assert len(parse_html(next_markup).select("#" + anchor)) == 1


def test_the_load_more_block_keeps_both_links_when_both_lists_are_served(many):
    """with both lists served the block carries one link for each, as before"""
    _, _, markup = _request(many, "/flights")
    assert [link.attrs["class"] for link in parse_html(markup).select("a[data-flights-more]")] == [
        "history-more__link history-more__link--cards",
        "history-more__link history-more__link--table"]


@pytest.mark.parametrize("layout_value", _LAYOUT_VALUES)
@pytest.mark.parametrize("path,flights", [
    ("/flights?part=list", 50), ("/flights?part=new&more=1", 11)])
def test_the_list_fragments_follow_the_chosen_presentation(many, layout_value, path, flights):
    """the list fragment and the Load more fragment carry each flight once under one
    presentation, in that presentation's list alone"""
    status, _, markup = _request(many, path, layout_value)
    assert status == 200
    _assert_each_served(markup, 1, flights)
    doc = parse_html(markup)
    assert bool(doc.select(".history-cards")) == (layout_value == "cards")
    assert bool(doc.select("tr[data-flight-row]")) == (layout_value == "table")


@pytest.mark.parametrize("path", ["/flights?part=list", "/flights?part=new&more=1"])
def test_the_list_fragments_serve_both_lists_without_a_display_preference(many, path):
    """the fragments keep serving both lists when the browser has told nothing"""
    _, _, markup = _request(many, path)
    counts = _identity_counts(markup)
    assert counts and set(counts.values()) == {2}


def test_the_page_token_follows_the_presentation_so_a_tick_never_gets_a_stale_304(pictured):
    """the change token of the page differs for each presentation: a freshness tick that
    carries the token of the page served to a visit with no preference still gets the page
    (not a 304) once the cookie names a presentation"""
    tokens = {}
    for value in (None,) + _LAYOUT_VALUES:
        status, headers, _ = _request(pictured, "/flights", value)
        assert status == 200
        tokens[value] = headers["ETag"]
    assert len(set(tokens.values())) == 3
    for value in _LAYOUT_VALUES:
        status, _, body = _request(
            pictured, "/flights", value,
            extra_headers={"X-Requested-With": "freshness", "If-None-Match": tokens[None]})
        assert status == 200 and body
        status, _, body = _request(
            pictured, "/flights", value,
            extra_headers={"X-Requested-With": "freshness", "If-None-Match": tokens[value]})
        assert status == 304 and not body


def test_one_list_makes_the_page_lighter(many):
    """a page carrying one list is clearly smaller than the one carrying both"""
    both = len(_request(many, "/flights")[2])
    for value in _LAYOUT_VALUES:
        assert len(_request(many, "/flights", value)[2]) < both * 0.7, value


@pytest.mark.parametrize("layout_value", [None] + list(_LAYOUT_VALUES))
def test_a_page_the_browser_may_keep_is_keyed_by_the_cookie_that_carries_the_preference(
        pictured, layout_value):
    """the one response a browser may hold for a moment (the prefetch of a destination) names
    the whole Cookie header as its key, so the page of one presentation never answers a
    request that carries another"""
    status, headers, _ = _request(
        pictured, "/flights", layout_value, extra_headers={"X-Requested-With": "prefetch"})
    assert status == 200
    assert headers["Vary"] == "Cookie" and "max-age=" in headers["Cache-Control"]


def test_a_registration_reads_with_its_hyphen_as_on_the_frame(make_app_server):
    """a light aircraft's call sign is its registration: the list writes "F-HANN" as the frame's
    picture does, keeps an airline call sign as it is, and a search with either spelling finds it"""
    doc = _doc_for(make_app_server, [
        _event("2026-09-03T20:55:00+00:00", callsign="FHANN", hex_="39c1a2"),
        _event("2026-09-03T20:40:00+00:00")])
    text = doc.select_one(".history-cards").text()
    assert "F-HANN" in text and "FHANN" not in text and "TVF49NS" in text
    for query in ("F-HANN", "fhann"):
        found = _doc_for(make_app_server, [
            _event("2026-09-03T20:55:00+00:00", callsign="FHANN", hex_="39c1a2"),
            _event("2026-09-03T20:40:00+00:00")], path="/flights?q=" + query)
        assert len(found.select(".history-cards li.history-card")) == 1
