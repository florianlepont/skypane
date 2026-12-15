# SPDX-License-Identifier: AGPL-3.0-only
"""Browser checks for the Fleet device page's "Device and version" panel: the
summary of what is on the frame, the one update card, the flat version history
and its release-notes disclosure, at phone and desktop widths, in both
languages and both themes, with realistic data.

Real Playwright browser throughout (companion/test_suite_guards.py's
behaviour-over-source rule). The panel is display only: the install and
revert POST flow is covered by companion/browser/test_browser_update.py.
"""
import functools
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from companion import auth
from companion.browser.test_browser_ux_helpers import _login
from companion.browser.test_browser_console_helpers import tap_floor
from server import atomic_io, fleet_db
from server.firmware import registry as fr
from skypane_default_frame import frame_id
from skypane_fw_image import build_image

pytestmark = pytest.mark.browser

FLEET_ROUTE = "/fleet?frame=%s&view=versions"
WIDTHS = (360, 1280)
THEMES = ("light", "dark")
LANGS = ("en", "fr")

# Version, age in days, number of notes: five releases, the frame on the fourth.
_HISTORY = (
    ("fw-v1.0.0", 45, 28), ("fw-v1.0.1", 45, 1), ("fw-v1.0.2", 44, 1),
    ("fw-v1.0.3", 9, 4), ("fw-v1.0.4", 3, 1),
)
_RELEASE_TITLE = "Plane screen design exploration (DRAFT - do not merge)"


def _frame_mac(state_dir):
    """The registered address of the server's default frame: the key its
    firmware report entry is stored under."""
    device_id = frame_id(state_dir)
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return fleet_db.get_device(conn, device_id)["mac"]
    finally:
        conn.close()


def _seed_history(state_dir, running="fw-v1.0.3", count=5):
    """`count` releases (the oldest of _HISTORY dropped first) with `running`
    reported by the frame and installed one day ago."""
    os.makedirs(str(state_dir), exist_ok=True)
    mac = _frame_mac(str(state_dir))
    now = datetime.now(timezone.utc)
    for index, (version, age_days, note_count) in enumerate(_HISTORY):
        if index < len(_HISTORY) - count:
            continue
        # An hour apart so releases of one day keep a stable order.
        released = (now - timedelta(days=age_days) + timedelta(hours=index)).replace(
            microsecond=0).isoformat()
        notes = ["Note %d of %s" % (n, version) for n in range(note_count)]
        if version == "fw-v1.0.4":
            notes = [_RELEASE_TITLE]
        image_path = os.path.join(str(state_dir), version + ".bin")
        image_bytes = build_image(version)
        with open(image_path, "wb") as fh:
            fh.write(image_bytes)
        fr.publish_release(str(state_dir), {
            "version": version, "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "size": len(image_bytes), "released_at": released, "commit": "a" * 40,
            "hardware_type": fr.hardware.LEGACY_KEY, "notes": notes,
        }, image_path, now=released)
    registry = fr.load_registry(str(state_dir))
    for release in registry["releases"]:
        if release["version"] == running:
            release["installed_at"] = [
                (now - timedelta(days=1)).replace(microsecond=0).isoformat()]
    fr._save_registry(str(state_dir), registry)
    device_report = {
        "schema": 1, "next_seq": 1,
        "devices": {mac: {
            "fw_version": running, "reported_at": now.replace(microsecond=0).isoformat(),
            "events": []}},
    }
    atomic_io.atomic_write(fr.device_report_path(str(state_dir)), json.dumps(device_report))


_SCENARIOS = {
    "update": _seed_history,
    "current": functools.partial(_seed_history, running="fw-v1.0.4"),
    "single": functools.partial(_seed_history, running="fw-v1.0.4", count=1),
}


@pytest.fixture(scope="module")
def servers(module_app_server_factory):
    return {name: module_app_server_factory(seed=seed) for name, seed in _SCENARIOS.items()}


def open_panel(new_context, server, width, lang, theme):
    """The Fleet page of the seeded frame, settled; returns (context, page)."""
    context = new_context(
        viewport={"width": width, "height": 900}, color_scheme=theme, reduced_motion="reduce")
    page = context.new_page()
    base_url = server.base_url()
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base_url}])
    _login(page, base_url)
    page.goto(base_url + FLEET_ROUTE % server.frame_id)
    page.wait_for_function("document.readyState === 'complete'")
    page.wait_for_selector(".fleet-versions")
    return context, page


