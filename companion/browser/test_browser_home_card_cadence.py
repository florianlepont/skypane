# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of Home's next-picture lines: while the frame is on time, the flight card
says when the next picture comes ("Next picture in 4m", a live countdown) and, small under it,
how often the frame changes picture; the title block no longer repeats the
next-update line. A frame that lost contact keeps its line under the title and the card carries
none and keeps the detection time; an on-time card leaves the detection time out, and on a
phone its lines are smaller and the rule reads "Every 5 min"."""
import datetime
import os
import re

import pytest
from skypane_default_frame import frame_dir

import companion.test_view_pages_helpers as vp
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, VIEWPORT_PHONE, _login
from companion import auth
from server import history_db

pytestmark = pytest.mark.browser

def _seed(minutes_ago):
    def seed(state_dir):
        directory = frame_dir(state_dir)
        vp.seed_home_tile_variety(directory)
        when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
            minutes=minutes_ago)
        with history_db.open_db(directory) as conn:
            history_db.record_device_health(
                conn, when.isoformat(timespec="seconds"), battery_mv=3900)
    return seed


def _open(new_context, server, viewport, lang="en"):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/"))
    page.wait_for_load_state("networkidle")
    return context, page


@pytest.mark.parametrize("viewport", [VIEWPORT_DESKTOP, VIEWPORT_PHONE], ids=["desktop", "phone"])
def test_on_time_frame_shows_the_next_picture_in_the_flight_card(
        new_context, make_app_server, viewport):
    server = make_app_server(seed=_seed(1), fake_providers=True)
    context, page = _open(new_context, server, viewport)
    try:
        cadence = page.locator(".home-flight .home-flight__cadence")
        assert cadence.is_visible()
        next_line = cadence.locator(".home-flight__next").inner_text()
        assert re.fullmatch(r"Next picture in \d+ ?m(in)?", next_line), next_line
        rule = cadence.locator(".home-flight__rule").inner_text()
        if viewport is VIEWPORT_PHONE:
            # A phone's narrow column: the short rule and smaller lines.
            assert re.fullmatch(r"Every \d+ min", rule), rule
            size = page.locator(".home-flight__next").evaluate(
                "el => parseFloat(getComputedStyle(el).fontSize)")
            assert size <= 13, size
        else:
            assert rule.startswith("The frame changes picture every "), rule
        assert page.locator(".home-flight__detected").count() == 0, (
            "beside the next picture, the detection time is left out")
        assert page.locator(".home-state__next").count() == 0, (
            "the title block does not repeat the next-update line")
        shot = os.environ.get("SKYPANE_CADENCE_SHOT")
        if shot:
            page.screenshot(path="%s-%d.png" % (shot, viewport["width"]), full_page=True)
    finally:
        context.close()


def test_french_wording(new_context, make_app_server):
    server = make_app_server(seed=_seed(1), fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, lang="fr")
    try:
        cadence = page.locator(".home-flight__cadence")
        assert cadence.locator(".home-flight__next").inner_text().startswith("Image suivante dans ")
        assert cadence.locator(".home-flight__rule").inner_text().startswith(
            "Le cadre change d’image toutes les ")
    finally:
        context.close()


def test_silent_frame_keeps_its_line_under_the_title(new_context, make_app_server):
    server = make_app_server(seed=_seed(24 * 60), fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        assert page.locator(".home-flight__cadence").count() == 0
        assert page.locator(".home-state__next").count() == 1
        assert page.locator(".home-flight__detected").count() == 1, (
            "with no next-picture lines, the detection time tells the picture's age")
    finally:
        context.close()
