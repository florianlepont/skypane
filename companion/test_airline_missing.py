# SPDX-License-Identifier: AGPL-3.0-only
"""The airlines still to illustrate in the Airlines editor's one list: a badge on the airline's row
says how many pictures it needs, one add button per seen aircraft family on the opened row's type
rows, one "type to choose" button for an airline with no sighting and no artwork; the chip and the
rows agree; an upload lowers the badge and clears it with the last picture. Checked over HTTP
against a real server."""
import html
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

import companion.test_companion_app_helpers as cah
import fleet_console_support as fx
from companion_app_server import InProcessAppServer, http_request, with_csrf_part
from server import history_db
from server.plane import illustrations, manual_resolutions

EDITOR = "/airlines/manage"
GROUP = re.compile(r'<tbody class="airline-group" id="airline-[^"]*".*?</tbody>', re.S)
SUBROW = re.compile(r'<tr class="airlines-subrow".*?</tr>', re.S)
BADGE = re.compile(r'<span class="airlines-todo">(\d+) (?:to illustrate|à illustrer)</span>')
TYPES_SRC = re.compile(r'data-types-src="([^"]*)"')
SIGHTINGS = (
    ("Emirates", "A388", 4), ("Emirates", "B77W", 2),
    ("Korean Air", "AN24", 1), ("Korean Air", "B748", 3))


def _seed_sightings(state_dir, sightings):
    now = datetime.now(timezone.utc)
    number = 0
    with history_db.open_db(state_dir) as conn:
        for airline, code, count in sightings:
            for _ in range(count):
                number += 1
                history_db.record_runway_event(
                    conn, ts=(now - timedelta(hours=number)).isoformat(), hex="ms%04d" % number,
                    callsign="XXX%03d" % number, aircraft_type=code,
                    confirmed_state="departing", airline=airline)


def _put_picture(state_dir, key):
    path = illustrations.override_path_for_key(key, state_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"\x89PNG")


@pytest.fixture
def missing(tmp_path):
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir, default_frame=False)
    fx.seed_fleet(state_dir)
    # The editor reads the frame its plain path stands for, so the sightings
    # and pictures belong in that frame's own directory.
    frame_dir = server.frame_dir
    _seed_sightings(frame_dir, SIGHTINGS)
    cookie = fx.admin_cookie(state_dir)

    def get(lang="en"):
        status, _h, raw = http_request(
            server.url(EDITOR), cookie=cookie, extra_headers={"Accept-Language": lang})
        assert status == 200
        return raw.decode("utf-8")

    get.server, get.cookie = server, cookie
    yield frame_dir, get
    server.stop()


def _groups(page):
    """`{airline name: markup of its group}` of every row of the one list."""
    found = {}
    for group in GROUP.findall(page):
        name = re.search(r'class="airlines-name(?: [^"]*)?">([^<]*)<', group).group(1)
        found[html.unescape(name)] = group
    return found


def _todo(page):
    """`{airline name: pictures it needs}` of every airline that carries a badge."""
    return {name: int(BADGE.search(group).group(1))
            for name, group in _groups(page).items() if BADGE.search(group)}


def _rows(get, page, name, lang="en"):
    """The type rows of the airline `name`, served the way the chevron loads them."""
    group = _groups(page)[name]
    source = TYPES_SRC.search(group)
    assert source, name
    status, _h, raw = http_request(
        get.server.base_url() + html.unescape(source.group(1)), cookie=get.cookie,
        extra_headers={"Accept-Language": lang})
    assert status == 200
    return SUBROW.findall(raw.decode("utf-8"))


def _text(markup):
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def _chip(page, value):
    return re.search(
        r'<input[^>]*value="%s"[^>]*>.*?</label>' % value, page, re.S).group(0)


def test_the_chip_counts_the_airlines_to_illustrate_in_both_languages(missing):
    _state, get = missing
    page = get()
    todo = _todo(page)
    assert "airlines-missing" not in page
    assert ">%d<" % len(todo) in _chip(page, "missing") and "To illustrate" in _chip(page, "missing")
    # Emirates needs two families, Korean Air two, Finnair the one asked type.
    assert todo["Emirates"] == 2 and todo["Korean Air"] == 2 and todo["Finnair"] == 1
    kinds = re.findall(r'data-filter-kind="([^"]*)"', page)
    assert len([k for k in kinds if "missing" in k.split()]) == len(todo)
    fr = html.unescape(get("fr"))
    assert "À illustrer" in _chip(fr, "missing")
    assert "Connues par leur nom seulement" not in fr and "Known by name only" not in page


