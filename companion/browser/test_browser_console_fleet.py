# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Fleet page in the Console from 960px: the "Fleet" back link on a
frame screen between 960 and 1199px (in place of the phone's chips), the flat list and its
list column, the frame's sections as hairline key-value rows with 14px icons, the pending
screen's ready-to-pair row, the docked bar beside the list, and the same drawing under a touch
pointer with invisible 44px hit areas. The phone and the 1200px layout are measured as the
control."""
from datetime import datetime, timedelta, timezone

import diag_seed
import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, LIST_PX, ROW_PX, SIDEBAR_PX, SUBHEADING_PX, TITLE_PX, ConsoleRig,
    assert_same_drawing, assert_touch_target, console_page, drawn_rects, px, resolve_in_scope,
    seed_console)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP
from server import device_dirs

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
MID = {"width": 1000, "height": 800}
PHONE = {"width": 390, "height": 844}
THEMES = ("light", "dark")
SCREENS = ("live_id", "pending_id", "retired_id")
FLEET_NAME = {"en": "Fleet", "fr": "Flotte"}
MAIN = ".fleet-split__main"


def _seed_reported_diagnostics(state_dir, device_id):
    """The seeded administrator's frame reports a crash, so its Diagnostics section shows
    every row kind."""
    moment = datetime.now(timezone.utc) - timedelta(hours=2)
    diag_seed.seed_report(
        device_dirs.resolve_state_dir(state_dir, device_dirs.state_path_for(device_id)),
        moment.strftime("%Y-%m-%dT%H:%M:%S+00:00"), diag_seed.CRASH_HEADER, battery_mv=3811)


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    seeds = []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))
        _seed_reported_diagnostics(state_dir, seeds[0].live_id)

    server = module_app_server_factory(seed=seed, fake_providers=True)
    return ConsoleRig(server, seeds[0])


def _frame_path(rig, which):
    return "/fleet?frame=" + getattr(rig.seed, which)


_ABOVE_THE_LINK = """sel => {
  const main = document.querySelector(sel);
  const link = main.querySelector('.console-back');
  const top = link.getBoundingClientRect().top;
  return [...main.querySelectorAll('*')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !link.contains(e) && !e.contains(link)
      && !e.closest('dialog') && r.top < top - 0.5;
  }).map(e => e.tagName.toLowerCase() + '.' + e.className);
}"""


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("which", SCREENS)
def test_between_960_and_1199px_a_frame_screen_opens_with_a_fleet_back_link(
        new_context, rig, which, theme, lang):
    with console_page(
            new_context, rig.server, _frame_path(rig, which), MID, theme=theme, lang=lang) as page:
        link = page.locator(MAIN).get_by_role("link", name=FLEET_NAME[lang], exact=True)
        assert link.count() == 1
        assert link.is_visible()
        assert page.evaluate(_ABOVE_THE_LINK, MAIN) == []
        assert not page.locator(MAIN + " .fleet-switch").is_visible()


@pytest.mark.parametrize("which", SCREENS)
def test_the_back_link_leads_to_the_list_screen(new_context, rig, which):
    with console_page(new_context, rig.server, _frame_path(rig, which), MID) as page:
        page.locator(MAIN).get_by_role("link", name="Fleet", exact=True).click()
        page.wait_for_url("**/fleet")
        assert page.locator(".fleet-split").get_attribute("data-fleet-mode") == "list"
        assert page.locator(".fleet-split__list").is_visible()
        assert not page.locator(MAIN).is_visible()


@pytest.mark.parametrize("viewport", (WIDE, PHONE), ids=("1280", "390"))
@pytest.mark.parametrize("which", SCREENS)
def test_at_1200px_and_on_a_phone_there_is_no_back_link_and_no_box(
        new_context, rig, which, viewport):
    with console_page(new_context, rig.server, _frame_path(rig, which), viewport) as page:
        link = page.locator(MAIN + " .console-back")
        assert link.count() == 1
        assert not link.is_visible()
        assert link.bounding_box() is None
        assert page.locator(MAIN).get_by_role("link", name="Fleet", exact=True).count() == 0


@pytest.mark.parametrize("which", SCREENS)
def test_on_a_phone_the_frame_chips_are_still_shown(new_context, rig, which):
    with console_page(new_context, rig.server, _frame_path(rig, which), PHONE) as page:
        chips = page.locator(MAIN + " .fleet-switch")
        assert chips.count() == 1 and chips.is_visible()


def test_the_list_screen_has_no_back_link_at_any_width(new_context, rig):
    for viewport in (MID, WIDE, PHONE):
        with console_page(new_context, rig.server, "/fleet", viewport) as page:
            assert page.locator(".console-back").count() == 0


# --- the list -----------------------------------------------------------------------------

_LIST_FACTS = """() => {
  const css = (e, p) => getComputedStyle(e)[p];
  const rows = [...document.querySelectorAll('.fleet-frame-row')].map(r => ({
    height: r.getBoundingClientRect().height,
    attention: r.classList.contains('fleet-frame-row--attention'),
    label: r.querySelector('.row__label').textContent}));
  const labels = [...document.querySelectorAll('.fleet-list-group > .section-label')].map(e => ({
    size: css(e, 'fontSize'), weight: css(e, 'fontWeight'), transform: css(e, 'textTransform'),
    tracking: parseFloat(css(e, 'letterSpacing')), colour: css(e, 'color')}));
  const groups = [...document.querySelectorAll('.fleet-list-group')].map(g => ({
    width: css(g, 'borderTopWidth'), style: css(g, 'borderTopStyle'), colour: css(g, 'borderTopColor')}));
  return {rows, labels, groups, text: css(document.querySelector('main'), 'color')};
}"""


def _token_colour(page, token):
    probe = {"kind": "color", "token": token, "expected": "#000000"}
    result = resolve_in_scope(page, [probe])[0]
    assert result["problem"] is None, probe
    return result["actual"]


@pytest.mark.parametrize("theme", THEMES)
def test_the_list_screen_alone_shows_row_height_rows_and_strong_group_labels(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", MID, theme=theme) as page:
        assert page.locator(".fleet-split__list").is_visible()
        assert not page.locator(MAIN).is_visible()
        facts = page.evaluate(_LIST_FACTS)
        # The server's default frame, the administrator's, the owned and the retired one.
        assert len(facts["rows"]) == 5
        # A row is one row high; a frame that needs attention takes two lines for its reason.
        assert all(abs(row["height"] - ROW_PX) <= 1 for row in facts["rows"]
                   if not row["attention"]), facts["rows"]
        assert all(row["height"] > ROW_PX + 1 for row in facts["rows"] if row["attention"])
        # The administrator's frame reported a crash, so Needs attention leads Live, Waiting
        # and Retired.
        assert len(facts["labels"]) == 4 and len(facts["groups"]) == 4
        for label in facts["labels"]:
            assert (label["size"], label["weight"], label["transform"]) == (px(SUBHEADING_PX), "700", "uppercase")
            assert label["tracking"] > 0
            assert label["colour"] == facts["text"], label
        for group in facts["groups"]:
            assert group["width"] == "0px", group  # a group has no rule above its label


_REASON_BOXES = """() => {
  const row = document.querySelector('.fleet-frame-row--attention');
  const box = s => { const r = row.querySelector(s).getBoundingClientRect();
    return {top: r.top, bottom: r.bottom}; };
  const detail = row.querySelector('.row__detail');
  return {name: box('.row__label'), reason: box('.fleet-frame-state'),
          cut: detail.scrollWidth > detail.clientWidth + 1};
}"""


def test_an_attention_reason_sits_whole_under_the_name_at_every_width(new_context, rig):
    for viewport in (PHONE, MID, WIDE):
        with console_page(new_context, rig.server, "/fleet", viewport) as page:
            boxes = page.evaluate(_REASON_BOXES)
            assert boxes["reason"]["top"] >= boxes["name"]["bottom"] - 1, (viewport, boxes)
            assert boxes["cut"] is False, (viewport, boxes)


_WAITING_STATES = """() => [...document.querySelectorAll('.fleet-frame-row')]
  .filter(r => !r.classList.contains('fleet-frame-row--attention'))
  .map(r => r.querySelector('.row__detail'))
  .filter(d => d && d.textContent.trim() && d.getClientRects().length)
  .map(d => ({text: d.textContent.trim(), cut: d.scrollWidth > d.clientWidth + 1}))"""


def test_a_phone_shows_every_frame_state_whole(new_context, rig):
    with console_page(new_context, rig.server, "/fleet", PHONE, lang="fr") as page:
        states = page.evaluate(_WAITING_STATES)
        assert states, "the waiting and retired frames say their state"
        assert [s for s in states if s["cut"]] == [], states


@pytest.mark.parametrize("theme", THEMES)
def test_the_selected_row_has_the_tint_and_semi_bold_text(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), WIDE, theme=theme) as page:
        row = page.locator(".fleet-frame-row.is-selected")
        assert row.count() == 1
        main = row.locator(".row__main")
        assert main.evaluate("e => getComputedStyle(e).backgroundColor") == _token_colour(
            page, "--console-tint")
        assert row.locator(".row__label").evaluate("e => getComputedStyle(e).fontWeight") == "600"
        other = page.locator(".fleet-frame-row:not(.is-selected) .row__label").first
        assert other.evaluate("e => getComputedStyle(e).fontWeight") == "400"


_COLUMN = """() => {
  const list = document.querySelector('.fleet-split__list');
  const s = getComputedStyle(list);
  const r = list.getBoundingClientRect();
  const main = document.querySelector('.fleet-split__main').getBoundingClientRect();
  return {width: r.width, left: r.left, radius: s.borderTopLeftRadius, shadow: s.boxShadow,
          blur: s.backdropFilter, right: [s.borderRightWidth, s.borderRightStyle, s.borderRightColor],
          mainLeft: main.left, height: r.height, vh: window.innerHeight};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_from_1200px_the_list_is_a_flat_column_beside_the_frame(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), WIDE, theme=theme) as page:
        column = page.evaluate(_COLUMN)
        assert abs(column["width"] - LIST_PX) <= 0.5, column
        assert column["left"] == SIDEBAR_PX, column
        assert column["radius"] == "0px" and column["shadow"] == "none", column
        assert column["blur"] in ("none", ""), column
        assert column["right"] == ["1px", "solid", _token_colour(page, "--console-line")], column
        assert column["mainLeft"] >= SIDEBAR_PX + LIST_PX - 0.5, column
        assert abs(column["height"] - column["vh"]) <= 0.5, column
        assert not page.locator(MAIN + " .console-back").is_visible()


