# SPDX-License-Identifier: AGPL-3.0-only
"""The two-segment Console / My frame switch as served: only an administrator
gets it, on the personal space's sidebar and the phone More sheet (the Console
sidebar links back to the personal space instead), the current space is marked
by aria-current and a check glyph, and both segments are fixed-destination GET
links."""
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


def _switches(markup):
    return re.findall(r'<nav class="space-switch"[^>]*>.*?</nav>', markup, re.S)


def _segments(switch):
    return re.findall(
        r'<a class="(space-switch__segment[^"]*)" href="([^"]+)" aria-label="([^"]+)"([^>]*)>'
        r"(.*?)</a>", switch, re.S)


def _label(segment_inner):
    return re.sub(r"<[^>]+>", "", re.sub(r"<svg.*?</svg>", "", segment_inner, flags=re.S)).strip()


@pytest.mark.parametrize("path", ["/fleet", "/users"])
def test_a_console_page_has_no_switch_and_links_back_to_the_personal_space(served, path):
    status, markup = _get(served, path, "admin")
    assert status == 200
    assert _switches(markup) == []
    sidebar = markup[markup.index("<aside"):markup.index("</aside>")]
    assert 'class="sidebar-link sidebar-link--to-personal" href="/"' in sidebar


@pytest.fixture
def own_frame_scope():
    """An administrator with a frame of their own in scope: the personal pages exist."""
    from companion import device_scope, prefs
    frame = device_scope.Device(
        id="abc123", name="Kitchen", hardware_type="x", state_path="devices/abc123",
        state_dir="", is_live=False)
    prefs.set_request_principal("admin", "admin")
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(frame, [frame])
    yield
    prefs.set_request_principal(None)
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(None, ())


def test_an_administrators_personal_page_shows_both_segments_with_my_frames_current(
        own_frame_scope):
    from companion.ui import nav as ui_nav
    switches = _switches(ui_nav.space_switch_html("home"))
    assert len(switches) == 1
    assert 'aria-label="Space"' in switches[0]
    segments = _segments(switches[0])
    assert [_label(inner) for _c, _h, _a, _x, inner in segments] == ["My frames", "Console"]
    assert [href for _c, href, _a, _x, _i in segments] == ["/", "/fleet"]
    for css, _href, _aria, attrs, inner in segments:
        is_current = _label(inner) == "My frames"
        assert ("aria-current=\"page\"" in attrs) is is_current
        assert ("space-switch__segment--current" in css) is is_current
        assert ("icon-check" in inner) is is_current
    assert "icon-shield" in segments[1][4]


def test_the_switch_labels_and_names_are_french_in_french(own_frame_scope):
    from companion import prefs
    from companion.ui import nav as ui_nav
    prefs.set_request_prefs(lang="fr")
    switch = _switches(ui_nav.space_switch_html("home"))[0]
    assert 'aria-label="Espace"' in switch
    segments = _segments(switch)
    assert [_label(inner) for _c, _h, _a, _x, inner in segments] == ["Mes cadres", "Console"]
    assert segments[0][2] == "Passer aux pages de votre cadre"


def test_the_phone_switch_is_a_more_panel_row_and_the_sidebar_keeps_its_own(served):
    _status, markup = _get(served, "/fleet", "admin")
    assert "space-strip" not in markup
    header = markup[markup.index("<header"):markup.index("</header>")]
    assert "space-switch" not in header
    bar = markup[markup.index('<nav class="tab-bar"'):]
    assert "tab-bar__link--switch" not in bar
    panel = bar[bar.index('<div class="tab-bar__more-panel">'):]
    row = panel[panel.index("tab-bar__space-link"):]
    row = row[:row.index("</a>")]
    assert 'href="/"' in row and (">Mes cadres<" in row or ">My frames<" in row)
    sidebar = markup[markup.index("<aside"):markup.index("</aside>")]
    assert 'class="space-switch"' not in sidebar


def test_the_old_header_text_link_is_gone(served):
    _status, markup = _get(served, "/fleet", "admin")
    assert "space-switch--header" not in markup
    assert "space-switch--sidebar" not in markup


def test_a_user_and_a_signed_out_page_never_get_the_switch(served):
    for path in ("/", "/flights", "/account"):
        status, markup = _get(served, served.prefix + path if path != "/account" else path, "owner")
        assert status == 200
        assert "space-switch" not in markup
    for lang in ("en", "fr"):
        _status, markup = _get(served, "/login", None, lang)
        assert "space-switch" not in markup
        assert "tab-bar__link--switch" not in markup


def test_a_user_cannot_open_the_console_the_switch_points_to(served):
    status, markup = _get(served, "/fleet", "owner")
    assert status == 404
    assert "space-switch" not in markup