def test_one_row_per_seen_family_with_codes_and_views(missing):
    _state, get = missing
    page = get()
    assert "2 to illustrate" in _text(_groups(page)["Emirates"])
    first, second = (_text(r) for r in _rows(get, page, "Emirates"))
    assert "Airbus A380" in first and "A388" in first and "4 views" in first
    assert "Boeing 777" in second and "B77W" in second and "2 views" in second
    for row in _rows(get, page, "Emirates"):
        assert 'data-view-panel-fixed-type="' in row
        assert 'aria-label="Add an illustration for Emirates, ' in row


def test_a_row_button_is_an_icon_with_an_aria_label_and_a_tooltip_and_no_visible_text(missing):
    _state, get = missing
    for lang, aria, tip in (
            ("en", "Add an illustration for Emirates, Airbus A380", "Add artwork"),
            ("fr", "Ajouter une illustration pour Emirates, Airbus A380", "Ajouter une illustration")):
        page = html.unescape(get(lang))
        row = _rows(get, page, "Emirates", lang)[0]
        button = re.search(r'<button[^>]*airlines-act[^>]*>.*?</button>', html.unescape(row), re.S).group(0)
        assert 'aria-label="%s"' % aria in button and 'data-tip="%s"' % tip in button, button
        assert "airlines-act--icon" in button and 'href="#icon-picture-add"' in button
        assert _text(button).strip() == ""


def test_the_type_rows_of_an_airline_follow_its_views(missing):
    _state, get = missing
    rows = _rows(get, get(), "Korean Air")
    assert [("Boeing 747" in r) for r in rows] == [True, False]


def test_an_airline_with_some_artwork_needs_its_missing_families_only(missing):
    state_dir, get = missing
    _put_picture(state_dir, "emirates-a380")
    page = get()
    assert _todo(page)["Emirates"] == 1
    assert "1 to illustrate" in _text(_groups(page)["Emirates"])
    add = [r for r in _rows(get, page, "Emirates") if 'data-view-panel-fixed-type="' in r]
    assert len(add) == 1 and "Boeing 777" in add[0]
    assert "1 à illustrer" in _text(_groups(html.unescape(get("fr")))["Emirates"])


def test_an_airline_with_all_its_families_illustrated_has_no_badge(missing):
    state_dir, get = missing
    _put_picture(state_dir, "emirates-a380")
    _put_picture(state_dir, "emirates-b777")
    page = get()
    assert "Emirates" not in _todo(page) and "Emirates" in _groups(page)


def test_an_airline_with_no_sighting_has_one_button_that_asks_for_the_type(missing):
    _state, get = missing
    page = get()
    group = _groups(page)["Finnair"]
    assert "1 to illustrate" in _text(group)
    assert 'data-view-panel-ask-type=""' in group and "data-view-panel-fixed-type" not in group
    assert 'aria-label="Add an illustration for Finnair, type to choose"' in group
    assert "No sighting yet" not in page and 'class="airlines-ask"' in group
    french = html.unescape(get("fr"))
    assert "Ajouter une illustration pour Finnair, type à choisir" in _groups(french)["Finnair"]
    # an airline with sightings never gets the button
    assert 'class="airlines-ask"' not in _groups(page)["Emirates"]


def test_an_airline_with_artwork_and_no_sighting_has_no_badge(missing):
    state_dir, get = missing
    key = manual_resolutions.illustration_key_for_name("Finnair")
    _put_picture(state_dir, key)
    page = get()
    assert "Finnair" not in _todo(page) and 'class="airlines-ask"' not in _groups(page)["Finnair"]


def test_a_rare_type_is_the_other_row_of_its_airline(missing):
    _state, get = missing
    page = get()
    other = next(r for r in _rows(get, page, "Korean Air") if "AN24" in r)
    assert "Other" in _text(other) and "1 view" in _text(other)
    french = html.unescape(get("fr"))
    assert "Autre" in _text(next(r for r in _rows(get, french, "Korean Air", "fr") if "AN24" in r))
    assert "default_type=AN24" in other


def test_the_menu_of_a_hand_named_airline_is_in_its_row_not_on_its_type_rows(missing):
    state_dir, get = missing
    manual_resolutions.add_entry(state_dir, "ZPH", "Zephyr Air")
    group = _groups(get())["Zephyr Air"]
    assert "ZPH" in group and "Delete my name" in group and ">Rename<" in group
    assert 'href="#rename-airline-' in group and "/airlines/manual-resolutions/ZPH/delete" in group
    assert group.index(">Rename<") < group.index("Delete my name")
    assert 'id="airline-zephyr-air"' in group and "1 to illustrate" in _text(group)
    assert "Supprimer mon nom" in _groups(html.unescape(get("fr")))["Zephyr Air"]


