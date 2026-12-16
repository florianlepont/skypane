# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console sidebar from 960px: a flat column (the Console sidebar width) on the sidebar
colour with one hairline, compact items at the body size with a plain tint on the current one, no space
switch, a My frames link, Account and Sign out at the bottom, one Primary navigation landmark,
the unsaved-changes bar and the toasts clear of it, the same drawing under a touch pointer
with invisible 44px hit areas, and 16px text in fields under a touch pointer. The personal
sidebar is measured as the control: it keeps its own look."""
import pytest

from companion.browser.test_browser_console_helpers import (
    assert_same_drawing, assert_touch_target, backdrop_offenders, console_page, console_rig,
    CONTROL_PX, ITEM_PX, SIDEBAR_PX, SUBHEADING_PX, TEXT_PX, drawn_rects, px, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
NARROW = {"width": 1000, "height": 800}
VIEWPORTS = (WIDE, NARROW)
THEMES = ("light", "dark")
SIDEBAR = ".dashboard-sidebar"
LINKS = SIDEBAR + " .sidebar-link"
SIDEBAR_CONTROLS = LINKS + ", " + SIDEBAR + " .sidebar-footer .logout-form button"
SIGN_OUT = SIDEBAR + " .sidebar-footer .logout-form button"
SIDEBAR_WIDTH = SIDEBAR_PX


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _viewport_id(viewport):
    return str(viewport["width"])


_BOX = """sel => {
  const el = document.querySelector(sel);
  const r = el.getBoundingClientRect();
  const s = getComputedStyle(el);
  return {left: r.left, top: r.top, width: r.width, height: r.height, bottom: r.bottom,
          radius: s.borderTopLeftRadius, shadow: s.boxShadow, background: s.backgroundColor,
          rightWidth: parseFloat(s.borderRightWidth), rightStyle: s.borderRightStyle,
          rightColour: s.borderRightColor, vh: window.innerHeight};
}"""

_LINK_FACTS = """() => [...document.querySelectorAll('.dashboard-sidebar .sidebar-link')].map(e => {
  const s = getComputedStyle(e);
  return {label: e.textContent.trim(), height: e.getBoundingClientRect().height,
          font: s.fontSize, weight: s.fontWeight, background: s.backgroundColor,
          colour: s.color, current: e.getAttribute('aria-current'),
          fits: e.scrollWidth <= e.clientWidth};
})"""


def _colour(page, token):
    probe = {"kind": "color", "token": token, "expected": "#000000"}
    result = resolve_in_scope(page, [probe])[0]
    assert result["problem"] is None, probe
    return result["actual"]


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_the_sidebar_is_a_flat_full_height_column(new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, "/fleet", viewport, theme=theme) as page:
        box = page.evaluate(_BOX, SIDEBAR)
        assert abs(box["width"] - SIDEBAR_WIDTH) <= 0.5, box
        assert box["left"] == 0 and box["top"] == 0, box
        assert box["height"] >= viewport["height"] - 0.5, box
        assert box["shadow"] == "none" and box["radius"] == "0px", box
        assert box["background"] == _colour(page, "--console-sidebar"), box
        assert (box["rightWidth"], box["rightStyle"]) == (1, "solid"), box
        assert box["rightColour"] == _colour(page, "--console-line"), box
        assert backdrop_offenders(page, SIDEBAR) == []


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_items_are_item_height_at_body_size_and_the_current_one_is_a_plain_tint(
        new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, "/users", viewport, theme=theme) as page:
        links = page.evaluate(_LINK_FACTS)
        assert len(links) >= 6, links
        tint = _colour(page, "--console-tint")
        text = page.locator("main h1").first.evaluate("e => getComputedStyle(e).color")
        for link in links:
            assert abs(link["height"] - ITEM_PX) <= 1 and link["font"] == px(TEXT_PX), link
        current = [link for link in links if link["current"] == "page"]
        assert [link["label"] for link in current] == ["Users"]
        assert current[0]["background"] == tint and current[0]["weight"] == "600", current
        assert current[0]["colour"] == text, (current, text)
        for link in links:
            if link["current"] != "page":
                assert link["background"] == "rgba(0, 0, 0, 0)", link
                assert link["weight"] != "600", link


@pytest.mark.parametrize("theme", THEMES)
def test_the_personal_sidebar_keeps_its_own_look(new_context, rig, theme):
    with console_page(new_context, rig.server, "/", WIDE, theme=theme) as page:
        box = page.evaluate(_BOX, SIDEBAR)
        assert box["width"] > SIDEBAR_WIDTH + 20, box
        assert all(link["height"] >= 44 - 1 for link in page.evaluate(_LINK_FACTS))


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_the_console_sidebar_has_no_console_link_and_the_personal_one_keeps_it(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, "/fleet", viewport, lang=lang) as page:
        assert page.locator(".console-link").count() == 0
    with console_page(new_context, rig.server, "/", viewport, lang=lang) as page:
        assert page.locator(SIDEBAR + " .console-link").count() == 1


_BOTTOM = """() => {
  const aside = document.querySelector('.dashboard-sidebar');
  const rect = sel => { const r = aside.querySelector(sel).getBoundingClientRect();
    return {top: r.top, bottom: r.bottom}; };
  const links = [...aside.querySelectorAll('.sidebar-link')];
  const find = href => links.find(l => l.getAttribute('href') === href);
  const rects = {};
  for (const [name, el] of [['frames', find('/')], ['account', find('/account')]]) {
    const r = el.getBoundingClientRect(); rects[name] = {top: r.top, bottom: r.bottom};
  }
  const out = aside.querySelector('.sidebar-footer .logout-form button').getBoundingClientRect();
  const nav = aside.querySelector('.sidebar-nav');
  const groups = [...nav.querySelectorAll('.nav-group')];
  return {frames: rects.frames, account: rects.account,
          signOut: {top: out.top, bottom: out.bottom, height: out.height},
          vh: window.innerHeight,
          sameGroup: find('/').closest('.nav-group') === find('/account').closest('.nav-group'),
          lastGroup: find('/').closest('.nav-group') === groups[groups.length - 1],
          font: getComputedStyle(aside.querySelector('.sidebar-footer .logout-form button'))
            .fontSize};
}"""


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_my_frames_account_and_sign_out_sit_at_the_bottom_in_that_order(
        new_context, rig, lang):
    with console_page(new_context, rig.server, "/audit", WIDE, lang=lang) as page:
        found = page.evaluate(_BOTTOM)
        assert found["sameGroup"] and found["lastGroup"], found
        assert found["frames"]["bottom"] <= found["account"]["top"] + 0.5, found
        assert abs(found["frames"]["bottom"] - found["account"]["top"]) <= 8, found
        assert found["account"]["bottom"] <= found["signOut"]["top"] + 0.5, found
        assert abs(found["account"]["bottom"] - found["signOut"]["top"]) <= 8, found
        assert found["vh"] - found["signOut"]["bottom"] <= 16, found
        assert abs(found["signOut"]["height"] - ITEM_PX) <= 1 and found["font"] == px(TEXT_PX), found


@pytest.mark.parametrize("lang,label", (("en", "My frames"), ("fr", "Mes cadres")))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_every_sidebar_label_fits_including_the_my_frames_link(
        new_context, rig, viewport, lang, label):
    with console_page(new_context, rig.server, "/fleet", viewport, lang=lang) as page:
        links = page.evaluate(_LINK_FACTS)
        assert label in [link["label"] for link in links], links
        assert all(link["fits"] for link in links), [row for row in links if not row["fits"]]
        link = page.get_by_role("link", name=label, exact=True)
        assert link.count() == 1 and link.get_attribute("href") == "/"
        assert link.get_attribute("aria-current") is None
        assert link.locator("svg").get_attribute("aria-hidden") == "true"


@pytest.mark.parametrize("lang,name", (("en", "Primary navigation"), ("fr", None)))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_exactly_one_primary_navigation_landmark_is_exposed(
        new_context, rig, viewport, lang, name):
    with console_page(new_context, rig.server, "/fleet", viewport, lang=lang) as page:
        navs = page.get_by_role("navigation")
        names = [navs.nth(i).get_attribute("aria-label") for i in range(navs.count())]
        assert len(names) == 1, names
        if name:
            assert page.get_by_role("navigation", name=name).count() == 1


@pytest.mark.parametrize("theme", THEMES)
def test_the_group_label_uses_the_sub_heading_voice(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", WIDE, theme=theme) as page:
        facts = page.locator(SIDEBAR + " .nav-group__label").first.evaluate(
            "e => { const s = getComputedStyle(e); return {size: s.fontSize, weight: s.fontWeight,"
            " transform: s.textTransform, tracking: parseFloat(s.letterSpacing),"
            " colour: s.color, text: e.textContent.trim()}; }")
        text = page.locator("main h1").first.evaluate("e => getComputedStyle(e).color")
        assert facts["text"] == "Admin", facts
        assert (facts["size"], facts["weight"], facts["transform"]) == (
            px(SUBHEADING_PX), "700", "uppercase"), facts
        assert facts["tracking"] > 0 and facts["colour"] == text, facts


def test_a_focused_sidebar_link_shows_a_ring_that_the_sidebar_does_not_clip(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", WIDE) as page:
        page.locator(SIDEBAR + " .sidebar-link").nth(1).focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        facts = page.evaluate(
            """() => { const e = document.activeElement; const s = getComputedStyle(e);
              const r = e.getBoundingClientRect();
              const a = document.querySelector('.dashboard-sidebar').getBoundingClientRect();
              const w = parseFloat(s.outlineWidth), o = parseFloat(s.outlineOffset) || 0;
              return {inside: e.closest('.dashboard-sidebar') !== null, width: w,
                      style: s.outlineStyle, left: r.left - w - Math.min(o, 0),
                      right: r.right + w + Math.max(o, 0), sidebarRight: a.right,
                      visible: s.outlineStyle !== 'none'}; }""")
        assert facts["inside"] and facts["visible"] and facts["width"] >= 2, facts
        assert facts["left"] >= 0 and facts["right"] <= facts["sidebarRight"], facts


def _dirty(page):
    page.locator("#wake-interval-m").wait_for(state="visible")
    # A value other than the stored one, so the form really changes.
    current = page.locator("#wake-interval-m").input_value()
    page.locator("#wake-interval-m").fill("30" if current == "15" else "15")
    page.locator("[data-dirty-bar]").wait_for(state="visible")
    page.wait_for_function(
        "() => document.querySelector('[data-dirty-bar]').getAnimations().every("
        "a => a.playState === 'finished')", timeout=15000)


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_the_unsaved_changes_bar_clears_the_sidebar_column(new_context, rig, viewport):
    path = "/fleet?tab=settings&frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, viewport) as page:
        _dirty(page)
        box = page.evaluate(
            "() => { const r = document.querySelector('[data-dirty-bar]')"
            ".getBoundingClientRect(); return {left: r.left, right: r.right}; }")
        assert box["left"] >= SIDEBAR_WIDTH, box
        assert box["right"] <= viewport["width"] + 0.5, box


_CONTENT_BOX = """() => { const m = document.querySelector('.dashboard-main');
  const s = getComputedStyle(m); const r = m.getBoundingClientRect();
  const b = document.querySelector('[data-dirty-bar]').getBoundingClientRect();
  return {mainLeft: r.left + parseFloat(s.paddingLeft), mainRight: r.right - parseFloat(s.paddingRight),
          barLeft: b.left, barRight: b.right}; }"""


def test_the_unsaved_changes_bar_lines_up_with_the_content_column(new_context, rig):
    """Below 1200px the Fleet frame page is one column: the bar spans exactly the content
    column that starts at the sidebar's edge."""
    path = "/fleet?tab=settings&frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, NARROW) as page:
        _dirty(page)
        box = page.evaluate(_CONTENT_BOX)
        assert abs(box["barLeft"] - box["mainLeft"]) <= 1, box
        assert abs(box["barRight"] - box["mainRight"]) <= 1, box
        assert box["mainLeft"] >= SIDEBAR_WIDTH, box


