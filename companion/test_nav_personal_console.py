# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests of the two navigation sets over real in-process requests: the
personal navigation is the same for an administrator and a user looking at the
same frame (apart from the bar's last cell: Account for a user, More for an
administrator), and the Console holds Fleet, Users, Health, Device and the airline
editor for the frame in view. Bar cells, More sheet rows and sidebar links are
read from the served HTML in English and French."""
import hashlib
import re

import pytest

from access_matrix_support import seed_matrix_fleet
from companion import app, auth
from companion_app_server import http_request
from server import fleet_db, fleet_sessions

PERSONAL_PAGES = ("/", "/flights", "/detection", "/display", "/airlines")
ADMIN_WORDS = (
    "Admin", "Console", "Fleet", "Releases", "Health", "Device", "Update", "System", "view=system")
ADMIN_WORDS_FR = (
    "Flotte", "Versions", "État", "Appareil", "Console", "Administration", "Système")

PERSONAL_BAR_EN = ["Home", "Flights", "Airlines", "Style", "Location"]
PERSONAL_BAR_FR = ["Accueil", "Vols", "Airlines", "Style", "Lieu"]
PERSONAL_SIDEBAR_EN = PERSONAL_BAR_EN + ["Account"]
PERSONAL_SIDEBAR_FR = PERSONAL_BAR_FR + ["Compte"]
CONSOLE_BAR_EN = ["Fleet", "Users", "Editor", "System"]
CONSOLE_BAR_FR = ["Flotte", "Équipe", "Éditeur", "Système"]
SWITCH_TO_PERSONAL = {"en": "My frames", "fr": "Mes cadres"}
CONSOLE_SIDEBAR_EN = [
    "Fleet", "Users", "Feedback", "Editor", "Activity", "Release policy", "System", "My frames",
    "Account"]
CONSOLE_SIDEBAR_FR = [
    "Flotte", "Utilisateurs", "Retours", "Éditeur", "Activité", "Politique de version", "Système",
    "Mes cadres", "Compte"]


@pytest.fixture
def served(app_server_in_process):
    """A real server with a frame owned by a user, an administrator who owns
    none, and one session cookie per caller."""
    server = app_server_in_process
    seeded = seed_matrix_fleet(server.state_dir)
    server.frame_prefix = "/devices/%s" % seeded.owner_device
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
    return server, cookies


def _get(server, cookie, path, lang="en"):
    status, _headers, body = http_request(
        server.url(path), cookie="%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang))
    return status, body.decode("utf-8")


def _nav(markup, opener):
    start = markup.index(opener)
    return markup[start:markup.index("</nav>", start)]


def _anchors(markup):
    """(href, visible text) of every link in `markup`, tags stripped."""
    return [
        (href, re.sub(r"<[^>]+>", "", re.sub(
            r'<span class="(?:visually-hidden|tab-bar__avatar|tab-bar__account-email'
            r'|link-card__subtitle)"[^>]*>.*?</span>', "", inner)).strip())
        for href, inner in re.findall(r'<a class="[^"]*" href="([^"]+)"[^>]*>(.*?)</a>', markup, re.S)]


def _bar_parts(page):
    bar = _nav(page, '<nav class="tab-bar"')
    cells, sheet = bar.split('<div class="tab-bar__more-panel">')
    return _anchors(cells), _anchors(sheet), bar


def _sidebar_anchors(page):
    return _anchors(_nav(page, '<nav class="sidebar-nav"'))


def _unscoped(anchors):
    return [(re.sub(r"^/devices/[^/]+(?=/)", "", href), text) for href, text in anchors]


@pytest.mark.parametrize("lang,bar_labels,sidebar_labels", [
    ("en", PERSONAL_BAR_EN, PERSONAL_SIDEBAR_EN),
    ("fr", PERSONAL_BAR_FR, PERSONAL_SIDEBAR_FR)])
def test_the_personal_navigation_is_identical_for_an_administrator_and_a_user(
        served, lang, bar_labels, sidebar_labels):
    server, cookies = served
    prefix = server.frame_prefix
    status, user_page = _get(server, cookies["owner"], prefix + "/flights", lang)
    assert status == 200
    status, admin_page = _get(server, cookies["admin"], prefix + "/flights", lang)
    assert status == 200

    user_bar = _nav(user_page, '<nav class="tab-bar"')
    user_cells = _anchors(user_bar)
    admin_cells, admin_sheet, _bar = _bar_parts(admin_page)
    # Both bars start with the same five destinations. A user's sixth cell is the
    # Account page, with no More sheet; an administrator's More panel holds
    # Account alone: on someone else's frame the space switch row is not offered.
    account_row = ("/account", sidebar_labels[5])
    assert [text for _href, text in user_cells] == bar_labels + [sidebar_labels[5]]
    assert "tab-bar__more" not in user_bar
    assert user_cells[:5] == admin_cells
    assert user_cells[5] == account_row
    assert [href for href, _text in admin_cells] == [
        prefix + route for route in ("/", "/flights", "/airlines", "/display", "/detection")]
    assert admin_sheet == [account_row]

    user_sidebar = _sidebar_anchors(user_page)
    admin_sidebar = _sidebar_anchors(admin_page)
    assert [text for _href, text in user_sidebar] == sidebar_labels
    assert admin_sidebar == user_sidebar


def test_the_personal_navigation_never_links_console_pages_or_locations(served):
    server, cookies = served
    prefix = server.frame_prefix
    for who in ("owner", "admin"):
        for page in PERSONAL_PAGES:
            _status, markup = _get(server, cookies[who], prefix + page)
            hrefs = [href for href, _text in _sidebar_anchors(markup)]
            bar = re.sub(
                r'<a class="[^"]*tab-bar__space-link".*?</a>', "", _nav(markup, '<nav class="tab-bar"'),
                flags=re.S)
            hrefs += [href for href, _text in _anchors(bar)]
            for href in hrefs:
                path = re.sub(r"^/devices/[^/]+", "", href)
                assert path not in ("/health", "/device", "/update",
                                    "/airlines/manage", "/users", "/audit"), (who, page, href)
            assert "nav-notification" not in markup


@pytest.mark.parametrize("lang,bar_labels,sidebar_labels", [
    ("en", CONSOLE_BAR_EN, CONSOLE_SIDEBAR_EN),
    ("fr", CONSOLE_BAR_FR, CONSOLE_SIDEBAR_FR)])
@pytest.mark.parametrize("path", ["/fleet", "/users", "/audit", "/fleet?view=system"])
def test_the_console_navigation_lists_the_console_pages_for_the_frame_in_view(
        served, path, lang, bar_labels, sidebar_labels):
    server, cookies = served
    status, page = _get(server, cookies["admin"], path, lang)
    assert status == 200
    cells, sheet, _bar = _bar_parts(page)
    assert [text for _href, text in cells] == bar_labels
    assert [href for href, _text in _unscoped(cells)] == [
        "/fleet", "/users", "/airlines/manage", "/fleet?view=system"]
    assert [href for href, _text in _unscoped(sheet)] == [
        "/account", "/console/feedback", "/audit", "/console/versions", "/"]
    assert [text for _href, text in sheet] == [
        sidebar_labels[8], sidebar_labels[2], sidebar_labels[4], sidebar_labels[5],
        SWITCH_TO_PERSONAL[lang]]

    sidebar = _sidebar_anchors(page)
    assert [text for _href, text in sidebar] == sidebar_labels


@pytest.mark.parametrize("page", ["/fleet", "/fleet?view=system", "/airlines/manage"])
def test_console_frame_pages_render_in_the_console_chrome_for_each_frame(served, page):
    server, cookies = served
    paths = (page, server.frame_prefix + page) if page == "/airlines/manage" else (page,)
    for path in paths:
        status, markup = _get(server, cookies["admin"], path)
        assert status == 200, path
        sidebar = _nav(markup, '<nav class="sidebar-nav"')
        assert "Admin<" in sidebar and "Frame tools" not in sidebar
        aside = markup[markup.index("<aside"):markup.index("</aside>")]
        # The Console sidebar has no space switch: a link row leads back to the personal space.
        assert "console-link" not in aside
        assert 'class="sidebar-link sidebar-link--to-personal" href="/"' in aside
        assert ">My frames<" in aside
        tools = {
            text: href for href, text in _anchors(sidebar)
            if re.sub(r"^/devices/[^/]+", "", href) in (
                "/health", "/device", "/airlines/manage")}
        # Health and Device are folded into the Fleet view; only the editor stays.
        assert list(tools) == ["Editor"]
        # The editor is one global list: its link carries no frame, whichever
        # address the page was opened under.
        assert list(tools.values()) == ["/airlines/manage"]
        active = re.findall(r'sidebar-link--active" href="([^"]+)"', sidebar)
        # The System view is its own navigation entry; every other Fleet view marks Fleet.
        expected_active = page if page in ("/airlines/manage", "/fleet?view=system") else "/fleet"
        assert [re.sub(r"^/devices/[^/]+", "", href) for href in active] == [expected_active]


def test_the_airline_editor_and_health_are_not_reachable_from_a_user_navigation(served):
    server, cookies = served
    _status, page = _get(server, cookies["owner"], server.frame_prefix + "/")
    for word in ADMIN_WORDS:
        assert word not in _nav(page, '<nav class="sidebar-nav"')
        assert word not in _nav(page, '<nav class="tab-bar"')
    _status, page = _get(server, cookies["owner"], server.frame_prefix + "/", "fr")
    for word in ADMIN_WORDS_FR:
        assert word not in _nav(page, '<nav class="sidebar-nav"')
        assert word not in _nav(page, '<nav class="tab-bar"')


@pytest.mark.parametrize("who", ["admin", "owner"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_old_space_name_and_group_are_gone_from_every_served_page(served, who, lang):
    server, cookies = served
    pages = [server.frame_prefix + page for page in PERSONAL_PAGES] + ["/account"]
    if who == "admin":
        pages += ["/fleet", "/fleet?view=system", "/users", "/audit", "/airlines/manage"]
    for path in pages:
        _status, markup = _get(server, cookies[who], path, lang)
        for gone in ("My views", "Mes vues", "Advanced", "Avancé"):
            assert gone not in markup, (who, lang, path, gone)


def test_flights_is_the_navigation_label_and_the_page_title(served):
    server, cookies = served
    for who in ("admin", "owner"):
        _status, page = _get(server, cookies[who], server.frame_prefix + "/flights")
        labels = [text for _href, text in _sidebar_anchors(page)]
        assert "Flights" in labels and "Flight history" not in labels
        assert "<title>Flights" in page
        _status, page = _get(server, cookies[who], server.frame_prefix + "/flights", "fr")
        assert "Vols" in [text for _href, text in _sidebar_anchors(page)]
        assert "<title>Vols" in page


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_bar_and_the_sidebar_name_every_page_alike(served, lang):
    """one name per page: the tab labels equal the sidebar labels, in the same order"""
    server, cookies = served
    for who in ("admin", "owner"):
        _status, page = _get(server, cookies[who], server.frame_prefix + "/detection", lang)
        bar = _nav(page, '<nav class="tab-bar"').split('<div class="tab-bar__more-panel">')[0]
        bar_labels = [text for _href, text in _anchors(bar)][:5]
        side_labels = [text for _href, text in _sidebar_anchors(page)][:5]
        assert bar_labels == side_labels, (who, bar_labels, side_labels)


def test_a_user_with_no_frame_has_no_bar_and_an_account_only_sidebar(served):
    server, _cookies = served
    token = "tok-frameless"
    conn = fleet_db.connect(server.state_dir)
    try:
        user_id = fleet_db.add_user(conn, "frameless@example.test", "user")
        fleet_sessions.create_session(
            conn, hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
            principal="user", now=app._now())
    finally:
        conn.close()
    _status, page = _get(server, "sp_session=" + token, "/account")
    assert '<nav class="tab-bar"' not in page
    assert [href for href, _text in _sidebar_anchors(page)] == ["/account"]
