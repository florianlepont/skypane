# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's style, colour and last pages: each choice is one of the
page's pictures, saved to the frame's own settings and counted as done even
when it is the default; the last page opens once every choice is made,
lets the frame show its picture, waits during an update, and "See my frame"
closes the wizard on the frame's Home. Every assertion reads served
answers or the frame's own files."""
import json
import os
import urllib.parse

import pytest

from companion import firmware_frames
from companion.pages import wizard_look_page, wizard_ready_page
from companion.test_welcome_helpers import (
    INVITED, english_and_fresh_throttles, owned_by, seed_rig, sign_in_and_claim,
    welcome_cookie)
from companion.wizard import steps
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import device_config, device_dirs, fleet_db, wizard_state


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
    """Sign in as the invited, already named person from the welcome link;
    (session, device id, the frame's directory)."""
    status, headers, session = sign_in_and_claim(
        rig, INVITED, "auth0|camille", welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, INVITED)
    directory = os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, device[0])
    # The place step has its own tests (test_wizard_place.py).
    wizard_state.mark_chosen(directory, "place")
    return session, device[0], directory


def _get(rig, path, session):
    status, headers, body = http_request(rig.server.url(path), cookie=session)
    return status, headers, parse_html(body.decode("utf-8")) if status == 200 else None


def _post(rig, session, path, fields, csrf=True):
    data = with_csrf(session, fields) if csrf else urllib.parse.urlencode(fields).encode()
    return http_request(
        rig.server.url(path), method="POST", cookie=session, data=data,
        extra_headers={"Origin": rig.server.base_url()})


def _config(directory):
    with open(os.path.join(directory, device_dirs.CONFIG_FILENAME)) as fh:
        return json.load(fh)


def _choose(rig, session, layout_id="a", colour_id="grey"):
    assert _post(rig, session, wizard_look_page.STYLE_ROUTE, {"layout": layout_id})[0] == 303
    assert _post(rig, session, wizard_look_page.COLOUR_ROUTE, {"theme": colour_id})[0] == 303


def test_the_style_page_shows_the_four_layouts_on_the_frame_s_own_previews(rig):
    session, device, _directory = _claimed(rig)
    status, headers, _p = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_look_page.STYLE_ROUTE
    status, _h, page = _get(rig, wizard_look_page.STYLE_ROUTE, session)
    assert status == 200 and page.select_one("h1").text() == "Choose a style"
    assert page.select_one(".wizard-step-no").text() == "Step 7 of 8"
    assert page.select_one("a.wizard-back").attrs["href"] == "/start/place"
    radios = page.select('.wizard-tiles--2 input[type="radio"][name="layout"]')
    assert [r.attrs["value"] for r in radios] == ["classic", "a", "b", "c"]
    assert [r.attrs["value"] for r in radios if "checked" in r.attrs] == ["b"]
    names = [label.text() for label in page.select(".wizard-tile span")]
    assert names == ["Classic", "Nose and tail", "Whole aircraft", "Letters on top"]
    for layout_id, img in zip(("classic", "a", "b", "c"), page.select(".wizard-tile img")):
        src = img.attrs["src"]
        assert src.startswith("/devices/%s/frame-preview/" % device), src
        assert "layout=%s" % layout_id in src and "size=small" in src
        status, _h, _b = http_request(rig.server.url(src), cookie=session)
        assert status == 200


def test_style_then_colour_save_to_the_frame_and_lead_to_the_last_page(rig):
    session, _device, directory = _claimed(rig)
    status, headers, _b = _post(rig, session, wizard_look_page.STYLE_ROUTE, {"layout": "a"})
    assert status == 303 and headers["Location"] == wizard_look_page.COLOUR_ROUTE
    assert _config(directory)["layout"] == "a"
    status, _h, page = _get(rig, wizard_look_page.COLOUR_ROUTE, session)
    assert page.select_one("h1").text() == "Choose a colour"
    assert page.select_one("a.wizard-back").attrs["href"] == wizard_look_page.STYLE_ROUTE
    radios = page.select('.wizard-tiles--3 input[type="radio"][name="theme"]')
    assert [r.attrs["value"] for r in radios] == [
        "white", "grey", "blue_light", "red_light", "yellow_light"]
    assert all("layout=a" in img.attrs["src"] for img in page.select(".wizard-tile img"))
    status, headers, _b = _post(rig, session, wizard_look_page.COLOUR_ROUTE, {"theme": "grey"})
    assert status == 303 and headers["Location"] == wizard_ready_page.READY_ROUTE
    assert _config(directory)["theme"] == "grey"
    assert wizard_state.chosen(directory) == {"place", "style", "colour"}


def test_the_default_layout_counts_as_a_choice(rig):
    session, _device, directory = _claimed(rig)
    _choose(rig, session, layout_id="b")
    assert device_config.load_device_config(directory)["layout"] == "b"
    status, headers, _p = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_ready_page.READY_ROUTE


@pytest.mark.parametrize("path,fields", [
    (wizard_look_page.STYLE_ROUTE, {"layout": "a_diagonal"}),
    (wizard_look_page.STYLE_ROUTE, {}),
    (wizard_look_page.COLOUR_ROUTE, {"theme": "black"}),
])
def test_a_value_outside_the_pictures_is_refused_and_nothing_is_saved(rig, path, fields):
    session, _device, directory = _claimed(rig)
    status, _h, body = _post(rig, session, path, fields)
    page = parse_html(body.decode("utf-8"))
    assert status == 400 and page.select_one(".field-error").text() == "Pick one of the pictures."
    assert wizard_state.chosen(directory) == {"place"}
    assert not os.path.exists(os.path.join(directory, device_dirs.CONFIG_FILENAME)) or (
        "layout" not in _config(directory))


