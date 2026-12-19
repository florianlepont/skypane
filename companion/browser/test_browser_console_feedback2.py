# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console after the owner's second review: no hairline between
sections, a one-line last-contact row, state rows that put the status first and the value before
Details, one-line settings in three columns, and a light tint on every second row of a list.
Measured in the real page from 960px, in both themes and both languages where words differ."""
import pytest

from datetime import datetime, timezone

import console_release_support as crs
import fleet_console_support as fx

from companion.browser.test_browser_console_helpers import (
    ITEM_PX, ConsoleRig, console_page, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, seed_state_dir
from server import device_dirs

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
NARROW = {"width": 960, "height": 900}
VIEWPORTS = (pytest.param(WIDE, id="1280"), pytest.param(NARROW, id="960"))
THEMES = ("light", "dark")
LANGS = ("en", "fr")
SECTION_GAP_PX = 56
HEADING_GAP_PX = 18
TRANSPARENT = "rgba(0, 0, 0, 0)"


def _frame_dir(state_dir, device_id):
    return device_dirs.resolve_state_dir(state_dir, device_dirs.state_path_for(device_id))


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    """The Console fleet and a rollout, so the live frame reports a firmware version, and a live
    frame that checked in just now (the usual last-contact row, not the stale one)."""
    seeds = []

    def seed(state_dir):
        fleet = fx.seed_fleet(state_dir)
        # The owned frame checked in: a never-connected frame shows only that.
        fx.check_in_now(state_dir, fleet.owned_id)
        seeds.append(fleet)
        seed_state_dir(state_dir, frame=_frame_dir(state_dir, fleet.live_id))
        crs.seed_release_pages(state_dir)
        fx.make_live_online(
            state_dir, datetime.now(timezone.utc).isoformat(timespec="seconds"),
            device_id=fleet.live_id)

    server = module_app_server_factory(
        seed=seed, fake_providers=True, env_overrides=crs.SECOND_HARDWARE_ENV)
    return ConsoleRig(server, seeds[0])


def _frame(rig):
    return "/fleet?frame=" + rig.seed.live_id


# --- 10. no hairline between sections ---------------------------------------------------------

_SECTIONS = """() => [...document.querySelectorAll(
    '.fleet-frame .fleet-blocks > section, .fleet-split__list .fleet-list-group')]
  .filter(sec => sec.getClientRects().length).map(sec => {
  const s = getComputedStyle(sec), label = sec.querySelector(':scope > .section-label');
  let prev = sec.previousElementSibling;
  while (prev && !(prev.matches('section') && prev.getClientRects().length)) {
    prev = prev.previousElementSibling; }
  const box = sec.getBoundingClientRect();
  // A control on the heading's own line (the Diagnostics period) is not what lies under it.
  let under = label ? label.nextElementSibling : null;
  while (under && under.matches('.diag-period')) { under = under.nextElementSibling; }
  const next = under ? under.getBoundingClientRect() : null;
  const head = label ? label.getBoundingClientRect() : null;
  return {id: sec.id || sec.className, edge: parseFloat(s.borderTopWidth) + parseFloat(s.borderBottomWidth),
          hasPrev: !!prev, list: sec.classList.contains('fleet-list-group'),
          above: prev && head ? head.top - prev.getBoundingClientRect().bottom : 0,
          below: next && head ? next.top - head.bottom : 0,
          weight: label ? parseInt(getComputedStyle(label).fontWeight) : 0};
})"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_frame_sections_have_no_rule_and_fixed_room_around_their_heading(
        new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, _frame(rig), viewport, theme=theme) as page:
        sections = [s for s in page.evaluate(_SECTIONS) if not s["list"]]
        assert len(sections) >= 3, sections
        for section in sections:
            assert section["edge"] == 0, section
            assert section["weight"] >= 700, section
            if section["hasPrev"]:
                assert abs(section["above"] - SECTION_GAP_PX) <= 1, section
                assert abs(section["below"] - HEADING_GAP_PX) <= 1.5, section


def test_the_fleet_list_groups_have_no_rule_either(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", WIDE) as page:
        groups = [s for s in page.evaluate(_SECTIONS) if s["list"]]
        assert len(groups) == 3
        assert {g["edge"] for g in groups} == {0}, groups


# --- 11 and 12. the state rows ----------------------------------------------------------------

_STATE_ROWS = """() => [...document.querySelectorAll('#fleet-section-state .fleet-tiles--rows > li')].map(li => {
  const box = s => { const e = li.querySelector(s); if (!e || !e.getClientRects().length) { return null; }
    const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
      text: e.textContent.trim()}; };
  const tile = li.querySelector('.fleet-tile').getBoundingClientRect();
  return {key: box('.fleet-tile__label'), value: box('.fleet-tile__value'), meta: box('.fleet-tile__meta'),
          more: box('.fleet-tile__more'), spark: box('.fleet-tile__spark'), tile: {left: tile.left,
          right: tile.right, height: tile.height}, stats: [...li.querySelectorAll('.fleet-stat')].map(e => {
            const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; }),
          sep: li.querySelector('.fleet-stat + .fleet-stat')
             ? getComputedStyle(li.querySelector('.fleet-stat + .fleet-stat'), '::before').content : ''};
})"""


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_last_contact_row_is_one_line_with_a_dot_between_its_two_facts(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig), viewport, lang=lang) as page:
        row = page.evaluate(_STATE_ROWS)[0]
        assert len(row["stats"]) == 2, row
        first, second = row["stats"]
        assert abs(first["top"] - second["top"]) <= 2 and second["left"] >= first["right"], row
        assert row["tile"]["height"] <= 40, row
        assert row["sep"] in ('"·"', '"\\00b7"'), row
        assert row["meta"]["right"] <= row["tile"]["right"] + 0.5, row


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_battery_and_software_rows_put_the_status_first_and_the_value_before_details(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig), viewport, lang=lang) as page:
        rows = page.evaluate(_STATE_ROWS)
        battery, software = rows[1], rows[3]
        for row in (battery, software):
            assert row["value"] and row["more"], row
            # The words (left out when all is well: the green icon says it) come first, the
            # value sits at the right, right before Details.
            if row["meta"] and row["meta"].get("text"):
                assert row["value"]["left"] > row["meta"]["right"] - 0.5, row
                assert 0 <= row["more"]["left"] - row["value"]["right"] <= 24, row
            else:
                # Alone, the value takes the middle column, before Details at the right.
                assert row["value"]["right"] <= row["more"]["left"], row
            assert row["tile"]["height"] <= 40, row
        assert "%" in battery["value"]["text"] and "mV" in battery["value"]["text"], battery
        assert "fw-" in software["value"]["text"], software
        assert battery["spark"] is None, battery
        flight = rows[2]
        # Flight data is a status row of its own: the words and the age of the last run, one line.
        assert flight["value"] and flight["meta"] and flight["tile"]["height"] <= 40, flight


