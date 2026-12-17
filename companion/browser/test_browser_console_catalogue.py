# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console components page: every sample shows the Console look at
1280px in Light and Dark, a phone keeps the plain layout, and French fits."""
import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, ITEM_PX, ROW_PX, TABLE_ROW_PX, TEXT_PX, console_page, console_rig, px, resolve_in_scope)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

PATH = "/components/console"
THEMES = ("light", "dark")
PHONE = {"width": 390, "height": 844}

_VISIBLE = "e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'"


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _page(new_context, rig, viewport=VIEWPORT_DESKTOP, theme="light", **kwargs):
    return console_page(new_context, rig.server, PATH, viewport, theme=theme, **kwargs)


def test_the_page_has_no_wizard_sample_and_a_phone_keeps_the_plain_layout(new_context, rig):
    with _page(new_context, rig, lang="fr") as page:
        assert page.locator("[class*='console-wizard'], [id*='components-wizard']").count() == 0
    with _page(new_context, rig, viewport=PHONE) as page:
        assert page.locator("[class*='console-wizard']").count() == 0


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
    assert abs(current["h"] - ITEM_PX) <= 1 and abs(other["h"] - ITEM_PX) <= 1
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
          // A hollow dot draws its ring as an inset shadow: a stroke, not an elevation.
          const ring = e.matches('.dot') && s.boxShadow.includes('inset');
          return (s.boxShadow !== 'none' && !ring) || (r > 6 && !pill)
            || (s.backdropFilter && s.backdropFilter !== 'none');
        }).map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim())""")
    assert offenders == []