def no_horizontal_overflow(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 0.5")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", WIDTHS)
def test_the_card_names_the_state_the_version_and_the_hardware(
        new_context, servers, width, lang, theme):
    """The panel opens with one card (no line naming the hardware): its headline names the state (an
    update is on offer, or the frame is up to date), the version is large monospace, and the
    list marks the release the frame runs with the Running chip. There is no footer
    naming the running version under the card."""
    labels = {
        "en": ("Update available", "The frame is up to date", "Running", "On the frame"),
        "fr": ("Mise à jour disponible", "Le cadre est à jour", "Sur le cadre", "Sur le cadre"),
    }[lang]
    for scenario, headline, version_text in (
            ("update", labels[0], "fw-v1.0.4"), ("current", labels[1], "fw-v1.0.4")):
        context, page = open_panel(new_context, servers[scenario], width, lang, theme)
        try:
            where = "%s %dpx/%s/%s" % (scenario, width, lang, theme)
            block = page.locator(".fleet-versions")
            assert block.locator(".update-for").count() == 0, where
            assert "XIAO" not in block.inner_text(), where
            card = block.locator(".update-cta")
            assert card.count() == 1 and card.is_visible(), where
            assert card.locator("h2").inner_text().strip() == headline, where
            version = card.locator(".update-cta__detail .mono").first
            assert version.inner_text().strip() == version_text, where
            style = version.evaluate(
                "el => { const s = getComputedStyle(el);"
                " return [parseFloat(s.fontSize), s.fontFamily]; }")
            # The Console type scale (from 960px, and on a Console phone page too) sets the
            # version at the 13px size.
            minimum = 13 if page.locator(".dashboard-shell--console").count() else 17
            assert style[0] >= minimum, "version too small at %s: %r" % (where, style)
            assert "mono" in style[1].lower(), "version not monospace at %s" % where
            # No footer naming the running version (where the chip uses the same words, as in
            # French, the footer element itself is checked).
            if labels[2] != labels[3]:
                assert labels[3] not in block.inner_text(), where
            assert block.locator(".update-sum").count() == 0, where
            running = block.locator("li.update-item--running .banner__pill")
            assert running.count() == 1 and running.inner_text().strip() == labels[2], where
            colours = running.evaluate(
                "el => { const s = getComputedStyle(el);"
                " return [s.color, s.backgroundColor]; }")
            assert colours[0] != colours[1], where
            assert page.locator(".fleet-block__fact").count() == 0, where
            assert no_horizontal_overflow(page), "overflow at %s" % where
        finally:
            context.close()


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", WIDTHS)
def test_one_update_card_with_one_install_button_when_an_update_is_offered(
        new_context, servers, width, lang, theme):
    """An offered update is one card: version and release age, the release title without the
    raw GitHub draft text, and the only Install button of the panel (the list row carries
    none). The button is a full-width 44px target on a phone. A frame that is up to date has
    no card at all."""
    install = {"en": "Install fw-v1.0.4", "fr": "Installer fw-v1.0.4"}[lang]
    released = {"en": "Released", "fr": "Sortie"}[lang]
    context, page = open_panel(new_context, servers["update"], width, lang, theme)
    try:
        where = "%dpx/%s/%s" % (width, lang, theme)
        card = page.locator(".fleet-versions .update-cta")
        assert card.count() == 1 and card.is_visible(), where
        title = card.locator(".update-cta__detail").first
        assert "fw-v1.0.4" in title.inner_text() and released in title.inner_text(), where
        # The Console adds a line for the running version (with its own age) under the offer.
        assert card.locator("time:visible").count() == (2 if width >= 960 else 1), where
        note = card.locator(".update-cta__note").inner_text()
        assert note == "Plane screen design exploration", (where, note)
        assert "DRAFT" not in card.inner_text(), where
        buttons = page.locator(
            'main form[action="/update/install"] input[value="fw-v1.0.4"] ~ button')
        assert buttons.count() == 1, "one Install button for the offered version at %s" % where
        button = card.locator("form button[type=submit]")
        assert button.inner_text().strip() == install, where
        box = button.bounding_box()
        assert box["height"] >= tap_floor(page, 44) - 0.5, where
        if width <= 360:
            card_box = card.bounding_box()
            assert box["width"] >= card_box["width"] - 2 * 24 - 1, (
                "button not full width at %s: %r in %r" % (where, box, card_box))
        assert box["x"] >= -0.5 and box["x"] + box["width"] <= width + 0.5, where
        assert no_horizontal_overflow(page), "overflow at %s" % where
    finally:
        context.close()
    for scenario in ("current", "single"):
        context, page = open_panel(new_context, servers[scenario], width, lang, theme)
        try:
            assert page.locator(".fleet-versions .update-cta form").count() == 0
            assert page.locator("main form[action='/update/install']").count() == (
                0 if scenario == "single" else 4)
        finally:
            context.close()


