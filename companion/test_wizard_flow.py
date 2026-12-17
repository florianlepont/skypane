# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's signed-in steps: after the claim /start opens the first
unfinished step, each step is done from real state only, the name page has
Back to the email page and saves the account's names, Home sends the owner
back into the wizard while it is open, and nobody else ever sees it. Every
assertion reads served answers, fleet.db or the frame's own files."""
import json
import os
import urllib.parse

import pytest

from companion import welcome_email
from companion.pages import wizard_frame_name_page, wizard_name_page, wizard_shell
from companion.test_welcome_helpers import (
    INVITED, OTHER, english_and_fresh_throttles, owned_by, seed_rig, sign_in_and_claim,
    welcome_cookie)
from companion.wizard import steps
from companion_app_server import (
    http_request, http_request_full, login_via_auth0, named_cookie, with_csrf)
from companion_markup import parse_html
from server import device_dirs, fleet_db, wizard_state
from server.pairing import code as pairing_code


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    english_and_fresh_throttles()
    yield


@pytest.fixture
def rig(auth0_rig):
    return seed_rig(auth0_rig)


def _claimed(rig):
    """Sign in as the invited person from the welcome link; (session, device id)."""
    status, headers, session = sign_in_and_claim(
        rig, INVITED, "auth0|camille", welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, INVITED)
    return session, device[0]


def _state_dir(rig, device_id):
    return os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, device_id)


def _get(rig, path, session):
    return http_request(rig.server.url(path), cookie=session)


def _post_name(rig, session, first, last):
    return http_request(
        rig.server.url(wizard_name_page.NAME_ROUTE), method="POST", cookie=session,
        data=with_csrf(session, {"first_name": first, "last_name": last}),
        extra_headers={"Origin": rig.server.base_url()})


def _names(rig):
    conn = fleet_db.connect(rig.state_dir)
    try:
        user = fleet_db.get_user_by_email(conn, INVITED)
        return fleet_db.get_user_names(conn, user["id"])
    finally:
        conn.close()


def test_the_welcome_claim_opens_the_wizard_on_the_name_step(rig):
    session, device = _claimed(rig)
    assert wizard_state.is_open(_state_dir(rig, device))
    status, headers, _b = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_name_page.NAME_ROUTE
    status, _h, body = _get(rig, wizard_name_page.NAME_ROUTE, session)
    page = parse_html(body.decode("utf-8"))
    assert status == 200 and page.select_one("h1").text() == "Your name"
    assert page.select_one(".wizard-step-no").text() == "Step 5 of 9"
    assert len(page.select(".wizard-steps span.is-done")) == 5
    assert page.select_one("a.wizard-back").attrs["href"] == steps.EMAIL_ROUTE
    assert not page.select("nav")


def test_back_shows_the_email_page_signed_in_with_the_address_read_only(rig):
    session, _device = _claimed(rig)
    status, _h, body = _get(rig, steps.EMAIL_ROUTE, session)
    page = parse_html(body.decode("utf-8"))
    field = page.select_one('input[name="email"]')
    assert status == 200 and field.attrs["value"] == INVITED and "readonly" in field.attrs
    assert not page.select("a.wizard-back")
    assert page.select_one("a.btn--primary").attrs["href"] == wizard_name_page.NAME_ROUTE


def test_the_name_step_saves_the_names_and_the_wizard_moves_on(rig):
    session, device = _claimed(rig)
    status, headers, _b = _post_name(rig, session, " Camille ", "Martin")
    assert status == 303 and headers["Location"] == wizard_frame_name_page.FRAME_NAME_ROUTE
    assert _names(rig) == ("Camille", "Martin")
    status, headers, _b = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_frame_name_page.FRAME_NAME_ROUTE
    assert wizard_state.is_open(_state_dir(rig, device))
    actions = [row[0] for row in rig.rows("SELECT action FROM audit_log")]
    assert "user.names" in actions
    assert "Camille" not in repr(rig.rows("SELECT * FROM audit_log"))


@pytest.mark.parametrize("first,last,message", [
    ("", "Martin", "Enter your first and last name."),
    ("Camille", "   ", "Enter your first and last name."),
    ("C" * 61, "Martin", "At most 60 characters in each field."),
])
def test_a_refused_name_answers_on_the_page_and_stores_nothing(rig, first, last, message):
    session, _device = _claimed(rig)
    status, _h, body = _post_name(rig, session, first, last)
    page = parse_html(body.decode("utf-8"))
    assert status == 400 and page.select_one(".field-error").text() == message
    assert page.select_one('input[name="first_name"]').attrs["value"] == first
    assert _names(rig) == ("", "")


