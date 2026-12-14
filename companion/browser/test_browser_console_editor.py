# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console's Airline editor after the owner's review: the filters are
one line of text tabs with the search at its right, and the unidentified prefixes are plain
rows with a text action instead of a boxed list. Measured from 960px in both themes."""
import pytest

from companion.browser.test_browser_airline_helpers import seed_airline_editor
from companion.browser.test_browser_console_helpers import console_page, console_rig
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
THEMES = ("light", "dark")
EDITOR = "/airlines/manage"


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=seed_airline_editor)


_FILTERS = """() => {
  const r = e => e.getBoundingClientRect();
  const chips = document.querySelector('.filter-bar__chips');
  const search = document.querySelector('.filter-bar__search');
  const boxes = [...document.querySelectorAll('.filter-bar__chips .filter-chip__box')];
  const off = boxes.find(b => !b.previousElementSibling.checked);
  const on = boxes.find(b => b.previousElementSibling.checked);
  const edge = (e, side) => [getComputedStyle(e)['border' + side + 'Width'], getComputedStyle(e)['border' + side + 'Color']];
  const word = document.querySelector('.filter-bar__chips input:checked + .filter-chip__box .filter-chip__text');
  return {chips: r(chips), search: r(search), ink: [getComputedStyle(word).color, getComputedStyle(document.body).color],
          off: {top: edge(off, 'Top'), bottom: edge(off, 'Bottom'), bg: getComputedStyle(off).backgroundColor},
          on: {top: edge(on, 'Top'), bottom: edge(on, 'Bottom')}};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_filters_are_text_tabs_on_one_line_with_the_search_at_the_right(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        found = page.evaluate(_FILTERS)
    chips, search = found["chips"], found["search"]
    assert abs(chips["top"] - search["top"]) <= 12, found
    assert search["left"] >= chips["right"] - 0.5, found
    # The unselected tabs keep the underline's room, transparent, so selecting one moves nothing.
    assert found["off"]["top"][0] == "0px", found
    assert found["off"]["bottom"] == ["2px", "rgba(0, 0, 0, 0)"], found
    assert found["off"]["bg"] == "rgba(0, 0, 0, 0)", found
    assert found["on"]["top"][0] == "0px" and found["on"]["bottom"][0] == "2px", found


@pytest.mark.parametrize("theme", THEMES)
def test_the_selected_tab_is_readable_and_sits_on_the_search_baseline(new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        found = page.evaluate(_FILTERS)
    # Dark text on the light page and light on the dark one: the tab's word is never the white of
    # the old filled chip drawn on a transparent box.
    assert found["ink"][0] == found["ink"][1], found
    assert abs(found["chips"]["bottom"] - found["search"]["bottom"]) <= 2, found


_ROWS = """() => [...document.querySelectorAll('.airlines-table:not(.airlines-table--gaps) > tbody.airline-group')]
  .filter(g => g.getClientRects().length > 0).map(g => {
    const last = g.lastElementChild, row = g.querySelector('.airlines-row');
    return {bg: getComputedStyle(row).backgroundColor, rule: getComputedStyle(last).borderBottomWidth};
  })"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_airline_rows_are_told_apart_by_a_hairline_and_not_by_a_tint(new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        rows = page.evaluate(_ROWS)
    assert len(rows) >= 4, rows
    assert {row["bg"] for row in rows} == {"rgba(0, 0, 0, 0)"}, rows
    assert {row["rule"] for row in rows} == {"1px"}, rows


_TODO = """() => ({
  groups: [...document.querySelectorAll('.airlines-table:not(.airlines-table--gaps) > tbody.airline-group')]
    .filter(g => g.getClientRects().length > 0).map(g => ({
      name: g.querySelector('.airlines-name').textContent.trim(),
      badge: (g.querySelector('.airlines-todo') || {textContent: ''}).textContent.trim(),
      ask: !!g.querySelector('.airlines-ask .airlines-act-gate')}))
})"""


def test_the_console_lists_every_airline_to_illustrate_in_one_list(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        found = page.evaluate(_TODO)
        assert page.locator("#airlines-missing").count() == 0
    by_name = {group["name"]: group for group in found["groups"]}
    # An airline with no picture and no sighting is a row of the list with its one action.
    assert by_name["Lufthansa"]["badge"] == "1 to illustrate" and by_name["Lufthansa"]["ask"], by_name
    # An airline with pictures keeps its row and says how many types still need one.
    assert by_name["Transavia France"]["badge"] == "1 to illustrate", by_name
    assert not by_name["Transavia France"]["ask"], by_name
    # An airline with all its pictures has no badge.
    assert not by_name["Air France"]["badge"], by_name


def test_the_to_illustrate_filter_keeps_only_those_rows(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        page.locator(".filter-chip", has_text="To illustrate").click()
        page.wait_for_function(
            "() => ![...document.querySelectorAll('tbody.airline-group')].some("
            "g => !g.hidden && !g.querySelector('.airlines-todo'))", timeout=10000)
        shown = page.evaluate(_TODO)["groups"]
    assert shown and all(group["badge"] for group in shown), shown


def test_the_phone_lists_the_same_rows_without_a_separate_section(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, {"width": 390, "height": 844}, lang="en") as page:
        found = page.evaluate(_TODO)
        assert page.locator("#airlines-missing").count() == 0
    asking = [group for group in found["groups"] if group["ask"]]
    assert asking and all(group["badge"] for group in asking), found


_EXPAND = """() => {
  const groups = [...document.querySelectorAll('tbody.airline-group:not([hidden])')];
  const withTypes = groups.map(g => g.querySelector('details.airlines-expand')).filter(Boolean);
  const button = document.querySelector('[data-expand-all]');
  return {open: withTypes.filter(d => d.open).length, total: withTypes.length,
          label: button.textContent.trim(), shown: button.getClientRects().length > 0};
}"""


def test_expand_all_opens_every_airline_in_view_and_then_folds_them_back(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        start = page.evaluate(_EXPAND)
        assert start["shown"] and start["label"] == "Expand all" and start["open"] == 0, start
        page.locator("[data-expand-all]").click()
        page.wait_for_function(
            "() => document.querySelector('[data-expand-all]').textContent.trim() === 'Collapse all'")
        opened = page.evaluate(_EXPAND)
        assert opened["open"] == opened["total"] > 1, opened
        page.locator("[data-expand-all]").click()
        page.wait_for_function(
            "() => document.querySelector('[data-expand-all]').textContent.trim() === 'Expand all'")
        assert page.evaluate(_EXPAND)["open"] == 0


def test_expand_all_leaves_out_the_airlines_a_filter_hides(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        page.locator(".filter-chip", has_text="To illustrate").click()
        page.wait_for_function(
            "() => ![...document.querySelectorAll('tbody.airline-group')].some("
            "g => !g.hidden && !g.querySelector('.airlines-todo'))", timeout=10000)
        page.locator("[data-expand-all]").click()
        page.wait_for_function(
            "() => document.querySelector('[data-expand-all]').textContent.trim() === 'Collapse all'")
        hidden_open = page.evaluate(
            "() => [...document.querySelectorAll('tbody.airline-group[hidden] details.airlines-expand[open]')].length")
    assert hidden_open == 0


def test_the_phone_has_the_expand_all_link(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, {"width": 390, "height": 844}, lang="en") as page:
        assert page.evaluate(
            "() => [...document.querySelectorAll('[data-expand-all]')].some(b => b.getClientRects().length > 0)")


_TABS = """() => {
  const shown = e => e.getClientRects().length > 0;
  const chips = [...document.querySelectorAll('.filter-bar__chips > .filter-chip')];
  const toggle = document.querySelector('.filter-more__toggle');
  return {tabs: chips.filter(shown).map(c => c.querySelector('.filter-chip__text').textContent.trim()),
          menu: !!toggle && shown(toggle), toggle: toggle && toggle.textContent.trim(),
          chosen: !!document.querySelector('.filter-more__menu.is-chosen'),
          items: [...document.querySelectorAll('[data-chip-pick]')].map(b => b.getAttribute('data-chip-pick')),
          visibleGroups: [...document.querySelectorAll('tbody.airline-group')].filter(g => !g.hidden).length};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_filters_keep_three_tabs_and_a_more_filters_menu_for_the_rest(
        new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en", theme=theme) as page:
        found = page.evaluate(_TABS)
    assert found["tabs"] == ["All", "Unidentified", "To illustrate"], found
    assert found["menu"] and found["toggle"] == "More filters", found
    assert found["items"] == ["seen", "unseen"], found


def test_a_filter_chosen_from_the_menu_filters_the_list_and_names_the_toggle(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        before = page.evaluate(_TABS)["visibleGroups"]
        page.locator(".filter-more__toggle").click()
        page.locator("[data-chip-pick='unseen']").click()
        page.wait_for_function(
            "() => document.querySelector('.filter-more__toggle').textContent.trim() === 'Not seen yet'",
            timeout=10000)
        chosen = page.evaluate(_TABS)
        # The folded airlines show with the chip: the list is no longer the short folded one.
        assert chosen["chosen"] and chosen["visibleGroups"] != before, (before, chosen)
        assert page.locator(".filter-more__menu[open]").count() == 0
        page.locator(".filter-chip", has_text="All").first.click()
        page.wait_for_function(
            "() => document.querySelector('.filter-more__toggle').textContent.trim() === 'More filters'",
            timeout=10000)
        after = page.evaluate(_TABS)
    assert not after["chosen"] and after["visibleGroups"] == before, (before, after)


_PICK = """() => {
  const pick = document.querySelector('[data-filter-pick]');
  const row = document.querySelector('.filter-pick').getBoundingClientRect();
  const r = pick.getBoundingClientRect();
  const empty = document.querySelector('.airlines-expand-all');
  return {options: [...pick.options].map(o => o.value), value: pick.value,
          shown: document.querySelector('[data-filter-pick-value]').textContent,
          covers: Math.abs(r.left - row.left) < 1 && Math.abs(r.right - row.right) < 1
            && Math.abs(r.top - row.top) < 1 && Math.abs(r.bottom - row.bottom) < 1,
          checked: document.querySelector('.filter-bar__chips input:checked').value,
          expandShown: !!empty && empty.getClientRects().length > 0,
          visibleGroups: [...document.querySelectorAll('tbody.airline-group:not(.airline-group--gap)')]
            .filter(g => !g.hidden).length};
}"""


def test_the_phone_chooses_the_filter_from_one_native_show_row(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, {"width": 390, "height": 844}, lang="en") as page:
        start = page.evaluate(_PICK)
        assert start["covers"] and start["value"] == "" and start["shown"].startswith("All"), start
        assert page.evaluate(_TABS)["tabs"] == [], start
        assert "unidentified" in start["options"], start
        page.locator("[data-filter-pick]").select_option("unidentified")
        page.wait_for_function(
            "() => document.querySelector('.filter-bar__chips input:checked').value === 'unidentified'")
        chosen = page.evaluate(_PICK)
    assert chosen["checked"] == "unidentified" and chosen["shown"].startswith("Unidentified"), chosen
    # The airline table is empty under this filter, and its Expand all goes with it.
    assert chosen["visibleGroups"] == 0 and not chosen["expandShown"], chosen


def test_expand_all_goes_with_its_table_on_the_desktop_too(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        assert page.evaluate(_PICK)["expandShown"]
        page.locator(".filter-bar__chips label.filter-chip", has_text="Unidentified").click()
        page.wait_for_function(
            "() => document.querySelector('.filter-bar__chips input:checked').value === 'unidentified'")
        assert not page.evaluate(_PICK)["expandShown"]


def test_expand_all_shows_only_while_an_airline_in_view_can_open(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        page.locator(".filter-bar__chips label.filter-chip", has_text="To illustrate").click()
        page.wait_for_function(
            "() => document.querySelector('.filter-bar__chips input:checked').value !== ''")
        state = page.evaluate("""() => ({
          openable: document.querySelectorAll(
            'tbody.airline-group:not([hidden]) details.airlines-expand').length,
          shown: document.querySelector('[data-expand-all]').checkVisibility()})""")
    assert state["shown"] == (state["openable"] > 0), state


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_an_open_airline_is_one_tinted_block_of_label_and_type_rows(new_context, rig, theme):
    with console_page(new_context, rig.server, EDITOR, WIDE, theme=theme) as page:
        page.locator("tbody.airline-group .airlines-expand > summary").first.click()
        page.locator("tbody.airline-group:has(details[open]) .airlines-subrow").first.wait_for(
            state="visible")
        fills = page.evaluate("""() => {
          const group = document.querySelector('tbody.airline-group:has(details[open])');
          const fill = row => getComputedStyle(row).backgroundColor;
          return {head: fill(group.querySelector('.airlines-row')),
                  label: fill(group.querySelector('.airlines-subhead')),
                  types: [...group.querySelectorAll('.airlines-subrow')].map(fill)};
        }""")
    assert fills["label"] != "rgba(0, 0, 0, 0)" and fills["label"] != fills["head"], fills
    assert fills["types"] and all(fill == fills["label"] for fill in fills["types"]), fills

_FOLD = """() => {
  const groups = [...document.querySelectorAll('tbody.airline-group')];
  const button = document.querySelector('[data-show-others]');
  const shown = e => e && e.getClientRects().length > 0;
  return {total: groups.length, visible: groups.filter(g => !g.hidden).length,
          folded: groups.filter(g => g.hasAttribute('data-fold')).length,
          foldedVisible: groups.filter(g => g.hasAttribute('data-fold') && !g.hidden).length,
          button: shown(button) ? button.textContent.trim() : null};
}"""


def test_the_airlines_nobody_has_seen_are_folded_behind_a_show_the_others_button(
        new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        page.wait_for_function("() => document.querySelector('[data-show-others]')")
        start = page.evaluate(_FOLD)
        assert start["folded"] >= 8 and start["foldedVisible"] == 0, start
        assert start["visible"] == start["total"] - start["folded"], start
        assert start["button"] == "Show the %d others" % start["folded"], start
        page.locator("[data-show-others]").click()
        page.wait_for_function("() => !document.querySelector('[data-show-others]').getClientRects().length")
        done = page.evaluate(_FOLD)
    assert done["visible"] == done["total"] and done["button"] is None, done


def test_a_search_and_a_chip_show_the_folded_airlines_like_any_row(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, WIDE, lang="en") as page:
        before = page.evaluate(_FOLD)
        assert before["foldedVisible"] == 0, before
        page.locator(".filter-bar__search input").fill("iberia")
        page.wait_for_function("() => document.querySelectorAll('tbody.airline-group:not([hidden])').length === 1")
        found = page.evaluate(_FOLD)
        assert found["foldedVisible"] == 1 and found["button"] is None, found
        page.locator(".filter-bar__search input").fill("")
        page.wait_for_function(
            "() => document.querySelector('[data-show-others]').getClientRects().length > 0")
        assert page.evaluate(_FOLD)["foldedVisible"] == 0
        page.locator(".filter-more__toggle").click()
        page.locator("[data-chip-pick='unseen']").click()
        page.wait_for_function(
            "() => document.querySelectorAll('tbody.airline-group[data-fold]:not([hidden])').length > 0")
        assert page.evaluate(_FOLD)["button"] is None


def test_the_phone_lists_every_airline_and_has_no_show_the_others_button(new_context, rig):
    with console_page(new_context, rig.server, EDITOR, {"width": 390, "height": 844}, lang="en") as page:
        found = page.evaluate(_FOLD)
    assert found["visible"] == found["total"] and found["button"] is None, found


_SECTION_GAP = """() => {
  const r = e => e.getBoundingClientRect();
  const visible = e => e.getClientRects().length > 0;
  const gaps = document.querySelector('.airlines-table--gaps');
  const last = [...gaps.querySelectorAll('.airline-group')].filter(visible).pop();
  const label = document.querySelector('table.airlines-table:not(.airlines-table--gaps) .airlines-label');
  const button = document.querySelector('.airlines-expand-all__button');
  const gap = parseFloat(getComputedStyle(document.querySelector('.dashboard-shell--console'))
    .getPropertyValue('--console-section-gap'));
  const mid = e => (r(e).top + r(e).bottom) / 2;
  return {gapUnder: r(label).top - r(last).bottom, sectionGap: gap,
          labelMid: mid(label), buttonMid: mid(button)};
}"""


@pytest.mark.parametrize("viewport", (WIDE, {"width": 390, "height": 844}), ids=("desktop", "phone"))
def test_the_airlines_heading_is_one_section_gap_under_the_unidentified_rows(
        new_context, rig, viewport):
    with console_page(new_context, rig.server, EDITOR, viewport, lang="en") as page:
        found = page.evaluate(_SECTION_GAP)
    assert abs(found["gapUnder"] - found["sectionGap"]) <= 1.5, found
    assert abs(found["labelMid"] - found["buttonMid"]) <= 6, found