_PROBE_ROWS = """() => [...document.querySelectorAll('.fleet-versions .update-item')].map((li) => {
  const rect = (el) => { const r = el.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  const version = li.querySelector('.update-item__version');
  const range = document.createRange();
  range.selectNodeContents(version);
  const button = li.querySelector('form button[type=submit]');
  const dot = li.querySelector('.update-item__dot');
  return {
    version: version.textContent.trim(),
    cls: li.className,
    versionLines: new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size,
    meta: li.querySelector('.update-item__meta').textContent.replace(/\\s+/g, ' ').trim(),
    text: li.textContent.replace(/\\s+/g, ' ').trim(),
    chip: (li.querySelector('.banner__pill') || {textContent: ''}).textContent.trim(),
    button: button ? {text: button.textContent.trim(), rect: rect(button),
      bg: getComputedStyle(button).backgroundColor} : null,
    dotShape: dot ? [dot.getBoundingClientRect().width, getComputedStyle(dot).borderRadius] : null,
    box: rect(li),
    shadow: getComputedStyle(li).boxShadow,
  };
})"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", WIDTHS)
def test_history_is_a_flat_list_with_status_chips_and_a_quiet_revert(
        new_context, servers, width, lang, theme):
    """The history is a flat list, no table: a status dot, the
    version in monospace and a date and age line per row; "Newest" and "Running"
    chips; a quiet text-style Revert (still a 44px target; a secondary button from 960px) on every
    older version."""
    words = {
        "en": ("Versions", "Newest", "Running", "Revert", "Notes (4)", "Installed"),
        "fr": ("Versions", "Plus récente", "Sur le cadre", "Revenir", "Notes (4)", "Installée"),
    }[lang]
    context, page = open_panel(new_context, servers["update"], width, lang, theme)
    try:
        where = "%dpx/%s/%s" % (width, lang, theme)
        assert page.locator(".fleet-versions table").count() == 0, where
        head = page.locator(".fleet-versions .update-hist__title")
        assert head.text_content().strip() == words[0], where
        rows = page.evaluate(_PROBE_ROWS)
        assert [row["version"] for row in rows] == [
            "fw-v1.0.4", "fw-v1.0.3", "fw-v1.0.2", "fw-v1.0.1", "fw-v1.0.0"], where
        accent_bg = page.evaluate(
            "() => { const p = document.createElement('div');"
            " p.style.backgroundColor = 'var(--color-accent)'; document.body.appendChild(p);"
            " const c = getComputedStyle(p).backgroundColor; p.remove(); return c; }")
        for row in rows:
            assert row["versionLines"] == 1, "version wrapped at %s: %r" % (where, row)
            assert row["shadow"] == "none", where
            assert row["dotShape"][0] == 8, where
            assert row["box"][0] >= -0.5 and row["box"][0] + row["box"][2] <= width + 0.5, where
        newest, installed, *older = rows
        assert newest["chip"] == words[1] and newest["button"] is None, (where, newest)
        assert installed["chip"] == words[2] and installed["button"] is None, (where, installed)
        assert "update-item--running" in installed["cls"], where
        assert words[4] in installed["text"], (where, installed["text"])
        assert installed["meta"].startswith(words[5]), (where, installed["meta"])
        for row in older:
            assert row["chip"] == "", where
            button = row["button"]
            assert button["text"] == words[3], where
            assert button["rect"][3] >= tap_floor(page, 44) - 0.5, (
                "revert under 44px at %s" % where)
            assert button["rect"][0] + button["rect"][2] <= width + 0.5, where
            assert button["bg"] != accent_bg, "revert must stay quiet at %s" % where
            # Text-style on a phone and a personal page; the Console (960px and up) draws it as
            # a 30px secondary button, a 6% wash of the text colour, still no accent fill.
            quiet = ("rgba(0, 0, 0, 0)", "transparent")
            if width >= 960:
                assert button["bg"].endswith("/ 0.06)"), (
                    "revert is a secondary button at %s: %r" % (where, button["bg"]))
            else:
                assert button["bg"] in quiet, (
                    "revert is text-style at %s: %r" % (where, button["bg"]))
        assert no_horizontal_overflow(page), "overflow at %s" % where
    finally:
        context.close()


def test_a_single_version_is_a_list_of_one_row_without_an_action(new_context, servers):
    context, page = open_panel(new_context, servers["single"], 360, "en", "light")
    try:
        rows = page.evaluate(_PROBE_ROWS)
        assert [row["version"] for row in rows] == ["fw-v1.0.4"]
        assert rows[0]["chip"] == "Running" and rows[0]["button"] is None
    finally:
        context.close()


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", WIDTHS)
def test_release_notes_open_from_the_row_by_pointer_and_keyboard(
        new_context, servers, width, lang, theme):
    """The row itself is the disclosure: a closed native <details> whose summary (the dot,
    the version and its date line, the chip, a chevron) is at least 44px tall and keyboard
    operable. Opening it lists every note, including the full release text the update card
    trims, inside the viewport, and the Revert button beside it stays outside the summary."""
    context, page = open_panel(new_context, servers["update"], width, lang, theme)
    try:
        where = "%dpx/%s/%s" % (width, lang, theme)
        newest = page.locator(".update-item").nth(0).locator("details")
        oldest = page.locator(".update-item").nth(4).locator("details")
        for details in (newest, oldest):
            assert details.evaluate("el => el.open") is False, where
            assert not details.locator("ul").is_visible(), where
            box = details.locator("summary").bounding_box()
            assert box["height"] >= tap_floor(page, 44) - 0.5, "summary under 44px at %s" % where
        assert newest.locator("summary").get_attribute("aria-label") is None
        assert newest.locator("summary svg, summary .icon").count() == 1, where

        newest.locator("summary .update-item__version").click()
        page.wait_for_function("d => d.open", arg=newest.element_handle())
        assert newest.locator("li").all_inner_texts() == [_RELEASE_TITLE], where
        newest.locator("summary").focus()
        page.keyboard.press("Enter")
        page.wait_for_function("d => !d.open", arg=newest.element_handle())

        oldest.locator("summary").focus()
        page.keyboard.press("Space")
        page.wait_for_function("d => d.open", arg=oldest.element_handle())
        assert oldest.locator("li").count() == 28, where
        list_box = oldest.locator("ul").bounding_box()
        assert list_box["x"] >= -0.5 and list_box["x"] + list_box["width"] <= width + 0.5, where
        assert no_horizontal_overflow(page), "overflow with notes open at %s" % where
        row_box = page.locator(".update-item").nth(4).locator("form button").bounding_box()
        assert row_box["x"] + row_box["width"] <= width + 0.5, where
        assert oldest.locator("form").count() == 0, "the action stays outside the summary"
        outline = oldest.locator("summary").evaluate(
            "el => { const s = getComputedStyle(el); return s.outlineStyle; }")
        assert outline != "none", "no focus ring on the row at %s" % where
    finally:
        context.close()


def test_release_notes_open_with_scripts_blocked(new_context, servers):
    from companion.browser.test_browser_ux_helpers import _no_js_page
    with _no_js_page(
            new_context, servers["update"].base_url(), FLEET_ROUTE % servers["update"].frame_id,
            viewport={"width": 360, "height": 900}, reduced_motion="reduce") as page:
        oldest = page.locator(".update-item").nth(4).locator("details")
        assert oldest.evaluate("el => el.open") is False
        oldest.locator("summary").click()
        assert oldest.evaluate("el => el.open") is True
        assert oldest.locator("li").first.is_visible()
