# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of Home's title block and pills: the blocks stack in the approved order
and stay inside the content column at every width from 1280 down to 360 px, the Screen pill is
one 44px switch (keyboard, whole-pill tap, scripts blocked, flipped in place with the state
regions following), the Quiet hours pill opens the dialog, text sits centred in every pill, the
cadence tooltip, the status dot and the dark-theme switch thumb."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest

from companion import auth, layout
from companion_app_server import session_cookie_for_state_dir
from provisioned_fleet import USER_A_EMAIL, device_dir, provision_fleet
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP,
    VIEWPORT_MIN_SUPPORTED,
    VIEWPORT_PHONE,
    _assert_no_page_overflow,
    _login,
    _no_js_page,
    seed_state_dir,
)
from server import device_config, history_db
from skypane_default_frame import frame_dir

pytestmark = pytest.mark.browser

VIEWPORTS = (
    ("1280", VIEWPORT_DESKTOP),
    ("1024", {"width": 1024, "height": 900}),
    ("840", {"width": 840, "height": 900}),
    ("600", {"width": 600, "height": 900}),
    ("390", VIEWPORT_PHONE),
    ("360", VIEWPORT_MIN_SUPPORTED),
)
BLOCKS = (".home-state", ".home-flight", ".home-pills", ".home-stats", ".home-strip")


def _assert_zone_arrangement(page, label):
    """the title block, the flight card, the pills, the statistics and the strip stay inside the
    content column, never overlap and follow one another from top to bottom; Home has no battery
    dial"""
    geometry = page.evaluate(
        """blocks => {
            const r = s => document.querySelector(s).getBoundingClientRect();
            return {blocks: blocks.map(r), panel: r('main'), viewport: window.innerWidth};
        }""", list(BLOCKS))
    panel = geometry["panel"]
    previous = None
    for zone in geometry["blocks"]:
        assert panel["left"] - 1 <= zone["left"] and zone["right"] <= panel["right"] + 1, label
        assert 0 <= zone["left"] and zone["right"] <= geometry["viewport"], label
        if previous is not None:
            assert previous["bottom"] <= zone["top"] + 1, label
        previous = zone
    assert not page.locator(".home-battery").count(), label


# The action sits under the frame's /devices/<id> prefix.
SCREEN_BUTTON = 'form[action$="/quick/display"] button[role="switch"]'
QUIET_PILL = ".home-pill--quiet"
SETTINGS_PILL = ".home-pill--settings"
FLASH = '.toast-region--flash .toast[role="status"]'


