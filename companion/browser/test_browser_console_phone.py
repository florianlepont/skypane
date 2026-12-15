# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator Console below 960px: the flat look of the desktop Console on a phone.

Every check opens a Console page at a phone width in both themes and reads what the browser
computed: the one flat page colour, the 44px rows with the zebra tint and no card, and the
sub-heading voice. The personal pages and the Console from 960px are held by their own tests.
"""
import pytest

from companion.browser.test_browser_console_helpers import (
    console_page, console_rig, resolve_in_scope)

THEMES = ("light", "dark")
PHONE = {"width": 390, "height": 844}
ROW_PX = 44

_VISIBLE = "e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'"

_PAGE_PAINT = """() => { const s = getComputedStyle(document.documentElement);
  return [s.backgroundColor, s.backgroundImage]; }"""

_FLEET_ROWS = """() => {
  const visible = %s;
  return [...document.querySelectorAll('.fleet-list .group > .row.fleet-frame-row')]
    .filter(visible).map(row => {
      const main = row.querySelector('.row__main');
      const s = getComputedStyle(row), m = getComputedStyle(main);
      return {height: main.getBoundingClientRect().height, fill: s.backgroundColor,
              shadow: s.boxShadow, mainShadow: m.boxShadow,
              radius: parseFloat(m.borderTopLeftRadius)};
    });
}""" % _VISIBLE

_GROUPS = """() => [...document.querySelectorAll('.fleet-list .group')].filter(%s).map(g => {
  const s = getComputedStyle(g);
  return {fill: s.backgroundColor, border: s.borderTopWidth, radius: s.borderTopLeftRadius,
          shadow: s.boxShadow};
})""" % _VISIBLE

_HEADINGS = """() => [...document.querySelectorAll('main .fleet-list-group > .section-label')]
  .filter(%s).map(e => { const s = getComputedStyle(e);
    return {text: e.textContent.trim(), size: s.fontSize, weight: s.fontWeight,
            transform: s.textTransform}; })""" % _VISIBLE


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _token(page, name):
    probe = {"kind": "color", "token": name, "expected": "#000000"}
    return resolve_in_scope(page, [probe])[0]["actual"]


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_console_page_is_on_the_one_flat_page_colour(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        assert page.evaluate(_PAGE_PAINT) == [_token(page, "--console-page"), "none"]


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_fleet_list_is_flat_44px_rows_with_the_zebra_tint(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        zebra = _token(page, "--console-zebra")
        rows = page.evaluate(_FLEET_ROWS)
        assert len(rows) >= 3, rows
        for row in rows:
            assert row["height"] >= ROW_PX, row
            assert row["shadow"] == "none" and row["mainShadow"] == "none", row
        assert rows[0]["fill"] != zebra and rows[1]["fill"] == zebra, rows[:2]
        for group in page.evaluate(_GROUPS):
            assert group["border"] == "0px" and group["shadow"] == "none", group
            assert group["radius"] == "0px" and group["fill"] == "rgba(0, 0, 0, 0)", group


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_fleet_groups_use_the_sub_heading_voice(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        headings = page.evaluate(_HEADINGS)
        assert headings, "no group heading"
        for heading in headings:
            assert (heading["size"], heading["weight"], heading["transform"]) == (
                "13px", "700", "uppercase"), heading


_FRAME_ROWS = """() => {
  const visible = %s;
  return [...document.querySelectorAll('.fleet-frame .group > .row, .fleet-frame .fleet-tiles--rows > li')]
    .filter(visible).map(e => ({h: e.getBoundingClientRect().height, text: e.textContent.trim().slice(0, 30)}));
}""" % _VISIBLE

_ANCHORS = "() => [...document.querySelectorAll('.fleet-anchors')].filter(%s).length" % _VISIBLE

_SETTING_LAYOUT = """() => [...document.querySelectorAll('.fleet-tile--control:not(.fleet-tile--debug)')].filter(%s).map(t => {
  const text = t.querySelector('.fleet-tile__text').getBoundingClientRect();
  const list = t.querySelector('.fleet-tile__ui select');
  const box = t.getBoundingClientRect();
  const shown = e => !!e && e.getClientRects().length > 0;
  const r = shown(list) ? list.getBoundingClientRect() : null;
  const value = t.querySelector('[data-shown-value]');
  const v = shown(value) ? value.getBoundingClientRect() : null;
  const hit = document.elementFromPoint(box.right - 40, box.top + box.height / 2);
  const label = t.querySelector('.fleet-tile__label').getBoundingClientRect();
  const nameHit = document.elementFromPoint(label.left + 4, label.top + label.height / 2);
  return {textWidth: text.width, textTop: text.top, textBottom: text.bottom, boxWidth: box.width,
          boxLeft: box.left, boxRight: box.right, boxTop: box.top, boxH: box.height,
          listShown: shown(list), stepperShown: shown(t.querySelector('.fleet-stepper')),
          listLeft: r && r.left, listRight: r && r.right, listTop: r && r.top, listH: r && r.height,
          listOpacity: list && getComputedStyle(list).opacity, tapOpensList: hit === list,
          nameOpensTip: !!nameHit && !!nameHit.closest('details.console-tip > summary'),
          value: value && value.textContent, chosen: list && list.options[list.selectedIndex].text,
          valueLeft: v && v.left, valueTop: v && v.top};
})""" % _VISIBLE


def _frame_path(rig):
    return "/fleet?frame=%s" % rig.seed.live_id


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_frame_page_is_stacked_sections_with_no_anchor_strip(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig), PHONE, theme=theme) as page:
        assert page.evaluate(_ANCHORS) == 0
        headings = page.evaluate(_HEADINGS.replace(".fleet-list-group > .section-label", ".fleet-frame .section-label"))
        assert len(headings) >= 4, headings
        for heading in headings:
            assert heading["size"] == "13px" and heading["weight"] == "700", heading


@pytest.mark.parametrize("theme", THEMES)
def test_every_phone_frame_row_is_at_least_44px_tall(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig), PHONE, theme=theme) as page:
        rows = page.evaluate(_FRAME_ROWS)
        assert len(rows) >= 8, rows
        for row in rows:
            assert row["h"] >= ROW_PX - 1, row


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_setting_is_one_row_that_opens_its_native_list_from_anywhere(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig), PHONE, theme=theme) as page:
        settings = page.evaluate(_SETTING_LAYOUT)
        assert len(settings) >= 2, settings
        for setting in settings:
            assert setting["listShown"] and not setting["stepperShown"], setting
            assert setting["textWidth"] >= setting["boxWidth"] * 0.5, setting
            # The list lies, out of sight, over the whole row: a tap beside the name opens it,
            # while a tap on the name opens the setting's description.
            assert setting["listOpacity"] == "0" and setting["tapOpensList"], setting
            assert setting["nameOpensTip"], setting
            assert abs(setting["listLeft"] - setting["boxLeft"]) <= 1, setting
            assert abs(setting["listRight"] - setting["boxRight"]) <= 1, setting
            assert abs(setting["listH"] - setting["boxH"]) <= 1, setting
            # Its choice is drawn as text at the right of the row.
            assert setting["value"] == setting["chosen"], setting
            assert setting["valueLeft"] >= setting["boxLeft"] + setting["boxWidth"] * 0.5, setting
            assert setting["valueTop"] < setting["textBottom"], setting


def test_a_phone_settings_row_shows_the_new_choice_once_picked(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig), PHONE) as page:
        menu = page.locator(".fleet-minutes-menu")
        shown = page.locator(".fleet-tile--control [data-shown-value]").first
        other = menu.evaluate(
            "m => [...m.options].find(o => !o.selected).value")
        menu.select_option(other)
        assert shown.text_content() == menu.evaluate("m => m.options[m.selectedIndex].text")
        assert menu.evaluate("m => m.value") == other


_USERS_ROWS = """() => [...document.querySelectorAll('.users-table .users-row')].filter(%s).map(r => {
  const s = getComputedStyle(r), t = getComputedStyle(r.closest('.users-table'));
  return {h: r.getBoundingClientRect().height, fill: s.backgroundColor, top: s.borderTopWidth,
          card: [t.backgroundColor, t.borderTopWidth, t.boxShadow, t.borderTopLeftRadius]};
})""" % _VISIBLE

_AUDIT = """() => { const list = document.querySelector('ul.audit-cards'), s = getComputedStyle(list);
  const day = document.querySelector('.audit-day');
  return {card: [s.backgroundColor, s.borderTopWidth, s.boxShadow, s.borderTopLeftRadius],
          rows: [...document.querySelectorAll('.audit-event__row')].filter(%s)
            .map(r => r.getBoundingClientRect().height),
          day: day && [getComputedStyle(day).fontSize, getComputedStyle(day).textTransform],
          ok: [...document.querySelectorAll('.audit-outcome--ok')].filter(%s).length}; }""" % (
    _VISIBLE, _VISIBLE)


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_users_list_is_flat_rows_with_the_zebra_tint(new_context, rig, theme):
    with console_page(new_context, rig.server, "/users", PHONE, theme=theme) as page:
        zebra = _token(page, "--console-zebra")
        rows = page.evaluate(_USERS_ROWS)
        assert len(rows) >= 3, rows
        for row in rows:
            assert row["h"] >= ROW_PX and row["top"] == "0px", row
            assert row["card"][1:] == ["0px", "none", "0px"] and row["card"][0] == "rgba(0, 0, 0, 0)", row
        assert rows[0]["fill"] != zebra and rows[1]["fill"] == zebra, rows[:2]


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_activity_list_is_flat_with_44px_rows_and_day_headings(new_context, rig, theme):
    with console_page(new_context, rig.server, "/audit", PHONE, theme=theme) as page:
        seen = page.evaluate(_AUDIT)
        assert seen["card"] == ["rgba(0, 0, 0, 0)", "0px", "none", "0px"], seen
        assert seen["rows"] and all(h >= ROW_PX for h in seen["rows"]), seen
        assert seen["day"] == ["13px", "uppercase"], seen
        assert seen["ok"] == 0, seen


_EDITOR = """() => {
  const visible = %s, box = e => e.getBoundingClientRect();
  const search = box(document.querySelector('.filter-bar__search'));
  const pick = box(document.querySelector('.filter-pick'));
  const group = getComputedStyle([...document.querySelectorAll('.airline-group:not(.airline-group--gap)')]
    .find(visible));
  const table = getComputedStyle(document.querySelector('table.airlines-table:not(.airlines-table--gaps)'));
  const gaps = box(document.querySelector('.airlines-table--gaps'));
  const expand = box(document.querySelector('.airlines-expand-all__button'));
  const ask = [...document.querySelectorAll('.airlines-row .airlines-ask')].find(visible);
  const row = ask && ask.closest('.airlines-row');
  return {searchAbovePick: search.bottom <= pick.top + 1, searchWidth: search.width,
    pickWidth: pick.width, pickHeight: pick.height,
    chipsShown: [...document.querySelectorAll('.filter-bar__chips, .filter-more')]
      .some(e => e.getClientRects().length > 0),
    tableBorder: table.borderTopWidth, tableRadius: table.borderTopLeftRadius,
    groupBorder: [group.borderLeftWidth, group.borderBottomWidth], groupRadius: group.borderTopLeftRadius,
    expandClearOfGaps: expand.top >= gaps.bottom - 1,
    askOnRowLine: !!row && box(ask).top >= box(row).top && box(ask).bottom <= box(row).bottom,
    askAtRight: !!row && box(ask).left > box(row).left + box(row).width / 2,
    rowHeight: row && box(row).height};
}""" % _VISIBLE


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_editor_is_a_search_over_one_show_row_and_a_flat_hairline_list(
        new_context, rig, theme):
    with console_page(new_context, rig.server, "/airlines/manage", PHONE, theme=theme) as page:
        editor = page.evaluate(_EDITOR)
    assert editor["searchAbovePick"] and editor["searchWidth"] > 300
    assert abs(editor["pickWidth"] - editor["searchWidth"]) <= 1 and editor["pickHeight"] >= 44
    assert not editor["chipsShown"]
    assert (editor["tableBorder"], editor["tableRadius"]) == ("0px", "0px")
    assert editor["groupBorder"] == ["0px", "1px"] and editor["groupRadius"] == "0px"
    assert editor["expandClearOfGaps"]


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_airline_to_illustrate_has_its_picture_button_at_the_right_of_its_row(
        new_context, rig, theme):
    with console_page(new_context, rig.server, "/airlines/manage", PHONE, theme=theme) as page:
        editor = page.evaluate(_EDITOR)
    assert editor["askOnRowLine"] and editor["askAtRight"]
    assert editor["rowHeight"] < 2 * ROW_PX


_WIFI_EDGES = """() => {
  const left = (el) => el.getBoundingClientRect().left;
  const led = [...document.querySelectorAll('.fleet-tile--switch .fleet-tile__label')][0];
  const wifi = document.querySelector('.fleet-wifi-list .row__label');
  const ledTip = document.querySelector('.fleet-tile--switch .console-tip');
  const wifiTip = document.querySelector('.fleet-wifi-list .console-tip');
  const ledIcon = document.querySelector('.fleet-tile--switch .fleet-tile__icon');
  const wifiIcon = document.querySelector('.fleet-wifi-list .console-row-icon');
  return {inSettings: !!document.querySelector('#fleet-section-settings .fleet-wifi-list'),
          label: left(wifi) - left(led), tips: !!ledTip && !!wifiTip,
          icon: wifiIcon ? left(wifiIcon) - left(ledIcon) : null};
}"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [PHONE, {"width": 1280, "height": 900}])
def test_change_wifi_is_a_row_of_the_settings_section_lined_up_with_its_rows(
        new_context, rig, theme, viewport):
    # The owned frame checked in, so its page offers Change Wi-Fi.
    path = "/fleet?frame=%s" % rig.seed.owned_id
    with console_page(new_context, rig.server, path, viewport, theme=theme) as page:
        found = page.evaluate(_WIFI_EDGES)
    assert found["inSettings"], found
    assert abs(found["label"]) <= 1, found
    assert found["icon"] is not None and abs(found["icon"]) <= 1, found
    # Both rows keep their description behind an info button after the name.
    assert found["tips"], found


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [PHONE, {"width": 1280, "height": 900}])
def test_a_setting_is_named_in_full_ink_and_explained_in_muted_ink(
        new_context, rig, theme, viewport):
    with console_page(new_context, rig.server, _frame_path(rig), viewport, theme=theme) as page:
        found = page.evaluate("""() => {
          const ink = getComputedStyle(document.querySelector('.fleet-frame')).color;
          const color = (el) => getComputedStyle(el).color;
          return [...document.querySelectorAll('.fleet-tile--control, .fleet-tile--switch')]
            .filter(tile => tile.getClientRects().length)
            .map(tile => ({
              ink, label: color(tile.querySelector('.fleet-tile__label')),
              brief: tile.querySelector('.fleet-tile__brief')
                ? color(tile.querySelector('.fleet-tile__brief')) : null}));
        }""")
    assert len(found) >= 2, found
    for tile in found:
        assert tile["label"] == tile["ink"], tile
        assert tile["brief"] is None or tile["brief"] != tile["ink"], tile


