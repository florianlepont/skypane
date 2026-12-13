# SPDX-License-Identifier: AGPL-3.0-only
"""Each page links the core stylesheet and the area sheets of its own family, in that order; a
page the map does not name links every area sheet, so it never lacks a rule."""
import pytest

from companion import page_styles, static_files
from companion.browser.test_browser_ux_helpers import seed_state_dir
from companion_app_server import get, login
from companion_markup import parse_html


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=seed_state_dir)


def _sheets(server, route):
    cookie = login(server)
    status, _headers, body = get(server, route, cookie=cookie)
    assert status == 200, route
    doc = parse_html(body.decode("utf-8"))
    return [n.attrs["href"].split("?", 1)[0] for n in doc.select('link[rel="stylesheet"]')]


@pytest.mark.parametrize("route,sheets", [
    ("/", ["home"]),
    ("/flights", ["c-lists", "flights"]),
    ("/airlines", ["c-lists", "airlines"]),
    ("/airlines/manage", ["c-lists", "airlines", "console", "console-lists", "console-phone"]),
    ("/display", ["c-console", "c-lists", "display"]),
    ("/display/special-looks", ["c-console", "c-lists", "display"]),
    ("/account", ["c-console", "c-lists", "admin"]),
    ("/users", ["c-console", "c-lists", "admin", "console", "console-lists", "console-phone"]),
    ("/fleet", ["c-console", "c-lists", "display", "admin", "console", "console-lists", "console-phone"]),
    ("/audit", ["c-console", "c-lists", "admin", "console", "console-lists", "console-phone"]),
    ("/console/versions", ["c-console", "c-lists", "admin", "console", "console-lists", "console-phone"]),
])
def test_a_page_links_the_core_sheet_its_component_sheets_and_its_own_area(server, route, sheets):
    assert _sheets(server, route) == ["/static/style.css"] + [
        "/static/style-%s.css" % name for name in sheets]


@pytest.mark.parametrize("route", [
    "/", "/flights", "/airlines", "/display", "/account", "/detection", "/pair-frame",
    "/frame-settings", "/update-settings", "/credits"])
def test_a_personal_page_links_no_console_sheet(route):
    assert "console" not in page_styles.areas_for(route)
    assert "/static/style-console.css" not in page_styles.area_hrefs(route)


@pytest.mark.parametrize("route", ["/", "/flights", "/airlines", "/display", "/account"])
def test_a_served_personal_page_links_no_console_sheet(server, route):
    assert not [href for href in _sheets(server, route) if "/style-console" in href]


def test_a_retired_console_address_is_still_named_for_the_console_sheet():
    assert page_styles.areas_for("/update")[-2:] == ("console", "console-phone")


@pytest.mark.parametrize("route", ["/fleet/prepare", "/fleet/prepare/label/d_1234", "/device"])
def test_a_console_page_with_no_named_route_links_the_console_sheet_last(route):
    assert page_styles.areas_for(route)[-3:] == ("console", "console-lists", "console-phone")


def test_the_prepare_page_links_the_console_sheets_last(server):
    assert _sheets(server, "/fleet/prepare")[-3:] == [
        "/static/style-console.css", "/static/style-console-lists.css",
        "/static/style-console-phone.css"]


def test_the_console_sheets_are_the_last_area_sheets():
    assert static_files.AREA_STYLE_NAMES[-3:] == ("console", "console-lists", "console-phone")
    assert page_styles.areas_for("/components")[-3:] == (
        "console", "console-lists", "console-phone")


def test_the_home_page_links_no_component_sheet(server):
    assert not [href for href in _sheets(server, "/") if "/style-c-" in href]


def test_a_device_scoped_path_links_the_same_sheets():
    assert page_styles.areas_for("/devices/d_1234/flights") == ("c-lists", "flights")
    assert page_styles.areas_for("/devices/d_1234") == ("home",)


def test_an_unnamed_path_links_every_area_sheet():
    assert page_styles.areas_for("/components") == static_files.AREA_STYLE_NAMES
    assert page_styles.areas_for("/no/such/page") == static_files.AREA_STYLE_NAMES


def test_every_area_sheet_is_served_as_versioned_css(server):
    cookie = login(server)
    for route in static_files.AREA_STYLE_ROUTES:
        status, headers, body = get(server, route, cookie=cookie)
        assert status == 200 and headers["Content-Type"].startswith("text/css") and body
        assert static_files.asset_version(route)


def test_no_request_path_links_no_area_sheet():
    assert page_styles.areas_for("") == ()
    assert page_styles.area_hrefs("") == ()


def test_an_error_page_for_a_known_page_path_links_the_core_sheet_only(server):
    cookie = login(server)
    status, _headers, body = get(server, "/no-such-page-anywhere", cookie=cookie)
    assert status == 404
    doc = parse_html(body.decode("utf-8"))
    assert [n.attrs["href"].split("?", 1)[0] for n in doc.select('link[rel="stylesheet"]')] == [
        "/static/style.css"]
