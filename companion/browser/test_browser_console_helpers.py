# SPDX-License-Identifier: AGPL-3.0-only
"""Shared pieces of the Console browser tests: a seeded server, a signed-in administrator page
on a Console route (with a touch-pointer option), and a probe that resolves a custom property
on the Console scope element rather than on `<body>`."""
import contextlib
import json
import re

import animation_settle
import fleet_console_support as fx
from console_manifest import console_checks, console_manifest
from console_release_support import FRAMELESS_TYPE
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    MIN_HIT_TARGET_PX, _assert_hit_target, seed_state_dir)

__test__ = False

CONSOLE_SCOPE = ".dashboard-shell--console"
CONSOLE_SHEET_PREFIX = "/static/style-console"
PHONE_SHEET_PREFIX = "/static/style-console-phone"

_MATCHES = "query => matchMedia(query).matches"
COARSE_QUERIES = ("(any-pointer: coarse)", "(pointer: coarse)")


def seed_console(state_dir):
    """The browser fixture plus the fleet (a live, an owned, a pending and a retired frame);
    returns the fleet seed."""
    seed_state_dir(state_dir)
    seed = fx.seed_fleet(state_dir)
    # The owned frame checked in: a never-connected frame's page shows only that. The live
    # frame keeps the fixture's older readings.
    fx.check_in_now(state_dir, seed.owned_id)
    return seed


class ConsoleRig:
    """A started read-only server and the ids its fleet was seeded with."""

    def __init__(self, server, seed):
        self.server = server
        self.seed = seed


def console_rig(module_app_server_factory, extra_seed=None, env_overrides=None):
    """Start a module-wide server seeded by `seed_console`, then by `extra_seed(state_dir)`
    when given, with `env_overrides` in its environment."""
    seeds = []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))
        if extra_seed is not None:
            extra_seed(state_dir)

    server = module_app_server_factory(
        seed=seed, fake_providers=True, env_overrides=env_overrides)
    return ConsoleRig(server, seeds[0])


# Every stylesheet link has been parsed into a readable sheet and every script has arrived. A
# request that the loopback server resets under a heavy parallel run leaves its sheet
# unreadable or its script missing, and a page measured then would report a page without it.
_SHEETS_APPLIED = """() => [...document.querySelectorAll('link[rel=stylesheet]')].every(l => {
  try { return !!l.sheet && l.sheet.cssRules.length > 0; } catch (e) { return false; }
}) && [...document.querySelectorAll('script[src]')].every(s => {
  const entry = performance.getEntriesByName(s.src)[0];
  return !!entry && entry.decodedBodySize > 0;
})"""
SHEET_LOAD_ATTEMPTS = 3


def _open(page, url, scripts=True):
    """Load `url` until every stylesheet is readable (a reload when one was reset). With
    `scripts=False` (a context with JavaScript off, where nothing can be evaluated) the page is
    loaded once and the wait ends when its main area shows."""
    if not scripts:
        page.goto(url)
        page.locator("main").wait_for(state="visible")
        return
    for _attempt in range(SHEET_LOAD_ATTEMPTS):
        page.goto(url)
        page.locator("main").wait_for(state="visible")
        page.wait_for_function(animation_settle.SETTLED, timeout=15000)
        if page.evaluate(_SHEETS_APPLIED):
            return
    raise AssertionError("a stylesheet of %s stayed unreadable" % url)


