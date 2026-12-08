# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator-only Console components page: who can open it, that it is a Console page
whose samples carry no scope of their own, that it is linked from the System view and not from
the navigation, that the catalogue page next to it is untouched, and that its four-state wizard
sample is made of in-page links only (nothing is posted, no step logic)."""
import re

import pytest

import fleet_console_support as fx
from companion import prefs
from companion.pages import components_console
from companion_markup import parse_html

PATH = "/components/console"
WIZARD_STEPS = ("Prepare", "Flash", "Pair", "Online")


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


def _wizard(html, number):
    return parse_html(html).select_one("section#components-wizard-step-%d" % number)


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


def test_the_four_wizard_states_have_their_ids_and_name_the_steps_in_order(rig):
    html = _page(rig)
    for number in (1, 2, 3, 4):
        state = _wizard(html, number)
        assert "console-wizard" in state.attrs["class"].split()
        steps = state.select("li.console-wizard__step")
        assert tuple(s.text() for s in steps) == WIZARD_STEPS
        current = [s for s in steps if s.attrs.get("aria-current") == "step"]
        assert current == [steps[number - 1]]
        assert [s for s in steps if s.attrs.get("data-step") == "done"] == steps[:number - 1]
        assert state.select_one("p.console-wizard__count").text() == "Step %d of 4" % number
        assert state.select_one("div.console-wizard__panel h3")


def test_back_continue_and_finish_are_where_the_states_need_them(rig):
    html = _page(rig)
    expected = {
        1: [("Continue", "#components-wizard-step-2", "btn btn--primary")],
        2: [("Back", "#components-wizard-step-1", "btn btn--secondary"),
            ("Continue", "#components-wizard-step-3", "btn btn--primary")],
        3: [("Back", "#components-wizard-step-2", "btn btn--secondary"),
            ("Continue", "#components-wizard-step-4", "btn btn--primary")],
        4: [("Back", "#components-wizard-step-3", "btn btn--secondary"),
            ("Finish", "#components-console", "btn btn--primary")],
    }
    for number, actions in expected.items():
        row = _wizard(html, number).select_one("div.console-wizard__actions")
        assert [(a.text(), a.attrs["href"], a.attrs["class"]) for a in row.select("a")] == actions
        assert [c.tag for c in row.children if hasattr(c, "tag")] == ["a"] * len(actions)


def test_a_wizard_sample_posts_nothing_and_every_action_stays_on_the_page(rig):
    html = _page(rig)
    for number in (1, 2, 3, 4):
        state = _wizard(html, number)
        assert not state.select("form") and not state.select("button")
        assert not state.select("input") and not state.select("select")
        for action in state.select("div.console-wizard__actions a"):
            assert action.attrs["href"].startswith("#")


def test_the_wizard_page_reads_nothing_from_the_query(rig):
    plain = _page(rig)
    status, _headers, with_query = fx.get(
        rig, fx.admin_cookie(rig.state_dir), PATH + "?step=3&next=https://evil.example/")
    assert status == 200 and "evil.example" not in with_query
    assert _wizard(with_query, 2).select("li[aria-current]")[0].text() == "Flash"
    assert _wizard(plain, 2).select("li[aria-current]")[0].text() == "Flash"


def test_the_wizard_page_is_in_french_when_the_reader_chose_french(rig):
    html = _page(rig, "; sp_ui_lang=fr")
    state = _wizard(html, 2)
    assert tuple(s.text() for s in state.select("li.console-wizard__step")) == (
        "Préparer", "Flasher", "Associer", "En ligne")
    assert state.select_one("p.console-wizard__count").text() == "Étape 2 sur 4"
    actions = [a.text() for a in state.select("div.console-wizard__actions a")]
    assert actions == ["Retour", "Continuer"]
    assert [a.text() for a in _wizard(html, 4).select("div.console-wizard__actions a")] == [
        "Retour", "Terminer"]
    assert parse_html(html).select_one("main h1").text() == "Composants de la console"


def test_every_other_sample_of_the_console_family_is_on_the_page(rig):
    root = parse_html(_page(rig))
    for slug in ("sidebar-item", "key-value-rows", "list-rows", "table", "details-rows",
                 "back-link", "editor-pictures", "toast", "wizard"):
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


def test_the_module_builds_the_four_states_from_the_four_step_names():
    states = components_console.wizard_states()
    assert len(states) == 4
    assert all(s.startswith('<section class="console-wizard" id="components-wizard-step-')
               for s in states)
