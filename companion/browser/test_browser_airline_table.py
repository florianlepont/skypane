#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Console Airlines editor table: at 360 and 1280 px, in English and
French and in both themes, nothing overflows and every control (the chevron, the artwork, the "..."
menu, "Name it") is at least 44 px and owns its centre; the chevron expands the aircraft-type
sub-rows (one upload entry per type: Add artwork, or Change artwork when a picture exists);
"Rename" in the "..." menu opens a dialog (a bottom sheet on a phone, a centred card on a desktop)
that saves through the real route, and the menu resets the name; an unidentified prefix is one
compact row at the top named in a dialog, with no Ignore and no aircraft-type field; tapping a
thumbnail enlarges it; the "..." menu holds only its items and Escape closes it; the filter finds
an airline by name, type or prefix and its chips filter by kind. With scripts blocked the
chevron, the Rename dialog and the Upload button still work.

State is always waited for (settled page, owned centres, focus), never read right after an input.
"""
import os
import re

import animation_settle
import pytest

from companion import auth
from companion.browser.test_browser_airline_helpers import seed_airline_editor, show_every_airline
from companion.browser.test_browser_console_helpers import assert_hit_target, tap_floor
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow,
    _in_both_themes, _login, _no_js_page,
)
from server.plane import airline_default_types, illustrations, manual_resolutions

pytestmark = pytest.mark.browser

VIEWPORTS = (("360", VIEWPORT_MIN_SUPPORTED), ("1280", VIEWPORT_DESKTOP))
DIALOG = "#panel-lookup-dialog"
GAP = "tbody.airline-group--gap"
GAP_OPEN = GAP + " a[data-modal-open]"
GAP_DIALOG = GAP + " dialog"
GAP_NAME = GAP_DIALOG + ' input[name="airline_name"]'
FRANCE = "#airline-air-france"
FRANCE_NAME = FRANCE + " .airlines-name"
FRANCE_MENU = FRANCE + " .airlines-row .row-menu__toggle"
FRANCE_DIALOG = FRANCE + " dialog"
IBERIA = "#airline-iberia-airlines"
FRANCE_FIELD = FRANCE_DIALOG + ' input[name="airline_name"]'
TRANSAVIA = "#airline-transavia-france"
VISIBLE_GROUPS = "tbody.airline-group:not([hidden])"

_SETTLED = animation_settle.SETTLED_APART_FROM_TOASTS
_OWNS_CENTRE = (
    "sel => { const el = document.querySelector(sel); if (!el) return false;"
    " const r = el.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
    " return !!hit && (hit === el || el.contains(hit) || hit.contains(el)"
    " || hit.matches('details.airlines-expand > summary')); }")


_seed = seed_airline_editor
KNOWN_ROW = 'tbody.airline-group:has(.airlines-name:text-is("%s"))'


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=_seed, fake_providers=True)


def _settle(page, selector):
    page.locator(selector).first.wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)
    page.locator(selector).first.evaluate("el => el.scrollIntoView({block: 'center'})")
    page.wait_for_function(_OWNS_CENTRE, arg=selector, timeout=10000)


def _open(new_context, server, viewport, lang="en", **context_args):
    context = new_context(viewport=viewport, **context_args)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/airlines/manage")
    _settle(page, FRANCE_NAME)
    show_every_airline(page)
    return context, page


def _open_dialog(page, trigger, dialog):
    _settle(page, trigger)
    page.locator(trigger).click()
    page.locator(dialog).wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)


def _open_rename(page):
    _settle(page, FRANCE_MENU)
    page.locator(FRANCE_MENU).click()
    page.locator(FRANCE + " .airlines-row .row-menu__panel a.row-menu__item").click()
    page.locator(FRANCE_DIALOG).wait_for(state="visible")
    page.wait_for_function(_SETTLED, timeout=15000)


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_name_it_opens_a_sheet_on_a_phone_and_a_centred_card_on_a_desktop(
        new_context, server, name, viewport):
    """the name is typed in a dialog, not in the row: a bottom sheet on a phone (against the
    bottom edge), a centred card on a desktop, with the name field focused and no aircraft-type
    field"""
    context, page = _open(new_context, server, viewport)
    try:
        _open_dialog(page, GAP_OPEN, GAP_DIALOG)
        box = page.locator(GAP_DIALOG).bounding_box()
        width, height = viewport["width"], viewport["height"]
        if width < 700:
            assert box["y"] + box["height"] >= height - 1 and box["width"] >= width - 2, box
        else:
            assert abs(box["x"] + box["width"] / 2 - width / 2) < 2, box
            assert abs(box["y"] + box["height"] / 2 - height / 2) < 4, box
            assert 300 <= box["width"] <= 640, box
        assert page.evaluate(
            "sel => document.activeElement === document.querySelector(sel)", GAP_NAME)
        assert page.locator(GAP_DIALOG + " select").count() == 0
        page.keyboard.press("Escape")
        page.locator(GAP_DIALOG).wait_for(state="hidden")
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_table_fits_and_every_control_is_a_44px_target_in_both_themes(
        new_context, server, name, viewport, lang):
    context, page = _open(new_context, server, viewport, lang)
    try:
        wide = viewport["width"] >= 1120
        assert page.locator("thead").is_visible() == wide
        # The airline's pictures are on its type rows.
        _settle(page, TRANSAVIA + " .airlines-expand > summary")
        page.locator(TRANSAVIA + " .airlines-expand > summary").click()
        page.locator(TRANSAVIA + " .airlines-subrow").first.wait_for(state="visible")
        for _paint in _in_both_themes(page):
            page.wait_for_function(_SETTLED, timeout=15000)
            assert not _assert_no_page_overflow(page, "airlines", viewport["width"])
            for selector in (
                    TRANSAVIA + " .airlines-expand > summary",
                    TRANSAVIA + " .airlines-subrow a.airlines-thumb",
                    TRANSAVIA + " .airlines-row .row-menu__toggle",
                    GAP_OPEN):
                _settle(page, selector)
                assert_hit_target(page, selector, "airlines %s %s" % (name, lang))
    finally:
        context.close()


def test_an_unidentified_row_is_one_compact_line_plus_its_button_on_a_phone(new_context, server):
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        _settle(page, GAP_OPEN)
        row = page.locator(GAP + " .airlines-gap").bounding_box()
        button = page.locator(GAP_OPEN).bounding_box()
        assert row["height"] <= 130, row
        assert button["x"] + button["width"] <= VIEWPORT_MIN_SUPPORTED["width"], button
        assert not _assert_no_page_overflow(page, "gap", VIEWPORT_MIN_SUPPORTED["width"])
    finally:
        context.close()


def test_the_unidentified_prefix_is_a_compact_row_on_top_named_in_a_dialog(
        new_context, make_app_server):
    """the prefix is one compact row (prefix, what was seen, a Name it button): the name is typed
    in its dialog and Validate turns the row into an identified, hand-named one; no aircraft type
    is asked or stored"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        first = page.locator("tbody.airline-group").first
        assert "airline-group--gap" in first.get_attribute("class")
        assert "XYZ" in first.inner_text() and "5 views" in first.inner_text()
        assert page.locator(GAP + " .airlines-gap input").count() == 0
        assert page.locator(GAP_OPEN).inner_text() == "Name it"
        _open_dialog(page, GAP_OPEN, GAP_DIALOG)
        page.locator(GAP_NAME).fill("Xyz Wings")
        with page.expect_navigation():
            page.locator(GAP_DIALOG + " button[type=submit]").click()
        page.wait_for_function(
            "() => document.readyState === 'complete' && !document.querySelector("
            "'tbody.airline-group--gap')", timeout=15000)
        page.wait_for_function(_SETTLED, timeout=15000)
        assert page.locator(DIALOG + "[open]").count() == 0
        row = KNOWN_ROW % "Xyz Wings"
        assert page.locator(row).count() == 1
        assert page.locator(row + " .airlines-cell--prefixes").inner_text().strip().endswith("XYZ")
        assert page.locator(row + " .airlines-star").count() == 0
        assert "Named by hand" not in page.locator(row).inner_text()
        saved = manual_resolutions.load_manual_resolutions(server.state_dir)
        assert saved["XYZ"]["airline_name"] == "Xyz Wings"
        assert airline_default_types.load_default_types(server.state_dir) == {}
    finally:
        context.close()


