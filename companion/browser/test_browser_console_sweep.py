# SPDX-License-Identifier: AGPL-3.0-only
"""The closing sweep over every Console route built so far, at 960 and 1280px in Light and Dark:
no blur, no shadow, no surface or rectangular control with a radius above 6px, no horizontal
overflow and compact controls for every pointer. Under a touch pointer every control is
drawn exactly as it is for a mouse and keeps a 44px hit area that never covers a neighbour. The
French Console fits. The routes are read from `SWEPT_CONSOLE_ROUTES`, so a later page joins the
sweep by being added to that tuple."""

import time

import pytest

import console_release_support as crs
import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import oidc
from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, CONTROLS_JS, RADII_JS, SHADOWS_JS, SWEPT_CONSOLE_ROUTES, ConsoleRig, assert_hit_area,
    assert_same_drawing, backdrop_offenders, console_page, drawn_rects, same_drawing_label)
from companion.browser.test_browser_ux_helpers import seed_state_dir
from companion.console import prepare as console_prepare
from server import device_config, device_dirs, fleet_db, fleet_ops

pytestmark = pytest.mark.browser

VIEWPORTS = (pytest.param({"width": 960, "height": 800}, id="960"),
             pytest.param({"width": 1280, "height": 900}, id="1280"))
WIDE = {"width": 1280, "height": 900}
NARROW = {"width": 960, "height": 800}
THEMES = ("light", "dark")
ORIGIN = "https://frames.example.test"

# Pages that need the seeded fleet to name them, by the word that stands for each.
SEEDED_ROUTES = ("frame", "pending", "retired", "battery", "label", "versions")
ROUTES = SWEPT_CONSOLE_ROUTES + SEEDED_ROUTES


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    """The Console fleet, a published release (so Prepare a frame shows its steps), one prepared
    frame (so its label page exists) and the release pages' rollout."""
    scratch = tmp_path_factory.mktemp("console-sweep-release")
    seeds, prepared = [], []

    def seed(state_dir):
        fleet = fx.seed_fleet(state_dir)
        seeds.append(fleet)
        live_dir = device_dirs.resolve_state_dir(
            state_dir, device_dirs.state_path_for(fleet.live_id))
        seed_state_dir(state_dir, frame=live_dir)
        # The live frame sits on a debugging period, so its page also draws the Debug mode row
        # and the warning field that the sweep checks for size, flatness, touch and French fit.
        device_config.save_device_config(
            live_dir, wake_interval_s=60, redraw_interval_s=120,
            redraw_debug_until_s=time.time() + 24 * 3600)
        built.publish_with_frame_set(state_dir, fp.RELEASE_TAG, fp.LIVE_TYPE, scratch / "scratch")
        crs.seed_release_pages(state_dir)
        conn = fleet_db.connect(state_dir)
        try:
            prepared.append(fleet_ops.prepare_commit(
                conn, state_dir, "02:00:00:00:00:01", fp.LIVE_TYPE, "fw-v1.2.2", "ab" * 32,
                fx.ACTOR, environ={oidc.ENV_PUBLIC_URL: ORIGIN}).label_id)
        finally:
            conn.close()

    server = module_app_server_factory(
        seed=seed, fake_providers=True,
        env_overrides=dict(
            crs.SECOND_HARDWARE_ENV, **{oidc.ENV_PUBLIC_URL: ORIGIN,
                                        console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE}))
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
        "versions": "/fleet?frame=%s&view=versions" % seed.live_id,
        "label": "/fleet/prepare/label/%s" % rig.label_id,
    }.get(route, route)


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
