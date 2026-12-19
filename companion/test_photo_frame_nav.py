# SPDX-License-Identifier: AGPL-3.0-only
"""The navigation of a frame that shows photos, read from served pages: its
phone bar and sidebar list Home and Account (More for an administrator) in
English and French; a Plane or Both frame keeps its five pages."""
import hashlib
import re
from types import SimpleNamespace

import pytest

import frame_profile_support
from access_matrix_support import seed_matrix_fleet
from companion import app, auth
from companion_app_server import http_request
from server import fleet_db, fleet_sessions

FIVE_PAGES = {
    "en": ["Home", "Flights", "Airlines", "Style", "Location"],
    "fr": ["Accueil", "Vols", "Airlines", "Style", "Lieu"],
}
HOME = {"en": "Home", "fr": "Accueil"}
ACCOUNT = {"en": "Account", "fr": "Compte"}


@pytest.fixture
def frame(app_server_in_process):
    """A real server with a frame owned by a user, an administrator who owns
    none, and one session cookie per caller."""
    server = app_server_in_process
    seeded = seed_matrix_fleet(server.state_dir)
    cookies = {}
    conn = fleet_db.connect(server.state_dir)
    try:
        for name, user_id in (("admin", seeded.admin_id), ("owner", seeded.owner_id)):
            token = "tok-" + name
            fleet_sessions.create_session(
                conn, hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
                principal="user", now=app._now())
            cookies[name] = "sp_session=" + token
    finally:
        conn.close()
    return SimpleNamespace(server=server, frame_id=seeded.owner_device, cookies=cookies)


def _get(server, cookie, path, lang):
    status, _headers, body = http_request(
        server.url(path), cookie="%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang))
    assert status == 200, (path, status)
    return body.decode("utf-8")


def _nav(markup, opener):
    start = markup.index(opener)
    return markup[start:markup.index("</nav>", start)]


def _texts(markup):
    """Visible text of every link in `markup`, tags and hidden spans stripped."""
    return [
        re.sub(r"<[^>]+>", "", re.sub(
            r'<span class="(?:visually-hidden|tab-bar__avatar|tab-bar__account-email'
            r'|link-card__subtitle)"[^>]*>.*?</span>', "", inner)).strip()
        for inner in re.findall(r'<a class="[^"]*" href="[^"]+"[^>]*>(.*?)</a>', markup, re.S)]


def _bar(markup):
    bar = _nav(markup, '<nav class="tab-bar"')
    cells, _sep, sheet = bar.partition('<div class="tab-bar__more-panel">')
    return _texts(cells), _texts(sheet), bar


def _sidebar(markup):
    return _texts(_nav(markup, '<nav class="sidebar-nav"'))


def _page(frame, who, lang, profile):
    if profile is not None:
        frame_profile_support.set_frame_profile(frame.server.state_dir, frame.frame_id, profile)
    return _get(frame.server, frame.cookies[who], "/devices/%s/" % frame.frame_id, lang)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_user_s_photo_frame_lists_home_and_account(frame, lang):
    markup = _page(frame, "owner", lang, "photo")
    cells, sheet, bar = _bar(markup)
    assert cells == [HOME[lang], ACCOUNT[lang]]
    assert "tab-bar__more" not in bar
    assert sheet == []
    assert _sidebar(markup) == [HOME[lang], ACCOUNT[lang]]


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_an_administrator_s_view_of_a_photo_frame_lists_home_and_more(frame, lang):
    markup = _page(frame, "admin", lang, "photo")
    cells, sheet, bar = _bar(markup)
    assert cells == [HOME[lang]]
    assert "tab-bar__more" in bar
    assert ACCOUNT[lang] in sheet
    sidebar = _sidebar(markup)
    assert sidebar[0] == HOME[lang]
    assert sidebar[-1] == ACCOUNT[lang]
    assert not set(FIVE_PAGES[lang][1:]) & set(sidebar)


@pytest.mark.parametrize("profile", [None, "plane", "both"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_plane_and_both_frames_keep_their_five_pages(frame, profile, lang):
    markup = _page(frame, "owner", lang, profile)
    cells, _sheet, _bar_markup = _bar(markup)
    assert cells == FIVE_PAGES[lang] + [ACCOUNT[lang]]
    assert _sidebar(markup) == FIVE_PAGES[lang] + [ACCOUNT[lang]]
    admin_cells, admin_sheet, _ = _bar(_page(frame, "admin", lang, None))
    assert admin_cells == FIVE_PAGES[lang]
    assert ACCOUNT[lang] in admin_sheet


def test_a_photo_frame_s_pages_link_no_plane_page(frame):
    markup = _page(frame, "owner", "en", "photo")
    hrefs = re.findall(
        r'<a class="[^"]*" href="([^"]+)"', _nav(markup, '<nav class="sidebar-nav"')
        + _nav(markup, '<nav class="tab-bar"'))
    for href in hrefs:
        path = re.sub(r"^/devices/[^/]+", "", href)
        assert path not in ("/flights", "/airlines", "/display", "/detection"), href
