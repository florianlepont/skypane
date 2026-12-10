# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator's Console link as served: a single plain GET link to the
Console home on the personal space's sidebar, a Console row in the phone More
sheet, the way back being the Console sidebar's own "My frames" entry. A user
and a signed-out page never get any of it."""
import hashlib
import re

import pytest

from access_matrix_support import seed_matrix_fleet
from companion import app, auth
from companion_app_server import http_request
from server import fleet_db, fleet_sessions


@pytest.fixture
def served(app_server_in_process):
    server = app_server_in_process
    seeded = seed_matrix_fleet(server.state_dir)
    server.prefix = "/devices/%s" % seeded.owner_device
    cookies = {}
    conn = fleet_db.connect(server.state_dir)
    try:
        for name, user_id in (("admin", seeded.admin_id), ("owner", seeded.owner_id)):
            token = "tok-switch-" + name
            fleet_sessions.create_session(
                conn, hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
                principal="user", now=app._now())
            cookies[name] = "sp_session=" + token
    finally:
        conn.close()
    server.cookies = cookies
    return server


def _get(server, path, who=None, lang="en"):
    cookie = "%s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    if who:
        cookie = "%s; %s" % (server.cookies[who], cookie)
    status, _headers, body = http_request(server.url(path), cookie=cookie)
    return status, body.decode("utf-8")


def _links(markup):
    return re.findall(r'<nav class="console-link"[^>]*>.*?</nav>', markup, re.S)


def _label(inner):
    return re.sub(r"<[^>]+>", "", re.sub(r"<svg.*?</svg>", "", inner, flags=re.S)).strip()


@pytest.mark.parametrize("path", ["/fleet", "/users"])
def test_a_console_page_has_no_console_link_and_links_back_to_the_personal_space(served, path):
    status, markup = _get(served, path, "admin")
    assert status == 200
    assert _links(markup) == []
    sidebar = markup[markup.index("<aside"):markup.index("</aside>")]
    assert 'class="sidebar-link sidebar-link--to-personal" href="/"' in sidebar


@pytest.fixture
def own_frame_scope():
    """An administrator with a frame of their own in scope: the personal pages exist."""
    from companion import device_scope, prefs
    frame = device_scope.Device(
        id="abc123", name="Kitchen", hardware_type="x", state_path="devices/abc123",
        state_dir="", owner_user_id=None)
    prefs.set_request_principal("admin", "admin")
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(frame, [frame])
    yield
    prefs.set_request_principal(None)
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(None, ())


def test_an_administrators_personal_page_shows_one_link_to_the_console_home(own_frame_scope):
    from companion.ui import nav as ui_nav
    links = _links(ui_nav.console_link_html("home"))
    assert len(links) == 1
    anchors = re.findall(r'<a class="([^"]+)" href="([^"]+)"[^>]*>(.*?)</a>', links[0], re.S)
    assert len(anchors) == 1
    css, href, inner = anchors[0]
    assert href == "/fleet" and "sidebar-link" in css
    assert _label(inner) == "Console" and "icon-shield" in inner
    assert "aria-current" not in links[0] and "icon-check" not in links[0]


def test_the_link_is_named_in_french_in_french(own_frame_scope):
    from companion import prefs
    from companion.ui import nav as ui_nav
    prefs.set_request_prefs(lang="fr")
    link = _links(ui_nav.console_link_html("home"))[0]
    assert 'aria-label="Navigation de la console"' in link
    assert ">Console<" in link and "Mes cadres" not in link


def test_the_account_page_of_an_administrator_offers_the_same_link(own_frame_scope):
    from companion.ui import nav as ui_nav
    assert len(_links(ui_nav.console_link_html("account"))) == 1


def test_the_phone_entry_is_a_more_panel_row_and_the_sidebar_keeps_its_own_link(served):
    _status, markup = _get(served, "/fleet", "admin")
    assert "space-strip" not in markup
    header = markup[markup.index("<header"):markup.index("</header>")]
    assert "console-link" not in header
    bar = markup[markup.index('<nav class="tab-bar"'):]
    assert "tab-bar__link--switch" not in bar
    panel = bar[bar.index('<div class="tab-bar__more-panel">'):]
    row = panel[panel.index("tab-bar__space-link"):]
    row = row[:row.index("</a>")]
    assert 'href="/"' in row and (">Mes cadres<" in row or ">My frames<" in row)
    sidebar = markup[markup.index("<aside"):markup.index("</aside>")]
    assert 'class="console-link"' not in sidebar


def test_no_trace_of_the_old_switch_is_served(served):
    for path in ("/fleet", "/"):
        _status, markup = _get(served, path, "admin")
        assert "space-switch" not in markup


def test_a_user_and_a_signed_out_page_never_get_the_link(served):
    for path in ("/", "/flights", "/account"):
        status, markup = _get(served, served.prefix + path if path != "/account" else path, "owner")
        assert status == 200
        assert "console-link" not in markup and "sidebar-link--to-console" not in markup
    for lang in ("en", "fr"):
        _status, markup = _get(served, "/login", None, lang)
        assert "console-link" not in markup
        assert "tab-bar__link--switch" not in markup


def test_a_user_cannot_open_the_console_the_link_points_to(served):
    status, markup = _get(served, "/fleet", "owner")
    assert status == 404
    assert "console-link" not in markup
