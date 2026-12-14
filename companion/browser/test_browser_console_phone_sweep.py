# SPDX-License-Identifier: AGPL-3.0-only
"""The closing sweep of the Console on a phone: every Console route at 390px, in Light and Dark,
under a touch pointer. Every control keeps a 44px hit area, every line of text reads at 4.5:1
against what is painted behind it, and a control reached with the keyboard shows a visible
focus ring. The routes and their seed are the desktop sweep's, so a page joins both sweeps by
being added to `SWEPT_CONSOLE_ROUTES`."""

import re

import pytest

from companion.browser.test_browser_console_helpers import assert_hit_area, console_page
from console_sweep_support import SWEEP_ROUTES, sweep_path, sweep_rig

pytestmark = pytest.mark.browser

PHONE = {"width": 390, "height": 844}
THEMES = ("light", "dark")


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    return sweep_rig(module_app_server_factory, tmp_path_factory)

# Every control a finger reaches on a phone Console page, the tab bar included.
_TOUCHED = ("main .btn", "main summary", "main .filter-chip", "main a.row",
            "main input:not([type=hidden])", "main select", ".tab-bar__link")

_VISIBLE = "e => e.checkVisibility({visibilityProperty: true, contentVisibilityAuto: true})"

# Each element that holds text of its own: its colour and the first opaque colour painted
# behind it (its own or an ancestor's background, the root last). Text that sits on a
# translucent wash reads against the opaque colour under the wash, a close approximation.
_TEXT_PAIRS = """() => {
  const visible = %s;
  const solid = c => { const m = c.match(/[\\d.]+/g); return m && (m.length < 4 || +m[3] === 1); };
  // The active tab's label is drawn over the sliding accent pill, a sibling of the links.
  const slider = document.querySelector('.tab-bar--slider .tab-bar__slider');
  const behind = e => {
    if (slider && e.closest('.tab-bar__link--active')) return getComputedStyle(slider).backgroundColor;
    for (let n = e; n; n = n.parentElement) {
      const bg = getComputedStyle(n).backgroundColor; if (solid(bg)) return bg; }
    return getComputedStyle(document.documentElement).backgroundColor; };
  const owns = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  return [...document.querySelectorAll('.dashboard-shell--console main *, .tab-bar *')]
    // A visually hidden label (a 1px clipped box) is read by a screen reader, never seen.
    .filter(e => owns(e) && visible(e) && e.getBoundingClientRect().width > 1
      && !e.closest('[disabled], [aria-disabled=true], svg'))
    .map(e => ({text: e.textContent.trim().slice(0, 30), fg: getComputedStyle(e).color,
                bg: behind(e), opacity: getComputedStyle(e).opacity}));
}""" % _VISIBLE

_FOCUS_RING = """() => { const e = document.activeElement, s = getComputedStyle(e);
  return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
          style: s.outlineStyle, width: parseFloat(s.outlineWidth), inMain: !!e.closest('main')}; }"""


def _rgb(text):
    """[r, g, b(, a)] on 0-255 from a computed `rgb()`, `rgba()` or `color(srgb ...)`."""
    if text.startswith("color(srgb"):
        values = [float(v) for v in re.findall(r"[\d.]+", text)]
        return [v * 255 for v in values[:3]] + values[3:]
    return [float(v) for v in re.findall(r"[\d.]+", text)]


def _luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg, bg):
    """WCAG contrast of `fg` (alpha composed over the opaque `bg`) against `bg`."""
    fg, bg = _rgb(fg), _rgb(bg)
    alpha = fg[3] if len(fg) > 3 else 1.0
    fg = [alpha * f + (1 - alpha) * b for f, b in zip(fg[:3], bg[:3])]
    high, low = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _pages(new_context, rig, theme, **kwargs):
    for route in SWEEP_ROUTES:
        with console_page(new_context, rig.server, sweep_path(rig, route), PHONE, theme=theme,
                          **kwargs) as page:
            yield route, page


@pytest.mark.parametrize("theme", THEMES)
def test_every_phone_console_control_keeps_a_44px_hit_area(new_context, rig, theme):
    touched, short = 0, []
    for route, page in _pages(new_context, rig, theme, coarse=True):
        for selector in _TOUCHED:
            controls = page.locator(selector)
            for index in range(controls.count()):
                if controls.nth(index).is_visible():
                    try:
                        assert_hit_area(page, controls.nth(index))
                    except AssertionError as error:
                        short.append((route, selector, controls.nth(index).inner_text()[:20],
                                      str(error)[:160]))
                    touched += 1
    assert short == [], "\n".join(map(str, short))
    assert touched > 100


@pytest.mark.parametrize("theme", THEMES)
def test_every_phone_console_text_reads_at_4_5_to_1(new_context, rig, theme):
    read = 0
    for route, page in _pages(new_context, rig, theme):
        pairs = page.evaluate(_TEXT_PAIRS)
        low = [(pair, round(_contrast(pair["fg"], pair["bg"]), 2))
               for pair in pairs if _contrast(pair["fg"], pair["bg"]) < 4.5]
        read += len(pairs)
        assert low == [], "%s\n%s" % (route, "\n".join(map(str, low)))
    assert read > 300


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_console_control_reached_by_keyboard_shows_its_focus_ring(
        new_context, rig, theme):
    reached = 0
    for route, page in _pages(new_context, rig, theme):
        for _ in range(12):
            page.keyboard.press("Tab")
            ring = page.evaluate(_FOCUS_RING)
            if ring["name"].startswith("body"):
                continue
            reached += 1
            assert ring["style"] != "none" and ring["width"] >= 2, (route, ring)
    assert reached > 50