_TAB_BAR = """() => { const bar = document.querySelector('.tab-bar');
  const s = getComputedStyle(bar), b = getComputedStyle(bar, '::before');
  return {fill: s.backgroundColor, line: s.borderTopColor, width: s.borderTopWidth,
          glass: b.backgroundColor}; }"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_console_tab_bar_is_on_the_page_colour_with_a_hairline(
        new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        bar = page.evaluate(_TAB_BAR)
        assert (bar["fill"], bar["line"], bar["width"]) == (
            _token(page, "--console-page"), _token(page, "--console-line"), "1px")


@pytest.mark.parametrize("theme", THEMES)
def test_a_personal_page_keeps_its_glass_tab_bar_on_a_phone(new_context, rig, theme):
    with console_page(new_context, rig.server, "/", PHONE, theme=theme) as page:
        bar = page.evaluate(_TAB_BAR)
        assert bar["fill"] == bar["glass"]


_COMPACT_HEAD = """() => {
  const bar = document.querySelector('.console-compact-head');
  if (!bar) return null;
  const r = bar.getBoundingClientRect();
  const back = bar.querySelector('.console-compact-head__back');
  const shown = bar.getClientRects().length > 0 && getComputedStyle(bar).visibility === 'visible';
  return {shown, y: scrollY, cls: bar.className, top: r.top, bottom: r.bottom, ariaHidden: bar.getAttribute('aria-hidden'),
          back: back && back.textContent, href: back && back.getAttribute('href'),
          tab: back && back.getAttribute('tabindex'),
          title: bar.querySelector('.console-compact-head__name').textContent,
          dot: !!bar.querySelector('.dot')};
}"""


def _scrolled_head(page, y=100000, shown=True):
    page.evaluate("(y) => window.scrollTo(0, y)", y)
    try:
        page.wait_for_function(
            "(want) => { const b = document.querySelector('.console-compact-head');"
            " return !!b && b.classList.contains('is-shown') === want; }", arg=shown, timeout=3000)
    except Exception:
        pass  # the assertion below reports what the bar shows
    page.wait_for_timeout(300)
    return page.evaluate(_COMPACT_HEAD)


def test_a_phone_repeats_the_title_and_the_way_back_once_the_title_scrolls_away(new_context, rig):
    """At the top of a frame's page nothing covers it; scrolled down, a compact bar at the top of
    the screen repeats the frame's name with its state dot beside a way back to the fleet. The
    bar copies what the page holds, so it is hidden from assistive technology and the tab order."""
    path = "/fleet?frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, PHONE, lang="fr") as page:
        name = page.locator("main h1").first.inner_text().strip()
        assert page.evaluate(_COMPACT_HEAD)["shown"] is False
        head = _scrolled_head(page)
        assert head["shown"] and abs(head["top"]) < 1 and head["bottom"] <= 49, head
        assert head["title"] == name and head["dot"], head
        assert head["back"] == "Flotte" and head["href"] == "/fleet", head
        assert head["ariaHidden"] == "true" and head["tab"] == "-1", head
        assert _scrolled_head(page, 0, shown=False)["shown"] is False
    # A short screen, so the Battery page scrolls whatever readings the frame has.
    short = {"width": 390, "height": 320}
    with console_page(new_context, rig.server, path + "&view=battery", short, lang="fr") as page:
        head = _scrolled_head(page)
        assert head["shown"] and head["title"] == "Batterie", head
        assert head["back"] == name and head["href"] == path, head
    with console_page(new_context, rig.server, path, {"width": 1280, "height": 900}) as page:
        assert _scrolled_head(page, shown=False)["shown"] is False


@pytest.mark.parametrize("width", (360, 390))
def test_a_long_frame_name_never_cuts_the_way_back_of_the_compact_bar(new_context, rig, width):
    path = "/fleet?frame=" + rig.seed.live_id
    with console_page(new_context, rig.server, path, {"width": width, "height": 700},
                      lang="fr") as page:
        _scrolled_head(page)
        cut = page.evaluate("""() => {
          const bar = document.querySelector('.console-compact-head');
          bar.querySelector('.console-compact-head__name').textContent =
            'Le cadre du salon au-dessus de la cheminée du deuxième étage';
          const back = bar.querySelector('.console-compact-head__back > span');
          const name = bar.querySelector('.console-compact-head__name');
          return {back: back.scrollWidth - back.clientWidth,
                  name: name.scrollWidth > name.clientWidth,
                  right: name.getBoundingClientRect().right <= innerWidth};
        }""")
    assert cut == {"back": 0, "name": True, "right": True}, cut


def test_the_activity_day_heading_sticks_under_the_compact_bar(new_context, rig):
    with console_page(new_context, rig.server, "/audit", {"width": 390, "height": 400}) as page:
        day = page.locator(".audit-day").first
        assert day.evaluate("e => getComputedStyle(e).position") == "sticky"
        assert day.evaluate("e => getComputedStyle(e).top") == "48px"
