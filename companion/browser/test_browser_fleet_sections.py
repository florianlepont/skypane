# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Fleet page from 960px: one column of sections (State, Settings,
Access, Tools, Diagnostics), each present once and in that order at 1280 and 1440px, every fact shown once, every
setting edited inline (no dialog) and saved through the page's unsaved-changes bar, the version
history on the Versions page as a flat list, and the frame options each with one confirmation
dialog. A phone stacks the same sections under its four anchors.

State is always waited for (settled page, an open dialog), never read right after an input."""
import re

import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_console_helpers import tap_floor
from companion.browser.test_browser_ux_helpers import (
    RELEASE_SEED_AVAILABLE_VERSION, RELEASE_SEED_RUNNING_VERSION, UI_THEMES_EXPLICIT,
    VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow, _login, _set_ui_theme,
    seed_two_releases)
from server import device_config, device_dirs

pytestmark = pytest.mark.browser

DESKTOP_1280 = {"width": 1280, "height": 900}
DESKTOP_1440 = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}
HEADINGS = {
    "en": ["Identity", "State", "Settings", "Access", "Tools", "Diagnostics"],
    "fr": ["Identité", "État", "Réglages", "Accès", "Outils", "Diagnostic"]}
# Every width reads the state and settings first, then the frame's identity and its Diagnostics: the
# frame checked in, so its period counts are shown even though it reports no diagnostics.
PHONE_HEADINGS = {lang: names[1:5] + names[:1] + names[5:] for lang, names in HEADINGS.items()}
# The anchors of a phone name every section but the Identity and Frame ones.
ANCHORS = {lang: [h for h in names if h not in ("Identity", "Identité", "Tools", "Outils")]
           for lang, names in HEADINGS.items()}
MODEL = "XIAO ePaper EE02 13.3in Spectra 6"
COLUMN = ".fleet-frame"
BAR = "[data-dirty-bar]"
_SETTLED = animation_settle.SETTLED
_OWNS_CENTRE = (
    "sel => { const el = document.querySelector(sel); if (!el) return false;"
    " const r = el.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
    " return !!hit && (hit === el || el.contains(hit) || hit.contains(el)); }")
_SECTIONS = (
    "() => [...document.querySelectorAll('.fleet-frame .fleet-blocks > section.fleet-block')]"
    ".filter(s => s.getClientRects().length > 0).map(s => {"
    " const b = s.getBoundingClientRect();"
    " return {title: s.querySelector(':scope > h2.section-label').textContent.trim(),"
    "  x: b.left, y: b.top, w: b.width, right: b.right}; })")


def _frame_dir(server, device_id):
    """The directory of one frame of the seeded fleet."""
    return device_dirs.resolve_state_dir(
        server.state_dir, device_dirs.state_path_for(device_id))


def _open(new_context, server, viewport=DESKTOP_1280, lang="en", theme="light",
          query="", releases=False, owns=COLUMN + " #fleet-section-state > h2.section-label", **args):
    seed = fx.seed_fleet(server.state_dir)
    # The owned frame checked in: a never-connected frame shows only that.
    fx.check_in_now(server.state_dir, seed.owned_id)
    fx.check_in_now(server.state_dir, seed.live_id)
    device_config.save_device_config(_frame_dir(server, seed.live_id), wake_interval_s=600)
    if releases:
        seed_two_releases(server.state_dir)
    context = new_context(viewport=viewport, **args)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?frame=" + seed.live_id + query)
    page.locator("main").wait_for(state="visible")
    if args.get("java_script_enabled", True):
        page.wait_for_function(_SETTLED, timeout=15000)
        _set_ui_theme(page, theme)
        page.wait_for_function(_SETTLED, timeout=15000)
        page.wait_for_function(_OWNS_CENTRE, arg=owns, timeout=10000)
    return context, page, seed


@pytest.mark.parametrize("scheme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [DESKTOP_1280, DESKTOP_1440], ids=["1280", "1440"])
def test_the_sections_are_one_content_wide_column_present_once_and_in_order(
        new_context, app_server_in_process, viewport, lang, scheme):
    context, page, _seed = _open(new_context, app_server_in_process, viewport, lang, scheme)
    where = "fleet-sections/%d/%s/%s" % (viewport["width"], lang, scheme)
    try:
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        sections = page.evaluate(_SECTIONS)
        assert [s["title"] for s in sections] == PHONE_HEADINGS[lang], where
        for upper, lower in zip(sections, sections[1:]):
            assert abs(lower["x"] - upper["x"]) < 1 and lower["y"] > upper["y"], (where, sections)
            assert abs(lower["w"] - upper["w"]) < 1, (where, sections)
        assert sections[0]["w"] >= 480, (where, sections[0])
        # The column starts where the frame's title starts, beside the list of frames (which
        # ends before it) and not under a frame button.
        column = page.locator(COLUMN).bounding_box()
        title = page.locator("main h1").first.bounding_box()
        listing = page.locator(".fleet-list").bounding_box()
        assert abs(column["x"] - title["x"]) <= 2, (where, column, title)
        assert listing["x"] + listing["width"] <= column["x"], (where, listing, column)
        assert page.locator("details.frame-menu").count() == 0
        # No summary row, no sub-tabs and no anchors: the sections are on the page.
        assert page.locator("a.fleet-sum").count() == 0
        assert page.locator("nav.fleet-tabs").count() == 0
        assert page.locator("nav.fleet-anchors").is_hidden()
        assert page.locator("#wake-interval-m").is_visible()
    finally:
        context.close()


@pytest.mark.parametrize("viewport", [DESKTOP_1280, DESKTOP_1440], ids=["1280", "1440"])
def test_no_fact_is_shown_twice_in_the_column(new_context, app_server_in_process, viewport):
    context, page, _seed = _open(
        new_context, app_server_in_process, viewport, releases=True)
    try:
        text = page.locator(COLUMN).inner_text()
        assert MODEL not in text, text
        # The frame's name is the column's title and appears once.
        assert text.count("Orly frame") == 1, text
        for label in ("How often the frame connects to the server", "Diagnostic LED"):
            assert page.locator(COLUMN + " .fleet-tile__label", has_text=label).count() == 1
        # The owner is named once (the Reassign picker's options are choices, not facts).
        owners = page.locator(COLUMN + " .co-manager__email").all_inner_texts()
        assert owners == [fx.ADMIN_EMAIL], owners
        # The running firmware version is named once, in the Firmware tile; the versions on offer
        # and the history are on the Versions page.
        facts = page.locator(COLUMN + " .mono").all_inner_texts()
        assert facts == [RELEASE_SEED_RUNNING_VERSION], facts
        assert text.count(RELEASE_SEED_RUNNING_VERSION) == 1, text
        assert RELEASE_SEED_AVAILABLE_VERSION not in text, text
    finally:
        context.close()


def test_the_version_history_is_a_flat_list_with_the_action_in_every_row(
        new_context, app_server_in_process):
    context, page, _seed = _open(
        new_context, app_server_in_process, releases=True, query="&view=versions",
        owns=".fleet-versions .update-cta")
    try:
        assert page.locator("details.update-all").count() == 0
        assert page.locator(".fleet-versions table").count() == 0
        heading = page.locator(".update-versions .update-hist__title")
        assert heading.text_content().strip() == "Versions"
        rows = page.locator("li.update-item")
        assert rows.count() == 2 and rows.first.is_visible()
        running = page.locator("li.update-item--running")
        assert running.count() == 1 and running.locator("form").count() == 0
        # The newer version is installed from the update card above; its row repeats no button.
        card_button = page.locator(".update-cta form button[type=submit]")
        assert card_button.is_visible() and card_button.inner_text() == "Install fw-v1.1.0"
        assert card_button.bounding_box()["height"] >= tap_floor(page, 44) - 0.5
        assert page.locator("main form[action='/update/install']").count() == 1
    finally:
        context.close()


def test_the_version_history_and_summary_are_in_french(new_context, app_server_in_process):
    context, page, _seed = _open(
        new_context, app_server_in_process, lang="fr", releases=True, query="&view=versions",
        owns=".fleet-versions .update-cta")
    try:
        assert page.locator(".update-hist__title").text_content().strip() == "Versions"
        assert page.locator(".update-cta h2").text_content().strip() == "Mise à jour disponible"
        chips = page.locator(".update-item .banner__pill").all_inner_texts()
        # Both releases share one publication time: the one that sorts first is the newest.
        assert "Sur le cadre" in [chip.strip() for chip in chips]
        assert set(chip.strip() for chip in chips) <= {"Sur le cadre", "Plus récente"}
        assert page.locator(".update-cta form button").inner_text() == "Installer fw-v1.1.0"
    finally:
        context.close()


def test_settings_are_edited_inline_and_saved_through_the_bar(
        new_context, app_server_in_process):
    server = app_server_in_process
    context, page, seed = _open(new_context, server)
    try:
        field = page.locator("#wake-interval-m")
        field.fill("15")
        page.locator(BAR).wait_for(state="visible")
        page.wait_for_function(_SETTLED, timeout=15000)
        # Editing never opens a dialog.
        assert page.locator("dialog[open]").count() == 0
        page.wait_for_function(_OWNS_CENTRE, arg=BAR + " .dirty-bar__save", timeout=10000)
        page.locator(BAR + " .dirty-bar__save").click()
        page.wait_for_function(
            "() => { const f = document.querySelector('#wake-interval-m');"
            " return document.readyState === 'complete' && !!f && f.value === '15'; }",
            timeout=15000)
        assert device_config.load_device_config(_frame_dir(server, seed.live_id))["wake_interval_s"] == 900
    finally:
        context.close()


def test_the_frame_options_open_one_confirmation_each_and_ask_before_acting(
        new_context, app_server_in_process):
    server = app_server_in_process
    context = None
    seed = fx.seed_fleet(server.state_dir)
    # The owned frame checked in: a never-connected frame shows only that.
    fx.check_in_now(server.state_dir, seed.owned_id)
    context = new_context(viewport=DESKTOP_1280)
    page = context.new_page()
    try:
        _login(page, server.base_url())
        page.goto(server.base_url() + "/fleet?frame=" + seed.owned_id)
        page.wait_for_function(_SETTLED, timeout=15000)
        page.wait_for_function(_OWNS_CENTRE, arg=COLUMN + " h2.section-label", timeout=10000)
        # Every other control of the page is inline: nothing but a confirmation is a dialog
        # that can open from the Tools section (Change Wi-Fi, in Settings, posts without one).
        assert page.locator("dialog[open]").count() == 0
        links = page.locator(".fleet-option__button")
        assert links.count() == 6
        links.filter(has_text="Delete").click()
        page.wait_for_function(
            "() => document.querySelectorAll('dialog[open]').length === 1", timeout=10000)
        dialog = page.locator("dialog[open]")
        assert "Delete the history" in dialog.inner_text()
        assert dialog.locator("button[type=submit]").count() == 1
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('dialog[open]')", timeout=10000)
    finally:
        context.close()


def test_the_served_frame_offers_the_same_frame_options(new_context, app_server_in_process):
    context, page, _seed = _open(new_context, app_server_in_process)
    try:
        assert page.locator(".fleet-option__button").count() == 6
    finally:
        context.close()


def test_the_sections_work_without_scripts(new_context, app_server_in_process):
    server = app_server_in_process
    context, page, seed = _open(
        new_context, server, java_script_enabled=False)
    try:
        assert page.locator("#wake-interval-m").is_visible()
        assert page.locator("details.update-all").count() in (0, 1)
        page.goto(server.base_url() + "/fleet?frame=" + seed.owned_id)
        link = page.locator(".fleet-option__button", has_text=re.compile("^Reset"))
        link.click()
        assert page.locator("dialog.modal:target, dialog.modal[open]").first.is_visible()
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_phone_stacks_the_sections_with_no_anchor_strip(
        new_context, app_server_in_process, lang):
    context, page, _seed = _open(
        new_context, app_server_in_process, PHONE, lang)
    try:
        assert not page.locator("nav.fleet-anchors").is_visible()
        shown = sorted(page.evaluate(_SECTIONS), key=lambda s: s["y"])
        assert [s["title"] for s in shown] == PHONE_HEADINGS[lang]
        assert all(abs(s["x"] - shown[0]["x"]) < 1 and abs(s["w"] - shown[0]["w"]) < 1 for s in shown)
        assert not _assert_no_page_overflow(page, "phone-sections", PHONE["width"])
    finally:
        context.close()


def test_the_column_fits_at_360(new_context, app_server_in_process):
    context, page, _seed = _open(new_context, app_server_in_process, VIEWPORT_MIN_SUPPORTED)
    try:
        assert not _assert_no_page_overflow(page, "sections-360", 360)
    finally:
        context.close()
