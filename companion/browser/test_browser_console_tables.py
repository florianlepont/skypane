# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console's flat lists and tables from 960px: Users, the Airline
editor and Activity have no card, hairline rows of one row height (a table row height in a wide table) under a plain
header, compact filter chips, search fields, menus and pager buttons, and the Editor leads
every airline and type row with a 44 by 26px thumbnail or a dashed add slot (the dimmed inherited
picture stays in a type row without a picture of its own). Touch draws the same boxes and adds
only invisible 44px hit areas. The phone layout and the personal pages are measured as the
control."""
import time

import pytest

import fleet_console_support as fx
from companion.browser.test_browser_airline_helpers import seed_airline_editor, show_every_airline
from companion.browser.test_browser_console_helpers import (
    CAPTION_PX, CONTROL_PX, ROW_PX, TABLE_ROW_PX, assert_same_drawing, assert_touch_target,
    console_page, console_rig, drawn_rects, resolve_in_scope, set_console_sheets_enabled)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from companion_app_server import frame_path
from server import fleet_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
MID = {"width": 1000, "height": 800}
PHONE = {"width": 390, "height": 844}
THEMES = ("light", "dark")
EDITOR = "/airlines/manage"
GROUP = "#airline-transavia-france"
SUBROWS = GROUP + " .airlines-subrow"
THUMB = (44, 26)
# The seeded users plus the owner of the frame every test server starts with.
USER_ROWS = 5
# The Editor's type row of an aircraft with no picture of its own: its add trigger and the name
# the page already gave it.
ADD_SLOT = SUBROWS + " .airlines-act-gate .airlines-act"
ADD_NAME = "Add an illustration for Transavia France, Airbus A330"


def _seed(state_dir):
    """The Editor's airlines and pictures, and sixty Activity events (two pages)."""
    seed_airline_editor(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        with fleet_db.transaction(conn):
            for index in range(60):
                fleet_db.audit_append(
                    conn, fx.ACTOR, "pairing.claim", "device", "d_00000001", "ok", None,
                    now=int(time.time()) + 1000 + index)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=_seed)


def _tint(page):
    """The Console tint as the browser resolves it."""
    [found] = resolve_in_scope(
        page, [{"kind": "color", "token": "--console-tint", "expected": "red"}])
    return found["actual"]


def _open_group(page):
    show_every_airline(page)
    page.locator(GROUP + " .airlines-expand > summary").click()
    page.locator(SUBROWS).first.wait_for(state="visible")


# The leftmost drawn box of a row after its expand control: the first element, in this order, that
# is the row's lead picture, slot or own picture.
_LEAD_BOX = """row => {
  const pick = el => {
    if (!el || el.getClientRects().length === 0) { return null; }
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return {width: r.width, height: r.height, left: r.left, top: r.top, bg: s.backgroundColor,
            borderStyle: s.borderTopStyle, visible: s.visibility, opacity: parseFloat(s.opacity),
            glyph: !!el.querySelector('use[href="#icon-picture-add"]')};
  };
  const own = row.querySelector('.airlines-cell--art > a.airlines-thumb');
  const slot = row.querySelector('.airlines-act-gate .airlines-act');
  const lead = row.querySelector('.airlines-lead');
  const expand = row.querySelector('.airlines-expand');
  const er = expand ? expand.getBoundingClientRect() : null;
  return {lead: pick(own || (lead && lead.getClientRects().length ? lead : null) || slot),
          kind: own ? 'own' : (lead ? 'lead' : (slot ? 'slot' : 'none')),
          expandRight: er && er.width ? er.right : null, rowLeft: row.getBoundingClientRect().left};
}"""


def _lead(row):
    return row.evaluate(_LEAD_BOX)


def _assert_thumb_box(found, tint):
    box = found["lead"]
    assert box is not None, found
    assert abs(box["width"] - THUMB[0]) <= 1 and abs(box["height"] - THUMB[1]) <= 1, found
    return box