def test_only_a_row_with_a_problem_carries_a_dot(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        dots = page.evaluate("""() => {
          const rows = [...document.querySelectorAll('#fleet-section-state .fleet-tile[data-state]')];
          const has = t => [...t.querySelectorAll('.fleet-tile__value, .fleet-tile__meta')].some(
            e => getComputedStyle(e, '::before').content !== 'none' && e.getClientRects().length > 0);
          const before = rows.map(t => [t.dataset.state, has(t)]);
          rows[0].dataset.state = 'error';
          rows[1].dataset.state = 'warn';
          return {before, after: [has(rows[0]), has(rows[1])]};
        }""")
        # A healthy or neutral row says its state in words and carries no dot.
        assert not any(shown for _, shown in dots["before"]), dots
        # A warning and an error keep theirs, so the only coloured points are the problems.
        assert dots["after"] == [True, True], dots


def test_every_frame_in_the_list_shows_its_coloured_dot(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", WIDE) as page:
        dots = page.evaluate("""() => [...document.querySelectorAll('.fleet-split__list .dot')].map(e => {
          const s = getComputedStyle(e);
          return [e.className.replace('dot ', ''), s.backgroundColor, s.boxShadow,
                  Math.round(e.getBoundingClientRect().width)];
        })""")
        assert dots, "no dot in the list"
        for name, background, shadow, width in dots:
            assert width == 8, dots
            # Green for a healthy frame, its colour for every other state; a waiting or
            # retired frame's hollow ring is an inset shadow.
            assert background != "rgba(0, 0, 0, 0)" or shadow != "none", dots


def test_the_menu_dot_is_as_small_as_the_other_dots(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        width = page.evaluate("""() => {
          const link = document.querySelector('.sidebar-link');
          const dot = document.createElement('span');
          dot.className = 'dot dot--warn nav-notification';
          link.append(dot);
          return Math.round(dot.getBoundingClientRect().width);
        }""")
        assert width == 8, width


# --- 14 and 17. settings: key | description | control -----------------------------------------

_SETTINGS = """() => [...document.querySelectorAll('#fleet-section-settings .config-form .fleet-tiles--rows > li')].map(li => {
  const tile = li.querySelector('.fleet-tile'), t = tile.getBoundingClientRect();
  const box = e => { if (!e || !e.getClientRects().length) { return null; }
    const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
      mid: (r.top + r.bottom) / 2, text: e.textContent.trim()}; };
  const ui = tile.querySelector('.fleet-tile__ui, .fleet-tile__switch');
  const controls = [...ui.children].filter(e => e.getClientRects().length > 0).map(box);
  return {key: box(tile.querySelector('.fleet-tile__label')),
          tip: box(tile.querySelector('.console-tip')),
          tipText: (tile.querySelector('.console-tip__text') || {textContent: ''}).textContent.trim(),
          controls, ui: box(ui), tile: {left: t.left, right: t.right, height: t.height},
          readout: box(tile.querySelector('[data-minutes-readout]')),
          hint: box(tile.querySelector('.fleet-tile__hint'))};
})"""


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_each_setting_is_one_line_with_its_description_in_the_middle(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig), viewport, lang=lang) as page:
        rows = page.evaluate(_SETTINGS)
        assert len(rows) == 3, rows
        for row in rows:
            # The key may wrap (the longest French label does); the line itself does not.
            # Content plus the row's padding: the key with its info button and the control
            # side by side, none under another.
            content = max(
                (b["bottom"] - b["top"] for b in (row["key"], row["ui"]) if b), default=0)
            assert row["tile"]["height"] <= content + 30, row
            # The description sits behind the info button right after the key.
            assert row["tip"] and row["tipText"] and len(row["tipText"]) <= 64, row
            assert 0 <= row["tip"]["left"] - row["key"]["right"] <= 16, row
            assert row["tip"]["right"] <= row["ui"]["left"] + 0.5, row
            assert abs(row["ui"]["mid"] - row["tip"]["mid"]) <= 12, row
            assert row["readout"] is None and row["hint"] is None, row
        # The controls end at one x.
        assert max(r["ui"]["right"] for r in rows) - min(r["ui"]["right"] for r in rows) <= 1, rows


def test_the_wake_interval_stays_reachable_without_the_preset_strip(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        assert page.locator("[data-minutes-preset]").count() == 0
        field = page.locator("#wake-interval-m")
        assert field.get_attribute("min") == "1" and field.get_attribute("max") == "60"
        for minutes in ("15", "30", "60"):
            field.fill(minutes)
            assert page.locator("input[name=wake_interval_s]").input_value() == str(int(minutes) * 60)


# --- 15. zebra --------------------------------------------------------------------------------

_BACKGROUNDS = """selector => [...document.querySelectorAll(selector)]
  .filter(e => e.getClientRects().length > 0).map(e => {
    const s = getComputedStyle(e);
    return {bg: s.backgroundColor, edge: ['Top', 'Right', 'Bottom', 'Left']
      .reduce((n, side) => n + (s['border' + side + 'Style'] !== 'none' ? parseFloat(s['border' + side + 'Width']) : 0), 0)};
  })"""

ZEBRA = (
    ("fleet-list", "/fleet", ".fleet-split__list .fleet-list-group:first-of-type .fleet-frame-row"),
    ("frame-state", None, "#fleet-section-state .fleet-tiles--rows > li"),
    ("frame-settings", None, "#fleet-section-settings .fleet-tiles--rows > li"),
    ("frame-access", None, "#fleet-section-access .group > li"),
    ("system", "/fleet?view=system", ".system-list > .system-list__row"),
)


def _zebra_colour(page):
    return resolve_in_scope(
        page, [{"kind": "color", "token": "--console-zebra", "expected": "red"}])[0]["actual"]


def _more_rows(page, selector):
    """Four rows to look at: the page's own rows, cloned when it has fewer."""
    page.evaluate("""selector => { const rows = [...document.querySelectorAll(selector)];
      while (rows.length && rows.length < 4) { const copy = rows[rows.length - 1].cloneNode(true);
        rows[rows.length - 1].after(copy); rows.push(copy); } }""", selector)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("name,path,selector", ZEBRA)
def test_every_second_row_has_the_light_tint_and_no_row_has_a_border(
        new_context, rig, name, path, selector, viewport, theme):
    path = path or _frame(rig)
    with console_page(new_context, rig.server, path, viewport, theme=theme) as page:
        if name == "activity":
            _more_rows(page, selector)
        rows = page.evaluate(_BACKGROUNDS, selector)
        assert len(rows) >= 2, (name, rows)
        tint = _zebra_colour(page)
        for index, row in enumerate(rows):
            assert row["bg"] == (tint if index % 2 else TRANSPARENT), (name, index, rows)
            assert row["edge"] == 0, (name, index, rows)


def test_the_zebra_tint_is_lighter_than_the_selection_tint_in_both_themes(new_context, rig):
    for theme in THEMES:
        with console_page(new_context, rig.server, "/fleet", WIDE, theme=theme) as page:
            zebra, strong = [r["actual"] for r in resolve_in_scope(page, [
                {"kind": "color", "token": "--console-zebra", "expected": "red"},
                {"kind": "color", "token": "--console-tint", "expected": "red"}])]
            page_bg = resolve_in_scope(
                page, [{"kind": "color", "token": "--console-page", "expected": "red"}])[0]["actual"]
            assert zebra != strong and zebra != page_bg, (zebra, strong, page_bg)


# --- 24. the Battery page ---------------------------------------------------------------------

BATTERY_HEIGHT_PX = 260
CONTROL_PX = 30

_BATTERY = """() => {
  const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const box = s => { const e = document.querySelector(s); if (!vis(e)) { return null; }
    const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top,
      bottom: r.bottom, mid: (r.top + r.bottom) / 2, text: e.textContent.trim().replace(/\\s+/g, ' ')}; };
  const edges = e => { const s = getComputedStyle(e);
    return parseFloat(s.borderTopWidth) + parseFloat(s.borderBottomWidth) + parseFloat(s.borderLeftWidth)
      + parseFloat(s.borderRightWidth); };
  const rows = document.querySelector('.health-rows'), chartWrap = document.querySelector('.battery-chart-wrap');
  const svg = document.querySelector('.battery-chart__view:not([hidden]) svg.drawing__figure, .battery-chart__view:not([hidden]) .sparkline > svg');
  const swatch = document.querySelector('.sparkline-swatch');
  return {title: box('h1'), name: box('.health-row__name'), value: box('.battery-gauge__value'),
          volt: box('.battery-volt'), status: box('.battery-status'), last: box('.battery-last'),
          ring: box('.battery-gauge > svg'), unit: box('.battery-unit'),
          frame: edges(rows), wrapEdge: parseFloat(getComputedStyle(chartWrap).borderTopWidth),
          rowsShadow: getComputedStyle(rows).boxShadow, main: box('.fleet-head'),
          chartHeight: svg ? svg.getBoundingClientRect().height : 0,
          zone: box('.sparkline-zone'), legend: box('.sparkline-legend'),
          swatch: swatch ? getComputedStyle(swatch).borderTopStyle : '',
          download: box('.fleet-head__action a'), footer: box('.fleet-system-footer'),
          downloadStyle: (() => { const a = document.querySelector('.fleet-head__action a');
            return a && vis(a) ? {height: a.getBoundingClientRect().height, icon: !!a.querySelector('svg'),
              border: getComputedStyle(a).borderTopWidth, href: a.getAttribute('href')} : null; })()};
}"""


def _battery(rig):
    return "/fleet?frame=%s&view=battery" % rig.seed.live_id


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_battery_page_is_one_title_and_one_summary_line_without_a_frame(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _battery(rig), viewport, lang=lang) as page:
        found = page.evaluate(_BATTERY)
        assert found["title"] and found["name"] is None, found  # one title, not two
        # No box; the chart is set off from the summary by one hairline.
        assert found["frame"] == 0 and found["wrapEdge"] == 1 and found["rowsShadow"] == "none", found
        assert found["ring"] is None, found  # no big gauge
        parts = [found[k] for k in ("value", "volt", "status", "last")]
        assert all(parts), found
        # At 960px the page column is as narrow as every Console page's, so the reading time
        # drops under the level, the voltage and the status; at 1280px all four share one line.
        line = parts if viewport["width"] >= 1280 else parts[:3]
        assert all(abs(p["bottom"] - parts[1]["bottom"]) <= 1 for p in line[1:]), found
        assert all(a["right"] <= b["left"] + 0.5 for a, b in zip(line, line[1:])), found
        if viewport["width"] < 1280:
            assert found["last"]["top"] >= parts[0]["bottom"] - 0.5, found
        assert "%" in found["value"]["text"] and "mV" in found["volt"]["text"], found
        # The reading time sits at the right edge of the page column.
        assert found["main"]["right"] - found["last"]["right"] <= 40, found


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_battery_chart_is_half_as_tall_and_names_its_threshold_without_a_band(
        new_context, rig, viewport):
    with console_page(new_context, rig.server, _battery(rig), viewport) as page:
        found = page.evaluate(_BATTERY)
        assert abs(found["chartHeight"] - BATTERY_HEIGHT_PX) <= 1, found
        assert found["zone"] is None, found  # no tinted band below the low-battery line
        # The low-battery line is dashed wherever it is explained.
        assert found["swatch"] in ("dashed", ""), found


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_battery_unit_switch_is_30px_and_the_download_is_a_header_button(
        new_context, rig, viewport):
    with console_page(new_context, rig.server, _battery(rig), viewport) as page:
        found = page.evaluate(_BATTERY)
        assert abs(found["unit"]["bottom"] - found["unit"]["top"] - CONTROL_PX) <= 1, found
        style = found["downloadStyle"]
        assert style and abs(style["height"] - CONTROL_PX) <= 1 and style["icon"], found
        assert style["border"] != "0px", found  # a secondary button has an edge
        assert "export" in style["href"] or "battery" in style["href"], style
        assert found["footer"] is None, found  # the old link under the card is not drawn
        # Top right of the page header, level with the title.
        assert found["main"]["right"] - found["download"]["right"] <= 8, found
        assert abs(found["download"]["mid"] - found["title"]["mid"]) <= 14, found


# --- 25. the Versions page --------------------------------------------------------------------

_VERSIONS = """() => {
  const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const box = e => { if (!vis(e)) { return null; } const r = e.getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, w: r.width, h: r.height,
            mid: (r.top + r.bottom) / 2, text: e.textContent.trim().replace(/\\s+/g, ' ')}; };
  const q = s => box(document.querySelector(s));
  const cta = document.querySelector('.update-cta');
  const heads = [...document.querySelectorAll('.fleet-versions .section-label, .fleet-versions .update-hist__title')].filter(vis).map(h => h.textContent.trim());
  const running = document.querySelector('.update-item--running .update-item__dot');
  const pills = [...document.querySelectorAll('.update-item .banner__pill')].filter(vis).map(e => box(e).h);
  const actions = [...document.querySelectorAll('.update-item__action button, .update-item__action a')]
    .filter(vis).map(e => ({h: e.getBoundingClientRect().height, w: e.getBoundingClientRect().width,
      border: getComputedStyle(e).borderTopWidth, align: getComputedStyle(e).textAlign,
      right: e.getBoundingClientRect().right, justify: getComputedStyle(e).justifyContent}));
  const sw = document.querySelector('#update-updates + .group .switch__track');
  const list = document.querySelector('.update-hist__list');
  return {heads, cta: box(cta), ctaEdge: cta ? parseFloat(getComputedStyle(cta).borderTopWidth) : -1,
    label: q('.update-cta__label'), title: q('.update-cta__title'), running: q('.update-cta__running'),
    band: {bg: getComputedStyle(document.querySelector('.update-cta__row')).backgroundColor},
    detail: q('.update-cta__detail'), factsGroup: q('.frame-facts'), fleetLink: q('#frame-fleet-link-label'),
    dot: running ? getComputedStyle(running).backgroundColor : '', pills, actions,
    list: box(list), mode: q('#update-updates ~ .group .row__text, #update-updates + .group .row__text'),
    modeDetail: q('#update-updates + .group .row__detail'), modeLabel: q('#update-mode-label'),
    modeSwitch: box(sw), modeRow: q('#update-updates + .group > .row'),
    column: q('.fleet-head')};
}"""


def _versions(rig):
    return "/fleet?frame=%s&view=versions" % rig.seed.live_id


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_versions_page_states_the_software_in_one_row_and_drops_two_sections(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _versions(rig), viewport, lang=lang) as page:
        found = page.evaluate(_VERSIONS)
        state, updates, versions = (("State", "Updates", "Versions") if lang == "en"
                                    else ("État", "Mises à jour", "Versions"))
        assert found["heads"] == [state, updates, versions], found
        assert found["factsGroup"] is None and found["fleetLink"] is None, found
        assert found["ctaEdge"] == 0, found  # no rule above the section
        # An offer is a tinted band: its title says what the label would, so the label is not drawn,
        # and the running version is a quiet line under it.
        assert found["label"] is None and found["title"], found
        assert found["running"] and found["running"]["text"].startswith(
            "Installed software" if lang == "en" else "Logiciel installé"), found
        assert found["band"]["bg"] != "rgba(0, 0, 0, 0)", found


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_updates_row_is_one_line_with_a_32_by_18_switch(new_context, rig, viewport):
    with console_page(new_context, rig.server, _versions(rig), viewport) as page:
        found = page.evaluate(_VERSIONS)
        switch = found["modeSwitch"]
        assert switch and abs(switch["w"] - 32) <= 1 and abs(switch["h"] - 18) <= 1, found
        assert abs(found["modeLabel"]["mid"] - found["modeSwitch"]["mid"]) <= 14, found
        assert found["modeRow"]["h"] <= 48, found


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_version_list_marks_the_running_one_green_and_sizes_pills_and_buttons(
        new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, _versions(rig), viewport, theme=theme) as page:
        found = page.evaluate(_VERSIONS)
        ok = resolve_in_scope(page, [{"kind": "color", "token": "--color-status-ok",
                                      "expected": "red"}])[0]["actual"]
        assert found["dot"] == ok, (found["dot"], ok)
        assert found["pills"] and all(abs(h - 20) <= 1 for h in found["pills"]), found
        assert found["actions"], found
        for action in found["actions"]:
            assert abs(action["h"] - CONTROL_PX) <= 1 and action["w"] >= 75.5, action
            assert action["border"] != "0px", action  # a secondary button has an edge
        rights = {round(a["right"]) for a in found["actions"]}
        assert len(rights) == 1, found


# --- 13, 19, 26. the compact dialogs ----------------------------------------------------------

RENAME_HELPER = {"en": "This name appears in your list of frames.",
                 "fr": "Ce nom apparaît dans votre liste de cadres."}
INVITE_HELPER = {"en": "You get a link to send them. It is shown only once.",
                 "fr": "Vous recevrez un lien à lui transmettre, affiché une seule fois."}

_DIALOG = """(sel) => {
  const dlg = document.querySelector(sel);
  const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const box = e => { if (!vis(e)) { return null; } const r = e.getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, w: r.width, h: r.height,
            text: e.textContent.trim().replace(/\\s+/g, ' ')}; };
  const q = s => dlg.querySelector(s);
  const style = (e, p) => e ? getComputedStyle(e)[p] : '';
  const buttons = [...dlg.querySelectorAll('.modal__actions > button, .modal__actions > a, .modal__actions > form > button')]
    .filter(vis).map(e => ({...box(e), text: e.textContent.trim(), align: style(e, 'textAlign'),
      justify: style(e, 'justifyContent')}));
  const field = dlg.querySelector('.modal__field input:not([type=hidden]), .modal__field select');
  const effects = [...dlg.querySelectorAll('.modal__effects')].filter(vis)[0];
  const items = effects ? [...effects.querySelectorAll('.modal__effect')] : [];
  const check = dlg.querySelector('input[type=checkbox]');
  return {open: dlg.open, rect: box(dlg), pad: parseFloat(style(dlg, 'paddingRight')),
    title: {size: style(q('.modal__title'), 'fontSize')},
    label: {size: style(q('.modal__field label'), 'fontSize'), weight: style(q('.modal__field label'), 'fontWeight'),
            color: style(q('.modal__field label'), 'color')},
    text: style(dlg, 'color'),
    helper: box(q('.modal__helper')), field: box(field), buttons,
    intro: box(q('.modal__intro')), more: box(q('.modal__more')), hint: box(q('[data-gate-hint]')),
    cross: box(q('.modal__close')),
    effects: effects ? {...box(effects), edge: style(effects, 'borderTopWidth'), radius: style(effects, 'borderTopLeftRadius'),
      items: items.map(i => ({pad: parseFloat(style(i, 'paddingTop')), size: style(i, 'fontSize'),
        icon: i.querySelector('svg').getBoundingClientRect().width,
        rule: style(i, 'borderTopWidth')}))} : null,
    focused: document.activeElement === field, fieldType: field ? field.getAttribute('type') : '',
    fieldAttrs: field ? {inputmode: field.getAttribute('inputmode'), cap: field.getAttribute('autocapitalize'),
      correct: field.getAttribute('autocorrect')} : null,
    check: box(check ? check.closest('label') : null)};
}"""


def _open_dialog(page, trigger, dialog):
    page.click(trigger)
    page.wait_for_selector(dialog + "[open]")
    page.wait_for_timeout(150)
    return page.evaluate(_DIALOG, dialog)


def _assert_compact(found, label_muted=True):
    assert found["open"], found
    assert found["title"]["size"] == "16px", found
    assert found["label"]["size"] == "13px", found
    assert found["label"]["color"] != found["text"], found  # muted
    assert abs(found["field"]["h"] - CONTROL_PX) <= 1, found
    assert found["buttons"], found
    right = found["rect"]["right"] - found["pad"] - 1  # inside the dialog's border
    for button in found["buttons"]:
        assert abs(button["h"] - CONTROL_PX) <= 1 and button["w"] >= 75.5, button
        assert button["w"] < found["rect"]["w"] / 2, button  # natural width, not stretched
    by_left = sorted(found["buttons"], key=lambda b: b["left"])
    assert abs(by_left[-1]["right"] - right) <= 2, found  # right-aligned
    assert by_left[0]["text"] in ("Cancel", "Annuler"), found  # dismiss first


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_rename_dialog_is_compact_with_a_helper_line(new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig), viewport, lang=lang) as page:
        found = _open_dialog(page, 'a[href^="#dlg-rename"]', 'dialog[id^="dlg-rename"]')
        _assert_compact(found)
        assert found["helper"] and found["helper"]["text"] == RENAME_HELPER[lang], found


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_invite_dialog_is_compact_keeps_the_administrator_box_and_a_plain_email_field(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, "/users", viewport, lang=lang) as page:
        found = _open_dialog(page, 'a[href="#dlg-invite-user"]', "#dlg-invite-user")
        _assert_compact(found)
        assert found["helper"] and found["helper"]["text"] == INVITE_HELPER[lang], found
        assert found["check"] and found["check"]["top"] > found["field"]["bottom"], found
        assert found["fieldType"] == "text", found
        assert found["fieldAttrs"] == {"inputmode": "email", "cap": "off", "correct": "off"}, found
        assert found["focused"], found


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_reassign_dialog_shows_its_effects_in_a_box_with_no_intro_or_disclosure(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig) + "&tab=access", viewport, lang=lang) as page:
        found = _open_dialog(page, 'a[href^="#dlg-reassign"]', 'dialog[id^="dlg-reassign"]')
        _assert_compact(found)
        assert found["intro"] is None and found["more"] is None and found["cross"] is None, found
        page.select_option('dialog[id^="dlg-reassign"] select', index=1)
        assert page.evaluate(_DIALOG, 'dialog[id^="dlg-reassign"]')["hint"] is None
        box = found["effects"]
        assert box and box["edge"] != "0px" and box["radius"] == "8px", found
        assert len(box["items"]) == 2, found
        for item in box["items"]:
            assert item["size"] == "13px" and abs(item["pad"] - 12) <= 1 and item["icon"] == 16, item
        assert box["items"][0]["rule"] == "0px" and box["items"][1]["rule"] != "0px", found


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_components_page_shows_the_zebra_tint_on_every_second_sample_row(
        new_context, rig, viewport):
    with console_page(new_context, rig.server, "/components/console", viewport) as page:
        tints = page.evaluate("""() => [...document.querySelectorAll(
            '#components-console-key-value-rows .group')].map(group => [...group.querySelectorAll(':scope > .row')]
            .map(row => getComputedStyle(row).backgroundColor))""")
        zebra = resolve_in_scope(page, [{"kind": "color", "token": "--console-zebra",
                                         "expected": "red"}])[0]["actual"]
        assert tints and all(t[0] == TRANSPARENT and t[1] == zebra for t in tints if len(t) > 1), tints


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_sidebar_items_and_sign_out_share_one_height_with_air_between_groups(
        new_context, rig, viewport):
    with console_page(new_context, rig.server, _frame(rig), viewport) as page:
        facts = page.evaluate("""() => {
          const h = e => e.getBoundingClientRect().height;
          const links = [...document.querySelectorAll('.dashboard-sidebar .sidebar-link')];
          const out = document.querySelector('.sidebar-footer .logout-form button');
          const label = document.querySelector('.nav-group__label').getBoundingClientRect();
          const first = document.querySelector('.nav-group .sidebar-link').getBoundingClientRect();
          const groups = [...document.querySelectorAll('.sidebar-nav > .nav-group')];
          const gap = groups.length > 1 ? groups[1].querySelector('.sidebar-link').getBoundingClientRect().top
            - groups[0].querySelector('.sidebar-link:last-of-type, .sidebar-link:last-child').getBoundingClientRect().bottom : null;
          const s = getComputedStyle(links[0]);
          return {heights: links.map(h), out: h(out), under: first.top - label.bottom, gap,
                  pad: parseFloat(s.paddingLeft), iconGap: parseFloat(s.columnGap)};
        }""")
    assert all(abs(h - ITEM_PX) <= 0.5 for h in facts["heights"]), facts
    assert abs(facts["out"] - ITEM_PX) <= 0.5, facts
    assert facts["under"] >= 8 and facts["pad"] == 10 and facts["iconGap"] == 10, facts
    assert facts["gap"] is None or facts["gap"] >= 20, facts


# --- the page-header actions are buttons like every other --------------------------------------

_HEADER_ACTIONS = """() => [...document.querySelectorAll(
    '.dashboard-shell--console :is(.page-header__actions, .fleet-head__action, .fleet-split__list) '
    + ':is(a.page-header__action, .fleet-prepare-button, .fleet-head__action .btn)')]
  .filter(e => e.getClientRects().length > 0 && !e.matches('.btn--icon'))
  .map(e => { const s = getComputedStyle(e);
    return {text: e.textContent.trim(), height: e.getBoundingClientRect().height,
            fontSize: s.fontSize, weight: s.fontWeight, radius: s.borderTopLeftRadius,
            padLeft: s.paddingLeft, padRight: s.paddingRight}; })"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("path", ("/users", "/fleet"))
def test_the_page_header_actions_share_one_button_height_padding_and_type(
        new_context, rig, path, theme):
    with console_page(new_context, rig.server, path, WIDE, theme=theme, lang="fr") as page:
        actions = page.evaluate(_HEADER_ACTIONS)
        reference = page.evaluate(
            """() => { const e = document.querySelector('.dashboard-shell--console main .btn');
              if (!e) { return null; } const s = getComputedStyle(e);
              return {height: e.getBoundingClientRect().height, fontSize: s.fontSize,
                      weight: s.fontWeight, radius: s.borderTopLeftRadius,
                      padLeft: s.paddingLeft}; }""")
    assert actions, path
    for action in actions:
        assert abs(action["height"] - 30) <= 0.5, action
        assert action["padLeft"] == action["padRight"] == "12px", action
        assert action["fontSize"] == "14px" and action["radius"] == "6px", action
        assert action["weight"] == "600", action
        assert action["text"].count("+") <= 1, action
    if reference is not None:
        assert (reference["fontSize"], reference["weight"], reference["radius"]) == (
            actions[0]["fontSize"], actions[0]["weight"], actions[0]["radius"]), (reference, actions)


# --- every Console dialog spaces its parts the same way ---------------------------------------

_DIALOG_GAPS = """() => [...document.querySelectorAll('dialog.modal')].map(d => {
  if (!d.open) { d.showModal(); }
  const r = e => e.getBoundingClientRect();
  const act = d.querySelector('.modal__actions');
  const buttons = [...act.querySelectorAll('button, a')].filter(b => b.getClientRects().length);
  const top = Math.min(...buttons.map(b => r(b).top)), bottom = Math.max(...buttons.map(b => r(b).bottom));
  let last = 0;
  for (const e of d.querySelectorAll('*')) {
    if (act.contains(e) || e.matches('.visually-hidden, input[type=hidden]') || !e.checkVisibility({contentVisibilityAuto: true})) continue;
    if (r(e).height > 0 && r(e).bottom <= top + 1 && r(e).bottom >= last) { last = r(e).bottom; }
  }
  const title = d.querySelector('.modal__title'), field = d.querySelector('.modal__field label, select, input:not([type=hidden])');
  return {id: d.id.replace(/\\d+/g, 'N'), gap: Math.round(top - last), foot: Math.round(r(d).bottom - bottom),
          lead: title && field ? Math.round(r(field).top - r(title).bottom) : null};
})"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("page_name", ("frame", "users"))
def test_every_console_dialog_has_the_same_gap_between_its_last_part_and_its_buttons(
        new_context, rig, page_name, theme):
    path = _frame(rig) if page_name == "frame" else "/users"
    with console_page(new_context, rig.server, path, WIDE, theme=theme) as page:
        dialogs = page.evaluate(_DIALOG_GAPS)
    assert len(dialogs) >= 3, dialogs
    for dialog in dialogs:
        assert dialog["gap"] == 40, dialog
        assert 20 <= dialog["foot"] <= 25, dialog
        if dialog["lead"] is not None:
            assert dialog["lead"] <= 24, dialog


_LEAVE_SENTENCES = """() => {
  const d = document.querySelector('dialog[data-leave-dialog]');
  d.querySelector('[data-leave-dialog-note]').hidden = false;
  const r = e => e.getBoundingClientRect();
  const title = d.querySelector('.modal__title'), p = [...d.querySelectorAll('.modal__body > p')];
  const buttons = [...d.querySelectorAll('.modal__actions button')];
  return {sentences: p.length, lead: Math.round(r(p[0]).top - r(d.querySelector('.modal__head')).bottom),
          between: Math.round(r(p[1]).top - r(p[0]).bottom),
          foot: Math.round(Math.min(...buttons.map(b => r(b).top)) - r(p[p.length - 1]).bottom)};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_unsaved_changes_dialog_keeps_its_two_sentences_close_together(
        new_context, rig, theme):
    """the question's sentences sit 8px apart, 16px under the title and the usual gap above the
    buttons"""
    with console_page(new_context, rig.server, _frame(rig) + "&tab=settings", WIDE,
                      theme=theme) as page:
        field = page.locator("#wake-interval-m")
        field.fill("5" if field.input_value() != "5" else "6")
        page.locator(".dirty-bar").first.wait_for(state="visible", timeout=10000)
        page.locator('a[href$="/users"]:visible').first.click()
        page.wait_for_function(
            "() => document.querySelector('dialog[data-leave-dialog]').open", timeout=5000)
        shape = page.evaluate(_LEAVE_SENTENCES)
    assert shape["sentences"] == 2, shape
    assert (shape["lead"], shape["between"], shape["foot"]) == (16, 8, 40), shape


# --- the frame page: one text edge, aligned settings, one template for the Frame section ----

_FRAME_SHAPE = """() => {
  const r = e => e.getBoundingClientRect();
  const textLeft = e => { const g = document.createRange(); g.selectNodeContents(e); return Math.round(g.getBoundingClientRect().left); };
  const sections = {};
  for (const s of document.querySelectorAll('.fleet-frame .fleet-blocks > section')) {
    if (!s.getClientRects().length) { continue; }
    const label = s.querySelector('.row__label, .fleet-tile__label');
    sections[s.querySelector('.section-label').textContent.trim()] = label ? textLeft(label) : null;
  }
  const add = document.querySelector('.access-add .row__label');
  const steppers = [...document.querySelectorAll('.fleet-frame .fleet-stepper')].map(e => Math.round(r(e).left));
  const settings = [...document.querySelectorAll('.fleet-frame .fleet-tile--control:not([hidden])')].map(e => Math.round(r(e).height));
  const options = [...document.querySelectorAll('.fleet-option__button')].map(e => [Math.round(r(e).width), Math.round(r(e).right)]);
  const optionRows = [...document.querySelectorAll('.fleet-block--options .fleet-option .row__text')].map(e => getComputedStyle(e).flexDirection);
  const chip = getComputedStyle(document.querySelector('.access-add .row__chip'));
  const dots = [...document.querySelectorAll('.fleet-split .dot')].map(e => Math.round(r(e).width)).filter(w => w > 0);
  const owners = [...document.querySelectorAll('.fleet-frame-owner')].map(e => getComputedStyle(e).display);
  return {sections, add: textLeft(add), steppers, settings, options, optionRows,
          chip: [chip.width, chip.backgroundColor], dots, owners};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_frame_page_shares_one_text_edge_and_aligns_its_settings_and_actions(
        new_context, rig, theme):
    with console_page(new_context, rig.server, _frame(rig), WIDE, theme=theme, lang="fr") as page:
        shape = page.evaluate(_FRAME_SHAPE)
    edges = {shape["add"], *[v for v in shape["sections"].values() if v is not None]}
    assert len(edges) == 1, shape
    # The steppers line up; a row is as tall as its name needs (a long French name wraps).
    assert len(set(shape["steppers"])) == 1 and max(shape["settings"]) <= 80, shape
    assert len(set(width for width, _ in shape["options"])) == 1, shape
    assert len(set(right for _, right in shape["options"])) == 1, shape
    # A tool's name and its info button share a line; Calibrate keeps its state under its name.
    assert set(shape["optionRows"]) == {"column", "row"}, shape
    assert shape["chip"][0] == "14px" and shape["chip"][1] == "rgba(0, 0, 0, 0)", shape
    assert set(shape["dots"]) == {8}, shape
    assert shape["owners"] and set(shape["owners"]) == {"none"}, shape


def test_a_copyable_identifier_shows_its_copy_icon_on_hover_only(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        icon = page.locator(".fleet-ids__value .fleet-ids__copy").first
        assert icon.evaluate("e => getComputedStyle(e).opacity") == "0"
        page.locator(".fleet-ids__value").first.hover()
        page.wait_for_function(
            "() => getComputedStyle(document.querySelector('.fleet-ids__copy')).opacity === '1'",
            timeout=3000)
        assert icon.is_visible()


# --- every page without the fleet list has the same column ---------------------------------

_COLUMN = """() => {
  const head = document.querySelector('main .page-header, main .fleet-head');
  const box = head.getBoundingClientRect();
  return [Math.round(box.left), Math.round(box.right)];
}"""

COLUMN_VIEWPORTS = ({"width": 1280, "height": 900}, {"width": 1920, "height": 900})


@pytest.mark.parametrize("viewport", COLUMN_VIEWPORTS, ids=("1280", "1920"))
def test_every_console_page_without_the_fleet_list_has_the_same_column(
        new_context, rig, viewport):
    paths = ("/users", "/airlines/manage", "/audit", "/console/versions", "/fleet?view=system",
             _frame(rig) + "&view=battery", _frame(rig) + "&view=versions")
    columns = {}
    for path in paths:
        with console_page(new_context, rig.server, path, viewport) as page:
            columns[path] = page.evaluate(_COLUMN)
    assert len({tuple(column) for column in columns.values()}) == 1, columns


_BATTERY_SHAPE = """() => {
  const r = e => e.getBoundingClientRect();
  const visible = s => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length > 0);
  const box = getComputedStyle(document.querySelector('.fleet-blocks--detail .group'));
  const facts = ['.battery-volt', '.battery-status', '.battery-last'].map(
    s => Math.round(r(document.querySelector(s)).bottom));
  const labels = ['.battery-status', '.battery-volt', '.battery-last'].map(
    s => getComputedStyle(document.querySelector(s), '::before').content.replace(/"/g, ''));
  const rows = visible('.data-table--readings tbody tr').map(e => Math.round(r(e).height));
  const ages = visible('.data-table--readings tbody tr time').length;
  const ticks = [...document.querySelectorAll('.battery-chart__view:not([hidden]) svg text')]
    .map(t => t.textContent.trim()).filter(t => /\\d{2}:\\d{2}$/.test(t));
  const heads = ['.battery-chart__caption', '.battery-readings__title'].map(
    s => getComputedStyle(document.querySelector(s)).textTransform);
  return {border: box.borderTopWidth, facts, labels, rows, ages, ticks, heads,
          columns: visible('.data-table--readings thead th').length,
          figure: parseFloat(getComputedStyle(document.querySelector('.battery-gauge__value b')).fontSize),
          bar: visible('.battery-bar').length,
          pill: getComputedStyle(document.querySelector('.battery-status')).backgroundColor,
          edges: [r(document.querySelector('.battery-gauge')).left,
                  r(document.querySelector('.data-table--readings td')).left]};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_battery_page_is_flat_with_a_big_level_a_short_table_and_dated_ticks(
        new_context, rig, theme):
    with console_page(new_context, rig.server, _battery(rig), WIDE, theme=theme, lang="fr") as page:
        shape = page.evaluate(_BATTERY_SHAPE)
        assert page.locator(".battery-more label").is_visible()
        page.locator(".battery-more label").click()
        opened = page.evaluate(_BATTERY_SHAPE)
    assert shape["border"] == "0px", shape
    assert len(set(shape["facts"])) == 1, shape
    assert shape["labels"] == ["État", "Tension", "Dernier relevé"], shape
    assert shape["figure"] == 32 and shape["bar"] == 1, shape
    assert shape["columns"] == 2, shape
    assert shape["rows"] == [36] * 7 and opened["rows"] == [36] * 20, (shape, opened)
    assert shape["ages"] == 1, shape  # only the newest row keeps its age
    assert len(shape["ticks"]) == 3 and all(" " in tick for tick in shape["ticks"]), shape
    assert shape["heads"] == ["uppercase", "uppercase"], shape
    assert shape["pill"] == "rgba(0, 0, 0, 0)", shape
    assert shape["edges"][0] == shape["edges"][1], shape


_USERS_TABLE = """() => {
  const vis = e => e.getClientRects().length > 0;
  const rows = [...document.querySelectorAll('.users-table tbody .users-row')];
  const bg = rows.map(r => getComputedStyle(r.querySelector('.users-cell--seen')).backgroundColor);
  const edge = rows.map(r => getComputedStyle(r.querySelector('.users-cell--seen')).borderBottomWidth);
  const select = document.querySelector('.users-role-chip select');
  return {bg, edge,
    active: [...document.querySelectorAll('.users-pill--active')].filter(vis).length,
    invited: [...document.querySelectorAll('.users-seen-state')].filter(vis).map(e => e.innerText.trim()),
    never: [...document.querySelectorAll('.users-never')].map(e => getComputedStyle(e, '::after').content),
    selectEdge: getComputedStyle(select).borderTopColor,
    head: vis(document.querySelector('.users-col--seen')) &&
      document.querySelector('.users-col--seen').getBoundingClientRect().height <= 40};
}"""


def test_the_users_table_is_quiet_zebra_rows_with_short_words_and_a_text_role(new_context, rig):
    with console_page(new_context, rig.server, "/users", WIDE) as page:
        found = page.evaluate(_USERS_TABLE)
        # Every second row carries the zebra tint, and no row has a hairline.
        assert found["bg"][0] != found["bg"][1] and found["bg"][0::2] == [found["bg"][0]] * len(
            found["bg"][0::2]), found
        assert set(found["edge"]) == {"0px"}, found
        assert found["active"] == 0 and found["invited"] and set(found["invited"]) == {"Invited"}, found
        # Someone who never signed in shows their state (Invited) in the last sign-in column.
        assert found["selectEdge"] == "rgba(0, 0, 0, 0)" and found["head"], found
        page.locator(".users-role-chip select").first.hover()
        page.wait_for_timeout(400)
        assert page.locator(".users-role-chip select").first.evaluate(
            "e => getComputedStyle(e).borderTopColor") != "rgba(0, 0, 0, 0)"


def test_the_install_question_dialog_is_compact_and_lives_in_the_console_shell(new_context, rig):
    with console_page(new_context, rig.server, _versions(rig), WIDE) as page:
        page.locator(".update-cta button[type=submit]").first.click()
        dialog = page.locator("dialog.question-dialog[open]")
        dialog.wait_for(state="visible")
        found = dialog.evaluate("""d => { const s = getComputedStyle(d);
            const names = [...d.querySelectorAll('.modal__actions button')].map(b => b.textContent.trim());
            return {inShell: !!d.closest('.dashboard-shell--console'), width: parseFloat(s.width),
                    radius: parseFloat(s.borderTopLeftRadius), shadow: s.boxShadow,
                    title: parseFloat(getComputedStyle(d.querySelector('.modal__title')).fontSize),
                    height: d.querySelector('.modal__actions button').getBoundingClientRect().height,
                    names}; }""")
        assert found["inShell"] and abs(found["width"] - 400) <= 1, found
        assert found["title"] == 16 and abs(found["height"] - 30) <= 1, found
        assert found["names"] == ["Cancel", "Install"], found


_OTHER_FACTS = """() => {
  const vis = e => e.getClientRects().length > 0;
  const facts = [...document.querySelectorAll('[aria-labelledby="fleet-other-ids"] .row')].filter(vis);
  const action = document.querySelector('.fleet-other [aria-labelledby="fleet-other-action"] .row');
  const sections = [...document.querySelectorAll('.fleet-other .fleet-block')].filter(vis);
  return {rows: facts.map(e => e.textContent.trim().replace(/\\s+/g, ' ')),
          last: sections[sections.length - 1].getAttribute('aria-labelledby'),
          first: sections[0].getAttribute('aria-labelledby'),
          label: [...action.querySelectorAll('.row__label')].some(vis),
          button: action.querySelector('.fleet-option__button').getBoundingClientRect().height};
}"""


@pytest.mark.parametrize("which", ("retired_id", "pending_id"))
def test_a_retired_or_pending_frame_opens_on_its_one_action_and_ends_on_its_identity(
        new_context, rig, which):
    path = "/fleet?frame=%s" % getattr(rig.seed, which)
    with console_page(new_context, rig.server, path, WIDE) as page:
        found = page.evaluate(_OTHER_FACTS)
        words = (("Frame ID", "MAC address", "Label ID", "Retired on")
                 if which == "retired_id"
                 else ("Pairing ID", "MAC address", "Label ID"))
        assert len(found["rows"]) == len(words), found
        assert all(word in row for word, row in zip(words, found["rows"])), found
        assert found["first"] == "fleet-other-action" and found["last"] == "fleet-other-ids", found
        assert found["label"] and abs(found["button"] - 30) <= 1, found


@pytest.mark.parametrize("kind", ("live_id", "owned_id", "pending_id", "retired_id"))
@pytest.mark.parametrize("view", ("", "&view=battery", "&view=versions"))
def test_every_frame_page_keeps_the_section_gap_under_its_title(new_context, rig, kind, view):
    path = "/fleet?frame=%s%s" % (getattr(rig.seed, kind), view)
    with console_page(new_context, rig.server, path, WIDE) as page:
        gap = page.evaluate("""() => {
          const head = document.querySelector('.fleet-head');
          const first = [...head.parentElement.children].find(
            e => e !== head && e.getBoundingClientRect().top >= head.getBoundingClientRect().bottom - 1
              && e.getBoundingClientRect().height > 0);
          return first.getBoundingClientRect().top - head.getBoundingClientRect().bottom;
        }""")
        section = page.evaluate("getComputedStyle(document.querySelector('.dashboard-shell--console')).getPropertyValue('--console-section-gap')")
        assert abs(gap - float(section.replace("px", ""))) <= 1, (gap, section)


@pytest.mark.parametrize("viewport", (WIDE, {"width": 700, "height": 900}), ids=("wide", "700"))
def test_a_retired_frame_names_its_former_owner_once_under_its_title(new_context, rig, viewport):
    with console_page(new_context, rig.server, "/fleet?frame=%s" % rig.seed.retired_id,
                      viewport) as page:
        assert "Belonged to" in page.locator(".fleet-head__state").inner_text()
        assert page.locator("main").inner_text().count(fx.OWNER_EMAIL) == 1


# ---- Activity: search, day headings, flat rows ----

def test_the_console_activity_page_has_a_search_and_flat_rows(new_context, rig):
    with console_page(new_context, rig.server, "/audit", WIDE, lang="en") as page:
        search = page.locator("#audit-search")
        assert search.is_visible()
        chips = page.locator(".audit-toolbar .filter-bar__chips").bounding_box()
        box = search.bounding_box()
        assert box["x"] > chips["x"] + chips["width"] - 1 or box["y"] > chips["y"]
        assert page.locator(".audit-day").first.is_visible()
        assert page.locator(".audit-outcome--ok").first.is_hidden()
        assert page.locator(".audit-head__cell--outcome").is_hidden()
        row = page.locator(".audit-event").first
        assert row.evaluate("e => getComputedStyle(e.firstElementChild).borderBottomWidth") == "1px"


def test_searching_filters_the_rows_from_the_form(new_context, rig):
    with console_page(new_context, rig.server, "/audit", WIDE, lang="en") as page:
        page.fill("#audit-search", "zzz-nothing")
        page.press("#audit-search", "Enter")
        page.wait_for_url("**/audit?q=zzz-nothing")
        assert page.locator(".audit-event").count() == 0
        assert "No event matches" in page.locator("main").inner_text()


def test_below_the_console_width_the_search_stays_hidden_and_the_day_headings_show(new_context, rig):
    with console_page(new_context, rig.server, "/audit", {"width": 700, "height": 900}, lang="en") as page:
        assert page.locator("#audit-search").is_hidden()
        assert page.locator(".audit-day").first.is_visible()


def test_the_selected_activity_chip_is_centred_in_its_track(new_context, rig):
    with console_page(new_context, rig.server, "/audit", WIDE, lang="en") as page:
        track = page.locator(".filter-bar__chips").bounding_box()
        chip = page.locator(".filter-chip--current").bounding_box()
        above = chip["y"] - track["y"]
        below = track["y"] + track["height"] - (chip["y"] + chip["height"])
        assert abs(above - below) <= 1, (above, below)


def test_the_frame_page_keeps_a_coloured_dot_beside_its_status_word(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        dot = page.evaluate("""() => { const e = document.querySelector('.fleet-head__state .dot');
          const s = getComputedStyle(e);
          return [e.className.replace('dot ', ''), s.backgroundColor, Math.round(e.getBoundingClientRect().width)]; }""")
    assert dot[0] == "dot--ok" and dot[2] == 8 and dot[1] != "rgba(0, 0, 0, 0)", dot


_TIP_STATE = """() => {
  const label = [...document.querySelectorAll('#fleet-section-settings .fleet-tile__label')]
    .find(e => e.getClientRects().length);
  const tip = label.closest('.fleet-tile').querySelector('details.console-tip');
  const mark = tip.querySelector('summary svg');
  return {open: tip.open, mark: !!mark,
          shown: tip.querySelector('.console-tip__text').checkVisibility({contentVisibilityAuto: true})};
}"""


def test_a_setting_name_shows_its_description_on_hover_without_an_info_mark(new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as page:
        label = page.locator("#fleet-section-settings .fleet-tile__label:visible").first
        page.mouse.move(0, 0)
        assert page.evaluate(_TIP_STATE) == {"open": False, "mark": False, "shown": False}
        box = label.bounding_box()
        page.mouse.move(box["x"] + 4, box["y"] + box["height"] / 2)
        page.wait_for_function("() => !!document.querySelector('details.console-tip[open]')")
        # A click while it shows keeps it open; leaving the name closes it.
        page.mouse.click(box["x"] + 4, box["y"] + box["height"] / 2)
        assert page.evaluate(_TIP_STATE)["open"]
        page.mouse.move(0, 0)
        page.wait_for_function("() => !document.querySelector('details.console-tip[open]')")