# --- the frame's sections -------------------------------------------------------------------

_FLATNESS = """() => {
  const page = getComputedStyle(document.documentElement).backgroundColor;
  const round = e => e.matches('.banner__pill, .switch__thumb, .dot, .console-tip__button, .console-tip__text');
  const seen = [...document.querySelectorAll('.fleet-blocks, .fleet-blocks *')].filter(
    e => e.getClientRects().length > 0 && !e.closest('dialog'));
  const shadows = [], radii = [], fills = [];
  const clear = c => c === 'rgba(0, 0, 0, 0)' || c === 'transparent' || c === page;
  for (const e of seen) {
    const s = getComputedStyle(e);
    const name = e.tagName.toLowerCase() + '.' + String(e.className).trim();
    if (s.boxShadow !== 'none') { shadows.push(name); }
    if (!round(e) && ['borderTopLeftRadius', 'borderTopRightRadius', 'borderBottomLeftRadius',
        'borderBottomRightRadius'].some(k => parseFloat(s[k]) > 6)) { radii.push(name); }
    if (e.matches('.fleet-tile, .group, .fleet-tiles, .fleet-block, .fleet-group__item')
        && !clear(s.backgroundColor)) { fills.push(name + ' ' + s.backgroundColor); }
  }
  return {shadows, radii, fills, count: seen.length};
}"""

