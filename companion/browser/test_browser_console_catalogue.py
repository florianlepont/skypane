# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console components page: every sample shows the Console look at
1280px in Light and Dark, the four-state wizard moves between its states with Back and
Continue and posts nothing, a phone keeps the plain layout, and French fits."""
import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, ROW_PX, TABLE_ROW_PX, TEXT_PX, console_page, console_rig, px, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

PATH = "/components/console"
THEMES = ("light", "dark")
PHONE = {"width": 390, "height": 844}
STATES = (1, 2, 3, 4)

_VISIBLE = "e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'"


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _page(new_context, rig, viewport=VIEWPORT_DESKTOP, theme="light", **kwargs):
    return console_page(new_context, rig.server, PATH, viewport, theme=theme, **kwargs)


def _colours(page):
    """The accent and the hairline as the browser serialises them."""
    checks = [{"kind": "color", "token": "--color-accent", "expected": "#000000"},
              {"kind": "color", "token": "--console-line", "expected": "#000000"}]
    found = resolve_in_scope(page, checks)
    return found[0]["actual"], found[1]["actual"]


_WIZARD_FACTS = """id => {
  const state = document.getElementById(id);
  const visible = %s;
  const box = e => { const r = e.getBoundingClientRect(); return {w: r.width, h: r.height}; };
  return {
    progress: visible(state.querySelector('.console-wizard__progress')),
    count: visible(state.querySelector('.console-wizard__count')),
    panels: [...state.querySelectorAll('.console-wizard__panel')].filter(visible).length,
    bars: [...state.querySelectorAll('.console-wizard__step')].map(
      e => getComputedStyle(e).borderTopColor),
    actions: [...state.querySelectorAll('.console-wizard__actions a')].map(
      e => ({text: e.textContent.trim(), cls: e.className, h: box(e).h})),
  };
}""" % _VISIBLE


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("number", STATES)
def test_each_wizard_state_shows_its_progress_one_panel_and_compact_actions(
        new_context, rig, theme, number):
    with _page(new_context, rig, theme=theme) as page:
        accent, line = _colours(page)
        facts = page.evaluate(_WIZARD_FACTS, "components-wizard-step-%d" % number)
    assert facts["progress"] and facts["count"] and facts["panels"] == 1
    assert accent != line
    assert facts["bars"] == [accent] * number + [line] * (4 - number)
    labels = [a["text"] for a in facts["actions"]]
    assert labels == {1: ["Continue"], 2: ["Back", "Continue"], 3: ["Back", "Continue"],
                      4: ["Back", "Finish"]}[number]
    for action in facts["actions"]:
        assert abs(action["h"] - CONTROL_PX) <= 1, action
        assert ("btn--secondary" if action["text"] == "Back" else "btn--primary") in action["cls"]


def test_continue_and_back_move_between_the_states_and_load_nothing(new_context, rig):
    with _page(new_context, rig) as page:
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        start = page.url
        page.locator("#components-wizard-step-2 a", has_text="Continue").click()
        page.wait_for_function("() => location.hash === '#components-wizard-step-3'")
        page.wait_for_function(
            "() => { const r = document.getElementById('components-wizard-step-3')"
            ".getBoundingClientRect(); return r.top >= 0 && r.top < window.innerHeight; }")
        page.locator("#components-wizard-step-3 a", has_text="Back").click()
        page.wait_for_function("() => location.hash === '#components-wizard-step-2'")
        assert page.url == start + "#components-wizard-step-2"
        assert page.url.startswith(start)
    assert [u for u in requests if "components-wizard" not in u and u != start] == []


def test_finish_returns_to_the_top_of_the_page(new_context, rig):
    with _page(new_context, rig) as page:
        page.locator("#components-wizard-step-4 a", has_text="Finish").click()
        page.wait_for_function("() => location.hash === '#components-console'")
        assert page.locator("main h1").is_visible()


def test_on_a_phone_the_progress_has_no_box_and_the_actions_are_44px(new_context, rig):
    with _page(new_context, rig, viewport=PHONE) as page:
        facts = page.evaluate(_WIZARD_FACTS, "components-wizard-step-2")
    assert facts["progress"] is False and facts["count"] is False
    assert facts["actions"] and all(a["h"] >= 44 for a in facts["actions"]), facts["actions"]


_FIT = """() => [...document.querySelectorAll(
    '.console-wizard__step, .console-wizard__count, .console-wizard__actions a, '
    + '.console-wizard__panel h3, .console-wizard__panel p')]
  .filter(%s).filter(e => e.scrollWidth > e.clientWidth + 1)
  .map(e => e.className + ': ' + e.textContent.trim())""" % _VISIBLE


@pytest.mark.parametrize("theme", THEMES)
def test_the_french_wizard_fits_at_1280px(new_context, rig, theme):
    with _page(new_context, rig, theme=theme, lang="fr") as page:
        assert page.locator("#components-wizard-step-2 .console-wizard__count").inner_text(
        ).strip() == "Étape 2 sur 4"
        assert page.evaluate(_FIT) == []


# --- the other samples show the Console values -------------------------------------------

_SAMPLE_FACTS = """() => {
  const q = s => document.querySelector(s);
  const all = s => [...document.querySelectorAll(s)];
  const box = e => { const r = e.getBoundingClientRect(); return {w: r.width, h: r.height}; };
  const look = e => { const s = getComputedStyle(e);
    return {bg: s.backgroundColor, weight: s.fontWeight, size: s.fontSize, shadow: s.boxShadow,
            radius: parseFloat(s.borderTopLeftRadius), opacity: s.opacity,
            border: s.borderTopStyle}; };
  const item = all('#components-console-sidebar-item a.sidebar-link');
  const rows = all('#components-console-key-value-rows .group > .row');
  const lists = all('#components-console-list-rows .group > .row');
  const cells = all('#components-console-table .users-cell, #components-console-table .users-col');
  const details = all('#components-console-details-rows details');
  const lead = all('#components-console-editor-pictures .airlines-lead');
  return {
    items: item.map(e => Object.assign(box(e), look(e), {current: e.hasAttribute('aria-current')})),
    rowIcons: all('#components-console-key-value-rows .console-row-icon').map(box),
    rowsWithIcon: rows.filter(r => r.querySelector('.console-row-icon')).length,
    actionRowIcons: rows.filter(r => r.querySelector('a.row__main')
      && r.querySelector('.console-row-icon')).length,
    rowMains: rows.map(r => box(r.querySelector('.row__main')).h),
    listMains: lists.map(r => box(r.querySelector('.row__main')).h),
    cellHeights: cells.map(e => box(e).h),
    tableHead: cells.length ? look(q('#components-console-table .users-col')) : null,
    summaries: details.map(d => box(d.querySelector('summary')).h),
    open: details.map(d => d.open),
    back: box(q('#components-console-back-link a.console-back')),
    leads: lead.map(e => Object.assign(box(e), look(e))),
    emptyFrame: look(q('#components-console-editor-pictures .airline-card__placeholder')),
    slot: Object.assign(box(q('#components-console-editor-pictures .airlines-missing__slot')),
      look(q('#components-console-editor-pictures .airlines-missing__slot'))),
    toast: look(q('#components-console-toast .toast')),
    tint: getComputedStyle(q('.dashboard-shell--console')).getPropertyValue('--console-tint'),
  };
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_samples_show_the_console_heights_tint_and_flat_edges(new_context, rig, theme):
    with _page(new_context, rig, theme=theme) as page:
        facts = page.evaluate(_SAMPLE_FACTS)
        tint = resolve_in_scope(
            page, [{"kind": "color", "token": "--console-tint", "expected": "#000000"}])[0]
    current, other = facts["items"]
    assert current["current"] and not other["current"]
    assert abs(current["h"] - CONTROL_PX) <= 1 and abs(other["h"] - CONTROL_PX) <= 1
    assert current["bg"] == tint["actual"] and current["weight"] == "600"
    assert other["weight"] == "400" and other["size"] == px(TEXT_PX)
    assert all(abs(size["w"] - 14) <= 0.5 and abs(size["h"] - 14) <= 0.5
               for size in facts["rowIcons"]) and len(facts["rowIcons"]) == 3
    assert facts["rowsWithIcon"] == 3 and facts["actionRowIcons"] == 0
    assert all(abs(h - ROW_PX) <= 1.5 for h in facts["rowMains"] + facts["listMains"])
    assert facts["cellHeights"] and all(abs(h - TABLE_ROW_PX) <= 1 for h in facts["cellHeights"])
    assert facts["tableHead"]["bg"] == "rgba(0, 0, 0, 0)"
    assert all(abs(h - ROW_PX) <= 1 for h in facts["summaries"]) and facts["open"] == [False, True]
    assert abs(facts["back"]["h"] - CONTROL_PX) <= 1 and facts["back"]["w"] > 0
    assert facts["toast"]["shadow"] == "none" and facts["toast"]["radius"] <= 6


@pytest.mark.parametrize("theme", THEMES)
def test_the_editor_samples_draw_a_thumbnail_a_dashed_frame_a_dimmed_copy_and_a_slot(
        new_context, rig, theme):
    with _page(new_context, rig, theme=theme) as page:
        facts = page.evaluate(_SAMPLE_FACTS)
    thumb, empty, inherited = facts["leads"]
    for lead in (thumb, empty, inherited):
        assert abs(lead["w"] - 44) <= 1 and abs(lead["h"] - 26) <= 1, lead
        assert lead["radius"] <= 6
    assert thumb["opacity"] == "1" and abs(float(inherited["opacity"]) - 0.55) < 0.01
    assert facts["emptyFrame"]["border"] == "dashed"
    assert facts["slot"]["border"] == "dashed"
    assert abs(facts["slot"]["w"] - 44) <= 1 and abs(facts["slot"]["h"] - 26) <= 1
    assert facts["slot"]["radius"] <= 6


def test_the_page_draws_no_shadow_no_blur_and_no_radius_above_six(new_context, rig):
    with _page(new_context, rig) as page:
        offenders = page.evaluate("""() => [...document.querySelectorAll(
            '.dashboard-shell--console main *')].filter(e => {
          const s = getComputedStyle(e);
          const r = Math.max(...[s.borderTopLeftRadius, s.borderTopRightRadius,
            s.borderBottomLeftRadius, s.borderBottomRightRadius].map(parseFloat));
          const pill = r >= 100 || e.matches('.dot, .users-avatar, .switch__track, .switch__thumb');
          return s.boxShadow !== 'none' || (r > 6 && !pill)
            || (s.backdropFilter && s.backdropFilter !== 'none');
        }).map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim())""")
    assert offenders == []
