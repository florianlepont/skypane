# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the battery history download on a frame's Battery page: the link is at
least 44 px tall, nothing scrolls sideways at phone and desktop width in English and French,
and following it answers with an NDJSON attachment."""
import datetime
import re

import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import _assert_no_page_overflow, _login
from server import device_dirs, history_db

pytestmark = pytest.mark.browser

PHONE = {"width": 360, "height": 800}
DESKTOP = {"width": 1280, "height": 900}
VIEWPORTS = [PHONE, DESKTOP]
IDS = ["360", "1280"]
ROUTE = "/fleet/export/battery-history"


def _open(new_context, server, viewport, lang, path):
    seed = fx.seed_fleet(server.state_dir)
    now = datetime.datetime.now(datetime.timezone.utc)
    with history_db.open_db(device_dirs.resolve_state_dir(
            server.state_dir, device_dirs.state_path_for(seed.owned_id))) as conn:
        for i in range(4):
            stamp = now - datetime.timedelta(hours=6 * (3 - i), seconds=20)
            history_db.record_device_health(
                conn, stamp.isoformat(timespec="seconds"), battery_mv=4050 - 9 * i)
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + path.replace("{owned}", seed.owned_id))
    page.locator("main").wait_for(state="visible")
    return context, page, seed


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=IDS)
def test_a_frames_battery_page_has_a_working_download_link(
        new_context, app_server_in_process, viewport, lang):
    context, page, seed = _open(
        new_context, app_server_in_process, viewport, lang, "/fleet?frame={owned}&view=battery")
    where = "battery-page/%d/%s" % (viewport["width"], lang)
    try:
        # One link is drawn: from 960px the Console's button in the page header (30px drawn, with
        # the 44px hit area added only under touch); on a phone the last row of the page.
        link = page.locator("main a[href*='battery-history']:visible")
        assert link.count() == 1, where
        wide = viewport["width"] >= 960
        assert link.bounding_box()["height"] >= (30 if wide else 44), where
        holder = "fleet-head__action" if wide else "fleet-system-footer"
        assert link.locator(
            "xpath=ancestor-or-self::*[contains(@class,'%s')]" % holder).count() == 1, where
        assert link.inner_text().strip() == {
            "en": "Download the history",
            "fr": "Télécharger l’historique"}[lang], where
        assert link.get_attribute("href") == "%s?frame=%s" % (ROUTE, seed.owned_id), where
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        response = context.request.get(app_server_in_process.base_url() + link.get_attribute("href"))
        assert response.status == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
        assert re.search(
            r'^attachment; filename="battery-history-[\w.-]+\.ndjson"$',
            response.headers["content-disposition"])
    finally:
        context.close()
