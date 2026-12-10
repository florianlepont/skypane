# SPDX-License-Identifier: AGPL-3.0-only
"""The flight-number slot shows the IATA number, else the aircraft
registration, else the ICAO callsign, in every layout on both panel sizes."""
import itertools

import pytest

from server import hardware
from server.plane import detect
from server.plane.render import identifier, layout

LEGACY = hardware.get_profile(hardware.LEGACY_KEY)
EE04 = hardware.get_profile(hardware.EVALUATION_KEY, {hardware.SECOND_ENV_VAR: "1"})
ROUTE = {
    "airline_name": "Air France", "origin_iata": "ORY", "origin_city": "Paris",
    "destination_iata": "JFK", "destination_city": "New York", "callsign_iata": "AF1380",
}
NO_IATA = dict(ROUTE, callsign_iata=None)
FLIGHT = {"hex": "3985a7", "callsign": "AFR12AB", "registration": "F-HNCO", "aircraft_type": "B738"}
BARE = {"hex": "3985a7", "aircraft_type": "B738"}

# (panel, layout id): the classic layout and the four giant ones.
PANELS = [("13.3", LEGACY), ("7.3", EE04)]
LAYOUTS = [None, "a", "b", "c", "a_diagonal"]


def _canvas(profile, layout_id, flight, route):
    return layout.build_canvas(flight, "departing", route=route, profile=profile, layout=layout_id)


def test_the_chooser_follows_the_one_two_three_order():
    assert identifier.flight_identifier(FLIGHT, ROUTE) == "AF1380"
    assert identifier.flight_identifier(FLIGHT, NO_IATA) == "F-HNCO"
    assert identifier.flight_identifier(dict(FLIGHT, registration=None), NO_IATA) == "AFR12AB"
    assert identifier.flight_identifier(dict(FLIGHT, registration="  "), None) == "AFR12AB"
    assert identifier.flight_identifier(BARE, NO_IATA) is None
    assert identifier.flight_identifier(None, None) is None
    assert identifier.flight_identifier(FLIGHT, {"callsign_iata": 12345}) == "F-HNCO"


@pytest.mark.parametrize("layout_id", LAYOUTS)
@pytest.mark.parametrize("panel,profile", PANELS)
def test_each_case_draws_its_own_text_and_the_image_is_stable(panel, profile, layout_id):
    cases = {
        "iata": (FLIGHT, ROUTE),
        "registration": (FLIGHT, NO_IATA),
        "callsign": (dict(FLIGHT, registration=None), NO_IATA),
        "nothing": (BARE, NO_IATA),
    }
    images = {name: _canvas(profile, layout_id, *args).tobytes() for name, args in cases.items()}
    assert len(set(images.values())) == 4
    for name, args in cases.items():
        assert _canvas(profile, layout_id, *args).tobytes() == images[name]
    # An IATA number wins over the other two without changing the picture.
    assert _canvas(profile, layout_id, dict(BARE, callsign="X1"), ROUTE).tobytes() == images["iata"]
    assert _canvas(profile, layout_id, dict(FLIGHT, registration="D-AIUA"), ROUTE).tobytes() == images["iata"]


@pytest.mark.parametrize("layout_id", LAYOUTS)
@pytest.mark.parametrize("panel,profile", PANELS)
@pytest.mark.parametrize("registration,callsign", [
    ("F-HNCO", "AFR12AB"), ("N12345", "UAL1234"), ("OO-ABCD", "EZY1234"), ("D-AIUA", "DLH7XY"),
])
def test_long_identifiers_fit_in_every_layout(panel, profile, layout_id, registration, callsign):
    for flight in (dict(FLIGHT, registration=registration), dict(FLIGHT, registration=None, callsign=callsign)):
        # A clipped or overlapping draw raises inside the renderer.
        _canvas(profile, layout_id, flight, NO_IATA)


@pytest.mark.parametrize("layout_id", LAYOUTS)
def test_the_fallback_stays_inside_the_visible_window_of_the_7_3_inch_panel(layout_id):
    window = EE04.visible_window
    assert window is not None
    box = (window.x, window.y, window.x + window.width, window.y + window.height)
    with_number = _canvas(EE04, layout_id, FLIGHT, ROUTE)
    with_fallback = _canvas(EE04, layout_id, FLIGHT, NO_IATA)
    changed = [
        (x, y) for x, y in itertools.product(range(EE04.width), range(EE04.height))
        if with_number.getpixel((x, y)) != with_fallback.getpixel((x, y))]
    assert changed
    assert all(box[0] <= x < box[2] and box[1] <= y < box[3] for x, y in changed)


def test_detection_carries_a_clean_registration():
    def selection(r):
        return detect._normalise_selection({"hex": "x", "flight": "AFR12AB ", "r": r})

    assert selection(" f-hnco ")["registration"] == "F-HNCO"
    assert selection("F-HNCO")["callsign"] == "AFR12AB"
    for bad in (None, "", "   ", 42, "A", "has space", "X" * 11, "BAD/REG", "-ABC"):
        assert selection(bad)["registration"] is None
    assert "registration" in detect._normalise_selection({"hex": "x"})
