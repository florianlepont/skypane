# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the battery history downloads on the System view and on a frame's
Battery page: the tile reaches its block, every link is at least 44 px tall, nothing scrolls
sideways at phone and desktop width in English and French, and following a link answers with an
NDJSON attachment."""
import datetime
import re

import pytest

import fleet_console_support as fx
from companion import auth
from companion.test_browser_ux_helpers import _assert_no_page_overflow, _login
from server import history_db

pytestmark = pytest.mark.browser

PHONE = {"width": 360, "height": 800}
DESKTOP = {"width": 1280, "height": 900}
VIEWPORTS = [PHONE, DESKTOP]
IDS = ["360", "1280"]
ROUTE = "/fleet/export/battery-history"
BLOCK = "#system-card-battery-history"


def _open(new_context, server, viewport, lang, path):
    seed = fx.seed_fleet(server.state_dir)
    now = datetime.datetime.now(datetime.timezone.utc)
    with history_db.open_db(server.state_dir) as conn:
        for i in range(4):
            stamp = now - datetime.timedelta(hours=6 * (3 - i), seconds=20)
            history_db.record_device_health(
                conn, stamp.isoformat(timespec="seconds"), battery_mv=4050 - 9 * i)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + path.replace("{live}", seed.live_id))
    page.locator("main").wait_for(state="visible")
    return context, page, seed


def _hrefs(page, selector):
    return page.eval_on_selector_all(selector, "els => els.map(e => e.getAttribute('href'))")


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=IDS)
def test_the_tile_reaches_its_block_and_every_download_link_is_a_44px_target(
        new_context, app_server_in_process, viewport, lang):
    context, page, _seed = _open(
        new_context, app_server_in_process, viewport, lang, "/fleet?view=system")
    where = "battery-history/%d/%s" % (viewport["width"], lang)
    try:
        page.locator("main .fleet-tile[href='#system-topic-battery-history']").click()
        page.wait_for_timeout(600)
        box = page.locator(BLOCK).bounding_box()
        assert 0 <= box["y"] < viewport["height"], where
        links = page.locator(BLOCK + " a.text-link")
        # Three frames, one hardware type and the whole fleet.
        assert links.count() == 5, where
        for index in range(links.count()):
            assert links.nth(index).is_visible(), where
            assert links.nth(index).bounding_box()["height"] >= 44, where
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"), where
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=IDS)
def test_following_a_link_downloads_an_ndjson_attachment(
        new_context, app_server_in_process, viewport):
    context, page, seed = _open(
        new_context, app_server_in_process, viewport, "en", "/fleet?view=system")
    try:
        hrefs = _hrefs(page, BLOCK + " a.text-link")
        assert "%s?frame=%s" % (ROUTE, seed.live_id) in hrefs
        assert ROUTE in hrefs
        for href in hrefs:
            response = context.request.get(app_server_in_process.base_url() + href)
            assert response.status == 200, href
            assert response.headers["content-type"].startswith("application/x-ndjson"), href
            assert re.search(
                r'^attachment; filename="battery-history-[\w.-]+\.ndjson"$',
                response.headers["content-disposition"]), href
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=IDS)
def test_a_frames_battery_page_has_a_working_download_link(
        new_context, app_server_in_process, viewport, lang):
    context, page, seed = _open(
        new_context, app_server_in_process, viewport, lang, "/fleet?frame={live}&view=battery")
    where = "battery-page/%d/%s" % (viewport["width"], lang)
    try:
        link = page.locator("main a.text-link[href*='battery-history']")
        assert link.count() == 1, where
        assert link.is_visible() and link.bounding_box()["height"] >= 44, where
        assert link.inner_text().strip() == {
            "en": "Download the battery history",
            "fr": "Télécharger l’historique de batterie"}[lang], where
        assert link.get_attribute("href") == "%s?frame=%s" % (ROUTE, seed.live_id), where
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        response = context.request.get(app_server_in_process.base_url() + link.get_attribute("href"))
        assert response.status == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
    finally:
        context.close()
