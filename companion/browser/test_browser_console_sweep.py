# SPDX-License-Identifier: AGPL-3.0-only
"""The closing sweep over every Console route built so far, at 960 and 1280px in Light and Dark:
no blur, no shadow, no surface or rectangular control with a radius above 6px, no horizontal
overflow and compact 28px controls for every pointer. Under a touch pointer every control is
drawn exactly as it is for a mouse and keeps a 44px hit area that never covers a neighbour. The
French Console fits. The routes are read from `SWEPT_CONSOLE_ROUTES`, so a later page joins the
sweep by being added to that tuple."""
import re

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import oidc
from companion.browser.test_browser_console_helpers import (
    SWEPT_CONSOLE_ROUTES, ConsoleRig, assert_same_drawing, assert_touch_target,
    backdrop_offenders, console_page, drawn_rects, seed_console)
from companion.console import prepare as console_prepare
from server import fleet_db, fleet_ops

pytestmark = pytest.mark.browser

VIEWPORTS = (pytest.param({"width": 960, "height": 800}, id="960"),
             pytest.param({"width": 1280, "height": 900}, id="1280"))
WIDE = {"width": 1280, "height": 900}
NARROW = {"width": 960, "height": 800}
THEMES = ("light", "dark")
ORIGIN = "https://frames.example.test"

# Pages that need the seeded fleet to name them, by the word that stands for each.
SEEDED_ROUTES = ("frame", "pending", "retired", "battery", "label")
ROUTES = SWEPT_CONSOLE_ROUTES + SEEDED_ROUTES


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    """The Console fleet, a published release (so Prepare a frame shows its steps) and one
    prepared frame (so its label page exists)."""
    scratch = tmp_path_factory.mktemp("console-sweep-release")
    seeds, prepared = [], []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))
        built.publish_with_frame_set(state_dir, fp.RELEASE_TAG, fp.LIVE_TYPE, scratch / "scratch")
        conn = fleet_db.connect(state_dir)
        try:
            prepared.append(fleet_ops.prepare_commit(
                conn, state_dir, "02:00:00:00:00:01", fp.LIVE_TYPE, "fw-v1.2.2", "ab" * 32,
                fx.ACTOR, environ={oidc.ENV_PUBLIC_URL: ORIGIN}).label_id)
        finally:
            conn.close()

    server = module_app_server_factory(
        seed=seed, fake_providers=True,
        env_overrides={oidc.ENV_PUBLIC_URL: ORIGIN, console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE})
    started = ConsoleRig(server, seeds[0])
    started.label_id = prepared[0]
    return started


def _path(rig, route):
    seed = rig.seed
    return {
        "frame": "/fleet?frame=%s" % seed.live_id,
        "pending": "/fleet?frame=%s" % seed.pending_id,
        "retired": "/fleet?frame=%s" % seed.retired_id,
        "battery": "/fleet?frame=%s&view=battery" % seed.live_id,
        "label": "/fleet/prepare/label/%s" % rig.label_id,
    }.get(route, route)


def _pages(new_context, rig, viewport, theme, lang="en", **kwargs):
    for route in ROUTES:
        with console_page(new_context, rig.server, _path(rig, route), viewport, theme=theme,
                          lang=lang, **kwargs) as page:
            yield route, page


# --- flat: no blur, no shadow, no large radius, no overflow -------------------------------

# A shadow is anything that lifts a box: an offset, a blur or an outer layer. An inset spread
# with no offset and no blur is an edge (a segmented control's 1px outline, a hollow status dot's
# ring), so it is not one.
_SHADOWS = """() => {
  const edge = /^(?:(?:rgba?|color)\\([^)]*\\) 0px 0px 0px [\\d.]+px inset(?:, )?)+$/;
  return [...document.querySelectorAll('.dashboard-shell--console, .dashboard-shell--console *')]
    .filter(e => { const s = getComputedStyle(e).boxShadow; return s !== 'none' && !edge.test(s); })
    .map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'));
}"""

# The surfaces and the rectangular controls. A pill, a switch, a dot and an avatar keep their
# round shape by design, so a fully rounded box is not a rectangular control.
_RADII = """() => [...document.querySelectorAll(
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


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_console_route_is_flat_unblurred_and_fits_the_width(
        new_context, rig, viewport, theme):
    seen = 0
    for route, page in _pages(new_context, rig, viewport, theme):
        seen += 1
        assert backdrop_offenders(page) == [], route
        assert page.evaluate(_SHADOWS) == [], route
        assert page.evaluate(_RADII) == [], route
        overflow = page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        assert overflow[0] <= overflow[1], (route, overflow)
    assert seen == len(ROUTES)


# --- compact: 28px controls ---------------------------------------------------------------

_CONTROLS = """() => [...document.querySelectorAll(
    '.dashboard-shell--console main :is(button, input, select), '
    + '.dashboard-shell--console .dashboard-sidebar :is(button, input, select)')]
  .filter(e => e.checkVisibility({visibilityProperty: true, contentVisibilityAuto: true})
    && !e.matches('[type=checkbox], [type=radio], [type=hidden], [type=range], [type=file], .switch'))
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


# The one documented exception: the add-picture button of an Editor type row is that row's 26px
# slot (the add button of the missing-pictures section is a plain 28px button).
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_visible_button_input_and_select_is_28px(new_context, rig, viewport, theme):
    counted = 0
    for route, page in _pages(new_context, rig, viewport, theme):
        for control in page.evaluate(_CONTROLS):
            counted += 1
            if control["slot"]:
                assert abs(control["height"] - 26) <= 1, (route, control)
            else:
                assert abs(control["height"] - 28) <= 1, (route, control)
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
_DRAWN = ("main .btn", "main summary", "main .filter-chip", ".dashboard-sidebar .sidebar-link")
_NO_FREE_SIDE = "no free side reaches the control"


def _assert_hit_area(page, locator):
    """The 44px hit area of one control. A control in a dense stack (a sidebar item, a row of a
    table) has a neighbour's drawn box under both of its outer bands: it is then checked as a
    stacked control, whose bands may only belong to a neighbouring control."""
    try:
        assert_touch_target(page, locator)
    except AssertionError as error:
        if _NO_FREE_SIDE not in str(error):
            raise
        assert_touch_target(page, locator, stacked=True)


def _same_drawing_label(rects):
    """The rects with the digits of each label blanked: a relative time ("2 min ago") moves on
    between two loads of a page and says nothing about how the control is drawn."""
    return [dict(rect, label=re.sub(r"\d+", "#", rect["label"])) for rect in rects]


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
                        _same_drawing_label(fine_rects[selector]),
                        _same_drawing_label(coarse_rects[selector]))
            for selector in _DRAWN:
                visible = [i for i in range(coarse.locator(selector).count())
                           if coarse.locator(selector).nth(i).is_visible()]
                for index in visible:
                    _assert_hit_area(coarse, coarse.locator(selector).nth(index))
                    touched += 1
    assert touched > 50
