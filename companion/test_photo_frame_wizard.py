# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started wizard of a newly claimed frame that shows photos:
name, frame name, then the ready page, never the place, style or colour
pages; those answer /start and save nothing. Plane and Both frames walk every
step. Every assertion reads served answers or the frame's own files."""
import os

import pytest

import frame_profile_support
from companion.pages import (
    wizard_frame_name_page as frame_name_page, wizard_look_page as look_page,
    wizard_place_page as place_page, wizard_ready_page as ready_page)
from companion.test_welcome_helpers import (
    INVITED, english_and_fresh_throttles, owned_by, seed_rig, sign_in_and_claim,
    welcome_cookie)
from companion.wizard import steps
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import device_dirs, fleet_db, wizard_state

PLANE_PAGES = (
    place_page.PLACE_ROUTE, place_page.NEAR_ROUTE, place_page.AIRPORT_ROUTE,
    look_page.STYLE_ROUTE, look_page.COLOUR_ROUTE)
PLANE_POSTS = (
    (place_page.PLACE_ROUTE, {"mode": "position", "latitude": "48.7", "longitude": "2.4",
                              "radius_km": "10", "place_label": "Orly"}),
    (look_page.STYLE_ROUTE, {look_page.LAYOUT_FIELD: look_page.LAYOUT_IDS[-1]}),
    (look_page.COLOUR_ROUTE, {look_page.COLOUR_FIELD: look_page.COLOUR_IDS[-1]}),
)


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


def _claimed(rig, profile):
    status, headers, session = sign_in_and_claim(
        rig, INVITED, "auth0|camille", welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, INVITED)
    if profile is not None:
        frame_profile_support.set_frame_profile(rig.state_dir, device[0], profile)
    return session, os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, device[0])


def _get(rig, session, path):
    status, headers, body = http_request(rig.server.url(path), cookie=session)
    return status, headers, parse_html(body.decode("utf-8")) if status == 200 else None


def _post(rig, session, path, fields):
    status, headers, _body = http_request(
        rig.server.url(path), method="POST", cookie=session,
        data=with_csrf(session, fields), extra_headers={"Origin": rig.server.base_url()})
    return status, headers


def _start(rig, session):
    status, headers, _p = _get(rig, session, steps.START_ROUTE)
    assert status == 303
    return headers["Location"]


def _files(directory):
    found = {}
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and not name.startswith(("history.db", "fast_checkins", ".")):
            with open(path, "rb") as fh:
                found[name] = fh.read()
    return found


def test_a_photo_frame_goes_from_frame_name_to_ready(rig):
    session, directory = _claimed(rig, "photo")
    assert _start(rig, session) == frame_name_page.FRAME_NAME_ROUTE
    status, headers = _post(rig, session, frame_name_page.FRAME_NAME_ROUTE,
                            {frame_name_page.NAME_FIELD: "Salon"})
    assert (status, headers["Location"]) == (303, ready_page.READY_ROUTE)
    assert _start(rig, session) == ready_page.READY_ROUTE
    status, _h, page = _get(rig, session, ready_page.READY_ROUTE)
    assert status == 200
    assert page.select_one("a.wizard-back").attrs["href"] == frame_name_page.FRAME_NAME_ROUTE
    assert not {"place", "style", "colour"} & set(wizard_state.chosen(directory))


@pytest.mark.parametrize("path", PLANE_PAGES)
def test_a_plane_page_of_a_photo_frame_s_wizard_answers_start(rig, path):
    session, _directory = _claimed(rig, "photo")
    status, headers, _p = _get(rig, session, path)
    assert (status, headers["Location"]) == (303, steps.START_ROUTE)


@pytest.mark.parametrize("path, fields", PLANE_POSTS)
def test_a_plane_choice_posted_for_a_photo_frame_saves_nothing(rig, path, fields):
    session, directory = _claimed(rig, "photo")
    before_files, before_chosen = _files(directory), wizard_state.chosen(directory)
    status, headers = _post(rig, session, path, fields)
    assert (status, headers["Location"]) == (303, steps.START_ROUTE)
    assert _files(directory) == before_files
    assert wizard_state.chosen(directory) == before_chosen


@pytest.mark.parametrize("profile", [None, "plane", "both"])
def test_plane_and_both_frames_walk_every_step(rig, profile):
    session, _directory = _claimed(rig, profile)
    status, headers = _post(rig, session, frame_name_page.FRAME_NAME_ROUTE,
                            {frame_name_page.NAME_FIELD: "Salon"})
    assert (status, headers["Location"]) == (303, place_page.PLACE_ROUTE)
    assert _start(rig, session) == place_page.PLACE_ROUTE
    status, _h, page = _get(rig, session, look_page.STYLE_ROUTE)
    assert status == 200
    assert page.select_one("a.wizard-back").attrs["href"] == place_page.PLACE_ROUTE
    status, headers = _post(rig, session, look_page.STYLE_ROUTE,
                            {look_page.LAYOUT_FIELD: look_page.LAYOUT_IDS[0]})
    assert (status, headers["Location"]) == (303, look_page.COLOUR_ROUTE)


def test_the_step_order_skips_the_plane_steps_only_for_photos():
    assert steps.next_route("frame_name", photo=True) == ready_page.READY_ROUTE
    assert steps.previous_route(steps.READY_KEY, photo=True) == frame_name_page.FRAME_NAME_ROUTE
    assert steps.next_route("frame_name") == place_page.PLACE_ROUTE
    assert steps.previous_route(steps.READY_KEY) == look_page.COLOUR_ROUTE