def _seed(state_dir):
    """A frame that checked in two minutes ago (so Home reads "Online"), screen on, no schedule."""
    seed_state_dir(state_dir)
    device_config.save_device_config(
        frame_dir(state_dir), display_enabled=True, quiet_hours_enabled=False,
        wake_interval_s=900)
    with history_db.open_db(frame_dir(state_dir)) as conn:
        history_db.record_device_health(
            conn, (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat(),
            battery_mv=4000, fw_version="1.0.0", boot_reason="wake", rssi="-60")


def _open_home(new_context, server, lang, viewport):
    base_url = server.base_url()
    context = new_context(viewport=viewport)
    context.add_cookies([{"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base_url}])
    page = context.new_page()
    _login(page, base_url)
    page.goto(server.url(layout.HOME_ROUTE))
    page.locator("main").wait_for(state="visible")
    return context, page


def _has_visible_focus_indicator(page, selector):
    return page.evaluate(
        """sel => {
            const el = document.querySelector(sel);
            if (document.activeElement !== el) return false;
            const style = getComputedStyle(el);
            const outline = style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0;
            return outline || style.boxShadow !== 'none';
        }""", selector)


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_blocks_layout_targets_and_keyboard(
        new_context, make_app_server, lang, viewport_name, viewport):
    """the blocks stack in order inside the column, every pill is at least 44px tall inside the
    viewport with no page overflow, the pills show a focus indicator under keyboard navigation,
    and a Space press on the screen switch persists display_enabled=false in place and the title
    block follows with "Resting" """
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, lang, viewport)
    try:
        page.locator('section[aria-labelledby="home-frame-state"]').wait_for(state="visible")
        _assert_zone_arrangement(page, viewport_name)
        for selector in (
                SETTINGS_PILL, ".home-pill--switch", QUIET_PILL, ".home-pill--place",
                ".home-battery-pill"):
            box = page.locator(selector).bounding_box()
            assert box is not None
            assert box["height"] >= 44, "%s: %s is %sx%s" % (
                viewport_name, selector, box["width"], box["height"])
            assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"], (
                "%s: %s leaves the viewport" % (viewport_name, selector))
        overflow = _assert_no_page_overflow(page, "home/%s/%s" % (lang, viewport_name), viewport["width"])
        assert not overflow, overflow

        page.locator(SCREEN_BUTTON).focus()
        page.keyboard.press("Tab")
        assert _has_visible_focus_indicator(page, QUIET_PILL), "no focus ring on the quiet-hours pill"
        page.keyboard.press("Tab")
        assert _has_visible_focus_indicator(page, ".home-pill--place"), "no focus ring on the place pill"
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Shift+Tab")
        assert _has_visible_focus_indicator(page, SCREEN_BUTTON), "no focus ring on the screen switch"
        page.keyboard.press("Shift+Tab")
        assert _has_visible_focus_indicator(page, SETTINGS_PILL), "no focus ring on the settings pill"
        page.locator(SCREEN_BUTTON).focus()
        page.evaluate("() => { window.__noReload = true; }")
        page.keyboard.press("Space")
        # The switch flips in place and the title block follows without a page load.
        page.wait_for_function(
            "() => document.querySelector('.home-state__title')"
            " && document.querySelector('.home-state__title').textContent.trim() !== ''"
            " && document.querySelector('.home-state__dot').getAttribute('aria-label')"
            " === document.querySelector('.home-state__title').textContent.trim()"
            " && document.querySelector('.home-state--off')", timeout=15000)
        assert page.evaluate("() => window.__noReload === true")
        assert urlsplit(page.url).path == urlsplit(server.url(layout.HOME_ROUTE)).path
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is False
        assert page.locator(SCREEN_BUTTON).get_attribute("aria-checked") == "false"
        assert page.locator(".home-state__title").inner_text().strip() == (
            "Resting" if lang == "en" else "Au repos")
    finally:
        context.close()


@pytest.mark.parametrize("viewport", [VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED], ids=["1280", "360"])
def test_text_is_centred_in_every_pill_and_chip(new_context, make_app_server, viewport):
    """in every pill and chip the text's own box is centred on the capsule's centre line (within
    a pixel and a half), so a label never sits high or low in its box"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "fr", viewport)
    try:
        offsets = page.evaluate(
            """() => [...document.querySelectorAll(
                '.home-pill, .home-flight__badge, .home-stats__period label')]
              .map(el => {
                const box = el.getBoundingClientRect();
                const text = el.querySelector('.home-pill__text') || el;
                const range = document.createRange(); range.selectNodeContents(text);
                const t = range.getBoundingClientRect();
                return {name: el.className || el.tagName,
                        delta: (t.top + t.height / 2) - (box.top + box.height / 2)};
              })""")
        assert offsets
        for entry in offsets:
            assert abs(entry["delta"]) <= 1.5, entry
    finally:
        context.close()


def test_clicking_the_row_toggles_the_switch(new_context, make_app_server):
    """the whole Screen pill is the tap target: a click on the pill's left edge, away from the
    track, still presses the switch (in place, no page load)"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "en", VIEWPORT_PHONE)
    try:
        page.evaluate("() => { window.__noReload = true; }")
        page.locator(".home-switch--on").first.click(position={"x": 8, "y": 22})
        page.wait_for_function(
            "() => document.querySelector('" + SCREEN_BUTTON + "')"
            ".getAttribute('aria-checked') === 'false'", timeout=15000)
        page.wait_for_function(
            "() => !document.querySelector('[data-quick-region][data-pending]')", timeout=15000)
        assert page.evaluate("() => window.__noReload === true")
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is False
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_battery_is_read_on_health_not_on_the_personal_home(new_context, make_app_server, scheme):
    """an administrator's personal Home carries no battery block; the seeded reading is read on
    the Console Health page's Battery row instead, with its value readable (not transparent) in
    the light and dark scheme"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context = new_context(viewport=VIEWPORT_DESKTOP, color_scheme=scheme)
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        page.locator(".home-state").wait_for(state="visible")
        assert page.locator(".home-battery").count() == 0
        page.goto(server.base_url() + "/fleet?frame=%s&view=battery" % server.frame_id)
        row = page.locator('div.health-row[id$="battery"]')
        row.wait_for(state="visible")
        assert "battery" in row.inner_text().lower()
        value = row.locator(".health-row__value").first
        assert value.evaluate("el => getComputedStyle(el).color") != "rgba(0, 0, 0, 0)"
    finally:
        context.close()


def test_screen_switch_with_scripts_blocked(new_context, make_app_server):
    """with JavaScript disabled the Screen pill's switch still posts, persists, redirects to Home
    and shows the screen-off panel (in place of the toast) plus the flipped switch"""
    server = make_app_server(seed=_seed, fake_providers=True)
    with _no_js_page(new_context, server, layout.HOME_ROUTE) as page:
        assert page.locator(SCREEN_BUTTON).get_attribute("aria-checked") == "true"
        with page.expect_navigation():
            page.locator(SCREEN_BUTTON).click()
        assert page.url == server.url(layout.HOME_ROUTE) + "?flash=display_off"
        assert page.locator(FLASH).count() == 0
        assert page.locator("#dlg-screen-off").is_visible()
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is False
        assert page.locator(SCREEN_BUTTON).get_attribute("aria-checked") == "false"


def _seed_checkin(minutes_ago, battery_mv):
    """A seed with a fresh check-in `minutes_ago` and the given battery reading, on a 5 minute
    wake interval: due within 10 minutes of the expected wake, overdue after, long overdue
    after 15."""
    def seed(state_dir):
        seed_state_dir(state_dir)
        device_config.save_device_config(
            frame_dir(state_dir), display_enabled=True, quiet_hours_enabled=False,
            wake_interval_s=300)
        ts = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        with history_db.open_db(frame_dir(state_dir)) as conn:
            history_db.record_device_health(
                conn, ts.isoformat(), battery_mv=battery_mv, fw_version="1.0.0",
                boot_reason="wake", rssi="-60")
    return seed


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
@pytest.mark.parametrize("minutes_ago,battery_mv,wording,silent", [
    (2, 4100, "Next picture in", False),
    (16, 3700, "Last contact", True),
    (30, 3381, "Last contact", True),
])
def test_late_states_fit_every_viewport_without_a_battery_block(
        new_context, make_app_server, scheme, viewport_name, viewport,
        minutes_ago, battery_mv, wording, silent):
    """on time shows its next picture in the flight card and the green dot; a frame silent for more than twice
    its wake interval reads "No contact" with a red dot and the last-contact line (never an
    "Update overdue" line), and none of them links to a Health page; the personal Home carries no
    battery block for an administrator, the zones arrange for the card's width, and nothing
    overflows"""
    server = make_app_server(seed=_seed_checkin(minutes_ago, battery_mv), fake_providers=True)
    context = new_context(viewport=viewport, color_scheme=scheme)
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        page.locator(".home-state").wait_for(state="visible")
        line = ".home-state__next" if silent else ".home-flight__next"
        assert wording in page.locator(line).inner_text()
        if silent:
            assert "Update overdue" not in page.locator("main").inner_text()
            assert page.locator(".home-facts").inner_text().strip() != ""
            assert page.locator(".home-state__dot.dot--error").count() == 1
            assert "home-state--error" in page.locator(".home-state").get_attribute("class")
        else:
            assert page.locator(".home-state__dot.dot--ok").count() == 1
        assert page.locator(".home-state__dot.dot--warn").count() == 0
        assert page.locator('.home-state a[href$="/health"]').count() == 0
        _assert_zone_arrangement(page, "%s/%s" % (viewport_name, minutes_ago))
        overflow = _assert_no_page_overflow(
            page, "home/%s/%s/%s" % (scheme, viewport_name, minutes_ago), viewport["width"])
        assert not overflow, overflow
    finally:
        context.close()


# On time, the flight card's rule line ("The frame changes picture every 5 min") opens the bubble.
INFO_BUTTON = ".home-flight__rule"
INFO_BUBBLE = ".home-flight__cadence .info-tip__bubble"


def _assert_bubble_inside_viewport(page, viewport_width):
    box = page.locator(INFO_BUBBLE).bounding_box()
    assert box is not None
    assert box["x"] >= 0 and box["x"] + box["width"] <= viewport_width, box
    panel = page.locator(".home-flight").bounding_box()
    assert box["x"] >= panel["x"] - 1 and box["x"] + box["width"] <= panel["x"] + panel["width"] + 1


@pytest.mark.parametrize("lang,sentence", [
    ("en", "it wakes about every 5 min, so it does not refresh continuously."),
    ("fr", "il se réveille environ toutes les 5 min, il ne se rafraîchit donc pas en continu."),
])
@pytest.mark.parametrize("viewport_name,viewport", [VIEWPORTS[0], VIEWPORTS[-2], VIEWPORTS[-1]],
                         ids=["1280", "390", "360"])
def test_cadence_tooltip_opens_on_hover_and_keyboard_focus(
        new_context, make_app_server, lang, sentence, viewport_name, viewport):
    """the rule line has a 44px-high hit area; the tooltip is hidden at rest, shows on hover and on
    keyboard focus with the interval sentence, stays inside the viewport and the flight card
    (including at 360px) and the page does not overflow while it is open"""
    server = make_app_server(seed=_seed_checkin(2, 4100), fake_providers=True)
    context, page = _open_home(new_context, server, lang, viewport)
    try:
        button, bubble = page.locator(INFO_BUTTON), page.locator(INFO_BUBBLE)
        box = button.bounding_box()
        assert box["width"] >= 44 and box["height"] >= 44, box
        assert not bubble.is_visible()
        button.hover()
        assert bubble.is_visible() and sentence in bubble.inner_text()
        _assert_bubble_inside_viewport(page, viewport["width"])
        assert not _assert_no_page_overflow(page, "tooltip/%s" % viewport_name, viewport["width"])
        page.mouse.move(0, 0)
        assert not bubble.is_visible()
        page.locator(".home-state__title").click()
        # The rule line is reached from the keyboard within the flight card.
        for _ in range(6):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.classList.contains('home-flight__rule')"):
                break
        assert page.evaluate("document.activeElement.classList.contains('home-flight__rule')")
        assert bubble.is_visible() and sentence in bubble.inner_text()
        _assert_bubble_inside_viewport(page, viewport["width"])
        assert _has_visible_focus_indicator(page, INFO_BUTTON)
        described = button.get_attribute("aria-describedby")
        assert page.locator("#" + described).get_attribute("role") == "tooltip"
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_cadence_tooltip_is_legible_in_both_themes(new_context, make_app_server, scheme):
    """the open tooltip's text reads against its own background in light and dark"""
    server = make_app_server(seed=_seed_checkin(2, 4100), fake_providers=True)
    context = new_context(viewport=VIEWPORT_PHONE, color_scheme=scheme)
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        page.locator(INFO_BUTTON).focus()
        assert page.locator(INFO_BUBBLE).is_visible()
        ratio = page.evaluate(
            """() => {
                const el = document.querySelector('.home-flight__cadence .info-tip__bubble');
                const style = getComputedStyle(el);
                const lum = css => {
                    const c = css.match(/[\\d.]+/g).map(Number).slice(0, 3).map(v => {
                        v /= 255;
                        return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
                    });
                    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
                };
                // The bubble is translucent glass: measure its fill composited over the page.
                const sky = getComputedStyle(document.documentElement)
                    .getPropertyValue('--sky-mid').trim().match(/[0-9a-f]{2}/gi)
                    .map(h => parseInt(h, 16));
                const fill = style.backgroundColor.match(/[\\d.]+/g).map(Number);
                const alpha = fill.length > 3 ? fill[3] : 1;
                const over = fill.slice(0, 3).map((v, i) => alpha * v + (1 - alpha) * sky[i]);
                const [x, y] = [lum(style.color), lum('rgb(' + over.join(',') + ')')]
                    .sort((p, q) => q - p);
                return (x + 0.05) / (y + 0.05);
            }""")
        assert ratio >= 4.5, ratio
    finally:
        context.close()


def _dot_animation(page):
    return page.evaluate(
        """() => {
            const style = getComputedStyle(
                document.querySelector('.home-state__dot'), '::after');
            return {name: style.animationName, duration: style.animationDuration};
        }""")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_status_dot_halo_pulses_and_reduced_motion_stops_it(new_context, make_app_server, scheme):
    """a healthy screen-on dot carries a halo animation on the --motion-dot-pulse period whose
    frames differ a moment apart; under prefers-reduced-motion the computed animation is none"""
    server = make_app_server(seed=_seed_checkin(2, 4100), fake_providers=True)
    context = new_context(viewport=VIEWPORT_PHONE, color_scheme=scheme)
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        page.locator(".home-state__dot").wait_for(state="visible")
        animation = _dot_animation(page)
        assert animation["name"] == "skypane-dot-halo" and animation["duration"] == "3.2s", animation
        frames = []
        for _ in range(2):
            frames.append(page.evaluate(
                "getComputedStyle(document.querySelector('.home-state__dot'), '::after').transform"))
            page.wait_for_timeout(700)
        assert frames[0] != frames[1], frames
    finally:
        context.close()
    context = new_context(viewport=VIEWPORT_PHONE, color_scheme=scheme, reduced_motion="reduce")
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        page.locator(".home-state__dot").wait_for(state="visible")
        assert _dot_animation(page)["name"] == "none"
    finally:
        context.close()


def test_resting_dot_does_not_pulse(new_context, make_app_server):
    """quiet hours and a switched-off screen carry the neutral dot with no halo animation"""
    fresh = _seed_checkin(2, 4100)

    def seed(state_dir):
        fresh(state_dir)
        device_config.save_device_config(frame_dir(state_dir), display_enabled=False)
    server = make_app_server(seed=seed, fake_providers=True)
    context, page = _open_home(new_context, server, "en", VIEWPORT_PHONE)
    try:
        assert page.locator(".home-state__dot.dot--off").count() == 1
        assert page.locator(".home-state__dot").get_attribute("aria-label") == "Resting"
        assert _dot_animation(page)["name"] == "none"
    finally:
        context.close()


def _contrast(page, selector_a, selector_b):
    """The WCAG contrast ratio between two elements' computed background colours."""
    return page.evaluate(
        """([a, b]) => {
            const lum = sel => {
                const m = getComputedStyle(document.querySelector(sel)).backgroundColor
                    .match(/[\\d.]+/g).map(Number);
                const c = m.slice(0, 3).map(v => {
                    v /= 255;
                    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
                });
                return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
            };
            const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
            return (x + 0.05) / (y + 0.05);
        }""", [selector_a, selector_b])


def test_dark_theme_unchecked_switch_thumb_stands_out_from_its_track(new_context, make_app_server):
    """in the dark theme an unchecked switch's thumb is a light disc on the dark track (at least
    3:1), not a dark-on-dark circle"""
    def seed_screen_off(state_dir):
        _seed(state_dir)
        device_config.save_device_config(frame_dir(state_dir), display_enabled=False)
    server = make_app_server(seed=seed_screen_off, fake_providers=True)
    context = new_context(viewport=VIEWPORT_DESKTOP, color_scheme="dark")
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.HOME_ROUTE))
        assert page.locator(SCREEN_BUTTON).get_attribute("aria-checked") == "false"
        ratio = _contrast(page, SCREEN_BUTTON + " .switch__thumb", SCREEN_BUTTON + " .switch__track")
        assert ratio >= 3, ratio
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_quiet_hours_pill_is_a_44px_target_at_every_width(
        new_context, make_app_server, lang, viewport_name, viewport):
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, lang, viewport)
    try:
        link = page.locator(QUIET_PILL)
        link.wait_for(state="visible")
        link.scroll_into_view_if_needed()
        page.wait_for_function(
            """() => { if (document.readyState !== 'complete') return false;
              const el = document.querySelector('.home-pill--quiet');
              const r = el.getBoundingClientRect();
              const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
              return hit === el || el.contains(hit); }""", timeout=10000)
        page.wait_for_function(
            "() => document.getAnimations().every((a) => a.playState !== 'running'"
            " || a.effect.getComputedTiming().iterations === Infinity)")
        reach = page.evaluate(
            """() => { const el = document.querySelector('.home-pill--quiet');
              const r = el.getBoundingClientRect();
              const x = r.left + r.width / 2, cy = r.top + r.height / 2;
              const owns = (px, py) => { const n = document.elementFromPoint(px, py);
                return !!n && el.contains(n); };
              let up = 0, down = 0, left = 0, right = 0;
              while (up < 64 && owns(x, cy - up - 1)) up++;
              while (down < 64 && owns(x, cy + down + 1)) down++;
              while (left < 64 && owns(r.left - left - 1, cy)) left++;
              while (right < 64 && owns(r.right + right, cy)) right++;
              return {height: up + down + 1, width: r.width + left + right}; }""")
        assert reach["height"] >= 44 and reach["width"] >= 44, (viewport_name, lang, reach)
    finally:
        context.close()


