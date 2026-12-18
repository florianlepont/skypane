# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console after the owner's first review: few hairlines (a section
has one separator and its rows have none), a Fleet row that does not spell out "Online", rows
and settings that sit on one line, smaller switches, strong section headings and a compact add
chip. Every check is measured in the real page, from 960px, with the touch variants where a hit
area is involved. The phone and the personal pages are the control of the other Console files."""
import re
from datetime import datetime, timezone

import fleet_console_support as fx
import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, SUBHEADING_PX, assert_touch_target, console_page, console_rig, drawn_rects,
    resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import fleet_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
NARROW = {"width": 960, "height": 900}
THEMES = ("light", "dark")
LANGS = ("en", "fr")
SYSTEM = "/fleet?view=system"
ONLINE_WORD = {"en": "Online", "fr": "En ligne"}
NO_CONTACT_WORD = {"en": "No contact", "fr": "Sans contact"}
NO_CONTACT_REASON = {"en": r"No contact for \d+ days?$", "fr": r"Aucun contact depuis \d+ jours?$"}


def _make_live_frame_online(state_dir):
    """Check in the administrator's seeded frame (not the fixture's default one)."""
    conn = fleet_db.connect(state_dir)
    try:
        live_id = fleet_db.get_device_by_mac(conn, fx.MAC_LIVE)["id"]
    finally:
        conn.close()
    fx.make_live_online(
        state_dir, datetime.now(timezone.utc).isoformat(timespec="seconds"), device_id=live_id)


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory, extra_seed=_make_live_frame_online)


def _frame(rig, which="live_id"):
    return "/fleet?frame=" + getattr(rig.seed, which)


# --- 1. few hairlines ------------------------------------------------------------------------

# A section edge (a `section`) is a separator between sections; the rules counted here are the ones
# that could sit under a row. A rule is a one-sided edge: an element drawing a top or bottom border and no left or right one
# (a field, a card outline or a chip draws a box, not a rule). A cell stands for its row.
_RULES = """() => {
  const visible = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const seen = new Set(), found = [];
  for (const raw of document.querySelectorAll('.dashboard-shell--console *')) {
    if (!visible(raw) || raw.closest('dialog') || raw.matches('section')) { continue; }
    const e = raw.matches('td, th') ? raw.closest('tr') : raw;
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const edge = side => parseFloat(s['border' + side + 'Width']) > 0
      && s['border' + side + 'Style'] !== 'none' && !/, 0\\)$/.test(s['border' + side + 'Color']);
    if (r.width < 160 || edge('Left') || edge('Right')) { continue; }
    for (const side of ['Top', 'Bottom']) {
      const key = e.tagName + side + Math.round(r.top) + Math.round(r.left);
      if (!edge(side) || seen.has(key)) { continue; }
      seen.add(key);
      const parent = e.parentElement;
      found.push({side, y: (side === 'Top' ? r.top : r.bottom) + window.scrollY, left: r.left,
                  right: r.right, name: e.tagName.toLowerCase() + '.' + String(e.className).trim(),
                  parent: parent ? [...document.querySelectorAll('*')].indexOf(parent) : -1});
    }
  }
  return found;
}"""

RULE_PAGES = (
    ("list", "/fleet"), ("frame", None), ("system", SYSTEM), ("users", "/users"),
    ("activity", "/audit"), ("editor", "/airlines/manage"), ("versions", "/console/versions"))


def _rules(new_context, rig, name, path, viewport, theme="light"):
    path = _frame(rig) if name == "frame" else path
    with console_page(new_context, rig.server, path, viewport, theme=theme) as page:
        return page.evaluate(_RULES)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", (WIDE, NARROW), ids=("1280", "960"))
@pytest.mark.parametrize("name,path", RULE_PAGES)
def test_no_row_carries_a_rule_of_its_own(new_context, rig, name, path, viewport, theme):
    rules = _rules(new_context, rig, name, path, viewport, theme)
    by_parent = {}
    for rule in rules:
        by_parent.setdefault((rule["parent"], rule["side"]), []).append(rule["name"])
    # Two siblings may be a section's edges; three or more are a rule under every row.
    offenders = {key: names for key, names in by_parent.items() if len(names) >= 3}
    assert not offenders, offenders


@pytest.mark.parametrize("viewport", (WIDE, NARROW), ids=("1280", "960"))
@pytest.mark.parametrize("name,path", RULE_PAGES)
def test_no_two_rules_sit_close_together(new_context, rig, name, path, viewport):
    rules = _rules(new_context, rig, name, path, viewport)
    doubled = []
    for index, first in enumerate(rules):
        for second in rules[index + 1:]:
            across = min(first["right"], second["right"]) - max(first["left"], second["left"])
            if across > 40 and 0 <= abs(first["y"] - second["y"]) < 12:
                doubled.append((first["name"], second["name"], first["y"], second["y"]))
    assert not doubled, doubled


_LIST_RULES = """() => [...document.querySelectorAll('.fleet-split__list *')]
  .filter(e => e.getClientRects().length > 0)
  .flatMap(e => {
    const s = getComputedStyle(e);
    return ['Top', 'Bottom'].filter(side => parseFloat(s['border' + side + 'Width']) > 0)
      .map(side => e.className + ' ' + side);
  })"""


def test_the_fleet_list_separates_its_groups_by_room_and_no_rule(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", WIDE) as page:
        groups = page.locator(".fleet-list-group")
        # The fixture's own frame, long silent, leads in Needs attention.
        assert groups.count() == 4
        tops = groups.evaluate_all(
            "els => els.map(e => parseFloat(getComputedStyle(e).borderTopWidth))")
        assert tops == [0.0, 0.0, 0.0, 0.0], tops
        rows = page.locator(".fleet-frame-row").evaluate_all(
            "els => els.map(e => parseFloat(getComputedStyle(e).borderTopWidth)"
            " + parseFloat(getComputedStyle(e).borderBottomWidth))")
        assert rows and set(rows) == {0.0}, rows


# --- 7. section headings -------------------------------------------------------------------

_HEADINGS = """() => [...document.querySelectorAll(
    '.fleet-frame .fleet-blocks > section > .section-label, .fleet-split__list .fleet-list-group > .section-label')]
  .filter(e => e.getClientRects().length)
  .map(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const prev = e.parentElement.previousElementSibling, own = e.parentElement.getBoundingClientRect();
    const next = e.nextElementSibling ? e.nextElementSibling.getBoundingClientRect() : null;
    const edge = getComputedStyle(e.parentElement);
    return {text: e.textContent.trim(), blocks: !!e.closest('.fleet-blocks'), size: parseFloat(s.fontSize), weight: parseInt(s.fontWeight),
            upper: s.textTransform, above: r.top - own.top, edge: parseFloat(edge.borderTopWidth),
            below: next ? next.top - r.bottom : 0, hasPrev: !!prev,
            gapBefore: prev ? own.top - prev.getBoundingClientRect().bottom : 0};
  })"""


@pytest.mark.parametrize("theme", THEMES)
def test_a_section_heading_is_the_strong_voice_with_room_above_and_no_rule(
        new_context, rig, theme):
    with console_page(new_context, rig.server, _frame(rig), WIDE, theme=theme) as page:
        headings = page.evaluate(_HEADINGS)
        names = [h["text"] for h in headings]
        assert {"State", "Settings", "Access"} <= set(names), names
        for heading in headings:
            assert heading["weight"] >= 700 and heading["upper"] == "uppercase", heading
            assert heading["size"] == SUBHEADING_PX and heading["size"] > 12, heading
            assert heading["below"] <= 18, heading
        # Each heading of the frame page after the first has no rule on its section and at least
        # 32px of space between the previous section's last row and the heading itself (the exact
        # gap is checked in test_browser_console_feedback2).
        later = [h for h in headings if h["blocks"] and h["hasPrev"]]
        assert later, headings
        for heading in later:
            assert heading["edge"] == 0.0, heading
            assert heading["above"] + heading["gapBefore"] >= 32, heading


# --- 3. "Online" is not spelled out in a Fleet row -----------------------------------------

_ROW_STATE = """frameId => {
  const row = [...document.querySelectorAll('.fleet-frame-row')]
    .find(r => r.querySelector('a.row__main').getAttribute('href').includes(frameId));
  const state = row.querySelector('.fleet-frame-state');
  const r = state ? state.getBoundingClientRect() : null;
  const s = state ? getComputedStyle(state) : null;
  return {present: !!state, text: state ? state.textContent.trim() : '',
          width: r ? r.width : -1, height: r ? r.height : -1,
          display: s ? s.display : '', visibility: s ? s.visibility : '',
          hidden: state ? !!state.closest('[aria-hidden="true"], [hidden]') : false,
          detail: row.querySelector('.row__detail').textContent.trim(),
          name: row.querySelector('a.row__main').getAttribute('href')};
}"""


@pytest.mark.parametrize("lang", LANGS)
def test_an_online_row_does_not_show_the_word_online_but_keeps_it_for_assistive_technology(
        new_context, rig, lang):
    word = ONLINE_WORD[lang]
    with console_page(new_context, rig.server, "/fleet", WIDE, lang=lang) as page:
        found = page.evaluate(_ROW_STATE, rig.seed.live_id)
        assert found["present"] and found["text"].startswith(word), found
        # Clipped to a pixel, as visually hidden text is: nothing is drawn, nothing is removed.
        assert found["width"] <= 1 and found["height"] <= 1, found
        assert found["display"] != "none" and found["visibility"] == "visible", found
        assert not found["hidden"], found
        assert found["detail"].startswith(word), found
        # The accessible name of the row still says it, besides the dot's own name.
        link = page.locator(".fleet-frame-row a.row__main[href*='%s']" % rig.seed.live_id)
        assert re.search(word, link.evaluate("e => e.textContent"))
        # The owner that follows the clipped word is still drawn.
        assert link.locator(".row__detail").evaluate("e => e.getBoundingClientRect().width") > 40


@pytest.mark.parametrize("lang", LANGS)
def test_a_row_that_is_not_online_keeps_its_status_words(new_context, rig, lang):
    with console_page(new_context, rig.server, "/fleet", WIDE, lang=lang) as page:
        # The fixture's own frame was last seen long ago: its dot says No contact and its
        # visible caption is its reason in the Needs attention group.
        quiet = page.locator(".fleet-frame-row a.row__main", has_text=NO_CONTACT_WORD[lang]).first
        frame_id = quiet.get_attribute("href").split("frame=", 1)[1]
        found = page.evaluate(_ROW_STATE, frame_id)
        assert found["present"] and re.search(NO_CONTACT_REASON[lang], found["text"]), found
        assert found["width"] > 20 and found["height"] > 8, found
        for label in (fx.MAC_PENDING, fx.MAC_RETIRED):
            row = page.locator(".fleet-frame-row", has_text=label)
            if row.count():
                assert row.locator(".row__detail").evaluate(
                    "e => e.getBoundingClientRect().width") > 40, label


# --- 4. one line ---------------------------------------------------------------------------

_ROW_LINES = """() => [...document.querySelectorAll('.fleet-frame-row')].map(row => {
  const box = s => { const e = row.querySelector(s); if (!e) { return null; }
    const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, w: r.width}; };
  const detail = row.querySelector('.row__detail');
  return {label: row.querySelector('.row__label').textContent.trim(), name: box('.row__label'),
          detail: box('.row__detail'), value: box('.row__value'),
          attention: row.classList.contains('fleet-frame-row--attention'),
          clipped: detail ? detail.scrollWidth - detail.clientWidth : 0,
          height: row.getBoundingClientRect().height};
})"""


@pytest.mark.parametrize("lang", LANGS)
def test_a_fleet_row_keeps_its_name_detail_and_last_seen_on_one_line_without_an_ellipsis(
        new_context, rig, lang):
    with console_page(new_context, rig.server, _frame(rig), WIDE, lang=lang) as page:
        rows = page.evaluate(_ROW_LINES)
        # The fixture's default frame (a throwaway owner's long address) is not one of the seeded
        # four: long silent, it sits in Needs attention, where a row shows its reason under the
        # name and no owner, so it is checked too.
        assert len([row for row in rows if not row["attention"]]) == 4
        for row in rows:
            parts = [row[k] for k in ("name", "detail", "value") if row[k] and row[k]["bottom"] > row[k]["top"]]
            first = parts[0]
            if row["attention"]:
                assert row["detail"]["top"] >= row["name"]["bottom"] - 1, row
            else:
                for part in parts[1:]:
                    assert abs(part["top"] - first["top"]) <= 6 and part["top"] < first["bottom"], row
                assert row["height"] < 44, row
            assert row["clipped"] <= 0, row


_WAKE_LINE = """() => {
  const box = s => { const e = document.querySelector(s); const r = e.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
  return {stepper: box('[data-minutes-control] .fleet-stepper'), tile: box('[data-minutes-control]'),
          page: document.documentElement.scrollWidth, view: window.innerWidth};
}"""


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("viewport", (WIDE, NARROW), ids=("1280", "960"))
def test_the_wake_interval_stepper_sits_in_its_row_without_overflow(
        new_context, rig, viewport, lang):
    with console_page(new_context, rig.server, _frame(rig), viewport, lang=lang) as page:
        found = page.evaluate(_WAKE_LINE)
        stepper, tile = found["stepper"], found["tile"]
        assert tile["left"] <= stepper["left"] and stepper["right"] <= tile["right"] + 0.5, found
        assert stepper["top"] >= tile["top"] - 0.5 and stepper["bottom"] <= tile["bottom"] + 0.5, found
        assert found["page"] <= found["view"], found


# --- 6. smaller switches -------------------------------------------------------------------

_SWITCH = """el => {
  const track = el.querySelector('.switch__track'), thumb = el.querySelector('.switch__thumb');
  const t = track.getBoundingClientRect(), h = thumb.getBoundingClientRect();
  const s = getComputedStyle(track);
  return {track: [t.width, t.height], thumb: [h.width, h.height], bg: s.backgroundColor,
          checked: el.getAttribute('aria-checked'), off: h.left - t.left, on: t.right - h.right};
}"""

SWITCH_PAGES = (("frame", None, ".fleet-frame .switch"),
                ("versions", "/fleet?frame={live}&view=versions", ".fleet-versions .switch"))


def _luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _rgb(text):
    return tuple(int(v) for v in re.findall(r"\d+", text)[:3])


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name,path,selector", SWITCH_PAGES)
def test_a_console_switch_is_drawn_32_by_18_with_a_14px_thumb_and_a_visible_track(
        new_context, rig, name, path, selector, theme):
    path = _frame(rig) if path is None else path.replace("{live}", rig.seed.live_id)
    with console_page(new_context, rig.server, path, WIDE, theme=theme) as page:
        switches = page.locator(selector)
        assert switches.count() >= 1, selector
        page_bg = _rgb(resolve_in_scope(
            page, [{"kind": "color", "token": "--console-page", "expected": "red"}])[0]["actual"])
        for index in range(switches.count()):
            found = switches.nth(index).evaluate(_SWITCH)
            assert [round(v) for v in found["track"]] == [32, 18], found
            assert [round(v) for v in found["thumb"]] == [14, 14], found
            # The thumb sits flush in its track on the side of the state (a 2px margin).
            side = found["on"] if found["checked"] == "true" else found["off"]
            assert abs(side - 2) <= 1.5, found
            # A track is a graphical object: 3:1 against the page in both states.
            assert _contrast(_rgb(found["bg"]), page_bg) >= 3, (found, theme)


@pytest.mark.parametrize("name,path,selector", SWITCH_PAGES)
def test_a_console_switch_keeps_a_44px_hit_area_under_touch_and_the_same_drawing(
        new_context, rig, name, path, selector):
    path = _frame(rig) if path is None else path.replace("{live}", rig.seed.live_id)
    with console_page(new_context, rig.server, path, WIDE) as fine:
        fine_rects = drawn_rects(fine, selector + " .switch__track")
    with console_page(new_context, rig.server, path, WIDE, coarse=True) as coarse:
        assert drawn_rects(coarse, selector + " .switch__track") == fine_rects
        found = assert_touch_target(coarse, coarse.locator(selector).first, stacked=True)
        assert found["area"]["height"] >= 44 - 0.5


# --- 8. the add chip -----------------------------------------------------------------------

_CHIPS = """() => [...document.querySelectorAll('.dashboard-shell--console main .row__chip')]
  .filter(e => e.getClientRects().length > 0)
  .map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    const svg = e.querySelector('svg'), i = svg ? svg.getBoundingClientRect() : null;
    return {cls: e.className, plain: !!e.closest('.access-add'), w: r.width, h: r.height,
            radius: parseFloat(s.borderTopLeftRadius),
            icon: i ? i.width : 0, row: e.closest('li, a').getBoundingClientRect().height}; })"""

CHIP_ROUTES = ("frame", "/users", "/fleet", SYSTEM, "/console/versions", "/audit")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("route", CHIP_ROUTES)
def test_every_add_chip_of_a_console_page_is_compact(new_context, rig, route, theme):
    path = _frame(rig) if route == "frame" else route
    with console_page(new_context, rig.server, path, WIDE, theme=theme) as page:
        chips = page.evaluate(_CHIPS)
        if route == "frame":
            assert len(chips) >= 1, "the Add a co-manager chip is missing"
        for chip in chips:
            if chip["plain"]:
                # The add row of the Access section is a plain 14px plus in the icon column.
                assert chip["w"] == chip["h"] == 14 and chip["radius"] == 0, chip
                continue
            assert abs(chip["w"] - CONTROL_PX) <= 0.5 and abs(chip["h"] - CONTROL_PX) <= 0.5, chip
            assert chip["radius"] <= 6 and 0 < chip["icon"] < CONTROL_PX, chip


def test_the_add_chip_draws_the_same_under_touch_and_its_row_keeps_a_44px_hit_area(
        new_context, rig):
    with console_page(new_context, rig.server, _frame(rig), WIDE) as fine:
        fine_chip = drawn_rects(fine, ".access-add .row__chip")
    assert len(fine_chip) == 1
    with console_page(new_context, rig.server, _frame(rig), WIDE, coarse=True) as coarse:
        assert drawn_rects(coarse, ".access-add .row__chip") == fine_chip
        assert_touch_target(coarse, coarse.locator(".access-add a.row__main"), stacked=True)

