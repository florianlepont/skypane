# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the airlines still to illustrate, which are rows of the one Editor list:
a badge with the number of pictures an airline needs, a tap-sized "Choose type" button for an
airline with no sighting that asks the type first, the add button of a seen family in the opened
row fixing the family, an upload that clears the badge, the "To illustrate" chip and the search
agreeing with the rows, and no horizontal overflow on a phone. English and French, light and dark,
at 360, 390 and 1280 px; without a script an airline to illustrate offers a plain upload form."""
import os
import re

import animation_settle
import pytest
from skypane_default_frame import frame_dir

from companion import auth
from companion.browser.test_browser_airline_helpers import seed_airline_editor
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, _assert_no_page_overflow, _login, _no_js_page,
)
from companion.browser.test_browser_console_helpers import tap_floor
from server import history_db
from server.plane import illustrations, manual_resolutions

pytestmark = pytest.mark.browser

_PNG = os.path.join(illustrations.ILLUSTRATION_DIR, "vueling-airlines.png")
_SETTLED = animation_settle.SETTLED_APART_FROM_TOASTS
GROUP = "table:not(.airlines-table--gaps) tbody.airline-group"
TODO = GROUP + ":has(.airlines-todo)"
ASKING = GROUP + ":has(.airlines-ask)"
DIALOG = "#panel-lookup-dialog"
SIZES = ((360, 740), (390, 844), (1280, 900))
CHIP = {"en": "To illustrate", "fr": "À illustrer"}
SIGHTINGS = (("Emirates", "A388", 4), ("Emirates", "B77W", 2), ("Korean Air", "AN24", 1))


def _seed(state_dir):
    from datetime import datetime, timedelta, timezone
    seed_airline_editor(state_dir)
    manual_resolutions.add_entry(state_dir, "ZPH", "Zephyr Air")
    now = datetime.now(timezone.utc)
    number = 0
    with history_db.open_db(frame_dir(state_dir)) as conn:
        for airline, code, count in SIGHTINGS:
            for _ in range(count):
                number += 1
                history_db.record_runway_event(
                    conn, ts=(now - timedelta(hours=number)).isoformat(), hex="bm%04d" % number,
                    callsign="XXX%03d" % number, aircraft_type=code,
                    confirmed_state="departing", airline=airline)


def _open(new_context, server, size, lang="en", theme="light"):
    context = new_context(viewport={"width": size[0], "height": size[1]}, color_scheme=theme)
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url("/airlines/manage"))
    page.wait_for_function(_SETTLED, timeout=15000)
    return context, page


def _rows(page):
    return page.locator(TODO).count()


def _chip_count(page, lang="en"):
    chip = page.locator("label.filter-chip", has_text=CHIP[lang])
    return int(chip.locator(".filter-chip__count").inner_text())


@pytest.mark.parametrize("lang,theme,size", (
    ("en", "light", SIZES[0]), ("fr", "dark", SIZES[1]), ("fr", "light", SIZES[2]),
    ("en", "dark", SIZES[2]), ("fr", "light", SIZES[0])))
def test_an_airline_to_illustrate_is_a_row_with_a_badge_and_a_tap_sized_button(
        new_context, make_app_server, lang, theme, size):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, size, lang, theme)
    try:
        assert _chip_count(page, lang) == _rows(page) > 0
        assert page.locator("#airlines-missing").count() == 0
        assert not _assert_no_page_overflow(page, "airlines to illustrate", size[0])
        badge = page.locator(TODO + " .airlines-todo").first.inner_text()
        assert re.match(r"^\d+ (to illustrate|à illustrer)$", badge), badge
        boxes = page.evaluate(
            """sel => [...document.querySelectorAll(sel + ' .airlines-ask .airlines-act')].filter(
              e => e.getClientRects().length).map(e => { const b = e.getBoundingClientRect();
                     return [b.width, b.height, b.left, b.right]; })""", GROUP)
        floor = tap_floor(page, 44) - 0.5
        assert boxes and all(w >= floor and h >= floor for w, h, _l, _r in boxes), boxes
        assert all(left >= 0 and right <= size[0] + 0.5 for _w, _h, left, right in boxes), boxes
    finally:
        context.close()


def test_the_chip_count_agrees_with_the_rows_and_follows_the_filter(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, SIZES[2])
    try:
        rows = _rows(page)
        labels = page.locator(".filter-chip__text").all_inner_texts()
        counts = [int(c) for c in page.locator(".filter-chip__count").all_inner_texts()]
        chips = dict(zip(labels, counts))
        assert chips[CHIP["en"]] == rows
        groups = page.locator(GROUP).count()
        gaps = page.locator("tbody.airline-group--gap").count()
        assert counts[0] == groups + gaps, (counts, groups, gaps)
        page.locator("label.filter-chip", has_text=CHIP["en"]).click()
        page.wait_for_function(
            "n => document.querySelectorAll('%s:not([hidden])').length === n" % TODO.replace("'", ""),
            arg=rows, timeout=10000)
        assert page.locator(GROUP + ":not([hidden]):not(:has(.airlines-todo))").count() == 0
        page.locator("label.filter-chip", has_text="All").first.click()
        page.locator("input[type=search]").fill("emirates")
        page.wait_for_function(
            "() => [...document.querySelectorAll('%s')].filter(g => !g.hidden).length === 1" % GROUP,
            timeout=10000)
        assert "Emirates" in page.locator(GROUP + ":not([hidden])").first.inner_text()
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_a_seen_family_row_opens_the_dialog_with_the_family_fixed(new_context, make_app_server, lang):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, SIZES[2], lang)
    try:
        group = page.locator(GROUP, has_text="Emirates").first
        group.locator(".airlines-expand > summary").click()
        row = group.locator(".airlines-subrow", has_text="A388")
        row.locator(".airlines-act-gate .airlines-act").click()
        dialog = page.locator(DIALOG)
        dialog.wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        assert dialog.locator(".lightbox__caption").inner_text() == "Emirates · A388"
        chip = dialog.locator("[data-upload-type-chip]")
        assert chip.is_visible() and chip.inner_text().startswith("Airbus A380")
        assert dialog.locator("#airline_artwork_type").is_hidden()
        assert dialog.locator(".lightbox__upload").is_disabled()
    finally:
        context.close()


def test_the_airline_without_sighting_asks_the_type_and_an_upload_clears_its_badge(
        new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, SIZES[2])
    try:
        before = _rows(page)
        row = page.locator(ASKING).first
        name = row.locator(".airlines-name").inner_text().strip()
        row.locator(".airlines-ask .airlines-act").click()
        dialog = page.locator(DIALOG)
        dialog.wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        select = dialog.locator("#airline_artwork_type")
        assert select.is_visible() and dialog.locator("[data-upload-type-chip]").is_hidden()
        dialog.locator("#manual-illustration-input-dialog").set_input_files(_PNG)
        assert dialog.locator(".lightbox__upload").is_disabled()
        select.select_option("A333")
        page.wait_for_function(
            "() => !document.querySelector('.lightbox__upload').disabled", timeout=10000)
        with page.expect_navigation():
            dialog.locator(".lightbox__upload").click()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert _rows(page) == before - 1 == _chip_count(page)
        assert page.locator(GROUP, has_text=name).first.locator(".airlines-todo").count() == 0
    finally:
        context.close()


def test_the_menu_of_a_hand_named_airline_opens_from_its_row(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, SIZES[1])
    try:
        row = page.locator(GROUP, has_text="Zephyr Air").first
        toggle = row.locator("summary.row-menu__toggle").first
        assert toggle.count() == 1
        toggle.click()
        assert row.locator(".row-menu__item", has_text="Rename").first.is_visible()
        assert row.locator("button.row-menu__item", has_text="Delete my name").first.is_visible()
        box = toggle.bounding_box()
        assert box["width"] >= 44 - 0.5 and box["height"] >= 44 - 0.5
        assert not _assert_no_page_overflow(page, "row menu", SIZES[1][0])
    finally:
        context.close()


def test_without_a_script_an_airline_to_illustrate_has_a_plain_upload_form(
        new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    with _no_js_page(
            new_context, server.base_url(), server.url("/airlines/manage")[len(server.base_url()):],
            viewport=VIEWPORT_DESKTOP) as page:
        asking = page.locator(ASKING)
        assert asking.count() > 0
        for index in range(asking.count()):
            row = asking.nth(index)
            assert row.locator(".airlines-ask .airlines-act-gate").is_hidden()
            assert row.locator(".airlines-ask form.airlines-art input[type=file]").count() == 1
        first = asking.first
        assert first.locator("select[name=default_type]").is_visible()
        assert first.locator("select").evaluate("s => s.required")
