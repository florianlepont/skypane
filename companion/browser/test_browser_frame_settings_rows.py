# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the reduced owner Frame settings page: the empty
Access state and its Add control are one row, the installed version and its
last installation are one row, the data link is a title alone, and the danger
zone closes the page outside the cards. Each runs at 360 and 1280px, in English
and French, in the light and the dark theme: nothing clips, nothing scrolls
sideways, every control is 44px and the red title stays readable."""
import io
import re

import pytest
from PIL import Image

import animation_settle
import update_settings_support as uss
from co_manager_browser_support import MIN_TAP_PX, SUBPIXEL, _no_sideways_scroll
from skypane_contrast_check import WCAG_AA_NORMAL_TEXT, contrast_ratio
from companion import auth
from companion.browser.test_browser_ux_helpers import UI_THEMES_EXPLICIT, _set_ui_theme

pytestmark = pytest.mark.browser

PHONE = {"width": 360, "height": 844}
DESKTOP = {"width": 1280, "height": 900}
TEXT = {
    "en": {
        "co_managers": "Co-managers",
        "none_yet": "None yet. An invited person can also manage this frame.",
        "installed": "Installed version", "last": "Last install on ",
        "succeeded": "Succeeded", "auto": "Install automatically",
        "auto_caption": "Installs the recommended version at the next allowed wake.",
        "data": "What your frame reports", "remove": "Remove this frame",
        "danger_line": "It will no longer be linked to your account.", "add": "Add"},
    "fr": {
        "co_managers": "Cogestionnaires",
        "none_yet": "Aucun pour l’instant. Une personne invitée peut aussi gérer ce cadre.",
        "installed": "Version installée", "last": "Dernière installation le ",
        "succeeded": "Réussie", "auto": "Installer automatiquement",
        "auto_caption": "Installe la version recommandée au prochain réveil autorisé.",
        "data": "Ce que transmet votre cadre", "remove": "Retirer ce cadre",
        "danger_line": "Il ne sera plus lié à votre compte.", "add": "Ajouter"},
}
ACCESS = 'section[aria-labelledby="frame-settings-access"]'
UPDATES = 'section[aria-labelledby="update-updates"]'

everywhere = pytest.mark.parametrize(
    "viewport", (PHONE, DESKTOP), ids=("360", "1280"))
in_both_languages = pytest.mark.parametrize("lang", ("en", "fr"))
in_both_themes = pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)


@pytest.fixture
def rig(tmp_path):
    """The seeded fleet of the page tests, with the owned frame installed on
    its newest release and no co-manager."""
    built = uss.build(tmp_path)
    conn = uss.fleet_db.connect(built.state_dir)
    try:
        conn.execute(
            "DELETE FROM device_co_managers WHERE device_id = ?", (built.device_id,))
        conn.commit()
    finally:
        conn.close()
    built.write_report({uss.OWNED_MAC: (uss.NEW, [uss.event(2, "installed", uss.NEW)])})
    yield built
    built.server.stop()


def _open_page(new_context, rig, lang, theme, viewport):
    context = new_context(viewport=viewport)
    base = rig.server.base_url()
    name, value = rig.cookies["owner"].split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}])
    page = context.new_page()
    page.goto(base + rig.path("/frame-settings"))
    page.locator("main").wait_for(state="visible")
    _set_ui_theme(page, theme)
    animation_settle.wait_settled(page)
    return context, page


def _box(locator):
    locator.scroll_into_view_if_needed()
    return locator.bounding_box()


def _centre_y(box):
    return box["y"] + box["height"] / 2


def _inside(box, outer):
    return (box["x"] >= outer["x"] - SUBPIXEL
            and box["x"] + box["width"] <= outer["x"] + outer["width"] + SUBPIXEL)


@everywhere
@in_both_languages
@in_both_themes
def test_the_empty_access_state_and_the_add_control_are_one_row(
        new_context, rig, viewport, lang, theme):
    words = TEXT[lang]
    context, page = _open_page(new_context, rig, lang, theme, viewport)
    try:
        group = page.locator(ACCESS)
        assert group.locator("li.row").count() == 2, "the owner row and one merged row"
        row = group.locator("li.access-empty")
        assert row.locator(".row__label").inner_text().strip() == words["co_managers"]
        assert row.locator(".row__detail").inner_text().strip() == words["none_yet"]
        row_box = _box(row)
        text = _box(row.locator(".row__text"))
        field = _box(row.locator("input[type=email]"))
        button = _box(row.locator("button[type=submit]"))
        assert row.locator("button[type=submit]").inner_text().strip() == words["add"]
        for box in (text, field, button):
            assert _inside(box, row_box)
        assert field["height"] >= MIN_TAP_PX - SUBPIXEL
        assert button["height"] >= MIN_TAP_PX - SUBPIXEL
        assert abs(_centre_y(field) - _centre_y(button)) <= 2, "the field and Add share a line"
        if viewport["width"] >= 1280:
            assert text["x"] + text["width"] <= field["x"] + SUBPIXEL, "the text is on the left"
            assert row_box["height"] <= 90, "one line on a wide card"
        else:
            assert field["y"] >= text["y"] + text["height"] - SUBPIXEL, (
                "the controls stack under the text on a narrow card")
        # Add is an outline button: a faint wash, a hairline border, no solid fill.
        look = row.locator("button[type=submit]").evaluate(
            "b => { const s = getComputedStyle(b);"
            " return [s.backgroundColor, s.borderTopWidth]; }")
        wash = re.search(r"[,/]\s*([\d.]+)\)$", look[0])
        assert wash and float(wash.group(1)) < 0.2 and look[1] == "1px", look
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@everywhere
@in_both_languages
@in_both_themes
def test_the_installed_version_and_its_last_install_are_one_row(
        new_context, rig, viewport, lang, theme):
    words = TEXT[lang]
    context, page = _open_page(new_context, rig, lang, theme, viewport)
    try:
        group = page.locator(UPDATES)
        assert group.locator("li.row").count() == 2, "the merged row and Install automatically"
        row = group.locator("li.update-installed")
        assert row.locator(".row__label").inner_text().strip() == words["installed"]
        assert row.locator(".row__detail").inner_text().strip().startswith(words["last"])
        row_box = _box(row)
        version = _box(row.locator(".row__value .mono"))
        badge = _box(row.locator(".row__value .banner__pill"))
        assert row.locator(".row__value .banner__pill").inner_text().strip() == words["succeeded"]
        assert row.locator(".row__value .mono").inner_text() == uss.NEW
        value = row.locator(".row__value")
        assert value.evaluate("v => v.scrollWidth <= v.clientWidth + 1"), "nothing is clipped"
        for box in (version, badge):
            assert _inside(box, row_box)
        if viewport["width"] >= 1280:
            assert abs(_centre_y(version) - _centre_y(badge)) <= 3
            assert version["x"] < badge["x"]
            assert row_box["height"] <= 80
        else:
            assert badge["y"] >= version["y"] + version["height"] - SUBPIXEL, (
                "the badge sits under the version on a phone")
            assert row_box["height"] <= 100
        # Install automatically keeps its own row, its caption shortened.
        auto = group.locator("li.row", has_text=words["auto"])
        assert auto.count() == 1
        assert auto.locator(".row__detail").inner_text().strip() == words["auto_caption"]
        assert _box(auto.locator("button.switch"))["height"] >= MIN_TAP_PX - SUBPIXEL
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@everywhere
@in_both_languages
def test_what_your_frame_reports_is_a_title_with_a_chevron_and_no_subtitle(
        new_context, rig, viewport, lang):
    words = TEXT[lang]
    context, page = _open_page(new_context, rig, lang, "light", viewport)
    try:
        row = page.locator("li.frame-settings-data")
        assert row.locator(".row__label").inner_text().strip() == words["data"]
        assert row.locator(".row__detail").count() == 0
        assert row.locator(".row__chevron").is_visible()
        assert _box(row.locator("a.row__main"))["height"] >= MIN_TAP_PX - SUBPIXEL
        assert _box(row)["height"] <= 64, "a one-line row"
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@everywhere
@in_both_languages
@in_both_themes
def test_the_danger_zone_is_a_red_title_a_muted_line_and_an_outline_button(
        new_context, rig, viewport, lang, theme):
    words = TEXT[lang]
    context, page = _open_page(new_context, rig, lang, theme, viewport)
    try:
        zone = page.locator("section.frame-settings-remove")
        assert zone.locator("h2").inner_text().strip() == words["remove"]
        assert zone.locator("p").inner_text().strip() == words["danger_line"]
        button = zone.locator("a.btn")
        assert button.inner_text().strip() == words["remove"]
        zone_box = _box(zone)
        assert _inside(_box(button), zone_box)
        assert _box(button)["height"] >= MIN_TAP_PX - SUBPIXEL
        assert button.evaluate("b => getComputedStyle(b).backgroundColor") == "rgba(0, 0, 0, 0)"
        # The title reads against the page behind it: sampled beside the title.
        colour = zone.locator("h2").evaluate(
            "h => getComputedStyle(h).color.match(/\\d+/g).slice(0, 3)"
            ".map(n => (+n).toString(16).padStart(2, '0')).join('')")
        shot = Image.open(io.BytesIO(zone.screenshot())).convert("RGB")
        behind = "#%02X%02X%02X" % shot.getpixel((shot.width - 4, 12))
        assert contrast_ratio("#" + colour, behind) >= WCAG_AA_NORMAL_TEXT, (colour, behind)
        assert _no_sideways_scroll(page)
    finally:
        context.close()
