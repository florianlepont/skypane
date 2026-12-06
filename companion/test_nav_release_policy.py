# SPDX-License-Identifier: AGPL-3.0-only
"""The fleet release policy page has its own console navigation entry: an
administrator finds "Release policy" in the sidebar and in the phone bar's
More sheet, marked current on the page itself; a user sees nothing of it, and
the entry follows the route table like every other one."""
import hashlib
import re

import pytest

from access_matrix_support import seed_matrix_fleet
from companion import app, auth, i18n, prefs, routes
from companion.console import routes as console_routes
from companion.pages import release_policy_card as card
from companion.ui import nav
from companion_app_server import http_request
from server import fleet_db, fleet_sessions

PATH = "/console/versions"
LABEL = {"en": "Release policy", "fr": "Politique de version"}


@pytest.fixture
def served(app_server_in_process):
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
    return server, cookies


def _get(server, cookie, path, lang="en"):
    status, _headers, body = http_request(
        server.url(path), cookie="%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang))
    return status, body.decode("utf-8")


def _nav(markup, opener):
    start = markup.index(opener)
    return markup[start:markup.index("</nav>", start)]


def _links(markup):
    """(href, text, is_current) of every classed anchor, tags stripped."""
    return [
        (href, re.sub(r"<[^>]+>", "", inner).strip(), "aria-current" in rest)
        for href, rest, inner in re.findall(
            r'<a class="[^"]*" href="([^"]+)"([^>]*)>(.*?)</a>', markup, re.S)]


def test_the_entry_is_a_console_nav_entry_with_a_distinct_label():
    entry = [e for e in console_routes.CONSOLE_NAV_ENTRIES if e[0] == "release_policy"]
    assert entry == [(
        "release_policy", console_routes.RELEASE_POLICY_ROUTE,
        console_routes.RELEASE_POLICY_LABEL)]
    assert console_routes.RELEASE_POLICY_ROUTE == card.PAGE_ROUTE == PATH
    assert str(console_routes.RELEASE_POLICY_LABEL) == "Release policy"
    assert console_routes.RELEASE_POLICY_LABEL != console_routes.RELEASES_LABEL
    assert i18n.t_lang(console_routes.RELEASE_POLICY_LABEL, "fr") == "Politique de version"
    assert i18n.t_lang(console_routes.RELEASES_LABEL, "fr") == "Versions"


def test_the_page_title_is_the_navigation_label():
    assert card.PAGE_TITLE == console_routes.RELEASE_POLICY_LABEL
    assert nav.nav_slug(PATH) in nav._CONSOLE_SLUGS


def test_the_entry_exists_only_while_its_get_route_does(monkeypatch):
    present = [e[0] for e in console_routes.available_nav_entries()]
    assert "release_policy" in present
    monkeypatch.setattr(routes, "ROUTES", tuple(
        r for r in routes.ROUTES
        if not (r.method == "GET" and getattr(r.matcher, "path", None) == PATH)))
    assert "release_policy" not in [e[0] for e in console_routes.available_nav_entries()]


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_an_administrator_finds_the_entry_in_the_sidebar_and_the_more_sheet(served, lang):
    server, cookies = served
    status, page = _get(server, cookies["admin"], "/users", lang)
    assert status == 200
    sidebar = _links(_nav(page, '<nav class="sidebar-nav"'))
    assert (PATH, LABEL[lang], False) in sidebar
    # Not confused with the Versions page of the releases entry.
    assert all(href != "/update" for href, _text, _cur in sidebar)
    sheet = _nav(page, '<nav class="tab-bar"').split('<div class="tab-bar__more-panel">')[1]
    assert (PATH, LABEL[lang], False) in _links(sheet)
    cells = _nav(page, '<nav class="tab-bar"').split('<details class="tab-bar__more">')[0]
    assert PATH not in cells


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_entry_is_current_on_its_own_page_and_fleet_is_not(served, lang):
    server, cookies = served
    status, page = _get(server, cookies["admin"], PATH, lang)
    assert status == 200
    sidebar = _links(_nav(page, '<nav class="sidebar-nav"'))
    assert [(h, t) for h, t, current in sidebar if current] == [(PATH, LABEL[lang])]
    bar = _nav(page, '<nav class="tab-bar"')
    cells, sheet = bar.split('<div class="tab-bar__more-panel">')
    assert [(h, t) for h, t, current in _links(sheet) if current] == [(PATH, LABEL[lang])]
    # On the phone the page is reached through More, so More carries the pill.
    assert [h for h, _t, current in _links(cells) if current] == []
    more = cells.split('<summary class="')[1].split('"')[0]
    assert "tab-bar__link--active" in more
    assert re.search(r"<title>[^<]*%s" % LABEL[lang], page)
    assert re.search(r"<h1[^>]*>%s</h1>" % LABEL[lang], page)


def test_a_user_sees_no_trace_of_the_entry_and_cannot_open_the_page(served):
    server, cookies = served
    status, account = _get(server, cookies["owner"], "/account")
    assert status == 200
    assert PATH not in account and "Release policy" not in account
    _status, french = _get(server, cookies["owner"], "/account", "fr")
    assert "Politique de version" not in french
    refused = _get(server, cookies["owner"], PATH)
    unknown = _get(server, cookies["owner"], "/no-such-page-anywhere")
    assert refused == unknown and refused[0] == 404


def test_the_frame_view_keeps_its_link_row(served):
    server, cookies = served
    assert card.fleet_link_html().count('href="%s"' % PATH) == 1
    prefs.set_request_prefs(lang="en")
    assert "Fleet release policy" in card.fleet_link_html()
