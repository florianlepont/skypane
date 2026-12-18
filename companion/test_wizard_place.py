# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Which planes?" step: the choice, the address page, "How
far?", the airport search and "Which runway?"; both ways save through the
Location page's rules to this frame only and lead to the style step, and a
refused place answers on its own page. Every assertion reads served
answers, the frame's own files or fleet.db."""
import json
import os
import urllib.parse

import pytest

from companion.pages import wizard_look_page, wizard_place_page as place_page
from companion.test_welcome_helpers import (
    INVITED, english_and_fresh_throttles, owned_by, seed_rig, sign_in_and_claim,
    welcome_cookie)
from companion.wizard import steps
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import detection, device_config, device_dirs, fleet_db, wizard_state

ORLY = (48.7262, 2.3652)


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    english_and_fresh_throttles()
    yield


@pytest.fixture
def rig(auth0_rig):
    rig = seed_rig(auth0_rig)
    conn = fleet_db.connect(rig.state_dir)
    try:
        user = fleet_db.get_user_by_email(conn, INVITED)
        fleet_db.set_user_names(conn, user["id"], "Camille", "Martin")
        conn.commit()
    finally:
        conn.close()
    return rig


def _claimed(rig):
    status, headers, session = sign_in_and_claim(
        rig, INVITED, "auth0|camille", welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, INVITED)
    directory = os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, device[0])
    # The frame name step has its own tests (test_wizard_frame_name.py).
    wizard_state.mark_chosen(directory, "frame_name")
    return session, device[0], directory


def _get(rig, path, session):
    status, headers, body = http_request(rig.server.url(path), cookie=session)
    page = parse_html(body.decode("utf-8")) if headers.get(
        "Content-Type", "").startswith("text/html") else None
    return status, headers, page


def _post(rig, session, fields, csrf=True):
    data = with_csrf(session, fields) if csrf else urllib.parse.urlencode(fields).encode()
    status, headers, body = http_request(
        rig.server.url(place_page.PLACE_ROUTE), method="POST", cookie=session, data=data,
        extra_headers={"Origin": rig.server.base_url()})
    page = parse_html(body.decode("utf-8")) if status != 303 else None
    return status, headers, page


def _detection(directory):
    return detection.current_selection(device_config.load_device_config(directory))


def _location_id(rig, device):
    conn = fleet_db.connect(rig.state_dir)
    try:
        return fleet_db.get_device(conn, device)["location_id"]
    finally:
        conn.close()


def test_the_step_opens_on_the_choice_around_me_first(rig):
    session, _device, _directory = _claimed(rig)
    status, headers, _p = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == place_page.PLACE_ROUTE
    status, _h, page = _get(rig, place_page.PLACE_ROUTE, session)
    assert status == 200 and page.select_one("h1").text() == "Which planes?"
    assert page.select_one(".wizard-step-no").text() == "Step 7 of 10"
    assert page.select_one("a.wizard-back").attrs["href"] == "/start/frame-name"
    cards = page.select("a.wizard-choice")
    assert [c.attrs["href"] for c in cards] == [place_page.NEAR_ROUTE, place_page.AIRPORT_ROUTE]
    assert cards[0].select_one("b").text() == "The ones around me"


def test_the_address_page_may_search_and_locate_and_works_without_scripts(rig):
    session, _device, _directory = _claimed(rig)
    status, headers, page = _get(rig, place_page.NEAR_ROUTE, session)
    assert status == 200 and page.select_one("h1").text() == "Where is the frame?"
    assert "https://nominatim.openstreetmap.org" in headers["Content-Security-Policy"]
    assert headers["Permissions-Policy"] == "geolocation=(self)"
    manual = page.select_one("form[data-near-manual]")
    assert manual.attrs["action"] == place_page.RADIUS_ROUTE
    assert [i.attrs["name"] for i in manual.select("input")] == ["lat", "lon"]


def test_how_far_shows_the_map_and_the_slider_around_the_place(rig):
    session, _device, _directory = _claimed(rig)
    path = place_page.RADIUS_ROUTE + "?" + urllib.parse.urlencode(
        {"lat": ORLY[0], "lon": ORLY[1], "label": "<b>12 rue des Lilas</b>, Orly"})
    status, headers, page = _get(rig, path, session)
    assert status == 200 and page.select_one("h1").text() == "How far?"
    assert "https://tile.openstreetmap.org" in headers["Content-Security-Policy"]
    assert page.select_one(".wizard-sheet__head p").text() == (
        "Around <b>12 rue des Lilas</b>, Orly.")
    assert not page.select(".wizard-sheet__head p b")
    slider = page.select_one('input[type="range"][name="radius_km"]')
    assert (slider.attrs["min"], slider.attrs["max"], slider.attrs["value"]) == ("2", "28", "9")
    assert page.select_one("[data-radius-readout]").text() == "9 km"
    assert page.select_one("a.wizard-map__credit").text() == "© OpenStreetMap"
    assert page.select_one("a.wizard-back").attrs["href"] == place_page.NEAR_ROUTE


def test_how_far_refuses_a_place_outside_france(rig):
    session, _device, _directory = _claimed(rig)
    status, _h, page = _get(rig, place_page.RADIUS_ROUTE + "?lat=51.5&lon=-0.12", session)
    assert status == 400 and page.select_one("h1").text() == "Where is the frame?"
    assert page.select_one(".field-error").text() == (
        "This place cannot be used. Choose another one.")