@pytest.mark.parametrize("theme", THEMES)
def test_every_editor_row_leads_with_a_44_by_26_thumbnail_or_a_dashed_slot(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        _open_group(page)
        tint = _tint(page)
        rows = page.locator(GROUP + " tr.airlines-row, " + SUBROWS)
        assert rows.count() == 4
        seen = []
        for index in range(rows.count()):
            found = _lead(rows.nth(index))
            box = _assert_thumb_box(found, tint)
            seen.append(found["kind"])
            if found["expandRight"] is not None:
                assert box["left"] >= found["expandRight"] - 1, found
            if found["kind"] in ("lead", "own"):
                assert box["bg"] == tint, found
            else:
                assert box["borderStyle"] == "dashed" and box["glyph"], found
        assert seen == ["lead", "own", "own", "slot"]


@pytest.mark.parametrize("theme", THEMES)
def test_the_dashed_slot_opens_the_add_illustration_dialog_and_keeps_its_name(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        _open_group(page)
        slot = page.locator(ADD_SLOT)
        assert slot.count() == 1
        assert slot.get_attribute("aria-label") == ADD_NAME
        slot.click()
        dialog = page.locator("#panel-lookup-dialog")
        dialog.wait_for(state="visible")
        assert "Transavia France" in dialog.locator(".lightbox__caption").inner_text()


@pytest.mark.parametrize("theme", THEMES)
def test_a_type_row_without_a_picture_still_shows_the_dimmed_inherited_one(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        _open_group(page)
        row = page.locator(SUBROWS).nth(2)
        inherited = row.locator(".airlines-thumb--inherited")
        assert inherited.count() == 1
        state = inherited.evaluate(
            """el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
              return {w: r.width, h: r.height, vis: s.visibility, opacity: parseFloat(s.opacity),
                      image: el.querySelector('img') ? el.querySelector('img').getBoundingClientRect().width : 0}; }""")
        assert state["w"] > 0 and state["h"] > 0 and state["image"] > 0, state
        assert state["vis"] == "visible" and 0 < state["opacity"] < 1, state


def _roles(page):
    return page.evaluate("""() => {
      const table = [...document.querySelectorAll('table.airlines-table')].pop();
      return {tables: document.querySelectorAll('table.airlines-table').length,
              rows: table.querySelectorAll('tr').length,
              headers: table.querySelectorAll('th').length,
              cells: table.querySelectorAll('td').length};
    }""")


def test_the_editor_table_keeps_its_table_row_header_and_cell_roles(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme="light") as page:
        _open_group(page)
        table = page.locator("table.airlines-table").last
        before_counts = {role: table.get_by_role(role).count()
                         for role in ("row", "rowheader", "columnheader", "cell")}
        assert page.get_by_role("table").count() >= 1
        assert before_counts["row"] > 30 and before_counts["rowheader"] > 30
        assert before_counts["columnheader"] >= 5 and before_counts["cell"] > 30
        snapshot = table.aria_snapshot()
        assert set_console_sheets_enabled(page, False) >= 1
        page.wait_for_timeout(100)
        assert {role: table.get_by_role(role).count()
                for role in ("row", "rowheader", "columnheader", "cell")} == before_counts
        assert table.aria_snapshot() == snapshot
        set_console_sheets_enabled(page, True)


def test_the_thumbnail_slot_is_absent_on_a_phone(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, PHONE, theme="light") as page:
        leads = page.locator(".airlines-lead")
        assert leads.count() > 0
        assert page.evaluate(
            "() => [...document.querySelectorAll('.airlines-lead')]"
            ".every(e => e.getClientRects().length === 0)")


# --- measuring helpers for the flat lists and tables --------------------------------------

_STYLES = """selector => [...document.querySelectorAll(selector)]
  .filter(e => e.getClientRects().length > 0)
  .map(e => {
    const s = getComputedStyle(e);
    const r = e.getBoundingClientRect();
    return {height: r.height, width: r.width, bg: s.backgroundColor, shadow: s.boxShadow,
            radius: parseFloat(s.borderTopLeftRadius), fontSize: parseFloat(s.fontSize),
            weight: parseInt(s.fontWeight, 10), color: s.color, borderBottom: s.borderBottomWidth,
            borderBottomColor: s.borderBottomColor, borderTop: s.borderTopWidth,
            borderColor: s.borderTopColor, display: s.display, text: (e.textContent || '').trim()};
  })"""
TRANSPARENT = "rgba(0, 0, 0, 0)"


def _styles(page, selector):
    return page.evaluate(_STYLES, selector)


def _colour(page, token):
    [found] = resolve_in_scope(page, [{"kind": "color", "token": token, "expected": "red"}])
    return found["actual"]


def _assert_flat(page, selector):
    """No fill other than the page colour or the zebra tint, no shadow, a radius of at most 6px."""
    page_colour = _colour(page, "--console-page")
    zebra = _colour(page, "--console-zebra")
    found = _styles(page, selector)
    assert found, selector
    for item in found:
        assert item["bg"] in (TRANSPARENT, page_colour, zebra), (selector, item)
        assert item["shadow"] == "none", (selector, item)
        assert item["radius"] <= 6, (selector, item)


def _assert_plain_header(page, selector, edge_selector=None):
    """Transparent, caption size semi-bold, a 1px bottom hairline in the Console line colour (on
    `edge_selector` when the table draws it on the header row)."""
    line = _colour(page, "--console-line")
    found = _styles(page, selector)
    assert found, selector
    for item in found:
        assert item["bg"] == TRANSPARENT, (selector, item)
        assert item["fontSize"] == CAPTION_PX and item["weight"] >= 600, (selector, item)
    for item in _styles(page, edge_selector or selector):
        assert item["borderBottom"] == "1px" and item["borderBottomColor"] == line, (selector, item)


def _heights(page, selector):
    return [item["height"] for item in _styles(page, selector)]


# --- Users ----------------------------------------------------------------------------------

@pytest.mark.parametrize("theme", THEMES)
def test_users_list_form_is_flat_rows_of_at_least_row_height(new_context, rig, theme):
    # A row carries no rule of its own (checked on every swept page by the feedback tests).
    with console_page(new_context, rig.server, "/users", MID, theme=theme) as page:
        assert page.locator("thead").is_hidden()
        for selector in (".users-table", ".users-table tbody", ".users-row", ".users-section"):
            _assert_flat(page, selector)
        heights = _heights(page, ".users-row")
        assert len(heights) == USER_ROWS
        assert all(ROW_PX <= h < 54 for h in heights), heights


@pytest.mark.parametrize("theme", THEMES)
def test_users_table_form_has_table_rows_under_a_plain_header(new_context, rig, theme):
    with console_page(new_context, rig.server, "/users", WIDE, theme=theme) as page:
        assert page.locator("thead").is_visible()
        for selector in (".users-table", ".users-row"):
            _assert_flat(page, selector)
        heights = _heights(page, ".users-table tbody .users-row")
        assert len(heights) == USER_ROWS and all(abs(h - TABLE_ROW_PX) <= 1 for h in heights), heights
        _assert_plain_header(page, ".users-col")
        assert abs(_heights(page, "thead tr")[0] - TABLE_ROW_PX) <= 1


@pytest.mark.parametrize("theme", THEMES)
def test_role_chips_are_flat_and_keep_their_words(new_context, rig, theme):
    with console_page(new_context, rig.server, "/users", WIDE, theme=theme) as page:
        chips = _styles(page, ".users-pill")
        assert chips
        assert all(chip["radius"] == 4 for chip in chips), chips
        words = [chip["text"] for chip in chips]
        # The Active word is the switch's job in the Console, and Invited is its short word.
        assert "You" in words and "Active" not in words
        assert any("Invited" in word for word in words), words


def test_the_users_table_keeps_its_table_roles(new_context, rig):
    with console_page(new_context, rig.server, "/users", WIDE, theme="light") as page:
        table = page.locator("table.users-table")
        counts = {role: table.get_by_role(role).count()
                  for role in ("row", "rowheader", "columnheader", "cell")}
        assert counts["row"] == USER_ROWS + 1 and counts["rowheader"] == USER_ROWS and counts["columnheader"] == 5
        assert set_console_sheets_enabled(page, False) >= 1
        page.wait_for_timeout(100)
        # The Console hides one status word and shows another, so the text differs; the roles do not.
        assert counts == {role: table.get_by_role(role).count()
                          for role in ("row", "rowheader", "columnheader", "cell")}
        set_console_sheets_enabled(page, True)


# --- the Editor -----------------------------------------------------------------------------

@pytest.mark.parametrize("theme", THEMES)
def test_the_editor_table_has_table_rows_under_a_plain_header(new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        _open_group(page)
        table = "table.airlines-table:not(.airlines-table--gaps)"
        assert page.locator(table).count() == 1
        for selector in (table, table + " tbody", table + " tr.airlines-row"):
            _assert_flat(page, selector)
        rows = _heights(page, table + " tr.airlines-row")
        assert len(rows) > 30 and all(TABLE_ROW_PX - 1 <= h <= TABLE_ROW_PX + 2 for h in rows), rows
        sub = _heights(page, table + " tr.airlines-subrow")
        assert len(sub) == 3 and all(TABLE_ROW_PX - 1 <= h <= TABLE_ROW_PX + 2 for h in sub), sub
        _assert_plain_header(page, table + " thead th", table + " thead tr")
        assert abs(_heights(page, table + " thead tr")[0] - TABLE_ROW_PX) <= 1


@pytest.mark.parametrize("theme", THEMES)
def test_the_editor_cards_lead_with_a_picture_and_keep_the_inherited_one(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, MID, theme=theme) as page:
        assert page.locator("thead").is_hidden()
        _open_group(page)
        lead = page.locator(GROUP + " .airlines-lead")
        box = lead.bounding_box()
        assert abs(box["width"] - 44) <= 1 and abs(box["height"] - 26) <= 1, box
        for index, kind in ((0, "own"), (1, "own")):
            thumb = page.locator(SUBROWS).nth(index).locator("a.airlines-thumb").bounding_box()
            assert abs(thumb["width"] - 44) <= 1 and abs(thumb["height"] - 26) <= 1, (kind, thumb)
        inherited = page.locator(SUBROWS).nth(2).locator(".airlines-thumb--inherited")
        box = inherited.bounding_box()
        assert abs(box["width"] - 44) <= 1 and abs(box["height"] - 26) <= 1, box
        assert float(inherited.evaluate("e => getComputedStyle(e).opacity")) < 1


def test_a_closed_group_hides_its_type_rows_and_a_filtered_group_is_hidden(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme="light") as page:
        _open_group(page)
        page.locator(GROUP + " .airlines-expand > summary").click()
        page.locator(SUBROWS).first.wait_for(state="hidden")
        assert page.locator(GROUP + " .airlines-subhead").is_hidden()
        assert page.locator(GROUP).is_visible()
        page.locator("label.filter-chip", has_text="Unidentified").first.click()
        page.locator(GROUP).wait_for(state="hidden")


# --- Activity -------------------------------------------------------------------------------

@pytest.mark.parametrize("viewport", (WIDE, MID), ids=("1280", "1000"))
@pytest.mark.parametrize("theme", THEMES)
def test_activity_is_flat_rows_without_rules_with_a_caption_size_secondary_line(
        new_context, rig, theme, viewport):
    with console_page(new_context, rig.server, "/audit", viewport, theme=theme) as page:
        _assert_flat(page, ".audit-cards")
        # A row is told apart by a hairline under it and a tint under the pointer: no zebra.
        rules = page.evaluate(
            "() => [...document.querySelectorAll('.audit-event')].map("
            "e => [getComputedStyle(e.firstElementChild).borderBottomWidth,"
            " getComputedStyle(e).backgroundColor])")
        assert rules and all(w == "1px" and bg == "rgba(0, 0, 0, 0)" for w, bg in rules), rules[:2]
        heights = _heights(page, ".audit-event__row")
        assert len(heights) == 50 and all(ROW_PX <= h <= ROW_PX + 6 for h in heights), heights[:3]
        ages = _styles(page, ".audit-event__when .time-value__age")
        assert ages and all(item["fontSize"] == CAPTION_PX for item in ages)
        rows = page.evaluate(
            "() => [...document.querySelectorAll('.audit-event + .audit-event')].map("
            "e => getComputedStyle(e).borderTopWidth)")
        assert rows and set(rows) == {"0px"}, rows[:2]


@pytest.mark.parametrize("theme", THEMES)
def test_the_activity_pager_buttons_are_control_height(new_context, rig, theme):
    with console_page(new_context, rig.server, "/audit", WIDE, theme=theme) as page:
        pager = _styles(page, ".audit-pager .text-link")
        assert len(pager) == 1 and abs(pager[0]["height"] - CONTROL_PX) <= 0.5, pager
        edge = _colour(page, "--console-line-strong")
        assert pager[0]["borderColor"] == edge, pager


# --- filter bars, chips, search fields, row menus -------------------------------------------

@pytest.mark.parametrize("theme", THEMES)
def test_filter_chips_and_the_search_field_are_control_height_with_the_strong_edge(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        edge = _colour(page, "--console-line-strong")
        search = _styles(page, ".filter-bar__search input")
        assert len(search) == 1 and search[0]["height"] == CONTROL_PX, search
        assert search[0]["borderColor"] == edge, search
        # Three tabs and the "More filters" toggle (the other two chips live in its menu).
        chips = _styles(page, ".filter-bar--scroll-chips .filter-chip__box, .filter-more__toggle")
        assert len(chips) == 4 and all(abs(c["height"] - CONTROL_PX) <= 0.5 for c in chips), chips
    with console_page(new_context, rig.server, "/audit", WIDE, theme=theme) as page:
        track = _styles(page, ".filter-bar__chips")
        assert len(track) == 1 and abs(track[0]["height"] - CONTROL_PX) <= 0.5, track
        chips = _styles(page, ".filter-bar__chips .filter-chip")
        # A chip fills the track inside its 3px padding, so the selected one is centred.
        assert len(chips) == 7 and all(
            abs(c["height"] - (CONTROL_PX - 6)) <= 0.5 for c in chips), chips
        # The current chip keeps a non-colour cue besides its fill.
        current = page.locator(".filter-bar__chips .filter-chip--current")
        assert current.count() == 1 and current.get_attribute("aria-current") is not None


_MENU_ITEMS = """() => [...document.querySelectorAll('.users-row .row-menu[open] .row-menu__item--destructive')]
  .filter(e => e.getClientRects().length > 0)
  .map(e => ({color: getComputedStyle(e).color, text: e.textContent.trim()}))"""


@pytest.mark.parametrize("theme", THEMES)
def test_a_row_menu_is_a_compact_trigger_and_a_flat_panel_with_a_kept_danger_item(
        new_context, rig, theme):
    with console_page(new_context, rig.server, "/users", WIDE, theme=theme) as page:
        triggers = page.locator(".users-row .row-menu__toggle")
        assert triggers.count() == USER_ROWS - 1
        for index in range(triggers.count()):
            box = triggers.nth(index).bounding_box()
            assert box["width"] == CONTROL_PX and box["height"] == CONTROL_PX, box
            assert triggers.nth(index).get_attribute("aria-label")
        triggers.nth(0).click()
        panel = page.locator(".users-row .row-menu[open] .row-menu__panel")
        panel.wait_for(state="visible")
        [shape] = _styles(page, ".users-row .row-menu[open] .row-menu__panel")
        assert shape["shadow"] == "none" and shape["radius"] <= 6, shape
        assert shape["borderTop"] == "1px" and shape["borderColor"] == _colour(
            page, "--console-line"), shape
        items = page.evaluate(_MENU_ITEMS)
        [danger] = [item for item in items if item["text"] == "Delete user"]
        plain = page.locator(".users-row .row-menu[open] .row-menu__item:not(.row-menu__item--destructive)")
        plain_colour = plain.first.evaluate("e => getComputedStyle(e).color")
        assert danger["color"] != plain_colour, danger
        # The danger colour is the one the item has without the Console sheets.
        assert set_console_sheets_enabled(page, False) >= 1
        page.wait_for_timeout(100)
        assert [item["color"] for item in page.evaluate(_MENU_ITEMS)
                if item["text"] == "Delete user"] == [danger["color"]]
        set_console_sheets_enabled(page, True)


def test_the_editor_buttons_and_menus_are_control_size(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme="light") as page:
        _open_group(page)
        for selector in (GROUP + " .row-menu__toggle", SUBROWS + " .airlines-act--icon",
                         ADD_SLOT):
            found = _styles(page, selector)
            assert found, selector
        menus = _styles(page, GROUP + " .row-menu__toggle")
        assert all(item["width"] == CONTROL_PX and item["height"] == CONTROL_PX for item in menus), menus
        # The change control is a text link: control height, as wide as its words.
        changes = _styles(page, SUBROWS + " label.airlines-act--icon")
        assert changes and all(
            item["height"] == CONTROL_PX and item["width"] > CONTROL_PX for item in changes), changes


@pytest.mark.parametrize("path", ("/airlines", "/flights"))
def test_personal_pages_that_share_the_sheets_keep_their_sizes(new_context, rig, path):
    url_path = frame_path(rig.server.frame_id, path)
    with console_page(new_context, rig.server, url_path, WIDE, theme="light") as page:
        assert page.locator(".dashboard-shell--console").count() == 0
        search = _styles(page, ".filter-bar__search input")
        assert search and all(item["height"] == 44 for item in search), search
        chips = _styles(page, ".filter-chip__box")
        assert chips and all(item["height"] >= 38 for item in chips), chips
        for toggle in _styles(page, ".row-menu__toggle"):
            assert toggle["width"] == 44 and toggle["height"] == 44, toggle


# --- touch: the same drawing and invisible 44px hit areas -----------------------------------

DRAWN = {
    "/users": (".users-row", ".users-row .row-menu__toggle"),
    "/audit": (".audit-event__action", ".filter-bar__chips .filter-chip", ".audit-pager .text-link"),
    EDITOR: ("tr.airlines-row", ".filter-bar__search", ".row-menu__toggle",
             ".filter-bar--scroll-chips .filter-chip__box"),
}


@pytest.mark.parametrize("path", sorted(DRAWN))
def test_touch_draws_the_same_boxes_as_a_mouse(new_context, rig, path):
    with console_page(new_context, rig.server, path, WIDE, theme="light") as fine_page:
        if path == EDITOR:
            _open_group(fine_page)
        fine = {sel: drawn_rects(fine_page, sel) for sel in DRAWN[path]}
        if path == EDITOR:
            fine["sub"] = drawn_rects(fine_page, "tr.airlines-subrow")
    with console_page(new_context, rig.server, path, WIDE, theme="light", coarse=True) as page:
        if path == EDITOR:
            _open_group(page)
        for sel in DRAWN[path]:
            assert_same_drawing(fine[sel], drawn_rects(page, sel))
        if path == EDITOR:
            assert_same_drawing(fine["sub"], drawn_rects(page, "tr.airlines-subrow"))


def test_touch_keeps_a_44px_hit_area_on_every_row_control(new_context, rig):
    with console_page(new_context, rig.server, "/users", WIDE, theme="light", coarse=True) as page:
        triggers = page.locator(".users-row .row-menu__toggle")
        for index in range(triggers.count()):
            assert_touch_target(page, triggers.nth(index), stacked=True)
    with console_page(new_context, rig.server, "/audit", WIDE, theme="light", coarse=True) as page:
        assert_touch_target(page, page.locator(".audit-pager .text-link").first)
        assert_touch_target(page, page.locator(".filter-bar__chips .filter-chip").nth(2), stacked=True)
    with console_page(new_context, rig.server, EDITOR, WIDE, theme="light", coarse=True) as page:
        _open_group(page)
        assert_touch_target(page, page.locator(ADD_SLOT))
        assert_touch_target(page, page.locator(GROUP + " .row-menu__toggle").first, stacked=True)
        assert_touch_target(page, page.locator(".filter-bar--scroll-chips .filter-chip").nth(1),
                            stacked=True)