def test_there_is_no_ignore_action_on_an_unidentified_prefix(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        _open_dialog(page, GAP_OPEN, GAP_DIALOG)
        assert page.locator("body").inner_text().count("Ignore") == 0
        assert page.locator(GAP + " button[type=reset]").count() == 0
        page.locator(GAP_NAME).fill("Never Saved Air")
        page.locator(GAP_DIALOG + " a.modal__dismiss").click()
        page.locator(GAP_DIALOG).wait_for(state="hidden")
        assert "XYZ" not in manual_resolutions.load_manual_resolutions(server.state_dir)
    finally:
        context.close()


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_chevron_expands_the_aircraft_type_sub_rows(new_context, server, name, viewport):
    """one sub-row per type seen or pictured, every one editable: an A320 (a picture of its own: a
    tappable thumbnail, Change artwork), a B738 (the same picture slot as the airline's legacy
    B737 picture: one row with that picture) and an A333 (seen, no picture of its own: the default
    type's picture, Add artwork); a type with nothing to set or delete has no menu; a mouse click
    and the keyboard both toggle it"""
    context, page = _open(new_context, server, viewport)
    try:
        chevron = TRANSAVIA + " .airlines-expand > summary"
        subrows = TRANSAVIA + " .airlines-subrow"
        _settle(page, chevron)
        assert page.locator(subrows).first.is_hidden()
        page.locator(chevron).click()
        page.locator(subrows).first.wait_for(state="visible")
        rows = page.locator(subrows)
        assert rows.count() == 3
        first, second, third = rows.nth(0), rows.nth(1), rows.nth(2)
        # The airline's row carries no picture: only its type rows do.
        assert page.locator(TRANSAVIA + " .airlines-row .airlines-thumb").count() == 0
        assert first.locator("th").inner_text().startswith("Airbus A320")
        assert first.locator("a.airlines-thumb").is_visible()
        assert first.locator(".row-menu__toggle").is_visible()
        assert "Uses the default" not in third.inner_text()
        assert third.locator(".airlines-act:visible").get_attribute("data-tip") == "Add artwork"
        assert first.locator(".airlines-act:visible").get_attribute("data-tip") == "Change artwork"
        assert second.locator(".airlines-act:visible").get_attribute("data-tip") == "Change artwork"
        assert "Own artwork" not in first.inner_text() + second.inner_text()
        assert second.locator("th").inner_text().startswith("Boeing 737")
        assert third.locator("th").inner_text().startswith("Airbus A330")
        assert second.locator("a.airlines-thumb").is_visible()
        if name == "1280":
            # A phone's type card leaves the views out, like the approved mockup.
            assert "2 views" in first.inner_text() and "1 view" in second.inner_text()
        page.locator(chevron).press("Enter")
        page.locator(subrows).first.wait_for(state="hidden")
        page.locator(chevron).press("Space")
        page.locator(subrows).first.wait_for(state="visible")
    finally:
        context.close()


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_an_opened_airline_does_not_overlap_the_next_row(new_context, server, name, viewport):
    context, page = _open(new_context, server, viewport)
    try:
        chevron = TRANSAVIA + " .airlines-expand > summary"
        _settle(page, chevron)
        page.locator(chevron).click()
        page.locator(TRANSAVIA + " .airlines-subrow").first.wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        overlaps = page.evaluate("""g => {
            const rows = [...document.querySelectorAll(g + ' tr'), ...(
                document.querySelector(g).nextElementSibling
                    ? document.querySelector(g).nextElementSibling.querySelectorAll('tr') : [])];
            const boxes = rows.map(r => r.getBoundingClientRect()).filter(b => b.height > 0);
            const bad = [];
            for (let i = 1; i < boxes.length; i++)
                if (boxes[i].top < boxes[i - 1].bottom - 1) bad.push([i, boxes[i - 1], boxes[i]]);
            return bad.length;
        }""", TRANSAVIA)
        assert overlaps == 0
    finally:
        context.close()


def test_opening_an_airline_among_the_full_list_is_quick(new_context, server):
    """with every airline of the list on the page (36 curated plus the named ones) the type rows
    of one airline are fetched and shown within a generous bound, and only that airline's rows
    were added to the page"""
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        assert page.locator("tbody.airline-group").count() >= 36
        before = page.locator(".airlines-subrow").count()
        chevron = TRANSAVIA + " .airlines-expand > summary"
        _settle(page, chevron)
        started = page.evaluate("() => performance.now()")
        page.locator(chevron).click()
        page.locator(TRANSAVIA + " .airlines-subrow").first.wait_for(state="visible")
        elapsed = page.evaluate("t => performance.now() - t", started)
        assert elapsed < 1500, elapsed
        assert page.locator(".airlines-subrow").count() == before + 3
    finally:
        context.close()


def test_renaming_opens_a_dialog_and_the_menu_resets_the_name(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        _open_rename(page)
        field = page.locator(FRANCE_FIELD)
        assert field.input_value() == "Air France"
        field.fill("Skyline Air")
        with page.expect_navigation():
            field.press("Enter")
        page.wait_for_function(
            "() => document.body.innerText.includes('Airline name saved')", timeout=15000)
        page.wait_for_function(_SETTLED, timeout=15000)
        renamed = "#airline-skyline-air"
        assert page.locator(renamed + " .airlines-name").inner_text() == "Skyline Air"
        _settle(page, renamed + " .airlines-row .row-menu__toggle")
        page.locator(renamed + " .airlines-row .row-menu__toggle").click()
        items = page.locator(renamed + " .airlines-row .row-menu__panel .row-menu__item")
        items.first.wait_for(state="visible")
        assert items.all_inner_texts() == [
            "Rename", "Reset to the original name"]
        with page.expect_navigation():
            items.nth(1).click()
        page.wait_for_function(
            "() => document.readyState === 'complete' && !document.querySelector("
            "'#airline-skyline-air')", timeout=15000)
        page.wait_for_function(_SETTLED, timeout=15000)
        assert page.locator(FRANCE_NAME).inner_text() == "Air France"
    finally:
        context.close()


def test_a_refused_name_returns_with_the_dialog_open_on_that_airline(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        _open_rename(page)
        page.evaluate("() => document.querySelector('%s').removeAttribute('maxlength')" % FRANCE_FIELD)
        field = page.locator(FRANCE_FIELD)
        field.fill("x" * 101)
        with page.expect_navigation():
            field.press("Enter")
        page.wait_for_function(
            "() => location.search.includes('sheet=air-france')", timeout=15000)
        page.wait_for_function(_SETTLED, timeout=15000)
        page.locator(FRANCE_DIALOG).wait_for(state="visible")
        page.wait_for_function(
            "sel => document.activeElement === document.querySelector(sel)", arg=FRANCE_FIELD,
            timeout=10000)
        assert page.locator(FRANCE_FIELD).input_value() == "Air France"
        assert page.locator(".toast").count() >= 1
    finally:
        context.close()


def _open_types(page, group):
    """Expand the aircraft-type rows of the airline `group`."""
    chevron = group + " .airlines-expand > summary"
    _settle(page, chevron)
    page.locator(chevron).click()
    page.locator(group + " .airlines-subrow").first.wait_for(state="visible")


def test_the_artwork_uploads_through_the_real_routes_for_an_airline_and_a_type(
        new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    png = os.path.join(illustrations.ILLUSTRATION_DIR, "vueling-airlines.png")
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    requested = []
    page.on("request", lambda request: requested.append(request.url))
    try:
        _open_types(page, IBERIA)
        form = page.locator('form[action*="/illustration/iberia-airlines.png"]')
        assert "csrf_token" not in form.get_attribute("action")
        assert form.get_attribute("action").endswith("?default_type=A320")
        assert form.locator('input[name="csrf_token"]').get_attribute("value")
        with page.expect_navigation():
            form.locator("input[type=file]").set_input_files(png)
        assert [url for url in requested if "csrf_token" in url] == []
        page.locator(".toast").first.wait_for(state="visible")
        assert os.path.isfile(os.path.join(
            server.state_dir, illustrations.ILLUSTRATION_OVERRIDE_DIRNAME, "iberia-airlines.png"))
        page.wait_for_function(_SETTLED, timeout=15000)
        _settle(page, TRANSAVIA + " .airlines-expand > summary")
        page.locator(TRANSAVIA + " .airlines-expand > summary").click()
        slot = 'form[action*="/illustration/transavia-france-a320.png"] input[type=file]'
        page.locator(slot).wait_for(state="attached")
        with page.expect_navigation():
            page.locator(slot).set_input_files(png)
        page.locator(".toast").first.wait_for(state="visible")
        assert os.path.isfile(os.path.join(
            server.state_dir, illustrations.ILLUSTRATION_OVERRIDE_DIRNAME,
            "transavia-france-a320.png"))
    finally:
        context.close()


def test_a_refused_picture_names_its_airline_and_the_page_opens_on_that_row(
        new_context, make_app_server, tmp_path):
    server = make_app_server(seed=_seed, fake_providers=True)
    bad = tmp_path / "notes.txt"
    bad.write_text("not an image")
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        _open_types(page, IBERIA)
        form = page.locator('form[action*="/illustration/iberia-airlines.png"]')
        with page.expect_navigation():
            form.locator("input[type=file]").set_input_files(str(bad))
        page.locator(".toast").first.wait_for(state="visible")
        assert "Iberia Airlines: Couldn't use that file" in page.locator(".toast").first.inner_text()
        assert page.url.endswith("#airline-iberia-airlines")
        page.wait_for_function(
            "() => { const r = document.querySelector('#airline-iberia-airlines')"
            ".getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }",
            timeout=10000)
    finally:
        context.close()


def test_the_menu_holds_only_its_items_and_escape_closes_it(new_context, server):
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        group = TRANSAVIA + " .airlines-row"
        toggle = group + " .row-menu__toggle"
        _settle(page, toggle)
        page.locator(toggle).click()
        items = page.locator(group + " .row-menu__panel .row-menu__item")
        items.first.wait_for(state="visible")
        assert items.all_inner_texts() == ["Rename"]
        page.keyboard.press("Escape")
        page.wait_for_function(
            "sel => !document.querySelector(sel).open", arg=group + " details.row-menu", timeout=5000)
    finally:
        context.close()


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_menu_has_even_padding_and_44px_items(new_context, server, name, viewport):
    context, page = _open(new_context, server, viewport)
    try:
        _settle(page, FRANCE_MENU)
        page.locator(FRANCE_MENU).click()
        items = page.locator(FRANCE + " .airlines-row .row-menu__panel .row-menu__item")
        items.first.wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        measured = page.evaluate("""g => {
            const panel = document.querySelector(g + ' .row-menu__panel').getBoundingClientRect();
            const boxes = [...document.querySelectorAll(g + ' .row-menu__panel .row-menu__item')]
                .map(e => e.getBoundingClientRect());
            return {heights: boxes.map(b => b.height),
                    top: boxes[0].top - panel.top, bottom: panel.bottom - boxes[boxes.length - 1].bottom,
                    left: boxes[0].left - panel.left, right: panel.right - boxes[0].right};
        }""", FRANCE + " .airlines-row")
        assert all(h >= tap_floor(page) - 0.5 for h in measured["heights"]), measured
        edges = [measured[k] for k in ("top", "bottom", "left", "right")]
        assert max(edges) - min(edges) <= 6, measured
    finally:
        context.close()


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_tapping_a_thumbnail_enlarges_the_artwork_of_a_type(
        new_context, server, name, viewport):
    context, page = _open(new_context, server, viewport)
    try:
        _open_types(page, TRANSAVIA)
        thumbs = TRANSAVIA + " .airlines-subrow a.airlines-thumb"
        dialog = page.locator(DIALOG)
        _settle(page, thumbs)
        page.locator(thumbs).nth(0).click()
        dialog.wait_for(state="visible")
        assert "/illustration/transavia-france-a320.png" in dialog.locator(
            ".lightbox__image").get_attribute("src")
        assert dialog.locator(".lightbox__heading").inner_text() == "Transavia France"
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        page.locator(thumbs).nth(1).click()
        dialog.wait_for(state="visible")
        assert "/illustration/transavia-france.png" in dialog.locator(
            ".lightbox__image").get_attribute("src")
    finally:
        context.close()


_NAMES = VISIBLE_GROUPS + " .airlines-row .airlines-name--fixed"


def _visible_group_count_is(page, count):
    page.wait_for_function(
        "n => document.querySelectorAll("
        "'tbody.airline-group:not([hidden])').length === n",
        arg=count, timeout=5000)


def test_the_filter_finds_an_airline_by_name_type_or_prefix(new_context, server):
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        field = page.locator("[data-filter-input]")
        total = page.locator("tbody.airline-group").count()
        for text, expected, groups in (("tfv", ["Transavia France"], 1), ("b738", ["Transavia France"], 1),
                                       ("tap portugal", ["TAP Air Portugal"], 1)):
            field.fill(text)
            _visible_group_count_is(page, groups)
            assert page.locator(_NAMES).all_inner_texts() == expected, text
        field.fill("zzzz-nothing")
        _visible_group_count_is(page, 0)
        page.locator("[data-filter-empty]").wait_for(state="visible")
        field.fill("")
        _visible_group_count_is(page, total)
        page.locator("[data-filter-empty]").wait_for(state="hidden")
    finally:
        context.close()


def _chip(page, label):
    return page.locator("label.filter-chip", has_text=label).first


def _choose(page, label):
    """Pick a chip: its own tab, or, on the Console desktop where the last two chips live in the
    "More filters" menu, that menu's button."""
    chip = _chip(page, label)
    if chip.is_visible():
        chip.click()
        return
    page.locator(".filter-more__toggle").click()
    page.locator("[data-chip-pick]", has_text=re.compile("^%s( \\d+)?$" % label)).click()


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_chips_filter_by_kind_and_clearing_restores_every_row(
        new_context, server, name, viewport):
    """the chips carry their counts: Unidentified shows the prefix rows, To illustrate the airlines
    of the list that still need a picture, Seen and Not seen yet split the airlines of the list by
    sightings; All counts the prefix rows and the airlines and brings everything back"""
    context, page = _open(new_context, server, viewport)
    try:
        tables = page.locator("tbody.airline-group").count()
        total = tables
        labels = page.locator(".filter-chip__text").all_inner_texts()
        counts = [int(count) for count in page.locator(".filter-chip__count").all_inner_texts()]
        assert labels[:2] == ["All", "Unidentified"], labels
        assert counts[0] == total and counts[1] == 1, counts
        known = counts[2]
        seen, unseen = counts[3], counts[4]
        assert len(counts) == 5 and known >= 1 and seen >= 1, counts
        assert seen + unseen == tables - 1, counts
        assert known == page.locator("tbody.airline-group:has(.airlines-todo)").count(), counts
        assert labels[2] == "To illustrate", labels
        _chip(page, "Unidentified").click()
        _visible_group_count_is(page, 1)
        assert page.locator(GAP).is_visible()
        _choose(page, "Seen")
        _visible_group_count_is(page, seen)
        assert page.locator(TRANSAVIA).is_visible() and page.locator(GAP).is_hidden()
        _choose(page, "Not seen yet")
        _visible_group_count_is(page, unseen)
        assert page.locator(TRANSAVIA).is_hidden()
        _chip(page, "To illustrate").click()
        _visible_group_count_is(page, known)
        assert page.locator("tbody.airline-group:not([hidden]):has(.airlines-todo)").count() == known
        assert "Lufthansa" in page.locator(
            "tbody.airline-group:not([hidden]) .airlines-name").all_inner_texts()
        _chip(page, "All").click()
        _visible_group_count_is(page, total)
    finally:
        context.close()


def test_a_needs_artwork_airline_opens_the_add_artwork_step(new_context, server):
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        button = '#airline-lufthansa .airlines-ask .airlines-act'
        _settle(page, button)
        page.locator(button).click()
        dialog = page.locator(DIALOG)
        dialog.wait_for(state="visible")
        assert "Lufthansa" in dialog.inner_text()
        assert dialog.locator(".resolve-upload-zone").is_visible()
        assert page.locator("#airline-lufthansa .airlines-todo").count() == 1
    finally:
        context.close()


def test_without_scripts_the_chevron_the_rename_dialog_and_the_upload_button_work(
        new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    with _no_js_page(
            new_context, server.base_url(), "/airlines/manage", viewport=VIEWPORT_DESKTOP,
            reduced_motion="reduce") as page:
        _settle(page, FRANCE_NAME)
        # Without a script the type rows come with the page's "show every
        # airline's types" view.
        with page.expect_navigation():
            page.get_by_role("link", name="Show the aircraft types of every airline").click()
        chevron = TRANSAVIA + " .airlines-expand > summary"
        _settle(page, chevron)
        page.locator(chevron).click()
        page.locator(TRANSAVIA + " .airlines-subrow").first.wait_for(state="visible")
        upload = TRANSAVIA + ' form[action*="/illustration/transavia-france-a320.png"] .airlines-art__upload'
        assert page.locator(upload).is_visible()
        page.locator(FRANCE_MENU).click()
        page.locator(FRANCE + " .airlines-row .row-menu__panel a.row-menu__item").click()
        page.locator(FRANCE_FIELD).wait_for(state="visible")
        page.locator(FRANCE_FIELD).fill("Skyline Air")
        with page.expect_navigation():
            page.locator(FRANCE_DIALOG + " button[type=submit]").click()
        page.wait_for_url("**/airlines/manage?flash=airline_renamed")
        assert page.locator("#airline-skyline-air .airlines-name").inner_text() == "Skyline Air"


# A name is never cut, except next to its "to illustrate" badge: there a long name is cut with an
# ellipsis so the badge keeps the name's line (its full text stays in the row).
_CLIPPED_NAMES = (
    "() => [...document.querySelectorAll('tbody.airline-group:not([hidden]) .airlines-row"
    " .airlines-name--fixed')]"
    ".filter(n => !n.parentElement.querySelector('.airlines-todo')"
    " && n.scrollWidth > n.clientWidth + 1).map(n => n.textContent)")
_BADGES_OFF_THE_NAME_LINE = (
    "() => [...document.querySelectorAll('tbody.airline-group:not([hidden]) .airlines-row"
    " .airlines-todo')].filter(b => {"
    " const name = b.parentElement.querySelector('.airlines-name--fixed').getBoundingClientRect();"
    " const badge = b.getBoundingClientRect(); const box = b.parentElement.getBoundingClientRect();"
    " return b.scrollWidth > b.clientWidth + 1 || Math.abs(badge.top - name.top) > 4"
    " || badge.right > box.right + 1; }).map(b => b.parentElement.textContent)")
_WRAPPED_CELLS = (
    "() => [...document.querySelectorAll('.airlines-row .airlines-cell--views,"
    " .airlines-row .airlines-cell--seen')].filter(td => {"
    " const tops = new Set();"
    " const walker = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);"
    " for (let n = walker.nextNode(); n; n = walker.nextNode()) {"
    "  if (!n.textContent.trim() || n.parentElement.closest('.visually-hidden')) continue;"
    "  const range = document.createRange(); range.selectNodeContents(n);"
    "  for (const r of range.getClientRects()) if (r.width > 0) tops.add(Math.round(r.top)); }"
    " return tops.size > 1; }).map(td => td.innerText)")


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_on_a_desktop_no_airline_name_is_clipped_and_counts_stay_on_one_line(
        new_context, server, lang):
    context, page = _open(new_context, server, VIEWPORT_DESKTOP, lang)
    try:
        page.wait_for_function(_SETTLED, timeout=15000)
        assert page.locator(VISIBLE_GROUPS).count() >= 30
        assert page.evaluate(_CLIPPED_NAMES) == []
        assert page.evaluate(_BADGES_OFF_THE_NAME_LINE) == []
        wrapped = page.evaluate(_WRAPPED_CELLS)
        assert wrapped == [], wrapped
    finally:
        context.close()


A333_ROW = TRANSAVIA + " .airlines-subrow:nth-child(5)"  # the airline row, the heading, A320, B738, then A333
_PNG = os.path.join(illustrations.ILLUSTRATION_DIR, "vueling-airlines.png")


def _audit_actions(state_dir):
    from server import fleet_db
    conn = fleet_db.connect(state_dir)
    try:
        return [row["action"] for row in fleet_db.list_audit(conn, "all", 50, 0)]
    finally:
        conn.close()


def _add_a333_artwork_through_the_dialog(page):
    """"Add artwork" of the A333 row opens the add-illustration dialog with the type fixed
    (a chip, no select); the picture is chosen there and Upload sends it."""
    page.locator(A333_ROW + " .airlines-act:visible").click()
    dialog = page.locator("#panel-lookup-dialog")
    dialog.wait_for(state="visible")
    assert dialog.locator(".lightbox__heading").inner_text() == "Add an illustration"
    assert dialog.locator(".lightbox__caption").inner_text() == "Transavia France · A333"
    assert dialog.locator("[data-upload-type-chip]").inner_text() == "Airbus A330"
    assert dialog.locator("#airline_artwork_type").is_hidden()
    upload = dialog.locator(".lightbox__upload")
    assert upload.is_disabled()
    dialog.locator("#manual-illustration-input-dialog").set_input_files(_PNG)
    page.wait_for_function(
        "() => !document.querySelector('.lightbox__upload').disabled", timeout=10000)
    with page.expect_navigation():
        upload.click()


def _expand_transavia(page):
    chevron = TRANSAVIA + " .airlines-expand > summary"
    _settle(page, chevron)
    page.locator(chevron).click()
    page.locator(A333_ROW).wait_for(state="visible")


@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_a_type_row_is_given_a_picture_then_its_artwork_is_deleted(
        new_context, make_app_server, name, viewport):
    """a type that follows the default type's picture gets one through its one upload entry
    (Add artwork, then Change artwork); "Delete the artwork" in its menu removes it again and the
    row returns to the default type's picture; both are audited"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, viewport)
    try:
        _expand_transavia(page)
        slot = os.path.join(
            server.state_dir, illustrations.ILLUSTRATION_OVERRIDE_DIRNAME,
            "transavia-france-a330.png")
        assert not os.path.exists(slot)
        # A type with no picture has no menu: it cannot be the default yet.
        assert page.locator(A333_ROW + " .row-menu__toggle").count() == 0
        _add_a333_artwork_through_the_dialog(page)
        page.wait_for_function(_SETTLED, timeout=15000)
        assert os.path.isfile(slot)
        _expand_transavia(page)
        assert page.locator(A333_ROW + " a.airlines-thumb").is_visible()
        assert "Own artwork" not in page.locator(A333_ROW).inner_text()
        assert page.locator(A333_ROW + " .airlines-act:visible").get_attribute("data-tip") == "Change artwork"
        toggle = A333_ROW + " .row-menu__toggle"
        _settle(page, toggle)
        page.locator(toggle).click()
        delete = page.locator(A333_ROW + " .row-menu__panel button.row-menu__item", has_text="Delete the artwork")
        delete.wait_for(state="visible")
        with page.expect_navigation():
            delete.click()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert not os.path.exists(slot)
        _expand_transavia(page)
        assert "Uses the default" not in page.locator(A333_ROW).inner_text()
        assert page.locator(A333_ROW + " .airlines-act:visible").get_attribute("data-tip") == "Add artwork"
        assert "airline.artwork_delete" in _audit_actions(server.state_dir)
    finally:
        context.close()


def test_the_type_menu_sets_the_default_type_and_deletes_only_an_uploaded_picture(
        new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        _expand_transavia(page)
        items = page.locator(A333_ROW + " .row-menu__panel .row-menu__item")
        assert page.locator(A333_ROW + " .row-menu__toggle").count() == 0
        _add_a333_artwork_through_the_dialog(page)
        page.wait_for_function(_SETTLED, timeout=15000)
        _expand_transavia(page)
        page.locator(A333_ROW + " .row-menu__toggle").click()
        items.first.wait_for(state="visible")
        assert items.all_inner_texts() == ["Set as default", "Delete the artwork"]
        with page.expect_navigation():
            items.nth(0).click()
        page.wait_for_function(_SETTLED, timeout=15000)
        _expand_transavia(page)
        star = A333_ROW + " .airlines-star"
        assert page.locator(star).get_attribute("aria-label") == "Default type"
        assert page.locator(star).inner_text().strip() == ""
        assert airline_default_types.load_default_types(server.state_dir) == {
            "transavia-france": "A333"}
        # The airline row shows the default type's code, no picture of its own.
        assert page.locator(TRANSAVIA + " .airlines-row .airlines-deftype").inner_text() == "A333"
        assert page.locator(
            TRANSAVIA + " .airlines-row .airlines-cell--art .airlines-thumb__image").count() == 0
        page.locator(A333_ROW + " .row-menu__toggle").click()
        items.first.wait_for(state="visible")
        assert items.all_inner_texts() == ["Remove as default", "Delete the artwork"]
        with page.expect_navigation():
            items.nth(1).click()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert not os.path.exists(os.path.join(
            server.state_dir, illustrations.ILLUSTRATION_OVERRIDE_DIRNAME,
            "transavia-france-a330.png"))
        assert {"airline.default_type", "airline.artwork_delete"} <= set(
            _audit_actions(server.state_dir))
        # The type left with no picture is no longer the default: the first type the airline
        # still has a picture for (alphabetically) takes over.
        assert airline_default_types.load_default_types(server.state_dir) == {
            "transavia-france": "A320"}
    finally:
        context.close()


@pytest.mark.parametrize("lang,set_label", (("en", "Set as default"),
                                              ("fr", "Image par défaut")))
@pytest.mark.parametrize("name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_only_a_type_with_a_picture_offers_to_be_the_default(
        new_context, make_app_server, name, viewport, lang, set_label):
    """the A320 of Transavia has a built-in picture and offers the default-type entry; the
    A333 has none and has no menu at all"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, viewport, lang)
    try:
        _expand_transavia(page)
        a320 = TRANSAVIA + " .airlines-subrow:nth-child(3)"
        assert page.locator(a320 + " .row-menu__toggle").count() == 1
        page.locator(a320 + " .row-menu__toggle").click()
        items = page.locator(a320 + " .row-menu__panel .row-menu__item")
        items.first.wait_for(state="visible")
        assert items.all_inner_texts() == [set_label]
        box = items.first.bounding_box()
        assert box["height"] >= tap_floor(page) - 0.5 and 0 <= box["x"] and box["x"] + box["width"] <= viewport["width"]
        assert page.locator(A333_ROW + " .row-menu__toggle").count() == 0
        assert page.locator(A333_ROW + " .row-menu__item").count() == 0
    finally:
        context.close()


def test_every_type_of_a_fully_identified_airline_is_editable(new_context, server):
    """Air France is a built-in airline with a name and a picture: none of its type rows is
    a dead end, each offers one upload entry"""
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        group = FRANCE
        chevron = group + " .airlines-expand > summary"
        _settle(page, chevron)
        page.locator(chevron).click()
        subrows = page.locator(group + " .airlines-subrow")
        subrows.first.wait_for(state="visible")
        for index in range(subrows.count()):
            row = subrows.nth(index)
            assert row.locator(".airlines-act:visible").count() == 1
            assert "Uses the default" not in row.inner_text()
    finally:
        context.close()


def test_naming_a_prefix_is_audited(new_context, make_app_server):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        _open_dialog(page, GAP_OPEN, GAP_DIALOG)
        page.locator(GAP_NAME).fill("Audit Air")
        with page.expect_navigation():
            page.locator(GAP_DIALOG + " button[type=submit]").click()
        page.wait_for_function(_SETTLED, timeout=15000)
        assert "airline.resolve" in _audit_actions(server.state_dir)
    finally:
        context.close()


def test_the_filter_chips_scroll_sideways_on_one_line_on_a_phone(new_context, server):
    """the chips never wrap on a phone: one line that scrolls sideways with no scrollbar drawn,
    still a labelled radio group the arrow keys move through (the focused chip is scrolled into
    view); a wide screen sets them as text tabs on the search field's line, the search at the right"""
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        group = "fieldset.filter-bar__chips--scroll"
        # The two chips after the third live in the "More filters" menu, like on a wide screen.
        tops = page.locator(group + " label.filter-chip:visible").evaluate_all(
            "els => els.map(e => Math.round(e.getBoundingClientRect().top))")
        assert len(tops) == 3 and len(set(tops)) == 1, tops
        metrics = page.locator(group).evaluate(
            "e => ({scroll: e.scrollWidth, client: e.clientWidth, bar: getComputedStyle(e).scrollbarWidth,"
            " overflow: getComputedStyle(e).overflowX, legend: e.querySelector('legend').textContent})")
        assert metrics["scroll"] > metrics["client"] and metrics["overflow"] == "auto", metrics
        assert metrics["bar"] == "none" and metrics["legend"], metrics
        last = page.locator(group + " label.filter-chip:visible input").last
        page.locator(group + " input").first.focus()
        for _ in range(2):
            page.keyboard.press("ArrowRight")
        page.wait_for_function(
            "g => { const c = document.querySelector(g + ' input:checked').closest('label').getBoundingClientRect();"
            " return c.left >= 0 && c.right <= innerWidth + 1; }", arg=group, timeout=5000)
        assert last.is_checked()
        _assert_no_page_overflow(page, "the scrolling chips")
    finally:
        context.close()
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        # The two chips after the third live in the "More filters" menu here, not on the line.
        tops = page.locator("fieldset.filter-bar__chips--scroll label.filter-chip:visible").evaluate_all(
            "els => els.map(e => Math.round(e.getBoundingClientRect().top))")
        search = page.locator(".filter-bar__search").bounding_box()
        chips = page.locator("fieldset.filter-bar__chips--scroll").bounding_box()
        assert search["x"] >= chips["x"] + chips["width"] - 1, (search, chips)
        assert abs(chips["y"] - search["y"]) <= 12, (search, chips)
        assert len(set(tops)) == 1, tops
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_an_airline_row_on_a_phone_is_one_line_like_the_approved_mockup(
        new_context, server, lang):
    """the bold name over `AFR . A320 . 37 views` in small mono, the "..." menu at the right
    (an airline has no picture of its own: its types do), every control 44px and the row not
    taller than a compact line; opening it lists the aircraft types in cards"""
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED, lang=lang)
    try:
        row = TRANSAVIA + " .airlines-row"
        boxes = page.evaluate("""r => { const q = s => document.querySelector(r + ' ' + s).getBoundingClientRect();
            const row = document.querySelector(r).getBoundingClientRect();
            return {row: row.toJSON(), name: q('.airlines-name').toJSON(),
                    meta: q('.airlines-meta').toJSON(), menu: q('.row-menu__toggle').toJSON(),
                    metaText: document.querySelector(r + ' .airlines-meta').textContent}; }""", row)
        assert boxes["row"]["height"] <= 80, boxes["row"]
        assert page.locator(row + " .airlines-thumb").count() == 0
        assert boxes["name"]["right"] <= boxes["menu"]["left"] + 1
        assert boxes["name"]["bottom"] <= boxes["meta"]["top"] + 1, boxes
        assert boxes["menu"]["width"] >= 44 and boxes["menu"]["height"] >= 44
        middle = boxes["menu"]["top"] + boxes["menu"]["height"] / 2
        assert abs(middle - (boxes["row"]["top"] + boxes["row"]["height"] / 2)) <= 4, boxes
        assert re.fullmatch(r"\S+ \S+ · \S+ · \d+ \S+", boxes["metaText"]), boxes["metaText"]
        page.locator(TRANSAVIA + " .airlines-expand > summary").click()
        page.locator(TRANSAVIA + " .airlines-subrow").first.wait_for(state="visible")
        card = page.locator(TRANSAVIA + " .airlines-subrow").first.bounding_box()
        assert card["width"] >= 260 and card["height"] >= 100, card
    finally:
        context.close()