_SEPARATORS = """() => [...document.querySelectorAll(
  '.fleet-blocks .group > li + li, .fleet-blocks .fleet-tiles--rows > li + li')].map(e => {
  const s = getComputedStyle(e);
  return [s.borderTopWidth, s.borderTopStyle, s.borderTopColor];
})"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_frame_sections_are_flat_rows_with_no_rule_between_them(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE, theme=theme) as page:
        flat = page.evaluate(_FLATNESS)
        assert flat["count"] > 40, flat
        assert flat["shadows"] == [] and flat["radii"] == [] and flat["fills"] == [], flat
        separators = page.evaluate(_SEPARATORS)
        assert separators, "no consecutive rows"
        assert all(sep[0] == "0px" for sep in separators), separators


_ROW_ICONS = """() => {
  const rows = {
    state: '#fleet-section-state .fleet-tile',
    settings: '.fleet-block--settings .fleet-tile',
    access: '.fleet-block--access .access-person',
    diagnostics: '.fleet-block--diag .group > li'};
  const out = {};
  for (const [key, sel] of Object.entries(rows)) {
    out[key] = [...document.querySelectorAll(sel)]
      .filter(row => row.getClientRects().length > 0).map(row => {
      const icon = row.querySelector('.fleet-tile__icon svg, .console-row-icon svg');
      const box = icon && icon.getBoundingClientRect();
      const label = row.querySelector('.fleet-tile__label, .row__label');
      return {icon: !!icon, width: box && box.width, height: box && box.height,
              hidden: !!icon && !!icon.closest('[aria-hidden="true"]'),
              before: !!icon && !!label && (icon.compareDocumentPosition(label)
                & Node.DOCUMENT_POSITION_FOLLOWING) !== 0};
    });
  }
  return out;
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_every_key_value_row_has_a_14px_decorative_icon_before_its_label(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), WIDE, theme=theme) as page:
        rows = page.evaluate(_ROW_ICONS)
        for section, entries in rows.items():
            assert entries, section
            for entry in entries:
                assert entry["icon"] and entry["hidden"] and entry["before"], (section, entry)
                assert abs(entry["width"] - 14) <= 0.5 and abs(entry["height"] - 14) <= 0.5, (
                    section, entry)
        assert len(rows["diagnostics"]) >= 6, "the reported diagnostics rows are not all shown"