_TOAST = ".toast-region--flash .toast"
_TOAST_FACTS = """sel => { const e = document.querySelector(sel); const r = e.getBoundingClientRect();
  const s = getComputedStyle(e);
  return {left: r.left, shadow: s.boxShadow, radius: parseFloat(s.borderTopLeftRadius)}; }"""


def _open_with_toast(page, rig, path):
    """Queue a one-shot refusal toast in the flash cookie and load `path`; the toast is up and
    has finished its entrance."""
    from companion.console import flash as console_flash
    from companion.console import users

    header = console_flash.queue_flash(users.FLASH_BAD_ROLE)
    value = header.split(";", 1)[0].split("=", 1)[1]
    page.context.add_cookies([{
        "name": console_flash.COOKIE_NAME, "value": value, "url": rig.server.base_url()}])
    page.goto(rig.server.base_url() + path)
    page.wait_for_selector(_TOAST, state="visible")
    page.wait_for_function(
        "s => document.querySelector(s).getAnimations().every(a => a.playState === 'finished')",
        arg=_TOAST, timeout=15000)


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=_viewport_id)
def test_a_console_toast_is_flat_and_clears_the_column(new_context, rig, viewport):
    with console_page(new_context, rig.server, "/users", viewport) as page:
        _open_with_toast(page, rig, "/users")
        facts = page.evaluate(_TOAST_FACTS, _TOAST)
        assert facts["left"] >= SIDEBAR_WIDTH, facts
        assert facts["shadow"] == "none" and facts["radius"] <= 6, facts


