# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the administrator's way between the spaces. Desktop: one
Console link at the top of the personal sidebar (the Console sidebar has none: it
links back with a "My frames" row), 44px high and hit-testable, never marked
current, no wrapping and no horizontal overflow. Phone: a row of the More panel
beside Account, naming the space it leads to, at least 44px, legible at 360 px.
Both in English and French, light and dark; one tap moves between the spaces; a
user never sees it."""
import pytest

from nav_spaces_support import (
    MIN_TAP_PX, admin_page as _admin_page, assert_bar as _assert_bar,
    own_frame_home as _own_frame_home, user_page as _user_page)
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow)

pytestmark = pytest.mark.browser

_LINK = (
    "() => [...document.querySelectorAll('.console-link .sidebar-link')]"
    ".filter(n => n.getClientRects().length > 0)"
    ".map(a => {"
    " const b = a.getBoundingClientRect();"
    " const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);"
    " return {text: a.textContent.trim(), h: b.height, w: b.width, left: b.left,"
    " right: b.right, href: a.getAttribute('href'), current: a.getAttribute('aria-current'),"
    " hit: !!hit && a.contains(hit), scrollW: a.scrollWidth, clientW: a.clientWidth,"
    " icon: !!a.querySelector('svg')}; })")

_VIEWPORTS = (("phone", VIEWPORT_MIN_SUPPORTED), ("desktop", VIEWPORT_DESKTOP))
_DESKTOP = (("desktop", VIEWPORT_DESKTOP),)
_OTHER_SPACE = {"console": {"en": "My frames", "fr": "Mes cadres"}, "personal": {"en": "Console", "fr": "Console"}}
_BAR_SWITCH = (
    "() => { const a = document.querySelector('.tab-bar__more-panel .tab-bar__space-link');"
    " if (!a) return null; const links = [...document.querySelectorAll('.tab-bar__more-panel a')];"
    " const b = a.getBoundingClientRect(); const label = a.querySelector('.link-card__title');"
    " const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);"
    " const range = document.createRange(); range.selectNodeContents(label);"
    " return {last: links[links.length - 1] === a, first: links[0] === a, text: label.textContent.trim(), w: b.width, h: b.height,"
    " left: b.left, right: b.right, hit: !!hit && a.contains(hit), href: a.getAttribute('href'),"
    " sw: label.scrollWidth, cw: label.clientWidth,"
    " lines: new Set([...range.getClientRects()].map(r => Math.round(r.top))).size,"
    " icon: !!a.querySelector('svg'), aria: a.getAttribute('aria-label'),"
    " big: !!document.querySelector('.space-strip'),"
    " inBar: !!document.querySelector('.tab-bar > .tab-bar__link--switch')}; }")


def _wait_more_panel_closed(page):
    """The new page's More panel is closed. Right after a link click the predicate also runs
    against the document that is still loading, whose tab bar is not parsed yet."""
    page.wait_for_function(
        "() => { const more = document.querySelector('.tab-bar__more');"
        " return !!more && !more.open; }")


def _check_bar_switch(page, lang, space, where):
    """The switch row of the More panel, opened and read once it owns its centre."""
    page.locator(".tab-bar__more").wait_for(state="attached")
    if not page.evaluate("() => document.querySelector('.tab-bar__more').open"):
        page.locator(".tab-bar__more > summary").click()
    page.wait_for_function(
        "() => { if (document.readyState !== 'complete') return false;"
        " const a = document.querySelector('.tab-bar__more-panel .tab-bar__space-link'); if (!a) return false;"
        " if (document.getAnimations().some((x) => x.playState === 'running' && x.effect.getComputedTiming().iterations !== Infinity)) return false;"
        " const b = a.getBoundingClientRect();"
        " const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);"
        " return !!hit && a.contains(hit); }")
    cell = page.evaluate(_BAR_SWITCH)
    # The switch to the Console is the first row of the panel, above Account; the way back is
    # the last row (after Account and, in the Console, System).
    assert cell["first" if space == "personal" else "last"], (where, cell)
    assert cell["text"] == _OTHER_SPACE[space][lang], (where, cell)
    assert cell["h"] >= MIN_TAP_PX and cell["w"] >= MIN_TAP_PX, (where, cell)
    assert cell["hit"] and cell["icon"] and cell["aria"], (where, cell)
    assert cell["sw"] <= cell["cw"] and cell["lines"] <= 1, (where, cell)
    assert cell["left"] >= 0 and cell["right"] <= page.viewport_size["width"], (where, cell)
    assert not cell["big"] and not cell["inBar"], (where, cell)
    assert not _assert_no_page_overflow(page, where, page.viewport_size["width"])
    return cell


def _visible_link(page):
    """The one visible Console link, read once it owns its centre and no animation runs
    (a view transition after navigation can still be running)."""
    page.wait_for_function(
        "() => { if (document.readyState !== 'complete') return false;"
        " const all = [...document.querySelectorAll('.console-link .sidebar-link')]"
        ".filter(n => n.getClientRects().length > 0); if (!all.length) return false;"
        " if (document.getAnimations().some((x) => x.playState === 'running' && x.effect.getComputedTiming().iterations !== Infinity)) return false;"
        " return all.every((a) => { const b = a.getBoundingClientRect();"
        " const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);"
        " return !!hit && a.contains(hit); }); }")
    links = page.evaluate(_LINK)
    assert len(links) == 1, links
    return links[0]


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("name,viewport", _DESKTOP)
def test_the_sidebar_link_leads_to_the_console_home_and_is_never_current(
        new_context, app_server_in_process, name, viewport, lang, scheme):
    context, page = _admin_page(
        new_context, app_server_in_process, _own_frame_home, viewport, lang, scheme)
    try:
        link = _visible_link(page)
        where = "personal/%s/%s/%s" % (name, lang, scheme)
        assert link["text"] == "Console", (where, link)
        assert link["href"] == "/fleet" and link["current"] is None, (where, link)
        assert link["h"] >= MIN_TAP_PX and link["icon"] and link["hit"], (where, link)
        assert link["scrollW"] <= link["clientW"], (where, link)
        assert link["left"] >= 0 and link["right"] <= page.viewport_size["width"], (where, link)
        assert not _assert_no_page_overflow(page, where, page.viewport_size["width"])
        group = page.locator(".dashboard-sidebar .nav-group:last-child:visible")
        assert group.locator("a").all_inner_texts() == [
            "Console", "Account" if lang == "en" else "Compte"]
        assert "console-link" in group.locator("> *").first.get_attribute("class")
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_console_sidebar_has_no_console_link(new_context, app_server_in_process, lang, scheme):
    context, page = _admin_page(
        new_context, app_server_in_process, "/fleet", VIEWPORT_DESKTOP, lang, scheme)
    try:
        assert page.locator(".console-link").count() == 0
        assert page.locator(".dashboard-sidebar .sidebar-link--to-personal").count() == 1
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("space", ["console", "personal"])
def test_the_phone_more_panel_holds_the_link_to_the_other_space(
        new_context, app_server_in_process, space, lang, scheme):
    path = "/fleet" if space == "console" else _own_frame_home
    context, page = _admin_page(
        new_context, app_server_in_process, path, VIEWPORT_MIN_SUPPORTED, lang, scheme)
    try:
        where = "bar/%s/%s/%s" % (space, lang, scheme)
        cell = _check_bar_switch(page, lang, space, where)
        assert cell["href"] == ("/" if space == "console" else "/fleet"), cell
        assert page.locator(".console-link:visible").count() == 0
        assert page.locator("header.site-header").bounding_box()["height"] <= 56
        _assert_bar(page, 6 if space == "personal" else 5, where)
    finally:
        context.close()


def test_one_tap_on_the_sidebar_moves_between_the_two_spaces(
        new_context, app_server_in_process):
    """From the personal sidebar the link leads to the Console; from the Console the bottom
    link leads back."""
    context, page = _admin_page(
        new_context, app_server_in_process, _own_frame_home, VIEWPORT_DESKTOP)
    try:
        _visible_link(page)
        page.locator(".console-link .sidebar-link:visible").click()
        page.wait_for_function("() => location.pathname === '/fleet'")
        assert page.locator(".console-link").count() == 0
        page.locator(".dashboard-sidebar .sidebar-link--to-personal").click()
        page.wait_for_function(
            "() => !location.pathname.endsWith('/fleet')"
            " && !!document.querySelector('.console-link .sidebar-link')")
        _visible_link(page)
    finally:
        context.close()


def test_one_tap_on_the_more_panel_row_moves_between_the_two_spaces(
        new_context, app_server_in_process):
    """The row is a plain link to the other space."""
    context, page = _admin_page(
        new_context, app_server_in_process, "/fleet", VIEWPORT_MIN_SUPPORTED)
    try:
        _check_bar_switch(page, "en", "console", "console/phone")
        page.locator(".tab-bar__space-link").click()
        page.wait_for_function("() => !location.pathname.endsWith('/fleet')")
        _wait_more_panel_closed(page)
        _check_bar_switch(page, "en", "personal", "personal/phone")
        page.locator(".tab-bar__space-link").click()
        page.wait_for_function("() => location.pathname === '/fleet'")
        _wait_more_panel_closed(page)
        _check_bar_switch(page, "en", "console", "console/phone-again")
    finally:
        context.close()


@pytest.mark.parametrize("name,viewport", _VIEWPORTS)
@pytest.mark.parametrize("path", ["/", "/flights", "/account"])
def test_a_user_never_sees_the_link(
        new_context, app_server_in_process, name, viewport, path):
    context, page = _user_page(new_context, app_server_in_process, viewport)
    try:
        if path != "/":
            page.goto(page.url.rstrip("/") + path if path != "/account"
                      else app_server_in_process.base_url() + path)
            page.locator("main").wait_for(state="visible")
        assert page.locator(".console-link").count() == 0
        assert page.locator(".tab-bar__link--switch, .tab-bar__space-link").count() == 0
        assert page.locator(".space-strip").count() == 0
    finally:
        context.close()