_ACTION_ICONS = """() => [
  ['.fleet-block--options .fleet-option', '.fleet-block--options .fleet-option'],
  ['a.row-action', 'a.row-action'], ['.fleet-option__button', '.fleet-option__button']].map(
  ([sel, scope]) => {
    const el = document.querySelector(sel);
    const area = el && document.querySelector(scope);
    const icons = area ? [...area.querySelectorAll('svg, .console-row-icon, .row__chip')] : [];
    return {sel, found: !!el, visibleIcons: icons.filter(e => e.getClientRects().length > 0).length};
  })"""


def test_action_rows_have_no_icon(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE) as page:
        for fact in page.evaluate(_ACTION_ICONS):
            assert fact["found"], fact
            assert fact["visibleIcons"] == 0, fact


def test_the_add_row_keeps_its_plus_chip(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE) as page:
        chip = page.locator(".fleet-frame .access-add .row__chip")
        assert chip.count() == 1 and chip.is_visible()


@pytest.mark.parametrize("which", ("live_id", "owned_id"))
def test_the_icons_add_nothing_to_the_accessibility_tree(new_context, rig, which):
    snapshots = {}
    for name, viewport in (("wide", WIDE), ("phone", PHONE)):
        with console_page(new_context, rig.server, _frame_path(rig, which), viewport) as page:
            for section in (".fleet-block--access", ".fleet-block--diag"):
                snapshots[(name, section)] = page.locator(section).aria_snapshot()
    for section in (".fleet-block--access", ".fleet-block--diag"):
        if section == ".fleet-block--diag" and snapshots[("phone", section)] == "":
            # The page leaves out a Diagnostics block that has nothing to report, at every width.
            assert snapshots[("wide", section)] == ""
            continue
        assert snapshots[("wide", section)] == snapshots[("phone", section)], section


_STATE_WORDS = """() => [...document.querySelectorAll('.fleet-tiles--rows .fleet-tile[data-state]')]
  .filter(t => ['warn', 'error'].includes(t.dataset.state)).map(t => ({
    state: t.dataset.state,
    value: (t.querySelector('.fleet-tile__value') || {textContent: ''}).textContent.trim(),
    word: (t.querySelector('.fleet-tile__icon .visually-hidden') || {textContent: ''}).textContent.trim()}))"""


