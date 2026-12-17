# SPDX-License-Identifier: AGPL-3.0-only
"""The welcome link from a frame, GET /welcome?t=<claim token>: a valid token
of a pending frame is kept in a short-lived cookie and sent on; every refused
token gets the one same page and status; refusals are throttled; the token
never reaches the request log. Every assertion reads served answers and the
server's own log."""
import hashlib

import pytest

from companion import prefs, welcome
from companion_app_server import http_request, http_request_full, set_cookie_headers
from companion_markup import parse_html
from server import fleet_db, hardware

TOKEN = "ABCDEFGHIJKLMNOPQRSTUVWXY2"
OTHER = "ZZZZZZZZZZZZZZZZZZZZZZZZZ2"
MAC = "aa:bb:cc:dd:ee:01"


@pytest.fixture(autouse=True)
def _english_and_fresh_throttles():
    prefs.set_request_prefs(lang="en")
    for gate in (welcome.CALLER_THROTTLE, welcome.GLOBAL_THROTTLE):
        gate.__init__(gate._limit, gate._lockout_s)
    yield


def _seed_pending(state_dir, token=TOKEN, status=fleet_db.PENDING_STATUS_PENDING):
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.register_pending(conn, MAC, "ab" * 32, hardware.LEGACY_KEY, None)
        pending = fleet_db.get_pending_by_mac(conn, MAC)["id"]
        fleet_db.set_pending_claim(
            conn, pending, hashlib.sha256(token.encode("ascii")).hexdigest())
        conn.execute("UPDATE pending_devices SET status = ? WHERE id = ?", (status, pending))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def server(app_server_in_process):
    return app_server_in_process


def _open(server, query, cookie=None):
    return http_request(server.url("/welcome" + query), cookie=cookie)


def test_a_valid_token_is_kept_in_a_short_lived_cookie_and_sent_on(server):
    _seed_pending(server.state_dir)
    status, headers, _body = _open(server, "?t=" + TOKEN)
    assert status == 303 and headers["Location"] == welcome.NEXT_ROUTE
    cookie = headers["Set-Cookie"]
    assert cookie.startswith("sp_welcome=%s;" % TOKEN)
    for part in ("HttpOnly", "SameSite=Lax", "Path=/", "Max-Age=3600"):
        assert part in cookie
    assert headers["Referrer-Policy"] == "no-referrer"


def test_a_token_from_the_frame_s_own_network_also_marks_that_network(server):
    _seed_pending(server.state_dir)
    status, headers, _body = http_request_full(server.url("/welcome?t=%s&w=1" % TOKEN))
    assert status == 303
    cookies = set_cookie_headers(headers)
    assert any(c.startswith("sp_welcome=%s;" % TOKEN) for c in cookies)
    (mark,) = [c for c in cookies if c.startswith("sp_frame_net=")]
    assert mark.startswith("sp_frame_net=1;") and "HttpOnly" in mark and "Max-Age=3600" in mark
    _status, headers, _body = http_request_full(server.url("/welcome?t=" + TOKEN))
    assert not [c for c in set_cookie_headers(headers) if c.startswith("sp_frame_net=")]


@pytest.mark.parametrize("query", [
    "", "?t=", "?t=" + OTHER, "?t=" + TOKEN.lower(), "?t=" + TOKEN + "A", "?t=%00",
    "?t=" + TOKEN + "&t=" + TOKEN, "?x=" + TOKEN])
def test_every_refused_token_gets_the_same_page_and_status(server, query):
    _seed_pending(server.state_dir)
    _s, _h, reference = _open(server, "?t=" + OTHER)
    status, headers, body = _open(server, query)
    assert status == welcome.REFUSED_STATUS
    assert "Set-Cookie" not in headers
    assert body == reference
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "This link no longer works"
    assert "Scan the frame's code again." in page.text()
    assert page.select_one("a.login-signin").attrs["href"] == "/login"
    assert TOKEN not in body.decode("utf-8")


def test_a_claimed_or_retired_frame_refuses_its_token_like_an_unknown_one(server):
    _seed_pending(server.state_dir, status=fleet_db.PENDING_STATUS_RETIRED)
    status, headers, body = _open(server, "?t=" + TOKEN)
    _s, _h, unknown = _open(server, "?t=" + OTHER)
    assert status == welcome.REFUSED_STATUS and "Set-Cookie" not in headers
    assert body == unknown


def test_too_many_refusals_lock_the_caller_out_even_with_a_valid_token(server):
    _seed_pending(server.state_dir)
    for _ in range(welcome.CALLER_LIMIT):
        assert _open(server, "?t=" + OTHER)[0] == welcome.REFUSED_STATUS
    status, headers, body = _open(server, "?t=" + TOKEN)
    _s, _h, unknown = _open(server, "?t=" + OTHER)
    assert status == welcome.REFUSED_STATUS and "Set-Cookie" not in headers
    assert body == unknown


def test_the_refused_page_speaks_french(server):
    _s, _h, body = _open(server, "?t=" + OTHER, cookie="sp_ui_lang=fr")
    page = parse_html(body.decode("utf-8"))
    assert page.select_one("h1").text() == "Ce lien ne marche plus"
    assert "Scannez à nouveau le code du cadre." in page.text()
    assert page.select_one("a.login-signin").text() == "Se connecter"


def test_the_token_never_reaches_the_request_log(server, capsys):
    _seed_pending(server.state_dir)
    _open(server, "?t=" + TOKEN)
    _open(server, "?t=" + OTHER)
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err and OTHER not in out.out + out.err
