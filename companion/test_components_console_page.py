# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator-only Console components page: who can open it, that it is a Console page
whose samples carry no scope of their own, that it is linked from the System view and not from
the navigation, that the catalogue page next to it is untouched, and that the page carries no
wizard (a step bar the Console no longer uses)."""
import re

import pytest

import fleet_console_support as fx
from companion import prefs
from companion.pages import components_console
from companion_markup import parse_html

PATH = "/components/console"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


@pytest.fixture
def rig(app_server_in_process):
    fx.seed_fleet(app_server_in_process.state_dir)
    return app_server_in_process


def _page(rig, cookie_suffix=""):
    status, _headers, html = fx.get(rig, fx.admin_cookie(rig.state_dir) + cookie_suffix, PATH)
    assert status == 200
    return html


def test_an_administrator_opens_the_page_and_it_is_a_console_page(rig):
    html = _page(rig)
    root = parse_html(html)
    shell = root.select_one("div.dashboard-shell")
    assert shell.attrs["class"] == "dashboard-shell dashboard-shell--console"
    assert root.select_one("main h1").text() == "Console components"
    assert root.select_one("main #components-console")


def test_a_sample_wrapper_carries_no_scope_class(rig):
    root = parse_html(_page(rig))
    holders = root.select("div.console-sample")
    assert holders
    assert not [h for h in holders if "dashboard-shell" in h.attrs["class"]]
    assert len(root.select(".dashboard-shell--console")) == 1


def test_a_signed_in_user_and_a_visitor_get_the_unknown_path_answer(rig):
    unknown = fx.get(rig, fx.user_cookie(rig.state_dir), "/components/no-such-page")
    status, _headers, html = fx.get(rig, fx.user_cookie(rig.state_dir), PATH)
    assert status == 404 and (status, html) == (unknown[0], unknown[2])
    status, _headers, _html = fx.get(rig, None, PATH)
    assert status in (302, 303, 404)


def test_the_page_is_not_in_the_navigation_and_the_system_view_links_it_beside_the_catalogue(rig):
    cookie = fx.admin_cookie(rig.state_dir)
    _status, _headers, fleet = fx.get(rig, cookie, "/fleet")
    nav = re.findall(r'<(?:nav|aside)\b.*?</(?:nav|aside)>', fleet, re.S)
    assert nav and not any(PATH in block for block in nav)
    _status, _headers, system = fx.get(rig, cookie, "/fleet?view=system")
    footer = parse_html(system).select_one("p.fleet-system-footer")
    assert [a.attrs["href"] for a in footer.select("a")] == ["/components", PATH]
    assert footer.select("a")[1].text() == "Console components"


def test_the_catalogue_page_is_still_a_personal_look_page(rig):
    status, _headers, html = fx.get(rig, fx.admin_cookie(rig.state_dir), "/components")
    assert status == 200
    assert "dashboard-shell--console" not in html and "console-sample" not in html


def test_the_page_has_no_wizard_sample_in_either_language(rig):
    for suffix in ("", "; sp_ui_lang=fr"):
        html = _page(rig, suffix)
        assert "console-wizard" not in html and "components-wizard" not in html
    assert parse_html(_page(rig, "; sp_ui_lang=fr")).select_one("main h1").text() == (
        "Composants de la console")


def test_the_page_body_holds_no_form_in_either_language(rig):
    # The shell has the sign-out form; the page's own samples have none.
    for suffix in ("", "; sp_ui_lang=fr"):
        assert parse_html(_page(rig, suffix)).select("main form") == []


def test_every_other_sample_of_the_console_family_is_on_the_page(rig):
    root = parse_html(_page(rig))
    for slug in ("sidebar-item", "key-value-rows", "list-rows", "table", "details-rows",
                 "back-link", "editor-pictures", "toast"):
        assert root.select_one("section#components-console-%s" % slug), slug
    assert len(root.select("section#components-console-sidebar-item a.sidebar-link")) == 2
    assert root.select("section#components-console-sidebar-item a.sidebar-link--active")
    assert root.select("section#components-console-key-value-rows span.console-row-icon")
    assert root.select_one("section#components-console-table table.users-table")
    assert root.select_one("section#components-console-details-rows details.system-list__row")
    assert root.select_one("section#components-console-back-link a.console-back")
    editor = root.select_one("section#components-console-editor-pictures")
    assert editor.select("span.airlines-lead") and editor.select("span.airlines-missing__slot")
    assert root.select_one("section#components-console-toast div.toast")


def test_the_system_entry_is_the_current_one_and_fleet_is_not(rig):
    root = parse_html(_page(rig))
    primary = [n for n in root.select("nav")
               if n.attrs.get("aria-label") == "Primary navigation"]
    assert len(primary) == 2
    for nav in primary:
        links = nav.select("a")
        current = [a.attrs["href"] for a in links if a.attrs.get("aria-current") == "page"]
        assert current == ["/fleet?view=system"]
        fleet = [a for a in links if a.attrs.get("href") == "/fleet"]
        assert fleet and not [a for a in fleet if "aria-current" in a.attrs]


def test_the_other_unlisted_console_pages_keep_marking_fleet(rig):
    cookie = fx.admin_cookie(rig.state_dir)
    for path, expected in (("/fleet", "/fleet"), ("/fleet?view=system", "/fleet?view=system"),
                           ("/fleet/prepare", "/fleet")):
        status, _headers, html = fx.get(rig, cookie, path)
        assert status == 200, path
        side = [n for n in parse_html(html).select("nav") if "sidebar-nav" in n.attrs["class"]]
        current = [a.attrs["href"] for a in side[0].select("a")
                   if a.attrs.get("aria-current") == "page"]
        assert current == [expected], path


def test_the_samples_have_one_landmark_and_no_second_current_page(rig):
    root = parse_html(_page(rig))
    main = root.select_one("main")
    assert not main.select("nav")
    assert not main.select('[aria-current="page"]')
    ids = [n.attrs["id"] for n in root.select("[id]")]
    assert len(ids) == len(set(ids))


def test_the_sample_back_link_is_made_visible_for_the_sample_only(rig):
    root = parse_html(_page(rig))
    sample = root.select_one("section#components-console-back-link a.console-back")
    assert "hidden" not in sample.attrs
    assert "data-console-only" in sample.attrs
    link = parse_html(components_console.back_link_sample()).select_one("a.console-back")
    assert "hidden" not in link.attrs
