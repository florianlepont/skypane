# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console's Activity page after the owner's review: the search field
sits level with the filter tabs, its clear link never covers the magnifier, and the column titles
and the current day stay in view while the list scrolls. Measured from 960px in both themes."""
import time

import fleet_console_support as fx
import pytest

from companion.browser.test_browser_console_helpers import console_page, console_rig
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import fleet_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
THEMES = ("light", "dark")
AUDIT = "/audit"


def _events(state_dir):
    """Enough events to scroll the page, over two days."""
    conn = fleet_db.connect(state_dir)
    try:
        with fleet_db.transaction(conn):
            for index in range(80):
                fleet_db.audit_append(
                    conn, fx.ACTOR, "pairing.claim", "device", "d_00000001", "ok", None,
                    now=int(time.time()) - (index // 40) * 86400 - index)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=_events)


_TOOLBAR = """() => {
  const r = e => { const b = e.getBoundingClientRect(); return {left: b.left, top: b.top, right: b.right, bottom: b.bottom}; };
  const field = document.querySelector('.audit-search input');
  const clear = document.querySelector('.audit-search .filter-bar__clear');
  return {chips: r(document.querySelector('.audit-toolbar .filter-bar__chips')), field: r(field),
          icon: r(document.querySelector('.audit-search .filter-bar__search > .icon')),
          clear: clear && clear.getClientRects().length ? r(clear) : null};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_search_field_is_level_with_the_filter_tabs(new_context, rig, theme):
    with console_page(new_context, rig.server, AUDIT, WIDE, theme=theme) as page:
        found = page.evaluate(_TOOLBAR)
    assert abs(found["field"]["top"] - found["chips"]["top"]) <= 1, found
    assert abs(found["field"]["bottom"] - found["chips"]["bottom"]) <= 1, found


@pytest.mark.parametrize("theme", THEMES)
def test_the_clear_link_sits_at_the_right_edge_clear_of_the_magnifier(new_context, rig, theme):
    with console_page(new_context, rig.server, AUDIT + "?q=pairing", WIDE, theme=theme) as page:
        found = page.evaluate(_TOOLBAR)
    assert found["clear"] is not None, found
    assert found["clear"]["left"] >= found["icon"]["right"], found
    assert found["clear"]["right"] <= found["field"]["right"] + 0.5, found


_STICKY = """() => {
  const top = s => document.querySelector(s).getBoundingClientRect().top;
  const days = [...document.querySelectorAll('.audit-day')];
  const shown = days.filter(d => Math.abs(d.getBoundingClientRect().top - document.querySelector('.audit-head').getBoundingClientRect().height) < 1);
  return {head: top('.audit-head'), shown: shown.map(d => d.textContent.trim()), days: days.length,
          bg: getComputedStyle(document.querySelector('.audit-head')).backgroundColor, y: scrollY};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_column_titles_and_the_current_day_stay_in_view_while_scrolling(
        new_context, rig, theme):
    with console_page(new_context, rig.server, AUDIT, WIDE, theme=theme) as page:
        assert page.locator(".audit-day").count() >= 2
        page.evaluate("() => window.scrollTo(0, document.querySelector('.audit-cards').offsetTop + 700)")
        page.wait_for_function("() => scrollY > 300")
        found = page.evaluate(_STICKY)
    assert abs(found["head"]) <= 1 and found["y"] > 300, found
    assert len(found["shown"]) >= 1, found
    assert found["bg"] != "rgba(0, 0, 0, 0)", found