def test_a_personal_toast_keeps_its_own_offset_and_look(new_context, rig):
    from companion import flash

    with console_page(new_context, rig.server, "/", WIDE) as page:
        # Home says quiet hours on with its info panel; Display keeps the toast.
        page.goto(rig.server.base_url() + "/display?flash=" + flash.FLASH_KEY_QUIET_ON)
        page.wait_for_selector(_TOAST, state="visible")
        page.wait_for_function(
            "s => document.querySelector(s).getAnimations().every(a => a.playState === 'finished')",
            arg=_TOAST, timeout=15000)
        facts = page.evaluate(_TOAST_FACTS, _TOAST)
        sidebar = page.evaluate(_BOX, SIDEBAR)
        assert facts["left"] >= sidebar["width"], (facts, sidebar)
        assert facts["shadow"] != "none" and facts["radius"] > 6, facts


# --- touch: the same drawing, invisible 44px hit areas, 16px fields ---------------------------

_NO_EXTENSION = """sel => [...document.querySelectorAll(sel)].map(e => {
  const a = getComputedStyle(e, '::after'); return a.content; })"""


@pytest.mark.parametrize("path", ("/fleet", "/audit"))
def test_touch_draws_the_same_sidebar_and_adds_only_invisible_hit_areas(
        new_context, rig, path):
    with console_page(new_context, rig.server, path, WIDE) as fine:
        fine_rects = drawn_rects(fine, SIDEBAR_CONTROLS)
        fine_box = fine.evaluate(_BOX, SIDEBAR)
        assert set(fine.evaluate(_NO_EXTENSION, SIDEBAR_CONTROLS)) <= {"none", "normal"}
    with console_page(new_context, rig.server, path, WIDE, coarse=True) as coarse:
        coarse_rects = drawn_rects(coarse, SIDEBAR_CONTROLS)
        assert_same_drawing(fine_rects, coarse_rects)
        assert coarse.evaluate(_BOX, SIDEBAR)["width"] == fine_box["width"]
        assert [rect["height"] for rect in coarse_rects] == [ITEM_PX] * len(coarse_rects)
        controls = coarse.locator(SIDEBAR_CONTROLS)
        for index in range(controls.count()):
            assert_touch_target(coarse, controls.nth(index), stacked=True)


