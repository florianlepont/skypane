# SPDX-License-Identifier: AGPL-3.0-only
"""Markup that exists only on the Console desktop: the Fleet back link, the 14px row icon and
the wizard progress. Each element is hidden by the attribute everywhere and carries
`data-console-only`; the served pages put them in the right screens and nowhere else."""
import re

import pytest

import companion.prefs as prefs
import fleet_console_support as fx
from companion import auth
from companion.ui import console_only

BACK = re.compile(r'<a class="console-back"[^>]*>')
WIZARD = re.compile(r'<div class="console-wizard__progress"[^>]*>.*?</ol></div>', re.S)


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def test_the_back_link_is_one_hidden_marked_link_to_the_fleet_list():
    markup = console_only.back_link_html()
    assert markup.count("<a ") == 1
    assert 'href="/fleet"' in markup and 'class="console-back"' in markup
    assert " hidden" in markup and "data-console-only" in markup
    assert re.sub(r"<[^>]+>", "", markup).strip() == "Fleet"
    assert 'width="16"' in markup


def test_the_back_link_is_named_in_french():
    prefs.set_request_prefs(lang="fr")
    assert re.sub(r"<[^>]+>", "", console_only.back_link_html()).strip() == "Flotte"


def test_a_row_icon_is_a_hidden_decorative_14px_symbol():
    markup = console_only.row_icon_html("icon-person")
    assert markup.startswith('<span class="console-row-icon"')
    assert 'aria-hidden="true"' in markup and " hidden" in markup and "data-console-only" in markup
    assert 'width="14"' in markup and 'height="14"' in markup
    assert "#icon-person" in markup


def test_a_row_icon_for_an_unknown_symbol_is_empty():
    assert console_only.row_icon_html("no-such-icon") == ""


def test_the_hidden_wrapper_only_builds_spans_and_divs():
    assert console_only.wrap_html("span", "x", "<b>1</b>").startswith("<span")
    assert console_only.wrap_html("div", "x", "").startswith("<div")
    with pytest.raises(ValueError):
        console_only.wrap_html("p", "x", "")


def test_the_progress_lists_the_steps_in_order_and_marks_done_and_current():
    markup = console_only.wizard_progress_html(["A", "B", "C", "D"], 2, "Step 3 of 4")
    assert " hidden" in markup and "data-console-only" in markup
    assert "Step 3 of 4" in markup
    steps = re.findall(r"<li class=\"console-wizard__step\"([^>]*)>(.*?)</li>", markup, re.S)
    assert [label for _attrs, label in steps] == ["A", "B", "C", "D"]
    attrs = [a for a, _label in steps]
    assert 'data-step="done"' in attrs[0] and 'data-step="done"' in attrs[1]
    assert 'aria-current="step"' in attrs[2] and 'data-step' not in attrs[2]
    assert 'aria-current' not in attrs[3] and 'data-step' not in attrs[3]
    assert markup.count("aria-current") == 1


def test_the_progress_escapes_labels_and_count():
    markup = console_only.wizard_progress_html(["<b>x</b>", "y"], 0, "<i>1</i> of 2")
    assert "<b>" not in markup and "<i>" not in markup
    assert "&lt;b&gt;x&lt;/b&gt;" in markup


@pytest.mark.parametrize("index", (-1, 4))
def test_a_current_step_outside_the_list_is_refused(index):
    with pytest.raises(ValueError):
        console_only.wizard_progress_html(["A", "B", "C", "D"], index, "n")


@pytest.fixture
def fleet(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    return server, seed, fx.admin_cookie(server.state_dir)


def _page(fleet, query):
    server, _seed, cookie = fleet
    status, _headers, body = fx.get(server, cookie, "/fleet" + query)
    assert status == 200
    return body


@pytest.mark.parametrize("which", ("live_id", "pending_id", "retired_id"))
def test_every_frame_screen_has_exactly_one_back_link_first_in_its_column(fleet, which):
    page = _page(fleet, "?frame=" + getattr(fleet[1], which))
    assert len(BACK.findall(page)) == 1
    main = page[page.index('<div class="fleet-split__main">'):]
    assert main.startswith('<div class="fleet-split__main"><a class="console-back"')


def test_the_list_screen_has_no_back_link(fleet):
    assert BACK.findall(_page(fleet, "")) == []


def test_the_battery_page_keeps_its_own_back_link_only(fleet):
    page = _page(fleet, "?frame=%s&view=battery" % fleet[1].live_id)
    assert BACK.findall(page) == []
    assert 'class="fleet-back"' in page


def test_the_pending_screen_has_the_four_step_progress_with_pair_current(fleet):
    page = _page(fleet, "?frame=" + fleet[1].pending_id)
    progress = WIZARD.findall(page)
    assert len(progress) == 1
    labels = re.findall(r'<li class="console-wizard__step"[^>]*>(.*?)</li>', progress[0])
    assert labels == ["Prepare", "Flash", "Pair", "Online"]
    assert "Step 3 of 4" in progress[0]
    current = re.findall(r'<li class="console-wizard__step"[^>]*aria-current="step"[^>]*>(.*?)</li>', progress[0])
    assert current == ["Pair"]
    assert progress[0].count('data-step="done"') == 2
    assert page.index("console-wizard__progress") < page.index('class="fleet-other"')
    assert page.index('class="fleet-head"') < page.index("console-wizard__progress")


def test_the_pending_screen_has_only_the_pair_action_in_its_step_panel(fleet):
    page = _page(fleet, "?frame=" + fleet[1].pending_id)
    panel = page[page.index('class="fleet-other"'):]
    panel = panel[:panel.index("</section>")]
    assert len(re.findall(r"<(?:a|button)\b", panel)) == 1
    assert "Pair frame" in panel
    for word in ("Back", "Continue"):
        assert word not in panel


def test_the_pending_progress_is_in_french_with_the_french_count(fleet):
    server, seed, cookie = fleet
    status, _headers, body = fx.get(
        server, cookie + "; %s=fr" % auth.UI_LANG_COOKIE_NAME, "/fleet?frame=" + seed.pending_id)
    assert status == 200
    labels = re.findall(r'<li class="console-wizard__step"[^>]*>(.*?)</li>', body)
    assert labels == ["Préparer", "Flasher", "Associer", "En ligne"]
    assert "Étape 3 sur 4" in body


@pytest.mark.parametrize("which", ("live_id", "retired_id"))
def test_no_other_frame_screen_has_the_wizard_progress(fleet, which):
    assert WIZARD.findall(_page(fleet, "?frame=" + getattr(fleet[1], which))) == []


def test_the_list_screen_has_no_wizard_progress(fleet):
    assert WIZARD.findall(_page(fleet, "")) == []