def test_a_choice_needs_the_anti_forgery_token(rig):
    session, _device, directory = _claimed(rig)
    status, _h, _b = _post(rig, session, wizard_look_page.STYLE_ROUTE, {"layout": "a"}, csrf=False)
    assert status == 403 and wizard_state.chosen(directory) == {"place"}


def test_the_last_page_waits_for_the_choices(rig):
    session, _device, directory = _claimed(rig)
    status, headers, _p = _get(rig, wizard_ready_page.READY_ROUTE, session)
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    assert wizard_state.shows_continue(directory)


def test_the_last_page_lets_the_frame_show_its_picture_and_see_my_frame_ends(rig):
    session, device, directory = _claimed(rig)
    _choose(rig, session)
    status, _h, page = _get(rig, wizard_ready_page.READY_ROUTE, session)
    assert status == 200 and page.select_one("h1").text() == "It's ready"
    assert page.select_one(".wizard-step-no").text() == "Step 8 of 8"
    assert len(page.select(".wizard-steps span.is-done")) == 8
    assert page.select_one("a.wizard-back").attrs["href"] == wizard_look_page.COLOUR_ROUTE
    src = page.select_one("img.wizard-picture").attrs["src"]
    assert "/frame-preview/grey.png" in src and "layout=a" in src and "size=large" in src
    assert not page.select('meta[http-equiv="refresh"]')
    assert not wizard_state.shows_continue(directory)
    status, headers, _b = _post(rig, session, wizard_ready_page.READY_ROUTE, {})
    assert status == 303 and headers["Location"] == "/devices/%s/" % device
    assert not wizard_state.is_open(directory)
    status, _h, _p = _get(rig, "/devices/%s/" % device, session)
    assert status == 200


def test_once_the_frame_showed_its_picture_the_wizard_ends_by_itself(rig):
    session, device, directory = _claimed(rig)
    _choose(rig, session)
    assert _get(rig, wizard_ready_page.READY_ROUTE, session)[0] == 200
    wizard_state.note_first_image(directory)
    status, headers, _p = _get(rig, "/devices/%s/" % device, session)
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    status, headers, _p = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == "/devices/%s/" % device
    assert not wizard_state.is_open(directory)


def test_during_an_update_the_last_page_says_one_moment_and_reloads(rig, monkeypatch):
    session, _device, directory = _claimed(rig)
    _choose(rig, session)
    monkeypatch.setattr(
        firmware_frames, "frame_update_for",
        lambda ctx, device: {"owner_state": "pending", "held": None})
    status, _h, page = _get(rig, wizard_ready_page.READY_ROUTE, session)
    assert status == 200 and page.select_one("h1").text() == "One moment"
    assert page.select_one('[role="progressbar"]') is not None
    assert page.select_one("img.wizard-picture--waiting") is not None
    assert not page.select("form")
    assert page.select_one('meta[http-equiv="refresh"]').attrs["content"] == "15"
    # A stuck update never holds the page.
    since = wizard_state.choices_done_at(directory)
    with open(os.path.join(directory, wizard_state.WIZARD_FILENAME)) as fh:
        data = json.load(fh)
    data["choices_done_at"] = since - 21 * 60
    with open(os.path.join(directory, wizard_state.WIZARD_FILENAME), "w") as fh:
        json.dump(data, fh)
    status, _h, page = _get(rig, wizard_ready_page.READY_ROUTE, session)
    assert page.select_one("h1").text() == "It's ready"


def test_french_pages(rig):
    session, _device, _directory = _claimed(rig)
    cookie = session + "; sp_ui_lang=fr"
    status, _h, body = http_request(rig.server.url(wizard_look_page.STYLE_ROUTE), cookie=cookie)
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Choisissez un style"
    assert [s.text() for s in page.select(".wizard-tile span")] == [
        "Classique", "Nez et queue", "Avion entier", "Lettres en haut"]
    _choose(rig, session)
    status, _h, body = http_request(rig.server.url(wizard_ready_page.READY_ROUTE), cookie=cookie)
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "C’est prêt"
    assert page.select_one("button").text() == "Voir mon cadre"


def test_on_the_frame_s_network_finish_hands_the_phone_back_to_the_frame(rig, monkeypatch):
    session, _device, directory = _claimed(rig)
    _choose(rig, session)
    # The frame cannot update while it shares its network: no "One moment".
    monkeypatch.setattr(
        firmware_frames, "frame_update_for",
        lambda ctx, device: {"owner_state": "pending", "held": None})
    on_frame = session + "; sp_frame_net=1"
    status, _h, page = _get(rig, wizard_ready_page.READY_ROUTE, on_frame)
    assert status == 200 and page.select_one("h1").text() == "It's ready"
    assert page.select_one("form button").text() == "Finish"
    status, headers, body = _post(rig, on_frame, wizard_ready_page.READY_ROUTE, {})
    assert status == 200
    page = parse_html(body.decode("utf-8"))
    assert page.select_one('meta[http-equiv="refresh"]').attrs["content"] == (
        "0;url=http://192.168.4.1/fin")
    assert page.select_one("a.btn").attrs["href"] == "http://192.168.4.1/fin"
    assert "sp_frame_net=;" in headers["Set-Cookie"] and "Max-Age=0" in headers["Set-Cookie"]
    assert not wizard_state.is_open(directory)