def test_the_name_post_needs_the_anti_forgery_token(rig):
    session, _device = _claimed(rig)
    status, _h, _b = http_request(
        rig.server.url(wizard_name_page.NAME_ROUTE), method="POST", cookie=session,
        data=urllib.parse.urlencode({"first_name": "A", "last_name": "B"}).encode(),
        extra_headers={"Origin": rig.server.base_url()})
    assert status == 403 and _names(rig) == ("", "")


def test_home_sends_the_owner_into_the_wizard_while_it_is_open(rig):
    session, device = _claimed(rig)
    status, headers, _b = _get(rig, "/devices/%s/" % device, session)
    assert status == 303 and headers["Location"] == steps.START_ROUTE


def test_names_already_on_the_account_skip_the_name_step(rig):
    conn = fleet_db.connect(rig.state_dir)
    try:
        user = fleet_db.get_user_by_email(conn, INVITED)
        fleet_db.set_user_names(conn, user["id"], "Camille", "Martin")
        conn.commit()
    finally:
        conn.close()
    session, device = _claimed(rig)
    status, headers, _b = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_frame_name_page.FRAME_NAME_ROUTE
    assert wizard_state.is_open(_state_dir(rig, device))


def test_a_frame_claimed_another_way_never_shows_the_wizard(rig):
    session, device = _claimed(rig)
    os.remove(os.path.join(_state_dir(rig, device), wizard_state.WIZARD_FILENAME))
    for path in (steps.START_ROUTE, wizard_name_page.NAME_ROUTE, steps.EMAIL_ROUTE):
        status, headers, _b = _get(rig, path, session)
        assert status == 303 and headers["Location"] != wizard_name_page.NAME_ROUTE
    status, _h, _b = _get(rig, "/devices/%s/" % device, session)
    assert status == 200


def test_an_administrator_who_claims_the_frame_sees_its_wizard(rig):
    rig.invite("admin@example.test", "admin")
    status, headers, session = sign_in_and_claim(
        rig, "admin@example.test", "auth0|admin", welcome_cookie(rig.server))
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, "admin@example.test")
    status, headers, _b = _get(rig, steps.START_ROUTE, session)
    assert status == 303 and headers["Location"] == wizard_name_page.NAME_ROUTE
    status, headers, _b = _get(rig, "/devices/%s/" % device[0], session)
    assert status == 303 and headers["Location"] == steps.START_ROUTE


def test_another_person_and_an_administrator_never_see_the_wizard(rig):
    _session, device = _claimed(rig)
    rig.invite("admin@example.test", "admin")
    sessions = [
        login_via_auth0(rig.server, rig.fake, sub=sub, email=email).session_cookie
        for sub, email in (("auth0|alex", OTHER), ("auth0|admin", "admin@example.test"))]
    for session in sessions:
        status, headers, _b = _get(rig, steps.START_ROUTE, session)
        assert status == 303 and headers["Location"] != wizard_name_page.NAME_ROUTE
        status, headers, _b = _get(rig, wizard_name_page.NAME_ROUTE, session)
        assert status == 303 and headers["Location"] == steps.START_ROUTE
    status, _h, _b = _get(rig, "/devices/%s/" % device, sessions[1])
    assert status == 200
    assert wizard_state.is_open(_state_dir(rig, device))


def test_the_name_page_speaks_french(rig):
    session, _device = _claimed(rig)
    _s, _h, body = _get(rig, wizard_name_page.NAME_ROUTE, session + "; sp_ui_lang=fr")
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Votre nom"
    assert page.select_one("a.wizard-back").text().strip() == "Retour"
    assert page.select_one(".wizard-step-no").text() == "Étape 5 sur 9"


def test_opening_a_step_page_records_its_number_for_the_frame_screen(rig):
    session, device = _claimed(rig)
    directory = _state_dir(rig, device)
    assert wizard_state.step(directory) is None
    _get(rig, wizard_name_page.NAME_ROUTE, session)
    assert wizard_state.step(directory) == 5
    assert steps.for_path("/start/place/near").number == 7
    assert steps.for_path("/start") is None and steps.for_path("/startx") is None