@pytest.mark.parametrize("theme", THEMES)
def test_a_state_is_never_shown_by_colour_alone(new_context, rig, theme):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), WIDE, theme=theme) as page:
        facts = page.evaluate(_STATE_WORDS)
        assert facts, "no warning row to check"
        for fact in facts:
            assert fact["value"] and fact["word"], fact
        dot = page.locator(".fleet-tile[data-state] > .fleet-tile__value").first.evaluate(
            "e => { const s = getComputedStyle(e, '::before'); return [s.width, s.height, s.borderRadius]; }")
        assert dot[0] == "6px" and dot[1] == "6px", dot


# --- the pending and the retired screens ---------------------------------------------------

_PENDING = """() => {
  const head = document.querySelector('.fleet-head').getBoundingClientRect();
  const panel = document.querySelector('.fleet-other');
  const pb = panel.getBoundingClientRect();
  const panelStyle = getComputedStyle(panel);
  const action = document.querySelector('.fleet-other .fleet-option--main .fleet-option__button');
  return {belowHead: pb.top >= head.bottom - 0.5, text: panel.textContent,
          bars: document.querySelectorAll('.console-wizard__progress, .console-wizard__steps').length,
          shadow: panelStyle.boxShadow, radius: parseFloat(panelStyle.borderTopLeftRadius),
          action: action && {height: action.getBoundingClientRect().height, name: action.textContent.trim()},
          icons: document.querySelectorAll('.fleet-other .console-row-icon').length};
}"""


@pytest.mark.parametrize("viewport", (MID, WIDE), ids=("1000", "1280"))
@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("theme", THEMES)
def test_the_pending_screen_opens_on_a_pair_row_with_no_step_bar(
        new_context, rig, theme, lang, viewport):
    with console_page(
            new_context, rig.server, _frame_path(rig, "pending_id"), viewport, theme=theme,
            lang=lang) as page:
        facts = page.evaluate(_PENDING)
        assert facts["belowHead"] and facts["bars"] == 0, facts
        ready = {"en": "Choose its hardware and its owner.",
                 "fr": "Choisir son matériel et son propriétaire."}[lang]
        assert ready in facts["text"]
        assert "Step 3" not in page.inner_text("main") and "Étape" not in page.inner_text("main")
        assert facts["shadow"] == "none" and facts["radius"] <= 6
        pair = {"en": "Pair frame", "fr": "Associer le cadre"}[lang]
        assert facts["action"]["name"] == pair and abs(facts["action"]["height"] - CONTROL_PX) <= 1
        assert facts["icons"] == 0


_RETIRED = """() => {
  const row = document.querySelector('.fleet-other [aria-labelledby="fleet-other-action"] .group > li');
  const button = document.querySelector('.fleet-other .fleet-option--main .fleet-option__button');
  const title = document.querySelector('.fleet-head__title');
  return {title: getComputedStyle(title).fontSize, row: row.getBoundingClientRect().height,
          button: button.getBoundingClientRect().height, name: button.textContent.trim(),
          icons: document.querySelectorAll('.fleet-other .console-row-icon').length,
          rows: document.querySelectorAll('.fleet-other [aria-labelledby="fleet-other-action"] .group > li').length};
}"""


@pytest.mark.parametrize("viewport", (MID, WIDE), ids=("1000", "1280"))
def test_the_retired_screen_is_a_flat_row_with_a_compact_action(new_context, rig, viewport):
    with console_page(new_context, rig.server, _frame_path(rig, "retired_id"), viewport) as page:
        facts = page.evaluate(_RETIRED)
        assert facts["title"] == px(TITLE_PX) and facts["rows"] == 1
        assert facts["row"] >= ROW_PX - 1 and abs(facts["button"] - CONTROL_PX) <= 1, facts
        assert facts["name"] == "Re-activate" and facts["icons"] == 0


# --- the unsaved-changes bar ----------------------------------------------------------------


