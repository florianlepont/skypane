# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Frame name" step: offered as "<first name>'s frame", saved
like the Rename dialog to this frame only, with an audit row, then on to the
place step; a refused name answers on its own page and stores nothing. Every
assertion reads served answers, the frame's own files or fleet.db."""
import os
import urllib.parse

import pytest

from companion.pages import wizard_frame_name_page as page_module, wizard_place_page
from companion.test_welcome_helpers import (
    INVITED, english_and_fresh_throttles, owned_by, seed_rig, sign_in_and_claim,
    welcome_cookie)
from companion.wizard import steps
from companion_app_server import http_request, with_csrf
from companion_markup import parse_html
from server import device_dirs, fleet_db, wizard_state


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
    return session, device[0], os.path.join(
        rig.state_dir, device_dirs.DEVICES_DIRNAME, device[0])


def _get(rig, session, cookie_extra=""):
    status, headers, body = http_request(
        rig.server.url(page_module.FRAME_NAME_ROUTE), cookie=session + cookie_extra)
    return status, headers, parse_html(body.decode("utf-8")) if status == 200 else None


def _post(rig, session, name, csrf=True):
    fields = {page_module.NAME_FIELD: name}
    data = with_csrf(session, fields) if csrf else urllib.parse.urlencode(fields).encode()
    status, headers, body = http_request(
        rig.server.url(page_module.FRAME_NAME_ROUTE), method="POST", cookie=session,
        data=data, extra_headers={"Origin": rig.server.base_url()})
    return status, headers, parse_html(body.decode("utf-8")) if status != 303 else None


def _stored_name(rig, device):
    return rig.rows("SELECT name FROM devices WHERE id = ?", (device,))[0][0]


def test_the_step_follows_the_name_step_and_offers_the_first_name(rig):
    session, _device, _directory = _claimed(rig)
    status, headers, _b = http_request(rig.server.url(steps.START_ROUTE), cookie=session)
    assert status == 303 and headers["Location"] == page_module.FRAME_NAME_ROUTE
    status, _h, page = _get(rig, session)
    assert status == 200
    assert page.select_one("h1").text() == "Frame name"
    assert page.select_one('input[name="name"]').attrs["value"] == "Camille's frame"
    assert page.select_one("a.wizard-back").attrs["href"] == "/start/name"
    assert page.select_one(".wizard-step-no").text() == "Step 6 of 10"


def test_the_name_is_saved_to_this_frame_and_the_wizard_moves_on(rig):
    session, device, directory = _claimed(rig)
    status, headers, _p = _post(rig, session, "  Salon   du bas ")
    assert status == 303 and headers["Location"] == wizard_place_page.PLACE_ROUTE
    assert _stored_name(rig, device) == "Salon du bas"
    assert "frame_name" in wizard_state.chosen(directory)
    actions = [row[0] for row in rig.rows("SELECT action FROM audit_log")]
    assert fleet_db.ACTION_RENAME in actions
    status, _h, page = _get(rig, session)
    assert page.select_one('input[name="name"]').attrs["value"] == "Salon du bas"


@pytest.mark.parametrize("typed", ["", "   ", "x" * 41])
def test_a_refused_name_answers_on_the_page_and_stores_nothing(rig, typed):
    session, device, directory = _claimed(rig)
    before = _stored_name(rig, device)
    status, _h, page = _post(rig, session, typed)
    assert status == 400
    assert page.select_one(".field-error").text() == "Enter a name of 1 to 40 characters."
    assert _stored_name(rig, device) == before
    assert "frame_name" not in wizard_state.chosen(directory)


def test_the_post_needs_the_anti_forgery_token(rig):
    session, device, directory = _claimed(rig)
    before = _stored_name(rig, device)
    status, _h, _p = _post(rig, session, "Salon", csrf=False)
    assert status == 403 and _stored_name(rig, device) == before
    assert "frame_name" not in wizard_state.chosen(directory)


def test_the_page_speaks_french(rig):
    session, _device, _directory = _claimed(rig)
    _s, _h, page = _get(rig, session, "; sp_ui_lang=fr")
    assert page.select_one("h1").text() == "Le nom du cadre"
    assert page.select_one('input[name="name"]').attrs["value"] == "Cadre de Camille"
    assert page.select_one(".wizard-step-no").text() == "Étape 6 sur 10"
