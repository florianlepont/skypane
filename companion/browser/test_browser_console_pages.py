# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console's System view: a compact list of expandable rows (one per
block, its state in words, a block that needs attention open on first view, keyboard operable) in
place of the tiles and the topic groups, from 960px and, as two-line rows, on a phone. Battery,
Prepare a frame and the label page are flat. Touch draws the same boxes as a mouse and adds only
invisible 44px hit areas."""
import datetime

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
from provisioned_fleet import device_dir
from skypane_default_frame import frame_dir
import skypane_frame_set as built
from companion import oidc
from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, ROW_PX, SUBHEADING_PX, ConsoleRig, assert_same_drawing, assert_touch_target,
    capture_computed, console_page, drawn_rects, px, resolve_in_scope, seed_console,
    set_console_sheets_enabled)
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, seed_state_dir
from companion.console import prepare as console_prepare
import metrics_seed
from server import fleet_db, fleet_ops, history_db

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
MID = {"width": 1000, "height": 800}
PHONE = {"width": 390, "height": 844}
ROW_PX_PHONE = 44
ORIGIN = "https://frames.example.test"
THEMES = ("light", "dark")
SYSTEM = "/fleet?view=system"
LIST = ".system-list"
ROW = ".system-list__row"
SUMMARY = ROW + " > summary"
STATE_WORDS = ("Healthy", "Needs attention", "Problem", "Neutral")


def _ago(**delta):
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(**delta)).isoformat(timespec="seconds")


def _seed(root, frame):
    """A live pipeline in `frame`'s directory and, at the state root, a route directory that failed, so System
    has a block that needs attention and blocks that do not."""
    state_dir = root
    now = datetime.datetime.now(datetime.timezone.utc)
    with history_db.open_db(frame) as conn:
        history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, now.isoformat())
        history_db.record_device_health(conn, _ago(minutes=2), battery_mv=4000)
    metrics_seed.seed_heartbeat(root, frame, run=now.isoformat())
    metrics_seed.seed_lookups(state_dir, _ago(hours=3), [("vrs", "found")] * 5)
    metrics_seed.seed_lookups(state_dir, _ago(hours=2), [("adsbdb", "failed")])
    metrics_seed.seed_events(state_dir, [{"ts": _ago(hours=1), "route_directory": "vrs"}])


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    """The System seed, a published release (so Prepare a frame shows its steps) and one
    prepared frame (so Prepare lists it and its label page exists)."""
    scratch = tmp_path_factory.mktemp("console-pages-release")
    seeds = []
    prepared = []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))
        live_dir = device_dir(state_dir, seeds[0].live_id)
        seed_state_dir(state_dir, frame=live_dir)
        # The System view reads the first frame by name; seed it as well as the live one.
        for directory in {live_dir, frame_dir(state_dir)}:
            _seed(state_dir, directory)
        built.publish_with_frame_set(state_dir, fp.RELEASE_TAG, fp.LIVE_TYPE, scratch / "scratch")
        conn = fleet_db.connect(state_dir)
        try:
            prepared.append(fleet_ops.prepare_commit(
                conn, state_dir, "02:00:00:00:00:01", fp.LIVE_TYPE, "fw-v1.2.2", "ab" * 32,
                fx.ACTOR, environ={oidc.ENV_PUBLIC_URL: ORIGIN}).label_id)
        finally:
            conn.close()

    server = module_app_server_factory(
        seed=seed, fake_providers=True,
        env_overrides={oidc.ENV_PUBLIC_URL: ORIGIN, console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE})
    started = ConsoleRig(server, seeds[0])
    started.label_id = prepared[0]
    return started


# --- System: the list of expandable rows ------------------------------------------------------


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_system_is_a_list_of_rows_in_place_of_the_tiles(new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, SYSTEM, viewport, theme=theme) as page:
        assert page.locator(LIST).is_visible()
        tiles = page.locator(".fleet-tiles--system .fleet-tile")
        assert page.locator(ROW).count() == tiles.count() >= 5
        assert not page.locator(".fleet-tiles--system").is_visible()
        assert not page.locator(".system-topics").is_visible()
        # A flat list: no card around it, no radius above the Console's, no shadow.
        style = page.locator(LIST).evaluate(
            "el => { const s = getComputedStyle(el); return {shadow: s.boxShadow,"
            " radius: s.borderTopLeftRadius, border: s.borderTopWidth}; }")
        assert style == {"shadow": "none", "radius": "0px", "border": "0px"}


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_a_closed_row_is_row_height_with_no_rule_a_14px_icon_and_a_named_state(
        new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, SYSTEM, viewport, theme=theme) as page:
        closed = page.locator(ROW + ":not([open]) > summary")
        assert closed.count() >= 1
        for index in range(closed.count()):
            summary = closed.nth(index)
            box = summary.bounding_box()
            assert abs(box["height"] - ROW_PX) <= 1, box
            icon = summary.locator(".system-list__icon svg").bounding_box()
            assert (round(icon["width"]), round(icon["height"])) == (14, 14), icon
            name = summary.locator(".system-list__name").inner_text().strip()
            word = summary.locator(".system-list__state").inner_text().strip()
            assert name and word in STATE_WORDS
            aria = summary.aria_snapshot()
            assert name in aria and word in aria, aria
        # A row carries no rule of its own.
        borders = page.locator(ROW).evaluate_all(
            "rows => rows.map(r => getComputedStyle(r).borderTopWidth)")
        assert set(borders) == {"0px"}, borders


def test_the_notices_stay_visible_above_the_list(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        notices = page.locator(".sys-banner, .toast--section")
        list_top = page.locator(LIST).bounding_box()["y"]
        for index in range(notices.count()):
            assert notices.nth(index).is_visible()
            assert notices.nth(index).bounding_box()["y"] < list_top


def test_a_block_that_needs_attention_is_open_on_first_view_and_an_ok_one_is_closed(
        new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        states = page.locator(ROW).evaluate_all(
            "rows => rows.map(r => [r.dataset.state, r.open])")
        assert any(state in ("warn", "error") for state, _ in states), states
        assert any(state == "ok" for state, _ in states), states
        for state, is_open in states:
            assert is_open == (state in ("warn", "error")), states
        # The open row shows its detail; the body of a closed one is not rendered.
        opened = page.locator(ROW + "[open] .system-list__body").first
        assert opened.is_visible() and opened.inner_text().strip()
        assert not page.locator(ROW + ":not([open]) .system-list__body").first.is_visible()


def test_a_click_toggles_a_row(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as page:
        index = page.locator(ROW).evaluate_all("rows => rows.findIndex(r => !r.open)")
        assert index >= 0
        row = page.locator(ROW).nth(index)
        row.locator("summary").click()
        assert row.evaluate("el => el.open") is True
        row.locator("summary").click()
        assert row.evaluate("el => el.open") is False


@pytest.mark.parametrize("theme", THEMES)
def test_keyboard_reaches_a_summary_and_enter_and_space_toggle_it(new_context, rig, theme):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme=theme) as page:
        reached = False
        for _ in range(60):
            page.keyboard.press("Tab")
            if page.evaluate(
                    "() => document.activeElement && document.activeElement.matches("
                    "'.system-list__row > summary')"):
                reached = True
                break
        assert reached, "Tab never reached a summary of the System list"
        row = page.locator(ROW).filter(has=page.locator("summary:focus")).first
        was_open = row.evaluate("el => el.open")
        page.keyboard.press("Enter")
        assert row.evaluate("el => el.open") is (not was_open)
        page.keyboard.press("Space")
        assert row.evaluate("el => el.open") is was_open
        # The focus ring is drawn on the summary.
        ring = page.locator("summary:focus").evaluate(
            "el => { const s = getComputedStyle(el); return {outline: s.outlineStyle,"
            " width: parseFloat(s.outlineWidth), shadow: s.boxShadow}; }")
        assert (ring["outline"] != "none" and ring["width"] > 0) or ring["shadow"] != "none", ring


_TWO_LINES_PX = 56

# Per visible row of the System list: its summary's height and the boxes of its parts.
_PHONE_ROWS = """() => [...document.querySelectorAll('.system-list > .system-list__row')]
  .filter(r => r.getClientRects().length > 0).map(r => {
    const box = sel => { const b = r.querySelector(':scope > summary ' + sel).getBoundingClientRect();
                         return {top: b.top, bottom: b.bottom, left: b.left, right: b.right,
                                 width: b.width}; };
    return {open: r.open, fill: getComputedStyle(r).backgroundColor,
            height: r.querySelector(':scope > summary').getBoundingClientRect().height,
            name: box('.system-list__name'), state: box('.system-list__state'),
            value: box('.system-list__value')};
  })"""


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_draws_system_as_the_list_of_two_line_rows(new_context, rig, theme):
    with console_page(new_context, rig.server, SYSTEM, PHONE, theme=theme) as page:
        assert page.locator(LIST).is_visible()
        assert not page.locator(".fleet-tiles--system").is_visible()
        assert not page.locator(".system-topics").is_visible()
        assert page.locator(ROW).count() == page.locator(
            ".fleet-tiles--system .fleet-tile").count() >= 5
        zebra = resolve_in_scope(
            page, [{"kind": "color", "token": "--console-zebra", "expected": "#000000"}])[0]
        rows = page.evaluate(_PHONE_ROWS)
        for index, row in enumerate(rows):
            assert row["height"] >= _TWO_LINES_PX, row
            # The state word and the headline are one line under the name.
            assert row["state"]["top"] >= row["name"]["bottom"] - 1, row
            assert row["value"]["left"] >= row["state"]["right"], row
            assert row["value"]["width"] > 0 and row["value"]["right"] <= PHONE["width"], row
            if index % 2 and not row["open"]:
                assert row["fill"] == zebra["actual"], row


def test_a_phone_opens_a_system_row_in_place(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, PHONE, theme="light") as page:
        index = page.locator(ROW).evaluate_all("rows => rows.findIndex(r => !r.open)")
        assert index >= 0
        row = page.locator(ROW).nth(index)
        summary = row.locator("> summary")
        summary.click()
        assert row.evaluate("el => el.open")
        body = row.locator(".system-list__body")
        assert body.is_visible()
        assert body.bounding_box()["y"] >= summary.bounding_box()["y"] + _TWO_LINES_PX - 1
        # The detail is the desktop's markup: no card in it is cut off at the screen edge.
        for card in body.locator(".sys-card").all():
            box = card.bounding_box()
            assert box["x"] + box["width"] <= PHONE["width"], box


# --- touch: the same drawing and invisible 44px hit areas -------------------------------------


def test_touch_draws_the_system_list_as_a_mouse_does_and_keeps_44px_targets(new_context, rig):
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light") as fine_page:
        fine = drawn_rects(fine_page, SUMMARY)
    with console_page(new_context, rig.server, SYSTEM, WIDE, theme="light", coarse=True) as page:
        assert_same_drawing(fine, drawn_rects(page, SUMMARY))
        summaries = page.locator(SUMMARY)
        for index in range(summaries.count()):
            assert_touch_target(page, summaries.nth(index), stacked=True)


# --- the Fleet back link on System, below 1200px ----------------------------------------------

BACK_NAMES = {"en": "Fleet", "fr": "Flotte"}


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_system_opens_with_a_fleet_back_link_between_960_and_1199px(new_context, rig, lang):
    with console_page(new_context, rig.server, SYSTEM, MID, theme="light", lang=lang) as page:
        link = page.locator("#main-content").get_by_role(
            "link", name=BACK_NAMES[lang], exact=True)
        assert link.is_visible() and link.get_attribute("href") == "/fleet"
        assert link.bounding_box()["y"] < page.locator(LIST).bounding_box()["y"]
        first_in_main = page.locator("main a[href]").first
        assert first_in_main.get_attribute("class") == "console-back"


@pytest.mark.parametrize("viewport", [WIDE, PHONE], ids=["1280", "390"])
def test_system_has_no_back_link_box_from_1200px_or_on_a_phone(new_context, rig, viewport):
    with console_page(new_context, rig.server, SYSTEM, viewport, theme="light") as page:
        assert page.locator(".console-back").evaluate("el => el.getClientRects().length") == 0


# --- Battery, Prepare a frame and the frame label: flat on screen -----------------------------

BATTERY = "/fleet?frame=%s&view=battery"
PREPARE = "/fleet/prepare"
MAX_RADIUS_PX = 6

# The visible elements of `root` that draw an outer shadow (an inset one is a control's edge) or
# a corner rounder than the Console's.
_NOT_FLAT = """root => [...document.querySelectorAll(root + ' *')]
  .filter(e => e.getClientRects().length > 0 && !(e instanceof SVGElement))
  .map(e => {
    const s = getComputedStyle(e);
    const radii = [s.borderTopLeftRadius, s.borderTopRightRadius, s.borderBottomRightRadius,
                   s.borderBottomLeftRadius].map(r => r.endsWith('px') ? parseFloat(r) : 0);
    return {el: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
            shadow: (s.boxShadow === 'none' || s.boxShadow.includes('inset')) ? '' : s.boxShadow,
            radius: Math.max(...radii)};
  })
  .filter(r => r.shadow || r.radius > %d)""" % MAX_RADIUS_PX

# The drawn height of every visible button-like control and field of `root`.
_CONTROL_HEIGHTS = """root => [...document.querySelectorAll(root + ' :is(button:not(.battery-unit__option),'
  + ' .btn, a.pair-link, a.fleet-action-button, a.fleet-back,'
  + ' input:not([type=hidden], [type=checkbox], [type=radio]), select)')]
  .filter(e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden')
  .map(e => ({el: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
              height: Math.round(e.getBoundingClientRect().height * 2) / 2}))"""


def _assert_flat(page, root="main"):
    offenders = page.evaluate(_NOT_FLAT, root)
    assert offenders == [], offenders


def _assert_compact_controls(page, root="main", minimum=1):
    heights = page.evaluate(_CONTROL_HEIGHTS, root)
    assert len(heights) >= minimum, heights
    assert [h for h in heights if h["height"] != CONTROL_PX] == [], heights


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_battery_is_flat_with_a_compact_back_link(new_context, rig, viewport, theme):
    path = BATTERY % rig.seed.live_id
    with console_page(new_context, rig.server, path, viewport, theme=theme) as page:
        back = page.locator(".fleet-back")
        assert back.is_visible() and round(back.bounding_box()["height"]) == CONTROL_PX
        assert page.locator(".health-row").first.is_visible()
        edges = page.locator(".health-rows").evaluate(
            "el => { const s = getComputedStyle(el); return [s.borderLeftWidth, s.borderRightWidth,"
            " s.borderTopLeftRadius]; }")
        assert edges == ["0px", "0px", "0px"], edges
        assert page.locator(".battery-chart svg:not(.icon)").first.is_visible()
        assert page.get_by_role("link", name="Download the history").is_visible()
        _assert_flat(page)
        _assert_compact_controls(page)
        # The Percentage and Voltage switch is one control-height track of choices.
        assert round(page.locator(".battery-unit").bounding_box()["height"]) == CONTROL_PX


_BOX = "el => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }"


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_battery_page_is_flat_with_its_download_button_in_the_header(
        new_context, rig, theme):
    path = BATTERY % rig.seed.live_id
    with console_page(new_context, rig.server, path, PHONE, theme=theme) as page:
        links = page.get_by_role("link", name="Download the history").all()
        assert [link.is_visible() for link in links].count(True) == 1
        header_button = page.locator(".fleet-head__action .btn")
        assert header_button.is_visible() and header_button.bounding_box()["height"] >= ROW_PX_PHONE
        assert not page.locator(".fleet-system-footer").filter(
            has=page.locator("a[href*='battery-history']")).is_visible()
        # No box around the battery.
        edges = page.locator(".fleet-group:has(#health-row-battery)").evaluate(
            "el => { const s = getComputedStyle(el); return [s.borderTopWidth, s.borderLeftWidth,"
            " s.boxShadow]; }")
        assert edges == ["0px", "0px", "none"], edges
        # The figure takes the first line; voltage, state and last reading fit under it.
        gauge = page.locator("#health-row-battery .battery-gauge").evaluate(_BOX)
        for fact in (".battery-volt", ".battery-status", ".battery-last"):
            box = page.locator("#health-row-battery " + fact).evaluate(_BOX)
            assert box[1] >= gauge[3] - 1 and box[2] <= PHONE["width"], (fact, box)
        # The unit switch sits at the right of the chart heading, on its line.
        caption = page.locator("#health-row-battery .battery-chart__caption").evaluate(_BOX)
        switch = page.locator("#health-row-battery .battery-unit").evaluate(_BOX)
        assert switch[0] >= caption[2] and switch[1] < caption[3], (caption, switch)
        assert page.locator(".battery-chart svg:not(.icon)").first.bounding_box()["height"] == 180
        heights = page.locator("#health-row-battery .data-table--readings tbody tr").evaluate_all(
            "rows => rows.filter(r => r.getClientRects().length > 0)"
            ".map(r => r.getBoundingClientRect().height)")
        assert heights and min(heights) >= ROW_PX_PHONE, heights
        _assert_flat(page)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_prepare_a_frame_is_flat_with_compact_controls(new_context, rig, viewport, theme):
    with console_page(new_context, rig.server, PREPARE, viewport, theme=theme) as page:
        assert page.locator(".pair-card").is_visible()
        assert page.locator(".prepare-step[aria-current='step']").is_visible()
        _assert_flat(page)
        _assert_compact_controls(page, minimum=3)
        # Every step title is a section heading in the sub-heading voice.
        titles = page.locator(".prepare-step:not([data-step-state='later']) .pair-step__title")
        voice = titles.evaluate_all(
            "els => els.map(e => { const s = getComputedStyle(e); return [s.fontSize,"
            " s.fontWeight, s.textTransform]; })")
        assert voice and set(map(tuple, voice)) == {(px(SUBHEADING_PX), "700", "uppercase")}, voice


_STEPS_PHONE = """() => {
  const card = getComputedStyle(document.querySelector('.pair-card'));
  const steps = [...document.querySelectorAll('.prepare-step')].filter(e => e.getClientRects().length);
  return {card: [card.borderTopWidth, card.backgroundColor, card.boxShadow],
          rules: steps.map(e => getComputedStyle(e).borderTopWidth),
          titles: steps.map(e => e.querySelector('.prepare-step__content > .pair-step__title'))
            .filter(t => t && t.getClientRects().length).map(t => { const c = getComputedStyle(t);
              return [c.fontSize, c.fontWeight, c.textTransform]; })};
}"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("path", [PREPARE, "/fleet/reset"], ids=["prepare", "reset"])
def test_a_phone_draws_the_frame_steps_as_flat_sections(new_context, rig, path, theme):
    with console_page(new_context, rig.server, path, PHONE, theme=theme) as page:
        page.wait_for_function(
            "() => document.getElementById('prepare').dataset.state === 'idle'")
        probe = page.evaluate(_STEPS_PHONE)
        # No card: the steps are sections between hairlines, the open one titled in the
        # sub-heading voice.
        assert probe["card"] == ["0px", "rgba(0, 0, 0, 0)", "none"], probe
        assert probe["rules"] and set(probe["rules"]) == {"1px"}, probe
        assert probe["titles"] and set(map(tuple, probe["titles"])) == {
            (px(SUBHEADING_PX), "700", "uppercase")}, probe
        _assert_flat(page)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", [WIDE, MID], ids=["1280", "1000"])
def test_the_label_page_is_flat_on_screen(new_context, rig, viewport, theme):
    with console_page(
            new_context, rig.server, "/fleet/prepare/label/" + rig.label_id, viewport,
            theme=theme) as page:
        assert page.locator(".prepare-label").is_visible()
        _assert_flat(page)
        # The label is the printed object: black on white on screen as well.
        colours = page.locator(".prepare-label").evaluate(
            "el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).color]")
        assert colours == ["rgb(255, 255, 255)", "rgb(0, 0, 0)"]


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_printed_label_is_the_same_with_and_without_the_console_sheets(
        new_context, rig, lang):
    path = "/fleet/prepare/label/" + rig.label_id
    with console_page(new_context, rig.server, path, WIDE, theme="light", lang=lang) as page:
        page.emulate_media(media="print")
        with_sheets = capture_computed(page)
        assert set_console_sheets_enabled(page, False) >= 1
        without = capture_computed(page)
    assert with_sheets == without


# Prepare a frame and the label page are measured as the control on a phone: the Console lists
# sheet changes nothing there below 960px. System and Battery read its shared flat rules on a
# phone too, and are held by their own phone checks above. The core Console sheet declares the
# tokens the phone sheet reads, so it cannot be switched off without moving the page.
PHONE_PAGES = (PREPARE, "/fleet/prepare/label/%s")


_FREEZE_TIMES = """() => document.querySelectorAll('time[data-relative]').forEach(t => {
  t.removeAttribute('data-relative');
  t.textContent = '1m ago';
})"""


def _freeze_relative_times(page):
    """Give every relative time ("2s ago") a fixed text. The page script rewrites them as the
    clock runs, which changes their width between two captures; that is time, not styling."""
    page.evaluate(_FREEZE_TIMES)


@pytest.mark.parametrize("path", PHONE_PAGES, ids=["prepare", "label"])
def test_a_phone_computes_the_same_with_and_without_the_console_lists_sheet(new_context, rig, path):
    path = path % (rig.seed.live_id if "frame=" in path else rig.label_id) if "%s" in path else path
    with console_page(new_context, rig.server, path, PHONE, theme="light") as page:
        if path == PREPARE:
            # The page script has loaded the releases and enabled its first step.
            page.wait_for_function("() => document.getElementById('prepare').dataset.state === 'idle'")
        _freeze_relative_times(page)
        with_sheets = capture_computed(page)
        assert set_console_sheets_enabled(page, False, only="style-console-lists") == 1
        without = capture_computed(page)
    assert with_sheets == without


# --- touch: the same drawing and invisible 44px hit areas, on every page of this plan ---------

_TOUCH_CONTROLS = (
    "main :is(button, .btn, a.pair-link, a.fleet-action-button, a.fleet-back, .console-back, "
    "summary, .battery-unit__option)")


@pytest.mark.parametrize("path", [SYSTEM, BATTERY, PREPARE], ids=["system", "battery", "prepare"])
def test_touch_draws_these_pages_as_a_mouse_does_and_keeps_44px_targets(
        new_context, rig, path):
    path = path % rig.seed.live_id if "%s" in path else path
    with console_page(new_context, rig.server, path, WIDE, theme="light") as fine_page:
        fine = drawn_rects(fine_page, _TOUCH_CONTROLS)
    with console_page(new_context, rig.server, path, WIDE, theme="light", coarse=True) as page:
        assert_same_drawing(fine, drawn_rects(page, _TOUCH_CONTROLS))
        controls = page.locator(_TOUCH_CONTROLS)
        for index in range(controls.count()):
            if controls.nth(index).is_visible():
                assert_touch_target(page, controls.nth(index), stacked=True)


def test_touch_keeps_prepare_fields_at_16px_text_and_a_44px_hit_area(new_context, rig):
    with console_page(new_context, rig.server, PREPARE, WIDE, theme="light", coarse=True) as page:
        fields = page.locator("main select")
        assert fields.count() >= 2
        for index in range(fields.count()):
            field = fields.nth(index)
            assert field.evaluate("el => getComputedStyle(el).fontSize") == "16px"
            assert_touch_target(page, field, stacked=True)