def test_a_hand_named_airline_with_artwork_has_a_row_and_no_badge(missing):
    state_dir, get = missing
    manual_resolutions.add_entry(state_dir, "ZPH", "Zephyr Air")
    _put_picture(state_dir, "zephyr-air")
    page = get()
    assert 'id="airline-zephyr-air"' in page and "Zephyr Air" not in _todo(page)


def test_the_chip_and_the_page_count_use_the_airline_unit(missing):
    _state, get = missing
    page = get()
    groups = set(re.findall(r'data-filter-group="([^"]*)"', page))
    assert ">%d<" % len(groups) in re.search(
        r'<input[^>]*value=""[^>]*data-filter-chip[^>]*>.*?</label>', page, re.S).group(0)
    assert '<caption class="airlines-label">Airlines · %d</caption>' % len(_groups(page)) in page
    assert len(_todo(page)) == len(
        [g for g in re.findall(r'data-filter-kind="([^"]*)"', page) if "missing" in g.split()])


def test_without_a_script_every_family_row_has_a_plain_upload_form(missing):
    _state, get = missing
    page = get()
    for row in _rows(get, page, "Emirates"):
        nojs = row.split('airlines-act-nojs">')[1]
        assert 'method="post"' in nojs and 'enctype="multipart/form-data"' in nojs
        assert "/illustration/emirates-" in nojs and "default_type=" in nojs
        assert 'type="file"' in nojs and "<noscript><button" in nojs
    ask = _groups(page)["Finnair"].split('airlines-act-nojs">')[1]
    assert re.search('action="[^"]*/illustration/finnair.png', ask)
    assert ask.index('<select name="default_type"') < ask.index('type="file"')
    assert "required" in ask.split("</select>")[0]


def _upload(get, path, cookie_png):
    body, content_type = with_csrf_part(
        get.cookie, *cah.encode_multipart(cookie_png, field_name="illustration"))
    return http_request(
        get.server.url(path), method="POST", data=body, cookie=get.cookie,
        content_type=content_type, extra_headers={"Origin": get.server.base_url()})


def _vendored_png():
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "server", "assets", "icons", "illustrations", "vueling-airlines.png")
    with open(path, "rb") as handle:
        return handle.read()


def _action(markup):
    return html.unescape(re.search(r'airlines-act-nojs">.*?action="([^"]*)"', markup, re.S).group(1))


def test_an_upload_lowers_the_badge_and_the_last_one_clears_it(missing):
    _state, get = missing
    before = get()
    count = len(_todo(before))
    first = [r for r in _rows(get, before, "Emirates") if "emirates-a380.png" in r][0]
    status, _headers, _raw = _upload(get, _action(first), _vendored_png())
    assert status == 303
    after = get()
    assert _todo(after)["Emirates"] == 1 and len(_todo(after)) == count
    second = [r for r in _rows(get, after, "Emirates") if 'data-view-panel-fixed-type="' in r][0]
    _upload(get, _action(second), _vendored_png())
    cleared = get()
    assert "Emirates" not in _todo(cleared) and len(_todo(cleared)) == count - 1
    assert ">%d<" % (count - 1) in _chip(cleared, "missing")


def test_an_upload_for_the_row_without_sighting_clears_its_badge(missing):
    _state, get = missing
    status, headers, _raw = _upload(get, "/illustration/finnair.png?default_type=A333", _vendored_png())
    assert status == 303 and "flash=illustration_replaced" in headers["Location"]
    page = get()
    assert "Finnair" not in _todo(page)
    assert re.search(r'<tbody class="airline-group"[^>]*id="airline-finnair"', page)


def _illustrate_everything(get):
    for _round in range(4):
        page = get()
        todo = _todo(page)
        if not todo:
            return
        for name in todo:
            group = _groups(page)[name]
            sources = [group] if 'class="airlines-ask"' in group else _rows(get, page, name)
            for source in sources:
                if 'airlines-act-nojs">' not in source:
                    continue
                action = _action(source)
                _upload(get, action + ("" if "default_type=" in action else "?default_type=A333"),
                        _vendored_png())


def test_the_chip_is_zero_once_everything_is_illustrated(missing):
    _state, get = missing
    _illustrate_everything(get)
    page = get()
    assert _todo(page) == {} and ">0<" in _chip(page, "missing")
    assert "airlines-missing" not in page and "airlines-todo" not in page


def test_there_is_no_separate_section_and_one_table_label(missing):
    _state, get = missing
    page = get()
    assert "airlines-missing" not in page and "Missing illustrations" not in page
    assert "One row per airline and aircraft family" not in page
    assert page.count('<caption class="airlines-label">') == 1
    assert "Illustrations manquantes" not in html.unescape(get("fr"))
