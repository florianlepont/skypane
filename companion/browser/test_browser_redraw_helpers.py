# SPDX-License-Identifier: AGPL-3.0-only
"""Shared pieces of the image-refresh stepper browser tests: the selectors, a signed-in
Console page of a frame's settings and the stepper's readers."""
import animation_settle

import fleet_console_support as fx
from companion import auth
from server import device_config, device_dirs, fleet_db
from companion.browser.test_browser_ux_helpers import _login

__test__ = False

_SETTLED = animation_settle.SETTLED
BAR = "[data-dirty-bar]"
SELECT = "#redraw-period"  # the list that posts
VALUE = "#redraw-period-value"  # the stepper's field
TILE = ".fleet-tile:has(#wake-interval-m)"
IMAGE_TILE = ".fleet-tile:has(#redraw-period)"
WAKE_S = 600

def _plain(text):
    return " ".join(text.replace(" ", " ").split())


def _open(new_context, server, viewport, lang, redraw_s=None, debug_until_s=None):
    seed = fx.seed_fleet(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        frame = fleet_db.get_device(conn, seed.live_id)
    finally:
        conn.close()
    device_config.save_device_config(
        device_dirs.resolve_state_dir(server.state_dir, frame["state_path"]),
        wake_interval_s=WAKE_S, redraw_interval_s=redraw_s,
        redraw_debug_until_s=debug_until_s)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/fleet?tab=settings&frame=" + seed.live_id))
    page.wait_for_function(_SETTLED, timeout=15000)
    # The stepper from 960px, the native list on a phone.
    page.locator(VALUE + ":visible, " + SELECT + ":visible").first.wait_for(state="visible")
    return context, page


UNIT = IMAGE_TILE + " [data-choice-unit]"


def _field(page):
    """What the field itself holds: the number alone."""
    return page.locator(VALUE).input_value()


def _unit(page):
    return page.locator(UNIT).inner_text()


def _shown(page):
    """The choice as a person reads it: the field's number, then the unit after the field."""
    return _field(page) + " " + _unit(page)


def _posted(page):
    return page.locator(SELECT).input_value()


def _press(page, name, times=1):
    for _ in range(times):
        page.locator("[data-choice-step='%d']" % name).click()


def _hint(page):
    return _plain(page.locator("#redraw-period-hint").inner_text())


def _wake_texts(page):
    """The wake-interval tile's own text."""
    return page.locator(TILE).evaluate(
        """tile => {
            const own = [];
            for (const el of tile.querySelectorAll(
                    '.fleet-tile__label, .fleet-tile__value, .fleet-tile__meta,'
                    + ' #wake-interval-hint')) {
                own.push(el.innerText.replace(/\\s+/g, ' ').trim());
            }
            return own;
        }""")


def _save(page):
    page.locator(BAR).wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)
    with page.expect_navigation():
        page.locator(BAR + " .dirty-bar__save").click()
    page.locator(VALUE).wait_for(state="visible")
