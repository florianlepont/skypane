# SPDX-License-Identifier: AGPL-3.0-only
"""The Console page that associates a pending frame with a person, over real
HTTP: what it shows, who may open it, the form it posts, the link from the
pending frame's card, and the audited result of submitting it."""
import html
import re

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion_app_server import InProcessAppServer, http_request
from companion import prefs
from server import fleet_db

PAIR = "/fleet/pair/"
FR = {"Accept-Language": "fr"}


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(tmp_path):
    # The provisioned fleet is the whole user list: no default frame owner.
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    fleet = pf.provision_fleet(server.state_dir)
    yield server, fleet, fx.admin_cookie(server.state_dir)
    server.stop()


def _options(page):
    return re.findall(r'<option value="(\d+)"( selected)?>([^<]*)</option>', page)


def _form(page):
    start = page.index('<form class="pair-console')
    return page[start:page.index("</form>", start)]


def test_the_page_shows_the_hardware_type_and_the_owner_choice_without_a_code(rig):
    server, fleet, cookie = rig
    status, _headers, page = fx.get(server, cookie, PAIR + fleet.pending)

    assert status == 200
    assert "Pair the frame" in page and "Hardware type" in page
    form = _form(page)
    assert 'action="/fleet/pair/%s"' % fleet.pending in form
    assert 'method="post"' in form and 'name="csrf_token"' in form
    assert 'name="owner_user_id"' in form
    assert "code" not in re.findall(r'name="([^"]+)"', form)
    assert "The frame will belong to this person. The action is recorded in the log." in page
    assert re.search(r'<a [^>]*href="/fleet"[^>]*>Cancel</a>', form)
    assert re.search(r'<button type="submit"[^>]*>Pair</button>', form)


def test_the_owner_defaults_to_the_signed_in_administrator_and_lists_active_users(rig):
    server, fleet, cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_user_disabled(conn, pf.FRAMELESS_EMAIL, True)
    finally:
        conn.close()
    page = html.unescape(fx.get(server, cookie, PAIR + fleet.pending)[2])
    options = _options(page)

    assert options[0] == (str(fleet.admin_id), " selected", "Me (%s)" % pf.ADMIN_EMAIL)
    assert {value for value, _sel, _label in options} == {
        str(fleet.admin_id), str(fleet.a_id), str(fleet.b_id)}
    assert [sel for _value, sel, _label in options].count(" selected") == 1
    assert any(label.startswith(pf.USER_A_EMAIL) for _v, _s, label in options)


def test_the_page_speaks_french_when_asked(rig):
    server, fleet, cookie = rig
    status, _headers, page = fx.get(server, cookie, PAIR + fleet.pending, headers=FR)

    assert status == 200
    for text in ("Associer le cadre", "Type de matériel", "Moi (%s)" % pf.ADMIN_EMAIL,
                 "Annuler", "Associer</button>"):
        assert text in html.unescape(page), text
    assert ("Le cadre appartiendra à cette personne. "
            "L’action est enregistrée dans le journal.") in html.unescape(page)


def test_a_retired_malformed_or_unknown_frame_gets_the_not_found_page(rig):
    server, fleet, cookie = rig
    for target in (fleet.retired, "p_ffffffff", "x", fleet.a1):
        status, _headers, body = fx.get(server, cookie, PAIR + target)

        assert status == 404 and "Pair the frame" not in body, target


def test_a_plain_user_and_a_signed_out_visitor_cannot_open_the_page(rig):
    server, fleet, _cookie = rig
    status, _headers, body = fx.get(
        server, fx.user_cookie(server.state_dir), PAIR + fleet.pending)
    assert status in (403, 404) and "Pair the frame" not in body
    status, headers, _body = fx.get(server, None, PAIR + fleet.pending)
    assert status == 303 and "/login" in headers["Location"]


def test_the_pending_frame_card_links_to_the_page(rig):
    server, fleet, cookie = rig
    page = fx.get(server, cookie, "/fleet?frame=%s" % fleet.pending)[2]
    card = page[page.index('class="fleet-other fleet-frame"'):]

    assert 'href="%s%s"' % (PAIR, fleet.pending) in card
    assert 'href="/pair-frame"' not in card


def test_submitting_the_page_associates_the_frame_with_the_chosen_person_and_audits_it(rig):
    server, fleet, cookie = rig
    page = fx.get(server, cookie, PAIR + fleet.pending)[2]
    chosen = [value for value, sel, _label in _options(page) if not sel][0]
    status, headers, _body = fx.post(
        server, cookie, PAIR + fleet.pending, {"owner_user_id": chosen})

    assert status == 303
    device_id = headers["Location"].split("frame=")[1]
    conn = fleet_db.connect(server.state_dir)
    try:
        assert str(fleet_db.get_device(conn, device_id)["owner_user_id"]) == chosen
        assert fleet_db.get_pending(conn, fleet.pending) is None
    finally:
        conn.close()
    rows = fx.audit_rows(server.state_dir, "pairing.claim")
    assert rows[-1]["target_id"] == device_id
    assert fx.get(server, cookie, PAIR + fleet.pending)[0] == 404


def test_the_pair_post_needs_the_csrf_token_and_a_same_origin_post(rig):
    server, fleet, cookie = rig
    path = PAIR + fleet.pending
    form = {"owner_user_id": str(fleet.admin_id)}
    # No token: refused before the handler.
    status, _headers, _body = http_request(
        server.url(path), "POST", data=("owner_user_id=%s" % fleet.admin_id).encode(),
        cookie=cookie)
    assert status == 403
    # A good token from another origin: refused too.
    status, _headers, _body = http_request(
        server.url(path), "POST", data=fx.with_csrf(cookie, form), cookie=cookie,
        extra_headers={"Origin": "https://evil.example"})
    assert status == 403
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_db.get_pending(conn, fleet.pending) is not None
    finally:
        conn.close()
    assert fx.audit_rows(server.state_dir, "pairing.claim") == []
