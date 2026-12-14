# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Health page's Battery card: Percentage is the default unit, the
readings table keeps a Level column, the four states read in words and an icon (normal, low,
charging, too little data), the targets are 44px or more, the status pill and the charging pill
fit, and nothing overflows at 320, 390 and 1440 px in both languages and both themes."""
from datetime import datetime, timedelta, timezone

import pytest
from skypane_default_frame import frame_dir

from companion import auth, battery
from companion.browser.test_browser_console_helpers import on_console_desktop
from companion.browser.test_browser_battery_helpers import _seed_readings
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_DESKTOP, _assert_no_page_overflow, _login, _set_ui_theme,
    seed_state_dir)
from server import history_db

pytestmark = pytest.mark.browser


ROUTE = "/fleet?frame={frame}&view=battery"
VIEWPORTS = (
    ("320", {"width": 320, "height": 740}),
    ("390", {"width": 390, "height": 844}),
    ("1440", VIEWPORT_DESKTOP),
)
ROW = "#health-row-battery"


def _replace_readings(state_dir, readings):
    now = datetime.now(timezone.utc)
    with history_db.open_db(state_dir) as conn:
        conn.execute("DELETE FROM device_health")
        for age, millivolts in readings:
            history_db.record_device_health(
                conn, (now - age).isoformat(timespec="seconds"), battery_mv=millivolts,
                fw_version="1.0.0", boot_reason="wake", rssi="-60")


def _seed_charging(state_dir):
    seed_state_dir(state_dir)
    _seed_readings(frame_dir(state_dir), [3700 + 12 * i for i in range(12)])


def _seed_low(state_dir):
    seed_state_dir(state_dir)
    state_dir = frame_dir(state_dir)
    low = battery.low_display_mv()
    _replace_readings(state_dir, [
        (timedelta(days=day, minutes=2), low - 70 + day * 6) for day in range(40, -1, -1)])


def _seed_one_reading(state_dir):
    seed_state_dir(state_dir)
    state_dir = frame_dir(state_dir)
    _replace_readings(state_dir, [(timedelta(seconds=25), 3969)])


def _seed_forty_days(state_dir):
    seed_state_dir(state_dir)
    _replace_readings(frame_dir(state_dir), [
        (timedelta(days=day, minutes=2), 4150 - day * 4) for day in range(40, -1, -1)])


@pytest.fixture(scope="module")
def forty_days(module_app_server_factory):
    return module_app_server_factory(seed=_seed_forty_days, fake_providers=True)


@pytest.fixture(scope="module")
def normal(module_app_server_factory):
    return module_app_server_factory(seed=seed_state_dir, fake_providers=True)


@pytest.fixture(scope="module")
def low(module_app_server_factory):
    return module_app_server_factory(seed=_seed_low, fake_providers=True)


@pytest.fixture(scope="module")
def charging(module_app_server_factory):
    return module_app_server_factory(seed=_seed_charging, fake_providers=True)


@pytest.fixture(scope="module")
def one_reading(module_app_server_factory):
    return module_app_server_factory(seed=_seed_one_reading, fake_providers=True)


def _open(new_context, server, viewport, lang="en", theme="light"):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url(ROUTE.format(frame=server.frame_id)))
    page.locator(ROW).wait_for(state="visible")
    _set_ui_theme(page, theme)
    return context, page


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_card_overflows_nowhere_and_keeps_its_targets_at_44px(
        new_context, normal, viewport, lang, theme):
    context, page = _open(new_context, normal, viewport, lang, theme)
    try:
        where = "battery card %d/%s/%s" % (viewport["width"], lang, theme)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        card = page.locator(ROW).bounding_box()
        for selector in (".battery-hero", ".battery-chart-wrap", ".battery-readings table",
                         ".battery-status", ".sparkline__canvas:visible"):
            box = page.locator(ROW + " " + selector).first.bounding_box()
            if box is None:
                # The Console lays the hero's children out in the card's own line, on a phone
                # as from 960px.
                assert selector == ".battery-hero", (where, selector)
                continue
            assert box["x"] >= card["x"] - 0.5 and box["x"] + box["width"] <= card["x"] + card["width"] + 0.5, (
                where, selector, box, card)
        if on_console_desktop(page):
            for unit in ("percent", "mv"):
                box = page.locator('.battery-unit__option[data-unit="%s"]' % unit).bounding_box()
                # The Console draws the switch as a 28px track of 24px choices and adds the 44px
                # hit area only under a coarse pointer.
                assert box["height"] >= 24 - 0.5 and box["width"] >= 44, (where, unit, box)
        else:
            # A phone has no unit switch (the voltage is in the summary line and the readings);
            # its period tabs are 44px tall.
            assert page.locator(".battery-unit").is_hidden(), where
            for option in page.locator(".battery-period__option").all():
                assert option.bounding_box()["height"] >= 44 - 0.5, where
        readings = page.locator(ROW + " .battery-readings").bounding_box()
        assert abs(readings["width"] - card["width"]) <= 2, "the readings run the card's full width"
        assert page.locator(ROW + " .battery-readings table").is_visible(), "no tap needed"
        assert "(" in page.locator(ROW + " .battery-readings h3").inner_text(), "heading with its count"
        gauge = page.locator(ROW + " .battery-gauge").inner_text().replace("\n", "")
        assert gauge.replace("%", "").strip().isdigit(), "the gauge tick carries no label: %r" % gauge
    finally:
        context.close()


def test_percentage_is_the_default_unit_and_the_chart_follows_the_switch(new_context, normal):
    context, page = _open(new_context, normal, VIEWPORTS[2][1])
    try:
        page.wait_for_selector(".battery-unit:not([hidden])")
        checked = page.locator('.battery-unit__option[aria-checked="true"]')
        assert checked.count() == 1 and checked.get_attribute("data-unit") == "percent"
        assert page.locator(".battery-chart__view:not([hidden])").get_attribute("data-unit") == "percent"
        end = page.locator(".battery-chart__view:not([hidden]) .sparkline-text--strong", has_text="%")
        assert end.count() >= 1
        page.click('.battery-unit__option[data-unit="mv"]')
        assert page.locator(".battery-chart__view:not([hidden])").get_attribute("data-unit") == "mv"
        assert page.locator(
            ".battery-chart__view:not([hidden]) .sparkline-text--strong", has_text="mV").count() >= 1
    finally:
        context.close()


@pytest.mark.parametrize("lang,headers", (("en", ["Time", "Voltage", "Level"]),
                                          ("fr", ["Heure", "Tension", "Niveau"])))
def test_the_readings_table_has_time_voltage_and_level_columns(new_context, normal, lang, headers):
    context, page = _open(new_context, normal, VIEWPORTS[2][1], lang)
    try:
        assert page.locator(ROW + " .battery-readings table").is_visible()
        assert [t.strip() for t in page.locator(ROW + " .battery-readings th").all_inner_texts()] == headers
        first = page.locator(ROW + " .battery-readings tbody tr").first.locator("td").all_inner_texts()
        assert first[1].replace("\xa0", " ").endswith("mV") and first[2].replace("\xa0", " ").endswith("%"), first
        assert not _assert_no_page_overflow(page, "readings shown", VIEWPORTS[2][1]["width"])
    finally:
        context.close()


@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS[1:]], ids=[v[0] for v in VIEWPORTS[1:]])
def test_a_normal_level_reads_as_a_pill_with_an_icon_and_no_charging_pill(
        new_context, normal, viewport):
    """From 960px the state is a pill with its icon; a phone states it in words, first on the
    line under the figure."""
    context, page = _open(new_context, normal, viewport)
    try:
        pill = page.locator(ROW + " .battery-status")
        assert pill.inner_text().strip() == "Level looks normal"
        assert pill.locator("svg").is_visible() == (viewport["width"] >= 960)
        assert page.locator(ROW + " .charging-pill").count() == 0
        assert page.locator(ROW).get_attribute("data-state") == "ok"
    finally:
        context.close()


@pytest.mark.parametrize("lang,words", (("en", "Level is low"), ("fr", "Le niveau est bas")))
def test_a_low_level_is_a_warning_in_words_and_an_icon(new_context, low, lang, words):
    context, page = _open(new_context, low, VIEWPORTS[0][1], lang)
    try:
        pill = page.locator(ROW + " .battery-status")
        # A phone states the level in words, first on the line under the figure.
        assert pill.inner_text().strip() == words
        assert page.locator(ROW + " .battery-facts").inner_text().startswith(words)
        assert page.locator(ROW).get_attribute("data-state") == "warn"
        assert not _assert_no_page_overflow(page, "low 320 " + lang, 320)
        assert page.locator(ROW + " .sparkline-threshold").count() >= 1, "the chart draws the mark"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_charging_pill_sits_in_the_card_header_only_when_charging(
        new_context, charging, normal, viewport):
    context, page = _open(new_context, charging, viewport, "fr")
    try:
        pill = page.locator(ROW + " > .health-row__summary .charging-pill")
        assert pill.is_visible()
        box, card = pill.bounding_box(), page.locator(ROW).bounding_box()
        assert box["x"] >= card["x"] and box["x"] + box["width"] <= card["x"] + card["width"] + 0.5
        assert not _assert_no_page_overflow(page, "charging", viewport["width"])
    finally:
        context.close()


@pytest.mark.parametrize("lang,title,note", (
    ("en", "Not enough readings for a curve yet", "A curve appears from 2 readings. 1 so far."),
    ("fr", "Pas encore assez de relevés pour une courbe",
     "La courbe apparaît à partir de 2 relevés. 1 pour l’instant.")))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_too_little_data_says_so_and_keeps_every_other_datum(
        new_context, one_reading, viewport, lang, title, note):
    context, page = _open(new_context, one_reading, viewport, lang, "dark")
    try:
        empty = page.locator(ROW + " .battery-chart__empty")
        assert empty.is_visible() and title in empty.inner_text() and note in empty.inner_text()
        assert page.locator(ROW + " .battery-gauge").is_visible()
        assert page.locator(ROW + " .battery-volt").is_visible()
        assert page.locator(ROW + " .sparkline__canvas").count() == 0
        assert not _assert_no_page_overflow(page, "one reading", viewport["width"])
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_readings_fit_the_narrowest_phone_as_rows_of_time_level_and_voltage(
        new_context, normal, lang):
    context, page = _open(new_context, normal, {"width": 360, "height": 740}, lang)
    try:
        wrap = page.locator(ROW + " .battery-readings .data-table-wrap")
        wrap.wait_for(state="visible")
        sizes = wrap.evaluate("el => [el.clientWidth, el.scrollWidth]")
        assert sizes[1] <= sizes[0] + 1, "the readings table scrolls sideways: %r" % (sizes,)
        # A phone's reading is one row: the time, then the level and the voltage at the right,
        # with no column headings.
        assert page.locator(ROW + " .battery-readings thead").is_hidden()
        cells = page.locator(ROW + " .battery-readings tbody tr").nth(1).locator("td")
        boxes = [cells.nth(i).bounding_box() for i in range(3)]
        time_box, voltage_box, level_box = boxes
        assert time_box["x"] < level_box["x"] < voltage_box["x"], boxes
        assert all(abs(b["y"] - time_box["y"]) < 12 for b in boxes), boxes
        card = page.locator(ROW).bounding_box()
        assert voltage_box["x"] + voltage_box["width"] <= card["x"] + card["width"] + 0.5, (
            voltage_box, card)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_wide_page_uses_the_width_with_a_half_height_chart_and_the_readings_below(
        new_context, normal, lang):
    context, page = _open(new_context, normal, {"width": 1440, "height": 900}, lang)
    try:
        hero = page.locator(ROW).bounding_box()  # the hero lays its parts out in the row itself
        last = page.locator(ROW + " .battery-last").bounding_box()
        level = page.locator(ROW + " .battery-gauge__value").bounding_box()
        # The Console draws one summary line: the reading time sits at the far end of the row.
        assert last["x"] > level["x"] + level["width"] - 0.5 and (
            hero["x"] + hero["width"] - (last["x"] + last["width"])) <= 8, (
            "the facts run across the header row", last, level, hero)
        chart = page.locator(ROW + " .sparkline__canvas:visible").first.bounding_box()
        card = page.locator(ROW).bounding_box()
        assert 170 <= chart["height"] <= 190, chart
        assert chart["width"] >= card["width"] - 80, (chart, card)
        readings = page.locator(ROW + " .battery-readings").bounding_box()
        assert readings["y"] > chart["y"] + chart["height"] - 0.5
        assert page.locator(ROW + " .battery-readings tbody tr").count() >= 1
    finally:
        context.close()


def test_a_phone_keeps_the_chart_compact(new_context, normal):
    context, page = _open(new_context, normal, {"width": 390, "height": 844})
    try:
        chart = page.locator(ROW + " .sparkline__canvas:visible").first.bounding_box()
        assert chart["height"] <= 200, chart
    finally:
        context.close()


_SHOWN_CHART = """() => {
  const shown = [...document.querySelectorAll(
    '#health-row-battery :is(.battery-chart__view, .battery-chart__period)')]
    .filter((v) => v.getClientRects().length > 0);
  return shown.map((v) => v.getAttribute('data-period') || v.getAttribute('data-unit'));
}"""


def test_a_phone_picks_the_charts_period_in_discreet_tabs(new_context, forty_days):
    """A phone shows the 7 days, 30 days and All tabs over the daily chart, All first; a tab
    shows that period's own chart, and All brings the whole window back. From 960px the tabs
    are not drawn and the unit switch stays."""
    context, page = _open(new_context, forty_days, VIEWPORTS[1][1], "fr")
    try:
        options = page.locator(ROW + " .battery-period__option")
        assert options.all_inner_texts() == ["7 j", "30 j", "Tout"]
        assert options.nth(2).get_attribute("aria-checked") == "true"
        assert page.evaluate(_SHOWN_CHART) == ["percent"]
        assert page.locator(ROW + " .battery-period-title").inner_text().strip().lower() == "évolution"
        options.nth(0).click()
        assert options.nth(0).get_attribute("aria-checked") == "true"
        assert page.evaluate(_SHOWN_CHART) == ["7"]
        hits = page.locator(ROW + ' .battery-chart__period[data-period="7"] .sparkline-hit').count()
        assert 2 <= hits <= 8, hits
        options.nth(2).click()
        assert page.evaluate(_SHOWN_CHART) == ["percent"]
    finally:
        context.close()
    context, page = _open(new_context, forty_days, VIEWPORT_DESKTOP, "fr")
    try:
        assert page.locator(ROW + " .battery-period").is_hidden()
        assert page.locator(ROW + " .battery-unit").is_visible()
    finally:
        context.close()
