# SPDX-License-Identifier: AGPL-3.0-only
"""Touch proof for the controls the second feedback round added: on a touch laptop or a tablet
(a coarse pointer at a desktop width) the Console link, the image-refresh stepper and the
removal confirmation are drawn compact but every one keeps a 44px hit area, and the stepper's
field keeps a 16px font so a touch browser does not zoom into it."""
import pytest

import fleet_console_support as fx
from co_manager_browser_support import Rig
from companion.browser.test_browser_console_helpers import console_page
from companion.browser.test_browser_ux_helpers import _assert_hit_target, _hit_area

pytestmark = pytest.mark.browser

DESKTOP = {"width": 1280, "height": 900}
HALF = 22  # half of the 44px target: the reach a control needs on every side that is free


def _assert_reach(page, selector, sides, where):
    """The hit area extends at least half of 44px on each named side (left, right, up,
    down). Where a neighbour sits closer than that, the neighbour's drawn control keeps the
    overlap, so only the free sides are measured."""
    reach = dict(zip(("left", "right", "up", "down"), _hit_area(page, selector)["reach"]))
    for side in sides:
        assert reach[side] >= HALF - 1, (where, selector, side, reach)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_console_link_keeps_a_44px_target_on_a_touch_screen(app_server_in_process, new_context, theme):
    seed = fx.seed_fleet(app_server_in_process.state_dir)
    with console_page(
            new_context, app_server_in_process, "/devices/%s/" % seed.live_id, DESKTOP,
            theme=theme, coarse=True) as page:
        _assert_hit_target(page, ".console-link .sidebar-link", "console link")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_refresh_stepper_keeps_44px_targets_and_a_16px_field_on_a_touch_screen(
        app_server_in_process, new_context, theme):
    rig = Rig(app_server_in_process)
    path = "/fleet?tab=settings&frame=" + rig.seed.owned_id
    with console_page(new_context, app_server_in_process, path, DESKTOP, theme=theme,
                      coarse=True) as page:
        # A mid-list choice: both buttons are enabled and so both can be hit.
        page.locator("[data-choice-step='1']").click()
        page.locator("[data-choice-step='1']").click()
        # The two buttons sit a few pixels from the field, which keeps the overlap; every
        # other side is free and reaches half of 44px.
        _assert_reach(page, "[data-choice-step='-1']", ("left", "up", "down"), "stepper")
        _assert_reach(page, "[data-choice-step='1']", ("right", "up", "down"), "stepper")
        _assert_hit_target(page, "#redraw-period-value", "image refresh field")
        size = page.locator("#redraw-period-value").evaluate(
            "el => parseFloat(getComputedStyle(el).fontSize)")
        assert size >= 16


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_removal_dialog_and_its_link_keep_44px_targets_on_a_touch_screen(
        app_server_in_process, new_context, theme):
    rig = Rig(app_server_in_process)
    path = "/fleet?tab=access&frame=" + rig.seed.owned_id
    with console_page(new_context, app_server_in_process, path, DESKTOP, theme=theme,
                      coarse=True) as page:
        # The row below keeps its own overlap; the other three sides reach half of 44px.
        _assert_reach(page, ".co-manager__remove-btn", ("left", "right", "up"), "remove link")
        page.locator(".co-manager__remove-btn").click()
        page.locator("dialog.modal--confirm[open]").wait_for(state="visible")
        for selector in ("dialog.modal--confirm button.btn--danger",
                         "dialog.modal--confirm a.modal__dismiss"):
            _assert_hit_target(page, selector, "removal dialog")
