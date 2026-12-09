# SPDX-License-Identifier: AGPL-3.0-only
"""The Console sidebar has no space switch: a "My frames" link row sits in its bottom group,
directly above Account, in both languages. The personal sidebar keeps the switch."""
import re

import pytest

import companion.device_scope as device_scope
import companion.layout as layout
import companion.prefs as prefs

FRAME = device_scope.Device(
    id="abc123", name="Kitchen", hardware_type="x", state_path="devices/abc123",
    state_dir="", is_live=False)

CONSOLE_PAGES = ("fleet", "users", "audit", "airlines/manage", "update", "device")
PERSONAL_PAGES = ("home", "flights", "airlines", "display", "detection")
LINK = re.compile(r'<a class="sidebar-link[^"]*" href="([^"]+)"[^>]*>(.*?)</a>', re.S)


@pytest.fixture(autouse=True)
def _reset_state():
    prefs.set_request_principal("admin", "admin")
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(FRAME, [FRAME])
    yield
    prefs.set_request_principal(None)
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(None, ())


def _page(active):
    return layout.page_shell(title="T", active=active, body="")


def _aside(markup):
    return markup[markup.index('<aside class="dashboard-sidebar">'):markup.index("</aside>")]


def _labels(markup):
    return [(href, re.sub(r"<[^>]+>", "", inner).strip()) for href, inner in LINK.findall(markup)]


@pytest.mark.parametrize("active", CONSOLE_PAGES)
def test_a_console_page_has_no_console_link_in_its_sidebar(active):
    assert "console-link" not in _aside(_page(active))


@pytest.mark.parametrize("active", PERSONAL_PAGES)
def test_a_personal_page_keeps_its_console_link_directly_above_account(active):
    aside = _aside(_page(active))
    assert aside.index('class="sidebar-nav"') < aside.index('class="console-link"')
    assert _labels(aside)[-2:] == [("/fleet", "Console"), ("/account", "Account")]


@pytest.mark.parametrize("active", CONSOLE_PAGES)
def test_my_frames_sits_directly_above_account_in_the_bottom_group(active):
    aside = _aside(_page(active))
    links = _labels(aside)
    assert links[-2:] == [("/", "My frames"), ("/account", "Account")]
    nav = aside[aside.index("<nav"):aside.index("</nav>")]
    groups = nav.split('<div class="nav-group')
    assert 'href="/"' in groups[-1] and 'href="/account"' in groups[-1]
    assert groups[-1].index('href="/"') < groups[-1].index('href="/account"')
    assert aside.index('href="/account"') < aside.index("Sign out")


def test_the_my_frames_link_is_a_plain_never_current_sidebar_link_with_a_decorative_icon():
    aside = _aside(_page("fleet"))
    link = re.search(
        r'<a class="sidebar-link sidebar-link--to-personal" href="/">(.*?)</a>',
        aside, re.S).group(1)
    assert 'aria-hidden="true"' in link and "My frames" in link
    assert 'href="/" aria-current' not in aside
    assert aside.count("<nav") == 1 and 'aria-label="Primary navigation"' in aside


def test_the_my_frames_link_is_named_in_french():
    prefs.set_request_prefs(lang="fr")
    aside = _aside(_page("fleet"))
    assert _labels(aside)[-2] == ("/", "Mes cadres")
    assert aside.count("Mes cadres") == 1 and "console-link" not in aside
