# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the release policy page's flatter layout: a page of its own with no way
back to the Fleet page, every section is a section gap from the last, rows have hairlines, the
promote card reads as key and value rows, and the promotion history lists what the audit log
recorded."""
import pytest

from datetime import datetime, timezone

import console_release_support as crs
import fleet_console_support as fx

from companion import release_history
from companion.browser.test_browser_console_helpers import ConsoleRig, console_page
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, seed_state_dir
from server import device_dirs, fleet_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
XIAO = "xiao-ee02-13in3-spectra6"
POLICY = "/console/versions?type=" + XIAO
NO_PROMOTION = "/console/versions?type=" + crs.FRAMELESS_TYPE


def _frame_dir(state_dir, device_id):
    return device_dirs.resolve_state_dir(state_dir, device_dirs.state_path_for(device_id))


def _promotions(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        actor = fleet_db.AuditActor(None, "owner@example.test", "203.0.113.9")
        with fleet_db.transaction(conn):
            for now, action, detail in (
                    (1_700_000_000, release_history.ACTION_PROMOTE, {"version": "fw-v1.2.0"}),
                    (1_700_100_000, release_history.ACTION_STOP, {}),
                    (1_700_200_000, release_history.ACTION_PROMOTE,
                     {"version": crs.NEW, "critical": True})):
                fleet_db.audit_append(conn, actor, action, "release", XIAO, "ok", detail, now=now)
    finally:
        conn.close()


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    seeds = []

    def seed(state_dir):
        fleet = fx.seed_fleet(state_dir)
        seeds.append(fleet)
        seed_state_dir(state_dir, frame=_frame_dir(state_dir, fleet.live_id))
        crs.seed_release_pages(state_dir)
        fx.make_live_online(
            state_dir, datetime.now(timezone.utc).isoformat(timespec="seconds"),
            device_id=fleet.live_id)
        _promotions(state_dir)

    server = module_app_server_factory(
        seed=seed, fake_providers=True, env_overrides=crs.SECOND_HARDWARE_ENV)
    return ConsoleRig(server, seeds[0])


_LAYOUT = """() => {
  const top = e => e.getBoundingClientRect().top, bottom = e => e.getBoundingClientRect().bottom;
  const shown = e => e && e.getClientRects().length > 0;
  const rp = document.querySelector('.release-policy');
  const sections = [...rp.children].filter(shown);
  const gaps = sections.slice(1).map((e, i) => Math.round(top(e) - bottom(sections[i])));
  const gap = getComputedStyle(document.querySelector('.dashboard-shell--console'))
    .getPropertyValue('--console-section-gap');
  const rows = [...rp.querySelectorAll('.release-policy-rows .group > .row')].filter(shown);
  return {back: Boolean(document.querySelector('.fleet-back')), sectionGap: parseFloat(gap),
          gaps, kinds: sections.map(e => e.className.split(' ')[0]),
          lines: rows.slice(0, -1).map(r => getComputedStyle(r).borderBottomWidth),
          last: rows.length ? getComputedStyle(rows[rows.length - 1]).borderBottomWidth : null,
          history: shown(rp.querySelector('.release-history')) &&
            [...rp.querySelectorAll('.release-history .row')].map(r => r.innerText.replace(/\\s+/g, ' ')),
          historyLabel: rp.querySelector('.release-history .section-label')?.textContent};
}"""


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_the_policy_page_drops_the_back_link_and_spaces_its_sections_evenly(
        new_context, rig, theme):
    with console_page(new_context, rig.server, POLICY, WIDE, theme=theme) as page:
        found = page.evaluate(_LAYOUT)
    assert not found["back"], found
    assert found["lines"] and set(found["lines"]) == {"1px"} and found["last"] == "0px", found
    # Every section after the rollout, and the actions' end, is a section gap from the last.
    sections = [(kind, gap) for kind, gap in zip(found["kinds"][1:], found["gaps"])
                if kind in ("group-block", "release-history-wrap")]
    assert sections, found
    for kind, gap in sections:
        assert abs(gap - found["sectionGap"]) <= 1, (kind, gap, found)


_PROMOTE_EDGES = """() => {
  const left = (sel) => document.querySelector(sel).getBoundingClientRect().left;
  return {
    keys: [...document.querySelectorAll('.promote-row__key')].map(e => Math.round(e.getBoundingClientRect().left)),
    values: [...document.querySelectorAll('.promote-row:not(.promote-row--stacked) .promote-row__value')].map(e => Math.round(e.getBoundingClientRect().left)),
    rights: [...document.querySelectorAll('.promote-row:not(.promote-row--stacked) .promote-row__value')].map(e => Math.round(e.getBoundingClientRect().right)),
    keyWeight: getComputedStyle(document.querySelector('.promote-row__key')).fontWeight,
    chevron: Math.round(document.querySelector('.promote-row__chevron').getBoundingClientRect().right),
    rowRight: Math.round(document.querySelector('.promote-row--choice').getBoundingClientRect().right),
    hint: Math.round(left('.promote-critical__text .text-hint')),
    title: Math.round(left('.promote-critical__title')),
    rows: [...document.querySelectorAll('.promote-row')].map(e => Math.round(e.getBoundingClientRect().height)),
    hero: getComputedStyle(document.querySelector('.promote-hero')).display,
  };
}"""


def test_the_promote_card_is_key_and_value_rows_in_two_columns(new_context, rig):
    with console_page(new_context, rig.server, NO_PROMOTION, WIDE) as page:
        found = page.evaluate(_PROMOTE_EDGES)
    assert found["hero"] == "none", found
    assert len(found["keys"]) >= 3 and len(set(found["keys"])) == 1, found
    assert len(set(found["values"])) == 1, found
    assert found["title"] == found["keys"][0], found
    assert found["hint"] == found["values"][0], found
    assert found["rowRight"] - found["chevron"] <= 24, found
    assert min(found["rows"]) >= 36, found


def test_on_a_phone_the_promote_card_reads_as_the_frame_settings_rows(new_context, rig):
    with console_page(new_context, rig.server, NO_PROMOTION, {"width": 390, "height": 900}) as page:
        found = page.evaluate(_PROMOTE_EDGES)
    assert found["hero"] == "none", found
    assert len(set(found["keys"])) == 1 and found["title"] == found["keys"][0], found
    assert int(found["keyWeight"]) >= 600, found
    # The values end at the row's right edge; the Version row's ends at its chevron.
    assert len(set(found["rights"][1:])) == 1, found
    assert found["rowRight"] - found["chevron"] <= 24, found
    assert min(found["rows"]) >= 44, found


def test_the_history_lists_each_promotion_with_its_author_and_how_it_ended(new_context, rig):
    with console_page(new_context, rig.server, POLICY, WIDE) as page:
        found = page.evaluate(_LAYOUT)
    assert found["historyLabel"] == "Promotion history", found
    newest, older = found["history"]
    assert "fw-v1.4.0" in newest and "Critical" in newest and "current" in newest, newest
    assert "owner@example.test" in newest, newest
    assert "fw-v1.2.0" in older and "stopped" in older, older


def test_the_history_is_not_drawn_below_960px(new_context, rig):
    with console_page(new_context, rig.server, POLICY, {"width": 700, "height": 900}) as page:
        assert page.locator(".release-history").count() == 1
        assert not page.locator(".release-history").is_visible()


def test_a_type_with_no_frame_behind_says_nothing_about_the_effect(new_context, rig):
    with console_page(new_context, rig.server, NO_PROMOTION, WIDE) as page:
        assert page.locator(".promote-effect").count() == 0
        assert page.locator(".release-history").count() == 0
