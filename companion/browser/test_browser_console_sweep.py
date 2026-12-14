# SPDX-License-Identifier: AGPL-3.0-only
"""The closing sweep over every Console route built so far, at 960 and 1280px in Light and Dark:
no blur, no shadow, no surface or rectangular control with a radius above 6px, no horizontal
overflow and compact controls for every pointer. Under a touch pointer every control is
drawn exactly as it is for a mouse and keeps a 44px hit area that never covers a neighbour. The
French Console fits. The routes are read from `SWEPT_CONSOLE_ROUTES`, so a later page joins the
sweep by being added to that tuple."""

import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, CONTROLS_JS, RADII_JS, SHADOWS_JS, assert_hit_area, assert_same_drawing,
    backdrop_offenders, console_page, drawn_rects, same_drawing_label)
from console_sweep_support import SWEEP_ROUTES, sweep_path, sweep_rig

pytestmark = pytest.mark.browser

VIEWPORTS = (pytest.param({"width": 960, "height": 800}, id="960"),
             pytest.param({"width": 1280, "height": 900}, id="1280"))
WIDE = {"width": 1280, "height": 900}
NARROW = {"width": 960, "height": 800}
THEMES = ("light", "dark")
ROUTES = SWEEP_ROUTES


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    return sweep_rig(module_app_server_factory, tmp_path_factory)


_path = sweep_path


def _pages(new_context, rig, viewport, theme, lang="en", **kwargs):
    for route in ROUTES:
        with console_page(new_context, rig.server, _path(rig, route), viewport, theme=theme,
                          lang=lang, **kwargs) as page:
            yield route, page


# --- flat: no blur, no shadow, no large radius, no overflow -------------------------------

@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_console_route_is_flat_unblurred_and_fits_the_width(
        new_context, rig, viewport, theme):
    seen = 0
    for route, page in _pages(new_context, rig, viewport, theme):
        seen += 1
        assert backdrop_offenders(page) == [], route
        assert page.evaluate(SHADOWS_JS) == [], route
        assert page.evaluate(RADII_JS) == [], route
        overflow = page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        assert overflow[0] <= overflow[1], (route, overflow)
    assert seen == len(ROUTES)


# --- compact controls ---------------------------------------------------------------

# The one documented exception: the add-picture button of an Editor type row is that row's 26px
# slot (the add button of the missing-pictures section is a plain compact button).
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_visible_button_input_and_select_is_control_height(new_context, rig, viewport, theme):
    counted = 0
    for route, page in _pages(new_context, rig, viewport, theme):
        for control in page.evaluate(CONTROLS_JS):
            counted += 1
            if control["slot"]:
                assert abs(control["height"] - 26) <= 1, (route, control)
            else:
                assert abs(control["height"] - CONTROL_PX) <= 1, (route, control)
    assert counted > 20


# --- French fits at 960px -----------------------------------------------------------------

_CLIPPED = """() => [...document.querySelectorAll(
    '.dashboard-shell--console .sidebar-link, .dashboard-shell--console main .btn, '
    + '.dashboard-shell--console main .row__label, .dashboard-shell--console main summary')]
  .filter(e => e.checkVisibility({visibilityProperty: true, contentVisibilityAuto: true}))
  .filter(e => e.scrollWidth > e.clientWidth + 1)
  .map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.')
            + ': ' + e.textContent.trim().replace(/\\s+/g, ' ').slice(0, 40))"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_french_console_fits_at_960px(new_context, rig, theme):
    for route, page in _pages(new_context, rig, NARROW, theme, lang="fr"):
        assert page.evaluate(_CLIPPED) == [], route
        overflow = page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        assert overflow[0] <= overflow[1], (route, overflow)


# --- touch: the same drawing and an invisible 44px hit area -------------------------------

# Every control the touch rule covers.
_DRAWN = ("main .btn", "main summary", "main .filter-chip", ".dashboard-sidebar .sidebar-link",
          "main .fleet-debug-back")


@pytest.mark.parametrize("theme", THEMES)
def test_touch_draws_every_control_as_a_mouse_does_and_keeps_a_44px_hit_area(
        new_context, rig, theme):
    touched = 0
    for route in ROUTES:
        with console_page(new_context, rig.server, _path(rig, route), WIDE, theme=theme) as fine:
            fine_rects = {selector: drawn_rects(fine, selector) for selector in _DRAWN}
        with console_page(new_context, rig.server, _path(rig, route), WIDE, theme=theme,
                          coarse=True) as coarse:
            # Every box is read before a hit check scrolls the page: the sidebar is sticky, so
            # its document position moves with the scroll.
            coarse_rects = {selector: drawn_rects(coarse, selector) for selector in _DRAWN}
            for selector in _DRAWN:
                if fine_rects[selector] or coarse_rects[selector]:
                    assert_same_drawing(
                        same_drawing_label(fine_rects[selector]),
                        same_drawing_label(coarse_rects[selector]))
            for selector in _DRAWN:
                visible = [i for i in range(coarse.locator(selector).count())
                           if coarse.locator(selector).nth(i).is_visible()]
                for index in visible:
                    assert_hit_area(coarse, coarse.locator(selector).nth(index))
                    touched += 1
    assert touched > 50