def test_the_wizard_file_records_start_and_finish(tmp_path):
    directory = str(tmp_path)
    assert not wizard_state.is_open(directory)
    wizard_state.finish(directory, now=5)
    assert not os.path.exists(os.path.join(directory, wizard_state.WIZARD_FILENAME))
    wizard_state.start(directory, now=10)
    assert wizard_state.is_open(directory)
    wizard_state.finish(directory, now=20)
    with open(os.path.join(directory, wizard_state.WIZARD_FILENAME)) as fh:
        assert json.load(fh) == {"started_at": 10, "finished_at": 20}
    assert not wizard_state.is_open(directory)


def test_the_steps_run_in_bar_order_and_back_walks_them_backwards():
    numbers = [step.number for step in steps.STEPS]
    # The last page shows the bar full, like the step before it.
    assert numbers == sorted(numbers) and len(set(numbers[:-1])) == len(numbers) - 1
    assert numbers[-1] == numbers[-2] == wizard_shell.TOTAL_STEPS
    assert steps.previous_route(steps.STEPS[0].key) is None
    for before, after in zip(steps.STEPS, steps.STEPS[1:]):
        assert steps.previous_route(after.key) == before.route
        assert steps.next_route(before.key) == after.route
    assert welcome_email.WIZARD_ROUTE == steps.START_ROUTE


RESUME_CODE = "ABCD2345"


def _give_code(rig, claim_hash=True):
    salt = pairing_code.new_salt()
    conn = fleet_db.connect(rig.state_dir)
    try:
        conn.execute(
            "UPDATE pending_devices SET code_salt = ?, code_hash = ?, code_expires_at = ?",
            (salt, pairing_code.hash_code(salt, RESUME_CODE), 4102444800))
        if not claim_hash:
            conn.execute("UPDATE pending_devices SET claim_sha256 = NULL")
        conn.commit()
    finally:
        conn.close()


def test_the_resume_code_of_the_frame_screen_leads_to_the_claim_and_the_wizard(rig):
    _give_code(rig)
    status, headers, _b = http_request_full(
        rig.server.url("/welcome?c=" + RESUME_CODE.lower()))
    assert status == 303 and headers["Location"] == "/welcome/address"
    assert headers["Referrer-Policy"] == "no-referrer"
    cookie = named_cookie(headers, "sp_welcome")
    assert cookie == "sp_welcome=" + RESUME_CODE
    status, _h, _b = http_request(rig.server.url("/welcome/address"), cookie=cookie)
    assert status == 200
    status, headers, _session = sign_in_and_claim(rig, INVITED, "auth0|camille", cookie)
    assert status == 303 and headers["Location"] == steps.START_ROUTE
    (device,) = owned_by(rig, INVITED)
    assert wizard_state.is_open(_state_dir(rig, device[0]))
    assert RESUME_CODE not in repr(rig.rows("SELECT * FROM audit_log"))


def test_the_short_link_of_the_frame_screen_opens_like_the_resume_code(rig):
    _give_code(rig)
    status, headers, _b = http_request_full(rig.server.url("/c/" + RESUME_CODE.lower()))
    assert status == 303 and headers["Location"] == "/welcome/address"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert named_cookie(headers, "sp_welcome") == "sp_welcome=" + RESUME_CODE


@pytest.mark.parametrize("path", ("/c/ABCD2346", "/c/ABC", "/c/", "/c/" + RESUME_CODE + "/x"))
def test_a_wrong_short_link_gets_the_refused_page(rig, path):
    _give_code(rig)
    status, headers, _b = http_request_full(rig.server.url(path))
    assert status == 404 and named_cookie(headers, "sp_welcome") is None


@pytest.mark.parametrize("query", ("c=ABCD2346", "c=ABC", "c=" + RESUME_CODE + "&c=x"))
def test_a_wrong_resume_code_gets_the_refused_page(rig, query):
    _give_code(rig)
    status, headers, _b = http_request_full(rig.server.url("/welcome?" + query))
    assert status == 404 and named_cookie(headers, "sp_welcome") is None


def test_the_resume_code_of_a_frame_not_prepared_for_the_wizard_is_refused(rig):
    _give_code(rig, claim_hash=False)
    status, _h, _b = http_request_full(rig.server.url("/welcome?c=" + RESUME_CODE))
    assert status == 404