@contextlib.contextmanager
def console_page(new_context, server, path, viewport, theme=None, lang="en", coarse=False,
                 **context_kwargs):
    """A page signed in as an administrator on `path`, loaded and settled.

    `theme` is an explicit theme ("light" or "dark"), sent as the theme cookie so the server
    renders it into `html[data-ui-theme]`; None leaves the served Auto theme, which follows the
    `color_scheme` context option. `coarse=True` gives the context a touch screen
    (`has_touch=True`): Chromium then reports `(any-pointer: coarse)` and `(pointer: coarse)`
    even at a desktop width, which is what a touch laptop or a tablet does. No script emulation
    of the media query is needed, and the page asserts both queries match before it is
    yielded, so a touch check can never pass on a mouse-only context. A context created with
    `java_script_enabled=False` is loaded without any evaluation (no theme or touch check).
    """
    options = dict(context_kwargs)
    options.setdefault("reduced_motion", "reduce")
    if coarse:
        options["has_touch"] = True
    context = new_context(viewport=viewport, **options)
    try:
        base = server.base_url()
        name, value = fx.admin_cookie(server.state_dir).split("=", 1)
        cookies = [
            {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
            {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}]
        if theme is not None:
            cookies.append({"name": auth.UI_THEME_COOKIE_NAME, "value": theme, "url": base})
        context.add_cookies(cookies)
        page = context.new_page()
        scripts = options.get("java_script_enabled", True)
        _open(page, base + path, scripts)
        if theme is not None and scripts:
            assert page.evaluate("() => document.documentElement.dataset.uiTheme") == theme
        if coarse and scripts:
            for query in COARSE_QUERIES:
                assert page.evaluate(_MATCHES, query), query
        yield page
    finally:
        context.close()


# Resolves each check through a probe appended inside the element matching `scope`, so a token
# declared on that element is seen; the browser's own serialisation of the token and of the
# expected value is compared. `unset` is what an undefined token falls back to, so an expected
# value equal to it, or a token that is missing, cannot pass.
_RESOLVE_IN_SCOPE = """args => {
  const scope = document.querySelector(args.scope);
  if (!scope) { throw new Error('no element matches ' + args.scope); }
  const host = document.createElement('div');
  host.style.cssText = 'color: rgb(1, 2, 3); letter-spacing: 7.77px;';
  scope.appendChild(host);
  const prop = {color: 'color', length: 'letterSpacing', time: 'transitionDuration',
                easing: 'transitionTimingFunction'};
  const resolve = (name, value) => {
    const el = document.createElement('span');
    el.style[name] = value;
    host.appendChild(el);
    const out = getComputedStyle(el)[name];
    el.remove();
    return out;
  };
  const out = args.checks.map(c => {
    if (c.kind === 'raw') {
      const actual = getComputedStyle(scope).getPropertyValue(c.token).trim();
      return {token: c.token, expected: c.expected, actual: actual, problem: null};
    }
    const name = prop[c.kind];
    const expected = resolve(name, c.expected);
    const unset = resolve(name, 'unset');
    return {token: c.token, expected: expected,
            actual: resolve(name, 'var(' + c.token + ')'),
            problem: expected === unset ? 'the expected value does not parse' : null};
  });
  host.remove();
  return out;
}"""


def resolve_in_scope(page, checks, scope=CONSOLE_SCOPE):
    """Resolve each check `{"kind", "token", "expected"}` inside the first element matching
    `scope`; one `{"token", "expected", "actual", "problem"}` per check, in order. Raises when
    nothing matches `scope`."""
    results = page.evaluate(_RESOLVE_IN_SCOPE, {"scope": scope, "checks": checks})
    assert len(results) == len(checks)
    return results


def console_mismatches(page, section, theme, scope=CONSOLE_SCOPE):
    """The checks of `section` for `theme` that the served page does not satisfy, each with its
    token and both values: a value that differs, a token that is not defined, or an expected
    value the browser cannot parse."""
    results = resolve_in_scope(page, console_checks(section, theme), scope=scope)
    return [r for r in results if r["problem"] or r["actual"] != r["expected"]]


def _manifest_px(token):
    """A pixel length of the manifest's `console` section as a number."""
    return float(console_manifest()["lengths"][token].removesuffix("px"))


# The Console's own scale, read from the manifest that the served sheets are checked against,
# so a test names what a measure is (a control, a row) and not its current number.
SIDEBAR_PX = _manifest_px("--console-sidebar-w")
CONTROL_PX = _manifest_px("--console-control-h")
ITEM_PX = _manifest_px("--console-item-h")
ROW_PX = _manifest_px("--console-row-h")
TABLE_ROW_PX = _manifest_px("--console-table-row-h")
LIST_PX = _manifest_px("--console-list-w")
TITLE_PX = _manifest_px("--console-title-size")
TEXT_PX = _manifest_px("--console-text-size")
CAPTION_PX = _manifest_px("--console-caption-size")
SUBHEADING_PX = _manifest_px("--console-subheading-size")


def px(value):
    """A pixel length in the form the browser serialises it (`"14px"`)."""
    return "%gpx" % value


# From 960px the administrator Console draws its controls compact (one control height) for
# every pointer and adds its 44px hit area only under a coarse pointer, which the Console token
# tests measure.
CONSOLE_COMPACT_PX = CONTROL_PX
_ON_CONSOLE_DESKTOP = ("() => !!document.querySelector('.dashboard-shell--console')"
                       " && matchMedia('screen and (min-width: 960px)').matches")


def on_console_desktop(page):
    """True for a Console page at a width where the compact Console controls apply."""
    return bool(page.evaluate(_ON_CONSOLE_DESKTOP))


def tap_floor(page, minimum=MIN_HIT_TARGET_PX):
    """The least drawn size of a control on this page: `minimum`, or the compact Console size on a
    Console page from 960px."""
    return min(minimum, CONSOLE_COMPACT_PX) if on_console_desktop(page) else minimum


def assert_hit_target(page, selector, where, minimum=MIN_HIT_TARGET_PX):
    """The shared hit-area check with the floor of this page: compact on a Console page from
    960px, `minimum` everywhere else."""
    return _assert_hit_target(page, selector, where, tap_floor(page, minimum))


# --- the wake interval control ---------------------------------------------------------------

# A frame's wake interval: a minutes field with its stepper from 960px or without script, the
# native list of minutes on a phone with script.
WAKE_FIELD = "#wake-interval-m"
WAKE_MENU = "[data-minutes-menu]"
WAKE_CONTROL = WAKE_FIELD + ":visible, " + WAKE_MENU + ":visible"


def wake_control(page):
    """The wake interval control the person sees at this width."""
    return page.locator(WAKE_CONTROL).first


def set_wake_minutes(page, minutes):
    """Set the wake interval the way the person does: type it in the field, or pick it in the
    phone's list (whose values are 1, 2, 5, 10, 15, 30 and 60 minutes)."""
    control = wake_control(page)
    control.wait_for(state="visible")
    if control.evaluate("el => el.tagName") == "SELECT":
        control.select_option(str(minutes))
    else:
        control.fill(str(minutes))


def other_wake_minutes(page, first=15, second=30):
    """`first`, or `second` when `first` is already the stored value."""
    current = wake_control(page).input_value()
    return second if current == str(first) else first


# --- computed-style capture, sheet toggle, flatness and touch probes ----------------------

SWEPT_CONSOLE_ROUTES = (
    "/fleet", "/users", "/audit", "/airlines/manage", "/fleet?view=system", "/fleet/prepare",
    "/components/console", "/console/versions", "/update?type=" + FRAMELESS_TYPE)


def capture_computed(page):
    """Every element's computed style (and its `::before`/`::after`) as the snapshot tool
    captures them, as a list of rows. The capture script is the one of
    `computed_style_snapshot`, imported and not copied."""
    import computed_style_snapshot

    return json.loads(page.evaluate(computed_style_snapshot._CAPTURE_JS))


_SET_SHEETS = """args => {
  const links = [...document.querySelectorAll('link[rel="stylesheet"]')]
    .filter(l => (l.getAttribute('href') || '').startsWith(args.prefix)
      && !(l.getAttribute('href') || '').startsWith(args.phone)
      && (l.getAttribute('href') || '').includes(args.only));
  links.forEach(l => { l.disabled = !args.enabled; });
  return links.length;
}"""


def set_console_sheets_enabled(page, enabled, only=""):
    """Turn every desktop Console stylesheet link on or off (the phone sheet is left as it is);
    the number of links switched, or only those whose address contains `only`. A page that links
    none returns 0, so a caller can tell a vacuous comparison."""
    return page.evaluate(_SET_SHEETS, {
        "prefix": CONSOLE_SHEET_PREFIX, "phone": PHONE_SHEET_PREFIX, "enabled": enabled,
        "only": only})


_BACKDROP_OFFENDERS = """root => [...document.querySelectorAll(root + ', ' + root + ' *')]
  .filter(e => {
    const s = getComputedStyle(e);
    return (s.backdropFilter && s.backdropFilter !== 'none')
      || (s.webkitBackdropFilter && s.webkitBackdropFilter !== 'none');
  })
  .map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'))"""


def backdrop_offenders(page, root=".dashboard-shell"):
    """The elements of `root` (itself included) that blur what is behind them."""
    return page.evaluate(_BACKDROP_OFFENDERS, root)


_TOUCH_TARGET = """el => {
  el.scrollIntoView({block: 'center', inline: 'nearest'});
  const rect = el.getBoundingClientRect();
  const own = getComputedStyle(el);
  // The padding box is what a field with a transparent border draws; client sizes of an
  // input are its inner editor, so the borders come from the computed style.
  const edge = {top: parseFloat(own.borderTopWidth), left: parseFloat(own.borderLeftWidth),
                right: parseFloat(own.borderRightWidth), bottom: parseFloat(own.borderBottomWidth)};
  // The pseudo-element that carries the hit area, when there is one.
  const after = ['::after', '::before'].map(p => getComputedStyle(el, p)).find(
    p => p.content !== 'none' && p.content !== 'normal' && p.position === 'absolute'
         && !p.content.startsWith('attr('));
  const box = (left, top, width, height) => ({left, top, width, height});
  let area = box(rect.left, rect.top, rect.width, rect.height);
  let extension = 'border box';
  if (after) {
    // An absolutely placed pseudo-element is offset from the padding box.
    area = box(rect.left + edge.left + parseFloat(after.left),
               rect.top + edge.top + parseFloat(after.top),
               parseFloat(after.width), parseFloat(after.height));
    extension = 'pseudo-element';
  }
  const drawn = box(rect.left + edge.left, rect.top + edge.top,
                    rect.width - edge.left - edge.right, rect.height - edge.top - edge.bottom);
  const CONTROLS = 'a[href], button, input, select, textarea, summary, label, [role="button"]';
  const mid = area.left + area.width / 2;
  const sides = [area.top + 2, area.top + area.height - 2].map(y => {
    const hit = document.elementFromPoint(mid, y);
    return {owns: !!hit && el.contains(hit),
            neighbour: !!hit && !el.contains(hit) && !!hit.closest(CONTROLS)};
  });
  const cx = drawn.left + drawn.width / 2, cy = drawn.top + drawn.height / 2;
  const inner = [[drawn.left + 2, cy], [drawn.left + drawn.width - 2, cy],
                 [cx, drawn.top + 2], [cx, drawn.top + drawn.height - 2]].map(point => {
    const hit = document.elementFromPoint(point[0], point[1]);
    return !!hit && el.contains(hit);
  });
  return {area, drawn, extension, sides, inner};
}"""

TOUCH_TARGET_MIN_PX = 44


def assert_touch_target(page, locator, stacked=False):
    """The control keeps a hit area of at least 44 by 44px (a pseudo-element, or the border
    box of a field); a point in the outer band of the hit area, on a side with no neighbouring
    control, reaches the control; and a point 2px inside each edge of the drawn box reaches
    the control or a descendant, so no neighbour's hit area covers it.

    `stacked=True` is for a control drawn flush against its neighbours (a sidebar item): the
    outer band of its area lies inside a neighbour's drawn box on both sides, so it cannot
    reach the control; the check then only requires that the band belongs to the control or to
    a neighbouring control, never to something else, and that the drawn box is the control's."""
    found = locator.evaluate(_TOUCH_TARGET)
    area = found["area"]
    assert area["width"] >= TOUCH_TARGET_MIN_PX - 0.5, found
    assert area["height"] >= TOUCH_TARGET_MIN_PX - 0.5, found
    stolen = [s for s in found["sides"] if not s["owns"] and not s["neighbour"]]
    assert not stolen, ("the outer band reaches something that is not a control", found)
    if not stacked:
        assert any(s["owns"] for s in found["sides"]), ("no free side reaches the control", found)
    assert all(found["inner"]), ("a neighbour covers the drawn box", found)
    return found


# --- the drawn boxes of a set of elements, for fine against coarse comparisons --------------

_DRAWN_RECTS = """selector => [...document.querySelectorAll(selector)]
  .filter(e => e.getClientRects().length > 0)
  .map(e => {
    const r = e.getBoundingClientRect();
    const own = getComputedStyle(e);
    const label = (e.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 24);
    return {label: label, left: r.left, top: r.top + window.scrollY, width: r.width,
            height: r.height, pad: own.paddingTop + own.marginTop};
  })"""


def drawn_rects(page, selector):
    """The bounding box of every visible match of `selector`, in document coordinates and
    rounded to 0.5px, in document order. The padding and margin above each element ride along,
    so a coarse context that spaced items further apart differs even where boxes agree."""
    rows = page.evaluate(_DRAWN_RECTS, selector)
    return [{key: (round(value * 2) / 2 if isinstance(value, (int, float)) else value)
             for key, value in row.items()} for row in rows]


def assert_same_drawing(fine, coarse, tolerance=0.5):
    """Two `drawn_rects` lists draw the same boxes (within `tolerance` px); the message names
    the first element that differs."""
    assert len(fine) == len(coarse), ("different number of elements", len(fine), len(coarse))
    assert fine, "nothing was drawn, so there is nothing to compare"
    for index, (one, other) in enumerate(zip(fine, coarse)):
        assert one["label"] == other["label"], ("element %d differs" % index, one, other)
        assert one["pad"] == other["pad"], ("element %d is spaced differently" % index, one, other)
        for key in ("left", "top", "width", "height"):
            assert abs(one[key] - other[key]) <= tolerance, (
                "element %d (%s) differs in %s" % (index, one["label"], key), one, other)


# --- shared probes of the flat Console contract: shadows, radii, control heights, hit areas ----

# A shadow is anything that lifts a box: an offset, a blur or an outer layer. An inset spread
# with no offset and no blur is an edge (a segmented control's 1px outline, a hollow status dot's
# ring), so it is not one.
SHADOWS_JS = """() => {
  const edge = /^(?:(?:rgba?|color)\\([^)]*\\) 0px 0px 0px [\\d.]+px inset(?:, )?)+$/;
  return [...document.querySelectorAll('.dashboard-shell--console, .dashboard-shell--console *')]
    .filter(e => { const s = getComputedStyle(e).boxShadow; return s !== 'none' && !edge.test(s); })
    .map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'));
}"""

# The surfaces and the rectangular controls. A pill, a switch, a dot and an avatar keep their
# round shape by design, so a fully rounded box is not a rectangular control.
RADII_JS = """() => [...document.querySelectorAll(
    ['.group', 'section', '[class*="card"]', '.btn', 'button', 'input', 'select', 'textarea',
     'dialog', '[class*="menu__panel"]', '.toast', '.sidebar-link']
    .map(s => '.dashboard-shell--console ' + s).join(', '))]
  .filter(e => e.getClientRects().length > 0
    && !e.matches('.switch, .switch *, .dot, .users-avatar, [class*="pill"], [type=checkbox], [type=radio]'))
  .map(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const radius = Math.max(...[s.borderTopLeftRadius, s.borderTopRightRadius,
      s.borderBottomLeftRadius, s.borderBottomRightRadius].map(parseFloat));
    const round = radius >= Math.min(r.width, r.height) / 2 - 0.5;
    return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
            radius: radius, round: round};
  }).filter(f => f.radius > 6 && !f.round)"""


CONTROLS_JS = """() => [...document.querySelectorAll(
    '.dashboard-shell--console main :is(button, input, select), '
    + '.dashboard-shell--console .dashboard-sidebar :is(button, input, select)')]
  .filter(e => e.checkVisibility({visibilityProperty: true, contentVisibilityAuto: true})
    && !e.matches('[type=checkbox], [type=radio], [type=hidden], [type=range], [type=file], .switch')
    // A native list laid unseen over a whole row: the row is what is drawn, not the select.
    && getComputedStyle(e).opacity !== '0'
    // Sign out is the last item of the sidebar column: an item height, not a control height.
    && !e.matches('.sidebar-footer .logout-form button'))
  .map(e => {
    // A segmented choice sits inside the 28px track that is the control.
    const host = e.matches('.theme-option, .battery-unit__option')
      ? e.closest('.theme-form, .battery-unit') || e : e;
    const s = getComputedStyle(host), r = host.getBoundingClientRect();
    // Only a field's 8px hit-area border is not part of what is drawn.
    const padded = s.borderTopColor === 'rgba(0, 0, 0, 0)' && parseFloat(s.borderTopWidth) >= 4;
    const height = padded ? r.height - parseFloat(s.borderTopWidth) - parseFloat(s.borderBottomWidth)
                          : r.height;
    return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
            height: height, slot: !!e.closest('.airlines-subrow .airlines-act-gate')};
  })"""


NO_FREE_SIDE = "no free side reaches the control"


def assert_hit_area(page, locator):
    """The 44px hit area of one control. A control in a dense stack (a sidebar item, a row of a
    table) has a neighbour's drawn box under both of its outer bands: it is then checked as a
    stacked control, whose bands may only belong to a neighbouring control."""
    try:
        assert_touch_target(page, locator)
    except AssertionError as error:
        if NO_FREE_SIDE not in str(error):
            raise
        assert_touch_target(page, locator, stacked=True)


LABEL_KEPT = 12


def same_drawing_label(rects):
    """The rects with the digits of each label blanked and the label cut to its first
    LABEL_KEPT characters: a relative time ("2 min ago") moves on between two loads of a page,
    and a changed digit count shifts where the captured label ends; neither says anything about
    how the control is drawn."""
    return [dict(rect, label=re.sub(r"\d+", "#", rect["label"])[:LABEL_KEPT]) for rect in rects]
