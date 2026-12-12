# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Updates part of a frame's Frame settings page at
phone width with scripts blocked: reached from the gear on the frame's row on
Account, no sideways scroll in either language, 44px controls, the long release
notes behind a What's new disclosure that opens without script, the card and the
helper sentences legible in both themes, the Install automatically switch posts
and comes back off with its toast, and Install on the offered release comes back
saying the update installs at the next wake. There is no way to postpone.
"""
import json
import os
import re

import pytest

import release_policy_support as rps
import update_settings_support as uss
from co_manager_browser_support import MIN_TAP_PX, SUBPIXEL, Rig, _no_sideways_scroll, _open
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_MIN_SUPPORTED, _set_ui_theme)
from companion import device_scope
from server import atomic_io, device_config, hardware
from server.firmware import registry as firmware_registry

pytestmark = pytest.mark.browser

LEGACY = hardware.LEGACY_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"
SUMMARY_EN = "Clearer Wi-Fi reading"


@pytest.fixture
def rig(app_server_in_process):
    built = Rig(app_server_in_process)
    state_dir = built.state_dir
    rps.publish(state_dir, OLD, notes=["first"], hardware_type=LEGACY)
    rps.publish(state_dir, NEW, notes=uss.LONG_NOTES, hardware_type=LEGACY)
    report = {"schema": 1, "next_seq": 5, "devices": {
        "aa:bb:cc:00:00:02": {"fw_version": OLD, "reported_at": rps.NOW, "events": []}}}
    path = firmware_registry.device_report_path(state_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    atomic_io.atomic_write(path, json.dumps(report))
    firmware_registry.set_recommended(
        state_dir, NEW, now=rps.NOW, hardware_type=LEGACY,
        summary_en=SUMMARY_EN, summary_fr="Lecture Wi-Fi plus claire")
    return built


def _page_path(rig):
    return "/devices/%s/frame-settings" % rig.seed.owned_id


def _open_blocked(new_context, rig, lang="en"):
    return _open(
        new_context, rig, "owner", path="/account", lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)


def _height(locator):
    return locator.bounding_box()["height"]


def test_the_owner_reaches_the_page_from_the_gear_on_account_and_sees_the_frames_version(
        new_context, rig):
    context, page = _open_blocked(new_context, rig)
    try:
        page.locator("li.account-frame", has_text="Kitchen").locator(
            "a.account-frame__action").click()
        page.wait_for_url("**/frame-settings")
        assert page.locator("h1").inner_text().strip() == "Frame settings"
        assert page.locator("main").inner_text().count(OLD) >= 1
        assert _no_sideways_scroll(page)
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_page_fits_at_360px_and_every_control_is_44px(new_context, rig, lang):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig), lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        assert _no_sideways_scroll(page)
        assert _height(page.locator("button.switch")) >= MIN_TAP_PX - SUBPIXEL
        assert _height(page.locator(".update-cta button")) >= MIN_TAP_PX - SUBPIXEL
        # The administrator's summary is not on the owner's card.
        lines = [line.strip() for line in page.locator(".update-cta").inner_text().splitlines()]
        assert ("Clearer Wi-Fi reading" if lang == "en" else "Lecture Wi-Fi plus claire") \
            not in lines
        # Closed: only the What's new bar is on the card, no note text, a 44px target.
        summary = page.locator(".update-notes__summary")
        assert _height(summary) >= MIN_TAP_PX - SUBPIXEL
        assert summary.inner_text().strip() == ("What's new" if lang == "en" else "Nouveautés")
        assert page.locator(".update-notes__list").is_hidden()
        card_text = page.locator(".update-cta").inner_text()
        for note in uss.LONG_NOTES:
            assert note.split("\n")[0][:30] not in card_text
        assert page.locator(".update-card__badge").is_visible()
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_whats_new_bar_opens_without_scripts_and_the_notes_read_well(new_context, rig, lang):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig), lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        page.locator(".update-notes__summary").click()
        items = page.locator(".update-notes__list > li")
        assert page.locator("details.update-notes").get_attribute("open") is not None
        assert items.count() == len(uss.LONG_NOTES)
        # Bullets, spacing and a wrapped long token: nothing wider than the phone.
        assert page.locator(".update-notes__list").first.evaluate(
            "el => getComputedStyle(el).listStyleType") == "disc"
        assert items.first.evaluate("el => getComputedStyle(el).display") == "list-item"
        assert _no_sideways_scroll(page)
        card = page.locator(".update-cta").bounding_box()
        for index in range(items.count()):
            box = items.nth(index).bounding_box()
            assert box["x"] >= card["x"] - SUBPIXEL
            assert box["x"] + box["width"] <= card["x"] + card["width"] + SUBPIXEL
        assert page.locator(".update-notes__list li p").count() == 2
        # Markup in a note is shown as text.
        assert "<b>bold</b>" in page.locator(".update-notes").inner_text()
        assert page.locator(".update-notes__list b, .update-notes__list script").count() == 0
        assert _height(page.locator(".update-cta button")) >= MIN_TAP_PX - SUBPIXEL
    finally:
        context.close()


def _channels(css):
    """(r, g, b, alpha) of a computed colour in rgb() or color(srgb ...) form."""
    numbers = [float(n) for n in re.findall(r"[-\d.]+", css.split("/")[0])]
    alpha = float(css.split("/")[1].strip(" )")) if "/" in css else 1.0
    if css.startswith("rgba(") and len(numbers) == 4:
        alpha = numbers[3]
    if css.startswith("color(srgb"):
        numbers = [n * 255 for n in numbers[:3]]
    return numbers[0], numbers[1], numbers[2], alpha


def _luminance(rgb):
    def part(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * part(rgb[0]) + 0.7152 * part(rgb[1]) + 0.0722 * part(rgb[2])


def _contrast(foreground, background):
    red, green, blue, alpha = _channels(foreground)
    base = _channels(background)
    blended = tuple(alpha * c + (1 - alpha) * b for c, b in zip((red, green, blue), base[:3]))
    lighter, darker = sorted((_luminance(blended), _luminance(base[:3])), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _over(top, bottom):
    """The opaque colour of `top` (a computed colour with alpha) painted over `bottom`."""
    red, green, blue, alpha = _channels(top)
    base = _channels(bottom)
    mixed = [alpha * c + (1 - alpha) * b for c, b in zip((red, green, blue), base[:3])]
    return "rgb(%f, %f, %f)" % tuple(mixed)


def _style(page, selector, prop):
    return page.locator(selector).first.evaluate(
        "(el, prop) => getComputedStyle(el)[prop]", prop)


@pytest.mark.parametrize("critical", [False, True], ids=["available", "important"])
@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
def test_the_card_and_the_hints_are_legible_in_both_themes(new_context, rig, theme, critical):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    if critical:
        firmware_registry.set_critical(rig.state_dir, NEW, True, hardware_type=LEGACY)
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig), theme=theme,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        page.locator(".update-notes__summary").click()
        card_bg = _style(page, ".update-cta", "backgroundColor")
        assert "update-card--important" in page.locator(".update-cta").get_attribute("class") \
            or not critical
        # The helper sentences are caption-sized hints in the muted ink, at AA contrast.
        hints = [".update-card__hint", ".group-block--hints .row__detail"]
        for selector in hints:
            assert _style(page, selector, "fontSize") == "13px", selector
            assert _contrast(_style(page, selector, "color"), card_bg) >= 4.5, selector
        assert _style(page, ".page-header__purpose", "fontSize") == "13px"
        canvas = _set_ui_theme(page, theme)["canvas"]
        assert _contrast(_style(page, ".page-header__purpose", "color"), canvas) >= 4.5
        # The notes, the What's new bar and the title read at AA on the card; the version pill
        # on its own tint does too, and the badge icon holds 3:1 on its tinted circle.
        for selector in (".update-notes__list li", ".update-notes__summary",
                         ".update-card__title"):
            assert _contrast(_style(page, selector, "color"), card_bg) >= 4.5, selector
        pill_bg = _over(_style(page, ".update-card__version .banner__pill", "backgroundColor"), card_bg)
        assert _contrast(_style(page, ".update-card__version .banner__pill", "color"), pill_bg) >= 4.5
        badge_bg = _over(_style(page, ".update-card__badge", "backgroundColor"), card_bg)
        assert _style(page, ".update-card__badge", "borderRadius") not in ("0px", "")
        assert _contrast(_style(page, ".update-card__badge", "color"), badge_bg) >= 3.0
        assert badge_bg != _over(card_bg, card_bg)
        # No extra colour: the card carries no top strip and no tinted band.
        assert _style(page, ".update-cta", "boxShadow") == _style(page, ".group", "boxShadow")
        assert _style(page, ".update-cta", "borderTopColor") == _style(page, ".group", "borderTopColor")
        assert _style(page, ".update-card__head", "backgroundColor") == "rgba(0, 0, 0, 0)"
        assert _no_sideways_scroll(page)
    finally:
        context.close()


_LABEL_GEOMETRY = """() => [...document.querySelectorAll('main .group-block')]
  .filter(block => !block.closest('dialog') && block.querySelector('.section-label'))
  .map(block => {
    const label = block.querySelector('.section-label').getBoundingClientRect();
    const group = block.querySelector('.group').getBoundingClientRect();
    const before = block.previousElementSibling.getBoundingClientRect();
    const inset = parseFloat(getComputedStyle(block.querySelector('.section-label')).paddingLeft);
    return {text: block.querySelector('.section-label').textContent,
            textLeft: label.left + inset, groupLeft: group.left,
            above: label.top - before.bottom, below: group.top - label.bottom};
  })"""


def _settled(page, script):
    """`script`'s result after every finite animation has ended: the groups ease in from a
    few pixels lower, after a staggered delay, so an earlier read would measure the offset."""
    page.evaluate(
        "() => Promise.all(document.getAnimations()"
        ".filter(a => Number.isFinite(a.effect.getComputedTiming().endTime))"
        ".map(a => a.finished.catch(() => null)))")
    return page.evaluate(script)


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("width", [360, 1280])
def test_the_group_labels_share_the_account_pages_inset_and_vertical_rhythm(
        new_context, rig, lang, width):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    viewport = {"width": width, "height": 900}
    measured = {}
    for name, path in (("settings", _page_path(rig)), ("account", "/account")):
        context, page = _open(
            new_context, rig, "owner", path=path, lang=lang, viewport=viewport,
            java_script_enabled=False)
        try:
            measured[name] = _settled(page, _LABEL_GEOMETRY)
        finally:
            context.close()
    account, settings = measured["account"], measured["settings"]
    # Frame, Wi-Fi, Access, Updates and Your frame's data: the Access group is one of them.
    assert len(settings) == 5 and len(account) >= 3
    # The reference: every Account label after the first sits one group gap under the group above.
    gap_above, gap_below = account[1]["above"], account[1]["below"]
    inset = account[1]["textLeft"] - account[1]["groupLeft"]
    assert gap_above > 0 and gap_below > 0
    for entry in settings:
        # Same left edge as the Account labels (the group's edge plus the row inset),
        # the same space above (also when a card sits above) and under the label.
        assert abs(entry["textLeft"] - account[1]["textLeft"]) <= SUBPIXEL, entry
        assert abs(entry["textLeft"] - entry["groupLeft"] - inset) <= SUBPIXEL, entry
        assert abs(entry["above"] - gap_above) <= SUBPIXEL, entry
        assert abs(entry["below"] - gap_below) <= SUBPIXEL, entry


def test_the_switch_posts_without_scripts_and_comes_back_off(new_context, rig):
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig),
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        assert page.locator("button.switch").get_attribute("aria-checked") == "true"
        page.locator("button.switch").click()
        page.wait_for_url("**/frame-settings?flash=update_mode_ask")
        assert page.locator("button.switch").get_attribute("aria-checked") == "false"
        assert "Automatic updates are off" in page.locator("main").inner_text()
        assert page.locator(".update-cta", has_text="Update available").count() == 1
    finally:
        context.close()


def test_install_without_scripts_accepts_the_offered_release(new_context, rig):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig),
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    try:
        page.locator(".update-cta button").click()
        page.wait_for_url("**/frame-settings?flash=update_accepted")
        card = page.locator(".update-cta").inner_text()
        assert "will install it at the next wake" in " ".join(card.split())
        # Install is gone; the one button left is Cancel.
        assert page.locator(".update-cta button").all_inner_texts() == ["Cancel"]
        texts = page.locator(
            ".update-cta, section[aria-labelledby='update-updates']").all_inner_texts()
        body = " ".join(texts).lower()
        assert "postpone" not in body and "later" not in body
        assert device_config.load_device_config(frame_dir)["update_accepted_version"] == NEW
    finally:
        context.close()


def _accept_without_scripts(new_context, rig, lang="en"):
    frame_dir = {d.id: d.state_dir for d in device_scope.load_devices(rig.state_dir)}[
        rig.seed.owned_id]
    device_config.save_device_config(frame_dir, update_mode="ask")
    context, page = _open(
        new_context, rig, "owner", path=_page_path(rig), lang=lang,
        viewport=VIEWPORT_MIN_SUPPORTED, java_script_enabled=False)
    page.locator(".update-cta button").click()
    page.wait_for_url("**/frame-settings?flash=update_accepted")
    return context, page, frame_dir


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_cancel_without_scripts_restores_the_offer_at_360px(new_context, rig, lang):
    context, page, frame_dir = _accept_without_scripts(new_context, rig, lang)
    try:
        cancel = page.locator(".update-cta form button")
        assert cancel.count() == 1
        assert cancel.inner_text().strip() == ("Annuler" if lang == "fr" else "Cancel")
        assert _height(cancel) >= MIN_TAP_PX - SUBPIXEL
        assert _no_sideways_scroll(page)
        cancel.click()
        page.wait_for_url("**/frame-settings?flash=update_cancelled")
        card = page.locator(".update-cta")
        assert card.locator("h2").inner_text().strip() == (
            "Mise à jour disponible" if lang == "fr" else "Update available")
        install = card.locator("button")
        assert install.count() == 1
        assert _height(install) >= MIN_TAP_PX - SUBPIXEL
        assert _no_sideways_scroll(page)
        stored = device_config.load_device_config(frame_dir)
        assert stored["update_accepted_version"] is None and stored["update_mode"] == "ask"
        text = page.locator("main").inner_text().lower()
        assert "postpone" not in text and "plus tard" not in text
    finally:
        context.close()


def test_a_stale_cancel_form_changes_nothing_and_says_so(new_context, rig):
    context, page, frame_dir = _accept_without_scripts(new_context, rig)
    try:
        # The frame installed the release while the page stayed open.
        report = {"schema": 1, "next_seq": 6, "devices": {
            "aa:bb:cc:00:00:02": {"fw_version": NEW, "reported_at": rps.NOW, "events": []}}}
        atomic_io.atomic_write(
            firmware_registry.device_report_path(rig.state_dir), json.dumps(report))
        page.locator(".update-cta form button").click()
        page.wait_for_url("**/frame-settings?flash=update_cancel_unavailable")
        assert "Nothing to cancel" in page.locator("main").inner_text()
        assert device_config.load_device_config(frame_dir)["update_accepted_version"] == NEW
    finally:
        context.close()
