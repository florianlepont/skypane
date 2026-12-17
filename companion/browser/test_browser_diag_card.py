# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Diagnostics block on a frame's Fleet page: it fits at 320, 390 and
1440 px in both languages and both themes without a horizontal scroll, no value or detail is
clipped, the value and detail lines keep 4.5:1 contrast, the rows have no control to measure
(the period choice on the heading line is the block's one control), and a frame that checked in
but never reported shows its counts and says so in a row that fits too."""
from datetime import datetime, timedelta, timezone

import pytest
from skypane_default_frame import frame_dir

import diag_seed
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    UI_THEMES_EXPLICIT, VIEWPORT_DESKTOP, _assert_no_page_overflow, _login, _set_ui_theme,
    seed_state_dir)

pytestmark = pytest.mark.browser


ROUTE = "/fleet?frame={frame}"
BLOCK = "#fleet-section-diagnostics"
VIEWPORTS = (
    ("320", {"width": 320, "height": 740}),
    ("390", {"width": 390, "height": 844}),
    ("1440", VIEWPORT_DESKTOP),
)
WCAG_AA_NORMAL_TEXT = 4.5

# A long step and a long Wi-Fi reason name stretch the French and English values.
LONG_HEADER = (
    "v=1;cs=download;rr=14;rc=12345;hi=1048000;hp=33554432;wr=210;ch=13;pb=65535;pd=65535;"
    "fw=deadline:65535,download:1,enrol:2,secret:3")


def _hours_ago(hours):
    moment = datetime.now(timezone.utc) - timedelta(hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _seed_reported(state_dir):
    seed_state_dir(state_dir)
    state_dir = frame_dir(state_dir)
    diag_seed.seed_report(state_dir, _hours_ago(2), diag_seed.CRASH_HEADER, battery_mv=3811)


def _seed_long(state_dir):
    seed_state_dir(state_dir)
    state_dir = frame_dir(state_dir)
    diag_seed.seed_report(state_dir, _hours_ago(2), LONG_HEADER, battery_mv=3812)


@pytest.fixture(scope="module")
def reported(module_app_server_factory):
    return module_app_server_factory(seed=_seed_reported, fake_providers=True)


@pytest.fixture(scope="module")
def long_values(module_app_server_factory):
    return module_app_server_factory(seed=_seed_long, fake_providers=True)


@pytest.fixture(scope="module")
def silent(module_app_server_factory):
    return module_app_server_factory(seed=seed_state_dir, fake_providers=True)


def _open(new_context, server, viewport, lang="en", theme="light"):
    context = new_context(viewport=viewport)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.url(ROUTE.format(frame=server.frame_id)))
    page.locator(BLOCK).wait_for(state="attached")
    page.locator(".fleet-blocks").wait_for(state="visible")
    _set_ui_theme(page, theme)
    return context, page


def _luminance(rgb):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (channel(v) for v in rgb[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _ink_contrast(locator):
    """Contrast of an element's text from its computed colours: the text colour composited over
    the stack of backgrounds behind it, the page's own paint under them."""
    layers = locator.evaluate(
        """e => {
            const parse = c => {
                const n = (c.match(/[\\d.]+/g) || []).map(Number);
                // color-mix() resolves to color(srgb r g b / a) with channels in 0..1.
                return c.startsWith('color(') ? n.map((v, i) => (i < 3 ? v * 255 : v)) : n;
            };
            const out = [parse(getComputedStyle(e).color)];
            for (let n = e; n; n = n.parentElement) {
                const bg = parse(getComputedStyle(n).backgroundColor);
                if (bg.length === 3) bg.push(1);
                if (bg.length === 4 && bg[3] > 0) out.push(bg);
            }
            return out;
        }""")
    text, backgrounds = layers[0], layers[1:]
    surface = [255.0, 255.0, 255.0]
    for red, green, blue, alpha in reversed(backgrounds):
        surface = [alpha * c + (1 - alpha) * s for c, s in zip((red, green, blue), surface)]
    alpha = text[3] if len(text) == 4 else 1.0
    ink = [alpha * c + (1 - alpha) * s for c, s in zip(text[:3], surface)]
    light, dark = sorted((_luminance(ink), _luminance(surface)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _assert_rows_fit(page, where):
    block = page.locator(BLOCK).bounding_box()
    rows = page.locator(BLOCK + " li.row")
    assert rows.count() >= 1, where
    for index in range(rows.count()):
        box = rows.nth(index).bounding_box()
        assert box["x"] >= block["x"] - 0.5, (where, index, box, block)
        assert box["x"] + box["width"] <= block["x"] + block["width"] + 0.5, (
            where, index, box, block)
    clipped = page.evaluate(
        """sel => [...document.querySelectorAll(sel)]
            .filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
            .map(e => e.className + ': ' + e.textContent.trim())""",
        BLOCK + " .row__value, " + BLOCK + " .row__label, " + BLOCK + " .row__detail")
    assert not clipped, (where, "clipped", clipped)


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_the_block_fits_without_clipping_or_horizontal_scroll(
        new_context, reported, viewport, lang, theme):
    context, page = _open(new_context, reported, viewport, lang, theme)
    try:
        where = "diagnostics %d/%s/%s" % (viewport["width"], lang, theme)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        _assert_rows_fit(page, where)
        # Six period counts, then the six last-report rows.
        assert page.locator(BLOCK + " li.row").count() == 12
    finally:
        context.close()


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_longest_values_wrap_instead_of_clipping_at_320px(
        new_context, long_values, lang, theme):
    context, page = _open(new_context, long_values, VIEWPORTS[0][1], lang, theme)
    try:
        where = "diagnostics long %s/%s" % (lang, theme)
        assert not _assert_no_page_overflow(page, where, 320)
        _assert_rows_fit(page, where)
    finally:
        context.close()


@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
@pytest.mark.parametrize("lang", ("en", "fr"))
def test_value_and_detail_lines_keep_four_and_a_half_to_one(new_context, reported, lang, theme):
    context, page = _open(new_context, reported, VIEWPORTS[1][1], lang, theme)
    try:
        for selector in (".row__label", ".row__value", ".row__detail"):
            lines = page.locator(BLOCK + " " + selector)
            assert lines.count() >= 3, selector
            for index in range(lines.count()):
                ratio = _ink_contrast(lines.nth(index))
                assert ratio >= WCAG_AA_NORMAL_TEXT, (lang, theme, selector, index, ratio)
    finally:
        context.close()


def test_the_block_has_nothing_to_click_type_or_focus_but_the_period(new_context, reported):
    context, page = _open(new_context, reported, VIEWPORTS[1][1])
    try:
        rows = BLOCK + " ul.group"
        controls = page.locator(
            rows + " a, " + rows + " button, " + rows + " input, " + rows + " select, "
            + rows + " textarea, " + rows + " [tabindex]")
        assert controls.count() == 0
        # The one control of the block is the period choice; its button is for a page without
        # scripts only.
        assert page.locator(BLOCK + " select").count() == 1
        assert page.locator(BLOCK + " a, " + BLOCK + " textarea, " + BLOCK + " [tabindex]").count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("lang,sentence", (
    ("en", "Not reported by this firmware"), ("fr", "Non communiqué par ce firmware")))
@pytest.mark.parametrize("viewport", [v[1] for v in VIEWPORTS], ids=[v[0] for v in VIEWPORTS])
def test_a_frame_that_checked_in_but_never_reported_shows_its_counts(
        new_context, silent, viewport, lang, sentence):
    context, page = _open(new_context, silent, viewport, lang)
    try:
        where = "not reported %d/%s" % (viewport["width"], lang)
        assert not _assert_no_page_overflow(page, where, viewport["width"])
        # Six counts, then the one row that says the firmware sends no diagnostics.
        assert page.locator(BLOCK + " li.row").count() == 7
        assert sentence in page.locator(BLOCK).text_content()
        # The frame checked in, so the block is shown with its counts, at every width.
        assert page.locator(BLOCK).is_visible()
        _assert_rows_fit(page, where)
    finally:
        context.close()


def test_the_block_is_the_last_section_of_the_frame_page(new_context, reported):
    context, page = _open(new_context, reported, VIEWPORTS[1][1])
    try:
        sections = page.evaluate(
            "() => [...document.querySelectorAll('.fleet-blocks > section.fleet-block')]"
            ".map(s => ({id: s.id.replace('fleet-section-', ''), top: s.getBoundingClientRect().top}))")
        # On a phone the support sections, Identity then Diagnostics, come after the others.
        ordered = [s["id"] for s in sorted(sections, key=lambda s: s["top"])]
        assert ordered[0] == "state"
        assert ordered[-2:] == ["ids", "diagnostics"]
        assert len({s["top"] for s in sections}) == len(sections)
    finally:
        context.close()
