# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the promote card on the fleet Versions page, at 360 and 1280 px in both
languages: the newest release leads in large type, the card and its list fit without sideways
scrolling, every row and the primary button meet the target floor, and a keyboard (with scripts
running or blocked) opens the list and picks an older release with the arrow keys. With scripts
running the button names the exact chosen release; blocked, it reads "the selected version"
instead of the newest, and either way the form submits to the confirmation page of the chosen
release."""
import json

import pytest
import release_policy_support as rps
from skypane_two_device_fleet import sim_hardware_env

from companion import auth
from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_release_policy_helpers import (
    HIT_FLOOR, ROUTE, SIM, VIEWPORTS, open_page)
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _no_js_page)
from companion.test_device_helpers import start_fleet_app
from server import atomic_io
from server.firmware import registry as firmware_registry

pytestmark = pytest.mark.browser

OLD, MID, NEW = "fw-v1.1.0", "fw-v1.2.0", "fw-v1.3.0"
CARD_ROUTE = "%s?type=%s" % (ROUTE, SIM)
TITLES = {"en": ("Promote %s", "Promote %s?"), "fr": ("Promouvoir %s", "Promouvoir %s ?")}
SELECTED = {"en": "Promote the selected version", "fr": "Promouvoir la version choisie"}


def _seed_releases(fleet):
    """The simulated type with three releases, nothing promoted, both frames on the oldest."""
    root = fleet.live.state_dir
    with sim_hardware_env():
        for number, version in enumerate((OLD, MID, NEW), start=1):
            rps.publish(
                root, version, notes=["Note of %s" % version], hardware_type=SIM,
                published_at="2026-11-0%dT09:00:00+00:00" % number,
                released_at="2026-11-1%dT09:00:00+00:00" % number)
        devices = {
            mac: {"fw_version": OLD, "reported_at": rps.NOW, "events": [], "hardware_type": SIM}
            for mac in (fleet.dev_a.mac, fleet.dev_b.mac)}
        atomic_io.atomic_write(
            firmware_registry.device_report_path(root),
            json.dumps({"schema": 1, "next_seq": 40, "devices": devices}))


@pytest.fixture(scope="module")
def promote_app(module_app_server_factory):
    return start_fleet_app(module_app_server_factory, seed_extra=_seed_releases)


@pytest.fixture
def writable_app(make_app_server):
    return start_fleet_app(make_app_server, seed_extra=_seed_releases)


def _open_card(new_context, app, viewport, lang):
    return open_page(new_context, app, viewport, lang, route=CARD_ROUTE)


def _inside(box, width, where):
    assert box is not None, where
    assert box["x"] >= -0.5 and box["x"] + box["width"] <= width + 0.5, (where, box)


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_card_leads_with_the_newest_release_and_fits(new_context, promote_app, viewport, lang):
    context, page = _open_card(new_context, promote_app, viewport, lang)
    try:
        where = "promote card %d/%s" % (viewport["width"], lang)
        width = viewport["width"]
        assert not _assert_no_page_overflow(page, where, width)
        _inside(page.locator(".promote").bounding_box(), width, where)
        version = page.locator(".promote-hero__version")
        assert version.inner_text() == NEW
        sizes = page.evaluate(
            "() => [getComputedStyle(document.querySelector('.promote-hero__version')).fontSize,"
            " getComputedStyle(document.querySelector('.promote-hero__facts')).fontSize]")
        if width >= 960:
            # The Console draws the newest release on one line with its mark, larger than its facts.
            assert float(sizes[0][:-2]) >= 16 and float(sizes[0][:-2]) > float(sizes[1][:-2]), sizes
        else:
            assert float(sizes[0][:-2]) >= 24 and float(sizes[0][:-2]) > 2 * float(sizes[1][:-2]), sizes
        button = page.locator(".promote-actions button")
        assert button.inner_text() == (TITLES[lang][0] % NEW)
        box = button.bounding_box()
        _inside(box, width, where)
        assert box["height"] >= tap_floor(page, HIT_FLOOR) - 0.5, (where, box)
        assert page.evaluate(
            "() => { const b = document.querySelector('.promote-actions button');"
            " return b.scrollWidth <= b.clientWidth; }"), (where, "the button label is clipped")
        summary = page.locator(".promote-more__summary").bounding_box()
        _inside(summary, width, where)
        assert summary["height"] >= HIT_FLOOR - 0.5, (where, summary)
        row = page.locator(".promote-critical").bounding_box()
        _inside(row, width, where)
        assert row["height"] >= HIT_FLOOR - 0.5, (where, row)
        assert page.locator(".promote-hero__eyebrow").inner_text() == (
            "Newest" if lang == "en" else "Dernière")
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_opened_list_fits_and_every_release_is_a_target(
        new_context, promote_app, viewport, lang):
    context, page = _open_card(new_context, promote_app, viewport, lang)
    try:
        where = "promote list %d/%s" % (viewport["width"], lang)
        page.locator(".promote-more__summary").click()
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        options = page.locator(".promote-opt")
        assert [options.nth(i).locator(".promote-opt__version").inner_text()
                for i in range(options.count())] == [NEW, MID, OLD]
        for index in range(options.count()):
            box = options.nth(index).bounding_box()
            _inside(box, viewport["width"], where)
            assert box["height"] >= HIT_FLOOR - 0.5, (where, index, box)
        assert options.nth(0).locator("input").is_checked()
        assert page.locator(".promote-opt input:checked").count() == 1
    finally:
        context.close()


def _choose_older_by_keyboard(page):
    """From the closed disclosure to the second release of the list, only with keys."""
    page.locator(".promote-more__summary").focus()
    page.keyboard.press("Enter")
    assert page.locator(".promote-more").evaluate("node => node.open")
    page.keyboard.press("Tab")
    assert page.evaluate("() => document.activeElement.value") == NEW
    page.keyboard.press("ArrowDown")
    assert page.evaluate("() => document.activeElement.value") == MID
    assert page.locator('input[name="version"]:checked').get_attribute("value") == MID


def _visible_button_text(page):
    return page.locator(".promote-actions button").inner_text()


def _assert_confirmation_of(page, lang, version):
    heading = page.locator("h1").first.inner_text().replace("\xa0", " ")
    assert heading == TITLES[lang][1] % version
    assert page.locator('form[action="/update/recommend"] input[name="version"]').get_attribute(
        "value") == version


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_a_keyboard_chooses_an_older_release_and_the_button_names_it(
        new_context, promote_app, lang):
    context, page = _open_card(new_context, promote_app, VIEWPORT_MIN_SUPPORTED, lang)
    try:
        assert _visible_button_text(page) == TITLES[lang][0] % NEW
        _choose_older_by_keyboard(page)
        assert _visible_button_text(page) == TITLES[lang][0] % MID
        assert page.locator(".promote-hero__version").inner_text() == NEW
        assert page.locator(".promote-opt:has(input:checked) .promote-opt__version").inner_text() == MID
        page.keyboard.press("ArrowUp")
        assert _visible_button_text(page) == TITLES[lang][0] % NEW
        assert not _assert_no_page_overflow(page, "promote older", 360)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_checking_a_release_makes_the_button_name_exactly_that_release(
        new_context, promote_app, viewport, lang):
    context, page = _open_card(new_context, promote_app, viewport, lang)
    try:
        where = "promote button %d/%s" % (viewport["width"], lang)
        assert _visible_button_text(page) == TITLES[lang][0] % NEW
        page.locator(".promote-more__summary").click()
        for version in (OLD, MID, NEW):
            page.locator(".promote-opt", has=page.locator('input[value="%s"]' % version)).click()
            assert _visible_button_text(page) == TITLES[lang][0] % version, (where, version)
            assert SELECTED[lang] not in page.locator(".promote-actions button").inner_text()
            assert not _assert_no_page_overflow(page, where, viewport["width"])
        button = page.locator(".promote-actions button")
        assert button.evaluate("b => b.scrollWidth <= b.clientWidth"), (where, "label clipped")
        with page.expect_navigation():
            page.locator(".promote-opt", has=page.locator('input[value="%s"]' % OLD)).click()
            button.click()
        _assert_confirmation_of(page, lang, OLD)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_choice_works_with_scripts_blocked_and_goes_to_its_confirmation(
        new_context, writable_app, lang):
    base = writable_app.server.base_url()
    with _no_js_page(
            new_context, base, CARD_ROUTE, VIEWPORT_MIN_SUPPORTED, reduced_motion="reduce",
            cookies=[{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}]) as page:
        assert _visible_button_text(page) == TITLES[lang][0] % NEW
        _choose_older_by_keyboard(page)
        assert _visible_button_text(page) == SELECTED[lang]
        page.locator(".promote-critical").click()
        assert page.locator('input[name="critical"]').is_checked()
        with page.expect_navigation():
            page.locator(".promote-actions button").click()
        _assert_confirmation_of(page, lang, MID)
        assert page.locator('form[action="/update/recommend"] input[name="critical"]').get_attribute(
            "value") == "on"
        if lang == "fr":
            return
        with page.expect_navigation():
            page.get_by_role("button", name="Promote", exact=True).click()
        assert page.url.endswith("%s?type=%s" % (ROUTE, SIM))
        assert "Release promoted" in page.locator(".toast").first.inner_text()
        assert MID in page.locator(".toast").first.inner_text()


def test_the_critical_switch_is_toggled_from_its_label_and_its_keyboard(
        new_context, promote_app):
    context, page = _open_card(new_context, promote_app, VIEWPORT_MIN_SUPPORTED, "en")
    try:
        box = page.locator('input[name="critical"]')
        assert not box.is_checked()
        page.locator(".promote-critical__title").click()
        assert box.is_checked()
        box.focus()
        page.keyboard.press("Space")
        assert not box.is_checked()
        assert page.locator(".promote-critical").evaluate(
            "node => getComputedStyle(node).outlineStyle") != "none"
    finally:
        context.close()