@pytest.mark.parametrize("viewport_name,viewport", [VIEWPORTS[0], VIEWPORTS[-2]], ids=["1280", "390"])
def test_quiet_hours_pill_opens_the_dialog_from_the_keyboard(
        new_context, make_app_server, viewport_name, viewport):
    """the Quiet hours pill is a keyboard-focusable link; activating it opens the Quiet hours
    dialog on its title and changes nothing; Escape closes it and returns focus to the pill"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "en", viewport)
    try:
        link = page.locator(QUIET_PILL)
        link.focus()
        page.wait_for_function(
            "() => document.activeElement && document.activeElement.matches('.home-pill--quiet')")
        assert _has_visible_focus_indicator(page, QUIET_PILL)
        before = device_config.load_device_config(server.frame_dir)
        page.keyboard.press("Enter")
        page.wait_for_function(
            "() => document.querySelector('#dlg-quiet-hours').open"
            " && document.activeElement.matches('#dlg-quiet-hours .modal__title')", timeout=10000)
        assert device_config.load_device_config(server.frame_dir) == before
        page.keyboard.press("Escape")
        page.wait_for_function(
            "() => !document.querySelector('#dlg-quiet-hours').open"
            " && document.activeElement.matches('.home-pill--quiet')", timeout=10000)
    finally:
        context.close()


# --- a plain user's Home: one dot, no battery tile, no attention bar ----------

STALE_TS = "2026-01-01T00:00:00+00:00"


def _seed_user_fleet(mode):
    """A provisioned fleet (user A owns two frames) whose first frame is fresh, never seen,
    long silent or switched off, by `mode`."""
    def seed(state_dir):
        fleet = provision_fleet(state_dir)
        directory = device_dir(state_dir, fleet.a1)
        stamp = {"fresh": datetime.now(timezone.utc).isoformat(), "silent": STALE_TS}.get(mode)
        if stamp is not None:
            with history_db.open_db(directory) as conn:
                history_db.record_device_health(
                    conn, stamp, battery_mv=4000, fw_version="1.0.0",
                    boot_reason="wake", rssi="-60")
        if mode == "off":
            with history_db.open_db(directory) as conn:
                history_db.record_device_health(
                    conn, datetime.now(timezone.utc).isoformat(), battery_mv=4000,
                    fw_version="1.0.0", boot_reason="wake", rssi="-60")
            device_config.save_device_config(directory, display_enabled=False)
        seed.fleet = fleet
    return seed


def _open_user_home(new_context, server, fleet, lang="en", **context_args):
    context = new_context(**context_args)
    base = server.base_url()
    pair = session_cookie_for_state_dir(server.state_dir, USER_A_EMAIL)
    name, value = pair.split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}])
    page = context.new_page()
    page.goto(base + "/devices/%s/" % fleet.a1)
    page.locator(".home-state").wait_for(state="visible")
    # The cards enter with a finite animation; measure only once it has ended.
    page.wait_for_function(
        "() => document.readyState === 'complete' && document.getAnimations().every("
        "a => a.playState !== 'running' || a.effect.getComputedTiming().iterations === Infinity)")
    return context, page


@pytest.mark.parametrize("mode,word,tone", [
    ("fresh", "Online", "ok"),
    ("off", "Resting", "off"),
    ("silent", "No contact", "error"),
    ("never", "Not seen yet", "warn"),
])
def test_user_home_dot_names_the_state_and_links_to_no_health_page(
        new_context, make_app_server, mode, word, tone):
    """the dot's accessible name uses the shared state words; whatever the colour, the card
    carries no link to a Health page"""
    seed = _seed_user_fleet(mode)
    server = make_app_server(seed=seed)
    context, page = _open_user_home(new_context, server, seed.fleet, viewport=VIEWPORT_DESKTOP)
    try:
        dot = page.locator(".home-state__dot")
        assert dot.count() == 1
        assert dot.get_attribute("aria-label") == word
        assert dot.get_attribute("role") == "img"
        assert "home-state--%s" % tone in page.locator(".home-state").get_attribute("class")
        assert page.locator('.home-state a[href$="/health"]').count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport_name,viewport", [VIEWPORTS[0], VIEWPORTS[-1]], ids=["1280", "360"])
def test_user_home_layout_has_the_frame_button_first_and_no_battery_tile(
        new_context, make_app_server, viewport_name, viewport, scheme, lang):
    """a user with two frames sees the frame button above or level with the title block, then the
    flight card, the pills and the recent flights in that order; there is no battery dial and no
    attention bar; the Screen pill keeps a 44px target and nothing overflows"""
    seed = _seed_user_fleet("silent")
    server = make_app_server(seed=seed)
    context, page = _open_user_home(
        new_context, server, seed.fleet, lang=lang, viewport=viewport, color_scheme=scheme)
    try:
        assert page.locator(".home-battery").count() == 0
        assert page.locator(".home-action").count() == 0
        tops = page.evaluate(
            """() => ['details.frame-menu', '.home-state', '.home-state h1',
                      '.home-pills', '.home-strip']
                .map(s => document.querySelector(s).getBoundingClientRect().top)""")
        # The title is the frame name inside the title block: the frame button is above or level
        # with it, and the pills and the strip come after.
        assert tops[0] <= tops[1] <= tops[2] < tops[3] < tops[4]
        for selector in (SCREEN_BUTTON, ".home-pill--switch"):
            box = page.locator(selector).bounding_box()
            assert box["height"] >= 44 and box["x"] + box["width"] <= viewport["width"]
        assert page.locator('.home-state a[href$="/health"]').count() == 0
        _assert_zone_arrangement(page, "user-home")
        assert not _assert_no_page_overflow(
            page, "user-home/%s/%s/%s" % (scheme, viewport_name, lang), viewport["width"])
    finally:
        context.close()


def _wait_controls_settled(page):
    """A switch owns its own centre (the page change transition is over) and nothing is pending."""
    page.wait_for_function("() => document.readyState === 'complete'", timeout=15000)
    page.wait_for_function(
        "s => { const e = document.querySelector(s); if (!e) return false;"
        " const r = e.getBoundingClientRect();"
        " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
        " return hit === e || e.contains(hit); }", arg=SCREEN_BUTTON, timeout=15000)
    page.wait_for_function(
        "() => document.getAnimations().every(a => a.effect"
        " && a.effect.getComputedTiming().iterations === Infinity || a.playState !== 'running')",
        timeout=15000)


def test_a_switch_flips_in_place_and_the_state_regions_follow(new_context, make_app_server):
    """pressing the screen switch posts over fetch: the page is never reloaded (a marker on window
    survives, no navigation happens), the switch, the title block and the saved config all change,
    and pressing it again (once the screen-off panel is closed) restores them"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "en", VIEWPORT_PHONE)
    try:
        _wait_controls_settled(page)
        navigations = []
        page.on("framenavigated", lambda frame: navigations.append(frame.url))
        page.evaluate("() => { window.__noReload = true; }")
        page.locator(SCREEN_BUTTON).click()
        page.wait_for_function(
            "() => document.querySelector('.home-state__title')"
            " && document.querySelector('.home-state__title').textContent.trim() === 'Resting'",
            timeout=15000)
        assert page.get_attribute(SCREEN_BUTTON, "aria-checked") == "false"
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is False
        page.locator("#dlg-screen-off .modal__done").click()
        page.locator("#dlg-screen-off").wait_for(state="hidden")
        page.locator(SCREEN_BUTTON).click()
        page.wait_for_function(
            "() => document.querySelector('.home-state__title').textContent.trim() === 'Online'"
            " && !document.querySelector('[data-quick-region][data-pending]')", timeout=15000)
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is True
        assert page.evaluate("() => window.__noReload === true")
        assert navigations == []
    finally:
        context.close()


def test_a_refused_switch_flips_back_and_says_so(new_context, make_app_server):
    """when the server answers with anything but 204 the switch returns to what it was and the
    failure toast appears, still without a page load"""
    server = make_app_server(seed=_seed, fake_providers=True)
    context, page = _open_home(new_context, server, "en", VIEWPORT_DESKTOP)
    try:
        _wait_controls_settled(page)
        page.route("**/quick/display", lambda route: route.fulfill(status=500, body="no"))
        page.evaluate("() => { window.__noReload = true; }")
        page.locator(SCREEN_BUTTON).click()
        page.wait_for_function(
            "() => !!document.querySelector('.toast-region [role=alert], .toast-region .toast')",
            timeout=15000)
        assert page.get_attribute(SCREEN_BUTTON, "aria-checked") == "true"
        assert device_config.load_device_config(server.frame_dir)["display_enabled"] is True
        assert page.evaluate("() => window.__noReload === true")
    finally:
        context.close()
