# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console scope: the class and the sheet reach Console pages only,
the Console tokens resolve on the scope in every theme, and the type scale arrives from 960px.
The two probes the rest of the checks lean on (a touch context, a scoped token probe) are
proven first, so no later check can pass vacuously."""
import copy

import animation_settle
import pytest
from console_manifest import console_manifest

from companion.browser.test_browser_console_helpers import (
    COARSE_QUERIES, CONSOLE_SHEET_PREFIX, assert_touch_target, backdrop_offenders,
    CAPTION_PX, CONTROL_PX, SUBHEADING_PX, TEXT_PX, TITLE_PX, capture_computed, console_mismatches, console_page,
    console_rig, px, resolve_in_scope, set_console_sheets_enabled)
from companion import device_scope
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, seed_state_dir

pytestmark = pytest.mark.browser

_MATCHES = "query => matchMedia(query).matches"
_FONT_SIZE = "e => getComputedStyle(e).fontSize"

# The page colour of the Console: white in Light, the dark canvas in Dark.
PAGE_COLOUR = {"light": "#FFFFFF", "dark": "#161A24"}


def _seed_every_frame(state_dir):
    """The shared fixture (flights, battery readings, unresolved prefixes) in each frame's own
    directory, so a page of any frame has data to draw."""
    for device in device_scope.load_devices(state_dir):
        seed_state_dir(state_dir, frame=device.state_dir)


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=_seed_every_frame)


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
        assert page.locator("main h1").first.evaluate(_FONT_SIZE) == px(TITLE_PX)
        assert page.locator("main .entity-count").first.evaluate(_FONT_SIZE) == px(TEXT_PX)
        probe = {"kind": "color", "token": "--console-page", "expected": PAGE_COLOUR[theme]}
        result = resolve_in_scope(page, [probe])[0]
        assert result["problem"] is None and result["actual"] == result["expected"]
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP, theme=theme) as page:
        assert page.locator(".fleet-frame-row .row__label").first.evaluate(_FONT_SIZE) == px(TEXT_PX)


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


# --- flat, compact Console from 960px --------------------------------------------------

THEMES = ("light", "dark")
ROUTES = ("/fleet", "frame", "/users", "/audit", "/airlines/manage")
VIEWPORT_PHONE_WIDTH = {"width": 390, "height": 844}
EDGE_COLOUR = {"light": "#79818F", "dark": "#737B8E"}

_VISIBLE = "e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'"

_SUBHEADINGS = """() => {
  const visible = %s;
  const ink = getComputedStyle(document.querySelector('main')).color;
  return [...document.querySelectorAll('main .section-label')].filter(visible).map(e => {
    const s = getComputedStyle(e);
    return {text: e.textContent.trim(), size: s.fontSize, weight: s.fontWeight,
            transform: s.textTransform, tracking: parseFloat(s.letterSpacing) || 0,
            colour: s.color, ink: ink};
  });
}""" % _VISIBLE

_CAPTIONS = """() => [...document.querySelectorAll('main .row__detail, main .text-hint')]
  .filter(%s).map(e => ({text: e.textContent.trim().slice(0, 30),
                         size: getComputedStyle(e).fontSize}))""" % _VISIBLE

_CONTROLS = """() => {
  const visible = %s;
  const facts = e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const padded = s.borderTopColor === 'rgba(0, 0, 0, 0)';
    const height = padded
      ? r.height - parseFloat(s.borderTopWidth) - parseFloat(s.borderBottomWidth) : r.height;
    return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim(),
            height: height, font: s.fontSize,
            edge: s.borderTopColor, shadow: s.boxShadow};
  };
  // A role select is text until it is pointed at (see the Users table), so it has no edge at rest;
  // the Diagnostics period on a heading line is quiet text with a chevron, with no edge at all.
  const field = 'main input:not([type=checkbox]):not([type=radio]):not([type=hidden])'
    + ':not([type=range]), main select:not(.users-role-chip select):not(.diag-period select)';
  return {btn: [...document.querySelectorAll('main .btn')].filter(visible).map(facts),
          field: [...document.querySelectorAll(field)].filter(visible).map(facts)};
}""" % _VISIBLE

_SURFACES = """() => [...document.querySelectorAll(
    ['.group', '.page-section', '.btn', 'input', 'select', 'dialog.modal', '.fleet-tile',
     '.users-table', '.users-row', '.audit-cards', '.health-rows']
    .map(s => '.dashboard-shell--console ' + s).join(', '))].map(e => {
  const s = getComputedStyle(e);
  const corners = [s.borderTopLeftRadius, s.borderTopRightRadius,
                   s.borderBottomLeftRadius, s.borderBottomRightRadius].map(parseFloat);
  return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim(),
          radius: Math.max(...corners), shadow: s.boxShadow};
})"""


def _path(rig, route):
    if route == "battery":
        return "/fleet?frame=%s&view=battery" % rig.seed.live_id
    return "/fleet?frame=%s" % rig.seed.live_id if route == "frame" else route


def _pages(new_context, rig, theme, viewport=VIEWPORT_DESKTOP, routes=ROUTES, **kwargs):
    for route in routes:
        with console_page(new_context, rig.server, _path(rig, route), viewport,
                          theme=theme, **kwargs) as page:
            yield route, page


@pytest.mark.parametrize("theme", THEMES)
def test_sub_headings_are_small_bold_uppercase_in_the_text_colour(new_context, rig, theme):
    found = []
    for route, page in _pages(new_context, rig, theme):
        for heading in page.evaluate(_SUBHEADINGS):
            assert (heading["size"], heading["weight"], heading["transform"]) == (
                px(SUBHEADING_PX), "700", "uppercase"), (route, heading)
            assert heading["tracking"] > 0 and heading["colour"] == heading["ink"], (
                route, heading)
            found.append(heading["text"])
    assert {"State", "Settings", "Access"} <= set(found)


@pytest.mark.parametrize("theme", THEMES)
def test_secondary_lines_are_caption_size(new_context, rig, theme):
    sizes = []
    for route, page in _pages(new_context, rig, theme):
        sizes += [(route, c["text"], c["size"]) for c in page.evaluate(_CAPTIONS)]
    assert sizes
    assert [s for s in sizes if s[2] != px(CAPTION_PX)] == []


@pytest.mark.parametrize("theme", THEMES)
def test_buttons_inputs_and_selects_are_control_height_with_the_stronger_edge(new_context, rig, theme):
    edge = {"kind": "color", "token": "--console-line-strong", "expected": EDGE_COLOUR[theme]}
    buttons, fields = [], []
    for route, page in _pages(new_context, rig, theme):
        facts = page.evaluate(_CONTROLS)
        resolved = resolve_in_scope(page, [edge])[0]
        assert resolved["problem"] is None and resolved["actual"] == resolved["expected"]
        buttons += [(route, b) for b in facts["btn"]]
        for f in facts["field"]:
            assert f["edge"] == resolved["actual"], (route, f)
        fields += [(route, f) for f in facts["field"]]
    assert buttons and fields
    for route, control in buttons + fields:
        assert abs(control["height"] - CONTROL_PX) <= 1, (route, control)
        assert control["font"] == px(TEXT_PX), (route, control)


@pytest.mark.parametrize("theme", THEMES)
def test_surfaces_are_flat_radius_six_at_most_and_unblurred(new_context, rig, theme):
    seen = 0
    for route, page in _pages(new_context, rig, theme):
        for surface in page.evaluate(_SURFACES):
            seen += 1
            assert surface["radius"] <= 6, (route, surface)
            assert surface["shadow"] == "none", (route, surface)
        assert backdrop_offenders(page) == [], route
    assert seen


@pytest.mark.parametrize("theme", THEMES)
def test_the_page_behind_a_console_page_is_one_flat_colour(new_context, rig, theme):
    probe = {"kind": "color", "token": "--console-page", "expected": PAGE_COLOUR[theme]}
    for route, page in _pages(new_context, rig, theme, routes=("/fleet", "/users")):
        paint = page.evaluate(
            "() => { const s = getComputedStyle(document.documentElement);"
            " return [s.backgroundColor, s.backgroundImage]; }")
        assert paint == [resolve_in_scope(page, [probe])[0]["expected"], "none"], route


_DIALOG_FACTS = """d => { const s = getComputedStyle(d); const b = getComputedStyle(d, '::backdrop');
  return {radius: parseFloat(s.borderTopLeftRadius), shadow: s.boxShadow,
          filter: b.backdropFilter,
          buttons: [...d.querySelectorAll(
            '.btn, .modal__actions > button, .modal__actions > a.modal__dismiss')].filter(%s)
                     .map(e => e.getBoundingClientRect().height),
          fields: [...d.querySelectorAll('input:not([type=hidden])')].filter(%s)
                     .map(e => e.getBoundingClientRect().height)}; }""" % (_VISIBLE, _VISIBLE)


@pytest.mark.parametrize("theme", THEMES)
def test_a_dialog_is_flat_with_an_unblurred_backdrop_and_compact_buttons(new_context, rig, theme):
    buttons = []
    for trigger in ("dlg-rename-", "dlg-add-co-manager-"):
        with console_page(new_context, rig.server, _path(rig, "frame"), VIEWPORT_DESKTOP,
                          theme=theme) as page:
            page.locator('a[data-modal-open][href^="#%s"]' % trigger).first.click()
            dialog = page.locator("dialog.modal[open].is-modal")
            dialog.wait_for(state="visible")
            facts = dialog.evaluate(_DIALOG_FACTS)
            assert facts["radius"] <= 6 and facts["shadow"] == "none", trigger
            assert facts["filter"] in ("none", ""), trigger
            buttons += facts["buttons"] + facts["fields"]
    assert len(buttons) >= 4 and all(abs(h - CONTROL_PX) <= 1 for h in buttons), buttons


# --- touch: the same drawn size, an invisible 44px hit area -------------------------------

_DRAWN = """el => {
  const s = getComputedStyle(el), r = el.getBoundingClientRect();
  const padded = s.borderTopColor === 'rgba(0, 0, 0, 0)';
  const bl = parseFloat(s.borderLeftWidth), br = parseFloat(s.borderRightWidth);
  const bt = parseFloat(s.borderTopWidth), bb = parseFloat(s.borderBottomWidth);
  const box = padded ? {left: r.left + bl, top: r.top + bt,
                        width: r.width - bl - br, height: r.height - bt - bb}
                     : {left: r.left, top: r.top, width: r.width, height: r.height};
  const around = n => n ? {top: n.getBoundingClientRect().top,
                           height: n.getBoundingClientRect().height} : null;
  return {box, font: s.fontSize, after: getComputedStyle(el, '::after').content,
          border: parseFloat(s.borderTopWidth), prev: around(el.previousElementSibling),
          next: around(el.nextElementSibling)};
}"""

TOUCH_CASES = (
    pytest.param("/airlines/manage", "main a.btn", px(TEXT_PX), id="button"),
    pytest.param("/airlines/manage", "main .airlines-ask .airlines-act", px(TEXT_PX), id="icon-button"),
    pytest.param("frame", "main input.fleet-minutes", px(TEXT_PX), id="input"),
    pytest.param(
        "battery", 'main .battery-unit__option[aria-checked="false"]', px(TEXT_PX), id="segment"),
)


def _near(a, b):
    return all(abs(a[k] - b[k]) <= 1 for k in a)


@pytest.mark.parametrize("route,selector,font", TOUCH_CASES)
def test_a_touch_pointer_draws_the_same_control_and_adds_only_a_hit_area(
        new_context, rig, route, selector, font):
    with console_page(new_context, rig.server, _path(rig, route), VIEWPORT_DESKTOP) as fine:
        fine_facts = fine.locator(selector).first.evaluate(_DRAWN)
    with console_page(new_context, rig.server, _path(rig, route), VIEWPORT_DESKTOP,
                      coarse=True) as coarse:
        target = coarse.locator(selector).first
        coarse_facts = target.evaluate(_DRAWN)
        # In a dense table a field's hit area passes under the field of the row below it, which is
        # painted later; the last field has nothing below it to cover its drawn box.
        assert_touch_target(
            coarse, coarse.locator(selector).last if selector == "main select" else target)
    assert fine_facts["after"] == "none" and fine_facts["border"] <= 1
    if selector.split()[-1] in ("input.fleet-minutes", "select"):
        # A field shows 16px text under a touch pointer, so iPad Safari does not zoom on
        # focus; it is drawn from the same corner at the same height, and an auto-sized
        # select may grow wider with its text.
        assert fine_facts["font"] == font and coarse_facts["font"] == "16px"
        assert abs(fine_facts["box"]["left"] - coarse_facts["box"]["left"]) <= 1
        assert abs(fine_facts["box"]["top"] - coarse_facts["box"]["top"]) <= 1
        assert abs(fine_facts["box"]["height"] - coarse_facts["box"]["height"]) <= 1
        assert coarse_facts["box"]["width"] >= fine_facts["box"]["width"] - 1
    else:
        assert _near(fine_facts["box"], coarse_facts["box"]), (fine_facts, coarse_facts)
        assert fine_facts["font"] == coarse_facts["font"] == font
    for side in ("prev", "next"):
        if fine_facts[side]:
            assert _near(fine_facts[side], coarse_facts[side]), (side, fine_facts, coarse_facts)


_FIELD_FACTS = """el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect();
  return {height: r.height, border: s.borderTopWidth, margin: s.marginTop,
          shadow: s.boxShadow}; }"""


def test_a_field_keeps_a_plain_visible_compact_box_under_forced_colours_on_a_touch_screen(
        new_context, rig):
    with console_page(new_context, rig.server, _path(rig, "frame"), VIEWPORT_DESKTOP,
                      coarse=True, forced_colors="active") as page:
        facts = page.locator("main input.fleet-minutes").first.evaluate(_FIELD_FACTS)
    assert facts["border"] == "1px" and facts["margin"] == "0px"
    assert abs(facts["height"] - CONTROL_PX) <= 1 and facts["shadow"] == "none"


def test_a_focused_field_draws_its_ring_on_the_drawn_box_for_every_pointer(new_context, rig):
    rings = {}
    for name, coarse in (("fine", False), ("coarse", True)):
        with console_page(new_context, rig.server, _path(rig, "frame"), VIEWPORT_DESKTOP,
                          coarse=coarse) as page:
            field = page.locator("main input.fleet-minutes").first
            field.focus()
            page.keyboard.press("Tab")
            page.keyboard.press("Shift+Tab")
            page.wait_for_function(animation_settle.SETTLED)
            rings[name] = field.evaluate(
                "e => { const s = getComputedStyle(e); return {outline: s.outlineStyle,"
                " width: s.outlineWidth, offset: s.outlineOffset, shadow: s.boxShadow}; }")
    assert rings["fine"]["outline"] == "solid" and rings["fine"]["width"] == "2px"
    assert "inset" in rings["coarse"]["shadow"] and "2px" in rings["coarse"]["shadow"]


# --- below 960px nothing moves -----------------------------------------------------------

PHONE_ROUTES = ("/fleet", "frame", "/users", "/audit")


def _first_difference(with_sheet, without_sheet):
    if len(with_sheet) != len(without_sheet):
        return "element count %d != %d" % (len(with_sheet), len(without_sheet))
    for a, b in zip(with_sheet, without_sheet):
        if a != b:
            changed = sorted(k for k in set(a["style"]) | set(b["style"])
                             if a["style"].get(k) != b["style"].get(k))
            return "%s %s %s: %s" % (
                a["tag"], a["index"], a["pseudo"],
                [(k, a["style"].get(k), b["style"].get(k)) for k in changed[:6]])
    return None


@pytest.mark.parametrize("theme", THEMES)
def test_below_960px_a_console_page_computes_the_same_with_and_without_its_lists_sheet(
        new_context, rig, theme):
    for route, page in _pages(new_context, rig, theme, viewport=VIEWPORT_PHONE_WIDTH,
                              routes=PHONE_ROUTES):
        # A relative time ("20s ago") is rewritten every second by relative-time.js, so its width
        # changes between two captures whatever the sheets do: freeze each one at a fixed text and
        # stop the script from touching it.
        page.evaluate(
            "() => document.querySelectorAll('[data-relative]').forEach((e) => {"
            " e.removeAttribute('data-relative'); e.textContent = '1 min ago'; })")
        page.wait_for_function(animation_settle.SETTLED, timeout=15000)
        with_sheet = capture_computed(page)
        # The core Console sheet declares the tokens the phone sheet reads, so only the lists
        # sheet (rules only, every one from 960px) can be switched off without moving the page.
        linked = page.locator('link[rel="stylesheet"][href*="/static/style-console-lists"]').count()
        assert linked == 1 and set_console_sheets_enabled(
            page, False, only="style-console-lists") == linked, route
        # A transition the toggle starts must have ended before the second capture.
        page.wait_for_function(animation_settle.SETTLED, timeout=15000)
        without_sheet = capture_computed(page)
        assert _first_difference(with_sheet, without_sheet) is None, route


# --- the drift manifest's console section equals what the Console serves ------------------

MANIFEST_PAGES = ("/fleet", "/components/console")


@pytest.mark.parametrize("path", MANIFEST_PAGES)
@pytest.mark.parametrize("theme", THEMES)
def test_the_served_console_tokens_equal_the_manifest_in_light_and_dark(
        new_context, rig, path, theme):
    with console_page(new_context, rig.server, path, VIEWPORT_DESKTOP, theme=theme) as page:
        assert console_mismatches(page, console_manifest(), theme) == []


@pytest.mark.parametrize("path", MANIFEST_PAGES)
def test_the_auto_dark_theme_serves_the_manifests_dark_console_tokens(new_context, rig, path):
    with console_page(new_context, rig.server, path, VIEWPORT_DESKTOP,
                      color_scheme="dark") as page:
        assert page.evaluate("() => document.documentElement.dataset.uiTheme") == "auto"
        assert console_mismatches(page, console_manifest(), "dark") == []


def test_the_manifest_has_a_value_for_every_token_in_both_themes():
    section = console_manifest()
    assert set(section["colors"]["light"]) == set(section["colors"]["dark"])
    assert set(section["colors"]["light"]) and set(section["lengths"])
    assert all(token.startswith("--console-") for token in section["lengths"])


def test_a_drifted_manifest_value_is_reported_by_the_same_comparison(new_context, rig):
    drifted = copy.deepcopy(console_manifest())
    drifted["colors"]["light"]["--console-tint"] = "#EAEEF4"
    drifted["lengths"]["--console-row-h"] = "35px"
    drifted["lengths"]["--console-not-a-token"] = "4px"
    drifted["colors"]["light"]["--console-page"] = "not a colour"
    with console_page(new_context, rig.server, "/fleet", VIEWPORT_DESKTOP,
                      theme="light") as page:
        found = console_mismatches(page, drifted, "light")
        intact = console_mismatches(page, console_manifest(), "light")
    assert sorted(r["token"] for r in found) == sorted((
        "--console-tint", "--console-row-h", "--console-not-a-token", "--console-page"))
    assert intact == []
    assert {r["token"] for r in found if r["problem"]} == {"--console-page"}


def test_a_touch_pointer_keeps_a_44px_hit_area_on_a_role_select(new_context, rig):
    # A role select is text until it is pointed at, so only its hit area is checked under touch.
    with console_page(new_context, rig.server, "/users", VIEWPORT_DESKTOP, coarse=True) as page:
        assert_touch_target(page, page.locator("main select").last)