def test_the_docked_bar_starts_beside_the_list_and_casts_no_shadow(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), WIDE) as page:
        page.locator("#wake-interval-m").fill("7")
        page.locator("#wake-interval-m").dispatch_event("input")
        bar = page.locator(".dirty-bar")
        bar.wait_for(state="visible")
        box = bar.bounding_box()
        assert box["x"] >= SIDEBAR_PX + LIST_PX - 0.5, box
        assert bar.evaluate("e => getComputedStyle(e).boxShadow") == "none"


# --- touch: the same drawing and invisible 44px hit areas ----------------------------------

DRAWN = (
    ".fleet-frame-row", ".fleet-tiles--rows .fleet-tile", ".fleet-block--access .row",
    ".fleet-block--diag .row", ".fleet-icon-button", ".fleet-step", ".fleet-prepare-button")


@pytest.mark.parametrize("which", ("live_id", "owned_id"))
def test_touch_draws_the_same_rows_and_controls_as_a_mouse(new_context, rig, which):
    path = _frame_path(rig, which)
    with console_page(new_context, rig.server, path, WIDE) as page:
        fine = {selector: drawn_rects(page, selector) for selector in DRAWN}
    with console_page(new_context, rig.server, path, WIDE, coarse=True) as page:
        coarse = {selector: drawn_rects(page, selector) for selector in DRAWN}
    assert any(fine.values()), "nothing was drawn"
    for selector in DRAWN:
        if fine[selector] or coarse[selector]:
            assert_same_drawing(fine[selector], coarse[selector])


def test_touch_keeps_a_44px_hit_area_on_the_fleet_controls(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE, coarse=True) as page:
        assert_touch_target(page, page.locator(".fleet-frame-row .row__main").nth(1), stacked=True)
        assert_touch_target(page, page.locator(".fleet-icon-button").first)
        assert_touch_target(page, page.locator(".fleet-step").first, stacked=True)
        assert_touch_target(page, page.locator(".fleet-prepare-button"), stacked=True)
        assert_touch_target(page, page.locator("a.row-action").first, stacked=True)
        for index in range(6):
            assert_touch_target(
                page, page.locator(".fleet-option__button").nth(index), stacked=True)
        assert_touch_target(page, page.locator(".fleet-tiles--rows a.fleet-tile").first, stacked=True)


def test_every_frame_option_button_is_a_secondary_outline_button(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE) as page:
        buttons = page.locator(".fleet-option__button")
        assert buttons.count() == 6
        for index in range(6):
            fill = buttons.nth(index).evaluate("el => getComputedStyle(el).backgroundColor")
            assert fill == "rgba(0, 0, 0, 0)", index


_STACK_CONTROLS = """() => {
  const stacks = ['.fleet-list__head', '.fleet-list__body', '.fleet-frame .fleet-blocks'];
  const sel = 'a[href], button, select, input:not([type=hidden]):not([type=radio])';
  const out = [];
  for (const stack of stacks) {
    const root = document.querySelector(stack);
    root.querySelectorAll(sel).forEach((el, i) => {
      if (el.closest('dialog') || el.closest('.visually-hidden') || !el.checkVisibility()) { return; }
      el.setAttribute('data-probe', stack + '#' + i);
      out.push(stack + '#' + i);
    });
  }
  return out;
}"""


def test_touch_keeps_a_44px_hit_area_on_every_control_of_the_fleet_stacks(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "owned_id"), WIDE, coarse=True) as page:
        probes = page.evaluate(_STACK_CONTROLS)
        assert len(probes) >= 15, probes
        for probe in probes:
            assert_touch_target(page, page.locator('[data-probe="%s"]' % probe), stacked=True)


def test_touch_keeps_a_44px_hit_area_on_the_pair_action(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "pending_id"), WIDE, coarse=True) as page:
        assert_touch_target(page, page.locator(".fleet-other .fleet-option--main .fleet-option__button"), stacked=True)


def test_touch_keeps_a_44px_hit_area_on_the_back_link(new_context, rig):
    with console_page(new_context, rig.server, _frame_path(rig, "live_id"), MID, coarse=True) as page:
        assert_touch_target(page, page.locator(".console-back"))
