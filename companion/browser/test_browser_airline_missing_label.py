# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the labels of the Editor's two tables: the unidentified table's caption and
the airlines table's caption share the same size, weight and colour at 390 and 1280 px in light and
dark, with the unidentified table above the airlines one, and no separate "Missing illustrations"
section exists between them."""
from datetime import datetime, timedelta, timezone

import animation_settle
import pytest

from companion import auth
from companion.browser.test_browser_airline_helpers import seed_airline_editor
from companion.browser.test_browser_ux_helpers import _login
from companion.browser.test_browser_console_helpers import SUBHEADING_PX, on_console_desktop, px
from server import history_db

pytestmark = pytest.mark.browser

SIGHTINGS = (("Emirates", "A388", 4), ("Emirates", "B77W", 2), ("Korean Air", "AN24", 1))


def _seed(state_dir):
    seed_airline_editor(state_dir)
    now = datetime.now(timezone.utc)
    number = 0
    with history_db.open_db(state_dir) as conn:
        for airline, code, count in SIGHTINGS:
            for _ in range(count):
                number += 1
                history_db.record_runway_event(
                    conn, ts=(now - timedelta(hours=number)).isoformat(), hex="ml%04d" % number,
                    callsign="XXX%03d" % number, aircraft_type=code,
                    confirmed_state="departing", airline=airline)


def _open(new_context, server, size, lang, theme):
    context = new_context(viewport={"width": size[0], "height": size[1]}, color_scheme=theme)
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/airlines/manage")
    page.wait_for_function(animation_settle.SETTLED, timeout=15000)
    return context, page

STYLE = """el => { const s = getComputedStyle(el);
  return [s.fontSize, s.fontWeight, s.color, s.textAlign]; }"""
TABLES = "table.airlines-table"
LABEL = "caption.airlines-label"


@pytest.mark.parametrize("theme", ("light", "dark"))
@pytest.mark.parametrize("size", ((390, 844), (1280, 900)))
def test_the_table_labels_match_and_no_section_sits_between_the_tables(
        new_context, make_app_server, size, theme):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, size, "fr", theme)
    try:
        assert page.locator("#airlines-missing, #airlines-missing-title").count() == 0
        gaps = page.locator("table.airlines-table--gaps " + LABEL)
        airlines = page.locator(TABLES + ":not(.airlines-table--gaps) " + LABEL)
        assert airlines.inner_text().lower().startswith("airlines · ")
        assert gaps.evaluate(STYLE) == airlines.evaluate(STYLE)
        # From 960px the Console draws these labels in its sub-heading voice (sub-heading size, bold).
        size_px, weight = (px(SUBHEADING_PX), "700") if on_console_desktop(page) else ("13px", "600")
        assert airlines.evaluate(STYLE)[:2] == [size_px, weight]
        order = page.evaluate(
            """() => [...document.querySelectorAll('table.airlines-table--gaps, '
              + 'table.airlines-table:not(.airlines-table--gaps)')].map(e => e.className)""")
        assert order[0].endswith("airlines-table--gaps") and len(order) == 2, order
        tops = page.evaluate(
            """() => ['table.airlines-table--gaps',
              'table.airlines-table:not(.airlines-table--gaps)'].map(
                s => document.querySelector(s).getBoundingClientRect().top)""")
        assert tops[0] < tops[1], tops
    finally:
        context.close()
