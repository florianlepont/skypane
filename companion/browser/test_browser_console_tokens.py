# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console scope: the class and the sheet reach Console pages only,
the Console tokens resolve on the scope in every theme, and the type scale arrives from 960px.
The two probes the rest of the checks lean on (a touch context, a scoped token probe) are
proven first, so no later check can pass vacuously."""
import pytest

from companion.browser.test_browser_console_helpers import (
    COARSE_QUERIES, CONSOLE_SHEET_PREFIX, console_page, console_rig, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

_MATCHES = "query => matchMedia(query).matches"
_FONT_SIZE = "e => getComputedStyle(e).fontSize"

# The page colour of the Console: white in Light, the dark canvas in Dark.
PAGE_COLOUR = {"light": "#FFFFFF", "dark": "#161A24"}


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def test_the_touch_context_matches_the_coarse_queries(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP, coarse=True) as page:
        assert [page.evaluate(_MATCHES, q) for q in COARSE_QUERIES] == [True, True]
        assert page.evaluate(_MATCHES, "(any-pointer: fine)") is False
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP) as page:
        assert [page.evaluate(_MATCHES, q) for q in COARSE_QUERIES] == [False, False]


def test_the_scoped_probe_reads_the_scope_not_the_body(new_context, rig):
    check = {"kind": "length", "token": "--probe-scope-only", "expected": "7px"}
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP) as page:
        page.evaluate(
            "() => document.querySelector('.dashboard-shell')"
            ".style.setProperty('--probe-scope-only', '7px')")
        in_scope = resolve_in_scope(page, [check], scope=".dashboard-shell")[0]
        on_body = resolve_in_scope(page, [check], scope="body")[0]
        assert in_scope["problem"] is None and in_scope["actual"] == "7px"
        assert on_body["actual"] != "7px"


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_the_console_type_scale_reaches_a_console_page_only(new_context, rig, theme):
    with console_page(new_context, rig.server, "/users", VIEWPORT_DESKTOP, theme=theme) as page:
        assert page.locator(".dashboard-shell").first.get_attribute("class") == (
            "dashboard-shell dashboard-shell--console")
        sheets = page.eval_on_selector_all(
            "link[rel=stylesheet]", "links => links.map(l => l.getAttribute('href'))")
        assert sheets[-1].startswith(CONSOLE_SHEET_PREFIX)
        assert page.locator("main h1").first.evaluate(_FONT_SIZE) == "18px"
        assert page.locator("main .entity-count").first.evaluate(_FONT_SIZE) == "13px"
        probe = {"kind": "color", "token": "--console-page", "expected": PAGE_COLOUR[theme]}
        result = resolve_in_scope(page, [probe])[0]
        assert result["problem"] is None and result["actual"] == result["expected"]
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP, theme=theme) as page:
        assert page.locator(".fleet-frame-row .row__label").first.evaluate(_FONT_SIZE) == "13px"


def test_the_auto_dark_theme_serves_the_dark_console_page_colour(new_context, rig):
    probe = {"kind": "color", "token": "--console-page", "expected": PAGE_COLOUR["dark"]}
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP,
                      color_scheme="dark") as page:
        assert page.evaluate("() => document.documentElement.dataset.uiTheme") == "auto"
        result = resolve_in_scope(page, [probe])[0]
        assert result["problem"] is None and result["actual"] == result["expected"]


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_a_personal_page_carries_no_console_scope_and_keeps_its_title_size(
        new_context, rig, theme):
    with console_page(new_context, rig.server, "/", VIEWPORT_DESKTOP, theme=theme) as page:
        assert page.locator(".dashboard-shell").first.get_attribute("class") == "dashboard-shell"
        sheets = page.eval_on_selector_all(
            "link[rel=stylesheet]", "links => links.map(l => l.getAttribute('href'))")
        assert not [href for href in sheets if href.startswith(CONSOLE_SHEET_PREFIX)]
        size = page.locator("main h1").first.evaluate(_FONT_SIZE)
        assert float(size[:-2]) >= 30