_FIELD = """sel => { const e = document.querySelector(sel); const s = getComputedStyle(e);
  const r = e.getBoundingClientRect();
  return {font: s.fontSize, box: r.height, margin: s.marginTop,
          shadow: s.boxShadow, border: s.borderTopWidth}; }"""
FIELDS = ("#wake-interval-m", "select")


@pytest.mark.parametrize("selector", FIELDS)
def test_a_field_is_16px_under_touch_and_body_size_with_a_mouse(new_context, rig, selector):
    path = "/fleet?tab=settings&frame=" + rig.seed.live_id
    if selector == "select":
        path = "/users"
    with console_page(new_context, rig.server, path, WIDE) as fine:
        assert fine.locator(selector).first.is_visible()
        assert fine.evaluate(_FIELD, selector)["font"] == px(TEXT_PX)
    with console_page(new_context, rig.server, path, WIDE, coarse=True) as coarse:
        facts = coarse.evaluate(_FIELD, selector)
        assert facts["font"] == "16px", facts
        # The drawn box inside the transparent 8px hit-area border is still one control height.
        assert facts["box"] - 2 * float(facts["border"].removesuffix("px")) == CONTROL_PX, facts
        # The last field of a dense table has no later field painted over its drawn box.
        assert_touch_target(coarse, coarse.locator(selector).last)
