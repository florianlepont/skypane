# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the sections of a frame's page: on a phone, as on a desktop, the six
sections are stacked in one column in order and no anchor strip is drawn (the page is read top to
bottom); the State rows, a saved-section landing, a section fragment that works without scripts, the
unsaved-changes bar, and the designed empty picture on Home."""
from datetime import datetime, timedelta, timezone

import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _login, _set_ui_theme,
)

pytestmark = pytest.mark.browser

PHONE = {"width": 390, "height": 844}
LABELS = {
    "en": ["State", "Settings", "Access", "Diagnostics"],
    "fr": ["État", "Réglages", "Accès", "Diagnostic"]}
# The Frame section has no anchor: four anchors, six stacked sections.
SECTIONS = ("ids", "state", "settings", "access", "options", "diagnostics")
_SETTLED = animation_settle.SETTLED
_PROBE = """() => {
  const nav = document.querySelector('nav.fleet-anchors');
  const shown = (el) => el.getClientRects().length > 0;
  return {
    nav: shown(nav),
    overflow: nav.scrollWidth - nav.clientWidth,
    links: [...nav.querySelectorAll('a')].map((a) => {
      const r = a.getBoundingClientRect();
      const style = getComputedStyle(a);
      const range = document.createRange();
      range.selectNodeContents(a);
      const inner = a.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      return {text: a.textContent, h: r.height, clipped: a.scrollWidth > a.clientWidth + 0.5,
              // The word sits inside the pill's padding, on one line.
              roomy: range.getBoundingClientRect().width <= inner + 0.5 && range.getClientRects().length === 1,
              current: a.getAttribute('aria-current')};
    }),
    sections: [...document.querySelectorAll('.fleet-blocks > .fleet-block')].filter(shown).map(
      (b) => ({id: b.id.replace('fleet-section-', ''), top: b.getBoundingClientRect().top + scrollY})),
    pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  };
}"""
_TILES = """() => [...document.querySelectorAll('#fleet-section-state .fleet-tile')].map((t) => {
  const r = t.getBoundingClientRect();
  return {x: r.left, y: r.top, w: r.width, h: r.height};
})"""


def _hours_ago(hours):
    moment = datetime.now(timezone.utc) - timedelta(hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _open(new_context, server, viewport, lang, query="", theme="light", live_id=None, **args):
    live_id = live_id or fx.seed_fleet(server.state_dir).live_id
    context = new_context(viewport=viewport, **args)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?frame=%s%s" % (live_id, query))
    if args.get("java_script_enabled", True):
        page.wait_for_function(_SETTLED, timeout=15000)
        _set_ui_theme(page, theme)
        page.wait_for_function(_SETTLED, timeout=15000)
    return context, page


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [
    {"width": 320, "height": 740}, VIEWPORT_MIN_SUPPORTED, PHONE, {"width": 430, "height": 932}],
    ids=["320", "360", "390", "430"])
def test_a_phone_stacks_all_six_sections_in_order_with_no_anchor_strip(
        new_context, app_server_in_process, viewport, lang):
    context, page = _open(new_context, app_server_in_process, viewport, lang)
    try:
        probe = page.evaluate(_PROBE)
        assert probe["nav"] is False and probe["pageOverflow"] <= 0, probe
        assert [s["id"] for s in probe["sections"]] == list(SECTIONS), probe
        tops = [s["top"] for s in probe["sections"]]
        assert tops == sorted(tops) and len(set(tops)) == 6
        assert page.locator("nav.fleet-tabs").count() == 0
    finally:
        context.close()


def _as_iphone_web_app(page):
    page.evaluate(
        "() => { document.documentElement.classList.add('web-app');"
        " document.documentElement.style.setProperty('--safe-top', '47px'); }")


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_an_iphone_web_app_page_has_no_strip_that_sticks_or_covers_the_status_line(
        new_context, app_server_in_process, lang, theme):
    context, page = _open(new_context, app_server_in_process, PHONE, lang, theme=theme)
    try:
        _as_iphone_web_app(page)
        for scroll in (0, 100000):
            page.evaluate("(y) => window.scrollTo(0, y)", scroll)
            page.wait_for_timeout(200)
            assert page.evaluate(
                "() => [...document.querySelectorAll('nav.fleet-anchors')]"
                ".every((n) => n.getClientRects().length === 0)")
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
        hits = page.evaluate(
            """() => {
              const line = document.querySelector('.fleet-head__state').getBoundingClientRect();
              return [0.2, 0.5, 0.8].map((f) => {
                const el = document.elementFromPoint(40, line.top + f * line.height);
                return !!el && !!el.closest('.fleet-head__state'); });
            }""")
        assert all(hits), hits
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, PHONE, VIEWPORT_DESKTOP],
                         ids=["360", "390", "1440"])
def test_the_state_section_is_four_full_width_rows_in_a_column(
        new_context, app_server_in_process, viewport, lang):
    context, page = _open(new_context, app_server_in_process, viewport, lang)
    try:
        tiles = page.evaluate(_TILES)
        assert len(tiles) == 4, tiles
        connection, battery, flight, firmware = tiles
        # The Console lays the four tiles out as full-width rows in a column, one under the
        # other: a compact row from 960px, a 44px row on a phone.
        assert connection["y"] < battery["y"] < flight["y"] < firmware["y"], tiles
        assert len({round(t["x"]) for t in tiles}) == 1, tiles
        assert len({round(t["w"]) for t in tiles}) == 1, tiles
        assert min(t["h"] for t in tiles) >= (34 if viewport["width"] >= 960 else 44)
        assert page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
        assert [a.inner_text().split("\n")[-1].strip() for a in
                page.locator("a.fleet-tile .fleet-tile__more").all()] == [
            "Details" if lang == "en" else "Détails"] * 2
    finally:
        context.close()


def test_a_section_fragment_is_a_plain_link_target_that_works_without_scripts(
        new_context, app_server_in_process):
    seed = fx.seed_fleet(app_server_in_process.state_dir)
    context = new_context(viewport=PHONE, java_script_enabled=False)
    page = context.new_page()
    try:
        _login(page, app_server_in_process.base_url())
        page.goto(app_server_in_process.base_url() + "/fleet?frame=" + seed.live_id
                  + "#fleet-section-access")
        assert page.locator("#fleet-section-access").is_visible()
        assert page.locator("#fleet-section-access").bounding_box()["y"] < PHONE["height"] - 100
    finally:
        context.close()


@pytest.mark.parametrize("section", ["settings", "access"])
def test_a_save_returns_to_its_section_on_a_phone_and_not_on_a_desktop(
        new_context, app_server_in_process, section):
    seed = fx.seed_fleet(app_server_in_process.state_dir)
    context, page = _open(
        new_context, app_server_in_process, PHONE, "en", "&tab=" + section, live_id=seed.live_id)
    try:
        page.wait_for_function(
            "(s) => { const t = document.getElementById('fleet-section-' + s)"
            ".getBoundingClientRect().top; return t >= 0 && t < innerHeight - 100; }",
            arg=section, timeout=5000)
        assert page.evaluate("() => window.pageYOffset") > 0
    finally:
        context.close()
    context, page = _open(
        new_context, app_server_in_process, VIEWPORT_DESKTOP, "en", "&tab=" + section,
        live_id=seed.live_id)
    try:
        assert page.evaluate("() => window.pageYOffset") == 0
    finally:
        context.close()


def test_a_desktop_shows_every_section_in_one_column_and_no_anchors(
        new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, VIEWPORT_DESKTOP, "en")
    try:
        probe = page.evaluate(_PROBE)
        assert probe["nav"] is False
        assert [s["id"] for s in probe["sections"]] == list(SECTIONS)
    finally:
        context.close()


def test_the_unsaved_changes_bar_shows_in_the_settings_section(new_context, app_server_in_process):
    context, page = _open(new_context, app_server_in_process, PHONE, "en", "&tab=settings")
    try:
        # A value other than the stored one, so the form really changes.
        current = page.locator("#wake-interval-m").input_value()
        page.locator("#wake-interval-m").fill("30" if current == "15" else "15")
        page.locator("[data-dirty-bar]").wait_for(state="visible")
    finally:
        context.close()


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
def test_a_frame_with_no_picture_shows_a_designed_empty_state(
        new_context, app_server_in_process, theme):
    context = new_context(viewport=PHONE)
    page = context.new_page()
    try:
        _login(page, app_server_in_process.base_url())
        page.goto(app_server_in_process.url("/"))
        page.wait_for_function(_SETTLED, timeout=15000)
        _set_ui_theme(page, theme)
        empty = page.locator(".preview-empty")
        empty.wait_for(state="visible")
        assert "No picture yet" in empty.inner_text()
        page.wait_for_function(
            "() => getComputedStyle(document.querySelector('.preview-empty')).backgroundColor"
            " !== 'rgb(255, 255, 255)'", timeout=5000)
    finally:
        context.close()


def test_a_pending_frames_page_offers_pairing_with_an_evenly_padded_centred_button(
        new_context, app_server_in_process):
    seed = fx.seed_fleet(app_server_in_process.state_dir)
    context = new_context(viewport=PHONE)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": "en", "url": app_server_in_process.base_url()}])
    page = context.new_page()
    try:
        _login(page, app_server_in_process.base_url())
        page.goto(app_server_in_process.base_url() + "/fleet?frame=" + seed.pending_id)
        page.wait_for_function(_SETTLED, timeout=15000)
        gaps = page.evaluate(
            "() => { const s = document.querySelector('.fleet-other [aria-labelledby=\"fleet-other-action\"] .group');"
            " const a = s.getBoundingClientRect();"
            " const b = s.querySelector('a.fleet-action-button').getBoundingClientRect();"
            " return [b.top - a.top, a.bottom - b.bottom]; }")
        assert abs(gaps[0] - gaps[1]) <= 2, gaps
        button = page.locator(".fleet-other a.fleet-action-button")
        assert button.inner_text() == "Pair frame"
        style = button.evaluate(
            "e => { const c = getComputedStyle(e); return [c.justifyContent, c.textAlign]; }")
        assert style == ["center", "center"]
        assert button.bounding_box()["height"] >= 44
    finally:
        context.close()
