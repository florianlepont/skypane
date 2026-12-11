# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser proof of the debugging periods of the image-refresh stepper in
the Console: an administrator walks the stepper to 2 and 5 minutes, the field
turns warning-coloured and the Debug mode row appears under the Image refresh
row (in English and French), the row's button returns to 15 minutes, a saved
debug period comes back with its row after a reload, and the row works from the
served page without script."""
import time

import pytest

import fleet_console_support as fx
from companion.browser.test_browser_redraw_helpers import (
    BAR, IMAGE_TILE, SELECT, VALUE, WAKE_S, _SETTLED, _hint, _plain, _posted, _press, _save,
    _shown)
from companion import auth
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, _login, _no_js_page
from server import device_config, device_dirs, fleet_db

pytestmark = pytest.mark.browser

ROW = "[data-debug-row]"
BACK = ROW + " .fleet-debug-back"
DAY = 24 * 3600

TEXTS = {
    "en": {
        "label": "Debug mode", "back": "Back to 15 min",
        "message": "An image every %s min drains the battery and wears the screen much faster. "
                   "Back to 15 min automatically on ",
    },
    "fr": {
        "label": "Mode débogage", "back": "Revenir à 15 min",
        "message": "Une image toutes les %s min épuise la batterie et use l’écran beaucoup plus "
                   "vite. Retour automatique à 15 min le ",
    },
}

WARN_COLOUR = """() => {
  const probe = document.createElement('span');
  probe.style.color = 'var(--color-status-warn)';
  document.body.appendChild(probe);
  const colour = getComputedStyle(probe).color;
  probe.remove();
  return colour;
}"""


def _page_path(server, route):
    """`route` as the path the server answers for a frame's page, for helpers that join a base
    address and a path themselves."""
    return server.url(route)[len(server.base_url()):]


def _live_dir(server):
    """The directory of the administrator's seeded frame, where its settings are stored."""
    conn = fleet_db.connect(server.state_dir)
    try:
        frame_id = fleet_db.get_device_by_mac(conn, fx.MAC_LIVE)["id"]
    finally:
        conn.close()
    return device_dirs.resolve_state_dir(server.state_dir, device_dirs.state_path_for(frame_id))


def _open(new_context, server, viewport, lang, redraw_s=None, debug_until_s=None):
    """A signed-in page of the seeded frame's settings, with its refresh period stored in the
    frame's own directory first."""
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(
        _live_dir(server), wake_interval_s=WAKE_S, redraw_interval_s=redraw_s,
        redraw_debug_until_s=debug_until_s)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/fleet?tab=settings&frame=" + seed.live_id))
    page.wait_for_function(_SETTLED, timeout=15000)
    page.locator(VALUE).wait_for(state="visible")
    return context, page


def _field_edge(page):
    return page.locator(VALUE).evaluate("el => getComputedStyle(el).borderTopColor")


def _row_text(page):
    return _plain(page.locator(ROW).inner_text())


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_stepper_walks_to_2_and_5_minutes_and_shows_the_warning_row(
        new_context, app_server_in_process, lang):
    texts = TEXTS[lang]
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, lang)
    try:
        assert page.locator(ROW).is_hidden()
        normal_edge = _field_edge(page)
        _press(page, -1)
        assert _posted(page) == "300" and _plain(_shown(page)) == "5 min"
        assert page.locator(ROW).is_visible()
        message = _row_text(page)
        assert texts["label"] in message
        assert (texts["message"] % "5") in message
        page.wait_for_function(_SETTLED, timeout=15000)
        assert _field_edge(page) == page.evaluate(WARN_COLOUR) != normal_edge
        _press(page, -1)
        assert _posted(page) == "120" and _plain(_shown(page)) == "2 min"
        assert (texts["message"] % "2") in _row_text(page)
        assert page.locator("[data-choice-step='-1']").is_disabled()
        # The row sits under the Image refresh row, in the same list.
        assert page.evaluate(
            """() => {
                const image = document.querySelector('%s');
                return image.nextElementSibling === document.querySelector('%s');
            }""" % (IMAGE_TILE, ROW))
        _press(page, 1, 2)
        assert _posted(page) == "900"
        assert page.locator(ROW).is_hidden()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert _field_edge(page) == normal_edge
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_row_button_posts_the_return_to_15_minutes(new_context, app_server_in_process, lang):
    texts = TEXTS[lang]
    server = app_server_in_process
    context, page = _open(
        new_context, server, VIEWPORT_DESKTOP, lang, redraw_s=300,
        debug_until_s=time.time() + DAY)
    try:
        assert _posted(page) == "300" and page.locator(ROW).is_visible()
        assert _plain(page.locator(BACK).inner_text()) == texts["back"]
        with page.expect_navigation():
            page.locator(BACK).click()
        page.locator(VALUE).wait_for(state="visible")
        assert _posted(page) == "900" and page.locator(ROW).is_hidden()
        stored = device_config.load_device_config(_live_dir(server))
        assert stored["redraw_interval_s"] is None and stored["redraw_debug_until_s"] is None
    finally:
        context.close()


def test_a_saved_debug_period_comes_back_with_its_row_and_deadline(
        new_context, app_server_in_process):
    server = app_server_in_process
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, "en")
    try:
        before = time.time()
        _press(page, -1, 2)
        _save(page)
        stored = device_config.load_device_config(_live_dir(server))
        assert stored["redraw_interval_s"] == 120
        assert before + DAY <= stored["redraw_debug_until_s"] <= time.time() + DAY
        assert _posted(page) == "120" and page.locator(ROW).is_visible()
        assert _hint(page).startswith("This period is not longer than")
    finally:
        context.close()


def test_a_period_past_its_deadline_is_shown_as_15_minutes(new_context, app_server_in_process):
    context, page = _open(
        new_context, app_server_in_process, VIEWPORT_DESKTOP, "en", redraw_s=120,
        debug_until_s=time.time() - 60)
    try:
        assert _posted(page) == "900" and page.locator(ROW).is_hidden()
        assert page.locator(BAR).is_hidden()
    finally:
        context.close()


def test_without_script_the_row_is_drawn_and_its_button_returns_to_15_minutes(
        new_context, app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(
        _live_dir(server), wake_interval_s=WAKE_S, redraw_interval_s=120,
        redraw_debug_until_s=time.time() + DAY)
    route = "/fleet?tab=settings&frame=" + seed.live_id
    with _no_js_page(new_context, server.base_url(), _page_path(server, route), viewport=VIEWPORT_DESKTOP) as page:
        assert page.locator(ROW).is_visible()
        assert page.locator(SELECT).is_visible()
        assert _plain(page.locator(BACK).inner_text()) == TEXTS["en"]["back"]
        with page.expect_navigation():
            page.locator(BACK).click()
    stored = device_config.load_device_config(_live_dir(server))
    assert stored["redraw_interval_s"] is None and stored["redraw_debug_until_s"] is None