def test_around_me_saves_the_position_and_radius_and_moves_on(rig):
    session, device, directory = _claimed(rig)
    status, headers, _p = _post(rig, session, {
        "mode": "position", "latitude": "%.6f" % ORLY[0], "longitude": "%.6f" % ORLY[1],
        "radius_km": "12", "place_label": "12 rue des Lilas, Orly"})
    assert status == 303 and headers["Location"] == wizard_look_page.STYLE_ROUTE
    assert _detection(directory) == {"mode": "position", "radius_km": 12}
    assert _location_id(rig, device) is not None
    assert "place" in wizard_state.chosen(directory)


def test_the_airport_search_lists_matches_and_leads_to_the_runways(rig):
    session, _device, _directory = _claimed(rig)
    status, _h, page = _get(rig, place_page.AIRPORT_ROUTE + "?q=orly", session)
    assert status == 200 and page.select_one("h1").text() == "Which airport?"
    shown = [row for row in page.select("a.wizard-row") if "hidden" not in row.attrs]
    assert [row.attrs["href"] for row in shown] == [place_page.RUNWAY_ROUTE + "?airport=LFPO"]
    assert shown[0].select_one(".wizard-row__chip").text() == "ORY"
    _s, _h, page = _get(rig, place_page.AIRPORT_ROUTE + "?q=zzzz", session)
    assert page.select_one(".wizard-note").text() == "No airport found."


def test_which_runway_draws_the_airport_and_checks_the_current_one(rig):
    session, _device, _directory = _claimed(rig)
    status, _h, page = _get(rig, place_page.RUNWAY_ROUTE + "?airport=LFPO", session)
    assert status == 200 and page.select_one("h1").text() == "Which runway?"
    radios = page.select('input[type="radio"][name="runway"]')
    assert [r.attrs["value"] for r in radios] == ["02/20", "06/24", "07/25"]
    # The runway the frame follows now, at this airport.
    assert [r.attrs["value"] for r in radios if "checked" in r.attrs] == ["07/25"]
    lines = json.loads(page.select_one("[data-wizard-map]").attrs["data-runways"])
    assert [line["id"] for line in lines] == ["02/20", "06/24", "07/25"]
    status, headers, _p = _get(rig, place_page.RUNWAY_ROUTE + "?airport=XXXX", session)
    assert status == 303 and headers["Location"] == place_page.AIRPORT_ROUTE


def test_an_airport_runway_is_saved_and_a_refused_one_answers_on_its_page(rig):
    session, _device, directory = _claimed(rig)
    status, _h, page = _post(
        rig, session, {"mode": "runway", "airport": "LFPO", "runway": "99/99"})
    assert status == 400 and page.select_one("h1").text() == "Which runway?"
    assert page.select_one(".field-error") is not None
    assert "place" not in wizard_state.chosen(directory)
    status, headers, _p = _post(
        rig, session, {"mode": "runway", "airport": "LFPO", "runway": "02/20"})
    assert status == 303 and headers["Location"] == wizard_look_page.STYLE_ROUTE
    assert _detection(directory) == {"mode": "runway", "airport": "LFPO", "runway": "02/20"}


def test_the_save_needs_the_anti_forgery_token(rig):
    session, _device, directory = _claimed(rig)
    status, _h, _p = _post(
        rig, session, {"mode": "runway", "airport": "LFPO", "runway": "02/20"}, csrf=False)
    assert status == 403 and "place" not in wizard_state.chosen(directory)


def test_french_choice_page(rig):
    session, _device, _directory = _claimed(rig)
    _s, _h, body = http_request(
        rig.server.url(place_page.PLACE_ROUTE), cookie=session + "; sp_ui_lang=fr")
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text().replace("\u00a0", " ") == "Quels avions afficher ?"
    assert [b.text() for b in page.select(".wizard-choice b")] == [
        "Ceux autour de moi", "Ceux d’un aéroport"]


def test_the_runway_chips_name_the_runway_as_home_and_location_do(rig):
    session, _device, _directory = _claimed(rig)
    _s, _h, page = _get(rig, place_page.RUNWAY_ROUTE + "?airport=LFPO", session)
    assert [c.text() for c in page.select(".wizard-chip span")] == [
        "02/20 \u00b7 Runway 2", "06/24 \u00b7 Runway 4", "07/25 \u00b7 Runway 3"]
    _s, _h, page = _get(rig, place_page.RUNWAY_ROUTE + "?airport=LFPG", session)
    assert all("Runway" not in c.text() for c in page.select(".wizard-chip span"))


def test_airport_names_are_french_on_a_french_page(rig):
    session, _device, _directory = _claimed(rig)
    french = session + "; sp_ui_lang=fr"
    _s, _h, body = http_request(rig.server.url(place_page.AIRPORT_ROUTE + "?q=orly"), cookie=french)
    page = parse_html(body.decode("utf-8"))
    shown = [row for row in page.select("a.wizard-row") if "hidden" not in row.attrs]
    assert shown[0].select_one("b").text() == "Aéroport de Paris-Orly"
    _s, _h, body = http_request(
        rig.server.url(place_page.RUNWAY_ROUTE + "?airport=LFPO"), cookie=french)
    page = parse_html(body.decode("utf-8"))
    assert "Aéroport de Paris-Orly" in page.select_one(".wizard-sheet__head p").text()
    assert [c.text() for c in page.select(".wizard-chip span")][-1] == "07/25 \u00b7 Piste 3"
    _s, _h, page = _get(rig, place_page.AIRPORT_ROUTE + "?q=orly", session)
    shown = [row for row in page.select("a.wizard-row") if "hidden" not in row.attrs]
    assert shown[0].select_one("b").text() == "Paris-Orly Airport"
